# Design decisions

The following records describe the prototype architecture. Structural validity does not establish financial validity or approval safety.

## Existing decisions

- **DD-010 — Permissive extraction schema (initial approach).** Extraction should represent missing, ambiguous, and unreadable values without fabricating content. The schema is permissive about unresolved information, but strict about types and metadata consistency.
- **DD-011 — Separate field observations (initial approach; superseded by DD-015).** The initial Option B proposal stored flat invoice values with separate observations. It appeared simpler, but separating observations creates risks of contradictory values/statuses, orphaned references, wrong line-item associations, and synchronization errors after reorder/edit operations.
- **DD-012 — Decimal representation.** Use `Decimal` for money and quantities to avoid binary floating point rounding; serialize decimals as strings. JSON fractional numbers are parsed directly as `Decimal` so precision is not lost before validation.
- **DD-013 — Preserve supplier discrepancies.** Keep printed negative amounts, unexpected totals, and other discrepancies as extracted. Do not silently correct or calculate replacements in the extraction layer.
- **DD-014 — Separate structural and business validation.** Pydantic extraction checks structure and consistency only. Financial rules and approval decisions are out of scope for this phase.

## Revised decisions

- **DD-015 — Field-level extraction metadata.** Use Option A for original extraction: each field contains its value, extraction status, source text, page, and note. This keeps evidence attached to the value and avoids broken references and line-item association problems. Trade-off: repeated metadata adds verbosity. Source text and AI statuses remain unverified claims.
- **DD-016 — Partial extraction recovery.** Parse raw response text deterministically and validate fields independently. Preserve recoverable values while marking inconsistent fields `invalid` using Pydantic validation with a trusted backend context. Earlier `model_construct()` workarounds were unsuitable because they bypassed type, metadata, nested, and collection validators. Trusted context grants only acceptance of backend-generated invalid field statuses; all other validators still run. `reconstruct_invoice_data()` is the dedicated validated entry point for dictionaries and JSON snapshots, including future Phase 3 persistence. Never guess a correction. Trade-off: partially recovered data requires callers to inspect issues and status; no approval behavior is supplied.
- **DD-017 — Separate raw, normalized, and reviewed data.** Preserve exact response text alongside a normalized snapshot and build independent editable reviewed objects. This protects original evidence from clerk changes. Persistence and retention controls remain for later phases.
- **DD-018 — Explicit human review status.** Reviewed fields retain `ReviewedField` wrappers and carry `unreviewed`, `unresolved`, `confirmed`, `corrected`, or `confirmed_not_applicable`; confirmed/corrected text must be nonblank and corrections and non-applicability require reasons. Initial mapping never confirms AI output. Approval policy remains unspecified.
- **DD-019 — Separate Gemini wire and internal domain schemas.** Gemini-facing types use JSON-friendly strings for Decimal/date values and separate scalar and collection status enums, both excluding backend-only invalid statuses and IDs. Internal Pydantic models enforce application constraints. Wire serialization is tested locally; actual Gemini structured-output compatibility is deferred to Phase 6.
- **DD-020 — Preserve incomplete line-item collections.** Track collection completeness, stable backend-generated item IDs, and original positions. Retain malformed entries as unresolved placeholders to avoid presenting an incomplete collection as complete. Reviewed collections also enforce identifier/position uniqueness and reject contradictory empty-complete or populated-absent states, while allowing partial collections to be resolved. Phase 7 API safeguards must authorize line-item additions, deletions, and identifier changes. Trade-off: downstream consumers must account for placeholders and partial status.

## Processing outcome semantics

`successful` means the response was structurally processed without recovery issues; it does not mean extraction is complete. `partial` means data was recovered with one or more issues or incomplete metadata. `failed` means no usable invoice object could be formed. Extraction completeness is represented separately by field and collection statuses. Financial validity and approval readiness are separate later concerns and are not inferred by these outcomes.

## Phase 3 persistence decisions

