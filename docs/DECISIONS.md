# Architecture Decision Records (ADRs)

## ADR-001: Hardened Self-Hosted Auth over Managed Auth
- **Date**: 2026-12-01
- **Status**: Accepted
- **Context**: Need B2B multi-tenant auth (organizations, invitations, 4 roles, API keys, separation of duties) with DPDP Act 2023 compliance and low fixed cost.
- **Decision**: Implement hardened self-hosted auth in FastAPI using Argon2id, Redis-backed `httpOnly`/`Secure`/`SameSite=Lax` session cookies, CSRF tokens, and SHA-256 hashed API keys.
- **Consequences**: Zero external auth vendor lock-in or per-MAU fees; full control over PII deletion and audit logging; requires rigorous security testing of auth/CSRF/rate-limit middleware.

## ADR-002: Railway (or Fly.io) for Container Hosting + Vercel for Frontend
- **Date**: 2026-12-01
- **Status**: Accepted
- **Context**: PaddleOCR workers need 1.5–2.5 GB RAM and persistent Redis queue consumption, while Next.js frontend belongs on Vercel.
- **Decision**: Deploy Next.js on Vercel, FastAPI + Celery workers as separate Docker containers on Railway (with Fly.io `bom` as the Mumbai-region alternative), Neon for PostgreSQL, Upstash for Redis, and Cloudflare R2 for private object storage.
- **Consequences**: Clean separation of concerns; avoids Vercel function size/timeout limits and Cloud Run always-on CPU surcharges for Celery.

## ADR-003: Python 3.11/3.12 in Docker Containers
- **Date**: 2026-12-01
- **Status**: Accepted
- **Context**: Host environment runs Python 3.13.14, but PaddlePaddle / PaddleOCR wheels and several C-extension dependencies target Python 3.10–3.12.
- **Decision**: Pin Docker base images for `api` and `worker` to `python:3.11-slim` (or `3.12-slim`) so local Docker Compose and production containers have identical, tested binary compatibility.
- **Consequences**: Eliminates host OS / Python 3.13 wheel build failures on Windows.

## ADR-004: Dual-Layer Multi-Tenancy with PostgreSQL RLS
- **Date**: 2026-12-01
- **Status**: Accepted
- **Context**: Cross-tenant data leakage is a critical risk for financial/invoice SaaS.
- **Decision**: Enforce `organization_id` scoping in the FastAPI service layer AND `FORCE ROW LEVEL SECURITY` in PostgreSQL using an unprivileged `app_user` role and `NULLIF(current_setting('app.current_org_id', true), '')::uuid`.
- **Consequences**: Even a bug in an application query cannot leak rows across organizations.

## ADR-005: Default Extraction Strategy = `hybrid` (`gemini-2.5-flash`)
- **Date**: 2026-12-02
- **Status**: Accepted
- **Context**: `vision_llm` handles tables/stamps well but yields 0% OCR bounding-box evidence on its own; `ocr_llm` is cheapest (\$0.0004/doc) but relies purely on OCR text ordering.
- **Decision**: Default to `hybrid` (vision + delimited OCR text for extraction, matched back to OCR blocks for bounding-box evidence) behind the provider-agnostic `ExtractionProvider` interface.
- **Consequences**: Achieves 100% evidence hit rate at ~\$0.0007/doc in pilot runs while keeping `ocr_llm` and `vision_llm` swappable.
