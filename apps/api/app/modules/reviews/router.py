"""Review and field correction API routes."""

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.deps import ActorContext, get_current_actor, require_roles
from app.modules.documents.schemas import DocumentOut
from app.modules.reviews.schemas import (
    FieldCorrectionOut,
    ReviewDecisionRequest,
    ReviewHistoryOut,
    ReviewOut,
    SaveCorrectionsRequest,
)
from app.modules.reviews.service import (
    get_review_history,
    save_field_corrections,
    submit_review_decision,
)

router = APIRouter(prefix="/api/v1/documents", tags=["reviews"])


@router.post("/{document_id}/review/correct", response_model=DocumentOut)
def post_field_corrections(
    document_id: uuid.UUID,
    payload: SaveCorrectionsRequest,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin", "reviewer")),
    db: Session = Depends(get_db),
) -> DocumentOut:
    """Save field corrections (append-only history) and re-run validation."""
    doc = save_field_corrections(
        db,
        document_id=document_id,
        actor=actor,
        payload=payload,
        request=request,
    )
    return DocumentOut.model_validate(doc)


@router.post("/{document_id}/review/decision", response_model=DocumentOut)
def post_review_decision(
    document_id: uuid.UUID,
    payload: ReviewDecisionRequest,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin", "reviewer")),
    db: Session = Depends(get_db),
) -> DocumentOut:
    """Approve or reject a NEEDS_REVIEW document."""
    doc = submit_review_decision(
        db,
        document_id=document_id,
        actor=actor,
        payload=payload,
        request=request,
    )
    return DocumentOut.model_validate(doc)


@router.get("/{document_id}/review/history", response_model=ReviewHistoryOut)
def get_document_review_history(
    document_id: uuid.UUID,
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> ReviewHistoryOut:
    """Get full review and field correction history for a document."""
    doc, reviews, corrections = get_review_history(
        db,
        document_id=document_id,
        organization_id=actor.organization_id,
    )
    return ReviewHistoryOut(
        document_id=doc.id,
        status=doc.status,
        reviews=[ReviewOut.model_validate(r) for r in reviews],
        corrections=[FieldCorrectionOut.model_validate(c) for c in corrections],
    )
