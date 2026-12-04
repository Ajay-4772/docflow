"""Celery application and document processing worker tasks."""

import uuid
from decimal import Decimal

from celery import Celery
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging import configure_logging
from app.core.observability import init_sentry
from app.core.storage import get_storage_provider
from app.models.extraction import ExtractionRun
from app.modules.extraction.pipeline import run_extraction_pipeline
from app.modules.extraction.provider import ExtractionStrategy, get_extraction_provider
from app.modules.ocr.pipeline import run_ocr_pipeline
from app.modules.ocr.provider import get_ocr_provider
from app.modules.quota.service import record_document_usage
from app.modules.validation.pipeline import run_validation_pipeline

settings = get_settings()
configure_logging(settings.log_level)
init_sentry()

celery_app = Celery(
    "vorzon_docs_worker",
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


@celery_app.task(name="vorzon_docs.health.ping")  # type: ignore[misc]
def ping() -> str:
    """Health-check task for worker liveness verification."""
    return "pong"


@celery_app.task(
    name="vorzon_docs.documents.process",
    bind=True,
    autoretry_for=(OSError, ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=60,
    retry_jitter=True,
    max_retries=3,
)  # type: ignore[misc]
def process_document_task(self: object, document_id: str, organization_id: str) -> dict[str, str]:
    """Run preprocessing, OCR, LLM extraction, validation, and usage recording."""
    storage = get_storage_provider()
    doc_uuid = uuid.UUID(document_id)
    org_uuid = uuid.UUID(organization_id)
    with SessionLocal() as db:
        doc = run_ocr_pipeline(
            db,
            storage,
            get_ocr_provider(),
            document_id=doc_uuid,
            organization_id=org_uuid,
        )
        if doc.status == "OCR_COMPLETED" and settings.gemini_api_key:
            doc = run_extraction_pipeline(
                db,
                storage,
                get_extraction_provider(),
                document_id=doc_uuid,
                organization_id=org_uuid,
                strategy=ExtractionStrategy(settings.extraction_strategy),
            )
        if doc.status == "EXTRACTION_COMPLETED":
            doc = run_validation_pipeline(
                db,
                document_id=doc_uuid,
                organization_id=org_uuid,
            )

        latest_run = db.scalar(
            select(ExtractionRun)
            .where(ExtractionRun.document_id == doc.id)
            .order_by(ExtractionRun.created_at.desc())
            .limit(1)
        )
        record_document_usage(
            db,
            organization_id=org_uuid,
            document_id=doc.id,
            pages_processed=doc.page_count or 0,
            llm_cost_usd=latest_run.cost_usd if latest_run else Decimal("0"),
        )
        return {"document_id": str(doc.id), "status": doc.status}
