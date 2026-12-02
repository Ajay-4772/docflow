"""Document data retention and purge service."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.storage import StorageProvider
from app.models.document import Document
from app.models.identity import utcnow
from app.modules.audit.service import record_audit_event


def purge_expired_documents(
    db: Session,
    storage: StorageProvider,
    *,
    organization_id: uuid.UUID,
    actor_user_id: uuid.UUID | None = None,
) -> int:
    """Delete documents whose retention_expires_at has passed, including object storage."""
    now = utcnow()
    expired_docs = list(
        db.scalars(
            select(Document).where(
                Document.organization_id == organization_id,
                Document.retention_expires_at.is_not(None),
                Document.retention_expires_at <= now,
            )
        ).all()
    )
    purged_count = 0
    for doc in expired_docs:
        storage.delete_object(doc.storage_key)
        db.delete(doc)
        purged_count += 1

    if purged_count > 0:
        record_audit_event(
            db,
            event_type="document.retention_purged",
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            resource_type="organization",
            resource_id=organization_id,
            metadata={"purged_count": purged_count},
        )
    db.commit()
    return purged_count
