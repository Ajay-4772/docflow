"""Fixed Pydantic schema for structured invoice extraction."""

from pydantic import BaseModel, Field


class ExtractedLineItemSchema(BaseModel):
    """Structured line item extracted from an invoice."""

    description: str | None
    hsn_sac: str | None
    quantity: str | None
    unit_price: str | None
    discount_amount: str | None
    taxable_value: str | None
    cgst_rate: str | None
    cgst_amount: str | None
    sgst_rate: str | None
    sgst_amount: str | None
    igst_rate: str | None
    igst_amount: str | None
    total_amount: str | None
    model_confidence: float | None = Field(ge=0.0, le=1.0)


class FieldConfidenceItem(BaseModel):
    """Per-field model confidence entry (stored separately from OCR/validation)."""

    field_name: str
    confidence: float = Field(ge=0.0, le=1.0)


class InvoiceExtractionSchema(BaseModel):
    """Fixed structured output schema for Indian GST invoices.

    All unknown or missing fields MUST be null. Monetary values are strings to
    preserve exact decimal representation without float rounding.
    """

    vendor_name: str | None
    vendor_gstin: str | None
    buyer_name: str | None
    buyer_gstin: str | None
    invoice_number: str | None
    invoice_date: str | None = Field(description="ISO YYYY-MM-DD if known")
    due_date: str | None = Field(description="ISO YYYY-MM-DD if known")
    place_of_supply: str | None = Field(description="2-digit state code or state name")
    currency: str | None
    irn: str | None = Field(description="64-char e-invoice IRN if present")
    subtotal_amount: str | None
    discount_amount: str | None
    cgst_amount: str | None
    sgst_amount: str | None
    igst_amount: str | None
    tax_amount: str | None
    total_amount: str | None
    line_items: list[ExtractedLineItemSchema]
    field_confidences: list[FieldConfidenceItem]
