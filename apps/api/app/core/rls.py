"""PostgreSQL Row-Level Security (RLS) session context helpers."""

import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session


def set_rls_org_context(db: Session, organization_id: uuid.UUID | None) -> None:
    """Bind app.current_org_id for the current PostgreSQL transaction.

    No-op on non-PostgreSQL dialects (e.g., SQLite in fast unit tests).
    """
    if db.bind is None or db.bind.dialect.name != "postgresql":
        return
    org_str = str(organization_id) if organization_id is not None else ""
    db.execute(
        text("SELECT set_config('app.current_org_id', :org_id, true)"),
        {"org_id": org_str},
    )


def set_rls_user_context(db: Session, user_id: uuid.UUID | None) -> None:
    """Bind app.current_user_id for membership resolution during login."""
    if db.bind is None or db.bind.dialect.name != "postgresql":
        return
    user_str = str(user_id) if user_id is not None else ""
    db.execute(
        text("SELECT set_config('app.current_user_id', :user_id, true)"),
        {"user_id": user_str},
    )


def set_rls_super_admin(db: Session, enabled: bool = True) -> None:
    """Bind app.is_super_admin for authenticated Super Admin endpoints only."""
    if db.bind is None or db.bind.dialect.name != "postgresql":
        return
    db.execute(
        text("SELECT set_config('app.is_super_admin', :flag, true)"),
        {"flag": "true" if enabled else "false"},
    )
