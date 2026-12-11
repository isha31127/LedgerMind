# Bank Statement Upload and Processing Workflow (LM-07)

**Status:** Approved & Implemented (Stage 1 Upload + Validation) / Documented (Stages 2–5 Future Milestones)  
**Module:** `backend/app/modules/statements`  
**Endpoint:** `POST /api/v1/statements/upload`  
**Related Specifications:**
- [database-design.md](./database-design.md) (§2.4 `statement_uploads`, §2.6 `transactions`, §7.4 `statement_processing_logs`)
- [api-contracts.md](./api-contracts.md) (§12 Bank Statement Upload Contract)
- [001_initial_schema.sql](../backend/app/db/migrations/001_initial_schema.sql)

---

## 1. Overview

This document specifies the end-to-end **bank statement upload and processing workflow** for **LedgerMind**.

**LM-07 Scope:**
- **Implemented now:** Authenticated multipart file upload (`POST /api/v1/statements/upload`), strict file validation, UUID-scoped private file storage, and `statement_uploads` metadata persistence.
- **Documented for future milestones (not yet implemented):** Data extraction, data normalization, duplicate transaction detection, transaction importing, and asynchronous background job execution.

---

## 2. Supported File Formats

LedgerMind accepts bank statements in three formats:

| Format | Extension | Accepted MIME Type | File Signature / Structure Check |
|---|---|---|---|
| CSV | `.csv` | `text/csv` | Valid UTF-8 (with optional BOM) text containing at least one non-empty parsed CSV row; rejects NUL bytes and PDF/ZIP binary magic headers |
| Excel | `.xlsx` | `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` | ZIP local file header (`PK\x03\x04`) and valid OOXML workbook archive containing `[Content_Types].xml` and `xl/` entries |
| PDF | `.pdf` | `application/pdf` | Starts with `%PDF-` magic header and contains a non-empty body |

Optional MIME parameters (such as `; charset=utf-8` on `text/csv`) are stripped prior to matching against the allowlist. Client-provided filenames and MIME headers are never trusted on their own.

---

## 3. Statement Upload API Contract

### Endpoint

`POST /api/v1/statements/upload`

### Authentication & Ownership

- Requires a valid Bearer JWT parsed by `get_current_user` (`backend/app/core/dependencies.py`).
- Derives `user_id` exclusively from the authenticated user record (`current_user.id`); clients cannot supply `user_id` or `file_path`.

### Request Schema (`multipart/form-data`)

| Field | Type | Required | Description |
|---|---|---|---|
| `file` | Binary (`UploadFile`) | Yes | Single bank statement file in `.csv`, `.xlsx`, or `.pdf` format |
| `account_id` | `UUID` | No | Optional financial account ID; validated via `accounts` ownership check (`404` if not owned/found) |

### Response Schema (`201 Created`)

```json
{
  "id": "b7c2f7a0-6e9e-4c9a-9f5b-1c2d3e4f5a6b",
  "account_id": "2c9d9d9a-1111-4444-8888-aaaaaaaaaaaa",
  "file_name": "hdfc_statement_nov.csv",
  "file_type": "CSV",
  "file_size": 2048,
  "upload_status": "VALIDATED",
  "total_transactions": 0,
  "uploaded_at": "2026-12-07T12:30:00Z",
  "message": "Statement file uploaded and validated successfully. Transaction extraction will run in a future processing stage."
}
```

### Security & Non-Exposure Rules

The upload response **must never expose**:
- Absolute filesystem paths or internal storage keys (`statement_uploads.file_path`)
- Server directory layouts or environment variable values
- Sensitive extracted financial data (account numbers, balances, descriptions, amounts)
- Raw SQL errors or Python tracebacks

### HTTP Status Codes

| Status Code | Condition |
|---|---|
| `201 Created` | File passed validation, was stored securely, and metadata row was persisted |
| `400 Bad Request` | Missing `file` field, missing/unsafe filename (`..`, NUL byte), empty file (`0` bytes), or corrupted/malformed CSV/XLSX/PDF payload |
| `401 Unauthorized` | Missing, malformed, expired, or invalid JWT credentials |
| `403 Forbidden` | Authenticated caller lacks permission to perform the operation |
| `404 Not Found` | Supplied `account_id` does not exist or belongs to another user |
| `413 Content Too Large` | Uploaded file exceeds `MAX_STATEMENT_FILE_SIZE_BYTES` (default `10485760` bytes / 10 MB) |
| `415 Unsupported Media Type` | Unsupported extension, unsupported/mismatched MIME type, or file content signature mismatch |
| `500 Internal Server Error` | Unexpected storage I/O failure or database persistence error |

---

## 4. File Validation Rules (Stage 1)

Every upload runs through the following checks before touching disk or the database:

1. **File Presence:** Reject missing `file` part (`400`).
2. **Filename Sanitization:** Normalize slash separators, extract basename, reject NUL bytes and `..` traversal segments, sanitize unsafe characters (`[^A-Za-z0-9._ -]` → `_`), and bound length to `255` characters (`VARCHAR(255)` in `statement_uploads.file_name`).
3. **Extension Check:** Extension must be `.csv`, `.xlsx`, or `.pdf` case-insensitively (`415`).
4. **MIME Check:** Normalized `Content-Type` must match the declared extension's expected MIME type (`415`).
5. **Bounded Stream Read & Size Limit:** Stream payload in `64 KB` chunks up to `max_statement_file_size_bytes + 1` to avoid loading unbounded uploads into memory; reject empty payloads (`400`) and payloads over `settings.max_statement_file_size_bytes` (`413`).
6. **File Signature & Structural Check:**
   - Reject binary signatures masquerading as CSV (`%PDF-`, `PK\x03\x04`, or `\x00` bytes → `415`), invalid UTF-8 text or empty rows (`400`).
   - Reject `.xlsx` payloads missing `PK\x03\x04` (`415`), missing `[Content_Types].xml` / `xl/` (`415`), or corrupt ZIP archives (`400`).
   - Reject `.pdf` payloads missing `%PDF-` (`415`) or truncated header-only payloads (`400`).

Configuration is centralized in `backend/app/core/config.py`:
- `STATEMENT_UPLOAD_DIR` (default `backend/storage/statements`)
- `MAX_STATEMENT_FILE_SIZE_BYTES` (default `10485760`)

---

## 5. Processing Stages (Ordered Pipeline)

| Order | Stage | Milestone | Description & Expected Behavior |
|---|---|---|---|
| **1** | **File Validation & Upload** | **LM-07 (Implemented)** | Validates presence, filename, extension, MIME, size, and signature; writes file to private UUID path; creates `statement_uploads` record with `upload_status = 'VALIDATED'`. |
| **2** | **Data Extraction** | Future Milestone | Reads stored file from `statement_uploads.file_path`, parses rows/tables (CSV/XLSX/PDF), transitions status `VALIDATED → PROCESSING`, and emits raw candidate records plus `statement_processing_logs` (`stage='extraction'`). |
| **3** | **Data Normalization** | Future Milestone | Standardizes date/timestamp formats to UTC `TIMESTAMPTZ`, converts amounts to fixed-point `NUMERIC(15,2)`, maps debit/credit direction (`debit` / `credit`), trims merchant/description text, and assigns default/resolved category metadata (`stage='normalization'`). |
| **4** | **Duplicate Detection** | Future Milestone | Evaluates candidate transactions against existing records using deterministic composite matching rules and marks duplicates to prevent double-import (`stage='duplicate_detection'`). |
| **5** | **Transaction Import** | Future Milestone | Atomically inserts non-duplicate transactions into `transactions` with `statement_id` and `source` (`CSV`/`XLSX`/`PDF`), updates `statement_uploads.total_transactions`, records `statement_processing_logs`, and sets final status (`COMPLETED` or `PARTIALLY_COMPLETED`). |

---

## 6. Statement Processing Statuses & Transitions

`statement_uploads.upload_status` uses `VARCHAR(20)` and supports seven lifecycle values:

| Status | Meaning | Milestone Active |
|---|---|---|
| `UPLOADED` | Multipart payload received by server prior to validation completion | LM-07 (transient) / Future status tracking |
| `VALIDATING` | Initial format, MIME, size, and signature checks are executing | LM-07 (transient) |
| `VALIDATED` | Stage 1 validation passed; file stored and queued for future extraction | **LM-07 (Persisted on success)** |
| `PROCESSING` | Stage 2–5 extraction, normalization, duplicate check, or import in progress | Future Milestone |
| `COMPLETED` | All valid transactions extracted and imported successfully | Future Milestone |
| `PARTIALLY_COMPLETED` | Some rows imported while one or more rows failed validation/parsing | Future Milestone |
| `FAILED` | Unrecoverable processing error (corrupt structure, zero extractable rows, or fatal import failure) | Future Milestone |

### Allowed Transitions

```text
UPLOADED ──▶ VALIDATING ──▶ VALIDATED ──▶ PROCESSING ──▶ COMPLETED
                  │               │            │
                  ▼               ▼            ├──▶ PARTIALLY_COMPLETED
               FAILED          FAILED          └──▶ FAILED
```

> **Schema Alignment Note:** `docs/database-design.md` §2.4 initially drafted `pending / processing / completed / failed`. Because `001_initial_schema.sql` defines `upload_status` as `VARCHAR(20)` without a `CHECK` constraint, storing `UPLOADED`, `VALIDATING`, `VALIDATED`, `PROCESSING`, `COMPLETED`, `FAILED`, and `PARTIALLY_COMPLETED` (max 19 characters) works with zero database migration changes.

---

## 7. Failure Handling & Retry Behavior

### Stage 1 (LM-07 Synchronous Upload)

