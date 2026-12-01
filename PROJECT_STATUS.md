# Project Status

**Current Phase**: Phase 4 — Preprocessing & OCR (`PyMuPDF`, `Pillow`, Swappable `OCRProvider` + `PaddleOCRProvider`) *(Complete)*

## Phase Checklist
- [x] **Phase 0**: Architecture, schema, risk register, benchmark plan, folder structure, doc skeletons
- [x] **Phase 1**: Monorepo, Docker Compose (`web`, `api`, `worker`, `postgres`, `redis`, `minio`), CI, health checks
- [x] **Phase 2**: Auth, organizations, roles, RLS, audit log foundation
- [x] **Phase 3**: Presigned upload, storage, document list + staging deployment runbook
- [x] **Phase 4**: Preprocessing, OCR interface, PaddleOCR implementation
- [ ] **Phase 5**: LLM extraction interface, schema, benchmark harness & decision *(Waiting on LLM API key)*
- [ ] **Phase 6**: Validation engine with GST rules
- [ ] **Phase 7**: Review UI with evidence overlays and correction history
- [ ] **Phase 8**: Celery workers, retries, idempotency, quotas, rate limits, cost tracking
- [ ] **Phase 9**: Exports (JSON, CSV, Tally XML), dashboard, usage pages
- [ ] **Phase 10**: Security hardening, malware scanning, prompt-injection tests, privacy/retention, backup/restore test
- [ ] **Phase 11**: Evaluation report, load test, production launch checklist

## Remaining Issues / Prerequisites
1. **LLM API Key (Phase 5)**: Need a configured LLM provider key (e.g., Gemini API key / OpenAI API key) with zero-retention/no-training enabled.
2. **Docker Desktop**: Start Docker Desktop on Windows to verify live `docker compose` stack and run Alembic migrations against PostgreSQL.
3. **Staging Cloud Accounts**: Neon, Upstash, Cloudflare R2, Railway/Fly.io, and Vercel tokens/projects for live staging deployment.
