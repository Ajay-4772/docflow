"""Phase 19 tests: in-app outgoing GST invoice builder, tax split, PDF export, and isolation."""

import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.security import SessionData, get_session_store, hash_password
from app.main import create_app
from app.models.identity import Membership, Organization, User


class _MemSessions:
    def __init__(self) -> None:
        self._s: dict[str, SessionData] = {}

    def create(self, user_id: uuid.UUID, organization_id: uuid.UUID) -> tuple[str, SessionData]:
        t = "tok-" + uuid.uuid4().hex
        c = "csrf-" + uuid.uuid4().hex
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
    app = create_app()

    def override_db() -> Generator[Session, None, None]:
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_session_store] = lambda: sessions

    with TestClient(app) as client:
        yield client, SessionLocal, sessions

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_in_app_invoice_builder_gst_split_lifecycle_pdf_and_isolation(
    env: tuple[TestClient, sessionmaker[Session], _MemSessions],
) -> None:
    client, SessionLocal, sessions = env
    with SessionLocal() as db:
        org = Organization(
            id=uuid.uuid4(),
            name="Vorzon Seller",
            slug="vorzon-seller",
            gstin="27AABCV1234F1Z5",
            state_code="27",
        )
        other_org = Organization(id=uuid.uuid4(), name="Other Org", slug="other-org")
        admin = User(
            id=uuid.uuid4(),
            email="admin@vorzon.test",
            full_name="Admin",
            password_hash=hash_password("Pass1234!"),
        )
        other_user = User(
            id=uuid.uuid4(),
            email="other@other.test",
            full_name="Other",
            password_hash=hash_password("Pass1234!"),
        )
        db.add_all([org, other_org, admin, other_user])
        db.flush()
        db.add_all(
            [
                Membership(organization_id=org.id, user_id=admin.id, role="admin"),
                Membership(organization_id=other_org.id, user_id=other_user.id, role="admin"),
            ]
        )
        db.commit()

    tok, data = sessions.create(admin.id, org.id)
    client.cookies.set("vorzon_docs_session", tok)
    hdr = {"X-CSRF-Token": data.csrf_token}

    # 1. Intra-state (27 -> 27) splits GST into CGST + SGST
    intra = client.post(
        "/api/v1/invoices",
        json={
            "invoice_number": "VZ-2026-001",
            "issue_date": "2026-12-04",
            "buyer_name": "Mumbai Buyer",
            "place_of_supply": "27",
            "issue_now": False,
            "lines": [
                {
                    "description": "Cloud OCR Package",
                    "hsn_sac": "998314",
                    "quantity": "2",
                    "unit_price": "500.00",
                    "tax_rate": "18",
                }
            ],
        },
        headers=hdr,
    )
    assert intra.status_code == 201
    inv1 = intra.json()
    assert inv1["status"] == "DRAFT"
    assert float(inv1["subtotal_amount"]) == 1000.0
    assert float(inv1["cgst_amount"]) == 90.0
    assert float(inv1["sgst_amount"]) == 90.0
    assert float(inv1["igst_amount"]) == 0.0
    assert float(inv1["total_amount"]) == 1180.0

    # Duplicate invoice number blocked (409)
    dup = client.post(
        "/api/v1/invoices",
        json={
            "invoice_number": "VZ-2026-001",
            "issue_date": "2026-12-04",
            "buyer_name": "Mumbai Buyer",
            "lines": [{"description": "Item", "quantity": "1", "unit_price": "100"}],
        },
        headers=hdr,
    )
    assert dup.status_code == 409

    # 2. Inter-state (27 -> 29) uses IGST
    inter = client.post(
        "/api/v1/invoices",
        json={
            "invoice_number": "VZ-2026-002",
            "issue_date": "2026-12-04",
            "buyer_name": "Bengaluru Buyer",
            "place_of_supply": "29",
            "issue_now": True,
            "lines": [{"description": "API License", "quantity": "1", "unit_price": "2000.00"}],
        },
        headers=hdr,
    )
    assert inter.status_code == 201
    assert inter.json()["status"] == "ISSUED"
    assert float(inter.json()["igst_amount"]) == 360.0
    assert float(inter.json()["cgst_amount"]) == 0.0

    # 3. Issue draft -> download PDF -> void
    iss = client.post(f"/api/v1/invoices/{inv1['id']}/issue", headers=hdr)
    assert iss.status_code == 200
    assert iss.json()["status"] == "ISSUED"

    pdf_res = client.get(f"/api/v1/invoices/{inv1['id']}/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-")

    void_res = client.post(f"/api/v1/invoices/{inv1['id']}/void", headers=hdr)
    assert void_res.status_code == 200
    assert void_res.json()["status"] == "VOID"

    # 4. Cross-tenant isolation
    o_tok, o_data = sessions.create(other_user.id, other_org.id)
    client.cookies.set("vorzon_docs_session", o_tok)
    assert client.get("/api/v1/invoices").json()["items"] == []
    assert client.get(f"/api/v1/invoices/{inv1['id']}/pdf").status_code == 404
