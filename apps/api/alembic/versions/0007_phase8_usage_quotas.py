"""Phase 8: usage_records table with PostgreSQL RLS.

Revision ID: 0007_phase8_usage_quotas
Revises: 0006_phase7_reviews_corrections
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_phase8_usage_quotas"
down_revision: str | Sequence[str] | None = "0006_phase7_reviews_corrections"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "usage_records",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_id",
            sa.Uuid(),
            sa.ForeignKey("documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("billing_month", sa.String(length=7), nullable=False),
        sa.Column("pages_processed", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "llm_cost_usd",
            sa.Numeric(precision=12, scale=6),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "idx_usage_records_org_month", "usage_records", ["organization_id", "billing_month"]
    )

    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON usage_records TO app_user;")
    op.execute("ALTER TABLE usage_records ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE usage_records FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY tenant_isolation_usage_records ON usage_records
        USING (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
        )
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation_usage_records ON usage_records;")
    op.drop_table("usage_records")
