"""Authentication, CSRF, API-key, role, and RLS context dependencies."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rls import set_rls_org_context
from app.core.security import (
    API_KEY_PREFIX,
    SESSION_COOKIE_NAME,
    SessionStore,
    get_session_store,
    sha256_hex,
    verify_csrf_token,
)
from app.models.identity import ApiKey, Membership, User

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass(frozen=True)
class ActorContext:
    """Resolved authenticated caller scoped to a single organization."""

    organization_id: uuid.UUID
    role: str
    user_id: uuid.UUID | None = None
    api_key_id: uuid.UUID | None = None
    scopes: tuple[str, ...] = ()
    csrf_token: str | None = None


def _resolve_api_key(db: Session, raw_key: str) -> ActorContext:
    key_hash = sha256_hex(raw_key)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        org_id = db.scalar(
            text("SELECT lookup_api_key_org(:key_hash)"),
            {"key_hash": key_hash},
        )
        if org_id is not None:
            set_rls_org_context(db, org_id)
    api_key = db.scalar(select(ApiKey).where(ApiKey.key_hash == key_hash))
    if api_key is None or api_key.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API key",
        )
    if api_key.expires_at is not None:
        expires = (
            api_key.expires_at
            if api_key.expires_at.tzinfo is not None
            else api_key.expires_at.replace(tzinfo=UTC)
        )
        if expires <= datetime.now(UTC):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="API key expired",
            )

    api_key.last_used_at = datetime.now(UTC)
    db.commit()
    set_rls_org_context(db, api_key.organization_id)
    return ActorContext(
        organization_id=api_key.organization_id,
        role="api_key",
        api_key_id=api_key.id,
        scopes=tuple(api_key.scopes or ()),
    )


def get_current_actor(
    request: Request,
    db: Session = Depends(get_db),
    session_store: SessionStore = Depends(get_session_store),
) -> ActorContext:
    """Authenticate caller via Bearer API key or httpOnly session cookie + CSRF."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.removeprefix("Bearer ").strip()
        if not token.startswith(API_KEY_PREFIX):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API key format",
            )
        return _resolve_api_key(db, token)

    session_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not session_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    session = session_store.get(session_token)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid",
        )

    if request.method not in SAFE_METHODS:
        provided_csrf = request.headers.get("X-CSRF-Token")
        if not verify_csrf_token(session.csrf_token, provided_csrf):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF token missing or invalid",
            )

    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account inactive",
        )

    set_rls_org_context(db, session.organization_id)
    membership = db.scalar(
        select(Membership).where(
            Membership.organization_id == session.organization_id,
            Membership.user_id == session.user_id,
        )
    )
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization membership revoked",
        )

    return ActorContext(
        organization_id=session.organization_id,
        role=membership.role,
        user_id=session.user_id,
        csrf_token=session.csrf_token,
    )


def require_roles(*allowed_roles: str) -> Callable[[ActorContext], ActorContext]:
    """Enforce that the authenticated actor holds one of allowed_roles."""

    def _checker(actor: ActorContext = Depends(get_current_actor)) -> ActorContext:
        if actor.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action",
            )
        return actor

    return _checker
