"""API key management service."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.security import generate_api_key
from app.models.identity import ApiKey
from app.modules.api_keys.schemas import ApiKeyCreateRequest
from app.modules.audit.service import record_audit_event


def create_org_api_key(
    db: Session,
    *,
    organization_id: uuid.UUID,
    created_by: uuid.UUID,
    payload: ApiKeyCreateRequest,
    request: Request | None = None,
) -> tuple[ApiKey, str]:
    """Create a new SHA-256 hashed API key scoped to organization_id."""
    raw_key, key_prefix, key_hash = generate_api_key()
    expires_at = (
        datetime.now(UTC) + timedelta(days=payload.expires_in_days)
        if payload.expires_in_days is not None
        else None
    )
    api_key = ApiKey(
        id=uuid.uuid4(),
        organization_id=organization_id,
        name=payload.name.strip(),
        key_prefix=key_prefix,
        key_hash=key_hash,
        scopes=payload.scopes,
        created_by=created_by,
        expires_at=expires_at,
    )
    db.add(api_key)
    db.flush()
    record_audit_event(
        db,
        event_type="apikey.create",
        organization_id=organization_id,
        actor_user_id=created_by,
        resource_type="api_key",
        resource_id=api_key.id,
        request=request,
        metadata={"name": api_key.name, "scopes": api_key.scopes},
    )
    db.commit()
    db.refresh(api_key)
    return api_key, raw_key


def list_org_api_keys(db: Session, organization_id: uuid.UUID) -> list[ApiKey]:
    """List API keys for an organization."""
    stmt = (
        select(ApiKey)
        .where(ApiKey.organization_id == organization_id)
        .order_by(desc(ApiKey.created_at))
    )
    return list(db.scalars(stmt).all())


def revoke_org_api_key(
    db: Session,
    *,
    organization_id: uuid.UUID,
    key_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    request: Request | None = None,
) -> ApiKey:
    """Revoke an API key belonging to organization_id."""
    api_key = db.scalar(
        select(ApiKey).where(
            ApiKey.id == key_id,
            ApiKey.organization_id == organization_id,
        )
    )
    if api_key is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
    if api_key.revoked_at is None:
        api_key.revoked_at = datetime.now(UTC)
        record_audit_event(
            db,
            event_type="apikey.revoke",
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            resource_type="api_key",
            resource_id=api_key.id,
            request=request,
        )
        db.commit()
        db.refresh(api_key)
    return api_key
