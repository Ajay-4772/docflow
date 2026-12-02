"""Per-organization quota, concurrency, LLM spend tracking, and kill-switch service."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.document import Document
from app.models.identity import Organization
from app.models.usage import UsageRecord
from app.modules.audit.service import record_audit_event


def current_billing_month() -> str:
    """Return current UTC YYYY-MM billing month string."""
    return datetime.now(UTC).strftime("%Y-%m")


def get_org_usage_totals(
    db: Session,
    organization_id: uuid.UUID,
    billing_month: str | None = None,
) -> tuple[int, Decimal, int]:
    """Return (pages_used, llm_cost_usd, active_jobs) for the organization."""
    month = billing_month or current_billing_month()
    row = db.execute(
        select(
            func.coalesce(func.sum(UsageRecord.pages_processed), 0),
            func.coalesce(func.sum(UsageRecord.llm_cost_usd), Decimal("0")),
        ).where(
            UsageRecord.organization_id == organization_id,
            UsageRecord.billing_month == month,
        )
    ).one()
    pages_used = int(row[0] or 0)
    cost_used = Decimal(str(row[1] or "0"))

    active_jobs = int(
        db.scalar(
            select(func.count())
            .select_from(Document)
            .where(
                Document.organization_id == organization_id,
                Document.status.in_(("QUEUED", "PROCESSING")),
            )
        )
        or 0
    )
    return pages_used, cost_used, active_jobs


def check_org_processing_quota(db: Session, organization_id: uuid.UUID) -> None:
    """Enforce kill switches, monthly page quota, LLM spend cap, and max concurrent jobs."""
    settings = get_settings()
    if settings.global_llm_kill_switch:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Document processing is temporarily paused by platform kill switch",
        )

    org = db.get(Organization, organization_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    if org.llm_kill_switch:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization processing kill switch is enabled",
        )

    pages_used, cost_used, active_jobs = get_org_usage_totals(db, organization_id)

    if pages_used >= org.monthly_page_quota:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Monthly page quota reached ({pages_used}/{org.monthly_page_quota} pages)"
            ),
        )
    if cost_used >= org.llm_monthly_spend_cap_usd:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Monthly LLM spend cap reached (${cost_used}/${org.llm_monthly_spend_cap_usd})"
            ),
        )
    if active_jobs >= settings.max_concurrent_jobs_per_org:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Maximum concurrent jobs ({settings.max_concurrent_jobs_per_org}) reached"
            ),
        )


def record_document_usage(
    db: Session,
    *,
    organization_id: uuid.UUID,
    document_id: uuid.UUID,
    pages_processed: int,
    llm_cost_usd: Decimal,
) -> UsageRecord:
    """Idempotently record page and LLM cost usage for a document."""
    existing = db.scalar(
        select(UsageRecord).where(
            UsageRecord.organization_id == organization_id,
            UsageRecord.document_id == document_id,
        )
    )
    if existing is not None:
        existing.pages_processed = max(existing.pages_processed, pages_processed)
        existing.llm_cost_usd = max(existing.llm_cost_usd, llm_cost_usd)
        db.commit()
        db.refresh(existing)
        return existing

    rec = UsageRecord(
        id=uuid.uuid4(),
        organization_id=organization_id,
        document_id=document_id,
        billing_month=current_billing_month(),
        pages_processed=pages_processed,
        llm_cost_usd=llm_cost_usd,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def set_org_kill_switch(
    db: Session,
    *,
    organization_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    enabled: bool,
) -> Organization:
    """Enable or disable organization LLM processing kill switch."""
    org = db.get(Organization, organization_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    org.llm_kill_switch = enabled
    record_audit_event(
        db,
        event_type="org.kill_switch",
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        resource_type="organization",
        resource_id=organization_id,
        metadata={"llm_kill_switch": enabled},
    )
    db.commit()
    db.refresh(org)
    return org
