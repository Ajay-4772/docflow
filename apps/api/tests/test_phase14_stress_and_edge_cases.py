"""Phase 14 stress, concurrency, cross-tenant, and edge-case tests."""

import secrets
import uuid
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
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
from app.models.identity import ApiKey, AuditEvent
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
        for tok in [t for t, s in self._s.items() if s.user_id == user_id]:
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
def stress_env(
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


def test_bulk_process_50_docs_limit_and_cross_tenant_isolation(
    stress_env: tuple[TestClient, sessionmaker[Session], _FakeStorage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, db_factory, _ = stress_env

    queued_calls: list[str] = []

    def _fake_delay(doc_id: str, org_id: str, *args: Any, **kwargs: Any) -> None:
        queued_calls.append(doc_id)

    monkeypatch.setattr(celery_module.process_document_task, "delay", _fake_delay)

    # Org A
    s_a = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "orga@example.com",
            "full_name": "Org A Owner",
            "password": "StrongPassword!123",
            "organization_name": "Org A",
        },
    )
    assert s_a.status_code == 201
    org_a_id = uuid.UUID(s_a.json()["organization_id"])
    csrf_a = s_a.json()["csrf_token"]
    cookies_a = dict(s_a.cookies)

    # Org B
    s_b = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "orgb@example.com",
            "full_name": "Org B Owner",
            "password": "StrongPassword!123",
            "organization_name": "Org B",
        },
    )
    assert s_b.status_code == 201
    org_b_id = uuid.UUID(s_b.json()["organization_id"])

    org_a_docs: list[str] = []
    org_b_docs: list[str] = []
    with db_factory() as db:
        for i in range(51):
            did = uuid.uuid4()
            db.add(
                Document(
                    id=did,
                    organization_id=org_a_id,
                    original_filename=f"a-{i}.pdf",
                    storage_key=f"orgs/a/{did}.pdf",
                    mime_type="application/pdf",
                    file_size_bytes=1000,
                    file_sha256=f"{i:064x}",
                    status="UPLOADED",
                )
            )
            org_a_docs.append(str(did))
        for j in range(3):
            did = uuid.uuid4()
            db.add(
                Document(
                    id=did,
                    organization_id=org_b_id,
                    original_filename=f"b-{j}.pdf",
                    storage_key=f"orgs/b/{did}.pdf",
                    mime_type="application/pdf",
                    file_size_bytes=1000,
                    file_sha256=f"{100 + j:064x}",
                    status="UPLOADED",
                )
            )
            org_b_docs.append(str(did))
        db.commit()

    # 51 docs exceeds max_length=50 -> 422
    over = client.post(
        "/api/v1/documents/bulk-process",
        cookies=cookies_a,
        headers={"X-CSRF-Token": csrf_a},
        json={"document_ids": org_a_docs},
    )
    assert over.status_code == 422

    # 50 Org A docs -> all 50 queued
    ok50 = client.post(
        "/api/v1/documents/bulk-process",
        cookies=cookies_a,
        headers={"X-CSRF-Token": csrf_a},
        json={"document_ids": org_a_docs[:50]},
    )
    assert ok50.status_code == 202
    assert len(ok50.json()["queued_ids"]) == 50
    assert ok50.json()["skipped"] == []

    # Cross-tenant Org B docs -> all skipped, never queued
    cross = client.post(
        "/api/v1/documents/bulk-process",
        cookies=cookies_a,
        headers={"X-CSRF-Token": csrf_a},
        json={"document_ids": org_b_docs},
    )
    assert cross.status_code == 202
    assert cross.json()["queued_ids"] == []
    assert len(cross.json()["skipped"]) == 3


def test_password_reset_token_replay_and_enumeration_resistance(
    stress_env: tuple[TestClient, sessionmaker[Session], _FakeStorage],
) -> None:
    client, _, _ = stress_env

    client.post(
        "/api/v1/auth/signup",
        json={
            "email": "replay@example.com",
            "full_name": "Replay User",
            "password": "InitialPassword!123",
            "organization_name": "Replay Co",
        },
    )

    # Non-existent email must still return 200 without dev_reset_url
    unknown = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "nobody@example.com"},
    )
    assert unknown.status_code == 200
    assert unknown.json()["dev_reset_url"] is None

    forgot = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "replay@example.com"},
    )
    assert forgot.status_code == 200
    token = forgot.json()["dev_reset_url"].split("token=")[1]

    first = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "ResetPassword!456"},
    )
    assert first.status_code == 200

    # Replay same token 5 times -> all must fail with 400
    for _ in range(5):
        replay = client.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": "HijackPassword!789"},
        )
        assert replay.status_code == 400


