"""Pure Python deterministic invoice validation engine (Decimal-only)."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from app.modules.validation.gst import (
    STANDARD_GST_SLABS,
    extract_state_code,
    is_valid_hsn_sac,
    validate_gstin,
)

DEFAULT_OCR_CONFIDENCE_THRESHOLD = Decimal("0.7500")
DEFAULT_MODEL_CONFIDENCE_THRESHOLD = Decimal("0.8000")


@dataclass(frozen=True)
class ValidationOutcome:
    """Single deterministic rule check outcome."""

    rule_id: str
    field_name: str | None
    severity: str  # INFO | WARNING | ERROR
    passed: bool
    message: str
    details: dict[str, Any] | None = None


@dataclass(frozen=True)
class FieldSignal:
    """Extracted field value and separate trust signals."""

    field_name: str
    field_value: str | None
    evidence_text: str | None
    ocr_confidence: Decimal | None
    model_confidence: Decimal | None


@dataclass(frozen=True)
class LineItemInput:
    """Line item inputs for deterministic validation."""

    line_index: int
    hsn_sac: str | None
    taxable_value: Decimal | None
    cgst_rate: Decimal | None
    cgst_amount: Decimal | None
    sgst_rate: Decimal | None
    sgst_amount: Decimal | None
    igst_rate: Decimal | None
    igst_amount: Decimal | None
    total_amount: Decimal | None


@dataclass(frozen=True)
class ValidationInput:
    """Complete deterministic validation input for an invoice."""

    vendor_name: str | None
    vendor_gstin: str | None
    buyer_gstin: str | None
    invoice_number: str | None
    invoice_date: date | None
    due_date: date | None
    place_of_supply: str | None
    currency: str | None
    subtotal_amount: Decimal | None
    discount_amount: Decimal | None
    cgst_amount: Decimal | None
    sgst_amount: Decimal | None
    igst_amount: Decimal | None
    tax_amount: Decimal | None
    total_amount: Decimal | None
    rounding_tolerance: Decimal
    is_file_duplicate: bool
    is_business_key_duplicate: bool
    fields: tuple[FieldSignal, ...]
    line_items: tuple[LineItemInput, ...]
    ocr_threshold: Decimal = DEFAULT_OCR_CONFIDENCE_THRESHOLD
    model_threshold: Decimal = DEFAULT_MODEL_CONFIDENCE_THRESHOLD
    today: date | None = None


def _d(val: str | None) -> Decimal | None:
    if not val:
        return None
    try:
        return Decimal(val.replace(",", "").strip())
    except InvalidOperation:
        return None


def run_deterministic_validation(inp: ValidationInput) -> list[ValidationOutcome]:
    """Execute all required, date, financial, GST, duplicate, and quality rules."""
    results: list[ValidationOutcome] = []
    today = inp.today or date.today()
    tol = inp.rounding_tolerance

    # 1. Required fields
    required_map: tuple[tuple[str, Any], ...] = (
        ("vendor_name", inp.vendor_name),
        ("invoice_number", inp.invoice_number),
        ("invoice_date", inp.invoice_date),
        ("total_amount", inp.total_amount),
        ("currency", inp.currency),
    )
    for fname, fval in required_map:
        ok = fval is not None and str(fval).strip() != ""
        results.append(
            ValidationOutcome(
                rule_id=f"REQ_{fname.upper()}",
                field_name=fname,
                severity="ERROR",
                passed=ok,
                message=(
                    f"Required field '{fname}' is present"
                    if ok
                    else f"Required field '{fname}' is missing"
                ),
            )
        )

    # 2. Date validity & sequence
    if inp.invoice_date is not None:
        not_far_future = inp.invoice_date <= (today + timedelta(days=30))
        results.append(
            ValidationOutcome(
                rule_id="DATE_NOT_FAR_FUTURE",
                field_name="invoice_date",
                severity="ERROR",
                passed=not_far_future,
                message=(
                    "Invoice date is within valid range"
                    if not_far_future
                    else f"Invoice date {inp.invoice_date} is more than 30 days in the future"
                ),
            )
        )
    if inp.invoice_date is not None and inp.due_date is not None:
        seq_ok = inp.due_date >= inp.invoice_date
        results.append(
            ValidationOutcome(
                rule_id="DATE_DUE_AFTER_INVOICE",
                field_name="due_date",
                severity="ERROR",
                passed=seq_ok,
                message=(
                    "Due date is on or after invoice date"
                    if seq_ok
                    else f"Due date {inp.due_date} is before invoice date {inp.invoice_date}"
                ),
            )
        )

    # 3. Financial math (Decimal only)
    if inp.line_items and inp.subtotal_amount is not None:
        line_sum = sum(
            (li.taxable_value or Decimal("0")) for li in inp.line_items
        )
        diff = abs(line_sum - inp.subtotal_amount)
        ok = diff <= tol
        results.append(
            ValidationOutcome(
                rule_id="FIN_LINE_ITEMS_VS_SUBTOTAL",
                field_name="subtotal_amount",
                severity="ERROR",
                passed=ok,
                message=(
                    "Sum of line items matches subtotal within tolerance"
                    if ok
                    else f"Line items sum ({line_sum}) != subtotal ({inp.subtotal_amount})"
                ),
                details={"line_sum": str(line_sum), "subtotal": str(inp.subtotal_amount)},
            )
        )

    if inp.subtotal_amount is not None and inp.total_amount is not None:
        disc = inp.discount_amount or Decimal("0")
        tax = inp.tax_amount or (
            (inp.cgst_amount or Decimal("0"))
            + (inp.sgst_amount or Decimal("0"))
            + (inp.igst_amount or Decimal("0"))
        )
        expected_total = inp.subtotal_amount - disc + tax
        diff = abs(expected_total - inp.total_amount)
        ok = diff <= tol
        results.append(
            ValidationOutcome(
                rule_id="FIN_TOTAL_RECONCILIATION",
                field_name="total_amount",
                severity="ERROR",
                passed=ok,
                message=(
                    "Subtotal - discount + tax matches total within tolerance"
                    if ok
                    else (
                        f"Expected total {expected_total} != extracted total {inp.total_amount}"
                    )
                ),
                details={"expected_total": str(expected_total), "actual": str(inp.total_amount)},
            )
        )

    # 4. GST rules
    if inp.vendor_gstin:
        gst_ok, gst_msg = validate_gstin(inp.vendor_gstin)
        results.append(
            ValidationOutcome(
                rule_id="GST_VENDOR_GSTIN_CHECKSUM",
                field_name="vendor_gstin",
                severity="ERROR",
                passed=gst_ok,
                message=gst_msg,
            )
        )

    if inp.buyer_gstin:
        bgst_ok, bgst_msg = validate_gstin(inp.buyer_gstin)
        results.append(
            ValidationOutcome(
                rule_id="GST_BUYER_GSTIN_CHECKSUM",
                field_name="buyer_gstin",
                severity="WARNING",
                passed=bgst_ok,
                message=bgst_msg,
            )
        )

    cgst = inp.cgst_amount or Decimal("0")
    sgst = inp.sgst_amount or Decimal("0")
    igst = inp.igst_amount or Decimal("0")

    has_intra = cgst > Decimal("0") or sgst > Decimal("0")
    has_inter = igst > Decimal("0")
    exclusive_ok = not (has_intra and has_inter)
    results.append(
        ValidationOutcome(
            rule_id="GST_CGST_SGST_VS_IGST_EXCLUSIVITY",
            field_name="tax_amount",
            severity="ERROR",
            passed=exclusive_ok,
            message=(
                "CGST+SGST and IGST are mutually exclusive"
                if exclusive_ok
                else "Both CGST/SGST and IGST are non-zero on the same invoice"
            ),
        )
    )

    if has_intra:
        cgst_eq_sgst = abs(cgst - sgst) <= tol
        results.append(
            ValidationOutcome(
                rule_id="GST_CGST_EQUALS_SGST",
                field_name="cgst_amount",
                severity="ERROR",
                passed=cgst_eq_sgst,
                message=(
                    "CGST equals SGST"
                    if cgst_eq_sgst
                    else f"CGST ({cgst}) does not equal SGST ({sgst})"
                ),
            )
        )

    pos_code = extract_state_code(inp.place_of_supply)
    if inp.vendor_gstin and len(inp.vendor_gstin.strip()) >= 2 and pos_code:
        vendor_state = inp.vendor_gstin.strip()[:2]
        is_same_state = vendor_state == pos_code
        if is_same_state and has_inter:
            state_ok = False
            state_msg = (
                f"Intrastate supply (vendor {vendor_state} == POS {pos_code}) should not use IGST"
            )
        elif (not is_same_state) and has_intra:
            state_ok = False
            state_msg = (
                f"Interstate supply (vendor {vendor_state} != POS {pos_code}) "
                "should use IGST, not CGST/SGST"
            )
        else:
            state_ok = True
            state_msg = "Tax type matches vendor state vs place of supply"
        results.append(
            ValidationOutcome(
                rule_id="GST_STATE_VS_PLACE_OF_SUPPLY",
                field_name="place_of_supply",
                severity="ERROR",
                passed=state_ok,
                message=state_msg,
            )
        )

    if inp.subtotal_amount is not None and inp.subtotal_amount > Decimal("0"):
        eff_tax = inp.tax_amount if inp.tax_amount is not None else (cgst + sgst + igst)
        eff_rate = (eff_tax / inp.subtotal_amount) * Decimal("100")
        plausible = Decimal("0") <= eff_rate <= Decimal("28.5")
        results.append(
            ValidationOutcome(
                rule_id="GST_RATE_PLAUSIBILITY",
                field_name="tax_amount",
                severity="WARNING",
                passed=plausible,
                message=(
                    f"Effective GST rate {eff_rate.quantize(Decimal('0.01'))}% is plausible"
                    if plausible
                    else f"Implausible effective GST rate: {eff_rate.quantize(Decimal('0.01'))}%"
                ),
                details={
                    "effective_rate_pct": str(eff_rate.quantize(Decimal("0.01"))),
                    "standard_slabs": [str(s) for s in STANDARD_GST_SLABS],
                },
            )
        )

    for li in inp.line_items:
        if li.hsn_sac is not None:
            hsn_ok = is_valid_hsn_sac(li.hsn_sac)
            results.append(
                ValidationOutcome(
                    rule_id=f"GST_HSN_FORMAT_LINE_{li.line_index}",
                    field_name="hsn_sac",
                    severity="WARNING",
                    passed=hsn_ok,
                    message=(
                        f"Line {li.line_index + 1} HSN/SAC '{li.hsn_sac}' valid"
                        if hsn_ok
                        else f"Line {li.line_index + 1} invalid HSN/SAC '{li.hsn_sac}'"
                    ),
                )
            )

    # 5. Duplicates
    if inp.is_file_duplicate:
        results.append(
            ValidationOutcome(
                rule_id="DUP_FILE_HASH",
                field_name=None,
                severity="WARNING",
                passed=False,
                message="Exact file SHA-256 hash matches an existing document in this org",
            )
        )
    if inp.is_business_key_duplicate:
        results.append(
            ValidationOutcome(
                rule_id="DUP_BUSINESS_KEY",
                field_name="invoice_number",
                severity="ERROR",
                passed=False,
                message=(
                    "Duplicate invoice detected (same vendor, invoice number, date, and total)"
                ),
            )
        )

    # 6. Extraction quality (OCR confidence, model confidence, and evidence kept separate)
    critical_fields = {"vendor_name", "invoice_number", "invoice_date", "total_amount"}
    for f in inp.fields:
        if f.field_name in critical_fields and f.field_value:
            if f.evidence_text is None:
                results.append(
                    ValidationOutcome(
                        rule_id=f"QUAL_MISSING_EVIDENCE_{f.field_name.upper()}",
                        field_name=f.field_name,
                        severity="WARNING",
                        passed=False,
                        message=f"No OCR bounding-box evidence matched for '{f.field_name}'",
                    )
                )
            if f.ocr_confidence is not None and f.ocr_confidence < inp.ocr_threshold:
                results.append(
                    ValidationOutcome(
                        rule_id=f"QUAL_LOW_OCR_{f.field_name.upper()}",
                        field_name=f.field_name,
                        severity="WARNING",
                        passed=False,
                        message=(
                            f"Low OCR confidence ({f.ocr_confidence}) for '{f.field_name}'"
                        ),
                    )
                )
            if f.model_confidence is not None and f.model_confidence < inp.model_threshold:
                results.append(
                    ValidationOutcome(
                        rule_id=f"QUAL_LOW_MODEL_{f.field_name.upper()}",
                        field_name=f.field_name,
                        severity="WARNING",
                        passed=False,
                        message=(
                            f"Low model confidence ({f.model_confidence}) for '{f.field_name}'"
                        ),
                    )
                )

    return results


def should_auto_approve(
    outcomes: list[ValidationOutcome],
    *,
    auto_approve_enabled: bool,
) -> bool:
    """Deterministic routing decision. Never auto-approve unless org setting is ON and all pass."""
    if not auto_approve_enabled:
        return False
    return all(o.passed for o in outcomes)
