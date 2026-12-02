"""Pydantic schemas for human-in-the-loop review and field corrections."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class FieldCorrectionInput(BaseModel):
    """Single field correction submitted by an authorized reviewer."""

    field_name: str = Field(min_length=1, max_length=80)
    corrected_value: str | None = Field(default=None, max_length=500)
    reason: str | None = Field(default=None, max_length=300)


class SaveCorrectionsRequest(BaseModel):
    """Batch of field corrections with optional review notes."""

    corrections: list[FieldCorrectionInput] = Field(min_length=1, max_length=50)
    notes: str | None = Field(default=None, max_length=500)


class ReviewDecisionRequest(BaseModel):
    """Approve or reject a document in NEEDS_REVIEW."""

    decision: Literal["APPROVED", "REJECTED"]
    notes: str | None = Field(default=None, max_length=500)


class ReviewOut(BaseModel):
    """Serialized review event."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reviewer_id: uuid.UUID
    decision: str
    notes: str | None
    created_at: datetime


class FieldCorrectionOut(BaseModel):
    """Serialized immutable field correction."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    field_name: str
    original_value: str | None
    corrected_value: str | None
    corrected_by: uuid.UUID
    reason: str | None
    created_at: datetime


class ReviewHistoryOut(BaseModel):
    """Full review and correction history for a document."""

    document_id: uuid.UUID
    status: str
    reviews: list[ReviewOut]
    corrections: list[FieldCorrectionOut]
