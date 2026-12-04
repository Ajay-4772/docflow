"""Export service for canonical JSON, CSV, and Tally Prime XML invoice exports."""

import csv
import io
import uuid
import xml.etree.ElementTree as ET
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.extraction import ExtractedField, ExtractionRun, LineItem
from app.models.validation import ValidationResult
from app.modules.audit.service import record_audit_event

EXPORTABLE_STATUSES = {
    "EXTRACTION_COMPLETED",
    "VALIDATING",
    "NEEDS_REVIEW",
    "APPROVED",
}


def _safe_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula prefixes on text cells."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        # Allow negative numbers like -123.45 without quoting
        try:
            Decimal(text)
            return text
        except Exception:
            return f"'{text}"
    return text


def _get_exportable_document(
    db: Session,
    organization_id: uuid.UUID,
    document_id: uuid.UUID,
) -> Document:
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == organization_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    if doc.status not in EXPORTABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Document in status '{doc.status}' is not ready for export",
        )
    return doc


def _load_document_details(
    db: Session,
    organization_id: uuid.UUID,
    document_id: uuid.UUID,
) -> tuple[
    Document,
    ExtractionRun | None,
    list[ExtractedField],
    list[LineItem],
    list[ValidationResult],
]:
    doc = _get_exportable_document(db, organization_id, document_id)
    latest_run = db.scalar(
        select(ExtractionRun)
        .where(
            ExtractionRun.organization_id == organization_id,
            ExtractionRun.document_id == document_id,
        )
        .order_by(ExtractionRun.created_at.desc())
        .limit(1)
    )
    fields = list(
        db.scalars(
            select(ExtractedField)
            .where(
                ExtractedField.organization_id == organization_id,
                ExtractedField.document_id == document_id,
            )
            .order_by(ExtractedField.field_name.asc())
        ).all()
    )
    line_items = list(
        db.scalars(
            select(LineItem)
            .where(
                LineItem.organization_id == organization_id,
                LineItem.document_id == document_id,
            )
            .order_by(LineItem.line_index.asc())
        ).all()
    )
    validations = list(
        db.scalars(
            select(ValidationResult)
            .where(
                ValidationResult.organization_id == organization_id,
                ValidationResult.document_id == document_id,
            )
            .order_by(ValidationResult.rule_id.asc())
        ).all()
    )
    return doc, latest_run, fields, line_items, validations


