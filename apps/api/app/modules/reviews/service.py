"""Human-in-the-loop review, immutable correction history, and separation of duties."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.extraction import ExtractedField
from app.models.identity import Organization
from app.models.review import FieldCorrection, Review
from app.modules.audit.service import record_audit_event
from app.modules.auth.deps import ActorContext
from app.modules.documents.state_machine import (
    DocumentStatus,
    InvalidStateTransitionError,
    assert_valid_transition,
)
from app.modules.reviews.schemas import (
    ReviewDecisionRequest,
    SaveCorrectionsRequest,
)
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

    record_audit_event(
        db,
        event_type="field.edit",
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        resource_type="document",
        resource_id=doc.id,
        request=request,
        metadata={"edited_fields": edited_names},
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
    db.refresh(doc)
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
