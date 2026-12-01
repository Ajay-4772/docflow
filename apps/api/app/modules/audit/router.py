"""Audit log API routes."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.audit.service import list_org_audit_events
from app.modules.auth.deps import ActorContext, require_roles

router = APIRouter(prefix="/api/v1/audit-events", tags=["audit"])


class AuditEventOut(BaseModel):
    """Serialized audit event."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    actor_api_key_id: uuid.UUID | None
    event_type: str
    resource_type: str | None
    resource_id: uuid.UUID | None
    ip_address: str | None
    request_id: str | None
    event_metadata: dict[str, Any] | None
    created_at: datetime


@router.get("", response_model=list[AuditEventOut])
def get_audit_events(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    event_type: str | None = Query(default=None),
    actor: ActorContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> list[AuditEventOut]:
    """List organization audit events (owner/admin only)."""
    events = list_org_audit_events(
        db,
        actor.organization_id,
        limit=limit,
        offset=offset,
        event_type=event_type,
    )
    return [AuditEventOut.model_validate(e) for e in events]
