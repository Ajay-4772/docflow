# Security & Compliance Architecture

> **Status**: Skeleton (Phase 0). Controls will be implemented incrementally across Phases 2–10.

## Core Security Controls
- **Zero-Trust Multi-Tenancy**: Application-level `organization_id` scoping + PostgreSQL `FORCE ROW LEVEL SECURITY` using `app_user` (unprivileged role).
- **Private Storage**: All invoice files reside in a private S3-compatible bucket. Uploads use short-lived presigned `PUT` URLs; views use short-lived presigned `GET` URLs.
- **Malware Scanning**: Uploaded objects are scanned (ClamAV) before entering OCR/LLM pipelines.
- **Prompt-Injection Defense**: Extracted text is treated strictly as untrusted data inside delimited, role-separated prompts; deterministic Python validation enforces schema and business rules.
- **Append-Only Audit Trail**: `audit_events` and `field_corrections` prohibit `UPDATE` and `DELETE` at both the application and PostgreSQL trigger layers.
- **LLM Data Privacy**: Configured providers must have zero-data-retention / no-training agreements enabled. Documents are never routed to unconfigured providers.

## DPDP Act 2023 Readiness
- Configurable per-org data retention policies and hard-delete workflows (cascading across S3 objects, OCR blocks, extracted fields, and logs while preserving anonymized audit integrity).
- Privacy Policy and Terms of Service page templates included in `apps/web`.

> **Note**: Vorzon Docs does **not** claim SOC 2, ISO 27001, or similar third-party certifications.
