# Deployment Guide

> **Status**: Skeleton (Phase 0). Thin-slice staging deployment will occur in Phase 3.

## Target Production Topology
- **Frontend (`apps/web`)**: Vercel (Frontend ONLY; no FastAPI, Celery, or OCR on Vercel).
- **API (`apps/api`)**: Container host (Railway or Render — see `ARCHITECTURE.md` comparison).
- **Worker (`apps/api` Celery worker)**: Separate container on the same container host, scaled independently.
- **Database**: Managed PostgreSQL (Neon / Supabase / RDS) with automated backups.
- **Queue / Cache**: Managed Redis (Upstash).
- **Object Storage**: Cloudflare R2 or AWS S3 (private bucket, CORS restricted to frontend origin).

## Migration & Release Rules
- Alembic migrations run automatically as a pre-deploy/release command before new API/worker containers accept traffic.
- Never commit `.env` files; all secrets live in platform secret managers.
