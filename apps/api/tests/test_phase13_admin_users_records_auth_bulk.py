"""Phase 13 tests: Admin user management, record clear, password reset, bulk process."""

import secrets
import uuid
from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.rate_limit import get_rate_limiter
from app.core.security import SessionData, get_session_store
from app.core.storage import get_storage_provider
from app.main import create_app
from app.models.document import Document
from app.models.identity import AuditEvent, Organization
from app.workers import celery_app as celery_module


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
        to_delete = [tok for tok, sess in self._s.items() if sess.user_id == user_id]
        for tok in to_delete:
            self._s.pop(tok, None)


class _AllowAllLimiter:
    def check_and_increment(self, key: str, limit: int, window_seconds: int) -> bool:
        return True


class _FakeStorage:
    def __init__(self) -> None:
        self.deleted: list[str] = []

    def delete_object(self, key: str) -> None:
        self.deleted.append(key)


@pytest.fixture()
def test_env(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[tuple[TestClient, sessionmaker[Session], _FakeStorage], None, None]:
    monkeypatch.setenv("APP_ENV", "local")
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
    storage = _FakeStorage()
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
    app.dependency_overrides[get_storage_provider] = lambda: storage

    with TestClient(app) as client:
        yield client, testing_session, storage

    get_settings.cache_clear()


def _login_super_admin(client: TestClient) -> None:
    res = client.post(
        "/api/v1/admin/login",
        json={"email": "super@vorzondocs.test", "password": "SuperSecretAdmin!99"},
    )
    assert res.status_code == 200


def test_admin_user_inspect_reset_and_delete(
    test_env: tuple[TestClient, sessionmaker[Session], _FakeStorage],
) -> None:
    client, db_factory, _ = test_env

    signup = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "alice@example.com",
            "full_name": "Alice Doe",
            "password": "StrongPassword!123",
            "organization_name": "Acme Co",
        },
    )
    assert signup.status_code == 201
    user_id = signup.json()["user_id"]

    _login_super_admin(client)

    users_res = client.get("/api/v1/admin/users?search=alice")
    assert users_res.status_code == 200
    assert len(users_res.json()) == 1
    assert users_res.json()[0]["email"] == "alice@example.com"

    detail_res = client.get(f"/api/v1/admin/users/{user_id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["full_name"] == "Alice Doe"
    assert len(detail["memberships"]) == 1

    reset_res = client.post(f"/api/v1/admin/users/{user_id}/reset-link")
    assert reset_res.status_code == 200
    assert "/reset-password?token=" in reset_res.json()["reset_url"]

    del_res = client.delete(f"/api/v1/admin/users/{user_id}")
    assert del_res.status_code == 200
    assert del_res.json()["email"] == "alice@example.com"

    with db_factory() as db:
        events = list(db.scalars(select(AuditEvent)).all())
        assert any(e.event_type == "admin.user_deleted" for e in events)


def test_admin_selective_record_clear(
    test_env: tuple[TestClient, sessionmaker[Session], _FakeStorage],
) -> None:
    client, db_factory, storage = test_env

    with db_factory() as db:
        org = Organization(id=uuid.uuid4(), name="Beta Corp", slug="beta-corp")
        db.add(org)
        db.flush()
        db.add(
            Document(
                id=uuid.uuid4(),
                organization_id=org.id,
                original_filename="failed.pdf",
                storage_key="orgs/beta/failed.pdf",
                mime_type="application/pdf",
                file_size_bytes=1024,
                file_sha256="a" * 64,
                status="FAILED",
            )
        )
        db.add(
            Document(
                id=uuid.uuid4(),
                organization_id=org.id,
                original_filename="approved.pdf",
                storage_key="orgs/beta/approved.pdf",
                mime_type="application/pdf",
                file_size_bytes=2048,
                file_sha256="b" * 64,
                status="APPROVED",
            )
        )
        db.commit()
        org_id = str(org.id)

    _login_super_admin(client)

    preview = client.post(
        "/api/v1/admin/records/preview",
        json={"target": "documents", "organization_id": org_id, "doc_status": "FAILED"},
    )
    assert preview.status_code == 200
    assert preview.json()["matching_count"] == 1

    bad_clear = client.post(
        "/api/v1/admin/records/clear",
        json={
            "target": "documents",
            "organization_id": org_id,
            "doc_status": "FAILED",
            "confirm_text": "NOPE",
        },
    )
    assert bad_clear.status_code == 400

    good_clear = client.post(
        "/api/v1/admin/records/clear",
        json={
            "target": "documents",
            "organization_id": org_id,
            "doc_status": "FAILED",
            "confirm_text": "CLEAR",
        },
    )
    assert good_clear.status_code == 200
    assert good_clear.json()["deleted_count"] == 1
    assert "orgs/beta/failed.pdf" in storage.deleted

    with db_factory() as db:
        remaining = list(db.scalars(select(Document)).all())
        assert len(remaining) == 1
        assert remaining[0].status == "APPROVED"


def test_password_reset_and_change_flow(
    test_env: tuple[TestClient, sessionmaker[Session], _FakeStorage],
) -> None:
    client, _, _ = test_env

    signup = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "bob@example.com",
            "full_name": "Bob Builder",
            "password": "OldPassword!123",
            "organization_name": "Build Co",
        },
    )
    assert signup.status_code == 201
    csrf = signup.json()["csrf_token"]

    # Change password while logged in
    chg = client.post(
        "/api/v1/auth/change-password",
        headers={"X-CSRF-Token": csrf},
        json={
            "current_password": "OldPassword!123",
            "new_password": "MidPassword!456",
        },
    )
    assert chg.status_code == 200

    # Forgot password -> reset password
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": "bob@example.com"})
    assert forgot.status_code == 200
    dev_url = forgot.json()["dev_reset_url"]
    assert dev_url is not None
    token = dev_url.split("token=")[1]

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "NewPassword!789"},
    )
    assert reset.status_code == 200

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": "NewPassword!789"},
    )
    assert login.status_code == 200

    # Verify old session was revoked upon password change/reset:
    # Create a session, reset password again, and verify old session fails /auth/me
    forgot2 = client.post("/api/v1/auth/forgot-password", json={"email": "bob@example.com"})
    token2 = forgot2.json()["dev_reset_url"].split("token=")[1]
    reset2 = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token2, "new_password": "FinalPassword!999"},
    )
    assert reset2.status_code == 200
    me_after_reset = client.get("/api/v1/auth/me")
    assert me_after_reset.status_code == 401


