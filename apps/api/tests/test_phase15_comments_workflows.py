"""Phase 15 tests: threaded document comments, resolution, and multi-step approval workflows."""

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
from app.core.security import SessionData, get_session_store, hash_password
from app.core.storage import StoredObjectMeta, get_storage_provider
from app.main import create_app
from app.models.document import Document
from app.models.identity import Membership, Organization, User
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


def _seed_org_and_users(
    db: Session,
) -> tuple[Organization, User, User, User, User, Document]:
    org = Organization(
        id=uuid.uuid4(),
        name="Vorzon Acme",
        slug="vorzon-acme",
        separation_of_duties=True,
    )
    db.add(org)
    db.flush()

    owner = User(
        id=uuid.uuid4(),
        email="owner@vorzon.test",
        full_name="Owner User",
        password_hash=hash_password("Pass1234!"),
    )
    admin = User(
        id=uuid.uuid4(),
        email="admin@vorzon.test",
        full_name="Admin User",
        password_hash=hash_password("Pass1234!"),
    )
    reviewer = User(
        id=uuid.uuid4(),
        email="reviewer@vorzon.test",
        full_name="Reviewer User",
        password_hash=hash_password("Pass1234!"),
    )
    viewer = User(
        id=uuid.uuid4(),
        email="viewer@vorzon.test",
        full_name="Viewer User",
        password_hash=hash_password("Pass1234!"),
    )
    db.add_all([owner, admin, reviewer, viewer])
    db.flush()

    db.add_all(
        [
            Membership(organization_id=org.id, user_id=owner.id, role="owner"),
            Membership(organization_id=org.id, user_id=admin.id, role="admin"),
            Membership(organization_id=org.id, user_id=reviewer.id, role="reviewer"),
            Membership(organization_id=org.id, user_id=viewer.id, role="viewer"),
        ]
    )
    doc = Document(
        id=uuid.uuid4(),
        organization_id=org.id,
        uploaded_by=owner.id,
        original_filename="inv-001.pdf",
        mime_type="application/pdf",
        file_size_bytes=1234,
        file_sha256=hashlib.sha256(b"inv-001").hexdigest(),
        storage_key=f"{org.id}/inv-001.pdf",
        status=DocumentStatus.NEEDS_REVIEW.value,
    )
    db.add(doc)
    db.commit()
    return org, owner, admin, reviewer, viewer, doc


def _auth_headers(
    client: TestClient, sessions: _MemSessions, user_id: uuid.UUID, org_id: uuid.UUID
) -> dict[str, str]:
    tok, data = sessions.create(user_id, org_id)
    client.cookies.set("vorzon_docs_session", tok)
    return {"X-CSRF-Token": data.csrf_token}


def test_threaded_comments_resolution_and_isolation(
    env: tuple[TestClient, sessionmaker[Session], _MemSessions],
) -> None:
    client, SessionLocal, sessions = env
    with SessionLocal() as db:
        org, owner, _admin, reviewer, viewer, doc = _seed_org_and_users(db)
        other_org = Organization(id=uuid.uuid4(), name="Other Org", slug="other-org")
        other_user = User(
            id=uuid.uuid4(),
            email="outsider@other.test",
            full_name="Outsider",
            password_hash=hash_password("Pass1234!"),
        )
        db.add_all([other_org, other_user])
        db.flush()
        db.add(Membership(organization_id=other_org.id, user_id=other_user.id, role="owner"))
        db.commit()

    # Viewer can read empty comments, cannot post
    v_hdr = _auth_headers(client, sessions, viewer.id, org.id)
    assert client.get(f"/api/v1/documents/{doc.id}/comments").status_code == 200
    assert (
        client.post(
            f"/api/v1/documents/{doc.id}/comments",
            json={"body": "Viewer comment"},
            headers=v_hdr,
        ).status_code
        == 403
    )

    # Owner posts root comment
    o_hdr = _auth_headers(client, sessions, owner.id, org.id)
    c1_res = client.post(
        f"/api/v1/documents/{doc.id}/comments",
        json={"body": "Please verify GSTIN before approval."},
        headers=o_hdr,
    )
    assert c1_res.status_code == 201
    c1 = c1_res.json()
    assert c1["author_name"] == "Owner User"
    assert c1["is_resolved"] is False

    # Reviewer replies in thread and resolves
    r_hdr = _auth_headers(client, sessions, reviewer.id, org.id)
    c2_res = client.post(
        f"/api/v1/documents/{doc.id}/comments",
        json={"body": "GSTIN verified against portal.", "parent_comment_id": c1["id"]},
        headers=r_hdr,
    )
    assert c2_res.status_code == 201
    assert c2_res.json()["parent_comment_id"] == c1["id"]

    res_res = client.post(
        f"/api/v1/documents/{doc.id}/comments/{c1['id']}/resolve",
        json={"resolved": True},
        headers=r_hdr,
    )
    assert res_res.status_code == 200
    assert res_res.json()["is_resolved"] is True

    list_res = client.get(f"/api/v1/documents/{doc.id}/comments")
    assert len(list_res.json()["comments"]) == 2

    # Cross-tenant isolation: other org cannot see or post
    other_hdr = _auth_headers(client, sessions, other_user.id, other_org.id)
    assert client.get(f"/api/v1/documents/{doc.id}/comments").status_code == 404
    assert (
        client.post(
            f"/api/v1/documents/{doc.id}/comments",
            json={"body": "Sneaky"},
            headers=other_hdr,
        ).status_code
        == 404
    )


