# Evaluation & OCR/LLM Benchmark Plan

## 1. Objective
Empirically select the default extraction strategy for Vorzon Docs by benchmarking three swappable pipelines on a labelled evaluation set of Indian GST invoices, and publish reproducible accuracy, latency, and cost metrics.

## 2. Strategies Compared
| Strategy ID | Pipeline | How Evidence Boxes Are Obtained |
|---|---|---|
| **(a) `ocr_llm`** | PyMuPDF + PaddleOCR â†’ Text-only LLM | Direct match to PaddleOCR block bounding boxes |
| **(b) `vision_llm`** | PyMuPDF page images â†’ Vision LLM | LLM-predicted coordinates or post-hoc text match (if available) |
| **(c) `hybrid`** | PyMuPDF + PaddleOCR + Page Image â†’ Vision LLM for extraction, fuzzy/exact match against PaddleOCR blocks for evidence bounding boxes | PaddleOCR bounding boxes matched to extracted field values |

## 3. Sample Size & Composition (30â€“50 Labelled Invoices)
Target dataset: **40â€“50 anonymized real-world Indian B2B/B2C GST invoices** stored in `benchmarks/fixtures/`:
- **15 Digital PDFs** (e-invoices with IRN/QR, Tally/Zoho/ERP-generated PDFs, multi-page invoices).
- **15 Scanned PDFs** (300 DPI and 150 DPI scans, stamps/signatures overlapping totals, skewed scans).
- **10 Mobile Photos** (JPG/PNG, varied lighting, rotated 90Â°/180Â°, perspective distortion).
- **5 Adversarial / Edge Cases** (corrupted PDF, duplicate invoice, prompt-injection text embedded in line item description, zero-tax / exempt HSN, interstate IGST vs. intrastate CGST+SGST).

## 4. Labelling Format
Each fixture `<doc_id>.pdf` (or `.jpg`/`.png`) is paired with `<doc_id>.ground_truth.json`:
```json
{
  "doc_id": "inv_001",
  "category": "scanned_pdf",
  "expected_fields": {
    "vendor_name": "Acme Traders Pvt Ltd",
    "vendor_gstin": "27AABCU9603R1ZM",
    "buyer_gstin": "29AABCT1234F1Z5",
    "invoice_number": "AT/2026-27/0042",
    "invoice_date": "2026-10-15",
    "due_date": "2026-11-14",
    "currency": "INR",
    "place_of_supply": "29",
    "subtotal_amount": "10000.00",
    "cgst_amount": "0.00",
    "sgst_amount": "0.00",
    "igst_amount": "1800.00",
    "total_amount": "11800.00"
  },
  "expected_line_items": [
    {
      "description": "Industrial Valve 2-inch",
      "hsn_sac": "8481",
      "quantity": "10.0000",
      "unit_price": "1000.00",
      "taxable_value": "10000.00",
      "igst_rate": "18.0000",
      "igst_amount": "1800.00",
      "total_amount": "11800.00"
    }
  ],
  "expected_validation": {
    "should_pass_all": true,
    "expected_gst_type": "IGST"
  }
}
```

## 5. Evaluation Metrics
1. **Field-Level Exact Match Accuracy**:
   - Normalized string match for `vendor_gstin`, `invoice_number`, `invoice_date`, `currency`, `hsn_sac`.
   - Exact `Decimal` match (within `0.01` INR) for monetary totals (`subtotal_amount`, `cgst_amount`, `sgst_amount`, `igst_amount`, `total_amount`).
   - Token-level F1 / fuzzy similarity ($\ge 0.90$) for `vendor_name` and line item descriptions.
2. **Evidence Box Hit Rate**: % of non-null extracted fields that resolve to a valid `(page_number, bbox)` containing the ground-truth text.
3. **Straight-Through Rate (STR)**: % of valid invoices that pass all deterministic validation rules and meet confidence thresholds without human intervention.
4. **Human-Review Rate**: % of invoices routed to `NEEDS_REVIEW` (including 100% of intentionally invalid/corrupted/prompt-injection fixtures).
5. **Cost per Document (USD)**: Mean and p95 LLM API cost per invoice.
6. **Latency (seconds)**: End-to-end p50 and p95 processing time (preprocess + OCR + LLM + validation).

