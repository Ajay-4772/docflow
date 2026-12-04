"""Pydantic schemas for organizations, members, and invitations."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class OrgOut(BaseModel):
    """Organization details and settings."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    gstin: str | None
    state_code: str | None
    auto_approve_enabled: bool
    separation_of_duties: bool
    rounding_tolerance: Decimal
    retention_days: int
    monthly_page_quota: int
    llm_monthly_spend_cap_usd: Decimal
    llm_kill_switch: bool


class OrgUpdateRequest(BaseModel):
    """Allowed organization setting updates."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    gstin: str | None = Field(default=None, max_length=15)
    state_code: str | None = Field(default=None, max_length=2)
    auto_approve_enabled: bool | None = None
    separation_of_duties: bool | None = None
    rounding_tolerance: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    retention_days: int | None = Field(default=None, ge=30, le=3650)


class MemberOut(BaseModel):
    """Organization member summary."""

    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    role: str
    joined_at: datetime


class MemberRoleUpdateRequest(BaseModel):
    """Update a member's role."""

    role: Literal["owner", "admin", "reviewer", "viewer"]


class InvitationCreateRequest(BaseModel):
    """Create an invitation to join the organization."""

    email: EmailStr
    role: Literal["admin", "reviewer", "viewer"]


class InvitationOut(BaseModel):
    """Invitation metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    role: str
    expires_at: datetime
    accepted_at: datetime | None
    created_at: datetime


class InvitationCreatedOut(InvitationOut):
    """Returned once on creation with the raw invite token."""

    invite_token: str


class InvitationAcceptRequest(BaseModel):
    """Accept an organization invitation."""

    token: str = Field(min_length=16)
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    password: str | None = Field(default=None, min_length=10, max_length=128)


class IngestionToggleRequest(BaseModel):
    """Enable or disable email-to-inbox ingestion."""

    enabled: bool


class IngestionSettingsOut(BaseModel):
    """Per-organization email ingestion configuration."""

    enabled: bool
    ingestion_email: str | None = None
    webhook_path: str = "/api/v1/documents/ingest/email"



