"""Phase 8 tests: quotas, concurrency limits, LLM spend cap, kill switch, and rate limiting."""

import hashlib
import secrets
import uuid
from collections.abc import Generator
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.rate_limit import get_rate_limiter
from app.core.security import SessionData, get_session_store
from app.core.storage import StoredObjectMeta, get_storage_provider
from app.main import create_app
from app.modules.quota.service import record_document_usage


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


class _MemStorage:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    def generate_presigned_put(self, *, key: str, content_type: str, expires_in: int = 300) -> str:
        return f"https://storage.local/put/{key}"

    def generate_presigned_get(
        self,
        *,
        key: str,
        filename: str,
        expires_in: int = 300,
        disposition: str = "inline",
    ) -> str:
        return f"https://storage.local/get/{key}"

    def head_object(self, key: str) -> StoredObjectMeta | None:
        item = self.objects.get(key)
        return (
            StoredObjectMeta(content_length=len(item[0]), content_type=item[1], etag='"m"')
            if item
            else None
        )

    def get_header_bytes(self, key: str, num_bytes: int = 16) -> bytes:
        return self.objects[key][0][:num_bytes]

    def get_bytes(self, key: str) -> bytes:
        return self.objects[key][0]

    def put_bytes(self, *, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)

    def delete_object(self, key: str) -> None:
        self.objects.pop(key, None)


class _InMemoryRateLimiter:
    def __init__(self, max_hits: int | None = None) -> None:
        self._counts: dict[str, int] = {}
        self._max_hits = max_hits

    def check_and_increment(self, key: str, limit: int, window_seconds: int) -> bool:
        self._counts[key] = self._counts.get(key, 0) + 1
        effective = self._max_hits if self._max_hits is not None else limit
        return self._counts[key] <= effective


@pytest.fixture()
def quota_env() -> Generator[
    tuple[TestClient, sessionmaker[Session], _MemStorage, _InMemoryRateLimiter], None, None
]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    sessions = _MemSessions()
    storage = _MemStorage()
    limiter = _InMemoryRateLimiter()
    app = create_app()

    def override_db() -> Generator[Session, None, None]:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_session_store] = lambda: sessions
    app.dependency_overrides[get_storage_provider] = lambda: storage
    app.dependency_overrides[get_rate_limiter] = lambda: limiter

    with TestClient(app) as client:
        yield client, testing_session, storage, limiter


def test_quota_kill_switch_usage_and_rate_limit(
    quota_env: tuple[TestClient, sessionmaker[Session], _MemStorage, _InMemoryRateLimiter],
) -> None:
    client, session_factory, storage, limiter = quota_env

    signup = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "quota@orga.in",
            "full_name": "Quota Owner",
            "password": "StrongPassword!123",
            "organization_name": "Quota Org",
        },
    ).json()
    csrf = signup["csrf_token"]
    org_id = uuid.UUID(signup["organization_id"])

    # Upload a valid PDF
    pdf_bytes = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n"
    sha = hashlib.sha256(pdf_bytes).hexdigest()
    p = client.post(
        "/api/v1/documents/presign",
        headers={"X-CSRF-Token": csrf},
        json={
            "filename": "q.pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": len(pdf_bytes),
            "file_sha256": sha,
        },
    ).json()
    storage.objects[p["storage_key"]] = (pdf_bytes, "application/pdf")
    doc = client.post(
        f"/api/v1/documents/{p['document_id']}/confirm",
        headers={"X-CSRF-Token": csrf},
        json={
            "storage_key": p["storage_key"],
            "original_filename": "q.pdf",
            "mime_type": "application/pdf",
            "file_sha256": sha,
        },
    ).json()
    doc_id = uuid.UUID(doc["id"])

    # 1. Enable org kill switch -> processing must be blocked with 403
    ks_res = client.patch(
        "/api/v1/usage/controls",
        headers={"X-CSRF-Token": csrf},
        json={"llm_kill_switch": True},
    )
    assert ks_res.status_code == 200
    assert ks_res.json()["llm_kill_switch"] is True

    with patch("app.modules.documents.router.process_document_task.delay"):
        blocked_ks = client.post(
            f"/api/v1/documents/{doc_id}/process",
            headers={"X-CSRF-Token": csrf},
        )
        assert blocked_ks.status_code == 403

    # Disable kill switch
    client.patch(
        "/api/v1/usage/controls",
        headers={"X-CSRF-Token": csrf},
        json={"llm_kill_switch": False},
    )

    # 2. Record 100 pages (default monthly quota) idempotently -> next process blocked with 429
    with session_factory() as db:
        record_document_usage(
            db,
            organization_id=org_id,
            document_id=doc_id,
            pages_processed=100,
            llm_cost_usd=Decimal("0.050000"),
        )
        # Idempotent re-record does not double-count
        record_document_usage(
            db,
            organization_id=org_id,
            document_id=doc_id,
            pages_processed=100,
            llm_cost_usd=Decimal("0.050000"),
        )

    summary = client.get("/api/v1/usage/summary").json()
    assert summary["pages_used"] == 100
    assert Decimal(summary["llm_cost_usd"]) == Decimal("0.050000")

    with patch("app.modules.documents.router.process_document_task.delay"):
        blocked_quota = client.post(
            f"/api/v1/documents/{doc_id}/process",
            headers={"X-CSRF-Token": csrf},
        )
        assert blocked_quota.status_code == 429
        assert "Monthly page quota reached" in blocked_quota.json()["detail"]

    # 3. Rate limiter enforcement -> 429 when limit exceeded
    limiter._max_hits = 0
    rl_res = client.post(
        "/api/v1/documents/presign",
        headers={"X-CSRF-Token": csrf},
        json={
            "filename": "q2.pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": len(pdf_bytes),
            "file_sha256": sha,
        },
    )
    assert rl_res.status_code == 429
