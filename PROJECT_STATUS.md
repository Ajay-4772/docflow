# Project Status

**Current Phase**: Phase 5 — LLM Extraction Interface, Schema, Benchmark Harness & Decision *(Complete)*

## Phase Checklist
- [x] **Phase 0**: Architecture, schema, risk register, benchmark plan, folder structure, doc skeletons
- [x] **Phase 1**: Monorepo, Docker Compose (`web`, `api`, `worker`, `postgres`, `redis`, `minio`), CI, health checks
- [x] **Phase 2**: Auth, organizations, roles, RLS, audit log foundation
- [x] **Phase 3**: Presigned upload, storage, document list + **Live Staging Deployed (Vercel + Railway + Neon + Upstash + R2 + Sentry)**
- [x] **Phase 4**: Preprocessing, OCR interface, PaddleOCR implementation
- [x] **Phase 5**: LLM extraction interface, schema, benchmark harness & decision (`hybrid` selected via `ADR-005`)
- [ ] **Phase 6**: Validation engine with GST rules
- [ ] **Phase 7**: Review UI with evidence overlays and correction history
- [ ] **Phase 8**: Celery workers, retries, idempotency, quotas, rate limits, cost tracking
- [ ] **Phase 9**: Exports (JSON, CSV, Tally XML), dashboard, usage pages
- [ ] **Phase 10**: Security hardening, malware scanning, prompt-injection tests, privacy/retention, backup/restore test
- [ ] **Phase 11**: Evaluation report, load test, production launch checklist

## Remaining Issues / Prerequisites
1. **Docker Desktop**: Start Docker Desktop on Windows if local `docker compose` testing is needed.
2. **Gemini Paid Billing**: Upgrade Google AI Studio project to Pay-as-you-go billing before processing real customer invoices (to guarantee no-training / zero-retention).
3. **Full Benchmark**: Run the full 35+ invoice benchmark (including scanned/rotated/prompt-injection sets) in Phase 11 for the final `EVALUATION.md` report.
