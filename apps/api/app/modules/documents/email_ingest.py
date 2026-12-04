"""Email-to-inbox ingestion webhook service and schemas."""

import base64
import binascii
import contextlib
import hashlib
import hmac
import re
import uuid

from fastapi import HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.malware import MalwareScanner, MalwareScanResult
from app.core.rls import set_rls_org_context
from app.core.storage import StorageProvider
from app.models.document import Document
from app.models.identity import Organization
from app.modules.audit.service import record_audit_event
from app.modules.documents.schemas import DocumentOut
from app.modules.documents.state_machine import DocumentStatus
from app.modules.documents.validation import validate_upload_metadata, verify_magic_bytes
from app.modules.ocr.pipeline import queue_document_processing
from app.workers.celery_app import process_document_task

_TOKEN_IN_EMAIL_RE = re.compile(r"\+([A-Za-z0-9_-]{16,64})@")


class EmailAttachmentIn(BaseModel):
    """Single base64-encoded email attachment."""

    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=120)
    content_base64: str = Field(min_length=4)


class EmailIngestRequest(BaseModel):
    """Inbound email webhook payload."""

    to_email: str | None = Field(default=None, max_length=255)
    ingestion_token: str | None = Field(default=None, max_length=64)
    sender_email: EmailStr
    subject: str | None = Field(default=None, max_length=300)
    auto_process: bool = True
    attachments: list[EmailAttachmentIn] = Field(min_length=1, max_length=10)


class EmailIngestSkipped(BaseModel):
    """Attachment skipped during email ingestion."""

    filename: str
    reason: str


class EmailIngestResponse(BaseModel):
    """Summary of ingested and skipped email attachments."""

    organization_id: uuid.UUID
    ingested_count: int
    skipped_count: int
    documents: list[DocumentOut]
    skipped: list[EmailIngestSkipped]


def _extract_token(header_token: str | None, payload: EmailIngestRequest) -> str:
    if header_token and header_token.strip():
        return header_token.strip()
    if payload.ingestion_token and payload.ingestion_token.strip():
        return payload.ingestion_token.strip()
    if payload.to_email:
        match = _TOKEN_IN_EMAIL_RE.search(payload.to_email)
        if match:
            return match.group(1)
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing ingestion token",
    )


def _mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if not local or not domain:
        return "***"
    return f"{local[0]}***@{domain}"


def ingest_email_attachments(
    db: Session,
    storage: StorageProvider,
    malware_scanner: MalwareScanner,
    *,
    header_token: str | None,
    payload: EmailIngestRequest,
    request: Request | None = None,
) -> EmailIngestResponse:
    """Authenticate an inbound email token, scan attachments, store, and queue them."""
    raw_token = _extract_token(header_token, payload)
    org = db.scalar(
        select(Organization).where(Organization.ingestion_token == raw_token)
    )
    if (
        org is None
        or org.ingestion_token is None
        or not hmac.compare_digest(org.ingestion_token, raw_token)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid ingestion token",
        )
    if not org.ingestion_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email ingestion is disabled for this organization",
        )

    set_rls_org_context(db, org.id)

    ingested_docs: list[Document] = []
    skipped: list[EmailIngestSkipped] = []

    for att in payload.attachments:
        try:
            raw_bytes = base64.b64decode(att.content_base64, validate=True)
        except (binascii.Error, ValueError):
            skipped.append(EmailIngestSkipped(filename=att.filename, reason="Invalid base64"))
            continue

        try:
            max_bytes = get_settings().max_upload_size_bytes
            safe_name, _ext, mime = validate_upload_metadata(
                filename=att.filename,
                mime_type=att.content_type,
                file_size_bytes=len(raw_bytes),
                max_size_bytes=max_bytes,
            )
            verify_magic_bytes(raw_bytes[:16], mime)
        except HTTPException as exc:
            skipped.append(EmailIngestSkipped(filename=att.filename, reason=str(exc.detail)))
            continue

        scan_res: MalwareScanResult = malware_scanner.scan_bytes(raw_bytes, mime)
        if not scan_res.clean:
            skipped.append(
                EmailIngestSkipped(
                    filename=att.filename,
                    reason=f"Malware detected: {scan_res.detail}",
                )
            )
            continue

        file_sha256 = hashlib.sha256(raw_bytes).hexdigest()
        existing_dup = db.scalar(
            select(Document.id).where(
                Document.organization_id == org.id,
                Document.file_sha256 == file_sha256,
            )
        )
        doc_id = uuid.uuid4()
        storage_key = f"{org.id}/{doc_id}/{safe_name}"
        storage.put_bytes(key=storage_key, data=raw_bytes, content_type=mime)

        doc = Document(
            id=doc_id,
            organization_id=org.id,
            uploaded_by=None,
            original_filename=safe_name,
            storage_key=storage_key,
            mime_type=mime,
            file_size_bytes=len(raw_bytes),
            file_sha256=file_sha256,
            malware_scan_status="CLEAN",
            status=DocumentStatus.UPLOADED.value,
            duplicate_of_document_id=existing_dup,
        )
        db.add(doc)
        db.flush()

        record_audit_event(
            db,
            event_type="document.email_ingested",
            organization_id=org.id,
            resource_type="document",
            resource_id=doc.id,
            request=request,
            metadata={
                "sender_masked": _mask_email(str(payload.sender_email)),
                "subject": (payload.subject or "")[:120],
                "filename": safe_name,
            },
        )
        db.commit()
        db.refresh(doc)

        if payload.auto_process:
            with contextlib.suppress(HTTPException):
                queued_doc = queue_document_processing(
                    db,
                    document_id=doc.id,
                    organization_id=org.id,
                )
                doc = queued_doc
                with contextlib.suppress(Exception):
                    process_document_task.delay(str(doc.id), str(org.id))

        ingested_docs.append(doc)

    return EmailIngestResponse(
        organization_id=org.id,
        ingested_count=len(ingested_docs),
        skipped_count=len(skipped),
        documents=[DocumentOut.model_validate(d) for d in ingested_docs],
        skipped=skipped,
    )
