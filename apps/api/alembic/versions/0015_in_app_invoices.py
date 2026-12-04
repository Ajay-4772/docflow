"""Phase 19: In-app outgoing GST invoice builder tables with RLS.

Revision ID: 0015_in_app_invoices
Revises: 0014_email_ingestion
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015_in_app_invoices"
down_revision: str | Sequence[str] | None = "0014_email_ingestion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "issued_invoices",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("invoice_number", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'DRAFT'")),
        sa.Column("issue_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("seller_name", sa.Text(), nullable=False),
        sa.Column("seller_gstin", sa.String(15), nullable=True),
        sa.Column("seller_state_code", sa.String(2), nullable=True),
        sa.Column("buyer_name", sa.Text(), nullable=False),
        sa.Column("buyer_gstin", sa.String(15), nullable=True),
        sa.Column("buyer_email", sa.Text(), nullable=True),
        sa.Column("place_of_supply", sa.String(2), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default=sa.text("'INR'")),
        sa.Column(
            "subtotal_amount",
            sa.Numeric(18, 4),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("cgst_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("sgst_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("igst_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("tax_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("total_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ISSUED', 'VOID')",
            name="ck_issued_invoices_status",
        ),
        sa.UniqueConstraint(
            "organization_id", "invoice_number", name="uq_issued_invoices_org_number"
        ),
    )
    op.create_index(
        "idx_issued_invoices_org_created",
        "issued_invoices",
        ["organization_id", "created_at"],
    )

    op.create_table(
        "issued_invoice_lines",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "invoice_id",
            sa.Uuid(),
            sa.ForeignKey("issued_invoices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("line_index", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("hsn_sac", sa.String(8), nullable=True),
        sa.Column("quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("unit_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("tax_rate", sa.Numeric(7, 4), nullable=False),
        sa.Column("taxable_value", sa.Numeric(18, 4), nullable=False),
        sa.Column("tax_amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("total_amount", sa.Numeric(18, 4), nullable=False),
    )
    op.create_index(
        "idx_issued_invoice_lines_org_inv",
        "issued_invoice_lines",
        ["organization_id", "invoice_id"],
    )

    for table in ("issued_invoices", "issued_invoice_lines"):
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_user;")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation_{table} ON {table}
            USING (
                organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
            )
            WITH CHECK (
                organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
            );
            """
        )


def downgrade() -> None:
    for table in ("issued_invoice_lines", "issued_invoices"):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table};")
        op.drop_table(table)
