"""Document API routes: presign, confirm, list, detail."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.storage import StorageProvider, get_storage_provider
from app.modules.auth.deps import ActorContext, get_current_actor, require_roles
from app.modules.documents.schemas import (
    ConfirmUploadRequest,
    DocumentDetailOut,
    DocumentListOut,
    DocumentOut,
    PresignUploadRequest,
    PresignUploadResponse,
)
from app.modules.documents.service import (
    PRESIGN_TTL_SECONDS,
    confirm_upload,
    create_presigned_upload,
    get_document_with_preview,
    list_documents,
)

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


@router.post("/presign", response_model=PresignUploadResponse)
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
) -> DocumentOut:
    """Confirm upload, validate magic bytes, and persist document record."""
    doc = confirm_upload(
        db,
        storage,
        document_id=document_id,
        actor=actor,
        payload=payload,
        request=request,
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
