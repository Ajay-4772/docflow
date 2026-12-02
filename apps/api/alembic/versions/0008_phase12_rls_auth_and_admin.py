"""Phase 12: Fix unauthenticated RLS edge cases and add super admin RLS support."""

from collections.abc import Sequence

from alembic import op

revision: str = "0008_phase12_rls_auth_and_admin"
down_revision: str | None = "0007_phase8_usage_quotas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_TABLES = (
    "invitations",
    "api_keys",
    "documents",
    "document_pages",
    "ocr_results",
    "extraction_runs",
    "extracted_fields",
    "line_items",
    "validation_results",
    "reviews",
    "field_corrections",
    "usage_records",
)


def upgrade() -> None:
    """Update RLS policies for login/audit/super-admin and add SECURITY DEFINER lookups."""
    # 1. audit_events: allow INSERT with NULL organization_id (e.g. auth.login_failed),
    #    while SELECT remains strictly scoped to app.current_org_id or super_admin.
    op.execute("DROP POLICY IF EXISTS tenant_isolation_audit_events ON audit_events;")
    op.execute(
        """
        CREATE POLICY tenant_select_audit_events ON audit_events
        FOR SELECT
        USING (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
            OR current_setting('app.is_super_admin', true) = 'true'
        );
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_insert_audit_events ON audit_events
        FOR INSERT
        WITH CHECK (
            organization_id IS NULL
            OR organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
            OR current_setting('app.is_super_admin', true) = 'true'
        );
        """
    )

    # 2. memberships: allow user to read their own memberships during login via app.current_user_id
    op.execute("DROP POLICY IF EXISTS tenant_isolation_memberships ON memberships;")
    op.execute(
        """
        CREATE POLICY tenant_select_memberships ON memberships
        FOR SELECT
        USING (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
            OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            OR current_setting('app.is_super_admin', true) = 'true'
        );
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_write_memberships ON memberships
        FOR ALL
        USING (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
            OR current_setting('app.is_super_admin', true) = 'true'
        )
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
            OR current_setting('app.is_super_admin', true) = 'true'
        );
        """
    )

    # 3. Other tenant tables: preserve strict org isolation + super_admin support
    for table in TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table};")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation_{table} ON {table}
            USING (
                organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
                OR current_setting('app.is_super_admin', true) = 'true'
            )
            WITH CHECK (
                organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
                OR current_setting('app.is_super_admin', true) = 'true'
            );
            """
        )

    # 4. SECURITY DEFINER lookups for API key & invitation token resolution prior to org context
    op.execute(
        """
        CREATE OR REPLACE FUNCTION lookup_api_key_org(p_key_hash text)
        RETURNS uuid
        LANGUAGE sql
        SECURITY DEFINER
        STABLE
        AS $$
            SELECT organization_id FROM api_keys WHERE key_hash = p_key_hash LIMIT 1;
        $$;

        CREATE OR REPLACE FUNCTION lookup_invitation_org(p_token_hash text)
        RETURNS uuid
        LANGUAGE sql
        SECURITY DEFINER
        STABLE
        AS $$
            SELECT organization_id FROM invitations WHERE token_hash = p_token_hash LIMIT 1;
        $$;

        GRANT EXECUTE ON FUNCTION lookup_api_key_org(text) TO app_user;
        GRANT EXECUTE ON FUNCTION lookup_invitation_org(text) TO app_user;
        """
    )


def downgrade() -> None:
    """Restore Phase 2-8 RLS policies."""
    op.execute("DROP FUNCTION IF EXISTS lookup_invitation_org(text);")
    op.execute("DROP FUNCTION IF EXISTS lookup_api_key_org(text);")

    for table in TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table};")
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

    op.execute("DROP POLICY IF EXISTS tenant_write_memberships ON memberships;")
    op.execute("DROP POLICY IF EXISTS tenant_select_memberships ON memberships;")
    op.execute(
        """
        CREATE POLICY tenant_isolation_memberships ON memberships
        USING (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
        )
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
        );
        """
    )

    op.execute("DROP POLICY IF EXISTS tenant_insert_audit_events ON audit_events;")
    op.execute("DROP POLICY IF EXISTS tenant_select_audit_events ON audit_events;")
    op.execute(
        """
        CREATE POLICY tenant_isolation_audit_events ON audit_events
        USING (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
        )
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
        );
        """
    )