def test_multistep_approval_workflow_sequential_role_and_sod_guards(
    env: tuple[TestClient, sessionmaker[Session], _MemSessions],
) -> None:
    client, SessionLocal, sessions = env
    with SessionLocal() as db:
        org, owner, admin, reviewer, _viewer, doc = _seed_org_and_users(db)

    r_hdr = _auth_headers(client, sessions, reviewer.id, org.id)
    cfg_res = client.post(
        f"/api/v1/documents/{doc.id}/approval-steps",
        json={
            "steps": [
                {"title": "Tax & GST Review", "required_role": "reviewer"},
                {"title": "Finance Sign-off", "required_role": "admin"},
            ]
        },
        headers=r_hdr,
    )
    assert cfg_res.status_code == 200
    wf = cfg_res.json()
    assert len(wf["steps"]) == 2
    assert wf["current_step_order"] == 1
    step1_id = wf["steps"][0]["id"]
    step2_id = wf["steps"][1]["id"]

    # Legacy single-step approval is blocked while workflow has pending steps
    legacy_res = client.post(
        f"/api/v1/documents/{doc.id}/review/decision",
        json={"decision": "APPROVED", "notes": "Bypass"},
        headers=r_hdr,
    )
    assert legacy_res.status_code == 409

    # Out-of-order approval (Step 2 before Step 1) is blocked
    a_hdr = _auth_headers(client, sessions, admin.id, org.id)
    oor_res = client.post(
        f"/api/v1/documents/{doc.id}/approval-steps/{step2_id}/decision",
        json={"decision": "APPROVED"},
        headers=a_hdr,
    )
    assert oor_res.status_code == 409

    # Separation of duties: uploader (owner) cannot approve Step 1
    o_hdr = _auth_headers(client, sessions, owner.id, org.id)
    sod_res = client.post(
        f"/api/v1/documents/{doc.id}/approval-steps/{step1_id}/decision",
        json={"decision": "APPROVED"},
        headers=o_hdr,
    )
    assert sod_res.status_code == 403

    # Reviewer approves Step 1 -> document remains NEEDS_REVIEW, current_step_order moves to 2
    r_hdr = _auth_headers(client, sessions, reviewer.id, org.id)
    s1_res = client.post(
        f"/api/v1/documents/{doc.id}/approval-steps/{step1_id}/decision",
        json={"decision": "APPROVED", "notes": "Tax checks out"},
        headers=r_hdr,
    )
    assert s1_res.status_code == 200
    assert s1_res.json()["document_status"] == "NEEDS_REVIEW"
    assert s1_res.json()["current_step_order"] == 2

    # Reviewer cannot approve Step 2 (requires admin)
    s2_forbidden = client.post(
        f"/api/v1/documents/{doc.id}/approval-steps/{step2_id}/decision",
        json={"decision": "APPROVED"},
        headers=r_hdr,
    )
    assert s2_forbidden.status_code == 403

    # Admin approves Step 2 -> document automatically transitions to APPROVED
    a_hdr = _auth_headers(client, sessions, admin.id, org.id)
    s2_res = client.post(
        f"/api/v1/documents/{doc.id}/approval-steps/{step2_id}/decision",
        json={"decision": "APPROVED", "notes": "Finance approved"},
        headers=a_hdr,
    )
    assert s2_res.status_code == 200
    assert s2_res.json()["document_status"] == "APPROVED"
    assert s2_res.json()["current_step_order"] is None


def test_multistep_approval_rejection_finalizes_document(
    env: tuple[TestClient, sessionmaker[Session], _MemSessions],
) -> None:
    client, SessionLocal, sessions = env
    with SessionLocal() as db:
        org, _owner, admin, reviewer, _viewer, doc = _seed_org_and_users(db)

    r_hdr = _auth_headers(client, sessions, reviewer.id, org.id)
    cfg = client.post(
        f"/api/v1/documents/{doc.id}/approval-steps",
        json={
            "steps": [
                {"title": "Tax Review", "required_role": "reviewer"},
                {"title": "Admin Sign-off", "required_role": "admin"},
            ]
        },
        headers=r_hdr,
    ).json()
    step1_id = cfg["steps"][0]["id"]

    rej = client.post(
        f"/api/v1/documents/{doc.id}/approval-steps/{step1_id}/decision",
        json={"decision": "REJECTED", "notes": "Duplicate invoice"},
        headers=r_hdr,
    )
    assert rej.status_code == 200
    assert rej.json()["document_status"] == "REJECTED"
    assert rej.json()["steps"][0]["status"] == "REJECTED"