## 6. Decision Criteria (Phase 5)
The benchmark runner ([run_benchmark.py](file:///c:/Users/ajaya/Desktop/vorzon-docs/benchmarks/scripts/run_benchmark.py)) and 35-invoice fixture generator ([generate_fixtures.py](file:///c:/Users/ajaya/Desktop/vorzon-docs/benchmarks/scripts/generate_fixtures.py)) are implemented.

### Initial Pilot Benchmark (3 Digital Invoices Ã— 3 Strategies, Live `gemini-2.5-flash`)
| Strategy | Field Accuracy | Evidence Box Hit Rate | Mean Cost / Doc (USD) | p50 Latency |
|---|---|---|---|---|
| `ocr_llm` | 100.0% | 100.0% | \$0.000400 | 2.401s |
| `vision_llm` | 100.0% | 0.0% | \$0.000681 | 4.451s |
| **`hybrid` (Default)** | **100.0%** | **100.0%** | **\$0.000698** | **4.528s** |

**Decision**: Default to **`hybrid`** (`ADR-005`) because it preserves visual layout understanding for complex/scanned/rotated invoices while retaining 100% OCR bounding-box evidence matching at ~\$0.0007/doc.

## 7. Phase 11 Concurrent Load Test Results (`benchmarks/scripts/load_test.py`)
Executed against the FastAPI ASGI app (`200` requests per endpoint at concurrency `20` with SQLite pooled connections):

| Endpoint | Requests | Concurrency | Errors | Throughput (RPS) | p50 Latency | p95 Latency | p99 Latency |
|---|---|---|---|---|---|---|---|
| `GET /api/v1/health` | 200 | 20 | 0 | 250.9 | 63.18 ms | 95.90 ms | 120.36 ms |
| `GET /api/v1/documents` | 200 | 20 | 0 | 87.0 | 205.56 ms | 293.00 ms | 370.27 ms |
| `GET /api/v1/documents/stats/summary` | 200 | 20 | 0 | 83.2 | 221.82 ms | 317.02 ms | 340.78 ms |
| `GET /api/v1/usage/summary` | 200 | 20 | 0 | 78.8 | 232.70 ms | 325.08 ms | 357.00 ms |

## 8. System Design & Production Engineering Readiness Matrix
Mapping key backend engineering & distributed-system controls to Vorzon Docs's current implementation:

| Area | Status in Vorzon Docs | Implementation Reference |
|---|---|---|
| **Rate Limiting** | Implemented | Fixed-window Redis limiter (`app/core/rate_limit.py`) on `/signup`, `/login`, `/presign`, `/{id}/process` |
| **Caching & Session Store** | Implemented | Redis-backed session tokens & rate-limit counters (`app/core/security.py`, Upstash Redis in staging) |
| **Reverse Proxy / TLS / CDN** | Platform-managed | Vercel Edge (Web) + Railway TLS Proxy (API) + Cloudflare R2 Edge |
| **CI/CD & Containerization** | Implemented | GitHub Actions (`api-check`, `web-check`, `gitleaks`, `trivy`, `docker-build`) + `api.Dockerfile` / `web.Dockerfile` / `worker.Dockerfile` |
| **Timeouts, Retries & Exp. Backoff** | Implemented | Celery `autoretry_for=(OSError, ConnectionError, TimeoutError)`, `retry_backoff=True`, `retry_jitter=True`, `max_retries=3` (`app/workers/celery_app.py`) |
| **Idempotency & Concurrency** | Implemented | Idempotent `record_document_usage` (`usage_records`), per-org active-job concurrency cap (`max_concurrent_jobs_per_org`), document state machine |
| **Message Queues** | Implemented | Celery + Redis broker (`process_document_task`), worker concurrency=1 (`--pool=solo`) in staging |
| **Database Indexing & Pooling** | Implemented | Composite `(organization_id, ...)` B-tree indexes across all tenant tables + SQLAlchemy connection pooling + Neon pooler |
| **Multi-Tenant Isolation (RLS)** | Implemented | PostgreSQL `FORCE ROW LEVEL SECURITY` + `app_user` unprivileged runtime role + `organization_id` query scoping |
| **Auditability & Immutability** | Implemented | Append-only `audit_events` and `field_corrections` with PostgreSQL immutability triggers |
| **Security & Malware Defense** | Implemented | Magic-byte checks, `SignatureMalwareScanner` (EICAR + active PDF scripts), prompt-injection tag sanitization, retention purge |
| **Observability** | Implemented | Structured JSON logging with `request_id` (`app/core/logging.py`), Sentry (`vorzon-docs-api`, `vorzondocs-web`), `/api/v1/health` & `/api/v1/ready` |
| **Deferred Scale Patterns** | Not needed at current scale | Multi-region sharding, Kubernetes, read replicas, Kafka/PubSub (can be introduced cleanly behind existing service boundaries if throughput demands) |
