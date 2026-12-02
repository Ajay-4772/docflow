"""Validation pipeline: persists ValidationResult rows and routes document status."""

import uuid
from decimal import Decimal, InvalidOperation

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.rls import set_rls_org_context
from app.models.document import Document
from app.models.extraction import ExtractedField, LineItem
from app.models.identity import Organization
from app.models.validation import ValidationResult
from app.modules.audit.service import record_audit_event
from app.modules.documents.state_machine import DocumentStatus, assert_valid_transition
from app.modules.validation.engine import (
    FieldSignal,
    LineItemInput,
    ValidationInput,
    run_deterministic_validation,
    should_auto_approve,
)


def _dec(val: str | None) -> Decimal | None:
    if not val:
        return None
    try:
        return Decimal(val.replace(",", "").strip())
    except InvalidOperation:
        return None


def run_validation_pipeline(
    db: Session,
    *,
    document_id: uuid.UUID,
    organization_id: uuid.UUID,
    actor_user_id: uuid.UUID | None = None,
) -> Document:
    """Run deterministic validation on an EXTRACTION_COMPLETED (or NEEDS_REVIEW) document."""
    set_rls_org_context(db, organization_id)
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == organization_id,
        )
    )
    if doc is None:
        raise ValueError(f"Document {document_id} not found for org {organization_id}")

    org = db.get(Organization, organization_id)
    if org is None:
        raise ValueError(f"Organization {organization_id} not found")

    if doc.status == DocumentStatus.EXTRACTION_COMPLETED.value:
        assert_valid_transition(doc.status, DocumentStatus.VALIDATING.value)
        doc.status = DocumentStatus.VALIDATING.value
        db.flush()

    fields = list(
        db.scalars(
            select(ExtractedField).where(
                ExtractedField.document_id == doc.id,
                ExtractedField.organization_id == organization_id,
            )
        ).all()
    )
    field_by_name = {f.field_name: f for f in fields}

    line_items = list(
        db.scalars(
            select(LineItem)
            .where(
                LineItem.document_id == doc.id,
                LineItem.organization_id == organization_id,
            )
            .order_by(LineItem.line_index)
        ).all()
    )

    # Check business-key duplicate (vendor + invoice_number + invoice_date + total_amount)
    is_biz_dup = False
    if doc.invoice_number and doc.invoice_date and doc.total_amount is not None:
        dup_stmt = (
            select(Document.id)
            .where(
                Document.organization_id == organization_id,
                Document.id != doc.id,
                Document.invoice_number == doc.invoice_number,
                Document.invoice_date == doc.invoice_date,
                Document.total_amount == doc.total_amount,
            )
            .limit(1)
        )
        if doc.vendor_gstin:
            dup_stmt = dup_stmt.where(Document.vendor_gstin == doc.vendor_gstin)
        elif doc.vendor_name:
            dup_stmt = dup_stmt.where(Document.vendor_name == doc.vendor_name)
        is_biz_dup = db.scalar(dup_stmt) is not None

    def _fval(name: str) -> str | None:
        f = field_by_name.get(name)
        return f.field_value if f else None

    val_input = ValidationInput(
        vendor_name=doc.vendor_name,
        vendor_gstin=doc.vendor_gstin,
        buyer_gstin=_fval("buyer_gstin"),
        invoice_number=doc.invoice_number,
        invoice_date=doc.invoice_date,
        due_date=doc.due_date,
        place_of_supply=_fval("place_of_supply"),
        currency=doc.currency,
        subtotal_amount=doc.subtotal_amount,
        discount_amount=_dec(_fval("discount_amount")),
        cgst_amount=_dec(_fval("cgst_amount")),
        sgst_amount=_dec(_fval("sgst_amount")),
        igst_amount=_dec(_fval("igst_amount")),
        tax_amount=doc.tax_amount,
        total_amount=doc.total_amount,
        rounding_tolerance=org.rounding_tolerance,
        is_file_duplicate=doc.duplicate_of_document_id is not None,
        is_business_key_duplicate=is_biz_dup,
        fields=tuple(
            FieldSignal(
                field_name=f.field_name,
                field_value=f.field_value,
                evidence_text=f.evidence_text,
                ocr_confidence=f.ocr_confidence,
                model_confidence=f.model_confidence,
            )
            for f in fields
        ),
        line_items=tuple(
            LineItemInput(
                line_index=li.line_index,
                hsn_sac=li.hsn_sac,
                taxable_value=li.taxable_value,
                cgst_rate=li.cgst_rate,
                cgst_amount=li.cgst_amount,
                sgst_rate=li.sgst_rate,
                sgst_amount=li.sgst_amount,
                igst_rate=li.igst_rate,
                igst_amount=li.igst_amount,
                total_amount=li.total_amount,
            )
            for li in line_items
        ),
    )

    outcomes = run_deterministic_validation(val_input)

    # Replace previous validation results on re-run
    db.execute(delete(ValidationResult).where(ValidationResult.document_id == doc.id))
    db.flush()

    failed_errors_by_field: set[str] = set()
    failed_warnings_by_field: set[str] = set()
    for o in outcomes:
        db.add(
            ValidationResult(
                id=uuid.uuid4(),
                organization_id=organization_id,
                document_id=doc.id,
                rule_id=o.rule_id,
                field_name=o.field_name,
                severity=o.severity,
                passed=o.passed,
                message=o.message,
                details=o.details,
            )
        )
        if not o.passed and o.field_name:
            if o.severity == "ERROR":
                failed_errors_by_field.add(o.field_name)
            elif o.severity == "WARNING":
                failed_warnings_by_field.add(o.field_name)

    for f in fields:
        if f.field_name in failed_errors_by_field:
            f.validation_status = "FAIL"
        elif f.field_name in failed_warnings_by_field:
            f.validation_status = "WARN"
        else:
            f.validation_status = "PASS"

    auto_approved = should_auto_approve(
        outcomes, auto_approve_enabled=org.auto_approve_enabled
    )
    if doc.status == DocumentStatus.VALIDATING.value:
        doc.status = (
            DocumentStatus.APPROVED.value
            if auto_approved
            else DocumentStatus.NEEDS_REVIEW.value
        )

    failed_count = sum(1 for o in outcomes if not o.passed)
    record_audit_event(
        db,
        event_type="document.validated",
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        resource_type="document",
        resource_id=doc.id,
        metadata={
            "total_rules": len(outcomes),
            "failed_rules": failed_count,
            "routed_status": doc.status,
            "auto_approved": auto_approved,
        },
    )
    db.commit()
    db.refresh(doc)
    return doc
