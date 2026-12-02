"""Extraction run, extracted field, and line item ORM models."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.identity import JSON_VARIANT, utcnow


class ExtractionRun(Base):
    """Record of a single LLM extraction attempt for a document."""

    __tablename__ = "extraction_runs"
    __table_args__ = (
        CheckConstraint("status IN ('SUCCESS', 'FAILED')", name="ck_extraction_runs_status"),
        Index("idx_extraction_runs_org_doc", "organization_id", "document_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    strategy: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_version: Mapped[str] = mapped_column(Text, nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 6), nullable=False, default=Decimal("0")
    )
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    raw_response_json: Mapped[dict[str, Any] | None] = mapped_column(JSON_VARIANT, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class ExtractedField(Base):
    """Extracted header-level invoice field with evidence and four separate trust signals."""

    __tablename__ = "extracted_fields"
    __table_args__ = (
        CheckConstraint(
            "method IN ('embedded_text', 'ocr_llm', 'vision_llm', 'hybrid', 'human')",
            name="ck_extracted_fields_method",
        ),
        CheckConstraint(
            "validation_status IN ('PENDING', 'PASS', 'WARN', 'FAIL')",
            name="ck_extracted_fields_validation_status",
        ),
        CheckConstraint(
            "human_status IN ('UNREVIEWED', 'VERIFIED', 'CORRECTED', 'REJECTED')",
            name="ck_extracted_fields_human_status",
        ),
        Index("idx_extracted_fields_org_doc", "organization_id", "document_id"),
        Index("idx_extracted_fields_doc_name", "document_id", "field_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    extraction_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("extraction_runs.id", ondelete="CASCADE"), nullable=False
    )
    field_name: Mapped[str] = mapped_column(Text, nullable=False)
    field_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_value: Mapped[dict[str, Any] | None] = mapped_column(JSON_VARIANT, nullable=True)

    evidence_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bbox: Mapped[dict[str, Any] | None] = mapped_column(JSON_VARIANT, nullable=True)

    method: Mapped[str] = mapped_column(Text, nullable=False)
    ocr_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    model_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    validation_status: Mapped[str] = mapped_column(Text, nullable=False, default="PENDING")
    human_status: Mapped[str] = mapped_column(Text, nullable=False, default="UNREVIEWED")

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class LineItem(Base):
    """Extracted invoice line item with GST breakdown and evidence."""

    __tablename__ = "line_items"
    __table_args__ = (Index("idx_line_items_org_doc", "organization_id", "document_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    line_index: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    hsn_sac: Mapped[str | None] = mapped_column(String(8), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0")
    )
    taxable_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    cgst_rate: Mapped[Decimal | None] = mapped_column(Numeric(7, 4), nullable=True)
    cgst_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    sgst_rate: Mapped[Decimal | None] = mapped_column(Numeric(7, 4), nullable=True)
    sgst_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    igst_rate: Mapped[Decimal | None] = mapped_column(Numeric(7, 4), nullable=True)
    igst_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)

    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bbox: Mapped[dict[str, Any] | None] = mapped_column(JSON_VARIANT, nullable=True)
    ocr_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    model_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
