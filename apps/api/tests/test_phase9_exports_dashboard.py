"""Phase 9 tests: JSON, CSV, Tally XML exports, batch CSV, and dashboard stats."""

import csv
import io
import secrets
import uuid
import xml.etree.ElementTree as ET
from collections.abc import Generator
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.rate_limit import get_rate_limiter
from app.core.security import SessionData, get_session_store
from app.core.storage import StoredObjectMeta, get_storage_provider
from app.main import create_app
from app.models.document import Document
from app.models.extraction import ExtractedField, ExtractionRun, LineItem
from app.models.identity import AuditEvent
from app.models.validation import ValidationResult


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
    def generate_presigned_put(
        self, *, key: str, content_type: str, expires_in: int = 900
    ) -> str:
        return f"https://storage.local/put/{key}"

    def generate_presigned_get(self, *, key: str, expires_in: int = 900) -> str:
        return f"https://storage.local/get/{key}"

    def head_object(self, key: str) -> StoredObjectMeta:
        return StoredObjectMeta(content_length=1024, content_type="application/pdf")

    def read_prefix(self, key: str, num_bytes: int = 16) -> bytes:
        return b"%PDF-1.4"

    def get_bytes(self, key: str) -> bytes:
        return b"%PDF-1.4"

    def put_bytes(self, *, key: str, data: bytes, content_type: str) -> None:
        return None

    def delete_object(self, key: str) -> None:
        return None


class _AllowAllLimiter:
    def check_and_increment(self, key: str, limit: int, window_seconds: int) -> bool:
        return True


@pytest.fixture()
def export_env() -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    sessions = _MemSessions()
    storage = _MemStorage()
    limiter = _AllowAllLimiter()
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
        yield client, testing_session


def _signup(client: TestClient, email: str, org: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "password": "StrongPassword!123",
            "full_name": "Export Tester",
            "organization_name": org,
        },
    )
    assert res.status_code == 201, res.text
    data: dict[str, Any] = res.json()
    return {
        "csrf": str(data["csrf_token"]),
        "org_id": str(data["organization_id"]),
    }


def _seed_approved_invoice(session_factory: sessionmaker[Session], org_id: uuid.UUID) -> uuid.UUID:
    doc_id = uuid.uuid4()
    with session_factory() as db:
        doc = Document(
            id=doc_id,
            organization_id=org_id,
            original_filename="acme-invoice.pdf",
            storage_key=f"orgs/{org_id}/documents/{doc_id}/acme-invoice.pdf",
            mime_type="application/pdf",
            file_size_bytes=2048,
            file_sha256="b" * 64,
            status="APPROVED",
            vendor_name="=EVIL_FORMULA_VENDOR",
            vendor_gstin="29ABCDE1234F1Z5",
            invoice_number="INV-2026-009",
            invoice_date=date(2026, 4, 15),
            due_date=date(2026, 5, 15),
            currency="INR",
            subtotal_amount=Decimal("1000.00"),
            tax_amount=Decimal("180.00"),
            total_amount=Decimal("1180.00"),
        )
        db.add(doc)
        db.flush()

        run = ExtractionRun(
            organization_id=org_id,
            document_id=doc_id,
            strategy="hybrid",
            provider="gemini",
            model="gemini-2.5-flash",
            prompt_version="v1",
            input_tokens=100,
            output_tokens=50,
            cost_usd=Decimal("0.001"),
            latency_ms=120,
            status="SUCCESS",
        )
        db.add(run)
        db.flush()

        db.add(
            ExtractedField(
                organization_id=org_id,
                document_id=doc_id,
                extraction_run_id=run.id,
                field_name="invoice_number",
                field_value="INV-2026-009",
                method="hybrid",
                validation_status="PASS",
                human_status="VERIFIED",
            )
        )
        db.add(
            LineItem(
                organization_id=org_id,
                document_id=doc_id,
                line_index=1,
                description="+SUM(1,2) Cloud Hosting",
                hsn_sac="998315",
                quantity=Decimal("1"),
                unit_price=Decimal("1000.00"),
                taxable_value=Decimal("1000.00"),
                cgst_rate=Decimal("9.0"),
                cgst_amount=Decimal("90.00"),
                sgst_rate=Decimal("9.0"),
                sgst_amount=Decimal("90.00"),
                igst_rate=Decimal("0"),
                igst_amount=Decimal("0.00"),
                total_amount=Decimal("1180.00"),
            )
        )
        db.add(
            ValidationResult(
                organization_id=org_id,
                document_id=doc_id,
                rule_id="GST_SUM_MATCH",
                field_name="total_amount",
                severity="ERROR",
                passed=True,
                message="Totals match",
            )
        )
        db.commit()
    return doc_id


