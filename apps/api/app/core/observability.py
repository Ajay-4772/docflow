"""Sentry error monitoring, tracing, and structured log correlation."""

import sentry_sdk

from app.core.config import get_settings


def init_sentry() -> None:
    """Initialize Sentry SDK when SENTRY_DSN is configured."""
    settings = get_settings()
    if not settings.sentry_dsn:
        return

    traces_rate = 1.0 if settings.app_env == "local" else 0.1
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        # Avoid sending customer PII from Indian GST invoices by default
        data_collection={"user_info": False},
        traces_sample_rate=traces_rate,
    )