def test_admin_search_injection_resistance_and_100_doc_selective_clear(
    stress_env: tuple[TestClient, sessionmaker[Session], _FakeStorage],
) -> None:
    client, db_factory, storage = stress_env

    s = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "target@example.com",
            "full_name": "Target User",
            "password": "StrongPassword!123",
            "organization_name": "Target Co",
        },
    )
    assert s.status_code == 201
    user_id = uuid.UUID(s.json()["user_id"])
    org_id = uuid.UUID(s.json()["organization_id"])

    # Create an API key + 100 documents (50 old FAILED, 50 recent APPROVED)
    with db_factory() as db:
        db.add(
            ApiKey(
                id=uuid.uuid4(),
                organization_id=org_id,
                name="Test Key",
                key_prefix="df_live_test",
                key_hash=secrets.token_hex(32),
                scopes=["documents:read"],
                created_by=user_id,
            )
        )
        old_ts = datetime.now(UTC) - timedelta(days=45)
        for i in range(50):
            db.add(
                Document(
                    id=uuid.uuid4(),
                    organization_id=org_id,
                    uploaded_by=user_id,
                    original_filename=f"old-{i}.pdf",
                    storage_key=f"orgs/t/old-{i}.pdf",
                    mime_type="application/pdf",
                    file_size_bytes=512,
                    file_sha256=f"{i:064x}",
                    status="FAILED",
                    created_at=old_ts,
                )
            )
        for j in range(50):
            db.add(
                Document(
                    id=uuid.uuid4(),
                    organization_id=org_id,
                    uploaded_by=user_id,
                    original_filename=f"new-{j}.pdf",
                    storage_key=f"orgs/t/new-{j}.pdf",
                    mime_type="application/pdf",
                    file_size_bytes=512,
                    file_sha256=f"{500 + j:064x}",
                    status="APPROVED",
                )
            )
        db.commit()

    # Login as super admin
    assert (
        client.post(
            "/api/v1/admin/login",
            json={"email": "super@vorzondocs.test", "password": "SuperSecretAdmin!99"},
        ).status_code
        == 200
    )

    # SQL/XSS-like search payloads must safely return 200
    for payload in ["' OR 1=1 --", "%'; DROP TABLE users; --", "<script>alert(1)</script>"]:
        res = client.get("/api/v1/admin/users", params={"search": payload})
        assert res.status_code == 200

    # Selective clear: only FAILED docs older than 30 days
    preview = client.post(
        "/api/v1/admin/records/preview",
        json={
            "target": "documents",
            "organization_id": str(org_id),
            "doc_status": "FAILED",
            "older_than_days": 30,
        },
    )
    assert preview.status_code == 200
    assert preview.json()["matching_count"] == 50

    cleared = client.post(
        "/api/v1/admin/records/clear",
        json={
            "target": "documents",
            "organization_id": str(org_id),
            "doc_status": "FAILED",
            "older_than_days": 30,
            "confirm_text": "CLEAR",
        },
    )
    assert cleared.status_code == 200
    assert cleared.json()["deleted_count"] == 50
    assert len(storage.deleted) == 50

    # Delete user who owns org, docs, and API key
    del_res = client.delete(f"/api/v1/admin/users/{user_id}")
    assert del_res.status_code == 200

    with db_factory() as db:
        remaining_docs = list(db.scalars(select(Document)).all())
        assert len(remaining_docs) == 50
        events = list(db.scalars(select(AuditEvent)).all())
        assert any(e.event_type == "admin.user_deleted" for e in events)
        assert any(e.event_type == "admin.records_cleared" for e in events)


def test_concurrent_health_and_read_burst(
    stress_env: tuple[TestClient, sessionmaker[Session], _FakeStorage],
) -> None:
    client, _, _ = stress_env

    def _hit(_: int) -> int:
        return client.get("/api/v1/health").status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        codes = list(pool.map(_hit, range(25)))

    assert all(code == 200 for code in codes)
