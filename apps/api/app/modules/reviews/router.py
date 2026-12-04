"""Review and field correction API routes."""

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.deps import ActorContext, get_current_actor, require_roles
from app.modules.documents.schemas import DocumentOut
from app.modules.reviews.schemas import (
    ApprovalStepDecisionRequest,
    ApprovalWorkflowConfigRequest,
    ApprovalWorkflowOut,
    CommentCreateRequest,
    CommentListOut,
    CommentOut,
    CommentResolveRequest,
    FieldCorrectionOut,
    ReviewDecisionRequest,
    ReviewHistoryOut,
    ReviewOut,
    SaveCorrectionsRequest,
)
from app.modules.reviews.service import (
    configure_approval_workflow,
    create_document_comment,
    get_approval_workflow,
    get_review_history,
    list_document_comments,
    resolve_document_comment,
    save_field_corrections,
    submit_approval_step_decision,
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


@router.get("/{document_id}/comments", response_model=CommentListOut)
def get_comments(
    document_id: uuid.UUID,
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> CommentListOut:
    """List threaded collaboration comments for a document."""
    comments = list_document_comments(
        db,
        document_id=document_id,
        organization_id=actor.organization_id,
    )
    return CommentListOut(document_id=document_id, comments=comments)


@router.post("/{document_id}/comments", response_model=CommentOut, status_code=201)
def post_comment(
    document_id: uuid.UUID,
    payload: CommentCreateRequest,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin", "reviewer")),
    db: Session = Depends(get_db),
) -> CommentOut:
    """Post a comment or threaded reply on a document."""
    return create_document_comment(
        db,
        document_id=document_id,
        actor=actor,
        payload=payload,
        request=request,
    )


@router.post("/{document_id}/comments/{comment_id}/resolve", response_model=CommentOut)
def post_comment_resolve(
    document_id: uuid.UUID,
    comment_id: uuid.UUID,
    payload: CommentResolveRequest,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin", "reviewer")),
    db: Session = Depends(get_db),
) -> CommentOut:
    """Resolve or reopen a document comment thread."""
    return resolve_document_comment(
        db,
        document_id=document_id,
        comment_id=comment_id,
        actor=actor,
        resolved=payload.resolved,
        request=request,
    )


@router.get("/{document_id}/approval-steps", response_model=ApprovalWorkflowOut)
def get_document_approval_steps(
    document_id: uuid.UUID,
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> ApprovalWorkflowOut:
    """Get multi-step approval workflow for a document."""
    return get_approval_workflow(
        db,
        document_id=document_id,
        organization_id=actor.organization_id,
    )


@router.post("/{document_id}/approval-steps", response_model=ApprovalWorkflowOut)
def post_configure_approval_steps(
    document_id: uuid.UUID,
    payload: ApprovalWorkflowConfigRequest,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin", "reviewer")),
    db: Session = Depends(get_db),
) -> ApprovalWorkflowOut:
    """Configure ordered multi-step approval workflow for a document."""
    return configure_approval_workflow(
        db,
        document_id=document_id,
        actor=actor,
        payload=payload,
        request=request,
    )


@router.post(
    "/{document_id}/approval-steps/{step_id}/decision",
    response_model=ApprovalWorkflowOut,
)
def post_approval_step_decision(
    document_id: uuid.UUID,
    step_id: uuid.UUID,
    payload: ApprovalStepDecisionRequest,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin", "reviewer")),
    db: Session = Depends(get_db),
) -> ApprovalWorkflowOut:
    """Approve or reject the active step in a multi-step approval workflow."""
    return submit_approval_step_decision(
        db,
        document_id=document_id,
        step_id=step_id,
        actor=actor,
        payload=payload,
        request=request,
    )
