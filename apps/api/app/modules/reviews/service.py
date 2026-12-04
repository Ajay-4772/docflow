"""Human-in-the-loop review, immutable correction history, and separation of duties."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException, Request, status
from sqlalchemy import asc, delete, desc, select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.extraction import ExtractedField
from app.models.identity import Organization, User
from app.models.review import ApprovalStep, DocumentComment, FieldCorrection, Review
from app.modules.audit.service import record_audit_event
from app.modules.auth.deps import ActorContext
from app.modules.documents.state_machine import (
    DocumentStatus,
    InvalidStateTransitionError,
    assert_valid_transition,
)
from app.modules.reviews.schemas import (
    ApprovalStepDecisionRequest,
    ApprovalStepOut,
    ApprovalWorkflowConfigRequest,
    ApprovalWorkflowOut,
    CommentCreateRequest,
    CommentOut,
    ReviewDecisionRequest,
    SaveCorrectionsRequest,
)
from app.modules.reviews.vendor_memory import learn_vendor_corrections
from app.modules.validation.pipeline import run_validation_pipeline


def _parse_dec(val: str | None) -> Decimal | None:
    if not val:
        return None
    try:
        return Decimal(val.replace(",", "").strip())
    except InvalidOperation:
        return None


def _parse_date(val: str | None) -> date | None:
    if not val:
        return None
    try:
        return date.fromisoformat(val.strip()[:10])
    except ValueError:
        return None


def _sync_canonical_document_field(doc: Document, field_name: str, val: str | None) -> None:
    if field_name == "vendor_name":
        doc.vendor_name = val
    elif field_name == "vendor_gstin":
        doc.vendor_gstin = val[:15] if val else None
    elif field_name == "invoice_number":
        doc.invoice_number = val
    elif field_name == "invoice_date":
        doc.invoice_date = _parse_date(val)
    elif field_name == "due_date":
        doc.due_date = _parse_date(val)
    elif field_name == "currency":
        doc.currency = (val or "INR")[:3].upper()
    elif field_name == "subtotal_amount":
        doc.subtotal_amount = _parse_dec(val)
    elif field_name == "tax_amount":
        doc.tax_amount = _parse_dec(val)
    elif field_name == "total_amount":
        doc.total_amount = _parse_dec(val)


def save_field_corrections(
    db: Session,
    *,
    document_id: uuid.UUID,
    actor: ActorContext,
    payload: SaveCorrectionsRequest,
    request: Request | None = None,
) -> Document:
    """Persist immutable FieldCorrection rows, update fields, and re-run validation."""
    assert actor.user_id is not None
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == actor.organization_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    if doc.status in {DocumentStatus.APPROVED.value, DocumentStatus.REJECTED.value}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot edit fields once document is {doc.status}",
        )

    fields = list(
        db.scalars(
            select(ExtractedField).where(
                ExtractedField.document_id == doc.id,
                ExtractedField.organization_id == actor.organization_id,
            )
        ).all()
    )
    field_by_name = {f.field_name: f for f in fields}

    review = Review(
        id=uuid.uuid4(),
        organization_id=actor.organization_id,
        document_id=doc.id,
        reviewer_id=actor.user_id,
        decision="CHANGES_SAVED",
        notes=payload.notes,
    )
    db.add(review)
    db.flush()

    edited_names: list[str] = []
    learned_pairs: list[tuple[str, str | None]] = []
    for corr in payload.corrections:
        ef = field_by_name.get(corr.field_name)
        orig_val = ef.field_value if ef else None
        if orig_val == corr.corrected_value:
            continue

        db.add(
            FieldCorrection(
                id=uuid.uuid4(),
                organization_id=actor.organization_id,
                document_id=doc.id,
                review_id=review.id,
                extracted_field_id=ef.id if ef else None,
                field_name=corr.field_name,
                original_value=orig_val,
                corrected_value=corr.corrected_value,
                corrected_by=actor.user_id,
                reason=corr.reason,
            )
        )
        if ef is not None:
            ef.field_value = corr.corrected_value
            ef.human_status = "CORRECTED"
        _sync_canonical_document_field(doc, corr.field_name, corr.corrected_value)
        edited_names.append(corr.field_name)
        learned_pairs.append((corr.field_name, corr.corrected_value))

    learned_fields = learn_vendor_corrections(
        db,
        organization_id=actor.organization_id,
        user_id=actor.user_id,
        vendor_gstin=doc.vendor_gstin,
        vendor_name=doc.vendor_name,
        corrections=learned_pairs,
    )

    record_audit_event(
        db,
        event_type="field.edit",
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        resource_type="document",
        resource_id=doc.id,
        request=request,
        metadata={"edited_fields": edited_names, "learned_vendor_fields": learned_fields},
    )
    db.commit()

    return run_validation_pipeline(
        db,
        document_id=doc.id,
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
    )


def submit_review_decision(
    db: Session,
    *,
    document_id: uuid.UUID,
    actor: ActorContext,
    payload: ReviewDecisionRequest,
    request: Request | None = None,
) -> Document:
    """Approve or reject a NEEDS_REVIEW document, enforcing separation of duties."""
    assert actor.user_id is not None
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == actor.organization_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    org = db.get(Organization, actor.organization_id)
    if (
        org is not None
        and org.separation_of_duties
        and doc.uploaded_by is not None
        and doc.uploaded_by == actor.user_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Separation of duties: uploader cannot approve or reject own document",
        )

    try:
        target = assert_valid_transition(doc.status, payload.decision)
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    if target == DocumentStatus.APPROVED:
        pending_step = db.scalar(
            select(ApprovalStep).where(
                ApprovalStep.document_id == doc.id,
                ApprovalStep.organization_id == actor.organization_id,
                ApprovalStep.status == "PENDING",
            )
        )
        if pending_step is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Multi-step approval workflow is active; approve each pending step in order",
            )

    doc.status = target.value
    if target == DocumentStatus.APPROVED:
        doc.approved_by = actor.user_id
        doc.approved_at = datetime.now(UTC)

    fields = list(
        db.scalars(
            select(ExtractedField).where(
                ExtractedField.document_id == doc.id,
                ExtractedField.organization_id == actor.organization_id,
            )
        ).all()
    )
    for f in fields:
        if target == DocumentStatus.APPROVED and f.human_status == "UNREVIEWED":
            f.human_status = "VERIFIED"
        elif target == DocumentStatus.REJECTED and f.human_status == "UNREVIEWED":
            f.human_status = "REJECTED"

    db.add(
        Review(
            id=uuid.uuid4(),
            organization_id=actor.organization_id,
            document_id=doc.id,
            reviewer_id=actor.user_id,
            decision=target.value,
            notes=payload.notes,
        )
    )
    record_audit_event(
        db,
        event_type="document.approve" if target == DocumentStatus.APPROVED else "document.reject",
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        resource_type="document",
        resource_id=doc.id,
        request=request,
        metadata={"notes": payload.notes},
    )
    db.commit()
    return doc


def get_review_history(
    db: Session,
    *,
    document_id: uuid.UUID,
    organization_id: uuid.UUID,
) -> tuple[Document, list[Review], list[FieldCorrection]]:
    """Fetch document, reviews, and immutable field corrections."""
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == organization_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    reviews = list(
        db.scalars(
            select(Review)
            .where(Review.document_id == doc.id, Review.organization_id == organization_id)
            .order_by(desc(Review.created_at))
        ).all()
    )
    corrections = list(
        db.scalars(
            select(FieldCorrection)
            .where(
                FieldCorrection.document_id == doc.id,
                FieldCorrection.organization_id == organization_id,
            )
            .order_by(desc(FieldCorrection.created_at))
        ).all()
    )
    return doc, reviews, corrections


_ROLE_LEVEL: dict[str, int] = {
    "viewer": 0,
    "reviewer": 1,
    "admin": 2,
    "owner": 3,
}


def _get_org_document(
    db: Session, *, document_id: uuid.UUID, organization_id: uuid.UUID
) -> Document:
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == organization_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return doc


def _serialize_comments(
    db: Session, comments: list[DocumentComment]
) -> list[CommentOut]:
    user_ids = {c.author_id for c in comments}
    users_by_id: dict[uuid.UUID, User] = {}
    if user_ids:
        users = list(db.scalars(select(User).where(User.id.in_(user_ids))).all())
        users_by_id = {u.id: u for u in users}
    out: list[CommentOut] = []
    for c in comments:
        author = users_by_id.get(c.author_id)
        out.append(
            CommentOut(
                id=c.id,
                document_id=c.document_id,
                author_id=c.author_id,
                author_name=author.full_name if author else "Unknown User",
                author_email=author.email if author else "",
                parent_comment_id=c.parent_comment_id,
                body=c.body,
                is_resolved=c.is_resolved,
                resolved_by=c.resolved_by,
                resolved_at=c.resolved_at,
                created_at=c.created_at,
            )
        )
    return out


def list_document_comments(
    db: Session,
    *,
    document_id: uuid.UUID,
    organization_id: uuid.UUID,
) -> list[CommentOut]:
    """Return all threaded comments for an organization's document."""
    doc = _get_org_document(db, document_id=document_id, organization_id=organization_id)
    comments = list(
        db.scalars(
            select(DocumentComment)
            .where(
                DocumentComment.document_id == doc.id,
                DocumentComment.organization_id == organization_id,
            )
            .order_by(asc(DocumentComment.created_at))
        ).all()
    )
    return _serialize_comments(db, comments)


