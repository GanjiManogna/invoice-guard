# Phase 9 manual usability checks

Use the isolated mock server for these checks. It uses a temporary SQLite database and cannot call Gemini. Do not upload real documents.

In PowerShell terminal 1, start the test API.

```powershell
Set-Location D:\InvoiceGuard\backend
$env:INVOICEGUARD_BROWSER_DB_DIR = [System.IO.Directory]::CreateTempSubdirectory('invoiceguard-manual-').FullName
..\.venv\Scripts\python.exe -m uvicorn browser_harness:app --app-dir tests --host 127.0.0.1 --port 18080
```

In terminal 2, start the frontend against that API.

```powershell
Set-Location D:\InvoiceGuard\frontend
$env:INVOICEGUARD_API_PROXY = 'http://127.0.0.1:18080'
npm.cmd run dev -- --port 15173
```

Open http://127.0.0.1:15173. If either port is occupied, stop the conflicting server or use a free port and update the proxy accordingly.

1. Upload `sample_invoices\phase6\SYN-003.pdf`. Select Extract invoice. Open Discard draft, check that no reason or retained invoice is selected, choose Other reason and confirm submission stays disabled until an explanation is entered. Cancel and verify the draft remains.
2. Open Tax → Not applicable. Read the missing-tax warning. Select supplier confirmation and verify that supporting details are required. Cancel, or enter fictional details and save the field. The original value remains missing.
3. Confirm a field. Check the local count, stale indicators, disabled approval and prominent Save & validate. Save and validate, then check the refreshed findings and readiness.
4. Upload `sample_invoices\phase6\SYN-005.jpg`. Rotate twice, zoom in, scroll, fit to view and reset. Open original and compare the unchanged file. On a narrow window use the Document and Review tabs.
5. Upload `sample_invoices\phase6\SYN-004.pdf`, confirm the fields and save and validate. Check the printed GBP 700 against the expected GBP 750 and the disabled approval action.
6. Upload `sample_invoices\phase6\SYN-001.pdf`, explicitly review all fields, save and validate, and confirm approval. Upload the same file again, review and validate, then inspect duplicate blocking. Discard the redundant draft with a reason and optionally select the matching record.
7. Preview the PDFs in `sample_invoices\phase9_layouts`. For SYN-009 use the native PDF page controls to inspect the continuation and totals. Compare each printed value and line with its matching JSON ground truth. These mock results exercise the UI only.

Stop both servers with Ctrl+C. The temporary database is outside the development database. Remove the temporary directory when finished if desired, after stopping the server and checking its path.

## Later live verification

After explicit authorization for live requests, use the normal backend and upload each synthetic layout once. Compare every extracted field, line, status and source evidence against its JSON ground truth. Record failures and durations without changing ground truth. Mock results do not establish Gemini layout independence.
