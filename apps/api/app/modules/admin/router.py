"""Isolated Platform Super Admin API routes (/api/v1/admin/*)."""

import base64
import contextlib
import hashlib
import hmac
import time
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.health import check_database_ready, check_redis_ready, check_storage_ready
from app.core.rate_limit import rate_limit
from app.core.rls import set_rls_super_admin
from app.core.security import SessionStore, get_session_store
from app.core.storage import StorageProvider, get_storage_provider
from app.models.document import Document
from app.models.identity import ApiKey, AuditEvent, Invitation, Membership, Organization, User
from app.models.usage import UsageRecord
from app.modules.audit.service import record_audit_event
from app.modules.auth.service import create_password_reset_for_user
from app.modules.quota.service import current_billing_month

router = APIRouter(prefix="/api/v1/admin", tags=["super-admin"])

ADMIN_COOKIE_NAME = "vorzon_docs_admin_session"
ADMIN_TTL_SECONDS = 60 * 60 * 8


def _sign_admin_token(email: str, secret: str) -> str:
    exp = int(time.time()) + ADMIN_TTL_SECONDS
    payload = f"{email}|{exp}".encode()
    b64 = base64.urlsafe_b64encode(payload).decode("ascii")
    sig = hmac.new(secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def _verify_admin_token(token: str, secret: str) -> str | None:
    try:
        b64, sig = token.split(".", 1)
        expected = hmac.new(
            secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        decoded = base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8")
        email, exp_str = decoded.split("|", 1)
        if int(exp_str) < int(time.time()):
            return None
        return email
    except Exception:
        return None


def require_super_admin(
    request: Request,
    db: Session = Depends(get_db),
) -> str:
    """Verify signed Super Admin session cookie, origin CSRF guard, and RLS context."""
    settings = get_settings()
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("Origin")
        if origin and origin not in settings.cors_origin_list:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Untrusted origin for admin mutation",
            )

    token = request.cookies.get(ADMIN_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Super admin authentication required",
        )
    email = _verify_admin_token(token, settings.super_admin_secret)
    if not email or not hmac.compare_digest(email.lower(), settings.super_admin_email.lower()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired super admin session",
        )
    set_rls_super_admin(db, True)
    return email


class AdminLoginRequest(BaseModel):
    """Super Admin credentials."""

    email: str
    password: str = Field(min_length=1, max_length=128)


class AdminSessionOut(BaseModel):
    """Authenticated Super Admin identity."""

    email: str
    role: str = "super_admin"


class AdminOrgSummary(BaseModel):
    """Organization summary for platform operations."""

    id: uuid.UUID
    name: str
    slug: str
    member_count: int
    document_count: int
    pages_used_this_month: int
    monthly_page_quota: int
    llm_cost_this_month_usd: Decimal
    llm_monthly_spend_cap_usd: Decimal
    llm_kill_switch: bool
    created_at: str


class AdminOrgUpdateRequest(BaseModel):
    """Update organization quotas or kill switch."""

    monthly_page_quota: int | None = Field(default=None, ge=1, le=1_000_000)
    llm_monthly_spend_cap_usd: Decimal | None = Field(default=None, ge=Decimal("0"))
    llm_kill_switch: bool | None = None


class AdminOverviewOut(BaseModel):
    """Platform-wide KPIs and infrastructure readiness."""

    billing_month: str
    total_organizations: int
    total_users: int
    total_documents: int
    documents_by_status: dict[str, int]
    pages_used_this_month: int
    llm_cost_this_month_usd: Decimal
    global_llm_kill_switch: bool
    checks: dict[str, dict[str, object]]


class AdminAuditItem(BaseModel):
    """Platform-wide audit event."""

    id: uuid.UUID
    organization_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    event_type: str
    resource_type: str | None
    ip_address: str | None
    metadata: dict[str, object] | None
    created_at: str


@router.post(
    "/login",
    response_model=AdminSessionOut,
    dependencies=[Depends(rate_limit(scope="admin_login", limit=10, window_seconds=60))],
)
def admin_login(payload: AdminLoginRequest, response: Response) -> AdminSessionOut:
    """Authenticate platform Super Admin and issue isolated HttpOnly cookie."""
    settings = get_settings()
    if not settings.super_admin_password:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SUPER_ADMIN_PASSWORD is not configured on the server",
        )
    email_ok = hmac.compare_digest(
        payload.email.strip().lower(), settings.super_admin_email.strip().lower()
    )
    pass_ok = hmac.compare_digest(payload.password, settings.super_admin_password)
    if not (email_ok and pass_ok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid super admin credentials",
        )
    token = _sign_admin_token(settings.super_admin_email, settings.super_admin_secret)
    is_local = settings.app_env == "local"
    samesite: Literal["lax", "none"] = "lax" if is_local else "none"
    response.set_cookie(
        key=ADMIN_COOKIE_NAME,
        value=token,
        max_age=ADMIN_TTL_SECONDS,
        httponly=True,
        secure=not is_local,
        samesite=samesite,
        path="/",
    )
    return AdminSessionOut(email=settings.super_admin_email)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def admin_logout(response: Response) -> None:
    """Clear Super Admin session cookie."""
    response.delete_cookie(ADMIN_COOKIE_NAME, path="/")


