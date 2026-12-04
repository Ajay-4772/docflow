# Vorzon Docs Architecture

## 1. System Overview & Core Principle
Vorzon Docs is a multi-tenant, GST-aware invoice intelligence platform built as a **modular monolith** backend with a decoupled Next.js frontend and asynchronous Celery workers.

> **Core Principle**: AI extracts. Deterministic code validates. Humans approve only what is uncertain.

### Hard Architectural Constraints
- **Vercel hosts ONLY the Next.js frontend.** FastAPI, Celery, PyMuPDF, and PaddleOCR never run on Vercel.
- **Direct-to-Storage Uploads:** Files travel directly from browser to S3-compatible object storage via short-lived presigned `PUT` URLs, avoiding Vercel/API payload bottlenecks.
- **Private Storage Only:** No public buckets; all previews and downloads use short-lived presigned `GET` URLs.
- **Modular Monolith:** Single FastAPI codebase organized by domain modules (`auth`, `orgs`, `documents`, `ocr`, `extraction`, `validation`, `review`, `exports`, `quota`, `audit`).

---

## 2. Component Diagram

```mermaid
flowchart TB
    subgraph Client["Browser (Next.js App Router on Vercel)"]
        UI["Enterprise UI (Upload, Split-Screen Review, Exports, Admin)"]
    end

    subgraph Storage["Private Object Storage (R2 / S3 / MinIO)"]
        Bucket[("Private Bucket\n(Original Invoices + Page Renders)")]
    end

    subgraph Backend["Container Host (FastAPI + Celery)"]
        API["FastAPI Modular Monolith\n(Auth, Presign, Review, Export, Quotas)"]
        Worker["Celery Worker\n(PyMuPDF, PaddleOCR, LLM Client, Validator)"]
        ClamAV["ClamAV Scanner\n(Malware Check)"]
    end

    subgraph Data["Data & Queue Layer"]
        PG[("PostgreSQL\n(RLS Enforced, NUMERIC Money)")]
        Redis[("Redis\n(Broker, Rate Limits, Locks)")]
    end

    subgraph External["External Services"]
        LLM["Vision / Text LLM Provider\n(Zero-Retention / No-Training)"]
        Sentry["Sentry + Structured JSON Logs"]
    end

    UI -- "1. HTTPS API (Cookies + CSRF / API Key)" --> API
    UI -- "2. Presigned PUT (Direct File Upload)" --> Bucket
    UI -- "3. Presigned GET (Page Image Preview)" --> Bucket

    API -- "Read/Write (SET LOCAL app.current_org_id)" --> PG
    API -- "Enqueue Task / Rate Limit" --> Redis
    API -- "Generate Presigned URLs" --> Bucket

    Redis -- "Pop Job" --> Worker
    Worker -- "Fetch Original / Store Renders" --> Bucket
    Worker -- "Scan Bytes" --> ClamAV
    Worker -- "Extract Structured JSON" --> LLM
    Worker -- "Persist OCR, Fields, Validation, Audit" --> PG
    API -.-> Sentry
    Worker -.-> Sentry
```

---

## 3. Request Flow: Upload & Processing Pipeline

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Web as Next.js (Vercel)
    participant API as FastAPI API
    participant Redis as Redis
    participant S3 as Object Storage (R2/S3/MinIO)
    participant Worker as Celery Worker
    participant DB as PostgreSQL (RLS)
    participant LLM as Vision/Text LLM

    User->>Web: Select invoice (PDF/JPG/PNG)
    Web->>API: POST /api/v1/documents/presign (filename, size, mime, sha256)
    API->>DB: Check org quota, rate limit, duplicate sha256
    API->>S3: Generate short-lived presigned PUT URL (key: org_id/doc_id/original)
    API-->>Web: { document_id, upload_url, expires_in }

    Web->>S3: PUT file directly to private bucket
    S3-->>Web: 200 OK (ETag)

    Web->>API: POST /api/v1/documents/{id}/confirm
    API->>S3: HEAD/GET header bytes (verify magic bytes, size, page/format limits)
    API->>DB: Insert/Update document status = UPLOADED -> QUEUED, log audit_event
    API->>Redis: Enqueue process_document(document_id, org_id)
    API-->>Web: 202 Accepted { status: "QUEUED" }

    Worker->>Redis: Consume process_document
    Worker->>DB: Set status = PROCESSING (idempotent lock)
    Worker->>S3: Download original (never modified)
    Worker->>Worker: Malware scan (ClamAV)
    Worker->>Worker: Preprocess (PyMuPDF page count, orientation, PNG renders, embedded text check)
    Worker->>S3: Upload rendered page PNGs
    Worker->>Worker: OCR (PaddleOCR behind OCRProvider interface)
    Worker->>DB: Save document_pages & ocr_results (status = OCR_COMPLETED)

    Worker->>LLM: Extract schema (ExtractionProvider interface, untrusted-data prompt)
    LLM-->>Worker: Structured JSON + token usage/cost
    Worker->>DB: Save extraction_run, extracted_fields, line_items (status = EXTRACTION_COMPLETED)

    Worker->>Worker: Deterministic Python Validation Engine (GSTIN checksum, state, math, duplicates)
    Worker->>DB: Save validation_results (status = VALIDATING)
    Worker->>DB: Route -> NEEDS_REVIEW (default) or APPROVED (only if all pass + thresholds met + org auto_approve=true)
    Worker->>DB: Record usage_records & audit_events
