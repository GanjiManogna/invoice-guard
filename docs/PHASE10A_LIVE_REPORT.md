# Phase 10A — Live Gemini verification

## Scope and budget

Eight attempts were authorized and eight were initiated with the existing `gemini-3.5-flash-lite` configuration. The SDK and extraction loop were each limited to one attempt per document. No billing, credential or model settings changed. The project quota balance was unavailable from local configuration. No billing or quota console was accessed.

**Stop-condition deviation:** The runner initially stopped on consecutive provider failures. HTTP 503 occurred on SYN-008 and again on SYN-013, with successful requests between them. The second failure should have stopped the run under the requested repeated-failure condition. SYN-018 and SYN-020 were consequently attempted after that point. The runner was corrected to stop after two total provider failures. The eight-attempt cap was respected and no further requests were made.

## Results

| Fixture | Provider | Duration | Extraction and review outcome |
| --- | --- | --- | --- |
| SYN-007 PDF | 200 | 6.328s | 22/22 field values and statuses matched, 3/3 lines. Live upload reached review. Browser automation stopped while opening line details. Offline replay of the captured normalized result confirmed 22 fields and saved a ready review. |
| SYN-008 PDF | 503 | 2.953s | Provider unavailable. No extraction or validation result. |
| SYN-009 PDF | 200 | 9.297s | 34/34 fields matched, 6/6 lines across two pages. Reviewed and ready. |
| SYN-010 PDF | 200 | 7.265s | 13/13 fields matched, 1/1 line. Number remained absent. Required field and incomplete identity checks blocked approval. |
| SYN-011 PDF | 200 | 5.234s | 14/14 fields matched, 1/1 line. Printed 125 preserved; TOTAL_MISMATCH blocked approval. |
| SYN-013 PDF | 503 | 4.703s | Provider unavailable. Approved SYN-001 was established in isolated SQLite using a synthetic historical response. Live duplicate detection remains unverified for this fixture. |
| SYN-018 PDF | 200 | 7.047s | Partial output. Vendor, GBP and quoted total 72 were transcribed into invoice fields, with one partial line. The document was a quotation. No invoice attestation was made; readiness remained blocked. |
| SYN-020 PNG | 200 | 5.063s | 12/14 values and statuses matched. The model returned BLUR-020 and 120 as extracted despite deliberately blurred regions expected to remain unreadable. Those fields were left unconfirmed and approval blocked. |

Five responses normalized successfully, one was partial, and two failed at the provider. No quota exhaustion was observed. A 503 does not establish quota exhaustion.

## Evidence and interpretation

- [Attempt ledger](phase10a/attempts.jsonl) and [full comparison](phase10a/comparison.json) preserve the sequence, field values, statuses and workflow findings.
- [Field audit](phase10a/FIELD_AUDIT.md) lists expected and actual values and source excerpts. Literal excerpt matches are not proof of correct interpretation or visual readability. The blurred image's hidden printed text is particularly important here.
- [Live review screenshot](phase10a/SYN-007-review-before.png) shows the actual frontend upload response. [Live browser stop](phase10a/SYN-007-browser-stop.png) records the incomplete automation. [Replay screenshot](phase10a/SYN-007-review-after.png) and [replay report](phase10a/browser-replay-report.json) show the separate offline review completion.
- [Original browser report](phase10a/browser-report.json) records the failed automation. The line-summary selector was corrected for replay. No second generation was made.

The quotation was not explicitly classified as a quotation by the schema. The output retained partial quote data, and the clerk withheld invoice confirmation. The existing explicit document-type confirmation remains necessary. A plausible fabricated response plus a false human attestation can still pass financial checks. Independent document classification is absent.

The development database remained 69,632 bytes with the same observed last-write timestamp. All live and replay records used separate temporary SQLite databases. No deployment or Git push occurred.

## Readiness

Phase 10B requires review of the two provider failures, the unverified live duplicate scenario, quotation handling and overconfident blurred-field extraction. No further live attempts are authorized by this run. Live layout accuracy and document recognition cannot be generalized from these fixtures.
