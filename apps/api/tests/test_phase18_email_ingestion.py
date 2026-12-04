"""Phase 18 tests: email-to-inbox ingestion token management and webhook security."""

import base64
import secrets
import uuid
from collections.abc import Generator

import fitz
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.malware import MalwareScanner, MalwareScanResult, get_malware_scanner
from app.core.security import SessionData, get_session_store, hash_password
from app.core.storage import StoredObjectMeta, get_storage_provider
from app.main import create_app
from app.models.identity import Membership, Organization, User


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


class _FakeScanner(MalwareScanner):
    def scan_bytes(self, data: bytes, mime_type: str) -> MalwareScanResult:
        if b"EICAR" in data:
            return MalwareScanResult(
                clean=False, status="INFECTED", detail="EICAR test signature"
            )
        return MalwareScanResult(clean=True, status="CLEAN", detail="clean")


def _sample_pdf_bytes() -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Invoice INV-EMAIL-1 Total 1180.00")
    return bytes(doc.tobytes())


@pytest.fixture()
def env() -> Generator[
    tuple[TestClient, sessionmaker[Session], _MemSessions, _MemStorage], None, None
]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    sessions = _MemSessions()
    storage = _MemStorage()

    app = create_app()

    def override_db() -> Generator[Session, None, None]:
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_session_store] = lambda: sessions
    app.dependency_overrides[get_storage_provider] = lambda: storage
    app.dependency_overrides[get_malware_scanner] = lambda: _FakeScanner()

    with TestClient(app) as client:
        yield client, SessionLocal, sessions, storage

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_email_ingestion_token_rotation_webhook_and_security(
    env: tuple[TestClient, sessionmaker[Session], _MemSessions, _MemStorage],
) -> None:
    client, SessionLocal, sessions, storage = env
    with SessionLocal() as db:
        org = Organization(id=uuid.uuid4(), name="Vorzon Mail", slug="vorzon-mail")
        admin = User(
            id=uuid.uuid4(),
            email="admin@vorzon.test",
            full_name="Admin",
            password_hash=hash_password("Pass1234!"),
        )
        reviewer = User(
            id=uuid.uuid4(),
            email="rev@vorzon.test",
            full_name="Reviewer",
            password_hash=hash_password("Pass1234!"),
        )
        db.add_all([org, admin, reviewer])
        db.flush()
        db.add_all(
            [
                Membership(organization_id=org.id, user_id=admin.id, role="admin"),
                Membership(organization_id=org.id, user_id=reviewer.id, role="reviewer"),
            ]
        )
        db.commit()

    # Reviewer cannot view/rotate org ingestion token
    r_tok, r_data = sessions.create(reviewer.id, org.id)
    client.cookies.set("vorzon_docs_session", r_tok)
    assert client.get("/api/v1/orgs/current/ingestion").status_code == 403

    # Admin generates ingestion address
    a_tok, a_data = sessions.create(admin.id, org.id)
    client.cookies.set("vorzon_docs_session", a_tok)
    hdr = {"X-CSRF-Token": a_data.csrf_token}
    rot_res = client.post("/api/v1/orgs/current/ingestion/rotate", headers=hdr)
    assert rot_res.status_code == 200
    ingestion_email = rot_res.json()["ingestion_email"]
    assert rot_res.json()["enabled"] is True
    assert "@ingest.vorzondocs.in" in ingestion_email

    # Invalid token rejected with 401
    pdf_b64 = base64.b64encode(_sample_pdf_bytes()).decode("ascii")
    bad_res = client.post(
        "/api/v1/documents/ingest/email",
        json={
            "to_email": "invoices+invalid_token_123456789@ingest.vorzondocs.in",
            "sender_email": "billing@vendor.com",
            "subject": "Invoice #1",
            "auto_process": False,
            "attachments": [
                {
                    "filename": "inv-1.pdf",
                    "content_type": "application/pdf",
                    "content_base64": pdf_b64,
                }
            ],
        },
    )
    assert bad_res.status_code == 401

    # Valid email ingestion with 1 clean PDF + 1 bad-magic-bytes file
    ok_res = client.post(
        "/api/v1/documents/ingest/email",
        json={
            "to_email": ingestion_email,
            "sender_email": "billing@vendor.com",
            "subject": "Monthly GST Invoice",
            "auto_process": False,
            "attachments": [
                {
                    "filename": "inv-1.pdf",
                    "content_type": "application/pdf",
                    "content_base64": pdf_b64,
                },
                {
                    "filename": "malware.pdf",
                    "content_type": "application/pdf",
                    "content_base64": base64.b64encode(b"not-a-pdf").decode("ascii"),
                },
            ],
        },
    )
    assert ok_res.status_code == 201
    body = ok_res.json()
    assert body["ingested_count"] == 1
    assert body["skipped_count"] == 1
    assert len(storage.objects) == 1

    # Disabling ingestion blocks subsequent webhook calls with 403
    tog_res = client.post(
        "/api/v1/orgs/current/ingestion/toggle",
        json={"enabled": False},
        headers=hdr,
    )
    assert tog_res.status_code == 200
    assert tog_res.json()["enabled"] is False

    blocked = client.post(
        "/api/v1/documents/ingest/email",
        json={
            "to_email": ingestion_email,
            "sender_email": "billing@vendor.com",
            "auto_process": False,
            "attachments": [
                {
                    "filename": "inv-2.pdf",
                    "content_type": "application/pdf",
                    "content_base64": pdf_b64,
                }
            ],
        },
    )
    assert blocked.status_code == 403
