"""FastAPI application entrypoint for Vorzon Docs."""

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.health import check_database_ready, check_redis_ready, check_storage_ready
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.observability import init_sentry
from app.modules.admin.router import router as admin_router
from app.modules.api_keys.router import router as api_keys_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.documents.router import router as documents_router
from app.modules.exports.router import router as exports_router
from app.modules.invoices.router import router as invoices_router
from app.modules.orgs.router import router as orgs_router
from app.modules.quota.router import router as quota_router
from app.modules.reviews.router import router as reviews_router


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = get_settings()
    configure_logging(settings.log_level)
    init_sentry()

    app = FastAPI(
        title="Vorzon Docs API",
        version="0.1.0",
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url="/redoc" if settings.app_env != "production" else None,
    )

    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Request-ID"],
    )

    @app.get("/api/v1/health", tags=["system"])
    def health() -> dict[str, str]:
        """Liveness probe."""
        return {"status": "ok", "service": settings.app_name, "env": settings.app_env}

    @app.get("/api/v1/ready", tags=["system"])
    def ready() -> JSONResponse:
        """Readiness probe verifying Postgres, Redis, and S3/MinIO."""
        db_status = check_database_ready()
        redis_status = check_redis_ready()
        storage_status = check_storage_ready()

        all_ok = db_status.ok and redis_status.ok and storage_status.ok
        code = status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE
        return JSONResponse(
            status_code=code,
            content={
                "status": "ready" if all_ok else "degraded",
                "checks": {
                    "postgres": {"ok": db_status.ok, "detail": db_status.detail},
                    "redis": {"ok": redis_status.ok, "detail": redis_status.detail},
                    "storage": {"ok": storage_status.ok, "detail": storage_status.detail},
                },
            },
        )

    app.include_router(admin_router)
    app.include_router(auth_router)
    app.include_router(orgs_router)
    app.include_router(api_keys_router)
    app.include_router(audit_router)
    app.include_router(documents_router)
    app.include_router(exports_router)
    app.include_router(invoices_router)
    app.include_router(reviews_router)
    app.include_router(quota_router)

    return app


app = create_app()
