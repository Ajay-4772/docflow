"""Security primitives: Argon2id passwords, SHA-256 tokens, sessions, and CSRF."""

import hashlib
import hmac
import json
import secrets
import uuid
from dataclasses import dataclass
from typing import Protocol

import redis
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import get_settings

_password_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=2,
)

SESSION_COOKIE_NAME = "vorzon_docs_session"
CSRF_COOKIE_NAME = "vorzon_docs_csrf"
SESSION_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days
API_KEY_PREFIX = "df_live_"


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def sha256_hex(value: str) -> str:
    """Return lowercase SHA-256 hex digest for tokens and API keys."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Generate a new API key: (raw_key, key_prefix, key_hash)."""
    raw_secret = secrets.token_urlsafe(32)
    raw_key = f"{API_KEY_PREFIX}{raw_secret}"
    return raw_key, raw_key[:16], sha256_hex(raw_key)


def generate_invite_token() -> tuple[str, str]:
    """Generate an invitation token: (raw_token, token_hash)."""
    raw = secrets.token_urlsafe(32)
    return raw, sha256_hex(raw)


@dataclass(frozen=True)
class SessionData:
    """Authenticated session payload stored in Redis."""

    user_id: uuid.UUID
    organization_id: uuid.UUID
    csrf_token: str


class SessionStore(Protocol):
    """Protocol for session persistence."""

    def create(self, user_id: uuid.UUID, organization_id: uuid.UUID) -> tuple[str, SessionData]: ...
    def get(self, session_token: str) -> SessionData | None: ...
    def delete(self, session_token: str) -> None: ...
    def delete_user_sessions(self, user_id: uuid.UUID) -> None: ...


class RedisSessionStore:
    """Redis-backed session store with hashed session keys."""

    def __init__(self, redis_url: str) -> None:
        self._client = redis.Redis.from_url(redis_url, decode_responses=True, socket_timeout=2.0)

    def _key(self, session_token: str) -> str:
        return f"session:{sha256_hex(session_token)}"

    def _user_sessions_key(self, user_id: uuid.UUID) -> str:
        return f"user_sessions:{user_id}"

    def create(self, user_id: uuid.UUID, organization_id: uuid.UUID) -> tuple[str, SessionData]:
        token = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(24)
        data = SessionData(
            user_id=user_id,
            organization_id=organization_id,
            csrf_token=csrf_token,
        )
        payload = json.dumps(
            {
                "user_id": str(user_id),
                "organization_id": str(organization_id),
                "csrf_token": csrf_token,
            }
        )
        session_key = self._key(token)
        self._client.setex(session_key, SESSION_TTL_SECONDS, payload)
        user_key = self._user_sessions_key(user_id)
        self._client.sadd(user_key, session_key)
        self._client.expire(user_key, SESSION_TTL_SECONDS)
        return token, data

    def get(self, session_token: str) -> SessionData | None:
        raw = self._client.get(self._key(session_token))
        if not raw or not isinstance(raw, str):
            return None
        parsed = json.loads(raw)
        return SessionData(
            user_id=uuid.UUID(parsed["user_id"]),
            organization_id=uuid.UUID(parsed["organization_id"]),
            csrf_token=parsed["csrf_token"],
        )

    def delete(self, session_token: str) -> None:
        self._client.delete(self._key(session_token))

    def delete_user_sessions(self, user_id: uuid.UUID) -> None:
        user_key = self._user_sessions_key(user_id)
        session_keys = list(self._client.smembers(user_key))
        if session_keys:
            self._client.delete(*session_keys)
        self._client.delete(user_key)


def get_session_store() -> SessionStore:
    """Return configured Redis session store."""
    return RedisSessionStore(get_settings().redis_url)


def verify_csrf_token(expected: str, provided: str | None) -> bool:
    """Constant-time CSRF token comparison."""
    if not provided:
        return False
    return hmac.compare_digest(expected, provided)
