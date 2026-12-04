"""Extraction pipeline: runs LLM extraction, matches evidence, and persists results."""

import logging
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.rls import set_rls_org_context
from app.core.storage import StorageProvider
from app.models.document import Document
from app.models.extraction import ExtractedField, ExtractionRun, LineItem
from app.models.ocr import DocumentPage, OcrResult
from app.modules.audit.service import record_audit_event
from app.modules.documents.state_machine import DocumentStatus, assert_valid_transition
from app.modules.extraction.evidence import OcrCandidate, match_evidence
from app.modules.extraction.provider import (
    ExtractionProvider,
    ExtractionProviderError,
    ExtractionStrategy,
)
from app.modules.reviews.vendor_memory import load_vendor_memory_map

logger = logging.getLogger(__name__)

HEADER_FIELDS = (
    "vendor_name",
    "vendor_gstin",
    "buyer_name",
    "buyer_gstin",
    "invoice_number",
    "invoice_date",
    "due_date",
    "place_of_supply",
    "currency",
    "irn",
    "subtotal_amount",
    "discount_amount",
    "cgst_amount",
    "sgst_amount",
    "igst_amount",
    "tax_amount",
    "total_amount",
)


def _safe_decimal(val: str | None) -> Decimal | None:
    if not val:
        return None
    cleaned = val.replace(",", "").replace("₹", "").strip()
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _safe_date(val: str | None) -> date | None:
    if not val:
        return None
    try:
        return date.fromisoformat(val.strip()[:10])
    except ValueError:
        return None


