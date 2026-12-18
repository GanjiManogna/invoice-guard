# Synthetic demonstration scenarios

These are offline workflow demonstrations using the synthetic mocked extraction in `backend/tests/test_release_e2e.py`. The real API and temporary file-backed SQLite database are exercised. The test outputs are manually constructed from ground truth and are not captured Gemini responses. No live generation is needed to run:

```powershell
Set-Location D:\InvoiceGuard\backend
..\.venv\Scripts\python.exe -m pytest tests\test_release_e2e.py -v
```

Fixtures and ground truth live in `sample_invoices/phase6`. Each scenario starts with an isolated database unless noted. The application has no public replay endpoint. A future interactive offline replay would require separate approval and implementation. The live generation budget is exhausted.

## DEMO-01 — Clean invoice

Use SYN-001.pdf, SIM-001, Example Lantern Supplies, GBP 500 subtotal, 100 tax, zero discount and charges, total 600. Lines are 2 × 100 = 200 and 1 × 300 = 300. Start empty. Upload, inspect draft evidence, confirm fields and lines against the document, validate, then explicitly approve with the current version. Expect 201, review and validation 200, ready, then 200 approved with timestamp. The clean synthetic invoice previously succeeded in live Phase 6 verification. This workflow uses a mock.

## DEMO-02 — Incorrect arithmetic

Use SYN-004.pdf, SIM-004. The printed line is 700 for 3 × 250, with subtotal 700, tax 126 and total 826. Start empty. Upload and confirm the printed values without changing them. Validation shows LINE_AMOUNT_MISMATCH, readiness is blocked and approval returns 409. The record stays draft. Live extraction previously returned 503; the workflow uses mocked printed values.

## DEMO-03 — Approved duplicate

Start with SYN-001.pdf approved as in DEMO-01. Upload it again. A separate draft has the same hash. Review and validate. Show the approved exact-file conflict and reject approval and acknowledgement with 409. The test also exercises different bytes with the same normalized identity. Live Phase 6 verified SYN-001 extraction; this demonstration uses a mock.

## DEMO-04 — Missing information

Use SYN-003.pdf, SIM-003, subtotal and total 100, with tax, discount and charges omitted. Start empty. Upload and show null values with not_present statuses. Attempt false confirmation and observe 422. Optional non-applicability requires an explicit reason and null value; an unresolved mandatory field still blocks approval. The draft stays unapproved. SYN-003 was verified live previously; this workflow uses a mock.

## DEMO-05 — Possible duplicate

Start with a reviewed SYN-001 draft. The test derives a second in-memory synthetic PDF and mock with invoice number SIM-009, retaining vendor, date, GBP and total 600. The hashes differ. Review both, attempt approval, then acknowledge the specific possible-duplicate fingerprint with an investigation reason. Expect 409 before acknowledgement and 200 with the finding still visible afterward. Changing a relevant record or review invalidates the acknowledgement. The derived fixture is mocked and has no live verification.

## DEMO-06 — Redundant draft

Upload SYN-001 twice and review the retained draft. Show the active duplicate conflict. Discard the redundant draft with a reason and retained ID. Expect 200 discarded with evidence, timestamp and history preserved. Approval of the discarded record returns 409. Revalidate the retained draft and approve only if ready. Mocked extraction.

## DEMO-07 — Provider failure

Use SYN-001.pdf with a simulated temporary provider failure. Start empty. Upload returns 503 with a safe error and persisted invoice ID. Retrieve it to show extraction_failed and no invented evidence; approval returns 409. A separate re-upload can succeed in the mock. This is a simulated failure and does not contact Gemini.

## Frontend navigation

Use Overview or All invoices to open a persisted record. Choose Upload invoice, select a synthetic file and explicitly extract. In the review workspace compare the original, confirm each checked field, expand line items and choose Save & validate. Investigate an eligible finding using its reason dialog. Use Discard draft for a redundant record and return to the retained record for validation. Approve requires a verified original and a separate confirmation.

The isolated browser runner exercises these screens with a test-only mocked provider and temporary SQLite database. Run it from `backend` with `..\.venv\Scripts\python.exe tests\run_browser_checks.py` while ports 15173 and 18080 are free. The normal application uses the real Gemini integration and requires authorization for live extraction. Historical successful Phase 6 responses cover SYN-001, SYN-003 and SYN-006. The user later reported successful manual extraction of SYN-002, SYN-004 and SYN-005. No new live verification was performed in Phase 9.

## Extended scenarios

See [the extended matrix](EXTENDED_TEST_MATRIX.md) for SYN-007–020 and their expected and observed results. Run `..\.venv\Scripts\python.exe -m pytest tests\test_extended_verification.py -v` from `backend`. For the independent Edge workflow, run `..\.venv\Scripts\python.exe tests\run_browser_checks.py scripts/extended-check.mjs`. Both use mocked extraction and isolated databases. The browser runner uses ports 18080 and 15173.

The quotation scenario requires the clerk to verify the document type. A fabricated complete extraction can pass deterministic checks if the human attests incorrectly. Credit-note processing remains unsupported.
