"""Phase 16 tests: full-text archive search (OCR, line items, fields, GSTIN, tags) and tag CRUD."""

import hashlib
import secrets
import uuid
from collections.abc import Generator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.security import SessionData, get_session_store, hash_password
from app.core.storage import StoredObjectMeta, get_storage_provider
from app.main import create_app
from app.models.document import Document
from app.models.extraction import ExtractedField, ExtractionRun, LineItem
from app.models.identity import Membership, Organization, User
from app.models.ocr import DocumentPage, OcrResult
from app.modules.documents.state_machine import DocumentStatus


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
        return None

    def get_header_bytes(self, key: str, num_bytes: int = 16) -> bytes:
        return b""

    def get_bytes(self, key: str) -> bytes:
        return b""

    def put_bytes(self, *, key: str, data: bytes, content_type: str) -> None:
        return None

    def delete_object(self, key: str) -> None:
        return None


@pytest.fixture()
def env() -> Generator[tuple[TestClient, sessionmaker[Session], _MemSessions], None, None]:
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

    with TestClient(app) as client:
        yield client, SessionLocal, sessions

    Base.metadata.drop_all(engine)
    engine.dispose()


def _auth(
    client: TestClient, sessions: _MemSessions, user_id: uuid.UUID, org_id: uuid.UUID
) -> dict[str, str]:
    tok, data = sessions.create(user_id, org_id)
    client.cookies.set("vorzon_docs_session", tok)
    return {"X-CSRF-Token": data.csrf_token}


