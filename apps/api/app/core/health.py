"""Dependency readiness probes for PostgreSQL, Redis, and S3/MinIO."""

import logging
from dataclasses import dataclass

import boto3
import redis
from botocore.client import Config

from app.core.config import get_settings
from app.core.database import check_postgres

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DependencyStatus:
    """Result of a single dependency readiness check."""

    ok: bool
    detail: str


def check_database_ready() -> DependencyStatus:
    """Check PostgreSQL connectivity."""
    try:
        if check_postgres():
            return DependencyStatus(ok=True, detail="ok")
        return DependencyStatus(ok=False, detail="unexpected_result")
    except Exception as exc:
        logger.warning("Database readiness check failed: %s", exc)
        return DependencyStatus(ok=False, detail=str(exc))


def check_redis_ready() -> DependencyStatus:
    """Check Redis connectivity via PING."""
    settings = get_settings()
    try:
        client = redis.Redis.from_url(settings.redis_url, socket_timeout=2.0)
        if client.ping():
            return DependencyStatus(ok=True, detail="ok")
        return DependencyStatus(ok=False, detail="ping_failed")
    except Exception as exc:
        logger.warning("Redis readiness check failed: %s", exc)
        return DependencyStatus(ok=False, detail=str(exc))


def check_storage_ready() -> DependencyStatus:
    """Check S3/MinIO bucket accessibility."""
    settings = get_settings()
    try:
        client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key_id,
            aws_secret_access_key=settings.s3_secret_access_key,
            region_name=settings.s3_region,
            use_ssl=settings.s3_use_ssl,
            config=Config(connect_timeout=2, read_timeout=2, retries={"max_attempts": 1}),
        )
        client.head_bucket(Bucket=settings.s3_bucket_name)
        return DependencyStatus(ok=True, detail="ok")
    except Exception as exc:
        logger.warning("Storage readiness check failed: %s", exc)
        return DependencyStatus(ok=False, detail=str(exc))
