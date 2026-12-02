"""Organization, membership, and invitation business logic."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rls import set_rls_org_context
from app.core.security import generate_invite_token, hash_password, sha256_hex
from app.models.identity import Invitation, Membership, Organization, User
from app.modules.audit.service import record_audit_event
from app.modules.orgs.schemas import (
    InvitationCreateRequest,
    MemberOut,
    OrgUpdateRequest,
)


def get_org_or_404(db: Session, organization_id: uuid.UUID) -> Organization:
    """Fetch organization by ID or raise 404."""
    org = db.get(Organization, organization_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    return org


def update_org_settings(
    db: Session,
    *,
    organization_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    payload: OrgUpdateRequest,
    request: Request | None = None,
) -> Organization:
    """Update organization settings and log audit event."""
    org = get_org_or_404(db, organization_id)
    changes = payload.model_dump(exclude_unset=True)
    for field, val in changes.items():
        setattr(org, field, val)
    record_audit_event(
        db,
        event_type="org.update",
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        resource_type="organization",
        resource_id=organization_id,
        request=request,
        metadata={"updated_fields": sorted(changes.keys())},
    )
    db.commit()
    return org


def list_org_members(db: Session, organization_id: uuid.UUID) -> list[MemberOut]:
    """List all members of an organization."""
    rows = db.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.organization_id == organization_id)
        .order_by(Membership.created_at)
    ).all()
    return [
        MemberOut(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=membership.role,
            joined_at=membership.created_at,
        )
        for membership, user in rows
    ]


def update_member_role(
    db: Session,
    *,
    organization_id: uuid.UUID,
    target_user_id: uuid.UUID,
    new_role: str,
    actor_user_id: uuid.UUID,
    actor_role: str,
    request: Request | None = None,
) -> Membership:
    """Change a member's role, enforcing owner-only rules for owner/admin changes."""
    membership = db.scalar(
        select(Membership).where(
            Membership.organization_id == organization_id,
            Membership.user_id == target_user_id,
        )
    )
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")

    if (membership.role in {"owner", "admin"} or new_role in {"owner", "admin"}) and (
        actor_role != "owner"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owners can assign or modify owner/admin roles",
        )
    if target_user_id == actor_user_id and membership.role == "owner" and new_role != "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Owner cannot demote themselves",
        )

    old_role = membership.role
    membership.role = new_role
    record_audit_event(
        db,
        event_type="role.change",
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        resource_type="membership",
        resource_id=membership.id,
        request=request,
        metadata={
            "target_user_id": str(target_user_id),
            "old_role": old_role,
            "new_role": new_role,
        },
    )
    db.commit()
    return membership


def create_invitation(
    db: Session,
    *,
    organization_id: uuid.UUID,
    invited_by: uuid.UUID,
    payload: InvitationCreateRequest,
    request: Request | None = None,
) -> tuple[Invitation, str]:
    """Create a 7-day invitation token."""
    raw_token, token_hash = generate_invite_token()
    inv = Invitation(
        id=uuid.uuid4(),
        organization_id=organization_id,
        email=payload.email.lower().strip(),
        role=payload.role,
        token_hash=token_hash,
        invited_by=invited_by,
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )
    db.add(inv)
    db.flush()
    record_audit_event(
        db,
        event_type="invitation.create",
        organization_id=organization_id,
        actor_user_id=invited_by,
        resource_type="invitation",
        resource_id=inv.id,
        request=request,
        metadata={"email": inv.email, "role": inv.role},
    )
    db.commit()
    return inv, raw_token


def list_invitations(db: Session, organization_id: uuid.UUID) -> list[Invitation]:
    """List invitations for an organization."""
    stmt = (
        select(Invitation)
        .where(Invitation.organization_id == organization_id)
        .order_by(Invitation.created_at.desc())
    )
    return list(db.scalars(stmt).all())


def accept_invitation(
    db: Session,
    *,
    token: str,
    full_name: str | None,
    password: str | None,
    request: Request | None = None,
) -> tuple[User, Organization, Membership]:
    """Accept an invitation and create/attach user membership."""
    token_hash = sha256_hex(token)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        from sqlalchemy import text

        org_id = db.scalar(
            text("SELECT lookup_invitation_org(:token_hash)"),
            {"token_hash": token_hash},
        )
        if org_id is not None:
            set_rls_org_context(db, org_id)
    inv = db.scalar(select(Invitation).where(Invitation.token_hash == token_hash))
    if inv is None or inv.accepted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invitation not found or already accepted",
        )
    expires = (
        inv.expires_at
        if inv.expires_at.tzinfo is not None
        else inv.expires_at.replace(tzinfo=UTC)
    )
    if expires <= datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Invitation expired",
        )

    set_rls_org_context(db, inv.organization_id)
    user = db.scalar(select(User).where(User.email == inv.email))
    if user is None:
        if not full_name or not password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="full_name and password are required for new users",
            )
        user = User(
            id=uuid.uuid4(),
            email=inv.email,
            full_name=full_name.strip(),
            password_hash=hash_password(password),
        )
        db.add(user)
        db.flush()

    existing_membership = db.scalar(
        select(Membership).where(
            Membership.organization_id == inv.organization_id,
            Membership.user_id == user.id,
        )
    )
    if existing_membership is not None:
        membership = existing_membership
    else:
        membership = Membership(
            id=uuid.uuid4(),
            organization_id=inv.organization_id,
            user_id=user.id,
            role=inv.role,
        )
        db.add(membership)

    inv.accepted_at = datetime.now(UTC)
    org = get_org_or_404(db, inv.organization_id)
    record_audit_event(
        db,
        event_type="invitation.accept",
        organization_id=inv.organization_id,
        actor_user_id=user.id,
        resource_type="invitation",
        resource_id=inv.id,
        request=request,
        metadata={"role": inv.role},
    )
    db.commit()
    return user, org, membership