def test_full_text_archive_search_across_ocr_line_items_fields_and_tags(
    env: tuple[TestClient, sessionmaker[Session], _MemSessions],
) -> None:
    client, SessionLocal, sessions = env
    with SessionLocal() as db:
        org = Organization(id=uuid.uuid4(), name="Vorzon Archive", slug="vorzon-archive")
        other_org = Organization(id=uuid.uuid4(), name="Other Org", slug="other-org")
        user = User(
            id=uuid.uuid4(),
            email="archiver@vorzon.test",
            full_name="Archiver",
            password_hash=hash_password("Pass1234!"),
        )
        other_user = User(
            id=uuid.uuid4(),
            email="other@other.test",
            full_name="Other",
            password_hash=hash_password("Pass1234!"),
        )
        db.add_all([org, other_org, user, other_user])
        db.flush()
        db.add_all(
            [
                Membership(organization_id=org.id, user_id=user.id, role="admin"),
                Membership(organization_id=other_org.id, user_id=other_user.id, role="admin"),
            ]
        )

        doc1 = Document(
            id=uuid.uuid4(),
            organization_id=org.id,
            uploaded_by=user.id,
            original_filename="scan-alpha.pdf",
            mime_type="application/pdf",
            file_size_bytes=500,
            file_sha256=hashlib.sha256(b"alpha").hexdigest(),
            storage_key=f"{org.id}/scan-alpha.pdf",
            status=DocumentStatus.APPROVED.value,
            vendor_name="Mehta Logistics",
            vendor_gstin="27AABCM1234F1Z5",
            invoice_number="ML-901",
            invoice_date=date(2026, 11, 10),
            total_amount=Decimal("11800.00"),
        )
        doc2 = Document(
            id=uuid.uuid4(),
            organization_id=org.id,
            uploaded_by=user.id,
            original_filename="scan-beta.pdf",
            mime_type="application/pdf",
            file_size_bytes=600,
            file_sha256=hashlib.sha256(b"beta").hexdigest(),
            storage_key=f"{org.id}/scan-beta.pdf",
            status=DocumentStatus.NEEDS_REVIEW.value,
            vendor_name="Kiran Cloud",
            invoice_number="KC-202",
            invoice_date=date(2026, 10, 5),
            total_amount=Decimal("5900.00"),
        )
        db.add_all([doc1, doc2])
        db.flush()

        page1 = DocumentPage(
            id=uuid.uuid4(),
            organization_id=org.id,
            document_id=doc1.id,
            page_number=1,
            render_storage_key=f"{org.id}/p1.png",
            width_px=1000,
            height_px=1400,
        )
        db.add(page1)
        db.flush()
        db.add(
            OcrResult(
                id=uuid.uuid4(),
                organization_id=org.id,
                document_id=doc1.id,
                document_page_id=page1.id,
                ocr_engine="stub",
                block_index=0,
                text="Special freight surcharge for Mumbai warehouse",
                bbox={"x1": 0, "y1": 0, "x2": 100, "y2": 20},
            )
        )

        run2 = ExtractionRun(
            id=uuid.uuid4(),
            organization_id=org.id,
            document_id=doc2.id,
            strategy="llm_only",
            provider="fake",
            model="fake",
            prompt_version="v1",
            status="SUCCESS",
        )
        db.add(run2)
        db.flush()
        db.add(
            LineItem(
                id=uuid.uuid4(),
                organization_id=org.id,
                document_id=doc2.id,
                line_index=1,
                description="Kubernetes GPU Cluster Hours",
                hsn_sac="998314",
                total_amount=Decimal("5000.00"),
            )
        )
        db.add(
            ExtractedField(
                id=uuid.uuid4(),
                organization_id=org.id,
                document_id=doc2.id,
                extraction_run_id=run2.id,
                field_name="irn",
                field_value="IRN-XYZ-998877",
                method="ocr_llm",
            )
        )
        db.commit()

    hdr = _auth(client, sessions, user.id, org.id)

    # 1. Search by OCR text matches doc1 only
    r_ocr = client.get("/api/v1/documents?search=warehouse")
    assert r_ocr.status_code == 200
    assert [d["id"] for d in r_ocr.json()["items"]] == [str(doc1.id)]

    # 2. Search by GSTIN matches doc1 only
    r_gstin = client.get("/api/v1/documents?search=27AABCM1234F1Z5")
    assert [d["id"] for d in r_gstin.json()["items"]] == [str(doc1.id)]

    # 3. Search by line item description & HSN/SAC matches doc2 only
    r_li = client.get("/api/v1/documents?search=Kubernetes")
    assert [d["id"] for d in r_li.json()["items"]] == [str(doc2.id)]
    r_hsn = client.get("/api/v1/documents?search=998314")
    assert [d["id"] for d in r_hsn.json()["items"]] == [str(doc2.id)]

    # 4. Search by extracted field value matches doc2 only
    r_ef = client.get("/api/v1/documents?search=IRN-XYZ-998877")
    assert [d["id"] for d in r_ef.json()["items"]] == [str(doc2.id)]

    # 5. Date range filter
    r_date = client.get("/api/v1/documents?date_from=2026-11-01&date_to=2026-11-30")
    assert [d["id"] for d in r_date.json()["items"]] == [str(doc1.id)]

    # 6. Tag CRUD + org tag list + tag filter + search by tag
    t_add = client.post(
        f"/api/v1/documents/{doc1.id}/tags",
        json={"tag": "  Q4 GST  "},
        headers=hdr,
    )
    assert t_add.status_code == 201
    assert t_add.json()["tags"] == ["q4-gst"]

    # Idempotent add
    t_dup = client.post(
        f"/api/v1/documents/{doc1.id}/tags",
        json={"tag": "q4-gst"},
        headers=hdr,
    )
    assert t_dup.status_code == 201
    assert t_dup.json()["tags"] == ["q4-gst"]

    org_tags = client.get("/api/v1/documents/tags/all")
    assert org_tags.status_code == 200
    assert org_tags.json()["tags"] == ["q4-gst"]

    by_tag = client.get("/api/v1/documents?tag=q4-gst")
    assert [d["id"] for d in by_tag.json()["items"]] == [str(doc1.id)]
    assert by_tag.json()["items"][0]["tags"] == ["q4-gst"]

    # Cross-tenant isolation on tags & search
    other_hdr = _auth(client, sessions, other_user.id, other_org.id)
    assert client.get("/api/v1/documents?search=warehouse").json()["total"] == 0
    assert client.get("/api/v1/documents/tags/all").json()["tags"] == []
    assert (
        client.post(
            f"/api/v1/documents/{doc1.id}/tags",
            json={"tag": "steal"},
            headers=other_hdr,
        ).status_code
        == 404
    )

    # Remove tag as org user
    hdr = _auth(client, sessions, user.id, org.id)
    t_del = client.delete(f"/api/v1/documents/{doc1.id}/tags/q4-gst", headers=hdr)
    assert t_del.status_code == 200
    assert t_del.json()["tags"] == []
