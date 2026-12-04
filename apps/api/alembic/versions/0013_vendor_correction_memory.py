"""Phase 17: Vendor correction memory for self-learning extraction defaults with RLS.

Revision ID: 0013_vendor_correction_memory
Revises: 0012_document_tags_archive
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013_vendor_correction_memory"
down_revision: str | Sequence[str] | None = "0012_document_tags_archive"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "vendor_memories",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("vendor_key", sa.Text(), nullable=False),
        sa.Column("vendor_label", sa.Text(), nullable=False),
        sa.Column("field_name", sa.Text(), nullable=False),
        sa.Column("learned_value", sa.Text(), nullable=False),
        sa.Column("hit_count", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("applied_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "last_learned_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "organization_id",
            "vendor_key",
            "field_name",
            name="uq_vendor_memories_org_key_field",
        ),
    )
    op.create_index(
        "idx_vendor_memories_org_key",
        "vendor_memories",
        ["organization_id", "vendor_key"],
    )

    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON vendor_memories TO app_user;")
    op.execute("ALTER TABLE vendor_memories ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE vendor_memories FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY tenant_isolation_vendor_memories ON vendor_memories
        USING (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
        )
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation_vendor_memories ON vendor_memories;")
    op.drop_table("vendor_memories")
