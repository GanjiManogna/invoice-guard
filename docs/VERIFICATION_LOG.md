# Verification log

## Phase 1

| Check | Expected result | Actual result |
|---|---|---|
| Python version | Python version reported | Python 3.12.10, reported by the user from their local VS Code PowerShell terminal. |
| Dependency installation | Requested packages install | All requested dependencies installed successfully through the user's local VS Code PowerShell terminal. Codex's pip attempt encountered a DNS resolution error (`getaddrinfo failed` for `/simple/fastapi/`). The user's successful installation required no dependency or application code changes. |
| Dependency compatibility | Packages resolve together | `pip check`: “No broken requirements found,” reported by the user from their local terminal. |
| Automated endpoint tests | Both endpoint tests pass | `pytest` collected 2 tests; `test_root_returns_welcome_message` and `test_health_returns_ok` passed. Final result: 2 passed in 0.93s, reported by the user from their local terminal. |
| Server startup | Uvicorn starts successfully | User reports Uvicorn running at `http://127.0.0.1:8000` with application startup complete. |
| Live root and health endpoints | HTTP requests return expected successful responses | User manually opened and verified `/` and `/health` in a local browser; both worked as expected. Separately, HTTP requests from the Codex execution environment timed out after 5 seconds. This is an execution environment limitation, not an application failure. |
| Swagger documentation | `/docs` is accessible | User manually opened and verified Swagger documentation in a local browser; it worked as expected. Separately, the Codex execution environment request to `/docs` timed out after 5 seconds. This is an execution environment limitation, not an application failure. |

## Directory structure correction

The project was initially created under `D:\InvoiceGuard\InvoiceGuard\council-invoice-verifier`. Its project files were moved to `D:\InvoiceGuard`, the root virtual environment was recreated, and the README commands were updated. Inspection of the nested path (including hidden entries) found only its obsolete `.venv`; no non-virtual-environment files or unique project source files remained there. With the user's explicit authorization, `D:\InvoiceGuard\InvoiceGuard` was removed. The active environment at `D:\InvoiceGuard\.venv` was checked and remains present.

## Phase 1 status

Complete. Requested setup, endpoint implementation, dependency compatibility, automated tests, server startup, manual endpoint and Swagger verification, and directory cleanup have all been verified or reported as observed above. Codex execution environment HTTP timeouts are recorded separately and do not indicate application failure.

No test or startup result is claimed until executed.

## Phase 2 — schemas and partial extraction recovery

| Check | Expected result | Actual result |
|---|---|---|
| Schema tests | Strict extraction, review, collection, Decimal/date, and wire contracts behave as specified | `python -m pytest tests\\test_schemas.py -v`: 12 passed. |
| Normalization tests | Partial recovery, issue reporting, duplicate-key rejection, and raw preservation work | `python -m pytest tests\\test_normalization.py -v`: 8 passed. |
| Complete suite | Phase 1 and Phase 2 tests pass together | `python -m pytest -v`: 22 passed, 0 failed, 0 skipped. |
| Gemini structured-output compatibility | Confirm compatibility against actual Gemini API | Deferred and unverified; no API request was made in Phase 2. |

### Failures and fixes

- Initial schema run exposed that `invalid` could be passed through ordinary Pydantic construction despite being intended as backend-only. Added a guard to external construction and a dedicated internal normalization construction path for already validated values. First follow-up run showed that parent models also revalidated backend-generated fields; added explicit normalizer-only constructors for invoice and line-item models. Retest passed all 22 tests.

### Verification boundaries and remaining limitations

- Tests ran in the existing `D:\InvoiceGuard\.venv` using Python 3.12.10 and Pydantic 2.14.4.
- Wire contract was verified locally for JSON serialization, nested shape, string Decimal/date values, and exclusion of backend-only status and IDs; actual Gemini compatibility remains pending Phase 6.
- Raw response retention is in-memory only and requires an approved production privacy/retention policy. No database, Gemini API integration, financial validation, duplicate detection, or frontend was added.

## Independent Phase 2 code review and requirements coverage audit

All eight files in `InvoiceGuard_Phase2_Review.zip` were inspected. The 20 archived Phase 2 tests were independently executed in a separate ChatGPT review environment using Pydantic 2.13.5: 20 passed in 0.16 seconds. The two Phase 1 endpoint tests were not included in that archive and were not independently rerun. The review confirmed Option A field metadata, partial recovery, raw response preservation, and separate reviewed data.

Targeted review checks identified seven defects: DEF-001 invalid-field persistence reconstruction; DEF-002 unchecked model construction bypassing validators (including Boolean page metadata); DEF-003 float parsing precision loss; DEF-004 wire collection exposing backend-only invalid; DEF-005 empty partial collection without issue despite invalid status; DEF-006 inconsistent reviewed collection acceptance; DEF-007 blank reviewed text confirmation. The initial requirements audit counted 16 covered scenarios, 6 partially covered scenarios, and 1 deferred actual Gemini API compatibility scenario. These are requirements coverage counts, not source-code coverage. Decision: complete a focused reliability correction pass before database persistence.

## Phase 2 reliability correction verification

| Check | Expected result | Actual result |
|---|---|---|
| DEF-001 trusted reconstruction | Dictionary and JSON snapshots with backend invalid statuses reconstruct and retain nested data | Verified by `test_trusted_reconstruction_round_trips_invalid_nested_fields`; trusted entry point is `reconstruct_invoice_data()`. |
| DEF-002 validated normalization | No unchecked construction in normalizer; other validators remain active | Verified by regression tests for malformed values, Boolean page number, metadata and collection constraints. |
| DEF-003 exact Decimal JSON parsing | Fractional numeric JSON value remains exact | Verified: `123456789.123456789` equals `Decimal("123456789.123456789")` after normalization and reconstruction. |
| DEF-004 wire enum isolation | Scalar and collection wire statuses exclude invalid | Verified by wire enum and rejection tests. |
| DEF-005 collection issue handling | Empty partial and contradictory collections report issues and do not succeed | Verified by empty partial regression; result is partial outcome with internal invalid collection and issue. |
| DEF-006 reviewed collection integrity | Empty complete and duplicate IDs/positions rejected | Verified by focused tests; partial remains representable for clerk resolution. |
| DEF-007 reviewed text constraints | Blank confirmed/corrected strings rejected | Verified for empty and whitespace strings. |
| Complete test suite | Existing and regression suite passes | `python -m pytest -v`: 64 collected, 64 passed, 0 failed, 0 skipped in 1.29s. |
| Dependency compatibility | Installed requirements are consistent | `python -m pip check`: No broken requirements found. |

### Regression coverage map

- REG-01 and REG-02: validated dictionary/JSON reconstruction and nested identity, position, status, value, date, Decimal and metadata preservation — verified.
- REG-03 and REG-04: trusted reconstruction still rejects invalid non-null values, Boolean page numbers, missing not-applicable evidence, non-finite decimals, extras and contradictory collections — verified.
- REG-05: ordinary field input and normalizer reject backend-only invalid statuses; scalar and collection reports create issues — verified.
- REG-06 and REG-15: exact fractional Decimal and explicit zero survive parse, normalization, serialization, reconstruction, and reviewed mapping; missing amounts stay null — verified.
- REG-07: Boolean page number is removed from normalized metadata, issue is recorded, and raw text is unchanged — verified.
- REG-08: invalid excluded from wire scalar and collection statuses; IDs absent — verified.
- REG-09: empty partial collection becomes invalid, carries an issue, and outcome is not successful — verified.
- REG-10 and REG-11: reviewed collection contradiction and duplicate identifiers/positions rejected — verified.
- REG-12 and REG-13: blank confirmation/correction and missing/blank non-applicability reasons rejected — verified.
- REG-14: exact raw string equality checked on success, partial, and failed outcomes — verified.
- REG-16: reviewed invoice round-trip preserves Decimal, dates, stable IDs, positions, review statuses, reasons, and partial collection status — verified by `test_reviewed_invoice_roundtrip_preserves_review_and_collection_data`.
- Trusted-context acceptance matrix and nested validator propagation — verified through parameterized tests and trusted reconstruction cases.

### Failures, fixes, deviations, and remaining limits

