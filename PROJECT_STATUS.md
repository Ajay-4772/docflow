# Project Status

**Current Phase**: Phase 11 — Evaluation Report, Load Test & Production Launch Checklist *(Complete — All Phases 0–11 Finished)*

## Phase Checklist
- [x] **Phase 0**: Architecture, schema, risk register, benchmark plan, folder structure, doc skeletons
- [x] **Phase 1**: Monorepo, Docker Compose (`web`, `api`, `worker`, `postgres`, `redis`, `minio`), CI, health checks
- [x] **Phase 2**: Auth, organizations, roles, RLS, audit log foundation
- [x] **Phase 3**: Presigned upload, storage, document list + **Live Staging Deployed (Vercel + Railway + Neon + Upstash + R2 + Sentry)**
- [x] **Phase 4**: Preprocessing, OCR interface, PaddleOCR implementation
- [x] **Phase 5**: LLM extraction interface, schema, benchmark harness & decision (`hybrid` selected via `ADR-005`)
- [x] **Phase 6**: Validation engine with GST rules
- [x] **Phase 7**: Review UI with evidence overlays and correction history
- [x] **Phase 8**: Celery workers, retries, idempotency, quotas, rate limits, cost tracking
- [x] **Phase 9**: Exports (JSON, CSV, Tally XML), dashboard, usage pages
- [x] **Phase 10**: Security hardening, malware scanning, prompt-injection tests, privacy/retention, backup/restore test
- [x] **Phase 11**: Evaluation report, load test, production launch checklist

## Remaining Issues / Prerequisites
1. **Docker Desktop**: Start Docker Desktop on Windows if local `docker compose` testing is needed.
2. **Gemini Paid Billing**: Upgrade Google AI Studio project to Pay-as-you-go billing before processing real customer invoices.
3. **Production Cutover**: Follow `LAUNCH_CHECKLIST.md` (switch runtime `DATABASE_URL` to `app_user` and verify production `CORS_ORIGINS`).
