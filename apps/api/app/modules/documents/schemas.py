"""Pydantic schemas for document upload, listing, and detail."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class PresignUploadRequest(BaseModel):
    """Request a short-lived presigned PUT URL for direct-to-S3 upload."""

    filename: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=3, max_length=100)
    file_size_bytes: int = Field(gt=0)
    file_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")


class PresignUploadResponse(BaseModel):
    """Presigned PUT URL and target metadata."""

    document_id: uuid.UUID
    storage_key: str
    upload_url: str
    expires_in: int
    sanitized_filename: str
    duplicate_of_document_id: uuid.UUID | None = None


class ConfirmUploadRequest(BaseModel):
    """Confirm browser upload completion to object storage."""

    storage_key: str = Field(min_length=10, max_length=512)
    original_filename: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=3, max_length=100)
    file_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")


class DocumentOut(BaseModel):
    """Document summary and canonical fields."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    original_filename: str
    mime_type: str
    file_size_bytes: int
    file_sha256: str
    status: str
    duplicate_of_document_id: uuid.UUID | None
    vendor_name: str | None
    vendor_gstin: str | None
    invoice_number: str | None
    invoice_date: date | None
    due_date: date | None
    currency: str
    subtotal_amount: Decimal | None
    tax_amount: Decimal | None
    total_amount: Decimal | None
    tags: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class DocumentTagRequest(BaseModel):
    """Tag payload for attaching a label to a document."""

    tag: str = Field(min_length=1, max_length=40)


class DocumentTagsOut(BaseModel):
    """Tags attached to a document."""

    document_id: uuid.UUID
    tags: list[str]


class OrgTagsOut(BaseModel):
    """Distinct tags used across the active organization."""

    tags: list[str]


class DocumentDetailOut(DocumentOut):
    """Document detail including short-lived signed preview URL."""

    preview_url: str
    preview_expires_in: int


class DocumentListOut(BaseModel):
    """Paginated document list."""

    items: list[DocumentOut]
    total: int
    limit: int
    offset: int


class OcrBlockOut(BaseModel):
    """Serialized OCR block with bounding box."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ocr_engine: str
    block_index: int
    text: str
    bbox: dict[str, float]
    confidence: Decimal | None


class DocumentPageOcrOut(BaseModel):
    """Rendered page metadata with signed URL and OCR blocks."""

    page_number: int
    width_px: int
    height_px: int
    rotation_applied: int
    has_embedded_text: bool
    render_url: str
    blocks: list[OcrBlockOut]


class DocumentOcrOut(BaseModel):
    """All pages and OCR results for a document."""

    document_id: uuid.UUID
    status: str
    page_count: int | None
    is_digital_pdf: bool | None
    pages: list[DocumentPageOcrOut]


class ExtractedFieldOut(BaseModel):
    """Serialized extracted field with evidence and separate trust signals."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    field_name: str
    field_value: str | None
    evidence_text: str | None
    page_number: int | None
    bbox: dict[str, float] | None
    method: str
    ocr_confidence: Decimal | None
    model_confidence: Decimal | None
    validation_status: str
    human_status: str


class LineItemOut(BaseModel):
    """Serialized invoice line item."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    line_index: int
    description: str | None
    hsn_sac: str | None
    quantity: Decimal | None
    unit_price: Decimal | None
    discount_amount: Decimal
    taxable_value: Decimal | None
    cgst_rate: Decimal | None
    cgst_amount: Decimal | None
    sgst_rate: Decimal | None
    sgst_amount: Decimal | None
    igst_rate: Decimal | None
    igst_amount: Decimal | None
    total_amount: Decimal | None
    page_number: int | None
    bbox: dict[str, float] | None


class ExtractionRunOut(BaseModel):
    """Serialized extraction run metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    strategy: str
    provider: str
    model: str
    prompt_version: str
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal
    latency_ms: int
    status: str
    error_message: str | None
    created_at: datetime


class DocumentExtractionOut(BaseModel):
    """Extraction runs, fields, and line items for a document."""

    document_id: uuid.UUID
    status: str
    latest_run: ExtractionRunOut | None
    fields: list[ExtractedFieldOut]
    line_items: list[LineItemOut]


class ValidationResultOut(BaseModel):
    """Serialized validation rule result."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rule_id: str
    field_name: str | None
    severity: str
    passed: bool
    message: str
    details: dict[str, object] | None
    created_at: datetime


class DocumentValidationOut(BaseModel):
    """Validation summary and individual rule outcomes."""

    document_id: uuid.UUID
    status: str
    passed_count: int
    failed_count: int
    results: list[ValidationResultOut]
