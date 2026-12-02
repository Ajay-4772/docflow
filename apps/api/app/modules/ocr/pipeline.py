"""OCR processing pipeline: preprocessing, page upload, OCR extraction, and status transitions."""

import logging
import uuid

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.rls import set_rls_org_context
from app.core.storage import StorageProvider
from app.models.document import Document
from app.models.ocr import DocumentPage, OcrResult
from app.modules.audit.service import record_audit_event
from app.modules.documents.state_machine import (
    DocumentStatus,
    InvalidStateTransitionError,
    assert_valid_transition,
)
from app.modules.ocr.preprocess import PreprocessingError, preprocess_document
from app.modules.ocr.provider import EmbeddedTextOCRProvider, OCRProvider
from app.modules.quota.service import check_org_processing_quota

logger = logging.getLogger(__name__)


def queue_document_processing(
    db: Session,
    *,
    document_id: uuid.UUID,
    organization_id: uuid.UUID,
    actor_user_id: uuid.UUID | None = None,
) -> Document:
    """Transition UPLOADED/FAILED -> QUEUED after enforcing org quotas."""
    check_org_processing_quota(db, organization_id)
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == organization_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    try:
        target = assert_valid_transition(doc.status, DocumentStatus.QUEUED.value)
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    doc.status = target.value
    doc.error_code = None
    doc.error_message = None
    record_audit_event(
        db,
        event_type="document.queued",
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        resource_type="document",
        resource_id=doc.id,
    )
    db.commit()
    db.refresh(doc)
    return doc


def run_ocr_pipeline(
    db: Session,
    storage: StorageProvider,
    ocr_provider: OCRProvider,
    *,
    document_id: uuid.UUID,
    organization_id: uuid.UUID,
) -> Document:
    """Execute preprocessing and OCR for a QUEUED document (idempotent on retry).

    Original document in object storage is never modified. If preprocessing or OCR fails,
    status transitions to FAILED with persisted error details while preserving the document.
    """
    set_rls_org_context(db, organization_id)
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == organization_id,
        )
    )
    if doc is None:
        raise ValueError(f"Document {document_id} not found for org {organization_id}")

    if doc.status == DocumentStatus.OCR_COMPLETED.value:
        return doc

    assert_valid_transition(doc.status, DocumentStatus.PROCESSING.value)
    doc.status = DocumentStatus.PROCESSING.value
    db.commit()

    embedded_provider = EmbeddedTextOCRProvider()

    try:
        raw_bytes = storage.get_bytes(doc.storage_key)
        pages = preprocess_document(raw_bytes, mime_type=doc.mime_type)

        # Idempotent cleanup of prior partial page/OCR rows on retry
        db.execute(delete(OcrResult).where(OcrResult.document_id == doc.id))
        db.execute(delete(DocumentPage).where(DocumentPage.document_id == doc.id))
        db.flush()

        any_digital = False
        for page in pages:
            render_key = f"{organization_id}/{doc.id}/pages/page_{page.page_number}.png"
            storage.put_bytes(key=render_key, data=page.png_bytes, content_type="image/png")

            page_row = DocumentPage(
                id=uuid.uuid4(),
                organization_id=organization_id,
                document_id=doc.id,
                page_number=page.page_number,
                render_storage_key=render_key,
                width_px=page.width_px,
                height_px=page.height_px,
                rotation_applied=page.rotation_applied,
                has_embedded_text=page.has_embedded_text,
            )
            db.add(page_row)
            db.flush()

            if page.has_embedded_text:
                any_digital = True
                active_provider: OCRProvider = embedded_provider
            else:
                active_provider = ocr_provider

            blocks = active_provider.extract_page(page)
            for blk in blocks:
                db.add(
                    OcrResult(
                        id=uuid.uuid4(),
                        organization_id=organization_id,
                        document_id=doc.id,
                        document_page_id=page_row.id,
                        ocr_engine=active_provider.engine_name,
                        block_index=blk.block_index,
                        text=blk.text,
                        bbox=blk.bbox,
                        confidence=blk.confidence,
                    )
                )

        doc.page_count = len(pages)
        doc.is_digital_pdf = any_digital if doc.mime_type == "application/pdf" else False
        doc.status = DocumentStatus.OCR_COMPLETED.value
        record_audit_event(
            db,
            event_type="document.ocr_completed",
            organization_id=organization_id,
            resource_type="document",
            resource_id=doc.id,
            metadata={"page_count": len(pages), "is_digital_pdf": doc.is_digital_pdf},
        )
        db.commit()
        db.refresh(doc)
        return doc
    except PreprocessingError as exc:
        db.rollback()
        set_rls_org_context(db, organization_id)
        doc = db.scalar(select(Document).where(Document.id == document_id))
        if doc is not None:
            doc.status = DocumentStatus.FAILED.value
            doc.error_code = "PREPROCESSING_ERROR"
            doc.error_message = str(exc)[:500]
            db.commit()
            db.refresh(doc)
            return doc
        raise
    except Exception as exc:
        logger.exception("OCR failed for document %s", document_id)
        db.rollback()
        set_rls_org_context(db, organization_id)
        doc = db.scalar(select(Document).where(Document.id == document_id))
        if doc is not None:
            doc.status = DocumentStatus.FAILED.value
            doc.error_code = "OCR_ERROR"
            doc.error_message = str(exc)[:500]
            db.commit()
            db.refresh(doc)
            return doc
        raise
