"""Phase 3 tests: state machine, magic-byte validation, presign/confirm, list, and isolation."""

import hashlib
import secrets
import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.security import SessionData, get_session_store
from app.core.storage import StoredObjectMeta, get_storage_provider
from app.main import create_app
from app.modules.documents.state_machine import (
    DocumentStatus,
    InvalidStateTransitionError,
    assert_valid_transition,
)


class InMemorySessionStore:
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


class InMemoryStorageProvider:
    """In-memory S3 stand-in for testing presigned upload/confirm flows."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    def generate_presigned_put(self, *, key: str, content_type: str, expires_in: int = 300) -> str:
        return f"https://storage.local/put/{key}?expires={expires_in}"

    def generate_presigned_get(
        self,
        *,
        key: str,
        filename: str,
        expires_in: int = 300,
        disposition: str = "inline",
    ) -> str:
        return f"https://storage.local/get/{key}?disposition={disposition}&filename={filename}"

    def head_object(self, key: str) -> StoredObjectMeta | None:
        item = self.objects.get(key)
        if item is None:
            return None
        data, content_type = item
        return StoredObjectMeta(content_length=len(data), content_type=content_type, etag='"mock"')

    def get_header_bytes(self, key: str, num_bytes: int = 16) -> bytes:
        data, _ = self.objects[key]
        return data[:num_bytes]

    def delete_object(self, key: str) -> None:
        self.objects.pop(key, None)


@pytest.fixture()
def doc_env() -> Generator[tuple[TestClient, InMemoryStorageProvider], None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session_store = InMemorySessionStore()
    storage = InMemoryStorageProvider()

    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_session_store] = lambda: session_store
    app.dependency_overrides[get_storage_provider] = lambda: storage

    with TestClient(app) as client:
        yield client, storage


def test_document_state_machine_enforces_valid_transitions() -> None:
    assert assert_valid_transition("UPLOADED", "QUEUED") == DocumentStatus.QUEUED
    assert assert_valid_transition("FAILED", "QUEUED") == DocumentStatus.QUEUED
    with pytest.raises(InvalidStateTransitionError):
        assert_valid_transition("UPLOADED", "APPROVED")
    with pytest.raises(InvalidStateTransitionError):
        assert_valid_transition("APPROVED", "NEEDS_REVIEW")


def test_presign_confirm_magic_bytes_list_and_tenant_isolation(
    doc_env: tuple[TestClient, InMemoryStorageProvider],
) -> None:
    client, storage = doc_env

    # Org A signup
    signup_a = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "acc@orga.in",
            "full_name": "Org A Accountant",
            "password": "StrongPassword!123",
            "organization_name": "Org A",
        },
    ).json()
    csrf_a = signup_a["csrf_token"]

    pdf_bytes = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n"
    sha_pdf = hashlib.sha256(pdf_bytes).hexdigest()

    # 1. Presign valid PDF
    presign_res = client.post(
        "/api/v1/documents/presign",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "filename": "../../inv 001.pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": len(pdf_bytes),
            "file_sha256": sha_pdf,
        },
    )
    assert presign_res.status_code == 200
    p = presign_res.json()
    assert p["sanitized_filename"] == "inv_001.pdf"

    # Simulate browser PUT to S3
    storage.objects[p["storage_key"]] = (pdf_bytes, "application/pdf")

    # 2. Confirm upload
    confirm_res = client.post(
        f"/api/v1/documents/{p['document_id']}/confirm",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "storage_key": p["storage_key"],
            "original_filename": p["sanitized_filename"],
            "mime_type": "application/pdf",
            "file_sha256": sha_pdf,
        },
    )
    assert confirm_res.status_code == 201
    doc = confirm_res.json()
    assert doc["status"] == "UPLOADED"

    # 3. Spoofed EXE magic bytes with .pdf extension must be rejected and deleted
    exe_bytes = b"MZ\x90\x00\x03\x00\x00\x00"
    sha_exe = hashlib.sha256(exe_bytes).hexdigest()
    bad_presign = client.post(
        "/api/v1/documents/presign",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "filename": "malware.pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": len(exe_bytes),
            "file_sha256": sha_exe,
        },
    ).json()
    storage.objects[bad_presign["storage_key"]] = (exe_bytes, "application/pdf")
    bad_confirm = client.post(
        f"/api/v1/documents/{bad_presign['document_id']}/confirm",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "storage_key": bad_presign["storage_key"],
            "original_filename": "malware.pdf",
            "mime_type": "application/pdf",
            "file_sha256": sha_exe,
        },
    )
    assert bad_confirm.status_code == 400
    assert bad_presign["storage_key"] not in storage.objects

    # 4. List + detail
    list_res = client.get("/api/v1/documents?search=inv_001")
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1

    detail_res = client.get(f"/api/v1/documents/{doc['id']}")
    assert detail_res.status_code == 200
    assert "storage.local/get/" in detail_res.json()["preview_url"]

    # 5. Cross-tenant isolation: Org B cannot list or view Org A's document
    client.cookies.clear()
    client.post(
        "/api/v1/auth/signup",
        json={
            "email": "acc@orgb.in",
            "full_name": "Org B Accountant",
            "password": "StrongPassword!123",
            "organization_name": "Org B",
        },
    )
    assert client.get("/api/v1/documents").json()["total"] == 0
    assert client.get(f"/api/v1/documents/{doc['id']}").status_code == 404
