# Changelog

All notable changes to Vorzon Docs will be documented in this file.

## [1.0.0-phase11] - 2026-12-02
### Added
- Concurrent ASGI load-test harness (`benchmarks/scripts/load_test.py`) with 0-error benchmarks across health, document list, stats, and usage endpoints.
- Updated `EVALUATION.md` with observed load-test latency/throughput metrics and System Design & Production Readiness Matrix.
- Added `LAUNCH_CHECKLIST.md` and marked Phases 0â€“11 complete in `PROJECT_STATUS.md`.

## [0.11.0-phase10] - 2026-12-02
### Added
- Malware & active-PDF-payload scanner (`app/core/malware.py`) wired into `confirm_upload` (blocks EICAR and `/JavaScript`, `/JS`, `/Launch`, `/EmbeddedFile` payloads, deletes unsafe objects, records `document.malware_blocked`).
- Prompt-injection delimiter breakout sanitization in `app/modules/extraction/prompts.py`.
- Document retention policy (`DEFAULT_RETENTION_DAYS=365`, `retention_expires_at`) and purge service/endpoint (`POST /api/v1/documents/retention/purge`).
- Security, retention, and backup/restore documentation (`docs/SECURITY_AND_RETENTION.md`) and Phase 10 test suite (`tests/test_phase10_security_retention.py`).

## [0.10.0-phase9] - 2026-12-02
### Added
- Export module (`app/modules/exports/`) supporting canonical JSON, formula-safe CSV, Tally Prime XML Purchase Vouchers, and batch CSV (`GET /api/v1/exports/documents/{id}`, `GET /api/v1/exports/batch.csv`), with audit logging (`document.exported`, `document.batch_exported`).
- Dashboard stats endpoint (`GET /api/v1/documents/stats/summary`).
- Next.js Operations Dashboard (`/dashboard`), Usage & Quotas control page (`/settings/usage`), and JSON/CSV/Tally XML download buttons on `/documents/[id]`.

## [0.9.0-phase8] - 2026-12-02
### Added
- `UsageRecord` model and Alembic migration `0007_phase8_usage_quotas` with `FORCE ROW LEVEL SECURITY` (applied to Neon staging).
- Quota, concurrency, LLM spend cap, and per-org/global kill switch enforcement (`app/modules/quota/`), plus `GET /api/v1/usage/summary` and `PATCH /api/v1/usage/controls`.
- Redis fixed-window rate limiter (`app/core/rate_limit.py`) applied to signup, login, presign, and process endpoints.
- Celery exponential-backoff jitter retries and idempotent `record_document_usage` in `app/workers/celery_app.py`.

## [0.8.0-phase7] - 2026-12-02
### Added
- `Review` and append-only `FieldCorrection` models and Alembic migration `0006_phase7_reviews_corrections` with `FORCE ROW LEVEL SECURITY` and immutability trigger (`trg_field_corrections_immutable`), applied to Neon staging.
- Review module (`POST /review/correct`, `POST /review/decision`, `GET /review/history`) enforcing separation of duties and re-running deterministic validation on edits.
- Next.js split-screen Review UI (`/documents/[id]/review`) with bounding-box evidence overlays, validation alerts, four separate trust badges, inline editing, approve/reject, and correction history.

## [0.7.0-phase6] - 2026-12-02
### Added
- `ValidationResult` model and Alembic migration `0005_phase6_validation` with `FORCE ROW LEVEL SECURITY` (applied to Neon staging).
- Pure Python deterministic GST & financial validation engine (`gst.py`, `engine.py`) using `Decimal` only: required fields, date sequence/future checks, line-item & total reconciliation, GSTIN regex + Mod-36 checksum, state code vs. place of supply, CGST+SGST vs. IGST exclusivity, rate plausibility, HSN/SAC format, file-hash & business-key duplicates, and separate OCR/model confidence thresholds.
- Validation pipeline wired into Celery worker + `POST /api/v1/documents/{id}/validate` and `GET /api/v1/documents/{id}/validation`.

## [0.6.0-phase5] - 2026-12-02
### Added
- `ExtractionRun`, `ExtractedField`, and `LineItem` models and Alembic migration `0004_phase5_extraction` with `FORCE ROW LEVEL SECURITY` (applied to Neon staging).
- Fixed Pydantic `InvoiceExtractionSchema`, prompt-injection-hardened prompts (`<UNTRUSTED_INVOICE_DATA>`), provider-agnostic `ExtractionProvider`, and `GeminiExtractionProvider` (`google-genai==1.5.0`) with transient `503`/`429` retry.
- Evidence bounding-box matcher, extraction pipeline, Celery worker chaining, and `GET /api/v1/documents/{id}/extraction`.
- Benchmark harness (`benchmarks/scripts/generate_fixtures.py` & `run_benchmark.py`) and pilot live evaluation (`hybrid` selected in `ADR-005`).

## [0.5.0-phase4] - 2026-12-01
### Added
- `DocumentPage` and `OcrResult` models and Alembic migration `0003_phase4_pages_ocr` with `FORCE ROW LEVEL SECURITY`.
- Preprocessing pipeline (`PyMuPDF` digital PDF text detection & page rendering; `Pillow` EXIF orientation & dimension capping).
- Swappable `OCRProvider` protocol, `EmbeddedTextOCRProvider`, and `PaddleOCRProvider` + dedicated `infra/docker/worker.Dockerfile`.
- Celery `vorzon_docs.documents.process` task, `POST /api/v1/documents/{id}/process`, and `GET /api/v1/documents/{id}/ocr`.

## [0.4.0-phase3] - 2026-12-01
### Added
- `Document` model and Alembic migration `0002_phase3_documents` with `FORCE ROW LEVEL SECURITY` policy.
- `StorageProvider` / `S3StorageProvider` (`boto3` presigned `PUT`/`GET`, `head_object`, range-read `get_header_bytes`).
- Upload validation (`sanitize_filename`, extension/MIME matching, magic-byte verification for PDF/JPEG/PNG, duplicate SHA-256 detection) and `DocumentStatus` state machine.
- Document API endpoints (`/api/v1/documents/presign`, `/{id}/confirm`, list with search/filter/pagination, and detail with signed preview URL).
- Next.js frontend pages: `/documents`, `/documents/upload` (browser SHA-256 + direct S3 `PUT`), and `/documents/[id]`.
- Staging startup script (`infra/scripts/migrate_and_start.sh`) and staging runbook in `DEPLOYMENT.md`.
- Fixed GitHub Actions Gitleaks step to use the open-source Gitleaks CLI container.

## [0.3.0-phase2] - 2026-12-01
### Added
- SQLAlchemy models (`Organization`, `User`, `Membership`, `Invitation`, `ApiKey`, `AuditEvent`) and Alembic migration `0001_phase2_auth_orgs_rls_audit` with unprivileged `app_user` role, `FORCE ROW LEVEL SECURITY` policies, and append-only `audit_events` trigger.
- Hardened authentication (`Argon2id`, Redis-backed `httpOnly` sessions, `X-CSRF-Token`, SHA-256 org API keys, and PostgreSQL RLS context).
- Next.js frontend pages for `/login`, `/signup`, `/settings/team`, and `/audit`.

## [0.2.0-phase1] - 2026-12-01
### Added
- Initialized Git repository, monorepo, FastAPI health/readiness probes, Celery worker, Next.js frontend, Docker Compose stack, and GitHub Actions CI.

## [0.1.0-phase0] - 2026-12-01
### Added
- Completed Phase 0 architecture, database schema & RLS plan, benchmark plan, risk register, ADRs, and doc skeletons.
