# Vorzon Docs Production Launch Checklist

## 1. Automated Verification Gates (Passed)
- [x] **Backend Lint & Static Types**: `ruff check .` (0 errors) and `mypy app` (`Success: no issues found in 58 source files`).
- [x] **Backend Test Suite**: `pytest -v` (`21 passed` covering auth/RLS, state machine, OCR, extraction, GST validation, human review, quotas/rate-limit, exports, malware/prompt-injection/retention).
- [x] **Frontend Lint, Typecheck & Build**: `npm run lint`, `tsc --noEmit`, `npm run build` (0 errors, 0 high/critical `npm audit` CVEs).
- [x] **CI/CD Pipeline**: GitHub Actions (`.github/workflows/ci.yml`) green across API, Web, Gitleaks, Trivy, and Docker image builds.
- [x] **Concurrent Load Test**: `benchmarks/scripts/load_test.py` (`200` requests @ `20` concurrency, `0` errors across health, documents, stats, and usage endpoints).

## 2. Infrastructure & Secrets Checklist (Staging / Production)
- [ ] **Google AI Studio Billing**: Upgrade Gemini API key to Pay-as-you-go billing before live customer invoice volume (free tier enforces low RPM/RPD caps).
- [ ] **Database Migrations**: Run `alembic upgrade head` against target PostgreSQL (verified on Neon through `0007_phase8_usage_quotas`).
- [ ] **Runtime Role Verification**: Confirm `DATABASE_URL` in production uses the unprivileged `app_user` role (not `neondb_owner` / superuser) so `FORCE ROW LEVEL SECURITY` is enforced at the DB layer.
- [ ] **CORS & Cookie Origins**: Verify `CORS_ORIGINS` matches exact production Vercel domain(s) and `APP_ENV=production` disables `/docs` & `/redoc`.
- [ ] **Kill Switch & Spend Caps**: Verify `GLOBAL_LLM_KILL_SWITCH=false` and per-org `llm_monthly_spend_cap_usd` / `monthly_page_quota` defaults.
- [ ] **Observability & Alerts**: Confirm Sentry DSN (`vorzon-docs-api`, `vorzondocs-web`) and Railway/Vercel deploy health alerts are active.
- [ ] **Backup & Restore Drill**: Confirm Neon PITR retention window and schedule periodic `pg_dump` / `pg_restore` verification (`docs/SECURITY_AND_RETENTION.md`).
