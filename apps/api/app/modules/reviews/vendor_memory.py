"""Self-learning vendor correction memory helpers."""

import uuid

from fastapi import HTTPException, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.review import VendorMemory
from app.modules.audit.service import record_audit_event
from app.modules.auth.deps import ActorContext

LEARNABLE_VENDOR_FIELDS = frozenset(
    {
        "vendor_name",
        "vendor_gstin",
        "place_of_supply",
        "currency",
        "buyer_name",
        "buyer_gstin",
    }
)


def build_vendor_keys(vendor_gstin: str | None, vendor_name: str | None) -> list[str]:
    """Return ordered lookup keys (GSTIN preferred, normalized name fallback)."""
    keys: list[str] = []
    if vendor_gstin and vendor_gstin.strip():
        keys.append(f"gstin:{vendor_gstin.strip().upper()[:15]}")
    if vendor_name and vendor_name.strip():
        norm_name = " ".join(vendor_name.strip().lower().split())
        if norm_name:
            keys.append(f"name:{norm_name[:120]}")
    return keys


def build_vendor_label(vendor_gstin: str | None, vendor_name: str | None) -> str:
    """Human-readable label for a vendor memory entry."""
    name = vendor_name.strip() if vendor_name else ""
    gstin = vendor_gstin.strip().upper()[:15] if vendor_gstin else ""
    if name and gstin:
        return f"{name} ({gstin})"
    return name or gstin or "Unknown Vendor"


def learn_vendor_corrections(
    db: Session,
    *,
    organization_id: uuid.UUID,
    user_id: uuid.UUID | None,
    vendor_gstin: str | None,
    vendor_name: str | None,
    corrections: list[tuple[str, str | None]],
) -> list[str]:
    """Persist learned vendor field defaults from human reviewer corrections."""
    keys = build_vendor_keys(vendor_gstin, vendor_name)
    if not keys:
        return []
    primary_key = keys[0]
    label = build_vendor_label(vendor_gstin, vendor_name)
    learned_fields: list[str] = []

    for field_name, val in corrections:
        if field_name not in LEARNABLE_VENDOR_FIELDS:
            continue
        cleaned = val.strip() if val else ""
        if not cleaned:
            continue

        existing = db.scalar(
            select(VendorMemory).where(
                VendorMemory.organization_id == organization_id,
                VendorMemory.vendor_key == primary_key,
                VendorMemory.field_name == field_name,
            )
        )
        if existing is None:
            db.add(
                VendorMemory(
                    id=uuid.uuid4(),
                    organization_id=organization_id,
                    vendor_key=primary_key,
                    vendor_label=label,
                    field_name=field_name,
                    learned_value=cleaned,
                    hit_count=1,
                    applied_count=0,
                    last_learned_by=user_id,
                )
            )
        else:
            existing.vendor_label = label
            existing.learned_value = cleaned
            existing.hit_count += 1
            existing.last_learned_by = user_id
        learned_fields.append(field_name)

    return learned_fields


def load_vendor_memory_map(
    db: Session,
    *,
    organization_id: uuid.UUID,
    vendor_gstin: str | None,
    vendor_name: str | None,
) -> dict[str, VendorMemory]:
    """Load learned vendor defaults for a vendor, preferring GSTIN key over name key."""
    keys = build_vendor_keys(vendor_gstin, vendor_name)
    if not keys:
        return {}
    rows = list(
        db.scalars(
            select(VendorMemory).where(
                VendorMemory.organization_id == organization_id,
                VendorMemory.vendor_key.in_(keys),
            )
        ).all()
    )
    by_key_and_field = {(r.vendor_key, r.field_name): r for r in rows}
    resolved: dict[str, VendorMemory] = {}
    for key in reversed(keys):
        for (k, field_name), mem in by_key_and_field.items():
            if k == key:
                resolved[field_name] = mem
    return resolved


def list_vendor_memories(db: Session, *, organization_id: uuid.UUID) -> list[VendorMemory]:
    """List all learned vendor rules for an organization."""
    return list(
        db.scalars(
            select(VendorMemory)
            .where(VendorMemory.organization_id == organization_id)
            .order_by(desc(VendorMemory.updated_at))
        ).all()
    )


def delete_vendor_memory(
    db: Session,
    *,
    memory_id: uuid.UUID,
    actor: ActorContext,
    request: Request | None = None,
) -> None:
    """Delete a learned vendor rule and record an audit event."""
    mem = db.scalar(
        select(VendorMemory).where(
            VendorMemory.id == memory_id,
            VendorMemory.organization_id == actor.organization_id,
        )
    )
    if mem is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Vendor memory rule not found"
        )
    record_audit_event(
        db,
        event_type="vendor_memory.delete",
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        resource_type="vendor_memory",
        resource_id=mem.id,
        request=request,
        metadata={"vendor_key": mem.vendor_key, "field_name": mem.field_name},
    )
    db.delete(mem)
    db.commit()
