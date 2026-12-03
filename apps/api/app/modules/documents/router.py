"""Document API routes: presign, confirm, list, detail."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.malware import MalwareScanner, get_malware_scanner
from app.core.rate_limit import rate_limit
from app.core.storage import StorageProvider, get_storage_provider
from app.models.document import Document
from app.models.extraction import ExtractedField, ExtractionRun, LineItem
from app.models.ocr import DocumentPage, OcrResult
from app.models.validation import ValidationResult
from app.modules.auth.deps import ActorContext, get_current_actor, require_roles
from app.modules.documents.retention import purge_expired_documents
from app.modules.documents.schemas import (
    ConfirmUploadRequest,
    DocumentDetailOut,
    DocumentExtractionOut,
    DocumentListOut,
    DocumentOcrOut,
    DocumentOut,
    DocumentPageOcrOut,
    DocumentValidationOut,
    ExtractedFieldOut,
    ExtractionRunOut,
    LineItemOut,
    OcrBlockOut,
    PresignUploadRequest,
    PresignUploadResponse,
    ValidationResultOut,
)
from app.modules.documents.service import (
    PRESIGN_TTL_SECONDS,
    confirm_upload,
    create_presigned_upload,
    get_document_with_preview,
    list_documents,
)
from app.modules.ocr.pipeline import queue_document_processing
from app.modules.validation.pipeline import run_validation_pipeline
from app.workers.celery_app import process_document_task

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


@router.post(
    "/presign",
    response_model=PresignUploadResponse,
    dependencies=[Depends(rate_limit(scope="docs_presign", limit=60, window_seconds=60))],
)
def presign_upload(
    payload: PresignUploadRequest,
    actor: ActorContext = Depends(require_roles("owner", "admin", "reviewer", "api_key")),
    db: Session = Depends(get_db),
    storage: StorageProvider = Depends(get_storage_provider),
) -> PresignUploadResponse:
    """Issue a short-lived presigned PUT URL for direct-to-storage upload."""
    return create_presigned_upload(db, storage, actor=actor, payload=payload)


@router.post(
    "/{document_id}/confirm",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
)
def confirm_document_upload(
    document_id: uuid.UUID,
    payload: ConfirmUploadRequest,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin", "reviewer", "api_key")),
    db: Session = Depends(get_db),
    storage: StorageProvider = Depends(get_storage_provider),
    malware_scanner: MalwareScanner = Depends(get_malware_scanner),
) -> DocumentOut:
    """Confirm upload, validate magic bytes, scan for malware, and persist document record."""
    doc = confirm_upload(
        db,
        storage,
        document_id=document_id,
        actor=actor,
        payload=payload,
        request=request,
        malware_scanner=malware_scanner,
    )
    return DocumentOut.model_validate(doc)


@router.get("", response_model=DocumentListOut)
def get_documents(
    search: str | None = Query(default=None, max_length=120),
    doc_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> DocumentListOut:
    """List documents for the active organization."""
    items, total = list_documents(
        db,
        organization_id=actor.organization_id,
        search=search,
        doc_status=doc_status,
        limit=limit,
        offset=offset,
    )
    return DocumentListOut(
        items=[DocumentOut.model_validate(d) for d in items],
        total=total,
        limit=limit,
        offset=offset,
    )


class DocumentStatsOut(BaseModel):
    """Organization document status counts and approved value summary."""

    total_documents: int
    by_status: dict[str, int]
    approved_total_amount: Decimal


@router.get("/stats/summary", response_model=DocumentStatsOut)
def get_document_stats(
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> DocumentStatsOut:
    """Return document counts by status and total approved invoice value."""
    rows = db.execute(
        select(Document.status, func.count(Document.id))
        .where(Document.organization_id == actor.organization_id)
        .group_by(Document.status)
    ).all()
    by_status = {str(status_val): int(cnt) for status_val, cnt in rows}
    total_documents = sum(by_status.values())
    approved_sum = db.scalar(
        select(func.coalesce(func.sum(Document.total_amount), 0)).where(
            Document.organization_id == actor.organization_id,
            Document.status == "APPROVED",
        )
    )
    return DocumentStatsOut(
        total_documents=total_documents,
        by_status=by_status,
        approved_total_amount=Decimal(str(approved_sum or 0)),
    )


class RetentionPurgeOut(BaseModel):
    """Summary of expired documents purged."""

    purged_count: int


@router.post("/retention/purge", response_model=RetentionPurgeOut)
def purge_retention_expired(
    actor: ActorContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
    storage: StorageProvider = Depends(get_storage_provider),
) -> RetentionPurgeOut:
    """Purge expired documents and their storage objects (owner/admin only)."""
    purged_count = purge_expired_documents(
        db,
        storage,
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
    )
    return RetentionPurgeOut(purged_count=purged_count)


@router.get("/{document_id}", response_model=DocumentDetailOut)
def get_document_detail(
    document_id: uuid.UUID,
    request: Request,
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
    storage: StorageProvider = Depends(get_storage_provider),
) -> DocumentDetailOut:
    """Retrieve document metadata and a short-lived signed preview URL."""
    doc, preview_url = get_document_with_preview(
        db,
        storage,
        document_id=document_id,
        actor=actor,
        request=request,
    )
    base = DocumentOut.model_validate(doc).model_dump()
    return DocumentDetailOut(
        **base,
        preview_url=preview_url,
        preview_expires_in=PRESIGN_TTL_SECONDS,
    )


@router.post(
    "/{document_id}/process",
    response_model=DocumentOut,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit(scope="docs_process", limit=30, window_seconds=60))],
)
def trigger_document_processing(
    document_id: uuid.UUID,
    actor: ActorContext = Depends(require_roles("owner", "admin", "reviewer", "api_key")),
    db: Session = Depends(get_db),
) -> DocumentOut:
    """Queue an UPLOADED or FAILED document for background preprocessing and OCR."""
    doc = queue_document_processing(
        db,
        document_id=document_id,
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
    )
    process_document_task.delay(str(doc.id), str(actor.organization_id))
    return DocumentOut.model_validate(doc)


class BulkProcessRequest(BaseModel):
    """Batch request to queue multiple documents for extraction."""

    document_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)


class BulkProcessSkippedItem(BaseModel):
    """Document skipped during bulk processing."""

    document_id: uuid.UUID
    reason: str


class BulkProcessResponse(BaseModel):
    """Summary of queued and skipped documents."""

    queued_ids: list[uuid.UUID]
    skipped: list[BulkProcessSkippedItem]


@router.post(
    "/bulk-process",
    response_model=BulkProcessResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit(scope="docs_bulk_process", limit=10, window_seconds=60))],
)
def bulk_process_documents(
    payload: BulkProcessRequest,
    actor: ActorContext = Depends(require_roles("owner", "admin", "reviewer", "api_key")),
    db: Session = Depends(get_db),
) -> BulkProcessResponse:
    """Queue up to 50 UPLOADED or FAILED documents for background OCR & extraction."""
    queued_ids: list[uuid.UUID] = []
    skipped: list[BulkProcessSkippedItem] = []

    for doc_id in dict.fromkeys(payload.document_ids):
        try:
            doc = queue_document_processing(
                db,
                document_id=doc_id,
                organization_id=actor.organization_id,
                actor_user_id=actor.user_id,
            )
            process_document_task.delay(str(doc.id), str(actor.organization_id))
            queued_ids.append(doc.id)
        except HTTPException as exc:
            db.rollback()
            skipped.append(
                BulkProcessSkippedItem(
                    document_id=doc_id,
                    reason=str(exc.detail),
                )
            )

    return BulkProcessResponse(queued_ids=queued_ids, skipped=skipped)


@router.get("/{document_id}/ocr", response_model=DocumentOcrOut)
def get_document_ocr(
    document_id: uuid.UUID,
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
    storage: StorageProvider = Depends(get_storage_provider),
) -> DocumentOcrOut:
    """Return preprocessed page renders and OCR blocks for a document."""
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == actor.organization_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    pages = list(
        db.scalars(
            select(DocumentPage)
            .where(
                DocumentPage.document_id == doc.id,
                DocumentPage.organization_id == actor.organization_id,
            )
            .order_by(DocumentPage.page_number)
        ).all()
    )
    blocks = list(
        db.scalars(
            select(OcrResult)
            .where(
                OcrResult.document_id == doc.id,
                OcrResult.organization_id == actor.organization_id,
            )
            .order_by(OcrResult.block_index)
        ).all()
    )
    blocks_by_page: dict[uuid.UUID, list[OcrBlockOut]] = {}
    for b in blocks:
        blocks_by_page.setdefault(b.document_page_id, []).append(OcrBlockOut.model_validate(b))

    page_outs = [
        DocumentPageOcrOut(
            page_number=p.page_number,
            width_px=p.width_px,
            height_px=p.height_px,
            rotation_applied=p.rotation_applied,
            has_embedded_text=p.has_embedded_text,
            render_url=storage.generate_presigned_get(
                key=p.render_storage_key,
                filename=f"page_{p.page_number}.png",
                expires_in=PRESIGN_TTL_SECONDS,
            ),
            blocks=blocks_by_page.get(p.id, []),
        )
        for p in pages
    ]

    return DocumentOcrOut(
        document_id=doc.id,
        status=doc.status,
        page_count=doc.page_count,
        is_digital_pdf=doc.is_digital_pdf,
        pages=page_outs,
    )


@router.get("/{document_id}/extraction", response_model=DocumentExtractionOut)
def get_document_extraction(
    document_id: uuid.UUID,
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> DocumentExtractionOut:
    """Return latest extraction run, extracted fields, and line items for a document."""
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == actor.organization_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    latest_run = db.scalar(
        select(ExtractionRun)
        .where(
            ExtractionRun.document_id == doc.id,
            ExtractionRun.organization_id == actor.organization_id,
        )
        .order_by(ExtractionRun.created_at.desc())
        .limit(1)
    )
    fields = list(
        db.scalars(
            select(ExtractedField).where(
                ExtractedField.document_id == doc.id,
                ExtractedField.organization_id == actor.organization_id,
            )
        ).all()
    )
    items = list(
        db.scalars(
            select(LineItem)
            .where(
                LineItem.document_id == doc.id,
                LineItem.organization_id == actor.organization_id,
            )
            .order_by(LineItem.line_index)
        ).all()
    )

    return DocumentExtractionOut(
        document_id=doc.id,
        status=doc.status,
        latest_run=ExtractionRunOut.model_validate(latest_run) if latest_run else None,
        fields=[ExtractedFieldOut.model_validate(f) for f in fields],
        line_items=[LineItemOut.model_validate(i) for i in items],
    )


@router.get("/{document_id}/validation", response_model=DocumentValidationOut)
def get_document_validation(
    document_id: uuid.UUID,
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> DocumentValidationOut:
    """Return stored deterministic validation results for a document."""
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == actor.organization_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    results = list(
        db.scalars(
            select(ValidationResult)
            .where(
                ValidationResult.document_id == doc.id,
                ValidationResult.organization_id == actor.organization_id,
            )
            .order_by(ValidationResult.created_at)
        ).all()
    )
    passed_count = sum(1 for r in results if r.passed)
    return DocumentValidationOut(
        document_id=doc.id,
        status=doc.status,
        passed_count=passed_count,
        failed_count=len(results) - passed_count,
        results=[ValidationResultOut.model_validate(r) for r in results],
    )


@router.post("/{document_id}/validate", response_model=DocumentValidationOut)
def trigger_document_validation(
    document_id: uuid.UUID,
    actor: ActorContext = Depends(require_roles("owner", "admin", "reviewer", "api_key")),
    db: Session = Depends(get_db),
) -> DocumentValidationOut:
    """Run deterministic validation on an extracted document."""
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == actor.organization_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    doc = run_validation_pipeline(
        db,
        document_id=doc.id,
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
    )
    return get_document_validation(document_id=doc.id, actor=actor, db=db)
