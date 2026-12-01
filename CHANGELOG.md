# Changelog

All notable changes to DocuFlow will be documented in this file.

## [0.3.0-phase2] - 2026-12-01
### Added
- SQLAlchemy models (`Organization`, `User`, `Membership`, `Invitation`, `ApiKey`, `AuditEvent`) and Alembic migration `0001_phase2_auth_orgs_rls_audit` with unprivileged `app_user` role, `FORCE ROW LEVEL SECURITY` policies, and append-only `audit_events` trigger.
- Hardened authentication (`Argon2id` password hashing, Redis-backed `httpOnly` session cookies, `X-CSRF-Token` validation, SHA-256 org API keys, and PostgreSQL `app.current_org_id` RLS context).
- Domain modules and routes for `auth`, `orgs` (settings, members, invitations), `api_keys`, and `audit`.
- Next.js frontend pages for `/login`, `/signup`, `/settings/team`, and `/audit`.
- Automated tests covering signup, login, CSRF enforcement, cross-tenant isolation, role permissions, API key revocation, and audit trail logging.

## [0.2.0-phase1] - 2026-12-01
### Added
- Initialized Git repository in `docflow/` with `.gitignore` and `.env.example`.
- Scaffolded `apps/api` (FastAPI modular monolith, structured JSON logging, `RequestContextMiddleware` with `X-Request-ID` and security headers, `/api/v1/health`, `/api/v1/ready` probing Postgres/Redis/S3, Celery `ping` task, Alembic baseline, and pytest suite).
- Scaffolded `apps/web` (Next.js 15.2.8 App Router, TypeScript, Tailwind CSS 3.4.17, ESLint 9, and live `SystemHealthPanel`).
- Added Dockerfiles (`infra/docker/api.Dockerfile`, `infra/docker/web.Dockerfile`), `infra/docker/docker-compose.yml` (`postgres`, `redis`, `minio`, `minio-init`, `api`, `worker`, `web`), and GitHub Actions CI (`.github/workflows/ci.yml`).

## [0.1.0-phase0] - 2026-12-01
### Added
- Initialized monorepo directory structure (`apps/web`, `apps/api`, `benchmarks`, `docs`, `infra`).
- Completed Phase 0 architecture (`ARCHITECTURE.md`), database schema & RLS plan (`DATABASE_SCHEMA.md`), benchmark plan (`EVALUATION.md`), risk register (`docs/RISK_REGISTER.md`), ADRs (`docs/DECISIONS.md`), and documentation skeletons.