def build_json_export(
    db: Session,
    organization_id: uuid.UUID,
    document_id: uuid.UUID,
    actor_user_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Build canonical JSON export payload for a processed document."""
    doc, latest_run, fields, line_items, validations = _load_document_details(
        db, organization_id, document_id
    )
    payload: dict[str, Any] = {
        "document_id": str(doc.id),
        "organization_id": str(doc.organization_id),
        "original_filename": doc.original_filename,
        "status": doc.status,
        "invoice": {
            "vendor_name": doc.vendor_name,
            "vendor_gstin": doc.vendor_gstin,
            "invoice_number": doc.invoice_number,
            "invoice_date": doc.invoice_date.isoformat() if doc.invoice_date else None,
            "due_date": doc.due_date.isoformat() if doc.due_date else None,
            "currency": doc.currency,
            "subtotal_amount": (
                str(doc.subtotal_amount) if doc.subtotal_amount is not None else None
            ),
            "tax_amount": str(doc.tax_amount) if doc.tax_amount is not None else None,
            "total_amount": str(doc.total_amount) if doc.total_amount is not None else None,
        },
        "extraction_run": (
            {
                "id": str(latest_run.id),
                "strategy": latest_run.strategy,
                "provider": latest_run.provider,
                "model": latest_run.model,
                "prompt_version": latest_run.prompt_version,
            }
            if latest_run
            else None
        ),
        "fields": [
            {
                "field_name": f.field_name,
                "field_value": f.field_value,
                "method": f.method,
                "ocr_confidence": str(f.ocr_confidence) if f.ocr_confidence is not None else None,
                "model_confidence": (
                    str(f.model_confidence) if f.model_confidence is not None else None
                ),
                "validation_status": f.validation_status,
                "human_status": f.human_status,
                "evidence_text": f.evidence_text,
                "page_number": f.page_number,
            }
            for f in fields
        ],
        "line_items": [
            {
                "line_index": item.line_index,
                "description": item.description,
                "hsn_sac": item.hsn_sac,
                "quantity": str(item.quantity) if item.quantity is not None else None,
                "unit_price": str(item.unit_price) if item.unit_price is not None else None,
                "discount_amount": str(item.discount_amount),
                "taxable_value": (
                    str(item.taxable_value) if item.taxable_value is not None else None
                ),
                "cgst_rate": str(item.cgst_rate) if item.cgst_rate is not None else None,
                "cgst_amount": str(item.cgst_amount) if item.cgst_amount is not None else None,
                "sgst_rate": str(item.sgst_rate) if item.sgst_rate is not None else None,
                "sgst_amount": str(item.sgst_amount) if item.sgst_amount is not None else None,
                "igst_rate": str(item.igst_rate) if item.igst_rate is not None else None,
                "igst_amount": str(item.igst_amount) if item.igst_amount is not None else None,
                "total_amount": str(item.total_amount) if item.total_amount is not None else None,
            }
            for item in line_items
        ],
        "validation": {
            "passed_count": sum(1 for v in validations if v.passed),
            "failed_count": sum(1 for v in validations if not v.passed),
            "results": [
                {
                    "rule_id": v.rule_id,
                    "field_name": v.field_name,
                    "severity": v.severity,
                    "passed": v.passed,
                    "message": v.message,
                }
                for v in validations
            ],
        },
    }
    record_audit_event(
        db,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        event_type="document.exported",
        resource_type="document",
        resource_id=doc.id,
        metadata={"format": "json"},
    )
    db.commit()
    return payload


def build_csv_export(
    db: Session,
    organization_id: uuid.UUID,
    document_id: uuid.UUID,
    actor_user_id: uuid.UUID | None = None,
) -> str:
    """Build CSV export with invoice header + line items."""
    doc, _, _, line_items, _ = _load_document_details(db, organization_id, document_id)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "document_id",
            "status",
            "vendor_name",
            "vendor_gstin",
            "invoice_number",
            "invoice_date",
            "due_date",
            "currency",
            "subtotal_amount",
            "tax_amount",
            "invoice_total_amount",
            "line_index",
            "description",
            "hsn_sac",
            "quantity",
            "unit_price",
            "taxable_value",
            "cgst_amount",
            "sgst_amount",
            "igst_amount",
            "line_total_amount",
        ]
    )
    base_cols = [
        str(doc.id),
        doc.status,
        _safe_csv_cell(doc.vendor_name),
        _safe_csv_cell(doc.vendor_gstin),
        _safe_csv_cell(doc.invoice_number),
        doc.invoice_date.isoformat() if doc.invoice_date else "",
        doc.due_date.isoformat() if doc.due_date else "",
        doc.currency,
        str(doc.subtotal_amount or ""),
        str(doc.tax_amount or ""),
        str(doc.total_amount or ""),
    ]
    if line_items:
        for item in line_items:
            writer.writerow(
                base_cols
                + [
                    item.line_index,
                    _safe_csv_cell(item.description),
                    _safe_csv_cell(item.hsn_sac),
                    str(item.quantity or ""),
                    str(item.unit_price or ""),
                    str(item.taxable_value or ""),
                    str(item.cgst_amount or ""),
                    str(item.sgst_amount or ""),
                    str(item.igst_amount or ""),
                    str(item.total_amount or ""),
                ]
            )
    else:
        writer.writerow(base_cols + ["", "", "", "", "", "", "", "", "", ""])

    record_audit_event(
        db,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        event_type="document.exported",
        resource_type="document",
        resource_id=doc.id,
        metadata={"format": "csv"},
    )
    db.commit()
    return output.getvalue()


def build_tally_xml_export(
    db: Session,
    organization_id: uuid.UUID,
    document_id: uuid.UUID,
    actor_user_id: uuid.UUID | None = None,
) -> str:
    """Build Tally Prime / ERP 9 XML Purchase Voucher payload."""
    doc, _, _, line_items, _ = _load_document_details(db, organization_id, document_id)

    voucher_date = (doc.invoice_date or doc.created_at.date()).strftime("%Y%m%d")
    party_name = doc.vendor_name or "Sundry Creditor"
    voucher_number = doc.invoice_number or str(doc.id)[:8]
    total_amt = doc.total_amount or Decimal("0.00")
    subtotal_amt = doc.subtotal_amount or total_amt
    tax_amt = doc.tax_amount or (total_amt - subtotal_amt)

    cgst_total = sum(((item.cgst_amount or Decimal("0")) for item in line_items), Decimal("0"))
    sgst_total = sum(((item.sgst_amount or Decimal("0")) for item in line_items), Decimal("0"))
    igst_total = sum(((item.igst_amount or Decimal("0")) for item in line_items), Decimal("0"))

    envelope = ET.Element("ENVELOPE")
    header = ET.SubElement(envelope, "HEADER")
    ET.SubElement(header, "TALLYREQUEST").text = "Import Data"

    body = ET.SubElement(envelope, "BODY")
    import_data = ET.SubElement(body, "IMPORTDATA")
    req_desc = ET.SubElement(import_data, "REQUESTDESC")
    ET.SubElement(req_desc, "REPORTNAME").text = "Vouchers"
    req_data = ET.SubElement(import_data, "REQUESTDATA")

    tally_msg = ET.SubElement(req_data, "TALLYMESSAGE", {"xmlns:UDF": "TallyUDF"})
    voucher = ET.SubElement(
        tally_msg,
        "VOUCHER",
        {"VCHTYPE": "Purchase", "ACTION": "Create", "OBJVIEW": "Accounting Voucher View"},
    )
    ET.SubElement(voucher, "DATE").text = voucher_date
    ET.SubElement(voucher, "VOUCHERTYPENAME").text = "Purchase"
    ET.SubElement(voucher, "VOUCHERNUMBER").text = voucher_number
    ET.SubElement(voucher, "PARTYLEDGERNAME").text = party_name
    if doc.vendor_gstin:
        ET.SubElement(voucher, "PARTYGSTIN").text = doc.vendor_gstin
    ET.SubElement(voucher, "NARRATION").text = (
        f"Vorzon Docs export for {doc.original_filename} ({doc.status})"
    )

    def _add_ledger_entry(ledger_name: str, amount: Decimal, is_deemed_positive: bool) -> None:
        entry = ET.SubElement(voucher, "ALLLEDGERENTRIES.LIST")
        ET.SubElement(entry, "LEDGERNAME").text = ledger_name
        ET.SubElement(entry, "ISDEEMEDPOSITIVE").text = "Yes" if is_deemed_positive else "No"
        # Tally convention: Debit (Yes) is negative, Credit (No) is positive
        signed_amount = -abs(amount) if is_deemed_positive else abs(amount)
        ET.SubElement(entry, "AMOUNT").text = f"{signed_amount:.2f}"

    # Credit party for full invoice total
    _add_ledger_entry(party_name, total_amt, is_deemed_positive=False)
    # Debit purchase ledger for taxable subtotal
    _add_ledger_entry("Purchase Account", subtotal_amt, is_deemed_positive=True)

    if cgst_total > 0 or sgst_total > 0 or igst_total > 0:
        if cgst_total > 0:
            _add_ledger_entry("Input CGST", cgst_total, is_deemed_positive=True)
        if sgst_total > 0:
            _add_ledger_entry("Input SGST", sgst_total, is_deemed_positive=True)
        if igst_total > 0:
            _add_ledger_entry("Input IGST", igst_total, is_deemed_positive=True)
    elif tax_amt > 0:
        _add_ledger_entry("Input GST", tax_amt, is_deemed_positive=True)

    xml_str = ET.tostring(envelope, encoding="unicode", xml_declaration=True)
    record_audit_event(
        db,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        event_type="document.exported",
        resource_type="document",
        resource_id=doc.id,
        metadata={"format": "tally_xml"},
    )
    db.commit()
    return xml_str


def build_batch_csv_export(
    db: Session,
    organization_id: uuid.UUID,
    status_filter: str | None = None,
    actor_user_id: uuid.UUID | None = None,
) -> str:
    """Build organization-wide summary CSV export for documents."""
    stmt = (
        select(Document)
        .where(Document.organization_id == organization_id)
        .order_by(Document.created_at.desc())
    )
    if status_filter:
        stmt = stmt.where(Document.status == status_filter)
    docs = list(db.scalars(stmt).all())

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "document_id",
            "original_filename",
            "status",
            "vendor_name",
            "vendor_gstin",
            "invoice_number",
            "invoice_date",
            "due_date",
            "currency",
            "subtotal_amount",
            "tax_amount",
            "total_amount",
            "created_at",
        ]
    )
    for doc in docs:
        writer.writerow(
            [
                str(doc.id),
                _safe_csv_cell(doc.original_filename),
                doc.status,
                _safe_csv_cell(doc.vendor_name),
                _safe_csv_cell(doc.vendor_gstin),
                _safe_csv_cell(doc.invoice_number),
                doc.invoice_date.isoformat() if doc.invoice_date else "",
                doc.due_date.isoformat() if doc.due_date else "",
                doc.currency,
                str(doc.subtotal_amount or ""),
                str(doc.tax_amount or ""),
                str(doc.total_amount or ""),
                doc.created_at.isoformat(),
            ]
        )

    record_audit_event(
        db,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        event_type="document.batch_exported",
        resource_type="organization",
        resource_id=organization_id,
        metadata={"format": "csv", "count": len(docs), "status_filter": status_filter},
    )
    db.commit()
    return output.getvalue()
