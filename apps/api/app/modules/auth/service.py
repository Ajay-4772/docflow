"""Authentication business logic (signup, login, logout)."""

import re
import secrets
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rls import set_rls_org_context
from app.core.security import hash_password, verify_password
from app.models.identity import Membership, Organization, User
from app.modules.audit.service import record_audit_event
from app.modules.auth.schemas import LoginRequest, SignupRequest


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "org"
    return f"{base[:40]}-{secrets.token_hex(3)}"


def signup_user_and_org(
    db: Session,
    payload: SignupRequest,
    request: Request | None = None,
) -> tuple[User, Organization, Membership]:
    """Register a new user, create their organization, and assign owner role."""
    email_norm = payload.email.lower().strip()
    existing = db.scalar(select(User).where(User.email == email_norm))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    org = Organization(
        id=uuid.uuid4(),
        name=payload.organization_name.strip(),
        slug=_slugify(payload.organization_name),
    )
    user = User(
        id=uuid.uuid4(),
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        last_login_at=datetime.now(UTC),
    )
    db.add(org)
    db.add(user)
    db.flush()

    set_rls_org_context(db, org.id)

    membership = Membership(
        id=uuid.uuid4(),
        organization_id=org.id,
        user_id=user.id,
        role="owner",
    )
    db.add(membership)
    record_audit_event(
        db,
        event_type="auth.signup",
        organization_id=org.id,
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        request=request,
        metadata={"role": "owner"},
    )
    db.commit()
    db.refresh(org)
    db.refresh(user)
    db.refresh(membership)
    return user, org, membership


def authenticate_user(
    db: Session,
    payload: LoginRequest,
    request: Request | None = None,
) -> tuple[User, Organization, Membership]:
    """Verify credentials and resolve the user's organization membership."""
    email_norm = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email_norm))
    if (
        user is None
        or not user.is_active
        or not verify_password(payload.password, user.password_hash)
    ):
        record_audit_event(
            db,
            event_type="auth.login_failed",
            request=request,
            metadata={"email": email_norm},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    stmt = select(Membership).where(Membership.user_id == user.id)
    if payload.organization_id is not None:
        stmt = stmt.where(Membership.organization_id == payload.organization_id)
    membership = db.scalar(stmt)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active organization membership found",
        )

    set_rls_org_context(db, membership.organization_id)
    org = db.get(Organization, membership.organization_id)
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )

    user.last_login_at = datetime.now(UTC)
    record_audit_event(
        db,
        event_type="auth.login",
        organization_id=org.id,
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        request=request,
    )
    db.commit()
    return user, org, membership
