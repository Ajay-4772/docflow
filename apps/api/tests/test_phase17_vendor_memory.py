"""Phase 17 tests: self-learning vendor correction memory across extraction and review."""

import hashlib
import secrets
import uuid
from collections.abc import Generator
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.security import SessionData, get_session_store, hash_password
from app.core.storage import StoredObjectMeta, get_storage_provider
from app.main import create_app
from app.models.document import Document
from app.models.extraction import ExtractedField
from app.models.identity import Membership, Organization, User
from app.models.ocr import DocumentPage, OcrResult
from app.models.review import VendorMemory
from app.modules.documents.state_machine import DocumentStatus
from app.modules.extraction.pipeline import run_extraction_pipeline
from app.modules.extraction.provider import ExtractionOutput, ExtractionStrategy
from app.modules.extraction.schemas import FieldConfidenceItem, InvoiceExtractionSchema
from app.modules.validation.gst import compute_gstin_checksum_char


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
        return b"img"

    def put_bytes(self, *, key: str, data: bytes, content_type: str) -> None:
        return None

    def delete_object(self, key: str) -> None:
        return None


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
        gstin = "27AABCA1234F1Z" + compute_gstin_checksum_char("27AABCA1234F1Z")
        data = InvoiceExtractionSchema(
            vendor_name="Apex Supplies Pvt",
            vendor_gstin=gstin,
            buyer_name=None,
            buyer_gstin=None,
            invoice_number="INV-500",
            invoice_date="2026-11-15",
            due_date="2026-12-15",
            place_of_supply="29",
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
            field_confidences=[FieldConfidenceItem(field_name="vendor_name", confidence=0.95)],
        )
        return ExtractionOutput(
            data=data,
            provider="fake",
            model="fake-flash",
            prompt_version="v1",
            input_tokens=10,
            output_tokens=10,
            cost_usd=Decimal("0.0001"),
            latency_ms=12,
            raw_response_json={},
        )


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


def test_vendor_memory_learns_from_correction_and_applies_to_next_invoice(
    env: tuple[TestClient, sessionmaker[Session], _MemSessions],
) -> None:
    client, SessionLocal, sessions = env
    gstin = "27AABCA1234F1Z" + compute_gstin_checksum_char("27AABCA1234F1Z")

    with SessionLocal() as db:
        org = Organization(id=uuid.uuid4(), name="Vorzon Learning", slug="vorzon-learning")
        other_org = Organization(id=uuid.uuid4(), name="Other Org", slug="other-org")
        user = User(
            id=uuid.uuid4(),
            email="reviewer@vorzon.test",
            full_name="Reviewer",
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
                Membership(organization_id=org.id, user_id=user.id, role="reviewer"),
                Membership(organization_id=other_org.id, user_id=other_user.id, role="owner"),
            ]
        )

        doc1 = Document(
            id=uuid.uuid4(),
            organization_id=org.id,
            uploaded_by=user.id,
            original_filename="inv-1.pdf",
            mime_type="application/pdf",
            file_size_bytes=500,
            file_sha256=hashlib.sha256(b"inv1").hexdigest(),
            storage_key=f"{org.id}/inv-1.pdf",
            status=DocumentStatus.OCR_COMPLETED.value,
        )
        doc2 = Document(
            id=uuid.uuid4(),
            organization_id=org.id,
            uploaded_by=user.id,
            original_filename="inv-2.pdf",
            mime_type="application/pdf",
            file_size_bytes=500,
            file_sha256=hashlib.sha256(b"inv2").hexdigest(),
            storage_key=f"{org.id}/inv-2.pdf",
            status=DocumentStatus.OCR_COMPLETED.value,
        )
        db.add_all([doc1, doc2])
        db.flush()

        for d in (doc1, doc2):
            p = DocumentPage(
                id=uuid.uuid4(),
                organization_id=org.id,
                document_id=d.id,
                page_number=1,
                render_storage_key=f"{org.id}/{d.id}/p1.png",
                width_px=800,
                height_px=1000,
            )
            db.add(p)
            db.flush()
            db.add(
                OcrResult(
                    id=uuid.uuid4(),
                    organization_id=org.id,
                    document_id=d.id,
                    document_page_id=p.id,
                    ocr_engine="stub",
                    block_index=0,
                    text="Apex Supplies Pvt",
                    bbox={"x1": 0, "y1": 0, "x2": 100, "y2": 20},
                )
            )
        db.commit()

        # Run extraction on doc1 (no memory yet -> place_of_supply="29")
        run_extraction_pipeline(
            db, _MemStorage(), _FakeExtractor(), document_id=doc1.id, organization_id=org.id
        )

    # Reviewer corrects place_of_supply from "29" to "27" and vendor_name on doc1
    tok, data = sessions.create(user.id, org.id)
    client.cookies.set("vorzon_docs_session", tok)
    hdr = {"X-CSRF-Token": data.csrf_token}
    corr_res = client.post(
        f"/api/v1/documents/{doc1.id}/review/correct",
        json={
            "corrections": [
                {"field_name": "place_of_supply", "corrected_value": "27"},
                {"field_name": "vendor_name", "corrected_value": "Apex Supplies Private Limited"},
            ],
            "notes": "Canonical vendor name and Maharashtra POS",
        },
        headers=hdr,
    )
    assert corr_res.status_code == 200

    # Verify learned rules are exposed via GET /vendor-memory
    mem_res = client.get("/api/v1/documents/vendor-memory")
    assert mem_res.status_code == 200
    items = mem_res.json()["items"]
    assert {i["field_name"] for i in items} == {"place_of_supply", "vendor_name"}
    assert all(i["vendor_key"] == f"gstin:{gstin}" for i in items)

    # Run extraction on doc2 for the same vendor GSTIN -> learned values are applied automatically
    with SessionLocal() as db:
        run_extraction_pipeline(
            db, _MemStorage(), _FakeExtractor(), document_id=doc2.id, organization_id=org.id
        )
        refreshed_doc2 = db.get(Document, doc2.id)
        assert refreshed_doc2 is not None
        assert refreshed_doc2.vendor_name == "Apex Supplies Private Limited"

        pos_field = db.scalar(
            select(ExtractedField).where(
                ExtractedField.document_id == doc2.id,
                ExtractedField.field_name == "place_of_supply",
            )
        )
        assert pos_field is not None
        assert pos_field.field_value == "27"

        mem_row = db.scalar(
            select(VendorMemory).where(
                VendorMemory.organization_id == org.id,
                VendorMemory.field_name == "place_of_supply",
            )
        )
        assert mem_row is not None
        assert mem_row.applied_count == 1

    # Cross-tenant isolation: other org cannot see or delete org's vendor memory
    other_tok, other_data = sessions.create(other_user.id, other_org.id)
    client.cookies.set("vorzon_docs_session", other_tok)
    assert client.get("/api/v1/documents/vendor-memory").json()["items"] == []
    assert (
        client.delete(
            f"/api/v1/documents/vendor-memory/{items[0]['id']}",
            headers={"X-CSRF-Token": other_data.csrf_token},
        ).status_code
        == 404
    )

    # Org user can delete a learned rule
    client.cookies.set("vorzon_docs_session", tok)
    del_res = client.delete(
        f"/api/v1/documents/vendor-memory/{items[0]['id']}",
        headers=hdr,
    )
    assert del_res.status_code == 204
    assert len(client.get("/api/v1/documents/vendor-memory").json()["items"]) == 1
