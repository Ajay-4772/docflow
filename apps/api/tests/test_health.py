"""Baseline tests for FastAPI health, readiness, headers, and Celery ping."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.health import DependencyStatus
from app.main import create_app
from app.workers.celery_app import ping


def test_health_endpoint_returns_ok_and_security_headers() -> None:
    client = TestClient(create_app())
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "vorzon-docs"
    assert "X-Request-ID" in res.headers
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"


def test_ready_endpoint_returns_200_when_all_dependencies_healthy() -> None:
    ok_status = DependencyStatus(ok=True, detail="ok")
    with (
        patch("app.main.check_database_ready", return_value=ok_status),
        patch("app.main.check_redis_ready", return_value=ok_status),
        patch("app.main.check_storage_ready", return_value=ok_status),
    ):
        client = TestClient(create_app())
        res = client.get("/api/v1/ready")
    assert res.status_code == 200
    assert res.json()["status"] == "ready"


def test_ready_endpoint_returns_503_when_dependency_fails() -> None:
    ok_status = DependencyStatus(ok=True, detail="ok")
    fail_status = DependencyStatus(ok=False, detail="connection refused")
    with (
        patch("app.main.check_database_ready", return_value=ok_status),
        patch("app.main.check_redis_ready", return_value=fail_status),
        patch("app.main.check_storage_ready", return_value=ok_status),
    ):
        client = TestClient(create_app())
        res = client.get("/api/v1/ready")
    assert res.status_code == 503
    assert res.json()["status"] == "degraded"
    assert res.json()["checks"]["redis"]["ok"] is False


def test_celery_ping_task() -> None:
    assert ping() == "pong"
