"""Append-only audit logging service."""

import uuid
from typing import Any

from fastapi import Request
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.logging import request_id_ctx
from app.models.identity import AuditEvent


def record_audit_event(
    db: Session,
    *,
    event_type: str,
    organization_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    actor_api_key_id: uuid.UUID | None = None,
    resource_type: str | None = None,
    resource_id: uuid.UUID | None = None,
    request: Request | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditEvent:
    """Insert an immutable audit event into the current transaction."""
    ip_address = request.client.host if request and request.client else None
    user_agent = request.headers.get("User-Agent") if request else None
    event = AuditEvent(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        actor_api_key_id=actor_api_key_id,
        event_type=event_type,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        user_agent=user_agent,
        request_id=request_id_ctx.get(),
        event_metadata=metadata,
    )
    db.add(event)
    db.flush()
    return event


def list_org_audit_events(
    db: Session,
    organization_id: uuid.UUID,
    *,
    limit: int = 50,
    offset: int = 0,
    event_type: str | None = None,
) -> list[AuditEvent]:
    """List audit events strictly scoped to organization_id."""
    stmt = (
        select(AuditEvent)
        .where(AuditEvent.organization_id == organization_id)
        .order_by(desc(AuditEvent.created_at))
        .limit(min(limit, 200))
        .offset(max(offset, 0))
    )
    if event_type:
        stmt = stmt.where(AuditEvent.event_type == event_type)
    return list(db.scalars(stmt).all())
