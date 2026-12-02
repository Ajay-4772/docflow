"""Usage, quota, and kill-switch API routes."""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.identity import Organization
from app.modules.auth.deps import ActorContext, get_current_actor, require_roles
from app.modules.quota.service import (
    current_billing_month,
    get_org_usage_totals,
    set_org_kill_switch,
)

router = APIRouter(prefix="/api/v1/usage", tags=["usage"])


class UsageSummaryOut(BaseModel):
    """Current month usage, quotas, and kill-switch status."""

    billing_month: str
    pages_used: int
    monthly_page_quota: int
    llm_cost_usd: Decimal
    llm_monthly_spend_cap_usd: Decimal
    active_jobs: int
    max_concurrent_jobs: int
    llm_kill_switch: bool
    global_llm_kill_switch: bool


class KillSwitchUpdateRequest(BaseModel):
    """Toggle organization LLM kill switch."""

    llm_kill_switch: bool


@router.get("/summary", response_model=UsageSummaryOut)
def get_usage_summary(
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> UsageSummaryOut:
    """Return current billing month usage and quota limits for the active org."""
    settings = get_settings()
    org = db.get(Organization, actor.organization_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    pages_used, cost_used, active_jobs = get_org_usage_totals(db, actor.organization_id)
    return UsageSummaryOut(
        billing_month=current_billing_month(),
        pages_used=pages_used,
        monthly_page_quota=org.monthly_page_quota,
        llm_cost_usd=cost_used,
        llm_monthly_spend_cap_usd=org.llm_monthly_spend_cap_usd,
        active_jobs=active_jobs,
        max_concurrent_jobs=settings.max_concurrent_jobs_per_org,
        llm_kill_switch=org.llm_kill_switch,
        global_llm_kill_switch=settings.global_llm_kill_switch,
    )


@router.patch("/controls", response_model=UsageSummaryOut)
def patch_usage_controls(
    payload: KillSwitchUpdateRequest,
    actor: ActorContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> UsageSummaryOut:
    """Toggle organization LLM kill switch (owner/admin only)."""
    assert actor.user_id is not None
    set_org_kill_switch(
        db,
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        enabled=payload.llm_kill_switch,
    )
    return get_usage_summary(actor=actor, db=db)
