# Testing Guide

> **Status**: Skeleton (Phase 0). Test runners and CI gates will be wired in Phase 1.

## Test Pyramid
1. **Unit Tests (`apps/api/tests/unit/`)**:
   - GSTIN regex & Mod-36 checksum validation
   - State code vs. Place of Supply & CGST/SGST vs. IGST exclusivity
   - Decimal arithmetic & rounding tolerance
   - Document status state machine transitions
   - Duplicate detection (hash + business key)
   - Confidence routing & quota enforcement
2. **Integration Tests (`apps/api/tests/integration/`)**:
   - Presigned upload -> confirm -> S3/MinIO storage verification
   - Preprocessing & PaddleOCR extraction
   - Mocked LLM provider & prompt-injection defense tests
   - Cross-tenant isolation (verifying PostgreSQL RLS blocks cross-org reads/writes)
   - Role-based access control & separation of duties
3. **End-to-End Tests (`apps/api/tests/e2e/` & Playwright)**:
   - Upload real test invoice -> worker processing -> review -> field correction -> approve -> export (JSON/CSV/Tally XML).
4. **Evaluation Suite (`benchmarks/`)**:
   - Automated accuracy, latency, and cost-per-document report against 30–50 labelled invoices.