@router.get("/me", response_model=AdminSessionOut)
def admin_me(admin_email: str = Depends(require_super_admin)) -> AdminSessionOut:
    """Return authenticated Super Admin session."""
    return AdminSessionOut(email=admin_email)


@router.get("/overview", response_model=AdminOverviewOut)
def admin_overview(
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> AdminOverviewOut:
    """Return platform-wide counts, spend, and infrastructure checks."""
    settings = get_settings()
    month = current_billing_month()
    total_orgs = int(db.scalar(select(func.count(Organization.id))) or 0)
    total_users = int(db.scalar(select(func.count(User.id))) or 0)
    status_rows = db.execute(
        select(Document.status, func.count(Document.id)).group_by(Document.status)
    ).all()
    by_status = {str(st): int(cnt) for st, cnt in status_rows}
    total_docs = sum(by_status.values())

    pages_sum, cost_sum = db.execute(
        select(
            func.coalesce(func.sum(UsageRecord.pages_processed), 0),
            func.coalesce(func.sum(UsageRecord.llm_cost_usd), 0),
        ).where(UsageRecord.billing_month == month)
    ).one()

    db_status = check_database_ready()
    redis_status = check_redis_ready()
    storage_status = check_storage_ready()

    return AdminOverviewOut(
        billing_month=month,
        total_organizations=total_orgs,
        total_users=total_users,
        total_documents=total_docs,
        documents_by_status=by_status,
        pages_used_this_month=int(pages_sum or 0),
        llm_cost_this_month_usd=Decimal(str(cost_sum or 0)),
        global_llm_kill_switch=settings.global_llm_kill_switch,
        checks={
            "postgres": {"ok": db_status.ok, "detail": db_status.detail},
            "redis": {"ok": redis_status.ok, "detail": redis_status.detail},
            "storage": {"ok": storage_status.ok, "detail": storage_status.detail},
        },
    )


@router.get("/organizations", response_model=list[AdminOrgSummary])
def admin_list_organizations(
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> list[AdminOrgSummary]:
    """List all organizations with member, document, and monthly usage totals."""
    month = current_billing_month()
    orgs = list(db.scalars(select(Organization).order_by(desc(Organization.created_at))).all())

    member_counts: dict[uuid.UUID, int] = {
        row[0]: int(row[1])
        for row in db.execute(
            select(Membership.organization_id, func.count(Membership.id)).group_by(
                Membership.organization_id
            )
        ).all()
    }
    doc_counts: dict[uuid.UUID, int] = {
        row[0]: int(row[1])
        for row in db.execute(
            select(Document.organization_id, func.count(Document.id)).group_by(
                Document.organization_id
            )
        ).all()
    }
    usage_rows = db.execute(
        select(
            UsageRecord.organization_id,
            func.coalesce(func.sum(UsageRecord.pages_processed), 0),
            func.coalesce(func.sum(UsageRecord.llm_cost_usd), 0),
        )
        .where(UsageRecord.billing_month == month)
        .group_by(UsageRecord.organization_id)
    ).all()
    usage_map = {org_id: (int(p), Decimal(str(c))) for org_id, p, c in usage_rows}

    return [
        AdminOrgSummary(
            id=org.id,
            name=org.name,
            slug=org.slug,
            member_count=int(member_counts.get(org.id, 0)),
            document_count=int(doc_counts.get(org.id, 0)),
            pages_used_this_month=usage_map.get(org.id, (0, Decimal("0")))[0],
            monthly_page_quota=org.monthly_page_quota,
            llm_cost_this_month_usd=usage_map.get(org.id, (0, Decimal("0")))[1],
            llm_monthly_spend_cap_usd=org.llm_monthly_spend_cap_usd,
            llm_kill_switch=org.llm_kill_switch,
            created_at=org.created_at.isoformat(),
        )
        for org in orgs
    ]


@router.patch("/organizations/{org_id}", response_model=AdminOrgSummary)
def admin_update_organization(
    org_id: uuid.UUID,
    payload: AdminOrgUpdateRequest,
    request: Request,
    admin_email: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> AdminOrgSummary:
    """Update an organization's page quota, spend cap, or LLM kill switch."""
    org = db.get(Organization, org_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    if payload.monthly_page_quota is not None:
        org.monthly_page_quota = payload.monthly_page_quota
    if payload.llm_monthly_spend_cap_usd is not None:
        org.llm_monthly_spend_cap_usd = payload.llm_monthly_spend_cap_usd
    if payload.llm_kill_switch is not None:
        org.llm_kill_switch = payload.llm_kill_switch

    record_audit_event(
        db,
        event_type="admin.org_updated",
        organization_id=org.id,
        resource_type="organization",
        resource_id=org.id,
        request=request,
        metadata={
            "admin_email": admin_email,
            "monthly_page_quota": org.monthly_page_quota,
            "llm_monthly_spend_cap_usd": str(org.llm_monthly_spend_cap_usd),
            "llm_kill_switch": org.llm_kill_switch,
        },
    )
    db.commit()

    all_orgs = admin_list_organizations(_=admin_email, db=db)
    for item in all_orgs:
        if item.id == org_id:
            return item
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")


@router.get("/audit", response_model=list[AdminAuditItem])
def admin_audit_events(
    event_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> list[AdminAuditItem]:
    """List platform-wide audit events across all organizations."""
    stmt = select(AuditEvent).order_by(desc(AuditEvent.created_at)).limit(limit)
    if event_type:
        stmt = stmt.where(AuditEvent.event_type == event_type)
    rows = list(db.scalars(stmt).all())
    return [
        AdminAuditItem(
            id=row.id,
            organization_id=row.organization_id,
            actor_user_id=row.actor_user_id,
            event_type=row.event_type,
            resource_type=row.resource_type,
            ip_address=row.ip_address,
            metadata=row.event_metadata,
            created_at=row.created_at.isoformat(),
        )
        for row in rows
    ]


class AdminUserMembershipOut(BaseModel):
    """Organization membership info for a user."""

    organization_id: uuid.UUID
    organization_name: str
    organization_slug: str
    role: str


class AdminUserSummary(BaseModel):
    """User summary for Super Admin directory."""

    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool
    last_login_at: str | None
    created_at: str
    document_count: int
    memberships: list[AdminUserMembershipOut]


class AdminUserRecentDoc(BaseModel):
    """Recent document uploaded by a user."""

    id: uuid.UUID
    original_filename: str
    status: str
    organization_id: uuid.UUID
    created_at: str


class AdminUserDetail(AdminUserSummary):
    """Full user inspection payload."""

    updated_at: str
    recent_documents: list[AdminUserRecentDoc]
    recent_audit_events: list[AdminAuditItem]


class AdminUserUpdateRequest(BaseModel):
    """Toggle user active status."""

    is_active: bool


class AdminUserResetLinkOut(BaseModel):
    """One-time password reset link generated by Super Admin."""

    reset_url: str


class AdminUserDeleteOut(BaseModel):
    """Confirmation of user deletion."""

    deleted_user_id: uuid.UUID
    email: str


@router.get("/users", response_model=list[AdminUserSummary])
def admin_list_users(
    search: str | None = Query(default=None, max_length=120),
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> list[AdminUserSummary]:
    """List all users across all organizations."""
    stmt = select(User).order_by(desc(User.created_at))
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(User.email.ilike(pattern), User.full_name.ilike(pattern)))
    users = list(db.scalars(stmt).all())

    doc_counts: dict[uuid.UUID, int] = {
        uid: int(cnt)
        for uid, cnt in db.execute(
            select(Document.uploaded_by, func.count(Document.id))
            .where(Document.uploaded_by.is_not(None))
            .group_by(Document.uploaded_by)
        ).all()
        if uid is not None
    }
    membership_rows = db.execute(
        select(Membership, Organization)
        .join(Organization, Organization.id == Membership.organization_id)
    ).all()
    membership_map: dict[uuid.UUID, list[AdminUserMembershipOut]] = {}
    for membership, org in membership_rows:
        membership_map.setdefault(membership.user_id, []).append(
            AdminUserMembershipOut(
                organization_id=org.id,
                organization_name=org.name,
                organization_slug=org.slug,
                role=membership.role,
            )
        )

    return [
        AdminUserSummary(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            last_login_at=user.last_login_at.isoformat() if user.last_login_at else None,
            created_at=user.created_at.isoformat(),
            document_count=int(doc_counts.get(user.id, 0)),
            memberships=membership_map.get(user.id, []),
        )
        for user in users
    ]


@router.get("/users/{user_id}", response_model=AdminUserDetail)
def admin_get_user(
    user_id: uuid.UUID,
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> AdminUserDetail:
    """Inspect a user's profile, memberships, recent documents, and audit trail."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    membership_rows = db.execute(
        select(Membership, Organization)
        .join(Organization, Organization.id == Membership.organization_id)
        .where(Membership.user_id == user.id)
    ).all()
    memberships = [
        AdminUserMembershipOut(
            organization_id=org.id,
            organization_name=org.name,
            organization_slug=org.slug,
            role=membership.role,
        )
        for membership, org in membership_rows
    ]

    doc_count = int(
        db.scalar(select(func.count(Document.id)).where(Document.uploaded_by == user.id)) or 0
    )
    recent_docs = list(
        db.scalars(
            select(Document)
            .where(Document.uploaded_by == user.id)
            .order_by(desc(Document.created_at))
            .limit(10)
        ).all()
    )
    recent_events = list(
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.actor_user_id == user.id)
            .order_by(desc(AuditEvent.created_at))
            .limit(15)
        ).all()
    )

    return AdminUserDetail(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        last_login_at=user.last_login_at.isoformat() if user.last_login_at else None,
        created_at=user.created_at.isoformat(),
        updated_at=user.updated_at.isoformat(),
        document_count=doc_count,
        memberships=memberships,
        recent_documents=[
            AdminUserRecentDoc(
                id=doc.id,
                original_filename=doc.original_filename,
                status=doc.status,
                organization_id=doc.organization_id,
                created_at=doc.created_at.isoformat(),
            )
            for doc in recent_docs
        ],
        recent_audit_events=[
            AdminAuditItem(
                id=ev.id,
                organization_id=ev.organization_id,
                actor_user_id=ev.actor_user_id,
                event_type=ev.event_type,
                resource_type=ev.resource_type,
                ip_address=ev.ip_address,
                metadata=ev.event_metadata,
                created_at=ev.created_at.isoformat(),
            )
            for ev in recent_events
        ],
    )


@router.patch("/users/{user_id}", response_model=AdminUserSummary)
def admin_update_user(
    user_id: uuid.UUID,
    payload: AdminUserUpdateRequest,
    request: Request,
    admin_email: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
    session_store: SessionStore = Depends(get_session_store),
) -> AdminUserSummary:
    """Activate or suspend a user account."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    user.is_active = payload.is_active
    record_audit_event(
        db,
        event_type="admin.user_updated",
        resource_type="user",
        resource_id=user.id,
        request=request,
        metadata={
            "admin_email": admin_email,
            "user_email": user.email,
            "is_active": user.is_active,
        },
    )
    db.commit()
    if not user.is_active:
        session_store.delete_user_sessions(user.id)

    detail = admin_get_user(user_id=user_id, _=admin_email, db=db)
    return AdminUserSummary(
        id=detail.id,
        email=detail.email,
        full_name=detail.full_name,
        is_active=detail.is_active,
        last_login_at=detail.last_login_at,
        created_at=detail.created_at,
        document_count=detail.document_count,
        memberships=detail.memberships,
    )


@router.post("/users/{user_id}/reset-link", response_model=AdminUserResetLinkOut)
def admin_generate_user_reset_link(
    user_id: uuid.UUID,
    request: Request,
    admin_email: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> AdminUserResetLinkOut:
    """Generate a one-time password reset link for a user."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    reset_url = create_password_reset_for_user(db, user, request=request, send_email=False)
    record_audit_event(
        db,
        event_type="admin.user_reset_link_created",
        resource_type="user",
        resource_id=user.id,
        request=request,
        metadata={"admin_email": admin_email, "user_email": user.email},
    )
    db.commit()
    return AdminUserResetLinkOut(reset_url=reset_url)


@router.delete("/users/{user_id}", response_model=AdminUserDeleteOut)
def admin_delete_user(
    user_id: uuid.UUID,
    request: Request,
    admin_email: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
    session_store: SessionStore = Depends(get_session_store),
) -> AdminUserDeleteOut:
    """Delete a user account while preserving immutable audit history."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    deleted_email = user.email
    record_audit_event(
        db,
        event_type="admin.user_deleted",
        resource_type="user",
        resource_id=user.id,
        request=request,
        metadata={"admin_email": admin_email, "deleted_user_email": deleted_email},
    )
    db.delete(user)
    db.commit()
    session_store.delete_user_sessions(user_id)
    return AdminUserDeleteOut(deleted_user_id=user_id, email=deleted_email)


RecordTarget = Literal["documents", "usage_records", "invitations", "api_keys"]


class AdminRecordsFilter(BaseModel):
    """Selective database record filter."""

    target: RecordTarget
    organization_id: uuid.UUID | None = None
    doc_status: str | None = None
    older_than_days: int | None = Field(default=None, ge=0, le=3650)


class AdminRecordsPreviewOut(BaseModel):
    """Count of records matching selective clear filter."""

    target: RecordTarget
    matching_count: int


class AdminRecordsClearRequest(AdminRecordsFilter):
    """Execute selective record clear with explicit confirmation."""

    confirm_text: str = Field(min_length=1, max_length=20)


class AdminRecordsClearOut(BaseModel):
    """Result of selective database record clear."""

    target: RecordTarget
    deleted_count: int


def _build_record_conditions(payload: AdminRecordsFilter) -> list[object]:
    cutoff: datetime | None = None
    if payload.older_than_days is not None and payload.older_than_days > 0:
        cutoff = datetime.now(UTC) - timedelta(days=payload.older_than_days)

    if payload.target == "documents":
        conds: list[object] = []
        if payload.organization_id is not None:
            conds.append(Document.organization_id == payload.organization_id)
        if payload.doc_status and payload.doc_status.strip():
            conds.append(Document.status == payload.doc_status.strip().upper())
        if cutoff is not None:
            conds.append(Document.created_at < cutoff)
        return conds

    if payload.target == "usage_records":
        conds = []
        if payload.organization_id is not None:
            conds.append(UsageRecord.organization_id == payload.organization_id)
        if cutoff is not None:
            conds.append(UsageRecord.created_at < cutoff)
        return conds

    if payload.target == "invitations":
        conds = []
        if payload.organization_id is not None:
            conds.append(Invitation.organization_id == payload.organization_id)
        if cutoff is not None:
            conds.append(Invitation.created_at < cutoff)
        return conds

    conds = []
    if payload.organization_id is not None:
        conds.append(ApiKey.organization_id == payload.organization_id)
    if cutoff is not None:
        conds.append(ApiKey.created_at < cutoff)
    return conds


@router.post("/records/preview", response_model=AdminRecordsPreviewOut)
def admin_preview_records(
    payload: AdminRecordsFilter,
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> AdminRecordsPreviewOut:
    """Count how many records match the selective clear criteria."""
    conds = _build_record_conditions(payload)
    model_map: dict[RecordTarget, Any] = {
        "documents": Document,
        "usage_records": UsageRecord,
        "invitations": Invitation,
        "api_keys": ApiKey,
    }
    model = model_map[payload.target]
    stmt = select(func.count(model.id))
    for cond in conds:
        stmt = stmt.where(cond)  # type: ignore[arg-type]
    count = int(db.scalar(stmt) or 0)
    return AdminRecordsPreviewOut(target=payload.target, matching_count=count)


@router.post("/records/clear", response_model=AdminRecordsClearOut)
def admin_clear_records(
    payload: AdminRecordsClearRequest,
    request: Request,
    admin_email: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
    storage: StorageProvider = Depends(get_storage_provider),
) -> AdminRecordsClearOut:
    """Selectively delete database records (immutable audit_events are never deleted)."""
    if payload.confirm_text.strip() != "CLEAR":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation text must be exactly 'CLEAR'",
        )

    conds = _build_record_conditions(payload)

    if payload.target == "documents":
        key_stmt = select(Document.storage_key)
        for cond in conds:
            key_stmt = key_stmt.where(cond)  # type: ignore[arg-type]
        storage_keys = list(db.scalars(key_stmt).all())
        for key in storage_keys:
            with contextlib.suppress(Exception):
                storage.delete_object(key)

    model_map = {
        "documents": Document,
        "usage_records": UsageRecord,
        "invitations": Invitation,
        "api_keys": ApiKey,
    }
    model = model_map[payload.target]
    del_stmt = delete(model)
    for cond in conds:
        del_stmt = del_stmt.where(cond)  # type: ignore[arg-type]
    result = db.execute(del_stmt)
    deleted_count = int(result.rowcount or 0)

    record_audit_event(
        db,
        event_type="admin.records_cleared",
        organization_id=payload.organization_id,
        resource_type=payload.target,
        request=request,
        metadata={
            "admin_email": admin_email,
            "target": payload.target,
            "doc_status": payload.doc_status,
            "older_than_days": payload.older_than_days,
            "deleted_count": deleted_count,
        },
    )
    db.commit()
    return AdminRecordsClearOut(target=payload.target, deleted_count=deleted_count)
