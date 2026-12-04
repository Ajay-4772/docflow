# Vorzon Docs — GST-Aware Invoice Intelligence Platform

> **AI extracts. Deterministic code validates. Humans approve only what is uncertain.**

Vorzon Docs turns invoices (digital PDF, scanned PDF, JPG, PNG, photos) into validated, auditable, accounting-ready data for Indian small and mid-sized businesses and their accountants.

## Core Capabilities
- **GST-Aware Validation**: GSTIN format & checksum, state code vs. place of supply, CGST+SGST vs. IGST exclusivity, tax rate plausibility, HSN/SAC format, e-invoice IRN/QR reading.
- **Field-Level Evidence**: Every extracted value links to its page number, source text, and bounding box.
- **Human-in-the-Loop Review**: Split-screen review UI with highlighted problem fields, evidence overlays, and immutable correction history.
- **Accounting Exports**: JSON, CSV, and Tally-compatible XML.
- **Multi-Tenant & Auditable**: Strict `organization_id` isolation reinforced with PostgreSQL Row-Level Security (RLS) and append-only audit logs.

## Architecture Overview
- **Frontend**: Next.js (App Router) + TypeScript + Tailwind CSS (Vercel)
- **API**: FastAPI + Pydantic + SQLAlchemy 2 + Alembic (Container host)
- **Workers**: Celery + PaddleOCR + PyMuPDF (Separate container)
- **Database**: PostgreSQL with RLS
- **Queue / Cache**: Redis
- **Object Storage**: S3-compatible private bucket (MinIO locally; Cloudflare R2 / S3 in production)

## Documentation Index
- [ARCHITECTURE.md](./ARCHITECTURE.md) — System design, data flows, tenancy model, auth & hosting decisions
- [DATABASE_SCHEMA.md](./DATABASE_SCHEMA.md) — Entities, relationships, indexes, and PostgreSQL RLS plan
- [EVALUATION.md](./EVALUATION.md) — OCR/LLM benchmark plan, metrics, and labelling format
- [docs/RISK_REGISTER.md](./docs/RISK_REGISTER.md) — Security, cost abuse, OCR memory, and LLM provider risks
- [docs/DECISIONS.md](./docs/DECISIONS.md) — Architecture Decision Records (ADRs)
- [PROJECT_STATUS.md](./PROJECT_STATUS.md) — Current phase progress and blockers
- [API_DOCUMENTATION.md](./API_DOCUMENTATION.md) — API endpoints and schemas *(Phase 1+)*
- [DEVELOPMENT_GUIDE.md](./DEVELOPMENT_GUIDE.md) — Local setup and workflows *(Phase 1+)*
- [TESTING_GUIDE.md](./TESTING_GUIDE.md) — Test suites and verification gates *(Phase 1+)*
- [SECURITY.md](./SECURITY.md) — Threat model, controls, DPDP Act 2023 compliance *(Phase 2+)*
- [DEPLOYMENT.md](./DEPLOYMENT.md) — Staging and production deployment runbook *(Phase 3+)*
- [CHANGELOG.md](./CHANGELOG.md) — Release history