```

### Status State Machine
Allowed transitions (enforced server-side; frontend can never set status directly):
- `UPLOADED` â†’ `QUEUED`
- `QUEUED` â†’ `PROCESSING` | `FAILED`
- `PROCESSING` â†’ `OCR_COMPLETED` | `FAILED`
- `OCR_COMPLETED` â†’ `EXTRACTION_COMPLETED` | `FAILED`
- `EXTRACTION_COMPLETED` â†’ `VALIDATING` | `FAILED`
- `VALIDATING` â†’ `NEEDS_REVIEW` | `APPROVED` | `FAILED`
- `NEEDS_REVIEW` â†’ `APPROVED` | `REJECTED`
- `FAILED` â†’ `QUEUED` (via explicit retry)

---

## 4. Multi-Tenancy Model
Vorzon Docs uses **Shared-Database, Shared-Schema with Dual-Layer Isolation**:
1. **Application Layer**: Every authenticated request or API key resolves `(user_id, organization_id, role)`. Service-layer repositories require `organization_id` on every query.
2. **Database Layer (PostgreSQL RLS)**:
   - The API and Worker connect as an unprivileged role (`app_user`), never a superuser.
   - At the start of every DB transaction/session, middleware executes:
     ```sql
     SELECT set_config('app.current_org_id', :org_id, true);
     ```
   - Every tenant-scoped table has `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` with policies checking:
     ```sql
     organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
     ```
   - `NULLIF(..., '')::uuid` prevents connection-pooling cast crashes when the setting is unset.
3. **Roles & Permissions**:
   - `owner`: Full org control, billing/quotas, delete org, manage admins.
   - `admin`: Manage members, invitations, API keys, org settings (auto-approve, separation of duties, retention).
   - `reviewer`: Upload, view, edit fields, approve/reject, export.
   - `viewer`: Read-only access to documents, validation results, and exports.
4. **Separation of Duties (Optional Org Setting)**: When enabled, `document.uploaded_by != reviewer.user_id` is enforced on approval.

---

## 5. Authentication Options Comparison & Recommendation

| Criterion | Managed Auth (Clerk / Auth0 / Supabase Auth) | Hardened Self-Hosted Auth (FastAPI + Argon2id + httpOnly Cookies + CSRF) |
|---|---|---|
| **Multi-Tenancy & Roles** | Clerk Orgs/Auth0 Orgs cost extra at scale or lock role schemas to provider claims | Native `organizations`, `memberships`, `invitations`, and `api_keys` directly in PostgreSQL with RLS |
| **Session & Security** | Managed JWTs; requires syncing webhooks to local `users`/`memberships` tables | `httpOnly`, `Secure`, `SameSite=Lax` cookies backed by Redis/DB sessions + double-submit/header CSRF token + Argon2id |
| **Cost at Low/Mid Traffic** | Free tiers have MAU/org limits; B2B org features often trigger paid tiers (\$25â€“\$100+/mo) | \$0 additional vendor cost; zero per-MAU or per-org tax |
| **Auditability & DPDP 2023** | User PII lives in external US/EU vendor; harder to guarantee single-click hard deletion | All PII and login `audit_events` live in our own PostgreSQL database under our retention/deletion control |
| **Vendor Lock-in & Latency** | Extra network hop / JWKS dependency; webhook race conditions on signup | Zero external auth dependency; synchronous transactional user + org creation |

### Recommendation: **Hardened Self-Hosted Auth**
For an Indian B2B SaaS handling sensitive financial/GST documents under **DPDP Act 2023**, hardened self-hosted authentication in FastAPI is recommended:
- Passwords hashed with **Argon2id** (`argon2-cffi`).
- Stateful session tokens stored in **Redis** (instant revocation on logout/role change) delivered via **`httpOnly`, `Secure`, `SameSite=Lax`** cookies.
- **CSRF protection** via `X-CSRF-Token` header validated against a signed session-bound token on all state-changing routes.
- **Org API keys** (`df_live_...`) stored as **SHA-256 hashes** with prefix lookup, scoped permissions, and instant revocation.
- Native transactional creation of `users`, `organizations`, `memberships`, and `audit_events` with zero webhook sync bugs.

---

## 6. Container Host Comparison (FastAPI + Celery + PaddleOCR)

PaddleOCR + PyMuPDF + FastAPI + Celery have distinct memory profiles:
- **FastAPI API container**: ~256â€“512 MB RAM.
- **Celery + PaddleOCR worker container**: PaddlePaddle + PP-OCRv4 models + PyMuPDF image buffers require **1.5â€“2.5 GB RAM** under concurrent page rendering (and ~3â€“4 GB disk for container image with OCR models).

| Platform | Memory & Worker Support | Cold Start / Long Tasks | Approx. Monthly Cost (Low Traffic: 1 API + 1 Worker + Redis/PG) | Verdict |
|---|---|---|---|---|
| **Render** | Standard web + background worker services. 2 GB RAM ("Standard") is \$25/mo per service; 512 MB ("Starter") is \$7/mo (too small for PaddleOCR). | Always-on; no cold start on paid plans. | API (\$7) + Worker 2 GB (\$25) = **~\$32/mo** (plus managed PG/Redis or Neon/Upstash) | Good, predictable, slightly pricier for 2 GB worker. |
| **Railway** | Usage-based RAM/CPU up to 32 GB per service; supports API + Celery worker + ClamAV easily in one project. | Always-on or sleepable; fast deploys from monorepo Dockerfiles. | API (0.5 GB) + Worker (2 GB active/burst) â‰ˆ **\$15â€“\$25/mo** (Hobby \$5 credit + usage) | **Recommended for Staging & Early Prod** (best RAM flexibility per dollar). |
| **Fly.io** | MicroVMs (`performance`/`shared-cpu` with 2 GB RAM ~$11â€“$15/mo). Great control, but requires `fly.toml` per process group and manual volume/networking tuning. | Fast boot, but requires careful OOM/swap config for Python ML libs. | API (512 MB ~$3.50) + Worker (2 GB ~$12) â‰ˆ **~\$16â€“\$20/mo** | Strong alternative if we want Mumbai (`bom`) region proximity. |
| **Google Cloud Run** | Request-driven serverless containers (up to 32 GB RAM). **Poor fit for Celery workers** pulling from Redis because Cloud Run throttles CPU outside HTTP requests unless "CPU always allocated" is enabled (which costs ~$35â€“$50/mo for 2 GB). | Cold starts on PaddleOCR model load (10â€“20s) unless min-instances=1. | API (scale-to-zero ~$0â€“$5) + Worker (2 GB always-on ~$40+) = **~\$45+/mo** | Not recommended for Celery worker; viable only if refactored to Cloud Tasks HTTP push. |

### Recommendation: **Railway** (primary) or **Fly.io (`bom` / Mumbai region)**
- **Railway** provides the fastest path to deploying separate `api` and `worker` Docker containers with 2+ GB RAM for PaddleOCR at **~\$15â€“\$25/month** at low traffic, paired with **Vercel** (free/pro for Next.js), **Neon** (managed Postgres), **Upstash** (managed Redis), and **Cloudflare R2** (zero egress fees for S3-compatible storage).

- If low-latency Indian data residency (`bom` Mumbai) is prioritized in production, **Fly.io (`bom`)** + **Neon/RDS (`ap-south-1`)** + **R2** is a drop-in container alternative using the exact same Dockerfiles.