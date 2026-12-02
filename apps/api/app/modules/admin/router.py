"""Isolated Platform Super Admin API routes (/api/v1/admin/*)."""

import base64
import hashlib
import hmac
import time
import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.health import check_database_ready, check_redis_ready, check_storage_ready
from app.core.rate_limit import rate_limit
from app.core.rls import set_rls_super_admin
from app.models.document import Document
from app.models.identity import AuditEvent, Membership, Organization, User
from app.models.usage import UsageRecord
from app.modules.audit.service import record_audit_event
from app.modules.quota.service import current_billing_month

router = APIRouter(prefix="/api/v1/admin", tags=["super-admin"])

ADMIN_COOKIE_NAME = "docflow_admin_session"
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
    """Verify signed Super Admin session cookie and enable super-admin RLS context."""
    settings = get_settings()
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
