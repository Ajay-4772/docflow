"""Phase 6 tests: GSTIN Mod-36 checksum, GST rules, Decimal math, routing, and endpoints."""

import hashlib
import io
import secrets
import uuid
from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal

import fitz
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.security import SessionData, get_session_store
from app.core.storage import StoredObjectMeta, get_storage_provider
from app.main import create_app
from app.modules.extraction.pipeline import run_extraction_pipeline
from app.modules.extraction.provider import ExtractionOutput, ExtractionStrategy
from app.modules.extraction.schemas import (
    ExtractedLineItemSchema,
    FieldConfidenceItem,
    InvoiceExtractionSchema,
)
from app.modules.ocr.pipeline import queue_document_processing, run_ocr_pipeline
from app.modules.ocr.preprocess import PreprocessedPage
from app.modules.ocr.provider import OcrBlock
from app.modules.validation.engine import (
    FieldSignal,
    LineItemInput,
    ValidationInput,
    run_deterministic_validation,
    should_auto_approve,
)
from app.modules.validation.gst import (
    compute_gstin_checksum_char,
    is_valid_hsn_sac,
    validate_gstin,
)


def _valid_gstin(prefix14: str) -> str:
    return prefix14 + compute_gstin_checksum_char(prefix14)


def test_gstin_checksum_and_hsn_sac_validation() -> None:
    # Real-format valid checksum
    valid = _valid_gstin("27AABCU9603R1Z")
    ok, _ = validate_gstin(valid)
    assert ok is True

    # Tampered last check digit must fail
    bad_char = "0" if valid[-1] != "0" else "1"
    bad = valid[:-1] + bad_char
    ok_bad, msg_bad = validate_gstin(bad)
    assert ok_bad is False
    assert "checksum mismatch" in msg_bad

    # Invalid state code 95
    ok_state, _ = validate_gstin(_valid_gstin("95AABCU9603R1Z"))
    assert ok_state is False

    # HSN/SAC format
    assert is_valid_hsn_sac("8481") is True
    assert is_valid_hsn_sac("998314") is True
    assert is_valid_hsn_sac("84") is False
    assert is_valid_hsn_sac("ABCD") is False


def test_deterministic_gst_math_date_and_confidence_routing() -> None:
    gstin_mh = _valid_gstin("27AABCA1234F1Z")
    base_inp = ValidationInput(
        vendor_name="Apex Supplies",
        vendor_gstin=gstin_mh,
        buyer_gstin=None,
        invoice_number="INV-001",
        invoice_date=date(2026, 10, 15),
        due_date=date(2026, 11, 14),
        place_of_supply="27",
        currency="INR",
        subtotal_amount=Decimal("10000.00"),
        discount_amount=Decimal("0.00"),
        cgst_amount=Decimal("900.00"),
        sgst_amount=Decimal("900.00"),
        igst_amount=Decimal("0.00"),
        tax_amount=Decimal("1800.00"),
        total_amount=Decimal("11800.00"),
        rounding_tolerance=Decimal("1.0000"),
        is_file_duplicate=False,
        is_business_key_duplicate=False,
        fields=(
            FieldSignal(
                "vendor_name", "Apex Supplies", "Apex Supplies", Decimal("0.98"), Decimal("0.95")
            ),
            FieldSignal("invoice_number", "INV-001", "INV-001", Decimal("0.98"), Decimal("0.95")),
            FieldSignal(
                "invoice_date", "2026-10-15", "2026-10-15", Decimal("0.98"), Decimal("0.95")
            ),
            FieldSignal("total_amount", "11800.00", "11800.00", Decimal("0.98"), Decimal("0.95")),
        ),
        line_items=(
            LineItemInput(
                0,
                "8481",
                Decimal("10000.00"),
                Decimal("9"),
                Decimal("900.00"),
                Decimal("9"),
                Decimal("900.00"),
                None,
                None,
                Decimal("11800.00"),
            ),
        ),
        today=date(2026, 10, 20),
    )

    clean_outcomes = run_deterministic_validation(base_inp)
    assert all(o.passed for o in clean_outcomes)
    # Auto-approve OFF by default -> never auto-approves
    assert should_auto_approve(clean_outcomes, auto_approve_enabled=False) is False
    # Auto-approve ON + all pass -> eligible
    assert should_auto_approve(clean_outcomes, auto_approve_enabled=True) is True

    # Violate CGST+SGST vs IGST exclusivity + state mismatch + due date before invoice date
    bad_inp = ValidationInput(
        **{
            **base_inp.__dict__,
            "due_date": date(2026, 10, 1),
            "place_of_supply": "29",
            "igst_amount": Decimal("1800.00"),
            "total_amount": Decimal("13600.00"),
            "today": date(2026, 10, 20) + timedelta(days=0),
        }
    )
    bad_outcomes = run_deterministic_validation(bad_inp)
    failed_ids = {o.rule_id for o in bad_outcomes if not o.passed}
    assert "DATE_DUE_AFTER_INVOICE" in failed_ids
    assert "GST_CGST_SGST_VS_IGST_EXCLUSIVITY" in failed_ids
    assert "GST_STATE_VS_PLACE_OF_SUPPLY" in failed_ids
    assert should_auto_approve(bad_outcomes, auto_approve_enabled=True) is False


