"""Document upload, confirmation, listing, and signed-URL retrieval service."""

import uuid
from datetime import date, timedelta

from fastapi import HTTPException, Request, status
from sqlalchemy import asc, desc, exists, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.malware import MalwareScanner, SignatureMalwareScanner
from app.core.storage import StorageProvider
from app.models.document import Document, DocumentTag
from app.models.extraction import ExtractedField, LineItem
from app.models.identity import utcnow
from app.models.ocr import OcrResult
from app.modules.audit.service import record_audit_event
from app.modules.auth.deps import ActorContext
from app.modules.documents.schemas import (
    ConfirmUploadRequest,
    PresignUploadRequest,
    PresignUploadResponse,
)
from app.modules.documents.state_machine import DocumentStatus
from app.modules.documents.validation import validate_upload_metadata, verify_magic_bytes

PRESIGN_TTL_SECONDS = 300


def create_presigned_upload(
    db: Session,
    storage: StorageProvider,
    *,
    actor: ActorContext,
    payload: PresignUploadRequest,
) -> PresignUploadResponse:
    """Validate upload metadata, check duplicates, and issue a presigned PUT URL."""
    settings = get_settings()
    safe_name, ext, canonical_mime = validate_upload_metadata(
        filename=payload.filename,
        mime_type=payload.mime_type,
        file_size_bytes=payload.file_size_bytes,
        max_size_bytes=settings.max_upload_size_bytes,
    )
    sha_norm = payload.file_sha256.lower()
    dup_id = db.scalar(
        select(Document.id)
        .where(
            Document.organization_id == actor.organization_id,
            Document.file_sha256 == sha_norm,
        )
        .order_by(desc(Document.created_at))
        .limit(1)
    )

    doc_id = uuid.uuid4()
    storage_key = f"{actor.organization_id}/{doc_id}/original{ext}"
    upload_url = storage.generate_presigned_put(
        key=storage_key,
        content_type=canonical_mime,
        expires_in=PRESIGN_TTL_SECONDS,
    )
    return PresignUploadResponse(
        document_id=doc_id,
        storage_key=storage_key,
        upload_url=upload_url,
        expires_in=PRESIGN_TTL_SECONDS,
        sanitized_filename=safe_name,
        duplicate_of_document_id=dup_id,
    )


def confirm_upload(
    db: Session,
    storage: StorageProvider,
    *,
    document_id: uuid.UUID,
    actor: ActorContext,
    payload: ConfirmUploadRequest,
    request: Request | None = None,
    malware_scanner: MalwareScanner | None = None,
) -> Document:
    """Verify uploaded object in S3 (existence, size, magic bytes) and persist Document."""
    settings = get_settings()
    expected_prefix = f"{actor.organization_id}/{document_id}/"
    if not payload.storage_key.startswith(expected_prefix):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Storage key does not belong to this organization or document",
        )

    meta = storage.head_object(payload.storage_key)
    if meta is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Uploaded file not found in object storage",
        )

    safe_name, _, canonical_mime = validate_upload_metadata(
        filename=payload.original_filename,
        mime_type=payload.mime_type,
        file_size_bytes=meta.content_length,
        max_size_bytes=settings.max_upload_size_bytes,
    )

    header = storage.get_header_bytes(payload.storage_key, num_bytes=16)
    try:
        verify_magic_bytes(header, canonical_mime)
    except HTTPException:
        storage.delete_object(payload.storage_key)
        raise

    scanner = malware_scanner or SignatureMalwareScanner()
    if hasattr(storage, "get_bytes"):
        raw_bytes = storage.get_bytes(payload.storage_key)
    else:
        raw_bytes = storage.get_header_bytes(
            payload.storage_key, num_bytes=max(meta.content_length, 16)
        )
    scan_result = scanner.scan_bytes(raw_bytes, canonical_mime)
    if not scan_result.clean:
        storage.delete_object(payload.storage_key)
        record_audit_event(
            db,
            event_type="document.malware_blocked",
            organization_id=actor.organization_id,
            actor_user_id=actor.user_id,
            actor_api_key_id=actor.api_key_id,
            resource_type="document",
            resource_id=document_id,
            request=request,
            metadata={"filename": safe_name, "detail": scan_result.detail},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=scan_result.detail,
        )

    sha_norm = payload.file_sha256.lower()
    dup_id = db.scalar(
        select(Document.id)
        .where(
            Document.organization_id == actor.organization_id,
            Document.file_sha256 == sha_norm,
        )
        .order_by(desc(Document.created_at))
        .limit(1)
    )

    doc = Document(
        id=document_id,
        organization_id=actor.organization_id,
        uploaded_by=actor.user_id,
        uploaded_via_api_key_id=actor.api_key_id,
        original_filename=safe_name,
        storage_key=payload.storage_key,
        mime_type=canonical_mime,
        file_size_bytes=meta.content_length,
        file_sha256=sha_norm,
        malware_scan_status=scan_result.status,
        status=DocumentStatus.UPLOADED.value,
        duplicate_of_document_id=dup_id,
        retention_expires_at=utcnow() + timedelta(days=settings.default_retention_days),
    )
    db.add(doc)
    db.flush()
    record_audit_event(
        db,
        event_type="document.upload",
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        actor_api_key_id=actor.api_key_id,
        resource_type="document",
        resource_id=doc.id,
        request=request,
        metadata={
            "filename": doc.original_filename,
            "file_size_bytes": doc.file_size_bytes,
            "duplicate_of": str(dup_id) if dup_id else None,
        },
    )
    db.commit()
    return doc


