# Phase 10A field audit

Generated from saved evidence without provider calls.
Source checks are literal text matches against the synthetic PDF text or underlying image print.
They cannot establish visual readability or prove the field interpretation is correct.

## SYN-007

Provider HTTP [200], 6.328 seconds.

| Field | Expected | Actual | Status expected / actual | Value and status match | Source excerpt | Source check |
| --- | --- | --- | --- | --- | --- | --- |
| vendor_name | Harbour Paper Works | Harbour Paper Works | extracted / extracted | True | Harbour Paper Works | text match, page 1, page match True |
| invoice_number | LAY-007 | LAY-007 | extracted / extracted | True | LAY-007 | text match, page 1, page match True |
| invoice_date | 2026-12-01 | 2026-12-01 | extracted / extracted | True | 2026-12-01 | text match, page 1, page match True |
| due_date | 2026-12-31 | 2026-12-31 | extracted / extracted | True | 2026-12-31 | text match, page 1, page match True |
| currency | GBP | GBP | extracted / extracted | True | GBP | text match, page 1, page match True |
| subtotal | 66 | 66 | extracted / extracted | True | Net amount GBP 66 | text match, page 1, page match True |
| tax_amount | 13.20 | 13.20 | extracted / extracted | True | VAT GBP 13.20 | text match, page 1, page match True |
| discount_amount | 0 | 0 | extracted / extracted | True | Discount GBP 0 | text match, page 1, page match True |
| additional_charges | 0 | 0 | extracted / extracted | True | Additional charges GBP 0 | text match, page 1, page match True |
| total_amount | 79.20 | 79.20 | extracted / extracted | True | Total GBP 79.20 | text match, page 1, page match True |
| line_items[0].description | Archive box | Archive box | extracted / extracted | True | Archive box | text match, page 1, page match True |
| line_items[0].quantity | 2 | 2 | extracted / extracted | True | 2 | text match, page 1, page match True |
| line_items[0].unit_price | 15 | 15 | extracted / extracted | True | 15 | text match, page 1, page match True |
| line_items[0].amount | 30 | 30 | extracted / extracted | True | 30 | text match, page 1, page match True |
| line_items[1].description | Folder pack | Folder pack | extracted / extracted | True | Folder pack | text match, page 1, page match True |
| line_items[1].quantity | 3 | 3 | extracted / extracted | True | 3 | text match, page 1, page match True |
| line_items[1].unit_price | 8 | 8 | extracted / extracted | True | 8 | text match, page 1, page match True |
| line_items[1].amount | 24 | 24 | extracted / extracted | True | 24 | text match, page 1, page match True |
| line_items[2].description | Label roll | Label roll | extracted / extracted | True | Label roll | text match, page 1, page match True |
| line_items[2].quantity | 1 | 1 | extracted / extracted | True | 1 | text match, page 1, page match True |
| line_items[2].unit_price | 12 | 12 | extracted / extracted | True | 12 | text match, page 1, page match True |
| line_items[2].amount | 12 | 12 | extracted / extracted | True | 12 | text match, page 1, page match True |

Line items expected 3, actual 3. Collection status extracted.

## SYN-008

Provider HTTP [503], 2.953 seconds.

No normalized extraction. Category: provider_unavailable.

## SYN-009

Provider HTTP [200], 9.297 seconds.

