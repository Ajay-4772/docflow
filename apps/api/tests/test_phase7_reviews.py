"""Phase 7 tests: field corrections, immutable history, separation of duties, and review flow."""

import hashlib
import io
import secrets
import uuid
from collections.abc import Generator
from decimal import Decimal

import fitz
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.security import SessionData, get_session_store
from app.core.storage import StoredObjectMeta, get_storage_provider
from app.main import create_app
from app.models.review import FieldCorrection
from app.modules.extraction.pipeline import run_extraction_pipeline
from app.modules.extraction.provider import ExtractionOutput, ExtractionStrategy
from app.modules.extraction.schemas import (
    FieldConfidenceItem,
    InvoiceExtractionSchema,
)
from app.modules.ocr.pipeline import queue_document_processing, run_ocr_pipeline
from app.modules.ocr.preprocess import PreprocessedPage
from app.modules.ocr.provider import OcrBlock
from app.modules.validation.gst import compute_gstin_checksum_char
from app.modules.validation.pipeline import run_validation_pipeline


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


class _StubOCR:
    engine_name = "stub"

    def extract_page(self, page: PreprocessedPage) -> list[OcrBlock]:
        return []


class _FakeExtractor:
    provider_name = "fake"
    model_name = "fake-flash"

    def extract(
        self,
        *,
        strategy: ExtractionStrategy,
        ocr_text_by_page: dict[int, str],
        page_images: list[bytes],
    ) -> ExtractionOutput:
        valid_gstin = "27AABCA1234F1Z" + compute_gstin_checksum_char("27AABCA1234F1Z")
        data = InvoiceExtractionSchema(
            vendor_name="Apex Supplies",
            vendor_gstin=valid_gstin,
            buyer_name=None,
            buyer_gstin=None,
            invoice_number="INV-100",
            invoice_date="2026-10-15",
            due_date="2026-11-14",
            place_of_supply="27",
            currency="INR",
            irn=None,
            subtotal_amount="1000.00",
            discount_amount=None,
            cgst_amount="90.00",
            sgst_amount="90.00",
            igst_amount="0.00",
            tax_amount="180.00",
            total_amount="1180.00",
            line_items=[],
            field_confidences=[FieldConfidenceItem(field_name="total_amount", confidence=0.95)],
        )
        return ExtractionOutput(
            data=data,
            provider="fake",
            model="fake-flash",
            prompt_version="v1.0.0",
            input_tokens=50,
            output_tokens=20,
            cost_usd=Decimal("0.000050"),
            latency_ms=50,
            raw_response_json=data.model_dump(mode="json"),
        )


@pytest.fixture()
def rev_env() -> Generator[tuple[TestClient, sessionmaker[Session], _MemStorage], None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    sessions = _MemSessions()
    storage = _MemStorage()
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

    with TestClient(app) as client:
        yield client, testing_session, storage


def test_review_corrections_history_and_separation_of_duties(
    rev_env: tuple[TestClient, sessionmaker[Session], _MemStorage],
) -> None:
    client, session_factory, storage = rev_env

    # 1. Owner signs up and uploads document
    owner = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "owner@rev.in",
            "full_name": "Uploader Owner",
            "password": "StrongPassword!123",
            "organization_name": "Review Org",
        },
    ).json()
    owner_csrf = owner["csrf_token"]
    org_id = uuid.UUID(owner["organization_id"])

    # Invite a second reviewer
    inv = client.post(
        "/api/v1/orgs/invitations",
        headers={"X-CSRF-Token": owner_csrf},
        json={"email": "reviewer@rev.in", "role": "reviewer"},
    ).json()

    pdf_doc = fitz.open()
    pg = pdf_doc.new_page()
    pg.insert_text((50, 50), "Apex Supplies\nINV-100\n2026-10-15\n1180.00")
    pdf_bytes = io.BytesIO(pdf_doc.tobytes()).getvalue()
    pdf_doc.close()

    sha = hashlib.sha256(pdf_bytes).hexdigest()
    p = client.post(
        "/api/v1/documents/presign",
        headers={"X-CSRF-Token": owner_csrf},
        json={
            "filename": "rev.pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": len(pdf_bytes),
            "file_sha256": sha,
        },
    ).json()
    storage.objects[p["storage_key"]] = (pdf_bytes, "application/pdf")
    doc = client.post(
        f"/api/v1/documents/{p['document_id']}/confirm",
        headers={"X-CSRF-Token": owner_csrf},
        json={
            "storage_key": p["storage_key"],
            "original_filename": "rev.pdf",
            "mime_type": "application/pdf",
            "file_sha256": sha,
        },
    ).json()
    doc_id = uuid.UUID(doc["id"])

    with session_factory() as db:
        queue_document_processing(db, document_id=doc_id, organization_id=org_id)
        run_ocr_pipeline(db, storage, _StubOCR(), document_id=doc_id, organization_id=org_id)
        run_extraction_pipeline(
            db, storage, _FakeExtractor(), document_id=doc_id, organization_id=org_id
        )
        run_validation_pipeline(db, document_id=doc_id, organization_id=org_id)

    # 2. Uploader cannot approve own document (separation_of_duties=True by default)
    blocked = client.post(
        f"/api/v1/documents/{doc['id']}/review/decision",
        headers={"X-CSRF-Token": owner_csrf},
        json={"decision": "APPROVED"},
    )
    assert blocked.status_code == 403

    # 3. Reviewer accepts invite, corrects invoice_number, and approves
    client.cookies.clear()
    client.post(
        "/api/v1/orgs/invitations/accept",
        json={
            "token": inv["invite_token"],
            "full_name": "Second Reviewer",
            "password": "ReviewerPassword!123",
        },
    )
    rev_login = client.post(
        "/api/v1/auth/login",
        json={"email": "reviewer@rev.in", "password": "ReviewerPassword!123"},
    ).json()
    rev_csrf = rev_login["csrf_token"]

    corr_res = client.post(
        f"/api/v1/documents/{doc['id']}/review/correct",
        headers={"X-CSRF-Token": rev_csrf},
        json={
            "corrections": [
                {
                    "field_name": "invoice_number",
                    "corrected_value": "INV-100-REV",
                    "reason": "Typo in OCR",
                }
            ]
        },
    )
    assert corr_res.status_code == 200
    assert corr_res.json()["invoice_number"] == "INV-100-REV"

    approve_res = client.post(
        f"/api/v1/documents/{doc['id']}/review/decision",
        headers={"X-CSRF-Token": rev_csrf},
        json={"decision": "APPROVED", "notes": "Verified against scan"},
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "APPROVED"

    hist_res = client.get(f"/api/v1/documents/{doc['id']}/review/history")
    assert hist_res.status_code == 200
    hist = hist_res.json()
    assert len(hist["corrections"]) == 1
    assert hist["corrections"][0]["original_value"] == "INV-100"
    assert hist["corrections"][0]["corrected_value"] == "INV-100-REV"
    assert len(hist["reviews"]) == 2  # CHANGES_SAVED + APPROVED

    with session_factory() as db:
        rows = list(
            db.scalars(select(FieldCorrection).where(FieldCorrection.document_id == doc_id))
        )
        assert len(rows) == 1
