"""Phase 12 tests: Isolated Super Admin authentication, org management, and platform audit."""

import secrets
import uuid
from collections.abc import Generator
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.rate_limit import get_rate_limiter
from app.core.security import SessionData, get_session_store
from app.main import create_app


class _MemSessions:
    def __init__(self) -> None:
        self._s: dict[str, SessionData] = {}

    def create(self, user_id: uuid.UUID, organization_id: uuid.UUID) -> tuple[str, SessionData]:
        t = secrets.token_urlsafe(32)
        c = secrets.token_urlsafe(24)
        d = SessionData(user_id=user_id, organization_id=organization_id, csrf_token=c)
        self._s[t] = d
        return t, d

    def get(self, session_token: str) -> SessionData | None:
        return self._s.get(session_token)

    def delete(self, session_token: str) -> None:
        self._s.pop(session_token, None)

    def delete_user_sessions(self, user_id: uuid.UUID) -> None:
        for tok in [t for t, s in self._s.items() if s.user_id == user_id]:
            self._s.pop(tok, None)


class _AllowAllLimiter:
    def check_and_increment(self, key: str, limit: int, window_seconds: int) -> bool:
        return True


@pytest.fixture()
def admin_env(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    monkeypatch.setenv("SUPER_ADMIN_EMAIL", "super@vorzondocs.test")
    monkeypatch.setenv("SUPER_ADMIN_PASSWORD", "SuperSecretAdmin!99")
    monkeypatch.setenv("SUPER_ADMIN_SECRET", "test-signing-secret-xyz")
    get_settings.cache_clear()

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    sessions = _MemSessions()
    limiter = _AllowAllLimiter()
    app = create_app()

    def override_db() -> Generator[Session, None, None]:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_session_store] = lambda: sessions
    app.dependency_overrides[get_rate_limiter] = lambda: limiter

    with TestClient(app) as client:
        yield client, testing_session

    get_settings.cache_clear()


def test_super_admin_login_monitor_and_manage_orgs(
    admin_env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """Verify Super Admin auth, platform overview, org quota/kill-switch control, and audit."""
    client, _ = admin_env

    # 1. Unauthenticated access blocked
    assert client.get("/api/v1/admin/overview").status_code == 401

    # 2. Seed a tenant org and a failed login event
    signup_res = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "tenant@example.com",
            "password": "StrongPassword!123",
            "full_name": "Tenant Owner",
            "organization_name": "Tenant Co",
        },
    )
    assert signup_res.status_code == 201
    org_id = signup_res.json()["organization_id"]

    fail_login = client.post(
        "/api/v1/auth/login",
        json={"email": "missing@example.com", "password": "wrong"},
    )
    assert fail_login.status_code == 401

    # 3. Wrong super admin password rejected
    bad_admin = client.post(
        "/api/v1/admin/login",
        json={"email": "super@vorzondocs.test", "password": "wrong"},
    )
    assert bad_admin.status_code == 401

    # 4. Valid super admin login
    good_admin = client.post(
        "/api/v1/admin/login",
        json={"email": "super@vorzondocs.test", "password": "SuperSecretAdmin!99"},
    )
    assert good_admin.status_code == 200
    assert good_admin.json()["role"] == "super_admin"

    # 5. Overview & organization listing
    ov = client.get("/api/v1/admin/overview")
    assert ov.status_code == 200
    assert ov.json()["total_organizations"] == 1
    assert ov.json()["total_users"] == 1

    orgs = client.get("/api/v1/admin/organizations").json()
    assert len(orgs) == 1
    assert orgs[0]["name"] == "Tenant Co"

    # 6. Update org quota, spend cap, and kill switch
    patch_res = client.patch(
        f"/api/v1/admin/organizations/{org_id}",
        json={
            "monthly_page_quota": 2500,
            "llm_monthly_spend_cap_usd": "100.00",
            "llm_kill_switch": True,
        },
    )
    assert patch_res.status_code == 200
    updated: dict[str, Any] = patch_res.json()
    assert updated["monthly_page_quota"] == 2500
    assert Decimal(str(updated["llm_monthly_spend_cap_usd"])) == Decimal("100.00")
    assert updated["llm_kill_switch"] is True

    # 7. Platform-wide audit includes auth.login_failed and admin.org_updated
    audit_rows = client.get("/api/v1/admin/audit").json()
    event_types = [row["event_type"] for row in audit_rows]
    assert "auth.login_failed" in event_types
    assert "admin.org_updated" in event_types

    # 8. Logout clears session
    assert client.post("/api/v1/admin/logout").status_code == 204
    assert client.get("/api/v1/admin/me").status_code == 401