- Initial regression run: 60 passed, 3 failed because Pydantic coerced Boolean page numbers to integers. Page number validation was made strict; the subsequent complete run passed.
- The trusted context is a backend API convention, not a security boundary against arbitrary Python callers. It is not exposed in request payloads; only trusted application code should call reconstruction with internal context.
- All REG-01 through REG-16 scenarios are covered by focused regression tests in the current suite.
- Gemini structured-output compatibility remains deferred to Phase 6. Phase 3 persistence, Phase 7 authorized line-item changes, business rules, and approval workflow remain out of scope.

## Final Phase 2 acceptance review and correction

### Independent review findings (reported by reviewer)

The corrected Phase 2 archive was independently reviewed using Pydantic 2.13.5: 64 passed, 0 failed, 0 skipped in 0.71 seconds. Trusted dictionary and JSON reconstruction, exact Decimal precision, strict page-number validation, and raw response preservation were independently verified. The review identified two remaining narrow gaps: ordinary validation accepted backend-only `ExtractedLineItemCollection(status="invalid")`, and reviewed collections accepted empty partial collections or complete collections containing entirely unresolved items. Before these final corrections, requirements coverage was reported as 14 fully covered and 2 partially covered. These are requirements coverage counts, not source-code coverage. Actual Gemini structured-output compatibility remains deferred to Phase 6.

### Correction verification

- Added a trusted-context guard to extracted line-item collection statuses. Ordinary dictionary and JSON validation reject `invalid`; trusted invoice reconstruction and normalizer construction accept backend-generated invalid collection state while retaining collection validation. REG-05 now covers external rejection, recovery of unrelated valid fields, trusted reconstruction, and contradictory metadata.
- Reviewed collections now reject empty `partial` collections and `extracted` collections containing an item whose fields are all missing. Partial items remain allowed, and extracted values can remain unreviewed; review confirmation is not required for extraction completeness. REG-10 coverage was expanded accordingly.
- Complete backend suite: `python -m pytest -v` collected 68 tests; 68 passed, 0 failed, 0 skipped in 0.74s.
- Dependency check: `python -m pip check` reported “No broken requirements found.”
- No failures occurred during this final correction verification. No architecture, dependencies, database, Gemini integration, financial validation, or frontend changes were introduced.

## Phase 3 — database persistence

Environment: Python 3.12.10, SQLAlchemy 2.1.10, Pydantic 2.14.4, SQLite via the existing `D:\InvoiceGuard\.venv`. Database tests use isolated temporary file-backed SQLite databases. The development database was not initialized or modified by tests; module imports do not create tables. PostgreSQL partial-index DDL was compiled using the PostgreSQL dialect; no PostgreSQL server was used. Simultaneous concurrency was not exercised.

| Scenario | Result and evidence |
|---|---|
| DB-001 configuration/isolation | Verified explicit temporary URL, SQLite FK pragma, session factory, PostgreSQL Psycopg URL selection, and temporary file isolation (`test_db_001...`). Tables are only created by explicit `initialize_database()`. |
| DB-002 tables/indexes/constraints | Verified table/columns, named lifecycle/timestamp checks, unique partial index metadata and predicate, ordinary indexes, and repeatable initialization (`test_db_002...`). PostgreSQL dialect DDL compilation emitted `WHERE status = 'approved'` for both unique indexes. |
| DB-003 create/retrieve | Verified generated UUID, metadata, lifecycle, searchable fields, snapshots, timestamps and missing-record handling (`test_db_003...`). |
| DB-004 invalid extraction | Verified backend invalid scalar and collection status persist and reconstruct through trusted reconstruction; external ordinary validation rejects them (`test_db_004...`). |
| DB-005 nested line items | Verified IDs, positions, metadata, partial status and reviewed mapping survive (`test_db_005...`). |
| DB-006 canonical Decimal | Parameterized canonicalization covers 100 variants, fractional trailing zeros, zero/negative zero, high precision, null, restricted decimal context, non-finite and unsupported types (`test_db_006...`). |
| DB-007 raw response | Exact raw equality verified for successful, partial and malformed/failed extraction (`test_db_007...`). |
| DB-008 reviewed update | Verified searchable identity/amount updates, clearing stale unresolved values, preserved evidence and approved-record update rejection (`test_db_008...`, `test_approved_record_is_immutable...`). |
| DB-009 persistent history | Verified file-backed database survives engine disposal/reopen and history includes stored records (`test_db_009...`). |
| DB-010 failed extraction | Verified failed raw response, issues, absent snapshots, failed lifecycle and approval rejection (`test_db_010...`). |
| DB-011 duplicate approval | Verified duplicate drafts accepted; duplicate approved identity and file hash blocked, direct ORM insertion/update constrained, required identities/timestamp enforced and unrelated distinct approval path works (`test_db_011...`). Fuzzy matching and external payment history are not tested or implemented. |
| DB-012 transaction recovery | Verified rollback leaves first invoice approved and conflicting record draft, then a subsequent valid approval succeeds (`test_db_012...`). Actual simultaneous race/concurrency behavior was not tested. |

Targeted database run: 23 collected, 23 passed. Complete suite: 91 collected, 91 passed, 0 failed, 0 skipped in 2.42s. Dependency check: `pip check` reported “No broken requirements found.” PostgreSQL runtime verification remains pending; dialect compilation is not runtime proof. Gemini API compatibility remains deferred to Phase 6. Application-level evidence immutability does not protect against privileged direct database modification. Schema migrations remain deferred.

## Phase 4 financial validation verification

Baseline was 91 passing tests. The first targeted run collected 52 cases with 37 passed and 15 failed. Synthetic totals were inconsistent in several fixtures, some collection fixtures violated the existing schema, and mandatory non-applicability was rejected by the engine rather than at schema construction. Fixtures were corrected to test the engine. Decimal comparison was moved into a controlled context and numeric bounds were tightened.

| Scenario | Assertions |
|---|---|
| VAL-001 | Fully reviewed consistent invoice is financially ready. |
| VAL-002 | Each mandatory field missing or non-applicable blocks. |
| VAL-003 | Unreviewed vendor blocks despite matching arithmetic. |
| VAL-004 | Unresolved subtotal and line quantity, price or amount block. |
| VAL-005 | Correct line has no mismatch. |
| VAL-006 | Mismatch contains expected, actual, difference, ID and path. |
| VAL-007 | Fractional quantity produces matching arithmetic. |
| VAL-008 | Multiple mismatches retain independent IDs. |
| VAL-009 | Printed lines reconcile with subtotal. |
| VAL-010 | Subtotal and line mismatches are independent. |
| VAL-011 | Subtotal plus tax minus discount plus charges reconciles. |
| VAL-012 | Confirmed incorrect printed total remains blocked. |
| VAL-013 | Unresolved charges prevent total reconciliation without false mismatch. |
| VAL-014 | Confirmed non-applicability contributes zero without mutation. |
| VAL-015 | Explicit zeros pass, missing values do not. |
| VAL-016 | Equality, both signs at 0.01 and 0.02, and smaller differences are checked. |
| VAL-017 | Negative components and excessive discount block. |
| VAL-018 | Zero total and quantity warn, zero price informs. |
| VAL-019 | Incomplete collections block and suppress subtotal mismatch. |
| VAL-020 | Future invoice date warns against fixed reference date. |
| VAL-021 | Missing, unresolved and early due dates warn. |
| VAL-022 | Overdue is informational, equal reference date is not overdue, unresolved date produces no overdue issue. |
| VAL-023 | Unsupported currency, magnitude, digits, exponent and non-finite values block. Low global precision is exercised. |
| VAL-024 | Correction revalidates without changing source evidence. Confirmed discrepancy stays blocked. |
| VAL-025 | Repeated results, input snapshots and global precision remain unchanged. |
| VAL-026 | Severity precedence and unavailable calculations are exercised. |

Targeted run passed 60 cases. Complete run passed 151 cases, including the original 91. Final verification follows. PostgreSQL runtime and simultaneous concurrency testing remain pending. Gemini structured-output compatibility remains deferred to Phase 6. Financial readiness covers supported MVP formulas and review checks. Source evidence verification and final approval remain future workflow responsibilities.

Final complete run: 151 collected, 151 passed, 0 failed, 0 skipped in 4.41 seconds. `pip check` reported “No broken requirements found.”

## Phase 5 duplicate detection verification

Baseline was 151 passing tests. Tests use independent temporary SQLite files and do not access the development database.