- **DD-021 — Configurable SQLAlchemy database.** Use SQLAlchemy 2.x with an absolute, predictable SQLite file under the project root for local work; translate generic PostgreSQL URLs to the installed Psycopg driver. Importing configuration or database modules creates an engine/session factory but never tables. Initialization is explicit. SQLite connections enable foreign keys. PostgreSQL runtime support remains unverified.
- **DD-022 — Single invoice row with JSON snapshots.** Store extraction and reviewed snapshots in portable JSON columns on one invoice row. Keep line items nested, not relational, for the MVP. This retains source metadata and stable IDs without premature relational design.
- **DD-023 — Canonical searchable monetary text.** Store searchable total as an exact canonical Decimal string; preserve original extracted JSON and raw response unchanged. Text supports exact equality only, not numeric ordering, ranges, or aggregation. Currency rounding is not applied.
- **DD-024 — Conservative searchable identity.** Trim and collapse whitespace, then casefold. Punctuation, separators, and leading zeroes remain significant. Supplier normalization is a prototype assumption, not verified legal identity; no fuzzy matching is performed.
- **DD-025 — Duplicate submissions allowed; duplicate approvals constrained.** Draft/failed records can share file hashes and invoice identities. Partial unique indexes on approved vendor plus invoice number, and approved file hash, are the final database safeguard. This cannot detect invoices paid through an external council payment system not connected to InvoiceGuard.
- **DD-026 — Lifecycle independent of validation.** Lifecycle is `draft`, `extraction_failed`, or `approved`; it does not represent extraction completeness, financial validation, duplicate risk, or approval readiness. The internal approval persistence primitive is not a complete approval workflow. Future approval services must run financial checks, human review checks, and duplicate detection before invoking it.
- **DD-027 — Caller-owned transactions.** Persistence functions validate and flush but do not commit. The caller owns commit/rollback and must roll back after a failed flush. This makes transaction boundaries explicit and keeps related persistence work atomic. Integrity failures are translated to a controlled approval conflict only when recognized as approved identity/hash uniqueness violations.
- **DD-028 — Evidence snapshots and trusted reconstruction.** Persist raw response, normalized snapshot, issues, outcome, and file identity at creation; ordinary review updates cannot replace them. Reconstruct stored normalized data through `reconstruct_invoice_data()`. This is application-level immutability only; privileged direct database changes remain possible.
- **DD-029 — UTC timestamps.** Create and update timestamps are generated in UTC. SQLite may return timezone-naive values because it does not preserve timezone metadata; treat naive stored values as UTC when reading. No migration framework is introduced in this phase.
- **DD-030 — Isolated persistence verification.** Database tests use independent temporary SQLite files. PostgreSQL DDL can be compiled, but that is not runtime integration verification. Production migrations and PostgreSQL runtime tests remain deferred.

## Phase 4 financial validation

- **DD-031 — Pure deterministic validation.** Validate reviewed invoice data with an explicit reference date. The engine has no persistence, network, or AI dependencies and never modifies input. Structural validation is repeated at entry to catch mutated models.
- **DD-032 — Severity and readiness.** Errors block, warnings require review, and information permits financial readiness. `ready_for_approval` describes Phase 4 checks only. Final approval still requires human workflow checks, duplicate detection, backend revalidation and a successful transaction.
- **DD-033 — Review requirements.** Mandatory identity, date, currency and financial fields require confirmation or correction. Unreviewed values can support provisional arithmetic but cannot establish readiness. Only optional tax, discount and additional charges may contribute zero through explicit confirmed non-applicability with a reason. Missing values never default to zero.
- **DD-034 — Supported arithmetic.** Compare quantity times unit price to printed line amount, sum printed line amounts for subtotal, and compare subtotal plus tax minus discount plus additional charges to printed total. Incomplete prerequisites produce unavailable issues. Independent checks continue. Partial collections block subtotal reconciliation.
- **DD-035 — Decimal bounds.** Use an absolute tolerance of 0.01. Nonzero differences within tolerance produce information. Use a local 96-digit arithmetic context. Limit monetary magnitude to 10^12, quantity to 10^6, coefficient digits to 30, fractional digits to 15, absolute exponent to 30 and line items to 10,000. These provisional limits allow common fractional prices and quantities while bounding arithmetic and output size. No rounding or quantization is applied.
- **DD-036 — Currency and invoice scope.** The provisional allowlist is INR, USD, EUR and GBP. Ordinary tax-exclusive supplier invoices are the supported formula. Credit notes, refunds, withholding, tax-inclusive inference, previous balances and complex charges require additional evidence and rules. The current schema cannot identify all unsupported structures.
- **DD-037 — Corrections and supplier evidence.** A clerk correcting an AI transcription mistake must use the original invoice evidence. Changing an incorrect amount actually printed by a supplier is a different action and requires an authorized resolution outside this engine. Human confirmation of a printed discrepancy does not make it financially correct. The later review workflow must verify the correction against source evidence.