def create_document_comment(
    db: Session,
    *,
    document_id: uuid.UUID,
    actor: ActorContext,
    payload: CommentCreateRequest,
    request: Request | None = None,
) -> CommentOut:
    """Create a document comment or threaded reply and record an audit event."""
    assert actor.user_id is not None
    doc = _get_org_document(db, document_id=document_id, organization_id=actor.organization_id)
    body_text = payload.body.strip()
    if not body_text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Comment body cannot be empty",
        )

    if payload.parent_comment_id is not None:
        parent = db.scalar(
            select(DocumentComment).where(
                DocumentComment.id == payload.parent_comment_id,
                DocumentComment.document_id == doc.id,
                DocumentComment.organization_id == actor.organization_id,
            )
        )
        if parent is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Parent comment not found on this document",
            )

    comment = DocumentComment(
        id=uuid.uuid4(),
        organization_id=actor.organization_id,
        document_id=doc.id,
        author_id=actor.user_id,
        parent_comment_id=payload.parent_comment_id,
        body=body_text,
        is_resolved=False,
    )
    db.add(comment)
    record_audit_event(
        db,
        event_type="document.comment",
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        resource_type="document",
        resource_id=doc.id,
        request=request,
        metadata={
            "comment_id": str(comment.id),
            "parent_comment_id": str(payload.parent_comment_id)
            if payload.parent_comment_id
            else None,
        },
    )
    db.commit()
    db.refresh(comment)
    return _serialize_comments(db, [comment])[0]


