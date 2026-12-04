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


class CommentCreateRequest(BaseModel):
    """Create a comment or threaded reply on a document."""

    body: str = Field(min_length=1, max_length=2000)
    parent_comment_id: uuid.UUID | None = None


class CommentResolveRequest(BaseModel):
    """Resolve or reopen a comment thread."""

    resolved: bool = True


class CommentOut(BaseModel):
    """Serialized document comment with author metadata."""

    id: uuid.UUID
    document_id: uuid.UUID
    author_id: uuid.UUID
    author_name: str
    author_email: str
    parent_comment_id: uuid.UUID | None
    body: str
    is_resolved: bool
    resolved_by: uuid.UUID | None
    resolved_at: datetime | None
    created_at: datetime


class CommentListOut(BaseModel):
    """List of comments for a document."""

    document_id: uuid.UUID
    comments: list[CommentOut]


class ApprovalStepInput(BaseModel):
    """Single step definition in a multi-tier approval workflow."""

    title: str = Field(min_length=1, max_length=120)
    required_role: Literal["reviewer", "admin", "owner"]


class ApprovalWorkflowConfigRequest(BaseModel):
    """Ordered list of approval steps to assign to a document."""

    steps: list[ApprovalStepInput] = Field(min_length=1, max_length=5)


class ApprovalStepDecisionRequest(BaseModel):
    """Approve or reject the currently active workflow step."""

    decision: Literal["APPROVED", "REJECTED"]
    notes: str | None = Field(default=None, max_length=500)


class ApprovalStepOut(BaseModel):
    """Serialized multi-tier approval step."""

    id: uuid.UUID
    step_order: int
    title: str
    required_role: str
    status: str
    decided_by: uuid.UUID | None
    decided_by_email: str | None
    decided_at: datetime | None
    notes: str | None
    created_at: datetime


class ApprovalWorkflowOut(BaseModel):
    """Current multi-step approval workflow state for a document."""

    document_id: uuid.UUID
    document_status: str
    steps: list[ApprovalStepOut]
    current_step_order: int | None


class VendorMemoryOut(BaseModel):
    """Serialized learned vendor field default."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    vendor_key: str
    vendor_label: str
    field_name: str
    learned_value: str
    hit_count: int
    applied_count: int
    updated_at: datetime


class VendorMemoryListOut(BaseModel):
    """List of learned vendor memory rules for the active organization."""

    items: list[VendorMemoryOut]