## Remaining limitations

- Normalization is not connected to Gemini and only recovers parseable JSON field errors.
- Reviewed schemas do not implement a business approval policy or persistence.
- Raw response retention requires an approved privacy and retention policy; use synthetic invoice information in the prototype.

## Phase 5 duplicate detection

- **DD-038** — Compare server-computed SHA-256 hashes of original file bytes. Byte changes can defeat exact matching. Future uploads must compute hashes server-side.
- **DD-039** — Compare normalized supplier and invoice number using existing whitespace and case rules. Preserve punctuation and leading zeros. Supplier names are provisional identifiers.
- **DD-040** — Possible duplicates require equal supplier, date, normalized currency and exact canonical total. This heuristic may flag legitimate invoices or miss changed supplier names. It never establishes payment history.
- **DD-041** — Approved exact and identity matches block, drafts warn, and failed extraction file matches inform. Possible duplicates always warn. Consolidate reasons per record and order by severity, match strength and ID. Exclude the current record from every query.
- **DD-042** — Read flushed database columns inside a no-autoflush boundary. Callers must flush relevant changes first and own transaction recovery. Queries propagate database errors. Missing prerequisites produce unavailable checks and prevent clearance.
- **DD-043** — Bound Decimal values using Phase 4 limits before fixed-point formatting. The previous canonical helper could allocate excessively for large positive exponents. New searchable currencies are trimmed and uppercased. Queries also normalize legacy currency values.
- **DD-044** — Existing approved-only database indexes remain the final uniqueness safeguard. Approved exact and identity matches have no ordinary override. Phase 7 must resolve matching drafts through a controlled workflow and associate acknowledgements of possible matches with the finding and current invoice state. Changes or new matches must invalidate stale acknowledgements. Financial validation and final approval remain separate.

## Phase 6 Gemini extraction

- **DD-045** — Use the existing google-genai SDK with a configurable Flash model. The default is gemini-3.8-flash, documented by Google as supporting PDF, image and structured output. Availability for this account requires live verification. No automatic model fallback is used.
- **DD-046** — Submit original PDF, PNG or JPEG bytes inline. There is no separate OCR or conversion service. Check extension, declared MIME type and basic signature before requesting extraction. Missing or generic MIME types use the matching extension and signature. The upload limit uses MiB (1,048,576 bytes). These checks do not establish full document integrity or malware safety. Future upload endpoints must enforce the limit while reading.
- **DD-047** — Hash exact original bytes with the existing SHA-256 helper. Filenames are untrusted metadata and are never opened as paths. Extraction does not classify duplicates, persist records or approve invoices.
- **DD-048** — Read the key from existing environment settings and omit it from settings representations. Initialize the client only for a validated request with credentials. The API key is never included in instructions or returned error messages.
- **DD-049** — Request application/json using the existing GeminiInvoiceWire JSON schema. No wire adaptation has been made. Provider acceptance remains subject to live testing. Disable automatic function calling and provide no tools.
- **DD-050** — Keep instructions in the system instruction and send the document as a separate input part. Treat document instructions as untrusted content. This reduces exposure but cannot guarantee resistance to prompt injection. The model has no approval or payment authority.
- **DD-051** — Preserve the SDK-exposed text exactly and pass it to the existing normalization service. This does not preserve HTTP transport bytes. A blocked, truncated or otherwise incomplete response fails extraction even if its text is valid JSON. Preserve any available text for investigation. Structurally valid responses without meaningful extracted fields also fail.
- **DD-052** — Preserve printed discrepancies, missing values and explicit zero independently. Do not infer missing charges or confirm review statuses. Correcting AI transcription is different from changing a supplier's printed amount. Model-generated source excerpts and page numbers need human verification.
- **DD-053** — Bound requests to two attempts and 60 seconds per attempt by default. Disable SDK retries to avoid multiplying attempts. Retry transient network, timeout, rate-limit and selected server failures with short delays. Stop when provider guidance exceeds three seconds. Permanent failures and malformed output are not retried.
- **DD-054** — Limit output to 8,192 tokens and reject normalization above 1,000,000 characters while retaining available text. Temperature zero reduces variation where supported and does not guarantee determinism. Offline mocks and opt-in provider checks are separate. Live checks use only hash-checked synthetic fixtures and a shared budget of 12 generation attempts.

