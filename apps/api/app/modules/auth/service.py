"""Authentication business logic (signup, login, logout)."""

import hashlib
import logging
import re
import secrets
import smtplib
import uuid
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

import httpx
from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rls import set_rls_org_context, set_rls_user_context
from app.core.security import SessionStore, hash_password, verify_password
from app.models.identity import Membership, Organization, PasswordResetToken, User
from app.modules.audit.service import record_audit_event
from app.modules.auth.schemas import LoginRequest, SignupRequest

logger = logging.getLogger(__name__)
RESET_TOKEN_TTL_MINUTES = 30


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

    set_rls_user_context(db, user.id)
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


def _hash_reset_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _send_reset_email(recipient_email: str, reset_url: str) -> bool:
    """Send password reset email via Resend API or SMTP when configured."""
    settings = get_settings()
    body_text = (
        "Hello,\n\n"
        "We received a request to reset your Vorzon Docs password.\n"
        f"Use the link below within {RESET_TOKEN_TTL_MINUTES} minutes:\n\n"
        f"{reset_url}\n\n"
        "If you did not request this, you can safely ignore this email.\n"
    )

    if settings.resend_api_key:
        try:
            resp = httpx.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {settings.resend_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": settings.resend_from_email,
                    "to": [recipient_email],
                    "subject": "Reset your Vorzon Docs password",
                    "text": body_text,
                },
                timeout=10.0,
            )
            resp.raise_for_status()
            return True
        except Exception:
            logger.exception("Failed to send password reset email via Resend")
            return False

    if not settings.smtp_host:
        return False

    msg = EmailMessage()
    msg["Subject"] = "Reset your Vorzon Docs password"
    msg["From"] = settings.smtp_from_email
    msg["To"] = recipient_email
    msg.set_content(body_text)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            server.starttls()
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
        return True
    except Exception:
        logger.exception("Failed to send password reset email via SMTP")
        return False


def create_password_reset_for_user(
    db: Session,
    user: User,
    *,
    request: Request | None = None,
    send_email: bool = True,
) -> str:
    """Create a one-time password reset token and return the reset URL."""
    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(minutes=RESET_TOKEN_TTL_MINUTES)

    reset_row = PasswordResetToken(
        id=uuid.uuid4(),
        user_id=user.id,
        token_hash=_hash_reset_token(raw_token),
        expires_at=expires_at,
    )
    db.add(reset_row)
    record_audit_event(
        db,
        event_type="auth.password_reset_requested",
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        request=request,
        metadata={"email": user.email},
    )
    db.commit()

    base_url = get_settings().web_app_url.rstrip("/")
    reset_url = f"{base_url}/reset-password?token={raw_token}"
    if send_email:
        _send_reset_email(user.email, reset_url)
    return reset_url


def request_password_reset(
    db: Session,
    email: str,
    request: Request | None = None,
) -> str | None:
    """Request a password reset for the given email. Returns dev_reset_url only in local env."""
    email_norm = email.lower().strip()
    user = db.scalar(select(User).where(User.email == email_norm))
    if user is None or not user.is_active:
        return None

    reset_url = create_password_reset_for_user(db, user, request=request, send_email=True)
    settings = get_settings()
    if settings.app_env == "local" and not settings.resend_api_key and not settings.smtp_host:
        return reset_url
    return None


def reset_password_with_token(
    db: Session,
    token: str,
    new_password: str,
    request: Request | None = None,
    session_store: SessionStore | None = None,
) -> None:
    """Validate one-time token and update user's password."""
    token_hash = _hash_reset_token(token.strip())
    reset_row = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )
    if reset_row is None or reset_row.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already used password reset token",
        )

    expires_at = reset_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at < datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token has expired",
        )

    user = db.get(User, reset_row.user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account is inactive or no longer exists",
        )

    user.password_hash = hash_password(new_password)
    reset_row.used_at = datetime.now(UTC)
    record_audit_event(
        db,
        event_type="auth.password_reset",
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        request=request,
    )
    db.commit()
    if session_store is not None:
        session_store.delete_user_sessions(user.id)


def change_user_password(
    db: Session,
    user: User,
    *,
    organization_id: uuid.UUID,
    current_password: str,
    new_password: str,
    request: Request | None = None,
    session_store: SessionStore | None = None,
) -> None:
    """Verify current password and update to a new password."""
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    if current_password == new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from current password",
        )

    user.password_hash = hash_password(new_password)
    record_audit_event(
        db,
        event_type="auth.password_changed",
        organization_id=organization_id,
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        request=request,
    )
    db.commit()
    if session_store is not None:
        session_store.delete_user_sessions(user.id)
