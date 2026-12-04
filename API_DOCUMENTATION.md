# API Documentation

## Conventions
- **Base URL**: `/api/v1`
- **Authentication**:
  - Browser sessions: `httpOnly`, `SameSite=Lax` (`Secure` in non-local envs) session cookie (`vorzon_docs_session`) + `X-CSRF-Token` header on state-changing requests.
  - Programmatic access: `Authorization: Bearer df_live_<token>` (org-scoped API key, SHA-256 hashed at rest).
- **Tenancy**: All endpoints resolve `organization_id` and bind PostgreSQL RLS context (`app.current_org_id`).
- **Timestamps**: ISO-8601 UTC (`YYYY-MM-DDTHH:MM:SSZ`).
- **Monetary Values**: Serialized as decimal strings, never floating-point numbers.
- **Request Tracing & Security Headers**: Every response includes `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`.

## Implemented Endpoints

### System (Phase 1)
- `GET /api/v1/health` — Liveness probe
- `GET /api/v1/ready` — Readiness probe (PostgreSQL, Redis, S3/MinIO)

### Authentication (Phase 2)
- `POST /api/v1/auth/signup` — Register user, create organization, assign `owner` role, set session & CSRF cookies
- `POST /api/v1/auth/login` — Authenticate with Argon2id password, set session & CSRF cookies
- `POST /api/v1/auth/logout` — Revoke Redis session and clear cookies
- `GET /api/v1/auth/me` — Return active user, organization, role, and CSRF token

### Organizations, Members & Invitations (Phase 2)
- `GET /api/v1/orgs/current` — Get active organization profile and settings
- `PATCH /api/v1/orgs/current` — Update organization settings (`owner`/`admin` only)
- `GET /api/v1/orgs/members` — List organization members
- `PATCH /api/v1/orgs/members/{user_id}/role` — Update member role (`owner` required for `owner`/`admin` changes)
- `POST /api/v1/orgs/invitations` — Create 7-day invitation token (`owner`/`admin` only)
- `GET /api/v1/orgs/invitations` — List invitations (`owner`/`admin` only)
- `POST /api/v1/orgs/invitations/accept` — Accept invitation token

### API Keys & Audit Log (Phase 2)
- `POST /api/v1/api-keys` — Create SHA-256 hashed org API key (`owner`/`admin` only)
- `GET /api/v1/api-keys` — List org API keys (`owner`/`admin` only)
- `DELETE /api/v1/api-keys/{key_id}` — Revoke org API key (`owner`/`admin` only)
- `GET /api/v1/audit-events` — List append-only org audit events (`owner`/`admin` only)

### Documents & Presigned Storage (Phase 3)
- `POST /api/v1/documents/presign` — Validate filename/MIME/size, check SHA-256 duplicates, and issue 5-min presigned `PUT` URL (`owner`/`admin`/`reviewer`/`api_key`)
- `POST /api/v1/documents/{document_id}/confirm` — Verify object in S3 (`head_object`), verify magic bytes (`%PDF-`, JPEG, PNG), persist `UPLOADED` document, log `document.upload`
- `GET /api/v1/documents` — Search (`search`), filter (`status`), paginate (`limit`, `offset`) org-scoped documents
- `GET /api/v1/documents/{document_id}` — Return document metadata + 5-min signed `GET` preview URL, log `document.view`
- `POST /api/v1/documents/{document_id}/process` — Queue `UPLOADED` or `FAILED` document for preprocessing & OCR (`202 Accepted`)
- `GET /api/v1/documents/{document_id}/ocr` — Return preprocessed page renders (signed URLs) and OCR text blocks with bounding boxes
- `GET /api/v1/documents/{document_id}/extraction` — Return latest `extraction_run`, `extracted_fields` (with evidence + separate trust signals), and `line_items`
- `POST /api/v1/documents/{document_id}/validate` — Run deterministic GST & financial validation rules and route to `NEEDS_REVIEW` or `APPROVED`
- `GET /api/v1/documents/{document_id}/validation` — Return stored `validation_results` (rule ID, field, severity, pass/fail, message)

### Human-in-the-Loop Review (Phase 7)
- `POST /api/v1/documents/{document_id}/review/correct` — Save field corrections (append-only `field_corrections` history) and re-run deterministic validation (`owner`/`admin`/`reviewer`)
- `POST /api/v1/documents/{document_id}/review/decision` — Approve or reject `NEEDS_REVIEW` document, enforcing separation of duties (`owner`/`admin`/`reviewer`)
- `GET /api/v1/documents/{document_id}/review/history` — Return `reviews` and immutable `field_corrections` history

### Usage, Quotas & Kill Switch Controls (Phase 8)
- `GET /api/v1/usage/summary` — Return organization quota limits, current month pages processed, estimated spend (`INR`), concurrent jobs, and LLM kill switch state
- `PATCH /api/v1/usage/controls` — Toggle organization-level LLM processing kill switch (`llm_kill_switch`, `owner`/`admin` only)

### Exports & Dashboard (Phase 9)
- `GET /api/v1/exports/documents/{document_id}?format=json|csv|tally_xml` — Export a processed invoice in canonical JSON, formula-safe CSV, or Tally Prime XML Purchase Voucher format (audited)
- `GET /api/v1/exports/batch.csv` — Export organization invoice summary as CSV (supports optional `?status=` filter, audited)
- `GET /api/v1/documents/stats/summary` — Return document counts by status and total approved invoice value for the dashboard

### Security & Retention (Phase 10)
- `POST /api/v1/documents/retention/purge` — Purge expired documents (`retention_expires_at <= now`) from PostgreSQL and object storage (`owner`/`admin` only, audited)
