"""Phase 18: Organization email-to-inbox ingestion token and toggle.

Revision ID: 0014_email_ingestion
Revises: 0013_vendor_correction_memory
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014_email_ingestion"
down_revision: str | Sequence[str] | None = "0013_vendor_correction_memory"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column("ingestion_token", sa.String(64), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column(
            "ingestion_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.create_unique_constraint(
        "uq_organizations_ingestion_token",
        "organizations",
        ["ingestion_token"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_organizations_ingestion_token", "organizations", type_="unique")
    op.drop_column("organizations", "ingestion_enabled")
    op.drop_column("organizations", "ingestion_token")
