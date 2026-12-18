# Frontend API guide

The discard and non-applicability dialogs use the existing reason strings. Selected reasons and supporting notes are combined into that field. Image rotation and zoom affect the preview only, while document verification continues to use the original file hash. See [manual usability checks](PHASE9_MANUAL_TESTING.md) for isolated offline steps.

## Connection

After authorized database initialization or migration, run:

```powershell
Set-Location D:\InvoiceGuard\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Base URL `http://127.0.0.1:8000`. Swagger is at `/docs`, OpenAPI at `/openapi.json`, and health at `/health` returns `{"status":"ok"}`. Health does not check database or provider connectivity. The app does not initialize tables at startup. See [database recovery](DATABASE_RECOVERY.md) for initialization and migration. There is no CORS middleware. Configure a Vite development proxy for `/api` to the backend and use relative URLs, or arrange same-origin hosting.

## Routes

All mutation bodies are JSON except the upload. Success is 200 unless stated otherwise. Use the latest returned integer `version` as `expected_version`. Validation reads fresh state without persisting it. Detail responses also compute fresh readiness. Mutations return updated detail. History is a paginated list of summaries, not a readiness cache.

| Method and path | Request | Result |
| --- | --- | --- |
| POST /api/invoices/extract | multipart `file` | 201 detail, or persisted failure ID on provider error |
| GET /api/invoices | optional `limit` 1–100 (50 default), `offset` ≥0 | summary array |
| GET /api/invoices/{invoice_id} | ID | detail |
| PUT /api/invoices/{invoice_id}/review | `expected_version`, full `reviewed_data` | saved detail |
| POST /api/invoices/{invoice_id}/validate | `expected_version` | fresh readiness |
| POST /api/invoices/{invoice_id}/resolve-warning | `expected_version`, `fingerprint`, `reason` | detail |
| POST /api/invoices/{invoice_id}/discard | `expected_version`, `reason`, optional `retained_invoice_id` | discarded detail |
| POST /api/invoices/{invoice_id}/approve | `expected_version`, `confirm_review: true` | approved detail |

Unknown body fields are rejected. IDs are returned by the server. Typical detail includes `id`, `status`, `version`, `extraction_outcome`, `file`, `original_extraction`, `reviewed_data`, `extraction_issues`, `warning_acknowledgements`, `readiness`, and creation, update, review, approval and discard timestamps and discard metadata. Summary includes ID, filename, vendor, number, date, currency, total, status, version and creation/update timestamps.

## Upload and review

Send a FormData field named `file` without manually setting Content-Type. PDF, PNG and JPEG are accepted with matching signature and MIME type. Default limit is 10 MiB, configurable on the backend. A successful or partial extraction returns 201 with a persisted draft and its ID. Partial details include issues and invalid or unresolved fields. A failed extraction can return 502, 503, 504 or 500 with top-level `invoice_id`, `status: "extraction_failed"` and a safe error object. Retrieve the ID to show failure history. A database failure may prevent persistence.

The original snapshot contains fields such as `{"value":"600","status":"extracted","source_text":null,"page_number":null,"note":null}`. Extraction statuses are `extracted`, `not_present`, `unreadable`, `ambiguous`, `not_applicable`, `unknown`, and backend-generated `invalid`. Reviewed fields have a separate shape such as `{"value":"600","review":{"status":"confirmed","reason":null}}`. Review statuses are `unreviewed`, `unresolved`, `confirmed`, `corrected`, and `confirmed_not_applicable`.

Copy the returned full reviewed object for editing. Confirm only values checked against the document. A correction requires a value and nonblank reason. Correcting an extraction mistake differs from changing an incorrect amount printed by the supplier. Preserve printed discrepancies for investigation. Only absent optional tax, discount and additional charges can be explicitly marked non-applicable with null and a reason. Mandatory fields cannot use that status. Do not invent zeroes.

Both snapshots contain `line_items: {"status":"extracted","items":[...]}`. Preserve each `line_item_id`, `original_position` and ordering. Item fields are description, quantity, unit_price and amount. Collection statuses include extracted, partial, not_present, unreadable, unknown and invalid. Monetary values and quantities are decimal strings, dates use YYYY-MM-DD. Send strings to avoid binary floating-point changes. Example request fragments after receiving a version:

```json
{"expected_version":2}
```

```json
{"expected_version":2,"confirm_review":true}
```

The review request is `{"expected_version":1,"reviewed_data": ...}` with the complete returned reviewed structure. Never send original extraction or server timestamps as review fields.

Representative response excerpts from the offline API tests:

```json
{"status":"draft","version":1,"extraction_outcome":"successful"}
```

```json
{"status":"ready","can_approve":true,"reasons":[]}
```

For a warning acknowledgement, send `{"expected_version":2,"fingerprint":"<64 lowercase hex characters from findings>","reason":"Compared supplier documents"}`. For discard, send `{"expected_version":1,"reason":"Duplicate upload","retained_invoice_id":"<retained ID>"}`. These placeholders must be replaced with values returned by the API.

## Readiness and actions

Lifecycle values are `draft`, `approved`, `discarded`, `extraction_failed`. Readiness is `blocked`, `needs_review`, `ready` or `not_applicable` with `can_approve`, `reasons`, `financial`, `duplicates`, `findings` and `unresolved_findings`. Financial issues include code, severity, field path, message and optional decimal expected/actual/difference. Financial readiness alone cannot authorize approval. Duplicate findings identify matched records, versions and match types. Severities are error, warning and info. Display reasons and evidence alongside the source.

Only eligible possible-duplicate findings can be acknowledged. Use the exact 64-character fingerprint from an entry with `acknowledgeable: true` and `acknowledged: false`, plus a nonblank investigation reason. Error conflicts cannot be overridden. Acknowledgement preserves the finding and can become stale when reviewed data or matched history changes. Discard requires a reason. An optional retained invoice ID must refer to a current related draft or approved record. Discard preserves history and cannot discard an approved record.

Enable approval only for a draft with fresh `can_approve: true` and explicit human confirmation. The server checks again on approval. Success returns approved detail and a server timestamp. No payment is initiated.

## Errors and preview

Errors generally use `{"error":{"code":"INVALID_REQUEST","message":"Request schema is invalid."}}` for 422 request validation. Review validation may return `INVALID_REVIEW_DATA`. Other codes include `INVOICE_NOT_FOUND` (404), `STALE_INVOICE_VERSION`, `INVALID_LIFECYCLE_TRANSITION`, `APPROVAL_BLOCKED`, `DUPLICATE_APPROVAL_CONFLICT`, `STALE_WARNING`, `WARNING_NOT_ACKNOWLEDGEABLE` and `INVALID_RETAINED_INVOICE` (409). Blocked approval includes top-level `readiness`. On 409 reload and ask the clerk to review changes before resubmitting. Upload errors include `INVALID_FILE` (400), `FILE_TOO_LARGE` (413), `UNSUPPORTED_FILE_TYPE` (415). Provider errors use `EXTRACTION_PROVIDER_UNAVAILABLE` (503), `EXTRACTION_TIMEOUT` (504), `EXTRACTION_FAILED` (502) or `EXTRACTION_CONFIGURATION_ERROR` (500). Display safe messages and respect `retryable` when present. A busy database may return `DATABASE_TEMPORARILY_UNAVAILABLE` (503); server errors may use `DATABASE_ERROR` or `INTERNAL_ERROR` (500).

The simulated 503 upload response has this shape:

```json
{"error":{"code":"EXTRACTION_PROVIDER_UNAVAILABLE","message":"Invoice extraction could not be completed.","retryable":true},"invoice_id":"<persisted ID>","status":"extraction_failed"}
```

The generated OpenAPI 422 schema uses FastAPI's default validation model. The installed request-validation handler returns the safe envelope shown above.

Uploaded bytes are not permanently stored or served. Keep a local browser preview during the session. On reopening, ask the user to reselect the original and compare its SHA-256 with `file.sha256` before treating it as the original. Keep Gemini credentials on the backend. Never call Gemini directly from the frontend. This prototype has no production authentication or authorization. Use synthetic documents only. Approval performs no payment.
