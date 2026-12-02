"""Pydantic schemas for authentication."""

import uuid

from pydantic import BaseModel, EmailStr, Field


class SignupRequest(BaseModel):
    """Create a user and initial organization."""

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=10, max_length=128)
    organization_name: str = Field(min_length=2, max_length=120)


class LoginRequest(BaseModel):
    """Authenticate an existing user."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    organization_id: uuid.UUID | None = None


class ProfileUpdateRequest(BaseModel):
    """Update authenticated user's profile details."""

    full_name: str = Field(min_length=2, max_length=120)


class AuthUserOut(BaseModel):
    """Authenticated user and active organization summary."""

    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    organization_id: uuid.UUID
    organization_name: str
    role: str
    csrf_token: str