def resolve_document_comment(
    db: Session,
    *,
    document_id: uuid.UUID,
    comment_id: uuid.UUID,
    actor: ActorContext,
    resolved: bool,
    request: Request | None = None,
) -> CommentOut:
    """Resolve or reopen a comment thread on a document."""
    assert actor.user_id is not None
    doc = _get_org_document(db, document_id=document_id, organization_id=actor.organization_id)
    comment = db.scalar(
        select(DocumentComment).where(
            DocumentComment.id == comment_id,
            DocumentComment.document_id == doc.id,
            DocumentComment.organization_id == actor.organization_id,
        )
    )
    if comment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")

    comment.is_resolved = resolved
    comment.resolved_by = actor.user_id if resolved else None
    comment.resolved_at = datetime.now(UTC) if resolved else None
    record_audit_event(
        db,
        event_type="document.comment_resolve",
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        resource_type="document",
        resource_id=doc.id,
        request=request,
        metadata={"comment_id": str(comment.id), "resolved": resolved},
    )
    db.commit()
    db.refresh(comment)
    return _serialize_comments(db, [comment])[0]


def _serialize_workflow(
    db: Session, doc: Document, steps: list[ApprovalStep]
) -> ApprovalWorkflowOut:
    decider_ids = {s.decided_by for s in steps if s.decided_by is not None}
    emails_by_id: dict[uuid.UUID, str] = {}
    if decider_ids:
        users = list(db.scalars(select(User).where(User.id.in_(decider_ids))).all())
        emails_by_id = {u.id: u.email for u in users}

    current_order: int | None = None
    for s in steps:
        if s.status == "PENDING":
            current_order = s.step_order
            break

    return ApprovalWorkflowOut(
        document_id=doc.id,
        document_status=doc.status,
        steps=[
            ApprovalStepOut(
                id=s.id,
                step_order=s.step_order,
                title=s.title,
                required_role=s.required_role,
                status=s.status,
                decided_by=s.decided_by,
                decided_by_email=emails_by_id.get(s.decided_by) if s.decided_by else None,
                decided_at=s.decided_at,
                notes=s.notes,
                created_at=s.created_at,
            )
            for s in steps
        ],
        current_step_order=current_order,
    )