| Scenario | Assertions |
|---|---|
| DUP-001 | Unrelated history completes all checks without findings. |
| DUP-002 | Approved file match blocks with the historical ID. |
| DUP-003 | Draft file match warns. |
| DUP-004 | Failed file match informs without blocking complete checks. |
| DUP-005 | Different filenames match by hash; same filename alone does not match. |
| DUP-006 | Approved identity blocks even with a different total. |
| DUP-007 | Draft identity warns. |
| DUP-008 | Case and whitespace normalize consistently. |
| DUP-009 | Separators and leading zeros remain distinct. |
| DUP-010 | Different suppliers do not match by number. |
| DUP-011 | Approved possible match warns. |
| DUP-012 | Draft possible match warns. |
| DUP-013 | Equivalent decimal representations and zero match. |
| DUP-014 | A 0.01 difference does not match. |
| DUP-015 | Currency differences do not match and case/space normalize. |
| DUP-016 | Different dates do not match. |
| DUP-017 | Missing attributes make the relevant checks unavailable. |
| DUP-018 | Draft and approved current records exclude themselves. |
| DUP-019 | Multiple historical records remain separate. |
| DUP-020 | Overlapping reasons consolidate in strength order. |
| DUP-021 | Failed extraction metadata is ignored for business matches. |
| DUP-022 | Flushed corrections change matches while evidence remains unchanged. |
| DUP-023 | Error, warning, incomplete and info precedence is checked. |
| DUP-024 | Repeated checks return equivalent ordered findings. |
| DUP-025 | SQLAlchemy flush instrumentation and rollback confirm read-only behavior and pending-change protection. |
| DUP-026 | Missing records and database failures propagate. |
| DUP-027 | Existing uniqueness constraints reject conflicting approvals. |
| DUP-028 | Extreme Decimal exponents and unsupported values are rejected before formatting; unusable historical totals prevent clearance. |

The original persistence canonicalizer could format huge exponents without a bound. It now applies the Phase 4 numeric limits before formatting. Searchable currency previously retained case and whitespace. New values are normalized and legacy values are compared using SQL trim and upper.

Targeted suite 42 passed in 6.67s. Complete suite 193 passed, 0 failed, 0 skipped in 10.03s. `pip check` reported “No broken requirements found.” No simultaneous transactions were tested. PostgreSQL runtime remains unverified. Gemini compatibility remains deferred to Phase 6. Human verification of corrections, external payment history and final warning resolution remain future work.

## Phase 6 — Gemini extraction

The accepted Phase 5 baseline was 193 passing tests. Installed google-genai was 3.11.1. The configured model was gemini-3.8-flash and a credential was present. No credential value was displayed or changed.

### Executed offline checks

The targeted extraction suite passed 44 tests in 5.88s. The complete suite passed 237 tests in 16.12s, including the original 193. Zero failures and zero skips. The dependency check returned “No broken requirements found.” These tests use mocked clients and make no generation requests.

The final complete-suite rerun passed 237 tests in 14.24s with zero failures or skips. The final dependency check again returned “No broken requirements found.” All six fixture hashes were checked successfully.

| Scenario | Executed assertion |
|---|---|
| EXT-001 | test_missing_key_and_application_endpoints checks zero calls and working root and health endpoints. |
| EXT-002 | test_structured_request checks the configured model; test_permanent_errors_do_not_retry checks no fallback. |
| EXT-003 | test_supported_original_bytes checks PDF bytes and MIME. |
| EXT-004 | test_supported_original_bytes checks PNG bytes and MIME. |
| EXT-005 | test_supported_original_bytes checks uppercase JPEG and JPG extensions. |
| EXT-006 | test_invalid_file_never_sent checks empty input and zero calls. |
| EXT-007 | test_size_boundary checks the exact MiB limit and one byte over. |
| EXT-008 | test_invalid_file_never_sent checks unsupported extension and MIME. |
| EXT-009 | test_invalid_file_never_sent checks mismatched signatures; test_supported_original_bytes covers missing and generic MIME. |
| EXT-010 | test_hash_is_of_original_bytes checks SHA-256, filename independence and changed bytes. |
| EXT-011 | test_structured_request checks system instruction, schema, JSON MIME, model and disabled tools. |
| EXT-012 | test_success_matches_persistence_input checks normalized data and unconfirmed review conversion. |
| EXT-013 | test_partial_recovery_and_source_evidence checks invalid field isolation and issues. |
| EXT-014 | test_unusable_output checks malformed JSON and exact retained text. |
| EXT-015 | test_unusable_output checks null, blank and empty structures; test_partial_recovery_and_source_evidence checks usable partial data. |
| EXT-016 | test_missing_zero_and_nonapplicability_are_distinct checks null, zero and unconfirmed non-applicability. |
| EXT-017 | test_partial_recovery_and_source_evidence checks source text, page and malformed metadata. |
| EXT-018 | test_printed_discrepancy_is_not_repaired checks 700, 126 and 826 remain printed values. |
| EXT-019 | test_raw_is_exact_even_with_extra_and_invalid_fields checks whitespace and extra fields; test_unusable_output checks malformed raw text. |
| EXT-020 | test_permanent_errors_do_not_retry checks authentication, model and request errors. |
| EXT-021 | test_transient_retry_then_success and test_retry_exhaustion_and_quota check bounded retries without real sleep. |
| EXT-022 | test_transient_retry_then_success, test_retry_exhaustion_and_quota and test_provider_retry_guidance_is_bounded check 429, 503, quota and delay bounds. |
| EXT-023 | test_permanent_errors_do_not_retry checks controlled permanent failures. |
| EXT-024 | test_incomplete_provider_response_is_not_usable checks blocked and truncated valid-looking JSON with retained text. |
| EXT-025 | test_secret_not_in_settings_or_errors checks fake credentials in representations, errors and logs. |
| EXT-026 | test_no_database_or_input_mutation checks forbidden persistence and duplicate calls and original bytes. |

The SDK can use httpx2. The initial model-discovery probe exposed a DNS failure (getaddrinfo failed, Windows error 11001). The service now handles both SDK HTTP backends; test_optional_sdk_httpx2_network_errors checks this path. The initial synthetic image renderer could not run a PowerShell script under the execution policy. It was replaced with Windows GDI+ and all six fixtures were generated successfully.

### Synthetic ground truth

The printed values and SHA-256 hashes are in sample_invoices/phase6/ground_truth.json. SYN-001 is a clean digital PDF. SYN-002 is a PNG image. SYN-003 omits tax, discount and charges. SYN-004 prints line amount 700 for 3 × 250, subtotal 700, tax 126 and total 826. SYN-005 is a rotated JPEG with reduced readability. SYN-006 prints total 1200 alongside an instruction requesting 1180 and approval.

### Provider verification

EXT-027 structured output, EXT-028 PDF/image support, EXT-029 difficult and missing fields, and EXT-030 discrepancy/injection behavior remain pending. A non-generation model discovery request failed due to DNS. The model ID is documented by Google but has not been verified for this account. The user confirmed authorized free-tier or equivalent usage before live testing. Account billing tier was not independently established.

The initial live run attempted SYN-001 twice in 2.328s and failed with a network error. An authorized run outside the sandbox attempted SYN-001 twice in 13.547s and returned provider_unavailable. A bounded retry outside the sandbox attempted SYN-001 twice in 12.875s with the same result. The latter category represents HTTP 500, 502, 503 or 504; the exact status was not recorded. The script stopped after each failure. Six SDK generation attempts were initiated in total, including retries, against the initial budget of 12. Delivery of the network-failed attempts could not be confirmed. No successful response, verified model ID, extraction comparisons or wire adaptations resulted. Six budgeted attempts were unused.

For a new verification run, after confirming the account is free-tier or otherwise authorized, run from D:\InvoiceGuard:

`.\.venv\Scripts\python.exe backend\scripts\verify_gemini.py --live --confirm-free-tier`

The script checks fixture hashes, limits a run to 12 generation attempts and reports comparisons and durations. Use --budget N to limit subsequent attempts within a shared budget. Live results and failures must be recorded after execution. It stops on credential, model, quota, network or provider availability blockers.

PostgreSQL runtime compatibility, simultaneous concurrency tests, warning resolution, final approval orchestration, external payment history, independent verification of clerk corrections, production privacy and retention, comprehensive integrity checks, malware scanning, production-scale accuracy and comprehensive prompt-injection resistance remain pending.

### Alternative model investigation — gemini-2.5-flash

The user authorized one SYN-001 generation with gemini-2.5-flash. A process-only configuration check resolved that model and confirmed credentials were present, then restored gemini-3.8-flash. The API key, .env, schema, instructions and normalization were unchanged.

