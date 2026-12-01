# Project Status

**Current Phase**: Phase 3 — Presigned Upload, Storage, Document List & Staging Prep *(Code & Unit/Integration Tests Complete; Live Staging Provisioning & Docker Runtime Verification Pending)*

## Verification Summary (Phase 3)
| Check | Result | Notes |
|---|---|---|
| **API Lint (`ruff check .`)** | Passed (0 errors) | Checked `apps/api` |
| **API Typecheck (`mypy app`)** | Passed (0 issues in 31 files) | Strict mode enabled |
| **API Tests (`pytest -v`)** | Passed (8/8) | Includes state machine, magic-byte rejection, presign/confirm, search/list, and cross-tenant isolation |
| **GitHub CI** | Fixed Gitleaks step (`1a93749`) | `API`, `Web`, and `Docker Build` passed; `gitleaks` updated to CLI container |
| **Staging Deployment** | **Runbook Ready** | See [DEPLOYMENT.md](./DEPLOYMENT.md); requires user's Vercel, Railway, Neon, Upstash, and R2 accounts/tokens |

## Phase Checklist
- [x] **Phase 0**: Architecture, schema, risk register, benchmark plan, folder structure, doc skeletons
- [x] **Phase 1**: Monorepo, Docker Compose (`web`, `api`, `worker`, `postgres`, `redis`, `minio`), CI, health checks
- [x] **Phase 2**: Auth, organizations, roles, RLS, audit log foundation
- [x] **Phase 3**: Presigned upload, storage, document list + staging deployment runbook *(Live staging deploy & Docker Compose boot pending external credentials / Docker Desktop)*
- [ ] **Phase 4**: Preprocessing, OCR interface, PaddleOCR implementation
- [ ] **Phase 5**: LLM extraction interface, schema, benchmark harness & decision
- [ ] **Phase 6**: Validation engine with GST rules
- [ ] **Phase 7**: Review UI with evidence overlays and correction history
- [ ] **Phase 8**: Celery workers, retries, idempotency, quotas, rate limits, cost tracking
- [ ] **Phase 9**: Exports (JSON, CSV, Tally XML), dashboard, usage pages
- [ ] **Phase 10**: Security hardening, malware scanning, prompt-injection tests, privacy/retention, backup/restore test
- [ ] **Phase 11**: Evaluation report, load test, production launch checklist

## Remaining Issues
1. **Docker Desktop Daemon**: Start Docker Desktop on Windows to verify live `docker compose` stack and run `alembic upgrade head` against PostgreSQL.
2. **Staging Cloud Accounts**: Connect Vercel, Railway, Neon, Upstash, and Cloudflare R2 using [DEPLOYMENT.md](./DEPLOYMENT.md) to complete the live staging thin-slice verification.