def get_approval_workflow(
    db: Session,
    *,
    document_id: uuid.UUID,
    organization_id: uuid.UUID,
) -> ApprovalWorkflowOut:
    """Return ordered multi-step approval workflow for a document."""
    doc = _get_org_document(db, document_id=document_id, organization_id=organization_id)
    steps = list(
        db.scalars(
            select(ApprovalStep)
            .where(
                ApprovalStep.document_id == doc.id,
                ApprovalStep.organization_id == organization_id,
            )
            .order_by(asc(ApprovalStep.step_order))
        ).all()
    )
    return _serialize_workflow(db, doc, steps)


def configure_approval_workflow(
    db: Session,
    *,
    document_id: uuid.UUID,
    actor: ActorContext,
    payload: ApprovalWorkflowConfigRequest,
    request: Request | None = None,
) -> ApprovalWorkflowOut:
    """Create or replace pending multi-step approval workflow for a document."""
    assert actor.user_id is not None
    doc = _get_org_document(db, document_id=document_id, organization_id=actor.organization_id)
    if doc.status in {DocumentStatus.APPROVED.value, DocumentStatus.REJECTED.value}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot configure approval steps once document is {doc.status}",
        )

    existing = list(
        db.scalars(
            select(ApprovalStep).where(
                ApprovalStep.document_id == doc.id,
                ApprovalStep.organization_id == actor.organization_id,
            )
        ).all()
    )
    if any(s.status != "PENDING" for s in existing):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot replace approval workflow after a step has already been decided",
        )

    db.execute(
        delete(ApprovalStep).where(
            ApprovalStep.document_id == doc.id,
            ApprovalStep.organization_id == actor.organization_id,
        )
    )
    db.flush()

    created: list[ApprovalStep] = []
    for idx, step_in in enumerate(payload.steps, start=1):
        step = ApprovalStep(
            id=uuid.uuid4(),
            organization_id=actor.organization_id,
            document_id=doc.id,
            step_order=idx,
            title=step_in.title.strip(),
            required_role=step_in.required_role,
            status="PENDING",
        )
        db.add(step)
        created.append(step)

    record_audit_event(
        db,
        event_type="approval_workflow.configure",
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        resource_type="document",
        resource_id=doc.id,
        request=request,
        metadata={"step_count": len(created)},
    )
    db.commit()
    for s in created:
        db.refresh(s)
    return _serialize_workflow(db, doc, created)