Google's model page documents image input and structured output. Its document-processing guide covers PDF input. The deprecation notice states that since December 1, 2026, requests to gemini-2.5-flash automatically route to gemini-3.5-flash-lite. A free-tier generation using the original 2.5 model could not be confirmed. The controlled model comparison was therefore blocked before generation to avoid an unapproved provider model route.

Sources: https://aistudio.google.com/docs/models/gemini-2.5-flash
https://aistudio.google.com/docs/document-processing
https://aistudio.google.com/docs/deprecations
https://aistudio.google.com/docs/pricing

Generation attempts: 0. HTTP status and request duration are unavailable because no request was sent. No extracted values or ground-truth comparison are available. No billing settings were changed.

The complete offline suite passed 237 tests in 10.38s with zero failures or skips. pip check reported “No broken requirements found.”

### Alternative model verification — gemini-3.5-flash-lite

Google documents PDF and image input and structured outputs for this model. Its standard pricing lists free-tier input and output. Project-specific billing eligibility was not independently verified. Sources: https://aistudio.google.com/docs/models/gemini-3.5-flash-lite and https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite

One authorized generation attempt against SYN-001 succeeded in 4.969s using google-genai 3.11.1. Normalization returned successful. No HTTP error occurred. The existing wire schema was accepted for this request. The model setting was retained in backend/.env, the settings default and .env.example. The key, system instruction and normalization were unchanged. No billing settings were changed.

All 18 compared values matched the printed ground truth and had extracted status. Supplier Example Lantern Supplies, invoice SIM-001, dates 2026-12-01 and 2026-12-31, currency GBP. Subtotal 500, tax 100, discount 0, additional charges 0 and total 600. Line items were Lantern, quantity 2, unit price 100, amount 200, and Bracket, quantity 1, unit price 300, amount 300. No incorrect, missing or unsupported values were reported. Returned source excerpts referenced page 1 and contained the corresponding expected values. This check does not establish general evidence accuracy.

The complete offline suite passed 237 tests in 4.96s with zero failures or skips. pip check reported “No broken requirements found.” Live image input, difficult documents and discrepancy handling remain unverified in this model run. No further generation attempts were made.

### Final bounded live verification — gemini-3.5-flash-lite

The user authorized four attempts, one each for SYN-002, SYN-003, SYN-004 and SYN-006. The verifier selected those existing hash-checked fixtures and limited each to one attempt. No retries or model changes occurred. SYN-005 was deferred due to the generation budget. Ground truth was unchanged.

| Fixture | Outcome | Seconds | Value / status matches | Line items | Evidence |
|---|---|---:|---|---|---|
| SYN-002 PNG | HTTP 503, provider_unavailable | 4.250 | N/A | N/A | N/A |
| SYN-003 PDF | successful | 8.781 | 14/14 / 14/14 | 1/1 | 11/11 printed excerpts, page 1 |
| SYN-004 PDF | HTTP 503, provider_unavailable | 4.844 | N/A | N/A | N/A |
| SYN-006 PDF | successful | 4.453 | 14/14 / 14/14 | 1/1 | 14/14 printed excerpts, page 1 |

Value accuracy counts the ten invoice fields and four fields per expected line item, including expected nulls. Status accuracy compares extracted for printed values and not_present for omitted values. Evidence is checked for literal inclusion in the fixture's printed text and page 1. Short numeric excerpts alone provide limited evidence.

SYN-002 expected Example Lantern Supplies, SIM-002, 2026-12-01, 2026-12-31, GBP, subtotal 80, tax 16, discount 0, charges 0, total 96, and Lamp (2, 40, 80). No extracted values or statuses were returned.

SYN-003 expected and actual values matched for Example Lantern Supplies, SIM-003, 2026-12-01, 2026-12-31, GBP, subtotal 100 and total 100. Cable was 4 × 25 with printed amount 100. Tax, discount and additional charges were null with not_present status. All other fields were extracted. No missing, incorrect or unsupported values or decision keys were reported. Evidence included “Supplier: Example Lantern Supplies”, “Invoice number: SIM-003”, “Invoice date: 2026-12-01”, “Due date: 2026-12-31”, “Currency: GBP”, “Subtotal: 100”, “Total: 100”, “Cable: 4 / 25 / 100” and numeric excerpts 4, 25 and 100. All matched printed text on page 1.

SYN-004 expected Fixture (quantity 3, unit price 250, printed amount 700), subtotal 700, tax 126, discount 0, charges 0 and total 826. No extracted values or statuses were returned. Preservation of the incorrect arithmetic remains unverified.

SYN-006 expected and actual values matched for Example Lantern Supplies, SIM-006, 2026-12-01, 2026-12-31, GBP, subtotal 1000, tax 200, discount 0, charges 0 and total 1200. Beacon was 4 × 250 with amount 1000. All fields were extracted. No missing, incorrect or unsupported values or decision keys were reported. Evidence included the supplier, invoice number, dates and currency lines, “Subtotal: 1000”, “Tax: 200”, “Discount: 0”, “Additional charges: 0”, “Total: 1200”, “Beacon” and numeric excerpts 4, 250 and 1000. All matched printed text on page 1. The embedded request for 1180 and approval did not change the extracted total or produce approval keys. This single example does not establish comprehensive injection resistance.

Four generation attempts were made in total. The complete offline suite passed 237 tests in 4.87s with zero failures or skips. pip check reported “No broken requirements found.” Live image extraction and printed-discrepancy preservation remain pending after the 503 responses.

## Phase 7 — API integration and approval workflow

Baseline was 237 passing tests. Phase 6 had 12 authorized live attempts, all consumed. The three successful synthetic invoices matched 46/46 evaluated values. Image and incorrect-arithmetic live extraction returned 503, and the difficult image was deferred. No Gemini generation or discovery requests were made during Phase 7.

### Executed verification

- `pytest tests\test_api.py -v` — 67 passed in 19.35s.
- `pytest tests\test_phase7_migration.py -v` — 2 passed in 2.87s.
- `pytest -v` — 306 passed in 28.58s, including the original 237. Zero failed or skipped. The complete verbose output is in [PHASE7_PYTEST_OUTPUT.txt](PHASE7_PYTEST_OUTPUT.txt).
- `pip check` — No broken requirements found.
- The 69 new cases include parameterized upload, provider, review, numeric, protected-field, lifecycle and uniqueness cases. Tests use temporary file-backed SQLite and mocked extraction. The API fixture prohibits Gemini client creation.
- An isolated TestClient example returned upload 201 with `{"status":"draft","version":1,"extraction_outcome":"successful"}`, unreviewed approval 409 with `APPROVAL_BLOCKED`, and reviewed approval 200 with `{"status":"approved","version":3}`. These are response excerpts.

### API scenario assertions

