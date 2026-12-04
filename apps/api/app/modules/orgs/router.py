"""Organization, member, and invitation API routes."""

import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.deps import ActorContext, get_current_actor, require_roles
from app.modules.orgs.schemas import (
    IngestionSettingsOut,
    IngestionToggleRequest,
    InvitationAcceptRequest,
    InvitationCreatedOut,
    InvitationCreateRequest,
    InvitationOut,
    MemberOut,
    MemberRoleUpdateRequest,
    OrgOut,
    OrgUpdateRequest,
)
from app.modules.orgs.service import (
    accept_invitation,
    create_invitation,
    get_ingestion_settings,
    get_org_or_404,
    list_invitations,
    list_org_members,
    rotate_ingestion_token,
    toggle_ingestion_enabled,
    update_member_role,
    update_org_settings,
)

router = APIRouter(prefix="/api/v1/orgs", tags=["organizations"])


@router.get("/current", response_model=OrgOut)
def get_current_org(
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> OrgOut:
    """Return active organization profile and settings."""
    org = get_org_or_404(db, actor.organization_id)
    return OrgOut.model_validate(org)


@router.patch("/current", response_model=OrgOut)
def patch_current_org(
    payload: OrgUpdateRequest,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> OrgOut:
    """Update organization settings (owner/admin only)."""
    assert actor.user_id is not None
    org = update_org_settings(
        db,
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        payload=payload,
        request=request,
    )
    return OrgOut.model_validate(org)


@router.get("/members", response_model=list[MemberOut])
def get_members(
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> list[MemberOut]:
    """List organization members."""
    return list_org_members(db, actor.organization_id)


@router.patch("/members/{user_id}/role", response_model=dict[str, str])
def patch_member_role(
    user_id: uuid.UUID,
    payload: MemberRoleUpdateRequest,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Update a member's role."""
    assert actor.user_id is not None
    membership = update_member_role(
        db,
        organization_id=actor.organization_id,
        target_user_id=user_id,
        new_role=payload.role,
        actor_user_id=actor.user_id,
        actor_role=actor.role,
        request=request,
    )
    return {"user_id": str(membership.user_id), "role": membership.role}


@router.get("/current/ingestion", response_model=IngestionSettingsOut)
def get_current_org_ingestion(
    actor: ActorContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> IngestionSettingsOut:
    """Return email-to-inbox ingestion settings (owner/admin only)."""
    enabled, email_addr = get_ingestion_settings(db, organization_id=actor.organization_id)
    return IngestionSettingsOut(enabled=enabled, ingestion_email=email_addr)


@router.post("/current/ingestion/rotate", response_model=IngestionSettingsOut)
def post_rotate_ingestion_token(
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> IngestionSettingsOut:
    """Rotate the organization's email ingestion token (owner/admin only)."""
    assert actor.user_id is not None
    enabled, email_addr = rotate_ingestion_token(
        db,
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        request=request,
    )
    return IngestionSettingsOut(enabled=enabled, ingestion_email=email_addr)


@router.post("/current/ingestion/toggle", response_model=IngestionSettingsOut)
def post_toggle_ingestion(
    payload: IngestionToggleRequest,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> IngestionSettingsOut:
    """Enable or disable email-to-inbox ingestion (owner/admin only)."""
    assert actor.user_id is not None
    enabled, email_addr = toggle_ingestion_enabled(
        db,
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        enabled=payload.enabled,
        request=request,
    )
    return IngestionSettingsOut(enabled=enabled, ingestion_email=email_addr)


@router.post(
    "/invitations",
    response_model=InvitationCreatedOut,
    status_code=status.HTTP_201_CREATED,
)
def post_invitation(
    payload: InvitationCreateRequest,
    request: Request,
    actor: ActorContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> InvitationCreatedOut:
    """Invite a new user to the organization (owner/admin only)."""
    assert actor.user_id is not None
    inv, raw_token = create_invitation(
        db,
        organization_id=actor.organization_id,
        invited_by=actor.user_id,
        payload=payload,
        request=request,
    )
    base = InvitationOut.model_validate(inv).model_dump()
    return InvitationCreatedOut(**base, invite_token=raw_token)


@router.get("/invitations", response_model=list[InvitationOut])
def get_invitations(
    actor: ActorContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> list[InvitationOut]:
    """List organization invitations (owner/admin only)."""
    items = list_invitations(db, actor.organization_id)
    return [InvitationOut.model_validate(i) for i in items]


@router.post("/invitations/accept", response_model=dict[str, str])
def post_accept_invitation(
    payload: InvitationAcceptRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Accept an invitation token."""
    user, org, membership = accept_invitation(
        db,
        token=payload.token,
        full_name=payload.full_name,
        password=payload.password,
        request=request,
    )
    return {
        "user_id": str(user.id),
        "organization_id": str(org.id),
        "role": membership.role,
    }
