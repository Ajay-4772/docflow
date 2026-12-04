# Security Hardening, Privacy, Retention & Backup/Restore

## 1. Upload & Malware Defense
1. **Metadata & Path Traversal**: `sanitize_filename` strips directory paths and unsafe characters before presigning.
2. **Magic-Byte Verification**: `confirm_upload` reads the object header from S3/R2 and verifies `%PDF-`, JPEG (`FFD8FF`), or PNG (`89504E470D0A1A0A`) before persisting any `Document` row.
3. **Malware & Active-Payload Scan**: `SignatureMalwareScanner` (`app/core/malware.py`) blocks EICAR test signatures and active PDF actions (`/JavaScript`, `/JS`, `/Launch`, `/EmbeddedFile`). Infected objects are immediately deleted from object storage, logged via `document.malware_blocked`, and rejected with `400 Bad Request`.

## 2. Prompt-Injection Hardening
- Untrusted OCR text is wrapped in `<UNTRUSTED_INVOICE_DATA>...</UNTRUSTED_INVOICE_DATA>` in `app/modules/extraction/prompts.py`.
- Any literal `<UNTRUSTED_INVOICE_DATA>` or `</UNTRUSTED_INVOICE_DATA>` inside OCR output is replaced with `[TAG_STRIPPED]` to prevent delimiter breakout.
- All extracted amounts, GSTIN checksums, and tax math are independently verified by deterministic Python (`Decimal`) rules in `app/modules/validation/engine.py`.

## 3. Privacy & Data Retention
- Every confirmed document receives `retention_expires_at = utcnow() + timedelta(days=DEFAULT_RETENTION_DAYS)` (default `365` days).
- Organization `owner`/`admin` users can trigger `POST /api/v1/documents/retention/purge` to delete expired documents from both PostgreSQL and S3/R2 object storage (`document.retention_purged` audit event).

## 4. Backup & Restore Drill (PostgreSQL / Neon)
### Logical Backup (`pg_dump`)
```bash
pg_dump "$DATABASE_URL" --format=custom --no-owner --no-privileges -f vorzon_docs_backup_$(date +%Y%m%d).dump
```

### Restore & Verification (`pg_restore`)
```bash
createdb vorzon_docs_restore_verify
pg_restore --dbname="postgresql://.../vorzon_docs_restore_verify" --no-owner --no-privileges vorzon_docs_backup_YYYYMMDD.dump
psql "postgresql://.../vorzon_docs_restore_verify" -c "SELECT count(*) FROM organizations; SELECT count(*) FROM documents; SELECT count(*) FROM audit_events;"
```

### Neon Point-in-Time Recovery (PITR)
- Staging/Production Neon databases retain continuous WAL history for instant branch restore from any timestamp prior to an incident, followed by running `alembic current` and `/api/v1/ready` checks.