def submit_approval_step_decision(
    db: Session,
    *,
    document_id: uuid.UUID,
    step_id: uuid.UUID,
    actor: ActorContext,
    payload: ApprovalStepDecisionRequest,
    request: Request | None = None,
) -> ApprovalWorkflowOut:
    """Approve or reject the active approval step, finalizing the document when complete."""
    assert actor.user_id is not None
    doc = _get_org_document(db, document_id=document_id, organization_id=actor.organization_id)
    if doc.status != DocumentStatus.NEEDS_REVIEW.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Document must be in NEEDS_REVIEW to decide approval steps "
                f"(currently {doc.status})"
            ),
        )

    org = db.get(Organization, actor.organization_id)
    if (
        org is not None
        and org.separation_of_duties
        and doc.uploaded_by is not None
        and doc.uploaded_by == actor.user_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Separation of duties: uploader cannot approve or reject own document",
        )

    steps = list(
        db.scalars(
            select(ApprovalStep)
            .where(
                ApprovalStep.document_id == doc.id,
                ApprovalStep.organization_id == actor.organization_id,
            )
            .order_by(asc(ApprovalStep.step_order))
        ).all()
    )
    target_step = next((s for s in steps if s.id == step_id), None)
    if target_step is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval step not found")

    if target_step.status != "PENDING":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval step {target_step.step_order} is already {target_step.status}",
        )

    first_pending = next((s for s in steps if s.status == "PENDING"), None)
    if first_pending is not None and first_pending.id != target_step.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Step {first_pending.step_order} ({first_pending.title}) must be decided first",
        )

    actor_level = _ROLE_LEVEL.get(actor.role, 0)
    required_level = _ROLE_LEVEL.get(target_step.required_role, 99)
    if actor_level < required_level:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Step requires role '{target_step.required_role}' or higher",
        )

    now = datetime.now(UTC)
    target_step.status = payload.decision
    target_step.decided_by = actor.user_id
    target_step.decided_at = now
    target_step.notes = payload.notes

    record_audit_event(
        db,
        event_type=(
            "approval_step.approve" if payload.decision == "APPROVED" else "approval_step.reject"
        ),
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        resource_type="document",
        resource_id=doc.id,
        request=request,
        metadata={
            "step_id": str(target_step.id),
            "step_order": target_step.step_order,
            "title": target_step.title,
            "notes": payload.notes,
        },
    )

    all_approved = all(s.status == "APPROVED" for s in steps)
    if payload.decision == "REJECTED" or all_approved:
        final_status = (
            DocumentStatus.REJECTED if payload.decision == "REJECTED" else DocumentStatus.APPROVED
        )
        doc.status = final_status.value
        if final_status == DocumentStatus.APPROVED:
            doc.approved_by = actor.user_id
            doc.approved_at = now

        fields = list(
            db.scalars(
                select(ExtractedField).where(
                    ExtractedField.document_id == doc.id,
                    ExtractedField.organization_id == actor.organization_id,
                )
            ).all()
        )
        for f in fields:
            if final_status == DocumentStatus.APPROVED and f.human_status == "UNREVIEWED":
                f.human_status = "VERIFIED"
            elif final_status == DocumentStatus.REJECTED and f.human_status == "UNREVIEWED":
                f.human_status = "REJECTED"

        db.add(
            Review(
                id=uuid.uuid4(),
                organization_id=actor.organization_id,
                document_id=doc.id,
                reviewer_id=actor.user_id,
                decision=final_status.value,
                notes=(
                    payload.notes
                    or f"Completed step {target_step.step_order}: {target_step.title}"
                ),
            )
        )
        record_audit_event(
            db,
            event_type=(
                "document.approve" if final_status == DocumentStatus.APPROVED else "document.reject"
            ),
            organization_id=actor.organization_id,
            actor_user_id=actor.user_id,
            resource_type="document",
            resource_id=doc.id,
            request=request,
            metadata={"via": "approval_workflow", "notes": payload.notes},
        )

    db.commit()
    return _serialize_workflow(db, doc, steps)