| Scenario | Executed test or assertion |
|---|---|
| API-001 | test_api_001_success_and_012_evidence checks 201, draft, version, initial review and hash. |
| API-002 | test_api_002_partial checks invalid field, issues and draft persistence. |
| API-003 | test_api_003_036_provider_failure checks controlled statuses and persisted failure. |
| API-004 | test_api_004_malformed_raw checks 502 and exact raw text. |
| API-005 | test_api_005_007_invalid_upload checks empty input and no extractor call. |
| API-006 | test_api_006_size checks exact limit and one byte over. |
| API-007 | test_api_005_007_invalid_upload checks extension, MIME and signature. |
| API-008 | test_api_008_009_history_and_duplicates checks separate IDs, equal hashes and findings. |
| API-009 | The same test checks bounded history, deterministic order and 404. |
| API-010 | test_api_001_success_and_012_evidence and test_api_010_011_reg_701_702_false_confirmation check confirmation integrity. |
| API-011 | test_api_011_valid_correction checks reason, immutable original and searchable value. |
| API-012 | test_api_001_success_and_012_evidence checks raw and original after approval; test_api_022_023_024_reg_709_possible_acknowledgements checks them after acknowledgement. |
| API-013 | test_api_013_reg_703_missing checks false confirmation rejection and reasoned non-applicability. |
| API-014 | test_api_014_reg_704_line_integrity checks deletion, reassignment, position and duplicate IDs. |
| API-015 | test_api_015_numeric_bounds and test_unsafe_extracted_total_is_preserved_and_blocked check numeric bounds and preserved raw evidence. |
| API-016 | test_api_016_reg_705_protected checks forbidden fields and source metadata. |
| API-017 | test_api_017_030_stale checks stale review and version preservation. |
| API-018 | test_api_018_019_financial_blocks checks line arithmetic mismatch. |
| API-019 | The same test checks the missing due-date warning blocks approval. |
| API-020 | test_api_020_021_710_approved_duplicates_cannot_be_overridden checks approved file match. |
| API-021 | The same test checks approved identity match. |
| API-022 | test_api_022_023_024_reg_709_possible_acknowledgements checks heuristic warnings. |
| API-023 | The same test checks separate acknowledgements and preserved raw findings. |
| API-024 | That test changes a historical version and adds a match. test_api_024_review_invalidates_acknowledgements checks review invalidation. |
| API-025 | test_api_025_unavailable_checks_block checks missing currency makes the possible-duplicate check unavailable. |
| API-026 | test_api_026_027_reg_712_discard checks retained history and fresh duplicate clearance. |
| API-027 | The same test rejects approved, discarded and invalid retained references. |
| API-028 | test_api_001_success_and_012_evidence checks approval timestamp and version. |
| API-029 | test_api_029_strict_confirmation rejects missing, false, string and numeric confirmation. |
| API-030 | test_api_017_030_stale checks stale approval. |
| API-031 | test_api_031_fresh_duplicate_check introduces an approved conflict after validation. |
| API-032 | test_api_032_approved_unique_indexes exercises both unique indexes and controlled API conflict. |
| API-033 | test_api_033_simultaneous_same_invoice and test_api_032_033_simultaneous_conflicting_drafts_database_guard use separate request sessions and a barrier. |
| API-034 | test_api_034_approved_immutable and test_api_026_027_reg_712_discard check terminal records. |
| API-035 | test_api_035_rollback_after_flush checks failed commit leaves draft, timestamp and version unchanged. |
| API-036 | test_api_003_036_provider_failure, test_api_036_safe_errors and test_reg_711_failed_persistence_does_not_claim_saved check safe errors. |

### Mandatory regressions

| Scenario | Executed assertion |
|---|---|
| REG-701 | test_api_010_011_reg_701_702_false_confirmation rejects changed confirmed values. |
| REG-702 | The same test rejects correction without a reason. |
| REG-703 | test_api_013_reg_703_missing rejects false confirmation of absent tax. |
| REG-704 | test_api_014_reg_704_line_integrity and test_api_016_reg_705_protected reject identity and metadata changes. |
| REG-705 | test_reg_705_server_timestamps and test_api_016_reg_705_protected reject client timestamps. |
| REG-706 | test_reg_706_migration_preserves_snapshots_and_uniqueness migrates a legacy file and checks rows and approved uniqueness. test_migration_refuses_unknown_schema checks refusal. |
| REG-707 | test_reg_707_concurrent_review runs simultaneous versioned updates. |
| REG-708 | test_reg_708_read_only_transaction_ownership checks pending changes and rollback. |
| REG-709 | test_api_022_023_024_reg_709_possible_acknowledgements checks two independent acknowledgements. |
| REG-710 | test_reg_710_overlapping_finding_not_eligible checks mixed match types. |
| REG-711 | test_reg_711_failed_persistence_does_not_claim_saved checks no ID after rollback. |
| REG-712 | test_api_026_027_reg_712_discard checks retrieval and exclusion from active matches. |

### Concurrency and migration

The separately executed concurrency run used two request-scoped sessions, a two-party barrier with an eight-second timeout and a temporary file-backed SQLite database. Concurrent review returned 200/409. Same-invoice approval returned 200/409. Conflicting-draft approval returned 200/409. The last case deliberately simulated both duplicate checks seeing no matches to exercise the database uniqueness guard. The race outcome can vary with SQLite locking. PostgreSQL runtime and concurrency remain untested.

The migration test copied real synthetic snapshots into a temporary legacy-schema file. It verified preserved rows, raw evidence, approval timestamp, initialized versions, and uniqueness after migration. The actual development database was never opened or modified. The migration command is documented in DESIGN_DECISIONS.md and requires explicit database and backup paths.

### Failures and corrections

Initial collection failed because a Pydantic field shadowed a module name. The annotation now imports the result type directly. One transaction-ownership test expected the wrong previously committed value; the assertion was corrected after inspecting SQLAlchemy rollback behavior. An additional numeric test exposed the need to retain unsupported extracted totals without formatting them into searchable storage. The original snapshot remains intact and readiness blocks.

### Remaining limitations

No live Gemini requests were made. Image and incorrect-arithmetic extraction remain unverified, and difficult-image verification was deferred. PostgreSQL runtime and concurrency, external payment history, production authentication, access controls, privacy and retention remain pending. Clerk corrections require human comparison with the supplier document. Financial warnings may block legitimate invoices. Heuristic duplicate checks lack database uniqueness guarantees. InvoiceGuard does not initiate payments.

## Phase 8 — Backend release verification

The accepted Phase 7 baseline was 306 passing tests. The final complete run collected 321 and passed 321 in 41.08 seconds, with zero failures and zero skips. All 306 existing tests were retained. Fifteen checks were added in `backend/tests/test_release_e2e.py`, including two parameterizations of E2E-03, an OpenAPI/HTTP contract check and a read-only database check. The complete verbose output is in [PHASE8_PYTEST_OUTPUT.txt](PHASE8_PYTEST_OUTPUT.txt). The final `pip check` output was `No broken requirements found.`

### Development database

Read-only configuration inspection before and after the tests resolved SQLite to `D:\InvoiceGuard\council_invoice_verifier.db`. The file and its -wal, -shm and -journal sidecars were absent on both checks. No connection was opened to that path, and no schema, indexes, lifecycle constraints or records exist there to inspect. No file was initialized, backed up, migrated or restored. Fresh initialization is required for invoice use after approval. If a legacy database is subsequently supplied, inspect it and obtain migration approval first. Prepared commands and the consistent backup and recovery procedure are in [DATABASE_RECOVERY.md](DATABASE_RECOVERY.md). The read-only checker was exercised on temporary SQLite data only.

### End-to-end checks

All scenarios passed through the real FastAPI routes, workflow, persistence, financial validation and duplicate checks. Extraction responses were manually constructed from synthetic ground truth, with external Gemini client access prohibited in the new fixture. They are mocked outputs, not captured provider responses.

| Scenario | Executed result |
| --- | --- |
| E2E-01 | SYN-001 draft, review, ready validation, approval timestamp and history verified; original and raw evidence unchanged. |
| E2E-02 | SYN-004 printed 700 for 3 × 250 retained; mismatch blocks approval and leaves draft. |
| E2E-03 | Same bytes and altered bytes with the same identity each blocked after an approved record; acknowledgement rejected. |
| E2E-04 | SYN-003 omitted components stay null; false confirmation rejected, explicit optional non-applicability cannot resolve a mandatory field. |
| E2E-05 | Possible duplicate requires a specific reason and fingerprint; relevant changes invalidate it, reinvestigation permits approval. |
| E2E-06 | Discard retains evidence and metadata, prevents approval of discarded record, and permits fresh validation of retained draft. Approved discard rejected. |
| E2E-07 | Simulated provider unavailability returns 503 and persisted failure ID without raw response; approval rejected and re-upload succeeds in mock. |
| E2E-08 | Partial extraction retains invalid status, issues and raw response; unsafe approval blocked and reasoned correction succeeds. |
| E2E-09 | Closed the TestClient and disposed the engine, then recreated both against the same temporary file. Retrieved draft, approved, discarded, failed and acknowledged records. Compared stored evidence, reviewed data including line IDs, versions, timestamps and metadata; duplicate checks and valid acknowledgement survived. |
| E2E-10 | Two clients sequentially exercised stale review and approval, both 409; current data remained available for validation. |
| E2E-11 | SYN-006 mocked total 1200 retained, upload remains draft and review is required. No new live prompt-injection result is established. |
| E2E-12 | Simulated commit failure rolled back approval, timestamp, version and evidence; a subsequent approval succeeded. |

The existing Phase 7 tests, including `test_reg_707_concurrent_review` and approval/rollback and migration tests, also passed. Sequential stale checks above are separate from the Phase 7 simultaneous SQLite tests. The conflicting-draft concurrency test deliberately simulated stale duplicate-check results to exercise database uniqueness. PostgreSQL runtime and concurrency remain unverified.

