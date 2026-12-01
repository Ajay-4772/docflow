"""Phase 2 tests: auth, CSRF, roles, API keys, audit log, and cross-tenant isolation."""

import secrets
import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.security import SessionData, get_session_store
from app.main import create_app
from app.models.identity import AuditEvent


class InMemorySessionStore:
    """Deterministic in-memory session store for fast isolated tests."""

    def __init__(self) -> None:
        self._sessions: dict[str, SessionData] = {}

    def create(self, user_id: uuid.UUID, organization_id: uuid.UUID) -> tuple[str, SessionData]:
        token = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(24)
        data = SessionData(user_id=user_id, organization_id=organization_id, csrf_token=csrf)
        self._sessions[token] = data
        return token, data

    def get(self, session_token: str) -> SessionData | None:
        return self._sessions.get(session_token)

    def delete(self, session_token: str) -> None:
        self._sessions.pop(session_token, None)


@pytest.fixture()
def test_env() -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session_store = InMemorySessionStore()

    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_session_store] = lambda: session_store

    with TestClient(app) as client:
        yield client, testing_session


def _signup(client: TestClient, email: str, org_name: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "full_name": "Test Owner",
            "password": "StrongPassword!123",
            "organization_name": org_name,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()  # type: ignore[no-any-return]


def test_signup_login_csrf_and_audit_trail(
    test_env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = test_env
    data = _signup(client, "owner@alpha.in", "Alpha GST Services")
    assert data["role"] == "owner"
    csrf = data["csrf_token"]

    # State-changing request without CSRF header must fail with 403
    no_csrf = client.patch("/api/v1/orgs/current", json={"gstin": "27AABCU9603R1ZM"})
    assert no_csrf.status_code == 403

    # With valid CSRF header, update succeeds
    with_csrf = client.patch(
        "/api/v1/orgs/current",
        headers={"X-CSRF-Token": csrf},
        json={"gstin": "27AABCU9603R1ZM", "state_code": "27"},
    )
    assert with_csrf.status_code == 200
    assert with_csrf.json()["gstin"] == "27AABCU9603R1ZM"

    # Wrong password fails and records failed login audit event
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@alpha.in", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    with session_factory() as db:
        events = list(db.scalars(select(AuditEvent)).all())
        types = {e.event_type for e in events}
        assert {"auth.signup", "org.update", "auth.login_failed"} <= types


def test_cross_tenant_isolation_and_role_permissions(
    test_env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = test_env

    # Org A owner creates an API key and invites a viewer
    org_a = _signup(client, "owner@orga.in", "Org A")
    csrf_a = org_a["csrf_token"]

    key_res = client.post(
        "/api/v1/api-keys",
        headers={"X-CSRF-Token": csrf_a},
        json={"name": "Org A CI Key"},
    )
    assert key_res.status_code == 201
    raw_key_a = key_res.json()["raw_key"]

    inv_res = client.post(
        "/api/v1/orgs/invitations",
        headers={"X-CSRF-Token": csrf_a},
        json={"email": "viewer@orga.in", "role": "viewer"},
    )
    assert inv_res.status_code == 201
    invite_token = inv_res.json()["invite_token"]

    # Sign up Org B in a fresh cookie jar (simulate separate tenant)
    client.cookies.clear()
    org_b = _signup(client, "owner@orgb.in", "Org B")
    assert org_b["organization_id"] != org_a["organization_id"]

    # Org B cannot see Org A's API keys, invitations, or members
    assert client.get("/api/v1/api-keys").json() == []
    assert client.get("/api/v1/orgs/invitations").json() == []
    members_b = client.get("/api/v1/orgs/members").json()
    assert len(members_b) == 1
    assert members_b[0]["email"] == "owner@orgb.in"

    # Org B cannot revoke Org A's API key
    del_res = client.delete(
        f"/api/v1/api-keys/{key_res.json()['id']}",
        headers={"X-CSRF-Token": org_b["csrf_token"]},
    )
    assert del_res.status_code == 404

    # Accept invitation as viewer in Org A
    client.cookies.clear()
    accept_res = client.post(
        "/api/v1/orgs/invitations/accept",
        json={
            "token": invite_token,
            "full_name": "Viewer User",
            "password": "ViewerPassword!123",
        },
    )
    assert accept_res.status_code == 200
    assert accept_res.json()["role"] == "viewer"

    login_viewer = client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@orga.in", "password": "ViewerPassword!123"},
    )
    assert login_viewer.status_code == 200
    viewer_csrf = login_viewer.json()["csrf_token"]

    # Viewer cannot create API keys, update org, or read audit log
    assert (
        client.post(
            "/api/v1/api-keys",
            headers={"X-CSRF-Token": viewer_csrf},
            json={"name": "Blocked"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            "/api/v1/orgs/current",
            headers={"X-CSRF-Token": viewer_csrf},
            json={"name": "Hacked"},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/audit-events").status_code == 403

    # API key auth works for Org A, and fails after revocation by Org A owner
    client.cookies.clear()
    api_org_res = client.get(
        "/api/v1/orgs/current",
        headers={"Authorization": f"Bearer {raw_key_a}"},
    )
    assert api_org_res.status_code == 200
    assert api_org_res.json()["id"] == org_a["organization_id"]

    # Log back in as Org A owner and revoke key
    owner_login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@orga.in", "password": "StrongPassword!123"},
    )
    assert owner_login.status_code == 200
    revoke_res = client.delete(
        f"/api/v1/api-keys/{key_res.json()['id']}",
        headers={"X-CSRF-Token": owner_login.json()["csrf_token"]},
    )
    assert revoke_res.status_code == 200
    assert revoke_res.json()["revoked_at"] is not None

    # Revoked API key is rejected
    client.cookies.clear()
    rejected = client.get(
        "/api/v1/orgs/current",
        headers={"Authorization": f"Bearer {raw_key_a}"},
    )
    assert rejected.status_code == 401