def test_admin_rejects_untrusted_origin_on_mutations(
    test_env: tuple[TestClient, sessionmaker[Session], _FakeStorage],
) -> None:
    client, _, _ = test_env
    _login_super_admin(client)

    res = client.post(
        "/api/v1/admin/records/clear",
        headers={"Origin": "https://evil-attacker.example"},
        json={"target": "documents", "confirm_text": "CLEAR"},
    )
    assert res.status_code == 403


def test_bulk_process_documents(
    test_env: tuple[TestClient, sessionmaker[Session], _FakeStorage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, db_factory, _ = test_env

    delayed: list[tuple[str, str]] = []

    def _fake_delay(doc_id: str, org_id: str, *args: Any, **kwargs: Any) -> None:
        delayed.append((doc_id, org_id))

    monkeypatch.setattr(celery_module.process_document_task, "delay", _fake_delay)

    signup = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "carol@example.com",
            "full_name": "Carol Ops",
            "password": "CarolPassword!123",
            "organization_name": "Ops Co",
        },
    )
    assert signup.status_code == 201
    org_id = uuid.UUID(signup.json()["organization_id"])
    csrf = signup.json()["csrf_token"]

    doc1_id = uuid.uuid4()
    doc2_id = uuid.uuid4()
    with db_factory() as db:
        db.add(
            Document(
                id=doc1_id,
                organization_id=org_id,
                original_filename="inv1.pdf",
                storage_key="orgs/ops/inv1.pdf",
                mime_type="application/pdf",
                file_size_bytes=500,
                file_sha256="c" * 64,
                status="UPLOADED",
            )
        )
        db.add(
            Document(
                id=doc2_id,
                organization_id=org_id,
                original_filename="inv2.pdf",
                storage_key="orgs/ops/inv2.pdf",
                mime_type="application/pdf",
                file_size_bytes=500,
                file_sha256="d" * 64,
                status="APPROVED",
            )
        )
        db.commit()

    res = client.post(
        "/api/v1/documents/bulk-process",
        headers={"X-CSRF-Token": csrf},
        json={"document_ids": [str(doc1_id), str(doc2_id)]},
    )
    assert res.status_code == 202
    body = res.json()
    assert body["queued_ids"] == [str(doc1_id)]
    assert len(body["skipped"]) == 1
    assert body["skipped"][0]["document_id"] == str(doc2_id)
    assert len(delayed) == 1