def list_documents(
    db: Session,
    *,
    organization_id: uuid.UUID,
    search: str | None = None,
    doc_status: str | None = None,
    tag: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 25,
    offset: int = 0,
) -> tuple[list[Document], int]:
    """List documents scoped to organization_id with full-text search, tag, date, and status."""
    filters = [Document.organization_id == organization_id]
    if doc_status:
        filters.append(Document.status == doc_status)
    if date_from is not None:
        filters.append(Document.invoice_date >= date_from)
    if date_to is not None:
        filters.append(Document.invoice_date <= date_to)
    if tag and tag.strip():
        norm_tag = _normalize_tag(tag)
        filters.append(
            exists(
                select(DocumentTag.id).where(
                    DocumentTag.document_id == Document.id,
                    DocumentTag.organization_id == organization_id,
                    DocumentTag.tag == norm_tag,
                )
            )
        )
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                Document.original_filename.ilike(pattern),
                Document.vendor_name.ilike(pattern),
                Document.vendor_gstin.ilike(pattern),
                Document.invoice_number.ilike(pattern),
                exists(
                    select(OcrResult.id).where(
                        OcrResult.document_id == Document.id,
                        OcrResult.organization_id == organization_id,
                        OcrResult.text.ilike(pattern),
                    )
                ),
                exists(
                    select(LineItem.id).where(
                        LineItem.document_id == Document.id,
                        LineItem.organization_id == organization_id,
                        or_(
                            LineItem.description.ilike(pattern),
                            LineItem.hsn_sac.ilike(pattern),
                        ),
                    )
                ),
                exists(
                    select(ExtractedField.id).where(
                        ExtractedField.document_id == Document.id,
                        ExtractedField.organization_id == organization_id,
                        ExtractedField.field_value.ilike(pattern),
                    )
                ),
                exists(
                    select(DocumentTag.id).where(
                        DocumentTag.document_id == Document.id,
                        DocumentTag.organization_id == organization_id,
                        DocumentTag.tag.ilike(pattern),
                    )
                ),
            )
        )

    total = int(db.scalar(select(func.count()).select_from(Document).where(*filters)) or 0)
    items = list(
        db.scalars(
            select(Document)
            .where(*filters)
            .order_by(desc(Document.created_at))
            .limit(min(limit, 100))
            .offset(max(offset, 0))
        ).all()
    )
    return items, total


