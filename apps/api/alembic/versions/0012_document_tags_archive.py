"""Phase 16: Document tags and searchable archive indexes with RLS.

Revision ID: 0012_document_tags_archive
Revises: 0011_comments_and_approval_steps
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_document_tags_archive"
down_revision: str | Sequence[str] | None = "0011_comments_and_approval_steps"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "document_tags",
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
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tag", sa.String(40), nullable=False),
        sa.Column(
            "created_by",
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
        sa.UniqueConstraint("document_id", "tag", name="uq_document_tags_doc_tag"),
    )
    op.create_index("idx_document_tags_org_tag", "document_tags", ["organization_id", "tag"])

    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON document_tags TO app_user;")
    op.execute("ALTER TABLE document_tags ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE document_tags FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY tenant_isolation_document_tags ON document_tags
        USING (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
        )
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation_document_tags ON document_tags;")
    op.drop_table("document_tags")
