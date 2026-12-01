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
    created_at: datetime
    updated_at: datetime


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
