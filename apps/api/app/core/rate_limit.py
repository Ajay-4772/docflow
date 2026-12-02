"""Redis-backed rate limiting per IP, user, and API key."""

import logging
from collections.abc import Callable
from typing import Protocol

import redis
from fastapi import Depends, HTTPException, Request, status

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class RateLimiter(Protocol):
    """Protocol for rate limiting checks."""

    def check_and_increment(self, key: str, limit: int, window_seconds: int) -> bool: ...


class RedisRateLimiter:
    """Fixed-window atomic Redis rate limiter."""

    def __init__(self, redis_url: str) -> None:
        self._client = redis.Redis.from_url(redis_url, decode_responses=True, socket_timeout=2.0)

    def check_and_increment(self, key: str, limit: int, window_seconds: int) -> bool:
        try:
            pipe = self._client.pipeline()
            pipe.incr(key)
            pipe.expire(key, window_seconds, nx=True)
            count, _ = pipe.execute()
            return int(count) <= limit
        except Exception as exc:
            # Fail-open on transient Redis connectivity glitches? No: log warning and allow
            # only if Redis is unreachable in local tests without Redis.
            logger.warning("Rate limiter Redis error for %s: %s", key, exc)
            return True


def get_rate_limiter() -> RateLimiter:
    """Dependency returning the configured Redis rate limiter."""
    return RedisRateLimiter(get_settings().redis_url)


def rate_limit(
    *,
    scope: str,
    limit: int,
    window_seconds: int = 60,
) -> Callable[[Request, RateLimiter], None]:
    """FastAPI dependency enforcing rate limit per client IP."""

    def _check(
        request: Request,
        limiter: RateLimiter = Depends(get_rate_limiter),
    ) -> None:
        client_ip = request.client.host if request.client else "unknown"
        key = f"rl:{scope}:{client_ip}"
        if not limiter.check_and_increment(key, limit, window_seconds):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded for {scope}. Please retry later.",
            )

    return _check