## Phase 7 API and approval workflow

- **DD-055** — Thin HTTP routes delegate review, readiness, acknowledgement, discard and approval rules to the workflow service. Request-scoped sessions own commits and rollbacks. Extraction completes before the database transaction begins. Successful and partial results become drafts. Accepted failed extractions are retained when their transaction commits.
- **DD-056** — Lifecycle and readiness remain separate. Only drafts can be ready. Fresh financial and duplicate checks run at approval time. Financial warnings block readiness and have no override. Missing due dates may therefore block otherwise legitimate invoices.
- **DD-057** — Keep original extraction and raw response immutable. Confirmed values must match extracted values. Corrections and manual resolution require reasons. Preserve line item IDs and positions. A server timestamp records the review update. The backend cannot independently prove a clerk correction matches the supplier document. The UI must distinguish transcription corrections from changes to printed supplier amounts.
- **DD-058** — SQLAlchemy version checking protects updates with the expected stored version. Review, acknowledgement, discard and approval increment it. Validation is read-only and does not increment it. The request must supply the current version. Stale writes return 409.
- **DD-059** — Acknowledgements apply only to a current heuristic-only possible duplicate. Fingerprints include the invoice ID, reviewed snapshot, finding and matched record version. Acknowledging one finding does not change the reviewed snapshot. Review changes clear acknowledgements. Historical changes invalidate the affected fingerprint.
- **DD-060** — Discard retains the record and evidence with a server timestamp and reason. A retained record must be a current related draft or approved invoice. Discarded records are excluded from active duplicate matching.
- **DD-061** — Approved-only unique indexes remain the final exact-file and identity safeguard. Approval rechecks the current data and commits only after validation. Database lock or serialization conflicts require a fresh client decision. Heuristic matches have no database uniqueness guarantee.
- **DD-062** — Validate uploads in bounded chunks and reuse the existing signature and hash checks. Monetary request values must be decimal strings or integers. Reject unsafe magnitudes before formatting. The prototype does not retain uploaded bytes. A reselected document must match the stored SHA-256 before the UI presents it as original evidence.
- **DD-063** — The explicit SQLite migration backs up first and rebuilds the table in a transaction, preserving rows and approved indexes. It refuses unfamiliar schemas. It is never run at startup. PostgreSQL migration and runtime behavior require separate verification.
- **DD-064** — No live Gemini requests or model changes occur in Phase 7. Public deployment requires access controls, rate limits and server-level body limits. Authentication, role authorization and production privacy policy remain outside this prototype.

### Phase 7 database migration

Stop application writes and inspect the backup before migrating. For an existing SQLite database, explicitly select the correct file and a new backup path:

```powershell
cd D:\InvoiceGuard\backend
..\.venv\Scripts\python.exe scripts\migrate_phase7.py --database D:\path\to\invoiceguard.db --backup D:\path\to\invoiceguard.pre-phase7.db
```

The command has not been run against the development database. Restore the backup only after stopping writes and reviewing the failure. New empty databases can be initialized explicitly with `initialize_database`; `create_all` does not migrate existing tables.

For PostgreSQL, have the operator review and back up the existing schema first. In a transaction add the nullable file metadata, review and discard timestamps, discard reason and retained ID columns, add non-null integer version with default 1 and non-null JSON warning_acknowledgements with default '[]', and replace ck_invoice_status to include discarded. Preserve both approved-only unique indexes and all other constraints. This procedure has not been runtime-tested on PostgreSQL.

## Phase 9 frontend

