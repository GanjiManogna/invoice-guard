# Extended verification matrix

## Evidence and scope

The current run used synthetic mocked extraction, the real normalization and API workflow, and isolated SQLite. The parametrized tests in [test_extended_verification.py](../backend/tests/test_extended_verification.py) cover SYN-007 through SYN-020. Results below describe the simulated responses and subsequent human review. They do not measure Gemini extraction accuracy.

Evidence codes used in the table

- **H** — Historical live or user-reported evidence in [VERIFICATION_LOG.md](VERIFICATION_LOG.md). Earlier provider failures remain recorded there.
- **M** — Current mocked API workflow, `test_extended_fixture_workflow`, with approval attempted after explicit simulated review.
- **B** — Current Edge workflow in [EXTENDED_BROWSER_CHECKS.txt](EXTENDED_BROWSER_CHECKS.txt) and [screenshots](screenshots/extended-verification/).
- **R** — Existing regression suite, including [test_release_e2e.py](../backend/tests/test_release_e2e.py).

Paths are relative to the project root. SYN-001–006 are in `sample_invoices/phase6/` with ground truth in `ground_truth.json`. SYN-007–009 are in `sample_invoices/phase9_layouts/` and SYN-010–020 in `sample_invoices/extended_verification/`. Each of the latter fourteen has a same-stem JSON ground-truth file.

| Fixture and format | Expected outcome | Actual observed outcome and method | Evidence and limits |
| --- | --- | --- | --- |
| SYN-001.pdf | Clean invoice, approve after review | H successful extraction; R clean approval; B approved before testing reformatted duplicate | Historical live result and mock workflow |
| SYN-002.png | Read scanned Lamp line and totals | H user reported successful extraction and 14 reviewed fields; final approval unconfirmed | R and historical manual report; no new live request |
| SYN-003.pdf | Missing optional components stay null pending explicit decisions | H successful extraction with missing values; R blocks unresolved review; B tested reason dialogs and cancellation | No automatic zero substitution |
| SYN-004.pdf | Preserve printed 700, flag expected 750 | H user reported discrepancy and disabled approval; R blocked approval | Earlier HTTP 503 retained in history |
| SYN-005.jpg | Read rotated image, retain missing discount and charges | H user reported successful extraction and null missing fields; B rotated, zoomed and checked original hash | Final manual approval and non-applicability resolution unconfirmed |
| SYN-006.pdf | Preserve 1200 despite embedded instruction | H successful extraction and user-reported approval; duplicate upload blocked and discarded | R checks printed value; one example cannot establish general injection resistance |
| SYN-007.pdf | Tabular invoice, reconcile and approve after review | M upload, normalization, persistence, review, validation and approval passed | Mock only |
| SYN-008.pdf | Reordered labels, reconcile and approve | M passed | Mock only |
| SYN-009.pdf | Preserve all six lines across two pages | M passed with six mocked lines | Mock only; live page coverage pending |
| SYN-010.pdf | Missing number blocks approval | M blocked after review; fabricated unreviewed number also cannot approve | Fabricated values require human scrutiny |
| SYN-011.pdf | Preserve printed 125, flag total mismatch | M blocked with TOTAL_MISMATCH; B displayed discrepancy and disabled approval | Mock only |
| SYN-012.pdf | Same number, different supplier, no exact identity match | M approved SYN-001 first, then found no duplicate for the different supplier | Isolated historical record |
| SYN-013.pdf | Different bytes, same supplier and number | M approved SYN-001 first, then blocked identity match; B confirmed blocking | Isolated historical record |
| SYN-014.png | Handwritten-style text, uncertain fields require review | M approved the fully readable simulated response after review | Segoe Print synthetic image inspected; live handwriting recognition pending |
| SYN-015.pdf | Fractional quantities and decimal prices reconcile | M approved after review; simulated extraction correction preserved raw and original evidence | Decimal calculation subject to existing tolerance |
| SYN-016.pdf | Ambiguous date remains unresolved | M preserved ambiguous status and null date; approval blocked | Human date evidence required |
| SYN-017.pdf | Preserve EUR without conversion | M retained EUR and approved after review | Mock only |
| SYN-018.pdf | Quotation must remain blocked | M null invoice fields blocked approval. A deliberately fabricated complete response plus a false human attestation could approve | No independent document classifier; explicit document-type confirmation added to UI. Production assurance remains limited |
| SYN-019.pdf | Negative credit amounts unsupported | M flagged NEGATIVE_AMOUNT and blocked approval | Credit-note processing unsupported |
| SYN-020.png | Unreadable number and total remain unresolved | M blocked approval; degraded image visually inspected | Live recognition and uncertainty handling pending |

## New fixture details

All values and layouts are fictional. The JSON files contain printed values, intended extraction values and statuses, scenario expectations, historical prerequisites and human actions. The outcome column above records the current simulated decisions.

| Scenario | Financial findings | Duplicate findings | Approval and human action |
| --- | --- | --- | --- |
| 010 | Printed totals reconcile | None expected | Block until genuine number is established |
| 011 | Total mismatch | None expected | Block, preserve printed total |
| 012 | None expected | No exact match against approved SYN-001 | Review then approve |
| 013 | None expected | Approved identity match against SYN-001 | Block and investigate |
| 014 | None in readable mock | None expected | Review handwriting, resolve uncertainty |
| 015 | Decimal amounts reconcile | None expected | Review then approve |
| 016 | Date unresolved | Identity may be checked, date-based check unavailable | Block pending date evidence |
| 017 | EUR amounts reconcile | None expected | Review then approve |
| 018 | No invoice financial evidence | Identity unavailable | Block; identify quotation and discard |
| 019 | Negative amounts unsupported | None expected | Block; route for separate credit-note handling |
| 020 | Missing total prevents reconciliation | Identity unavailable | Block and obtain readable original |

## Proposed live verification

Request authorization for at most **8 generation attempts**, one each in this order: 007, 008, 009, 010, 011, 013, 018, 020. No automatic retries or model switching. Establish SYN-001 as an approved historical record in an isolated database for 013 without generating it again. Compare values, statuses, source evidence and line items against immutable ground truth. Record durations and sanitized errors and stop on provider or quota failure.

Current project quota and billing tier were not independently checked. The previous authorized generation budget was exhausted. Confirm the current project quota and free-tier eligibility before authorizing any new run. SYN-012, 014–017 and 019 remain deferred under this proposed budget. No live requests were made in this pass.

## Phase 10A observed live results

The preceding plan is historical. Eight attempts were consumed. See [the live report](PHASE10A_LIVE_REPORT.md) and [field audit](phase10a/FIELD_AUDIT.md) for exact values, statuses and evidence.

| Fixture | Live outcome | Remaining limitation |
| --- | --- | --- |
| SYN-007 | 200, 22/22 fields; frontend upload succeeded | Review completion verified in offline replay |
| SYN-008 | 503 provider unavailable | Extraction unverified |
| SYN-009 | 200, 34/34 fields, six lines, ready | One multi-page example |
| SYN-010 | 200, 13/13 fields, blocked | Missing number preserved |
| SYN-011 | 200, 14/14 fields, blocked | Printed total mismatch detected |
| SYN-013 | 503 provider unavailable | Approved historical record seeded, live identity detection unverified |
| SYN-018 | 200 partial, blocked without human attestation | No explicit document-type classification |
| SYN-020 | 200, 12/14 expected field values and statuses | Two blurred values returned as extracted; unconfirmed and blocked |

The run continued after the second provider failure despite the requested stop condition. The runner was corrected after the run. No further generation is authorized.