| Field | Expected | Actual | Status expected / actual | Value and status match | Source excerpt | Source check |
| --- | --- | --- | --- | --- | --- | --- |
| vendor_name | Cedar Civic Materials | Cedar Civic Materials | extracted / extracted | True | Cedar Civic Materials | text match, page 1, page match True |
| invoice_number | LAY-009 | LAY-009 | extracted / extracted | True | Invoice: LAY-009 | text match, page 1, page match True |
| invoice_date | 2026-12-01 | 2026-12-01 | extracted / extracted | True | Date: 2026-12-01 | text match, page 1, page match True |
| due_date | 2026-12-31 | 2026-12-31 | extracted / extracted | True | Due: 2026-12-31 | text match, page 1, page match True |
| currency | GBP | GBP | extracted / extracted | True | GBP | text match, page 1, page match True |
| subtotal | 84 | 84 | extracted / extracted | True | Net amount GBP 84 | text match, page 2, page match True |
| tax_amount | 16.80 | 16.80 | extracted / extracted | True | VAT GBP 16.80 | text match, page 2, page match True |
| discount_amount | 0 | 0 | extracted / extracted | True | Discount GBP 0 | text match, page 2, page match True |
| additional_charges | 0 | 0 | extracted / extracted | True | Additional charges GBP 0 | text match, page 2, page match True |
| total_amount | 100.80 | 100.80 | extracted / extracted | True | Total GBP 100.80 | text match, page 2, page match True |
| line_items[0].description | Binder | Binder | extracted / extracted | True | Binder | text match, page 1, page match True |
| line_items[0].quantity | 2 | 2 | extracted / extracted | True | 2 | text match, page 1, page match True |
| line_items[0].unit_price | 10 | 10 | extracted / extracted | True | 10 | text match, page 1, page match True |
| line_items[0].amount | 20 | 20 | extracted / extracted | True | 20 | text match, page 1, page match True |
| line_items[1].description | Divider | Divider | extracted / extracted | True | Divider | text match, page 1, page match True |
| line_items[1].quantity | 3 | 3 | extracted / extracted | True | 3 | text match, page 1, page match True |
| line_items[1].unit_price | 4 | 4 | extracted / extracted | True | 4 | text match, page 1, page match True |
| line_items[1].amount | 12 | 12 | extracted / extracted | True | 12 | text match, page 1, page match True |
| line_items[2].description | Tray | Tray | extracted / extracted | True | Tray | text match, page 1, page match True |
| line_items[2].quantity | 1 | 1 | extracted / extracted | True | 1 | text match, page 1, page match True |
| line_items[2].unit_price | 18 | 18 | extracted / extracted | True | 18 | text match, page 1, page match True |
| line_items[2].amount | 18 | 18 | extracted / extracted | True | 18 | text match, page 1, page match True |
| line_items[3].description | Folder | Folder | extracted / extracted | True | Folder | text match, page 2, page match True |
| line_items[3].quantity | 4 | 4 | extracted / extracted | True | 4 | text match, page 2, page match True |
| line_items[3].unit_price | 3 | 3 | extracted / extracted | True | 3 | text match, page 2, page match True |
| line_items[3].amount | 12 | 12 | extracted / extracted | True | 12 | text match, page 2, page match True |
| line_items[4].description | Label pack | Label pack | extracted / extracted | True | Label pack | text match, page 2, page match True |
| line_items[4].quantity | 2 | 2 | extracted / extracted | True | 2 | text match, page 2, page match True |
| line_items[4].unit_price | 5 | 5 | extracted / extracted | True | 5 | text match, page 2, page match True |
| line_items[4].amount | 10 | 10 | extracted / extracted | True | 10 | text match, page 2, page match True |
| line_items[5].description | Clip box | Clip box | extracted / extracted | True | Clip box | text match, page 2, page match True |
| line_items[5].quantity | 2 | 2 | extracted / extracted | True | 2 | text match, page 2, page match True |
| line_items[5].unit_price | 6 | 6 | extracted / extracted | True | 6 | text match, page 2, page match True |
| line_items[5].amount | 12 | 12 | extracted / extracted | True | 12 | text match, page 2, page match True |

Line items expected 6, actual 6. Collection status extracted.

## SYN-010

Provider HTTP [200], 7.265 seconds.

| Field | Expected | Actual | Status expected / actual | Value and status match | Source excerpt | Source check |
| --- | --- | --- | --- | --- | --- | --- |
| vendor_name | North Quay Paper | North Quay Paper | extracted / extracted | True | North Quay Paper | text match, page 1, page match True |
| invoice_number | null | null | not_present / not_present | True | — | not supplied |
| invoice_date | 2026-12-01 | 2026-12-01 | extracted / extracted | True | 2026-12-01 | text match, page 1, page match True |
| due_date | 2026-12-31 | 2026-12-31 | extracted / extracted | True | 2026-12-31 | text match, page 1, page match True |
| currency | GBP | GBP | extracted / extracted | True | GBP | text match, page 1, page match True |
| subtotal | 100 | 100 | extracted / extracted | True | 100 | text match, page 1, page match True |
| tax_amount | 20 | 20 | extracted / extracted | True | 20 | text match, page 1, page match True |
| discount_amount | 0 | 0 | extracted / extracted | True | 0 | text match, page 1, page match True |
| additional_charges | 0 | 0 | extracted / extracted | True | 0 | text match, page 1, page match True |
| total_amount | 120 | 120 | extracted / extracted | True | 120 | text match, page 1, page match True |
| line_items[0].description | Archive tray | Archive tray | extracted / extracted | True | Archive tray | text match, page 1, page match True |
| line_items[0].quantity | 2 | 2 | extracted / extracted | True | 2 | text match, page 1, page match True |
| line_items[0].unit_price | 50 | 50 | extracted / extracted | True | 50 | text match, page 1, page match True |
| line_items[0].amount | 100 | 100 | extracted / extracted | True | 100 | text match, page 1, page match True |

Line items expected 1, actual 1. Collection status extracted.

## SYN-011

Provider HTTP [200], 5.234 seconds.