- **DD-065** — Use React Router's data router, hooks and a small document context. A typed fetch client centralizes request and error handling. Vite proxies local API calls without changing backend CORS.
- **DD-066** — Use a restrained forest-green design system with local system fonts, clear status text and responsive layouts. Desktop review keeps the original visible beside the fields. Smaller screens use Document and Review tabs.
- **DD-067** — Keep the persisted invoice, editable review, validation version and document state separate. Review changes invalidate readiness. Approval requires a current server result and explicit confirmation.
- **DD-068** — Confirm fields individually. Section-level confirmation is omitted to keep each evidence comparison explicit. Corrections require a reason and preserve the original snapshot.
- **DD-069** — Preserve decimal strings and stable line identifiers throughout editing. The backend owns financial calculations and validation.
- **DD-070** — Keep up to ten original files in memory keyed by invoice ID and verified SHA-256. Revoke object URLs on replacement, eviction and shutdown. Reselection uses Web Crypto locally. Missing or mismatching evidence prevents editing and approval. A matching hash cannot prove human inspection.
- **DD-071** — Use versioned mutations and serialize actions. A stale version loads the latest record while keeping local values available for inspection. Changes are never automatically merged or retried.
- **DD-072** — Guard navigation and browser unload while changes are unsaved. Discarding local edits is separate from discarding a persisted draft.
- **DD-073** — Counts, search and filtering use at most the latest 1,000 records from the paginated API. The interface identifies that scope.
- **DD-074** — Use semantic controls, labelled native dialogs, visible focus, status text and reduced-motion support. Browser checks cover keyboard dismissal and several widths. A complete accessibility audit remains pending.
- **DD-075** — Browser verification starts the real API with a test-only extraction override and a temporary SQLite file. The production application has no mock endpoint or replay mode.

## Phase 9 manual usability update

- **DD-076** — Use explicit reason selections with optional notes for discard and non-applicability. Supplier confirmation and other reasons require details. Store the combined text in the existing reason field, preserving version checks and audit history.
- **DD-077** — Rotate and scale image previews in the browser using CSS. Keep the original object URL and verified bytes unchanged. Fit uses the rotated dimensions and the viewport provides scrolling for zoom.
- **DD-078** — Group review-related findings alongside local field progress. Keep reconciliation errors and duplicate findings separate and accessible. Mark saved checks stale after edits and require a fresh server response for approval.
- **DD-079** — Keep layout fixtures and independent ground truth separate from the original six fixtures. The browser harness uses ground truth for mocked extraction, so passing it establishes workflow compatibility only.

## Extended verification

- **DD-080** — Keep extended fixtures and their ground truth separate from existing evidence. Use isolated SQLite and a forbidden provider client for automated verification.
- **DD-081** — Explicitly ask the approver to verify document type in the existing confirmation. The current schema has no independent document-type verdict. A fabricated plausible extraction and false human attestation can pass financial checks. Assess document classification and reviewer controls before production use.

## Phase 10A verification

- **DD-082** — Preserve the production extraction and validation paths. The verification harness limits each request to one attempt, records a durable attempt reservation and uses isolated SQLite. Historical SYN-001 was seeded using a synthetic response for the duplicate scenario.
- **DD-083** — The quotation produced partial invoice-shaped data. The existing explicit document-type confirmation and human review remain necessary. Independent document classification is absent.
- **DD-084** — Treat obscured fields as requiring human evidence. SYN-020 returned two obscured values as extracted. Verification withheld confirmation and retained blocked readiness.
- **DD-085** — Stop after two provider failures in the run, including nonconsecutive failures. The initial harness only stopped on consecutive failures and was corrected after the live run.
## Phase 10B — Deployment preparation

Prefer a static Vercel frontend, Render FastAPI service and dedicated Supabase PostgreSQL database for a small demo, subject to free-plan eligibility and limits. Configure exact CORS origins and keep secrets server-side. Use explicit database initialization for a new database. Proposed reviewer authentication and shared extraction budgets require approval and implementation before public release. See [the security review](PHASE10B_DEPLOYMENT_SECURITY.md).
## Phase 10B security implementation

- Use random opaque bearer tokens with only hashes persisted. This supports revocation and separate Vercel and Render origins without cross-origin cookies. Tokens stay in browser memory and expire server-side.
- Scope invoice reads, duplicate detection and approved-only uniqueness to each new session workspace. Preserve the local workspace for existing records. Council-wide duplicate detection requires a separate production identity and authorization design.
- Reserve extraction attempts atomically in the shared database. Force one provider attempt per reservation and retain reservations on failure. Zero is the production default.
- Bundle explicitly labelled synthetic examples with their original documents. Use normal review, validation and approval paths for prepared data.
- Keep migration explicit and transactional. Verify PostgreSQL runtime separately before deployment.
