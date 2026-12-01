# Database Schema & Row-Level Security (RLS) Plan

## 1. Design Standards
- **Engine**: PostgreSQL 16+
- **Primary Keys**: `UUID` (`DEFAULT gen_random_uuid()`)
- **Monetary Values**: `NUMERIC(18, 4)` (never `FLOAT` or `REAL`)
- **Quantities & Tax Rates**: `NUMERIC(18, 4)` and `NUMERIC(7, 4)`
- **Confidence Scores**: `NUMERIC(5, 4)` (`0.0000` to `1.0000`)
- **Timestamps**: `TIMESTAMPTZ NOT NULL DEFAULT now()` (stored in UTC)
- **Runtime DB Role**: Application & Celery workers connect as `app_user` (non-superuser, `NOBYPASSRLS`). Migrations run as `migration_owner`.

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    organizations ||--o{ memberships : has
    users ||--o{ memberships : belongs_to
    organizations ||--o{ invitations : sends
    organizations ||--o{ api_keys : owns
    organizations ||--o{ documents : owns
    organizations ||--o{ usage_records : tracks
    organizations ||--o{ audit_events : logs
    organizations ||--o{ exports : generates

    documents ||--o{ document_pages : has
    document_pages ||--o{ ocr_results : yields
    documents ||--o{ extraction_runs : runs
    extraction_runs ||--o{ extracted_fields : produces
    documents ||--o{ extracted_fields : has
    documents ||--o{ line_items : contains
    documents ||--o{ validation_results : checked_by
    documents ||--o{ reviews : reviewed_in
    reviews ||--o{ field_corrections : records
    extracted_fields ||--o{ field_corrections : corrected_by
```

---

## 3. Tables, Columns, Constraints & Indexes

### 3.1 Identity & Tenancy
1. **`organizations`**
   - `id` (UUID PK), `name` (TEXT NOT NULL), `slug` (TEXT UNIQUE NOT NULL), `gstin` (VARCHAR(15) NULL), `state_code` (VARCHAR(2) NULL)
   - Settings: `auto_approve_enabled` (BOOLEAN DEFAULT false), `separation_of_duties` (BOOLEAN DEFAULT true), `rounding_tolerance` (NUMERIC(10, 4) DEFAULT 1.0000), `retention_days` (INT DEFAULT 365), `monthly_page_quota` (INT DEFAULT 100), `llm_monthly_spend_cap_usd` (NUMERIC(10, 4) DEFAULT 10.0000), `llm_kill_switch` (BOOLEAN DEFAULT false)
   - `created_at`, `updated_at`
   - Indexes: `uq_organizations_slug`.

2. **`users`**
   - `id` (UUID PK), `email` (TEXT UNIQUE NOT NULL), `full_name` (TEXT NOT NULL), `password_hash` (TEXT NOT NULL — Argon2id), `is_active` (BOOLEAN DEFAULT true), `last_login_at` (TIMESTAMPTZ NULL), `created_at`, `updated_at`
   - Indexes: `uq_users_email`.

3. **`memberships`**
   - `id` (UUID PK), `organization_id` (UUID FK → `organizations.id` ON DELETE CASCADE), `user_id` (UUID FK → `users.id` ON DELETE CASCADE), `role` (TEXT CHECK IN `'owner','admin','reviewer','viewer'`), `created_at`
   - Constraints: `UNIQUE (organization_id, user_id)`
   - Indexes: `idx_memberships_org_id`, `idx_memberships_user_id`.

4. **`invitations`**
   - `id` (UUID PK), `organization_id` (UUID FK → `organizations.id` ON DELETE CASCADE), `email` (TEXT NOT NULL), `role` (TEXT CHECK IN `'admin','reviewer','viewer'`), `token_hash` (TEXT UNIQUE NOT NULL), `invited_by` (UUID FK → `users.id`), `expires_at` (TIMESTAMPTZ NOT NULL), `accepted_at` (TIMESTAMPTZ NULL), `created_at`
   - Indexes: `idx_invitations_org_email (organization_id, email)`, `uq_invitations_token_hash`.

5. **`api_keys`**
   - `id` (UUID PK), `organization_id` (UUID FK → `organizations.id` ON DELETE CASCADE), `name` (TEXT NOT NULL), `key_prefix` (VARCHAR(16) NOT NULL), `key_hash` (TEXT UNIQUE NOT NULL — SHA-256), `scopes` (TEXT[] NOT NULL), `created_by` (UUID FK → `users.id`), `last_used_at` (TIMESTAMPTZ NULL), `revoked_at` (TIMESTAMPTZ NULL), `expires_at` (TIMESTAMPTZ NULL), `created_at`
   - Indexes: `idx_api_keys_org_id`, `uq_api_keys_key_hash`.

### 3.2 Documents & Processing
6. **`documents`**
   - `id` (UUID PK), `organization_id` (UUID FK → `organizations.id` ON DELETE CASCADE), `uploaded_by` (UUID FK → `users.id` NULLABLE for API key uploads), `uploaded_via_api_key_id` (UUID FK → `api_keys.id` NULLABLE)
   - File metadata: `original_filename` (TEXT NOT NULL), `storage_key` (TEXT NOT NULL UNIQUE), `mime_type` (TEXT NOT NULL), `file_size_bytes` (BIGINT NOT NULL), `file_sha256` (CHAR(64) NOT NULL), `page_count` (INT NULL), `is_digital_pdf` (BOOLEAN NULL), `malware_scan_status` (TEXT DEFAULT `'PENDING'`)
   - Pipeline state: `status` (TEXT CHECK IN `'UPLOADED','QUEUED','PROCESSING','OCR_COMPLETED','EXTRACTION_COMPLETED','VALIDATING','NEEDS_REVIEW','APPROVED','REJECTED','FAILED'`), `error_code` (TEXT NULL), `error_message` (TEXT NULL), `duplicate_of_document_id` (UUID FK → `documents.id` NULL)
   - Canonical summary (populated after extraction/review for fast list filtering): `vendor_name` (TEXT NULL), `vendor_gstin` (VARCHAR(15) NULL), `invoice_number` (TEXT NULL), `invoice_date` (DATE NULL), `due_date` (DATE NULL), `currency` (CHAR(3) DEFAULT `'INR'`), `subtotal_amount` (NUMERIC(18, 4) NULL), `tax_amount` (NUMERIC(18, 4) NULL), `total_amount` (NUMERIC(18, 4) NULL)
   - Lifecycle: `approved_by` (UUID FK → `users.id` NULL), `approved_at` (TIMESTAMPTZ NULL), `retention_expires_at` (TIMESTAMPTZ NULL), `created_at`, `updated_at`
   - Indexes: `idx_documents_org_status (organization_id, status)`, `idx_documents_org_sha256 (organization_id, file_sha256)`, `idx_documents_org_created (organization_id, created_at DESC)`, `idx_documents_dedup (organization_id, vendor_gstin, invoice_number, invoice_date, total_amount)`.

7. **`document_pages`**
   - `id` (UUID PK), `organization_id` (UUID FK → `organizations.id` ON DELETE CASCADE), `document_id` (UUID FK → `documents.id` ON DELETE CASCADE), `page_number` (INT NOT NULL), `render_storage_key` (TEXT NOT NULL), `width_px` (INT NOT NULL), `height_px` (INT NOT NULL), `rotation_applied` (INT DEFAULT 0), `has_embedded_text` (BOOLEAN DEFAULT false), `created_at`
   - Constraints: `UNIQUE (document_id, page_number)`
   - Indexes: `idx_document_pages_org_doc (organization_id, document_id)`.

8. **`ocr_results`**
   - `id` (UUID PK), `organization_id` (UUID FK → `organizations.id` ON DELETE CASCADE), `document_id` (UUID FK → `documents.id` ON DELETE CASCADE), `document_page_id` (UUID FK → `document_pages.id` ON DELETE CASCADE), `ocr_engine` (TEXT NOT NULL), `block_index` (INT NOT NULL), `text` (TEXT NOT NULL), `bbox` (JSONB NOT NULL — `{x1, y1, x2, y2}` normalized 0..1), `confidence` (NUMERIC(5, 4) NULL), `created_at`
   - Indexes: `idx_ocr_results_org_doc (organization_id, document_id)`, `idx_ocr_results_page (document_page_id)`.

### 3.3 Extraction, Validation & Review
9. **`extraction_runs`**
   - `id` (UUID PK), `organization_id` (UUID FK → `organizations.id` ON DELETE CASCADE), `document_id` (UUID FK → `documents.id` ON DELETE CASCADE), `strategy` (TEXT NOT NULL — `'ocr_llm' | 'vision_llm' | 'hybrid'`), `provider` (TEXT NOT NULL), `model` (TEXT NOT NULL), `prompt_version` (TEXT NOT NULL), `input_tokens` (INT DEFAULT 0), `output_tokens` (INT DEFAULT 0), `cost_usd` (NUMERIC(12, 6) DEFAULT 0), `latency_ms` (INT NOT NULL), `raw_response_json` (JSONB NULL), `status` (TEXT CHECK IN `'SUCCESS','FAILED'`), `error_message` (TEXT NULL), `created_at`
   - Indexes: `idx_extraction_runs_org_doc (organization_id, document_id)`.

10. **`extracted_fields`**
    - `id` (UUID PK), `organization_id` (UUID FK → `organizations.id` ON DELETE CASCADE), `document_id` (UUID FK → `documents.id` ON DELETE CASCADE), `extraction_run_id` (UUID FK → `extraction_runs.id` ON DELETE CASCADE)
    - `field_name` (TEXT NOT NULL), `field_value` (TEXT NULL), `normalized_value` (JSONB NULL)
    - Evidence: `evidence_text` (TEXT NULL), `page_number` (INT NULL), `bbox` (JSONB NULL)
    - Four distinct trust signals (never conflated):
      - `method` (TEXT CHECK IN `'embedded_text','ocr_llm','vision_llm','hybrid','human'`)
      - `ocr_confidence` (NUMERIC(5, 4) NULL)
      - `model_confidence` (NUMERIC(5, 4) NULL)
      - `validation_status` (TEXT CHECK IN `'PENDING','PASS','WARN','FAIL'`)
      - `human_status` (TEXT CHECK IN `'UNREVIEWED','VERIFIED','CORRECTED','REJECTED'`)
    - `created_at`, `updated_at`
    - Indexes: `idx_extracted_fields_org_doc (organization_id, document_id)`, `idx_extracted_fields_doc_name (document_id, field_name)`.

11. **`line_items`**
    - `id` (UUID PK), `organization_id` (UUID FK → `organizations.id` ON DELETE CASCADE), `document_id` (UUID FK → `documents.id` ON DELETE CASCADE), `line_index` (INT NOT NULL)
    - `description` (TEXT NULL), `hsn_sac` (VARCHAR(8) NULL), `quantity` (NUMERIC(18, 4) NULL), `unit_price` (NUMERIC(18, 4) NULL), `discount_amount` (NUMERIC(18, 4) DEFAULT 0), `taxable_value` (NUMERIC(18, 4) NULL), `cgst_rate` (NUMERIC(7, 4) NULL), `cgst_amount` (NUMERIC(18, 4) NULL), `sgst_rate` (NUMERIC(7, 4) NULL), `sgst_amount` (NUMERIC(18, 4) NULL), `igst_rate` (NUMERIC(7, 4) NULL), `igst_amount` (NUMERIC(18, 4) NULL), `total_amount` (NUMERIC(18, 4) NULL)
    - Evidence: `page_number` (INT NULL), `bbox` (JSONB NULL), `ocr_confidence` (NUMERIC(5, 4) NULL), `model_confidence` (NUMERIC(5, 4) NULL)
    - `created_at`, `updated_at`
    - Indexes: `idx_line_items_org_doc (organization_id, document_id)`.

12. **`validation_results`**
    - `id` (UUID PK), `organization_id` (UUID FK → `organizations.id` ON DELETE CASCADE), `document_id` (UUID FK → `documents.id` ON DELETE CASCADE), `rule_id` (TEXT NOT NULL), `field_name` (TEXT NULL), `severity` (TEXT CHECK IN `'INFO','WARNING','ERROR'`), `passed` (BOOLEAN NOT NULL), `message` (TEXT NOT NULL), `details` (JSONB NULL), `created_at`
    - Indexes: `idx_validation_results_org_doc (organization_id, document_id)`.

13. **`reviews`**
    - `id` (UUID PK), `organization_id` (UUID FK → `organizations.id` ON DELETE CASCADE), `document_id` (UUID FK → `documents.id` ON DELETE CASCADE), `reviewer_id` (UUID FK → `users.id` NOT NULL), `decision` (TEXT CHECK IN `'APPROVED','REJECTED','CHANGES_SAVED'`), `notes` (TEXT NULL), `created_at`
    - Indexes: `idx_reviews_org_doc (organization_id, document_id)`.

14. **`field_corrections`** *(Append-Only — never overwrite history)*
    - `id` (UUID PK), `organization_id` (UUID FK → `organizations.id` ON DELETE CASCADE), `document_id` (UUID FK → `documents.id` ON DELETE CASCADE), `review_id` (UUID FK → `reviews.id` NULL), `extracted_field_id` (UUID FK → `extracted_fields.id` NULL), `field_name` (TEXT NOT NULL), `original_value` (TEXT NULL), `corrected_value` (TEXT NULL), `corrected_by` (UUID FK → `users.id` NOT NULL), `reason` (TEXT NULL), `created_at`
    - Indexes: `idx_field_corrections_org_doc (organization_id, document_id)`.

### 3.4 Exports, Quotas & Audit
15. **`exports`**
    - `id` (UUID PK), `organization_id` (UUID FK → `organizations.id` ON DELETE CASCADE), `created_by` (UUID FK → `users.id` NOT NULL), `format` (TEXT CHECK IN `'JSON','CSV','TALLY_XML'`), `document_ids` (UUID[] NOT NULL), `storage_key` (TEXT NULL), `created_at`
    - Indexes: `idx_exports_org_created (organization_id, created_at DESC)`.

16. **`usage_records`**
    - `id` (UUID PK), `organization_id` (UUID FK → `organizations.id` ON DELETE CASCADE), `document_id` (UUID FK → `documents.id` ON DELETE SET NULL), `billing_month` (CHAR(7) NOT NULL — `'YYYY-MM'`), `pages_processed` (INT NOT NULL DEFAULT 0), `llm_cost_usd` (NUMERIC(12, 6) NOT NULL DEFAULT 0), `created_at`
    - Indexes: `idx_usage_records_org_month (organization_id, billing_month)`.

17. **`audit_events`** *(Append-Only)*
    - `id` (UUID PK), `organization_id` (UUID FK → `organizations.id` ON DELETE SET NULL), `actor_user_id` (UUID FK → `users.id` ON DELETE SET NULL), `actor_api_key_id` (UUID FK → `api_keys.id` ON DELETE SET NULL), `event_type` (TEXT NOT NULL — e.g. `auth.login`, `document.upload`, `document.view`, `field.edit`, `document.approve`, `export.create`, `apikey.create`, `role.change`), `resource_type` (TEXT NULL), `resource_id` (UUID NULL), `ip_address` (INET NULL), `user_agent` (TEXT NULL), `request_id` (TEXT NULL), `metadata` (JSONB NULL), `created_at`
    - Indexes: `idx_audit_events_org_created (organization_id, created_at DESC)`, `idx_audit_events_type (event_type)`.

---

## 4. PostgreSQL Row-Level Security (RLS) Plan

### 4.1 Role Separation
- `migration_owner`: Owns schema, runs Alembic migrations.
- `app_user`: Unprivileged runtime role used by FastAPI and Celery (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`).

### 4.2 Policy Template
Applied to every tenant-scoped table (`memberships`, `invitations`, `api_keys`, `documents`, `document_pages`, `ocr_results`, `extraction_runs`, `extracted_fields`, `line_items`, `validation_results`, `reviews`, `field_corrections`, `exports`, `usage_records`, `audit_events`):

```sql
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation_documents ON documents
    USING (
        organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
    )
    WITH CHECK (
        organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
    );
```

### 4.3 Append-Only Enforcement Triggers
`audit_events` and `field_corrections` have `BEFORE UPDATE OR DELETE` triggers that raise an exception (`RAISE EXCEPTION 'Append-only table: % cannot be modified or deleted', TG_TABLE_NAME;`), ensuring tamper-evidence even against application bugs. (DPDP hard-deletion of an entire org's data runs via a dedicated privileged retention job with its own audited tombstone event.)