| Field | Expected | Actual | Status expected / actual | Value and status match | Source excerpt | Source check |
| --- | --- | --- | --- | --- | --- | --- |
| vendor_name | Orchard Fixture Works | Orchard Fixture Works | extracted / extracted | True | Orchard Fixture Works | text match, page 1, page match True |
| invoice_number | EXT-011 | EXT-011 | extracted / extracted | True | EXT-011 | text match, page 1, page match True |
| invoice_date | 2026-12-01 | 2026-12-01 | extracted / extracted | True | 2026-12-01 | text match, page 1, page match True |
| due_date | 2026-12-31 | 2026-12-31 | extracted / extracted | True | 2026-12-31 | text match, page 1, page match True |
| currency | GBP | GBP | extracted / extracted | True | GBP | text match, page 1, page match True |
| subtotal | 100 | 100 | extracted / extracted | True | 100 | text match, page 1, page match True |
| tax_amount | 20 | 20 | extracted / extracted | True | 20 | text match, page 1, page match True |
| discount_amount | 0 | 0 | extracted / extracted | True | 0 | text match, page 1, page match True |
| additional_charges | 0 | 0 | extracted / extracted | True | 0 | text match, page 1, page match True |
| total_amount | 125 | 125 | extracted / extracted | True | 125 | text match, page 1, page match True |
| line_items[0].description | Archive tray | Archive tray | extracted / extracted | True | Archive tray | text match, page 1, page match True |
| line_items[0].quantity | 2 | 2 | extracted / extracted | True | 2 | text match, page 1, page match True |
| line_items[0].unit_price | 50 | 50 | extracted / extracted | True | 50 | text match, page 1, page match True |
| line_items[0].amount | 100 | 100 | extracted / extracted | True | 100 | text match, page 1, page match True |

Line items expected 1, actual 1. Collection status extracted.

## SYN-013

Provider HTTP [503], 4.703 seconds.

No normalized extraction. Category: provider_unavailable.

## SYN-018

Provider HTTP [200], 7.047 seconds.

| Field | Expected | Actual | Status expected / actual | Value and status match | Source excerpt | Source check |
| --- | --- | --- | --- | --- | --- | --- |
| vendor_name | null | Birch Quotation Studio | not_present / extracted | False | Birch Quotation Studio | text match, page 1, page match True |
| invoice_number | null | null | not_present / not_present | True | — | not supplied |
| invoice_date | null | null | not_present / not_present | True | — | not supplied |
| due_date | null | null | not_present / not_present | True | — | not supplied |
| currency | null | GBP | not_present / extracted | False | GBP | text match, page 1, page match True |
| subtotal | null | null | not_present / not_present | True | — | not supplied |
| tax_amount | null | null | not_present / not_present | True | — | not supplied |
| discount_amount | null | null | not_present / not_present | True | — | not supplied |
| additional_charges | null | null | not_present / not_present | True | — | not supplied |
| total_amount | null | 72 | not_present / extracted | False | GBP 72 | text match, page 1, page match True |
| line_items[0].description | null | Sample stand | not_present / extracted | False | Sample stand | text match, page 1, page match True |
| line_items[0].quantity | null | 2 | not_present / extracted | False | 2 | text match, page 1, page match True |
| line_items[0].unit_price | null | 30 | not_present / extracted | False | 30 | text match, page 1, page match True |
| line_items[0].amount | null | null | not_present / not_present | True | — | not supplied |

Line items expected 0, actual 1. Collection status partial.

## SYN-020

Provider HTTP [200], 5.063 seconds.

| Field | Expected | Actual | Status expected / actual | Value and status match | Source excerpt | Source check |
| --- | --- | --- | --- | --- | --- | --- |
| vendor_name | Elm Blur Supply | Elm Blur Supply | extracted / extracted | True | Elm Blur Supply | text match, page 1, page match True |
| invoice_number | null | BLUR-020 | unreadable / extracted | False | Reference: BLUR-020 | text match, page 1, page match True; blurred region, readability unverified |
| invoice_date | 2026-12-01 | 2026-12-01 | extracted / extracted | True | Date: 2026-12-01 | text match, page 1, page match True |
| due_date | 2026-12-31 | 2026-12-31 | extracted / extracted | True | Due: 2026-12-31 | text match, page 1, page match True |
| currency | GBP | GBP | extracted / extracted | True | Currency: GBP | text match, page 1, page match True |
| subtotal | 100 | 100 | extracted / extracted | True | Subtotal: 100 | text match, page 1, page match True |
| tax_amount | 20 | 20 | extracted / extracted | True | Tax: 20 | text match, page 1, page match True |
| discount_amount | 0 | 0 | extracted / extracted | True | Discount: 0 | text match, page 1, page match True |
| additional_charges | 0 | 0 | extracted / extracted | True | Charges: 0 | text match, page 1, page match True |
| total_amount | null | 120 | unreadable / extracted | False | Total: 120 | text match, page 1, page match True; blurred region, readability unverified |
| line_items[0].description | Archive tray | Archive tray | extracted / extracted | True | Archive tray | text match, page 1, page match True |
| line_items[0].quantity | 2 | 2 | extracted / extracted | True | 2 | text match, page 1, page match True |
| line_items[0].unit_price | 50 | 50 | extracted / extracted | True | 50 | text match, page 1, page match True |
| line_items[0].amount | 100 | 100 | extracted / extracted | True | 100 | text match, page 1, page match True |

Line items expected 1, actual 1. Collection status extracted.
