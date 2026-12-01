"""Phase 4 tests: PyMuPDF/Pillow preprocessing, swappable OCR pipeline, and OCR endpoints."""

import hashlib
import io
import secrets
import uuid
from collections.abc import Generator
from decimal import Decimal
from unittest.mock import patch

import fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.security import SessionData, get_session_store
from app.core.storage import StoredObjectMeta, get_storage_provider
from app.main import create_app
from app.modules.ocr.pipeline import run_ocr_pipeline
from app.modules.ocr.preprocess import PreprocessedPage, preprocess_document
from app.modules.ocr.provider import OcrBlock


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
        if item is None:
            return None
        data, content_type = item
        return StoredObjectMeta(content_length=len(data), content_type=content_type, etag='"mock"')

    def get_header_bytes(self, key: str, num_bytes: int = 16) -> bytes:
        return self.objects[key][0][:num_bytes]

    def get_bytes(self, key: str) -> bytes:
        return self.objects[key][0]

    def put_bytes(self, *, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)

    def delete_object(self, key: str) -> None:
        self.objects.pop(key, None)


class StubOCRProvider:
    engine_name = "stub_ocr"

    def extract_page(self, page: PreprocessedPage) -> list[OcrBlock]:
        return [
            OcrBlock(
                block_index=0,
                text="TAX INVOICE TOTAL INR 11800.00",
                bbox={"x1": 0.1, "y1": 0.2, "x2": 0.8, "y2": 0.25},
                confidence=Decimal("0.9650"),
            )
        ]


def _make_digital_pdf(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 72), text, fontsize=12)
    data = doc.tobytes()
    doc.close()
    return bytes(data)


def _make_rotated_jpeg() -> bytes:
    img = Image.new("RGB", (400, 200), color=(255, 255, 255))
    exif = img.getexif()
    exif[274] = 6  # 90 CW -> transpose rotates 270
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


@pytest.fixture()
def ocr_env() -> Generator[
    tuple[TestClient, sessionmaker[Session], InMemoryStorageProvider], None, None
]:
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
        yield client, testing_session, storage


def test_preprocess_digital_pdf_and_rotated_image() -> None:
    pdf_bytes = _make_digital_pdf("GSTIN: 27AABCU9603R1ZM\nTotal: 11800.00")
    pages = preprocess_document(pdf_bytes, mime_type="application/pdf")
    assert len(pages) == 1
    assert pages[0].has_embedded_text is True
    assert "27AABCU9603R1ZM" in pages[0].embedded_blocks[0].text
    assert pages[0].png_bytes.startswith(b"\x89PNG")

    jpg_bytes = _make_rotated_jpeg()
    img_pages = preprocess_document(jpg_bytes, mime_type="image/jpeg")
    assert len(img_pages) == 1
    assert img_pages[0].rotation_applied == 270
    assert img_pages[0].width_px == 200
    assert img_pages[0].height_px == 400


def test_ocr_pipeline_digital_pdf_corrupted_failure_and_endpoint(
    ocr_env: tuple[TestClient, sessionmaker[Session], InMemoryStorageProvider],
) -> None:
    client, session_factory, storage = ocr_env

    signup = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "ocr@orga.in",
            "full_name": "OCR User",
            "password": "StrongPassword!123",
            "organization_name": "OCR Org",
        },
    ).json()
    csrf = signup["csrf_token"]
    org_id = uuid.UUID(signup["organization_id"])

    # 1. Upload digital PDF
    pdf_bytes = _make_digital_pdf("Invoice #INV-2026-01\nTotal: 5900.00")
    sha = hashlib.sha256(pdf_bytes).hexdigest()
    presign = client.post(
        "/api/v1/documents/presign",
        headers={"X-CSRF-Token": csrf},
        json={
            "filename": "digital.pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": len(pdf_bytes),
            "file_sha256": sha,
        },
    ).json()
    storage.objects[presign["storage_key"]] = (pdf_bytes, "application/pdf")
    doc = client.post(
        f"/api/v1/documents/{presign['document_id']}/confirm",
        headers={"X-CSRF-Token": csrf},
        json={
            "storage_key": presign["storage_key"],
            "original_filename": "digital.pdf",
            "mime_type": "application/pdf",
            "file_sha256": sha,
        },
    ).json()

    # Queue via /process (mocking Celery .delay)
    with patch("app.modules.documents.router.process_document_task.delay") as mock_delay:
        proc_res = client.post(
            f"/api/v1/documents/{doc['id']}/process",
            headers={"X-CSRF-Token": csrf},
        )
        assert proc_res.status_code == 202
        assert proc_res.json()["status"] == "QUEUED"
        mock_delay.assert_called_once()

    # Run OCR pipeline directly
    with session_factory() as db:
        updated = run_ocr_pipeline(
            db,
            storage,
            StubOCRProvider(),
            document_id=uuid.UUID(doc["id"]),
            organization_id=org_id,
        )
        assert updated.status == "OCR_COMPLETED"
        assert updated.is_digital_pdf is True
        assert updated.page_count == 1

    # Verify /ocr endpoint returns page render URL + embedded blocks
    ocr_res = client.get(f"/api/v1/documents/{doc['id']}/ocr")
    assert ocr_res.status_code == 200
    body = ocr_res.json()
    assert body["status"] == "OCR_COMPLETED"
    assert len(body["pages"]) == 1
    assert body["pages"][0]["blocks"][0]["ocr_engine"] == "pymupdf_embedded"
    assert "INV-2026-01" in body["pages"][0]["blocks"][0]["text"]

    # 2. Corrupted PDF transitions to FAILED without losing original in S3
    corrupt_bytes = b"%PDF-1.7\ncorrupted-bytes-no-xref"
    sha_bad = hashlib.sha256(corrupt_bytes).hexdigest()
    bad_p = client.post(
        "/api/v1/documents/presign",
        headers={"X-CSRF-Token": csrf},
        json={
            "filename": "corrupt.pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": len(corrupt_bytes),
            "file_sha256": sha_bad,
        },
    ).json()
    storage.objects[bad_p["storage_key"]] = (corrupt_bytes, "application/pdf")
    bad_doc = client.post(
        f"/api/v1/documents/{bad_p['document_id']}/confirm",
        headers={"X-CSRF-Token": csrf},
        json={
            "storage_key": bad_p["storage_key"],
            "original_filename": "corrupt.pdf",
            "mime_type": "application/pdf",
            "file_sha256": sha_bad,
        },
    ).json()
    with patch("app.modules.documents.router.process_document_task.delay"):
        client.post(
            f"/api/v1/documents/{bad_doc['id']}/process",
            headers={"X-CSRF-Token": csrf},
        )
    with session_factory() as db:
        failed = run_ocr_pipeline(
            db,
            storage,
            StubOCRProvider(),
            document_id=uuid.UUID(bad_doc["id"]),
            organization_id=org_id,
        )
        assert failed.status == "FAILED"
        assert failed.error_code == "PREPROCESSING_ERROR"
        assert bad_p["storage_key"] in storage.objects
