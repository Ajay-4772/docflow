"""Decouple organization_id and actor_api_key_id FKs on immutable audit_events.

Revision ID: 0010_decouple_audit_fks
Revises: 0009_password_reset_and_audit_fk
Create Date: 2026-12-03
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010_decouple_audit_fks"
down_revision: str | None = "0009_password_reset_and_audit_fk"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE audit_events
        DROP CONSTRAINT IF EXISTS audit_events_organization_id_fkey;
        """
    )
    op.execute(
        """
        ALTER TABLE audit_events
        DROP CONSTRAINT IF EXISTS audit_events_actor_api_key_id_fkey;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE audit_events
        ADD CONSTRAINT audit_events_organization_id_fkey
        FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE SET NULL;
        """
    )
    op.execute(
        """
        ALTER TABLE audit_events
        ADD CONSTRAINT audit_events_actor_api_key_id_fkey
        FOREIGN KEY (actor_api_key_id) REFERENCES api_keys(id) ON DELETE SET NULL;
        """
    )