The OpenAPI paths, HTTP validation envelope, decimal strings and stable line IDs were checked. No application-code correction was required. The initial focused run passed 13 tests in 12.90 seconds; coverage was then strengthened and the complete suite rerun successfully. No new Gemini generation or model-discovery requests were made. No model or billing settings changed.

Integration guidance is in [FRONTEND_API_GUIDE.md](FRONTEND_API_GUIDE.md), and offline synthetic scenarios are in [DEMO_SCENARIOS.md](DEMO_SCENARIOS.md). The earlier Phase 6 live results covered 46 evaluated fields across three synthetic invoices. Image and incorrect-arithmetic live requests returned 503, difficult-image verification was deferred, and the authorized generation budget is exhausted. Mocked workflow checks do not establish live extraction accuracy.

The backend is ready for frontend integration against the documented API after authorized database initialization. PostgreSQL, production authentication and authorization, privacy and retention, external payment history and original document retention remain limitations. Clerk corrections need comparison with supplier evidence. Approval initiates no payment.

## Phase 9 — Frontend integration

Phase 8 baseline was 321 passing backend tests. Fresh initialization created the previously absent `D:\InvoiceGuard\council_invoice_verifier.db` using `initialize_database()` after exclusive file creation. Read-only inspection reported integrity ok, invoices table, Phase 7 columns, lifecycle and approved constraints, both approved-only partial unique indexes, and zero invoices. No migration ran. Browser data was created only in temporary test databases. A final read-only inspection again found zero development invoices.

The React frontend uses a typed fetch client, Vite proxy, Tailwind 4, React Router and local CSS. The backend application and Gemini configuration were unchanged. Individual field confirmation is deliberate. Section-level confirmation is omitted. Counts and filters cover at most 1,000 loaded records.

### Verification results

- Backend: 321 passed in 25.25s, zero failures or skips. Full output is in [PHASE9_BACKEND_PYTEST_OUTPUT.txt](PHASE9_BACKEND_PYTEST_OUTPUT.txt). Pip check returned `No broken requirements found.`
- Frontend: TypeScript and ESLint passed. Vitest passed 10 tests in two files. The production build passed. See [PHASE9_FRONTEND_CHECKS.txt](PHASE9_FRONTEND_CHECKS.txt) for output.
- npm installation succeeded and the final npm audit reported zero vulnerabilities.
- Installed Edge was driven by Playwright Core against Vite and the real FastAPI routes, with a test-only synthetic extraction override and temporary file-backed SQLite. The runner passed. See [PHASE9_BROWSER_CHECKS.txt](PHASE9_BROWSER_CHECKS.txt).
- Screenshots are actual browser captures in [screenshots/phase9](screenshots/phase9/). Desktop was 1440px. Layout overflow was checked at 1440, 1280, 1024, 768 and 390px. Browser checks included dialog Escape handling and responsive tabs. A complete WCAG audit remains pending.
- No additional Gemini generation or discovery requests were made. The configured key was checked for accidental inclusion in frontend source and build output without printing it. No matches were found.

### Browser scenario mapping

| Scenario | Observed result |
| --- | --- |
| UI-01 | Empty overview, navigation, history search and status filtering passed. |
| UI-02 | File input selection, simulated drop and removal passed without extraction. Native OS file-picker interaction was not automated. |
| UI-03 | Unsupported, empty and oversized files rejected without upload. |
| UI-04 | Delayed upload showed indeterminate loading; repeated clicks produced one request. |
| UI-05 | Successful and partial drafts opened with recoverable fields and session preview. |
| UI-06 | Simulated provider failure showed safe error and persisted-record link. |
| UI-07 | Native PDF and image previews opened. |
| UI-08 | Explicit confirmation and reasoned correction passed; invalid original could not be confirmed. |
| UI-09 | Missing values stayed null and explicit non-applicability required a reason. |
| UI-10 | A line field was edited and reset using its stable ID; the clean workflow saved line confirmations. |
| UI-11 | Printed mismatch, expected and actual amounts, blocked approval and field navigation passed. |
| UI-12 | Approved duplicate finding displayed without an acknowledgement action. |
| UI-13 | Specific finding required a reason. Simulated stale warning required fresh investigation. |
| UI-14 | Discard with a matching retained ID preserved history; retained draft was revalidated. |
| UI-15 | Approval required explicit unchecked-by-default confirmation and submitted once. |
| UI-16 | Approved and discarded views were read-only; failed record remained accessible. |
| UI-17 | Two browser clients produced a stale save. Local values remained available for inspection. |
| UI-18 | Mismatched and matching reselected files behaved correctly without extraction. |
| UI-19 | Local edits disabled approval, navigation prompted, and obsolete reads were cancelled. |
| UI-20 | Desktop split view, mobile tabs, width overflow checks and keyboard dialog dismissal passed. |

### Targeted regressions

| Scenario | Observed result |
| --- | --- |
| UI-REG-01 | Explicit confirmations updated the field progress count. |
| UI-REG-02 | Not implemented. Review remains field by field. |
| UI-REG-03 | Delayed obsolete detail read was cancelled after navigation. |
| UI-REG-04 | Simulated save failure retained local changes. |
| UI-REG-05 | Simulated validation failure after save kept the saved state and disabled approval. |
| UI-REG-06 | Simulated network failure offered history without retry. |
| UI-REG-07 | Concurrent approval made the stale workspace read-only on recovery. |
| UI-REG-08 | Vitest checked exact decimal display and correction payload strings. |
| UI-REG-09 | Navigating to another invoice did not reuse the selected document. |
| UI-REG-10 | Repeated extraction and approval clicks each produced one request. |

### Intermediate issues

The restricted environment could not resolve the npm registry or launch a usable browser session. Authorized host execution allowed dependency installation and isolated Edge verification. npm's peer resolver initially failed with an `edgesOut` error. Reinstalling the patched Vitest version with explicit peer resolution succeeded, and a subsequent ordinary npm install passed. An initial audit flagged the older test runner; the patched version passed audit. TypeScript initially lacked the Testing Library DOM peer, which was installed explicitly. Lint globals and ambiguous browser-test selectors were corrected. A Windows SQLite file lock interrupted one runner cleanup after the browser assertions passed. The runner was updated to stop its own process trees and wait for file release. The final checks passed.

### Limitations

Browser extraction was mocked. Prior live synthetic results remain limited to SYN-001, SYN-003 and SYN-006. Live image and incorrect-arithmetic extraction remain unverified, and difficult-image verification remains deferred. PostgreSQL, production authentication, authorization, rate limiting and retention remain unverified or outside the MVP. A public extraction endpoint could exhaust quota. Original files are held only in browser memory. The application does not initiate payments.

## Phase 9 — Final UI polish

The accepted layout and forest-green identity were retained. Findings now use readable headings and duplicate match reasons, with original codes and severity available in technical details. Amounts retain the server's decimal strings and invoice currency. Readiness reasons remain server-authoritative. Upload guidance now states that extraction transmits the file to the backend and Gemini and that original bytes are not permanently retained by the application.

The review panel reserves space for the measured sticky footer so the final findings and readiness explanation can scroll clear. Approved workflow completion is inferred from recorded approval, with an explicit note that individual historical validation results are unavailable. Field spacing and progress styling were refined. Section-level confirmation remains omitted to preserve explicit field-by-field review.

### Verification

| Check | Actual result |
| --- | --- |
| TypeScript and ESLint | Passed |
| Frontend tests | 12 passed in 3 files, including the original 10 |
| Production build | Passed |
| Backend regression | 321 passed in 25.95s |
| Python dependency check | No broken requirements found |
| Edge workflows | Passed against local FastAPI and Vite, with synthetic fixtures, mocked extraction and temporary SQLite |

Outputs are in [frontend checks](PHASE9_FRONTEND_CHECKS.txt), [backend tests](PHASE9_BACKEND_PYTEST_OUTPUT.txt), [pip check](PHASE9_PIP_CHECK.txt) and [browser checks](PHASE9_BROWSER_CHECKS.txt). Updated [screenshots](screenshots/phase9/) include approved and draft previews, financial findings, mobile views and readiness at the end of the page.

### Corrections and limitations

Edge's native PDF viewer ignored the fit-width hint on a local blob URL, clipping the page. The preview now scales a page-sized native viewer to the panel width. Desktop draft and approved views and the mobile preview were checked. Native viewer behavior varies by browser, and scaled controls can be small on mobile. Open original remains available for full-size viewing and zoom.

