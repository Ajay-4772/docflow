"""Celery application and document processing worker tasks."""

import uuid

from celery import Celery

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging import configure_logging
from app.core.observability import init_sentry
from app.core.storage import get_storage_provider
from app.modules.ocr.pipeline import run_ocr_pipeline
from app.modules.ocr.provider import get_ocr_provider

settings = get_settings()
configure_logging(settings.log_level)
init_sentry()

celery_app = Celery(
    "docflow_worker",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=50,
)


@celery_app.task(name="docflow.health.ping")  # type: ignore[misc]
def ping() -> str:
    """Health-check task for worker liveness verification."""
    return "pong"


@celery_app.task(
    name="docflow.documents.process",
    bind=True,
    max_retries=2,
    default_retry_delay=10,
)  # type: ignore[misc]
def process_document_task(self: object, document_id: str, organization_id: str) -> dict[str, str]:
    """Run preprocessing and OCR for an uploaded document."""
    with SessionLocal() as db:
        doc = run_ocr_pipeline(
            db,
            get_storage_provider(),
            get_ocr_provider(),
            document_id=uuid.UUID(document_id),
            organization_id=uuid.UUID(organization_id),
        )
        return {"document_id": str(doc.id), "status": doc.status}