def test_exports_json_csv_tally_xml_and_dashboard_stats(
    export_env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """Verify JSON, CSV (formula-safe), Tally XML, batch CSV, stats, and tenant isolation."""
    client, session_factory = export_env
    org_a = _signup(client, "export_a@example.com", "Export Org A")
    doc_id = _seed_approved_invoice(session_factory, uuid.UUID(org_a["org_id"]))

    unready_id = uuid.uuid4()
    with session_factory() as db:
        db.add(
            Document(
                id=unready_id,
                organization_id=uuid.UUID(org_a["org_id"]),
                original_filename="pending.pdf",
                storage_key=f"orgs/{org_a['org_id']}/documents/{unready_id}/pending.pdf",
                mime_type="application/pdf",
                file_size_bytes=512,
                file_sha256="c" * 64,
                status="UPLOADED",
            )
        )
        db.commit()

    # 1. Unready document returns 409
    unready_res = client.get(f"/api/v1/exports/documents/{unready_id}?format=json")
    assert unready_res.status_code == 409

    # 2. Canonical JSON export
    json_res = client.get(f"/api/v1/exports/documents/{doc_id}?format=json")
    assert json_res.status_code == 200, json_res.text
    payload = json_res.json()
    assert payload["document_id"] == str(doc_id)
    assert payload["invoice"]["invoice_number"] == "INV-2026-009"
    assert payload["invoice"]["total_amount"] == "1180.0000"
    assert len(payload["line_items"]) == 1
    assert payload["validation"]["passed_count"] == 1

    # 3. CSV export with formula injection neutralization
    csv_res = client.get(f"/api/v1/exports/documents/{doc_id}?format=csv")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    rows = list(csv.reader(io.StringIO(csv_res.text)))
    assert len(rows) == 2
    assert rows[1][2] == "'=EVIL_FORMULA_VENDOR"
    assert rows[1][12] == "'+SUM(1,2) Cloud Hosting"

    # 4. Tally Prime XML export
    xml_res = client.get(f"/api/v1/exports/documents/{doc_id}?format=tally_xml")
    assert xml_res.status_code == 200
    assert "application/xml" in xml_res.headers["content-type"]
    root = ET.fromstring(xml_res.text)
    voucher = root.find(".//VOUCHER")
    assert voucher is not None
    assert voucher.attrib["VCHTYPE"] == "Purchase"
    assert voucher.findtext("DATE") == "20260415"
    assert voucher.findtext("VOUCHERNUMBER") == "INV-2026-009"
    assert voucher.findtext("PARTYGSTIN") == "29ABCDE1234F1Z5"
    ledger_names = [el.findtext("LEDGERNAME") for el in voucher.findall("ALLLEDGERENTRIES.LIST")]
    assert "Purchase Account" in ledger_names
    assert "Input CGST" in ledger_names
    assert "Input SGST" in ledger_names

    # 5. Batch CSV export filtered by APPROVED
    batch_res = client.get("/api/v1/exports/batch.csv?status=APPROVED")
    assert batch_res.status_code == 200
    batch_rows = list(csv.reader(io.StringIO(batch_res.text)))
    assert len(batch_rows) == 2

    # 6. Dashboard stats
    stats_res = client.get("/api/v1/documents/stats/summary")
    assert stats_res.status_code == 200
    stats = stats_res.json()
    assert stats["total_documents"] == 2
    assert stats["by_status"]["APPROVED"] == 1
    assert stats["by_status"]["UPLOADED"] == 1
    assert Decimal(stats["approved_total_amount"]) == Decimal("1180.0000")

    # 7. Audit events recorded for exports
    with session_factory() as db:
        actions = list(
            db.scalars(
                select(AuditEvent.event_type).where(
                    AuditEvent.organization_id == uuid.UUID(org_a["org_id"]),
                    AuditEvent.event_type.in_(["document.exported", "document.batch_exported"]),
                )
            ).all()
        )
        assert actions.count("document.exported") == 3
        assert actions.count("document.batch_exported") == 1

    # 8. Cross-tenant isolation: Org B cannot export Org A's doc
    _signup(client, "export_b@example.com", "Export Org B")
    cross_res = client.get(f"/api/v1/exports/documents/{doc_id}?format=json")
    assert cross_res.status_code == 404
