# Deployment Guide â€” Staging & Production

## 1. Target Topology
- **Frontend (`apps/web`)**: **Vercel** (Next.js App Router ONLY; no FastAPI, Celery, or OCR on Vercel).
- **API (`apps/api`)**: **Railway** (or Fly.io `bom`), running [api.Dockerfile](file:///c:/Users/ajaya/Desktop/vorzon-docs/infra/docker/api.Dockerfile) with [migrate_and_start.sh](file:///c:/Users/ajaya/Desktop/vorzon-docs/infra/scripts/migrate_and_start.sh).
- **Worker (`apps/api` Celery)**: Separate container on Railway using the same `api.Dockerfile` with command `celery -A app.workers.celery_app:celery_app worker --loglevel=info --concurrency=2`.
- **Database**: **Neon** (Managed PostgreSQL 16 with automated backups).
- **Queue / Cache**: **Upstash** (Managed Redis).
- **Object Storage**: **Cloudflare R2** (or AWS S3) private bucket.

## 2. Thin-Slice Staging Deployment Runbook (Phase 3)
1. **Provision Managed Data & Storage**:
   - Create a **Neon** PostgreSQL database and copy its `DATABASE_URL` (`postgresql+psycopg://...`).
   - Create an **Upstash** Redis instance and copy its `REDIS_URL` (`rediss://...`).
   - Create a private **Cloudflare R2** bucket (`vorzon-docs-staging-private`) with **no public access**, generate an S3 API token, and configure bucket CORS to allow `PUT` and `GET` from `https://<your-vercel-staging-domain>`.
2. **Deploy API Container (Railway)**:
   - Connect the GitHub repository (`Ajay-4772/vorzon-docs`), set Dockerfile path to `infra/docker/api.Dockerfile`, and set start command to `sh infra/scripts/migrate_and_start.sh` (runs `alembic upgrade head` automatically before starting Uvicorn).
   - Set environment variables in Railway's secret manager: `APP_ENV=staging`, `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `S3_ENDPOINT_URL`, `S3_PUBLIC_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_BUCKET_NAME`, `S3_USE_SSL=true`, `CORS_ORIGINS=https://<your-vercel-staging-domain>`.
   - Verify `https://<your-railway-api>/api/v1/ready` returns `200 OK` (`postgres`, `redis`, `storage` all `ok: true`).
3. **Deploy Frontend (Vercel)**:
   - Import `Ajay-4772/vorzon-docs` in Vercel with Root Directory set to `apps/web`.
   - Set `NEXT_PUBLIC_API_URL=https://<your-railway-api>`, `NEXT_PUBLIC_SENTRY_DSN=<your-vorzondocs-web-dsn>`, and `SENTRY_AUTH_TOKEN=<your-sentry-auth-token>` (for source map uploads).
   - Verify thin slice end-to-end: `/signup` -> `/documents/upload` -> direct PUT to R2 -> `/documents` -> `/documents/[id]`.