class _InMemorySessionStore:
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


class _InMemoryStorageProvider:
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
        return StoredObjectMeta(content_length=len(item[0]), content_type=item[1], etag='"mock"')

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
        gstin = _valid_gstin("27AABCA1234F1Z")
        data = InvoiceExtractionSchema(
            vendor_name="Apex Supplies",
            vendor_gstin=gstin,
            buyer_name=None,
            buyer_gstin=None,
            invoice_number="INV-99",
            invoice_date="2026-10-15",
            due_date="2026-11-14",
            place_of_supply="27",
            currency="INR",
            irn=None,
            subtotal_amount="10000.00",
            discount_amount=None,
            cgst_amount="900.00",
            sgst_amount="900.00",
            igst_amount="0.00",
            tax_amount="1800.00",
            total_amount="11800.00",
            line_items=[
                ExtractedLineItemSchema(
                    description="Valve",
                    hsn_sac="8481",
                    quantity="10",
                    unit_price="1000.00",
                    discount_amount=None,
                    taxable_value="10000.00",
                    cgst_rate="9",
                    cgst_amount="900.00",
                    sgst_rate="9",
                    sgst_amount="900.00",
                    igst_rate=None,
                    igst_amount=None,
                    total_amount="11800.00",
                    model_confidence=0.95,
                )
            ],
            field_confidences=[
                FieldConfidenceItem(field_name="vendor_name", confidence=0.96),
                FieldConfidenceItem(field_name="invoice_number", confidence=0.96),
                FieldConfidenceItem(field_name="invoice_date", confidence=0.96),
                FieldConfidenceItem(field_name="total_amount", confidence=0.96),
            ],
        )
        return ExtractionOutput(
            data=data,
            provider=self.provider_name,
            model=self.model_name,
            prompt_version="v1.0.0",
            input_tokens=100,
            output_tokens=50,
            cost_usd=Decimal("0.000100"),
            latency_ms=100,
            raw_response_json=data.model_dump(mode="json"),
        )


def test_validation_pipeline_and_endpoints() -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session_store = _InMemorySessionStore()
    storage = _InMemoryStorageProvider()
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
        signup = client.post(
            "/api/v1/auth/signup",
            json={
                "email": "val@orga.in",
                "full_name": "Val User",
                "password": "StrongPassword!123",
                "organization_name": "Val Org",
            },
        ).json()
        csrf = signup["csrf_token"]
        org_id = uuid.UUID(signup["organization_id"])

        pdf_doc = fitz.open()
        pg = pdf_doc.new_page()
        pg.insert_text((50, 50), "Apex Supplies\nINV-99\n2026-10-15\n11800.00")
        pdf_bytes = io.BytesIO(pdf_doc.tobytes()).getvalue()
        pdf_doc.close()

        sha = hashlib.sha256(pdf_bytes).hexdigest()
        p = client.post(
            "/api/v1/documents/presign",
            headers={"X-CSRF-Token": csrf},
            json={
                "filename": "val.pdf",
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
                "original_filename": "val.pdf",
                "mime_type": "application/pdf",
                "file_sha256": sha,
            },
        ).json()
        doc_id = uuid.UUID(doc["id"])

        with testing_session() as db:
            queue_document_processing(db, document_id=doc_id, organization_id=org_id)
            run_ocr_pipeline(db, storage, _StubOCR(), document_id=doc_id, organization_id=org_id)
            run_extraction_pipeline(
                db, storage, _FakeExtractor(), document_id=doc_id, organization_id=org_id
            )

        val_res = client.post(
            f"/api/v1/documents/{doc['id']}/validate",
            headers={"X-CSRF-Token": csrf},
        )
        assert val_res.status_code == 200
        body = val_res.json()
        assert body["status"] == "NEEDS_REVIEW"
        assert body["failed_count"] == 0
        assert body["passed_count"] > 5
