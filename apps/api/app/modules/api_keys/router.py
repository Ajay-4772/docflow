"""API key management routes."""

import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.api_keys.schemas import ApiKeyCreatedOut, ApiKeyCreateRequest, ApiKeyOut
from app.modules.api_keys.service import create_org_api_key, list_org_api_keys, revoke_org_api_key
from app.modules.auth.deps import ActorContext, require_roles

router = APIRouter(prefix="/api/v1/api-keys", tags=["api-keys"])


@router.post("", response_model=ApiKeyCreatedOut, status_code=status.HTTP_201_CREATED)
def create_api_key(
    payload: ApiKeyCreateRequest,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> ApiKeyCreatedOut:
    """Create a scoped API key (owner/admin only)."""
    assert actor.user_id is not None
    api_key, raw_key = create_org_api_key(
        db,
        organization_id=actor.organization_id,
        created_by=actor.user_id,
        payload=payload,
        request=request,
    )
    base = ApiKeyOut.model_validate(api_key).model_dump()
    return ApiKeyCreatedOut(**base, raw_key=raw_key)


@router.get("", response_model=list[ApiKeyOut])
def get_api_keys(
    actor: ActorContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> list[ApiKeyOut]:
    """List organization API keys (owner/admin only)."""
    keys = list_org_api_keys(db, actor.organization_id)
    return [ApiKeyOut.model_validate(k) for k in keys]


@router.delete("/{key_id}", response_model=ApiKeyOut)
def delete_api_key(
    key_id: uuid.UUID,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> ApiKeyOut:
    """Revoke an organization API key (owner/admin only)."""
    assert actor.user_id is not None
    revoked = revoke_org_api_key(
        db,
        organization_id=actor.organization_id,
        key_id=key_id,
        actor_user_id=actor.user_id,
        request=request,
    )
    return ApiKeyOut.model_validate(revoked)