def run_extraction_pipeline(
    db: Session,
    storage: StorageProvider,
    provider: ExtractionProvider,
    *,
    document_id: uuid.UUID,
    organization_id: uuid.UUID,
    strategy: ExtractionStrategy = ExtractionStrategy.HYBRID,
) -> Document:
    """Execute LLM extraction for an OCR_COMPLETED document and persist evidence-linked fields."""
    set_rls_org_context(db, organization_id)
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == organization_id,
        )
    )
    if doc is None:
        raise ValueError(f"Document {document_id} not found for org {organization_id}")

    if doc.status == DocumentStatus.EXTRACTION_COMPLETED.value:
        return doc

    assert_valid_transition(doc.status, DocumentStatus.EXTRACTION_COMPLETED.value)

    pages = list(
        db.scalars(
            select(DocumentPage)
            .where(
                DocumentPage.document_id == doc.id,
                DocumentPage.organization_id == organization_id,
            )
            .order_by(DocumentPage.page_number)
        ).all()
    )
    page_num_by_id = {p.id: p.page_number for p in pages}

    ocr_rows = list(
        db.scalars(
            select(OcrResult)
            .where(
                OcrResult.document_id == doc.id,
                OcrResult.organization_id == organization_id,
            )
            .order_by(OcrResult.block_index)
        ).all()
    )

    ocr_text_by_page: dict[int, list[str]] = {}
    candidates: list[OcrCandidate] = []
    for row in ocr_rows:
        p_num = page_num_by_id.get(row.document_page_id, 1)
        ocr_text_by_page.setdefault(p_num, []).append(row.text)
        candidates.append(
            OcrCandidate(
                page_number=p_num,
                text=row.text,
                bbox=row.bbox,
                confidence=row.confidence,
            )
        )
    joined_ocr = {p: "\n".join(lines) for p, lines in ocr_text_by_page.items()}

    page_images: list[bytes] = []
    if strategy in {ExtractionStrategy.VISION_LLM, ExtractionStrategy.HYBRID}:
        for p in pages:
            page_images.append(storage.get_bytes(p.render_storage_key))

    try:
        output = provider.extract(
            strategy=strategy,
            ocr_text_by_page=joined_ocr,
            page_images=page_images,
        )
    except ExtractionProviderError as exc:
        logger.warning("Extraction provider failed for document %s: %s", document_id, exc)
        db.add(
            ExtractionRun(
                id=uuid.uuid4(),
                organization_id=organization_id,
                document_id=doc.id,
                strategy=strategy.value,
                provider=provider.provider_name,
                model=provider.model_name,
                prompt_version="v1.0.0",
                status="FAILED",
                error_message=str(exc)[:500],
            )
        )
        doc.status = DocumentStatus.FAILED.value
        doc.error_code = "EXTRACTION_FAILED"
        doc.error_message = str(exc)[:500]
        db.commit()
        return doc

    # Idempotent cleanup of prior extracted fields / line items on retry
    db.execute(delete(ExtractedField).where(ExtractedField.document_id == doc.id))
    db.execute(delete(LineItem).where(LineItem.document_id == doc.id))
    db.flush()

    run = ExtractionRun(
        id=uuid.uuid4(),
        organization_id=organization_id,
        document_id=doc.id,
        strategy=strategy.value,
        provider=output.provider,
        model=output.model,
        prompt_version=output.prompt_version,
        input_tokens=output.input_tokens,
        output_tokens=output.output_tokens,
        cost_usd=output.cost_usd,
        latency_ms=output.latency_ms,
        raw_response_json=output.raw_response_json,
        status="SUCCESS",
    )
    db.add(run)
    db.flush()

    conf_map = {
        item.field_name: Decimal(str(round(item.confidence, 4)))
        for item in output.data.field_confidences
    }
    method_label = "embedded_text" if doc.is_digital_pdf else strategy.value

    vendor_memories = load_vendor_memory_map(
        db,
        organization_id=organization_id,
        vendor_gstin=output.data.vendor_gstin,
        vendor_name=output.data.vendor_name,
    )
    applied_memory_fields: list[str] = []
    effective_values: dict[str, str | None] = {}

    for field_name in HEADER_FIELDS:
        raw_val = getattr(output.data, field_name)
        str_val = str(raw_val) if raw_val is not None else None
        mem = vendor_memories.get(field_name)
        if mem is not None:
            str_val = mem.learned_value
            mem.applied_count += 1
            applied_memory_fields.append(field_name)
        effective_values[field_name] = str_val
        ev = match_evidence(str_val, candidates)
        db.add(
            ExtractedField(
                id=uuid.uuid4(),
                organization_id=organization_id,
                document_id=doc.id,
                extraction_run_id=run.id,
                field_name=field_name,
                field_value=str_val,
                evidence_text=ev.evidence_text if ev else None,
                page_number=ev.page_number if ev else None,
                bbox=ev.bbox if ev else None,
                method=method_label,
                ocr_confidence=ev.ocr_confidence if ev else None,
                model_confidence=conf_map.get(field_name),
                validation_status="PENDING",
                human_status="UNREVIEWED",
            )
        )

    for idx, item in enumerate(output.data.line_items):
        ev = match_evidence(item.description or item.total_amount, candidates)
        db.add(
            LineItem(
                id=uuid.uuid4(),
                organization_id=organization_id,
                document_id=doc.id,
                line_index=idx,
                description=item.description,
                hsn_sac=item.hsn_sac[:8] if item.hsn_sac else None,
                quantity=_safe_decimal(item.quantity),
                unit_price=_safe_decimal(item.unit_price),
                discount_amount=_safe_decimal(item.discount_amount) or Decimal("0"),
                taxable_value=_safe_decimal(item.taxable_value),
                cgst_rate=_safe_decimal(item.cgst_rate),
                cgst_amount=_safe_decimal(item.cgst_amount),
                sgst_rate=_safe_decimal(item.sgst_rate),
                sgst_amount=_safe_decimal(item.sgst_amount),
                igst_rate=_safe_decimal(item.igst_rate),
                igst_amount=_safe_decimal(item.igst_amount),
                total_amount=_safe_decimal(item.total_amount),
                page_number=ev.page_number if ev else None,
                bbox=ev.bbox if ev else None,
                ocr_confidence=ev.ocr_confidence if ev else None,
                model_confidence=(
                    Decimal(str(round(item.model_confidence, 4)))
                    if item.model_confidence is not None
                    else None
                ),
            )
        )

    # Update canonical summary fields on Document (incorporating learned vendor memory)
    doc.vendor_name = effective_values.get("vendor_name")
    gstin_val = effective_values.get("vendor_gstin")
    doc.vendor_gstin = gstin_val[:15] if gstin_val else None
    doc.invoice_number = effective_values.get("invoice_number")
    doc.invoice_date = _safe_date(effective_values.get("invoice_date"))
    doc.due_date = _safe_date(effective_values.get("due_date"))
    doc.currency = (effective_values.get("currency") or "INR")[:3].upper()
    doc.subtotal_amount = _safe_decimal(effective_values.get("subtotal_amount"))
    doc.tax_amount = _safe_decimal(effective_values.get("tax_amount"))
    doc.total_amount = _safe_decimal(effective_values.get("total_amount"))
    doc.status = DocumentStatus.EXTRACTION_COMPLETED.value

    record_audit_event(
        db,
        event_type="document.extraction_completed",
        organization_id=organization_id,
        resource_type="document",
        resource_id=doc.id,
        metadata={
            "strategy": strategy.value,
            "provider": output.provider,
            "model": output.model,
            "cost_usd": str(output.cost_usd),
            "latency_ms": output.latency_ms,
            "vendor_memory_applied": applied_memory_fields,
        },
    )
    db.commit()
    return doc
