"""Concurrent ASGI load-test harness for Vorzon Docs API endpoints."""

import asyncio
import logging
import os
import secrets
import statistics
import tempfile
import time
import uuid
from collections.abc import Generator

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base, get_db
from app.core.rate_limit import get_rate_limiter
from app.core.security import SessionData, get_session_store
from app.main import create_app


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


class _AllowAllLimiter:
    def check_and_increment(self, key: str, limit: int, window_seconds: int) -> bool:
        return True


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(round((pct / 100.0) * (len(sorted_vals) - 1)))))
    return sorted_vals[idx]


async def run_load_test(total_requests: int = 200, concurrency: int = 20) -> None:
    """Execute concurrent requests against the FastAPI ASGI app and report latencies."""
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        engine = create_engine(
            f"sqlite+pysqlite:///{db_path}",
            connect_args={"check_same_thread": False},
            pool_size=25,
            max_overflow=10,
        )
        Base.metadata.create_all(bind=engine)
        testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        sessions = _MemSessions()
        limiter = _AllowAllLimiter()
        app = create_app()
        logging.disable(logging.WARNING)

        def override_db() -> Generator[Session, None, None]:
            db = testing_session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_session_store] = lambda: sessions
        app.dependency_overrides[get_rate_limiter] = lambda: limiter

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            signup = await client.post(
                "/api/v1/auth/signup",
                json={
                    "email": "loadtest@example.com",
                    "password": "StrongPassword!123",
                    "full_name": "Load Tester",
                    "organization_name": "Load Test Org",
                },
            )
            assert signup.status_code == 201, signup.text

            endpoints = [
                "/api/v1/health",
                "/api/v1/documents",
                "/api/v1/documents/stats/summary",
                "/api/v1/usage/summary",
            ]

            for path in endpoints:
                sem = asyncio.Semaphore(concurrency)
                latencies_ms: list[float] = []
                errors = 0

                async def hit(target: str) -> None:
                    nonlocal errors
                    async with sem:
                        t0 = time.perf_counter()
                        resp = await client.get(target)
                        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                        if resp.status_code != 200:
                            errors += 1

                t_start = time.perf_counter()
                await asyncio.gather(*(hit(path) for _ in range(total_requests)))
                elapsed = time.perf_counter() - t_start
                latencies_ms.sort()
                print(
                    f"{path:34s} | n={total_requests} conc={concurrency} err={errors} "
                    f"rps={total_requests / elapsed:6.1f} "
                    f"p50={statistics.median(latencies_ms):6.2f}ms "
                    f"p95={_percentile(latencies_ms, 95):6.2f}ms "
                    f"p99={_percentile(latencies_ms, 99):6.2f}ms"
                )
        engine.dispose()
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)


if __name__ == "__main__":
    asyncio.run(run_load_test())