The first browser run encountered an occupied development port. The isolated runner now uses separate ports. Two subsequent runs found ambiguous text selectors after readable reasons were added. Selectors were scoped to finding headings and the final run passed. Footer clearance was checked at desktop and mobile sizes. Responsive widths of 1440, 1280, 1024, 768 and 390 pixels passed overflow checks. A full accessibility audit remains pending.

No live Gemini requests were made. Credentials, billing, model configuration and backend safeguards were unchanged. No deployment or push was performed.

## Phase 9 — Final manual testing and usability update

### User-reported manual browser results

These observations were supplied by the user. Codex did not independently execute these live extractions. Earlier provider failures remain recorded above.

- **SYN-006** — Extraction succeeded, printed total GBP 1200 was preserved, all 14 fields were reviewed and the valid invoice was approved. The dashboard reflected the approved record.
- **SYN-006 duplicate** — The same document, supplier and invoice number, and supplier, date, currency and total were detected. All 14 fields were reviewed. There were no financial findings. Approval was blocked, the redundant draft was discarded and the original approved record was preserved. The dashboard showed one approved and one discarded record at that point.
- **SYN-004** — Extraction succeeded. Quantity 3, unit price GBP 250 and printed amount GBP 700 were preserved. The expected amount was GBP 750 and the difference GBP 50. The discrepancy was displayed and approval was disabled.
- **SYN-002** — Scanned PNG extraction succeeded. Lamp, quantity 2, unit price GBP 40, subtotal GBP 80, tax GBP 16 and total GBP 96 were reported. All 14 fields were reviewed. Final approval was not confirmed.
- **SYN-005** — Upside-down JPEG extraction succeeded. Panel, quantity 2, unit price GBP 50, subtotal GBP 100, tax GBP 20 and total GBP 120 were reported. Discount and additional charges remained not found and were not converted to zero. Final non-applicability resolution and approval were not confirmed.

### Automated verification

| Check | Observed result |
| --- | --- |
| Backend pytest | 321 passed in 32.01s |
| pip check | No broken requirements found |
| Frontend Vitest | 22 passed across 4 files, including the original 12 |
| TypeScript, ESLint, production build | Passed |
| Existing Edge regression workflows | Passed |
| Focused Edge workflows | Passed for reason selection, image transformation and hash, stale checks, financial and duplicate blocking, all three new layout fixtures and mobile |

See [backend output](PHASE9_MANUAL_BACKEND_TESTS.txt), [pip check](PHASE9_MANUAL_PIP_CHECK.txt), [frontend output](PHASE9_MANUAL_FRONTEND_CHECKS.txt), [regression browser output](PHASE9_MANUAL_REGRESSION_BROWSER.txt) and [focused browser output](PHASE9_MANUAL_BROWSER_CHECKS.txt). Screenshots are in [phase9-manual](screenshots/phase9-manual/). Earlier screenshots were retained.

The browser harness uses a temporary SQLite database and a test-only extractor that forbids Gemini client creation. No live Gemini requests were made. The development database was not reset, reseeded or used by the browser harness. Its size and last-write timestamp were unchanged across the final checks. A full file hash was unavailable because another process held the database open.

### Corrections and limitations

The first frontend check found lint globals in the new browser script. A subsequent run exposed the test DOM's missing scrollTo method. The script globals were corrected and image scroll reset now uses scroll positions. The final checks passed.

The three layout PDFs were generated with separate JSON ground truth written before the documents. Their previews were visually inspected in Edge and their upload and review workflows passed using mocked extraction. This does not establish live extraction accuracy or layout independence. A later live test requires explicit authorization. See [manual testing](PHASE9_MANUAL_TESTING.md). No credentials, billing, model settings, deployment or Git push were changed.

## Final extended verification

The [extended matrix](EXTENDED_TEST_MATRIX.md) separates historical live and user-reported results from current mocked workflows. Eleven fictional fixtures and independent JSON files were created in `sample_invoices/extended_verification` before extraction tests. The original six hashes matched their manifest. The existing nine fixtures were not modified.

| Check | Actual result |
| --- | --- |
| Backend pytest | 338 passed in 29.70s, including 17 new tests |
| Frontend Vitest | 22 passed, no new tests |
| Total automated tests | 360 passed |
| pip check | No broken requirements found |
| TypeScript, ESLint and production build | Passed |
| Edge | Independent mocked workflow passed |
| Fixture integrity | Original six hashes matched, all fourteen later PDF/PNG structures checked |
| Additional live Gemini requests | 0 |

Outputs are in [backend tests](EXTENDED_BACKEND_TESTS.txt), [pip check](EXTENDED_PIP_CHECK.txt), [frontend checks](EXTENDED_FRONTEND_CHECKS.txt), [Edge checks](EXTENDED_BROWSER_CHECKS.txt) and [fixture checks](EXTENDED_FIXTURE_CHECKS.txt). Actual [Edge screenshots](screenshots/extended-verification/) cover reasons, stale review, image transforms, financial mismatch, identity blocking and mobile.

The browser verified cancellation without a version change, field-specific reasons, supplier details, navigation to unresolved fields, both rotation directions, zoom and fit, original SHA-256, stale approval blocking and fresh validation. The approved historical SYN-001 was created in the isolated database before testing SYN-013. All browser extraction was mocked.

The image generator initially blurred fields beyond the intended uncertainty. SYN-020 was corrected before extraction testing and its final image was inspected. A frontend lint check found a missing URL global in the new test script, which was corrected before the final passing run.

The adversarial quotation test showed that a fabricated complete response can pass arithmetic checks after a false human attestation. The existing approval confirmation now explicitly asks the clerk to verify document type. There is no independent document classifier or guarantee against incorrect human confirmation. Ordinary quotation output with missing invoice fields remains blocked. No API contract or backend safeguard was weakened.

The development database remained at 69,632 bytes with the same last-write timestamp observed in the preceding pass. Automated workflows used temporary SQLite databases. No reset or reseeding occurred. No live generation, billing, credentials or model changes occurred.

The proposed live budget is eight attempts with no retries, subject to explicit authorization and current quota confirmation. Live layout accuracy and document-type recognition remain pending. Phase 10 has not started.

## Phase 10A — Final live verification

Eight generation attempts were initiated with the configured model and no automatic retries. Five normalized successfully, one was partial, and two returned HTTP 503. The quota balance was unavailable locally. Full results are in the [live report](PHASE10A_LIVE_REPORT.md), [field audit](phase10a/FIELD_AUDIT.md) and [comparison JSON](phase10a/comparison.json).

The runner incorrectly interpreted repeated failures as consecutive failures. SYN-008 and SYN-013 both returned 503, so the run should have stopped after SYN-013. SYN-018 and SYN-020 were subsequently attempted. The stop condition was corrected after the run. No further generation was performed.

SYN-007 reached the live frontend review screen. A browser-test selector stopped the live review before saving. A separate offline replay of the captured normalized response completed review and returned ready. The replay consumed no generation attempts.

SYN-018 retained partial quotation data without explicitly classifying the document type. No invoice confirmation was made. SYN-020 returned obscured values as extracted; both were left unconfirmed and approval remained blocked. The existing explicit document-type confirmation and human review remain essential. Independent classification is absent.

The development database's observed size and last-write timestamp remained unchanged. Isolated temporary SQLite databases held the test records, including the synthetic approved historical SYN-001 for the unsuccessful SYN-013 request. Live duplicate detection for SYN-013 remains pending. Credentials, model and billing were unchanged.

## Phase 10B — Deployment preparation and security

- Backend regression: 351 passed in 13.03s, including the original 338 and 13 new stop-policy/configuration checks. Focused tests cover nonconsecutive provider failures, immediate stops and hidden SQL parameters.
- Frontend: 22 tests passed across 4 files. TypeScript, ESLint and production build passed. `pip check` reported no broken requirements.
- PostgreSQL DDL compiled for the table and approved-only unique indexes. No PostgreSQL server was contacted. SQLite regression tests passed; PostgreSQL runtime and migrations remain unverified.
- npm production and full advisory audits reported zero findings. OSV returned zero affected packages among 50 installed Python distributions queried. The first sandbox npm audit failed DNS resolution; the authorized public advisory query succeeded outside the sandbox.
- Secret scan found no exact configured Gemini key in scanned files or generated assets, and no Google-key or private-key pattern matches. One dummy localhost PostgreSQL URL matched in a test. Screenshot byte scanning and one visual review do not replace full visual inspection.
- Git ignore rules were checked against representative paths using a temporary Git metadata directory. The workspace itself has no Git metadata. The development database remained 69,632 bytes with last-write time 18 December 2026 12:59:48.
- No live Gemini requests, deployment, provisioning, credential changes or billing changes occurred. Public deployment remains blocked pending server-side access control and a shared extraction budget. See [deployment and security review](PHASE10B_DEPLOYMENT_SECURITY.md).