- **Validation Failures (`400`, `413`, `415`):** Rejected immediately before creating any file on disk or any row in `statement_uploads`.
- **Storage Write Failure (`500`):** Partial file (if any) is unlinked; no database row is committed; error response omits server paths.
- **Database Persistence Failure (`500`):** Transaction is rolled back **and** the newly stored file on disk is deleted (`unlink(missing_ok=True)`) to prevent orphaned files.

### Stages 2–5 (Future Processing Milestones)

- **Transient System Failures (DB timeout, temporary I/O outage):** Stage logs failure in `statement_processing_logs`, marks status `FAILED` only after bounded exponential-backoff retries exhaust, and ensures retries are idempotent (never re-importing already committed rows for the same `statement_upload_id`).
- **Row-Level Parsing Failures:** Malformed individual rows are skipped and counted (`failed_records`) in `statement_processing_logs`, transitioning `statement_uploads.upload_status` to `PARTIALLY_COMPLETED` if at least one transaction imported, or `FAILED` if zero valid transactions could be imported.
- **Manual Retry:** Retrying a `FAILED` or `PARTIALLY_COMPLETED` upload must re-run idempotently against the existing `statement_upload_id` and deduplicate against already-imported `transactions`.

---

## 8. Duplicate Detection Requirements (Future Milestone Specification)

Future extraction and import milestones must enforce duplicate prevention at two levels:

1. **File-Level Deduplication (Recommended):**
   - Compute a cryptographic digest (e.g., SHA-256) of uploaded bytes during processing/upload comparison to warn or skip re-importing an identical previously processed file for the same user.
2. **Transaction-Level Deduplication:**
   - Within the same `user_id` and `account_id`, detect duplicates using:
     - `transaction_date` (exact timestamp or statement settlement date window per bank format)
     - `amount` (`NUMERIC(15,2)`)
     - `transaction_type` (`debit` / `credit`)
     - Normalized `merchant` / `description` (case-folded, whitespace-collapsed)
     - `reference_number` / UTR / bank cheque reference **when available**
   - When a match already exists in `transactions`, mark the candidate as a duplicate in processing metrics without inserting a duplicate ledger row.

> **Schema Gap Flagged for Future Milestone:** `transactions` in `001_initial_schema.sql` and `docs/database-design.md` §2.6 does **not** currently define a `reference_number` column (or a file digest column on `statement_uploads`). Before implementing Stage 4 duplicate detection, review adding `reference_number` to `transactions` (and optional `file_hash` to `statement_uploads`) via an approved migration.

---

## 9. Database Relationships & Schema Alignment

Relevant tables in `001_initial_schema.sql`:

1. `users (1) ──▶ (N) statement_uploads` via `statement_uploads.user_id` (`REFERENCES users(id)`)
2. `accounts (1) ──▶ (N) statement_uploads` via `statement_uploads.account_id` (nullable `REFERENCES accounts(id)`; unset `NULL` at initial upload if account is assigned during later processing)
3. `statement_uploads (1) ──▶ (N) transactions` via `transactions.statement_id` (`REFERENCES statement_uploads(id)`)
4. `statement_uploads (1) ──▶ (N) statement_processing_logs` via `statement_processing_logs.statement_upload_id` (`REFERENCES statement_uploads(id)`)

**LM-07 Schema Decisions:**
- **`statement_uploads` unmodified:** No DDL migration added in LM-07.
- **`file_size`:** Computed directly from validated payload bytes and returned in `StatementUploadResponse` without adding a `file_size` column to `statement_uploads`.
- **`upload_status`:** Persisted as `'VALIDATED'` (and aligned with the 7 LM-07 statuses documented above).

---

## 10. Storage Architecture

- Files are stored privately by `LocalStatementStorage` under `settings.statement_upload_dir` (default `LedgerMind/backend/storage/statements`, gitignored and never mounted as static/public files).
- Internal path format: `<statement_upload_dir>/<user_id>/<statement_id>.<ext>`.
- Database `statement_uploads.file_path` records the relative storage key `<user_id>/<statement_id>.<ext>`, preventing path traversal and filesystem layout leakage.
- Path resolution verifies `target_path.is_relative_to(base_dir)` prior to disk writes.

---

## 11. Sensitive Data & Logging Policy

### Allowed in Application Logs
- `statement_id` (UUID)
- `user_id` (UUID)
- `file_type` (`CSV` / `XLSX` / `PDF`)
- `file_size` (byte count)
- `upload_status`
- Exception class name (for operational triage without raw stack/path leakage to HTTP clients)

### Prohibited in Logs and Error Responses
- Bank account numbers, IFSC/routing numbers, card numbers, or PAN/UPI handles
- Raw statement file contents, CSV/XLSX cell rows, or PDF extracted text
- Transaction descriptions, merchant narratives, or monetary balances/amounts
- Authentication credentials (`Authorization` header, JWT tokens, password hashes)
- Internal absolute server paths or raw SQL exception messages