def get_document_with_preview(
    db: Session,
    storage: StorageProvider,
    *,
    document_id: uuid.UUID,
    actor: ActorContext,
    request: Request | None = None,
) -> tuple[Document, str]:
    """Fetch a single org-scoped document, generate signed preview URL, and log view."""
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == actor.organization_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    preview_url = storage.generate_presigned_get(
        key=doc.storage_key,
        filename=doc.original_filename,
        expires_in=PRESIGN_TTL_SECONDS,
        disposition="inline",
    )
    record_audit_event(
        db,
        event_type="document.view",
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        actor_api_key_id=actor.api_key_id,
        resource_type="document",
        resource_id=doc.id,
        request=request,
    )
    db.commit()
    return doc, preview_url


def _normalize_tag(raw: str) -> str:
    cleaned = "-".join(raw.strip().lower().split())
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Tag cannot be empty",
        )
    return cleaned[:40]


def get_tags_map(
    db: Session, *, organization_id: uuid.UUID, document_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[str]]:
    """Batch-load sorted tags for a list of documents."""
    if not document_ids:
        return {}
    rows = db.execute(
        select(DocumentTag.document_id, DocumentTag.tag)
        .where(
            DocumentTag.organization_id == organization_id,
            DocumentTag.document_id.in_(document_ids),
        )
        .order_by(asc(DocumentTag.tag))
    ).all()
    out: dict[uuid.UUID, list[str]] = {}
    for doc_id, tag_val in rows:
        out.setdefault(doc_id, []).append(str(tag_val))
    return out


def list_org_tags(db: Session, *, organization_id: uuid.UUID) -> list[str]:
    """Return distinct sorted tags used in the organization."""
    rows = db.scalars(
        select(DocumentTag.tag)
        .where(DocumentTag.organization_id == organization_id)
        .distinct()
        .order_by(asc(DocumentTag.tag))
    ).all()
    return [str(t) for t in rows]


def get_document_tags(
    db: Session, *, document_id: uuid.UUID, organization_id: uuid.UUID
) -> list[str]:
    """Return sorted tags for a single org-scoped document."""
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == organization_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return get_tags_map(db, organization_id=organization_id, document_ids=[doc.id]).get(doc.id, [])


def add_document_tag(
    db: Session,
    *,
    document_id: uuid.UUID,
    actor: ActorContext,
    raw_tag: str,
    request: Request | None = None,
) -> list[str]:
    """Attach a normalized tag to a document (idempotent) and record an audit event."""
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == actor.organization_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    norm = _normalize_tag(raw_tag)
    existing = db.scalar(
        select(DocumentTag).where(
            DocumentTag.document_id == doc.id,
            DocumentTag.organization_id == actor.organization_id,
            DocumentTag.tag == norm,
        )
    )
    if existing is None:
        db.add(
            DocumentTag(
                id=uuid.uuid4(),
                organization_id=actor.organization_id,
                document_id=doc.id,
                tag=norm,
                created_by=actor.user_id,
            )
        )
        record_audit_event(
            db,
            event_type="document.tag_add",
            organization_id=actor.organization_id,
            actor_user_id=actor.user_id,
            actor_api_key_id=actor.api_key_id,
            resource_type="document",
            resource_id=doc.id,
            request=request,
            metadata={"tag": norm},
        )
        db.commit()

    return get_tags_map(db, organization_id=actor.organization_id, document_ids=[doc.id]).get(
        doc.id, []
    )


def remove_document_tag(
    db: Session,
    *,
    document_id: uuid.UUID,
    actor: ActorContext,
    raw_tag: str,
    request: Request | None = None,
) -> list[str]:
    """Remove a tag from a document and record an audit event."""
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == actor.organization_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    norm = _normalize_tag(raw_tag)
    existing = db.scalar(
        select(DocumentTag).where(
            DocumentTag.document_id == doc.id,
            DocumentTag.organization_id == actor.organization_id,
            DocumentTag.tag == norm,
        )
    )
    if existing is not None:
        db.delete(existing)
        record_audit_event(
            db,
            event_type="document.tag_remove",
            organization_id=actor.organization_id,
            actor_user_id=actor.user_id,
            actor_api_key_id=actor.api_key_id,
            resource_type="document",
            resource_id=doc.id,
            request=request,
            metadata={"tag": norm},
        )
        db.commit()

    return get_tags_map(db, organization_id=actor.organization_id, document_ids=[doc.id]).get(
        doc.id, []
    )