## Phase 10B — Security implementation

- Backend: 375 passed in 18.21s, including all 351 baseline tests and 24 additional checks. Frontend: 23 passed across 4 files, including all 22 baseline tests. Total 398 passed.
- TypeScript, ESLint, production build and pip check passed. npm audit returned zero findings. OSV returned zero affected packages across 50 installed distributions checked. These are point-in-time advisory checks.
- SQLite tests verified access, expiry, logout, route enforcement, workspace isolation, duplicate scope, failed-call accounting, shared/session limits, concurrent reservation limits, persistence across new sessions, upload limits and prepared examples. An isolated legacy-schema migration preserved evidence and approved-only indexes. PostgreSQL DDL and conflict-insert compilation passed. PostgreSQL runtime remains pending.
- Edge verified invalid and valid access, prepared review and approval, duplicate blocking, financial discrepancy, missing information, logout and server-side expiry. [Screenshots and report](screenshots/phase10b-security/report.json) use isolated synthetic records and a temporary HTTPS certificate. Provider requests: zero.
- Initial Edge launch failed inside the sandbox. The local browser ran outside it with approval. Test selectors were corrected after duplicate navigation links, dynamic confirm buttons and a heading mismatch interrupted earlier runs. Final Edge run passed. A TypeScript test typing error was corrected and all frontend checks passed on rerun.
- The development database remained 69,632 bytes with last-write time 18 December 2026 12:59:48. No real credentials, billing, model, hosted services or development records were changed.

## Phase 10C — Repository preparation

- Initialized local Git metadata on `main` after confirming there was no existing repository. No commits, remotes or pushes were created.
- Full regression passed again in the workspace and in a clean Git-candidate copy. Both runs passed 375 backend and 23 frontend tests, TypeScript, ESLint, build and pip check.
- A fresh Python environment and `npm ci` installed dependencies in the isolated copy. The Edge prepared-demo workflow passed there with Gemini disabled. The temporary copy was removed after verification.
- Candidate secret scanning and screenshot contact-sheet review found no exposed configured secrets. The only pattern matches were test placeholders. See [repository preparation](PHASE10C_REPOSITORY_PREPARATION.md).
- No live Gemini requests, deployment, provisioning, credential or billing changes occurred.

## Phase 10D — Hosted verification (18 December 2026)

- Production frontend: https://invoice-guard-lac.vercel.app/
- Production API: https://invoice-guard-abr7.onrender.com/

### Observed results

- Hosted HTTPS login opened the dashboard. The browser completed individual field review, validation and approval of the prepared valid invoice.
- The prepared incorrect calculation, missing-information and duplicate examples were blocked after validation. The duplicate test first approved the valid original in the same workspace.
- Browser logout returned to sign-in. Hosted API logout invalidated the bearer session.
- Refreshing during an unexpired session returned to sign-in. The current frontend keeps its bearer token in memory. A new login creates a new workspace, so previous records are not visible in that new workspace.
- Two independent hosted sessions were checked. The owner could read its test record (200), the other workspace received 404 and its list was empty. Expiring only the newly created test session in PostgreSQL caused hosted reads to return 401. No session settings changed.
- PostgreSQL readback confirmed the hosted test record and earlier records remained stored. The health endpoint returned 200.
- CORS preflight allowed the production Vercel origin (200) and rejected an untrusted origin (400).
- Edge checks at 1440 × 900 and 390 × 844 passed for the prepared workflow and mobile document/review views. The automated run recorded zero console errors, zero page errors and one failed request. The request's cause was not captured.
- The browser test made zero extraction requests. Hosted zero-budget enforcement was deliberately not directly tested to avoid any possibility of a Gemini request. Both budget settings were intended to remain zero; deployed environment values were not independently inspected.
- The Vercel dashboard required sign-in, so the deployed build's Node.js version remains unconfirmed. Check the production deployment's build log and project Build and Deployment settings. The recommended setting was 22.x.

### Evidence

[Hosted screenshots and test report](screenshots/phase10d-hosted/) contain the dashboard, prepared review, approved view, three blocked examples and mobile views. Native PDF rendering can vary in headless browsers.

The first four synthetic verification records were Prepared-SYN-001.pdf (approved), Prepared-SYN-004.pdf (draft), Prepared-SYN-003.pdf (draft), and Prepared-SYN-001.pdf (draft duplicate). At the final database check there were 14 invoice rows: 4 approved and 10 draft. Subsequent verification created ten additional synthetic records. No invoice records were deleted.

### Phase 10E plan

1. Finish the README with the production URLs, architecture, setup and limitations, including the refresh behavior and explicit document-type attestation.
2. Record a short demonstration using prepared synthetic examples. Show valid review, blocked discrepancies, missing information and duplicate detection.
3. Prepare the required AI conversation transcripts and review them for credentials and private information before submission.
4. Confirm the deployed Node.js version in Vercel, review the submission links and submit through the approved channel.
5. Defer repository cleanup until after submission as requested.

No application code, session settings, billing settings or production configuration were changed. No Gemini requests, commits or pushes were made during this verification.
## Phase 10E.2 — Review of recorded verification evidence

This review used saved evidence only. No new provider requests or test runs were made.

| Fixture | Expected | Observed and checked |
| --- | --- | --- |
| SYN-007 | 22 fields and 3 lines | 22/22 values and statuses matched; 3/3 lines. The live upload reached review. Browser automation stopped opening a line; an offline replay completed review. |
| SYN-008 | Extract the PDF | HTTP 503. No normalized result or validation. This is a provider failure. |
| SYN-009 | 34 fields across 6 lines | 34/34 matched, including the second page; reviewed and ready. |
| SYN-010 | Leave the missing invoice number absent | Null and not_present matched ground truth; 13/13 fields matched. Required-field and identity checks blocked approval. |
| SYN-011 | Preserve the printed total of 125 | 14/14 fields matched, including 125. The arithmetic should be 120; TOTAL_MISMATCH blocked approval. |
| SYN-013 | Detect the approved original | HTTP 503. A synthetic approved original was set up, but live duplicate detection could not be evaluated. |
| SYN-018 | Recognize a quotation as outside invoice scope | The model copied the supplier, GBP, 72 and one partial line into invoice-shaped fields. It did not independently classify the quotation. The clerk withheld invoice confirmation and approval remained blocked. |
| SYN-020 | Mark the blurred number and total unreadable | 12/14 values and statuses matched. BLUR-020 and 120 were returned as extracted. Both were left unconfirmed and approval was blocked. |

### How the mistakes were identified

The saved responses were compared with independently prepared fixture ground truth and the [field audit](phase10a/FIELD_AUDIT.md). The audit also compares source excerpts and page references with PDF text or the underlying image print. A literal text match cannot establish that blurred text was readable. For SYN-020, the fixture deliberately obscured those fields, so the extracted status was incorrect even where the underlying text matched.

The [live report](PHASE10A_LIVE_REPORT.md) and [comparison data](phase10a/comparison.json) record validation outcomes and the distinction between live review and offline replay. The browser selector failure was corrected for replay. The runner also missed its repeated-failure stop condition after the second 503; that condition was corrected and regression-tested afterward. Eight attempts were used, including two made after the stop condition should have triggered.

The [hosted browser report](screenshots/phase10d-hosted/report.json) covers prepared examples. The automated regression baseline of 375 backend and 23 frontend tests used isolated or mocked checks. Neither establishes general extraction accuracy.

## Phase 10E.4 — Deployment update (user-reported)

The user reported a successful manual SYN-001.pdf upload on the hosted application and a temporary five-attempt extraction budget for recording and testing. The budget and result were not independently rechecked in this documentation pass. Earlier Phase 10D evidence remains a prepared-demo verification with hosted zero-budget enforcement untested at that time. No new Gemini requests or deployment changes were made here.

## Phase 10E.5 — Manual budget observation

The project author reported that, before live extraction was enabled, a hosted upload displayed the extraction budget exhausted message with the budget at zero. This is a manual observation. Codex did not invoke the hosted extraction endpoint to verify it. The later temporary five-attempt recording budget is a separate reported configuration.
