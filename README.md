# The Invoice That Almost Got Paid: Manogna Ganji

<p><img src="docs/assets/invoiceguard-mark.svg" width="64" alt="InvoiceGuard shield"></p>

**InvoiceGuard** is a council invoice review prototype built for the SmartDocs Associate Developer — Early Careers challenge. It brings extracted evidence, financial checks and human approval into one workspace.

**[Live application](https://invoice-guard-lac.vercel.app/) · [API](https://invoice-guard-abr7.onrender.com) · [Repository](https://github.com/GanjiManogna/invoice-guard)**

![React, Vite, Tailwind CSS, FastAPI, Gemini, SQLAlchemy and PostgreSQL](docs/assets/technology-badges.svg)

**398 passing automated tests · 20 synthetic fixtures · 4 supported currencies**

## The problem, in my words

A council clerk needs to spot incorrect totals and repeat invoices before approving them. Manual transcription makes this harder. InvoiceGuard extracts evidence for review, checks the numbers and duplicate identity, and requires an explicit human decision. Approval records a decision in the application. It never initiates a payment.

## Questions I asked (and the answers), and questions I'd still ask

I submitted these questions on 16 December. The team has not responded yet.

1. Does the council receive invoices in a single currency and tax format, or should the tool support multiple currencies and formats?
2. What information should determine whether an invoice is a duplicate? Would the combination of supplier and invoice number be sufficient, or should we also compare amounts, dates and previous payment records?
3. Should the clerk be able to correct extracted fields before approval, and should those corrections be recorded for auditing?
4. Are there any restrictions on sending invoice documents to external AI services, considering that they may contain sensitive supplier and financial information?
5. Should approval in this prototype mean marking an invoice as verified for further processing, rather than initiating an actual payment?

I would also ask who owns council-wide duplicate history and how quotations and credit notes should be handled. The [Questions and Assumptions note](docs/QUESTIONS_AND_ASSUMPTIONS.md) records further open questions.

## Assumptions I made

- Supported currencies are INR, USD, EUR and GBP, with a provisional absolute tolerance of 0.01. Monetary calculations use Decimal. Tax-exclusive invoices are the supported case.
- Supplier name and invoice number, file hashes and conservative possible-match checks are provisional duplicate signals. Demo histories are isolated by session.
- Missing information stays unresolved until a clerk reviews it. Optional financial components can be marked not applicable only with a reason. Correcting an extraction error must preserve the supplier's printed amount, including an incorrect one.
- Only synthetic documents should be used. External AI privacy and retention rules remain unconfirmed. The prototype requires explicit document-type confirmation and does not independently classify quotations.

## What I built and how to run it

AI extraction, deterministic validation and explicit human approval are separate responsibilities. Gemini proposes structured evidence. FastAPI validates it with Pydantic, SQLAlchemy persists review records, and server-side checks determine readiness. React, Vite and Tailwind provide the review interface. SQLite is used locally and PostgreSQL in deployment.

### Architecture

![System architecture showing the Vercel frontend, Render API, Gemini extraction, deterministic checks and database options](docs/assets/system-architecture.svg)

![Invoice workflow showing human review, validation, blocked approval and protected human approval](docs/assets/invoice-workflow.svg)

The [live application](https://invoice-guard-lac.vercel.app/) uses the [Render API](https://invoice-guard-abr7.onrender.com) and Supabase PostgreSQL. PostgreSQL runtime and hosted HTTPS workflows were verified. Reviewers can sign in with the demo access code supplied privately. The code is never published here. Free hosting may cold-start, so the first request can take longer.

Choose **Upload invoice** and a prepared synthetic example for the hosted demo. Review fields, save and validate, then confirm approval when eligible. Approve the valid original before loading the duplicate in the same session. Prepared examples make no Gemini calls.

Live extraction is temporarily enabled for recording and testing. The reported budget is **five attempts** and may change before submission. A manual hosted upload of SYN-001.pdf was reported successful. Prepared examples remain available as a fallback.

### Application views

![Local synthetic invoice overview](docs/screenshots/phase9/01-empty-dashboard.png)

*Local mocked dashboard.*

![Synthetic invoice beside its review fields in the local test interface](docs/screenshots/phase9/03-review-workspace.png)

*Local mocked review of a synthetic invoice.*

<details>
<summary>View upload, approval and verification screenshots</summary>

Upload and approval views come from local mocked testing. The remaining views are hosted prepared examples. All use synthetic data.

| Upload | Approved invoice |
| --- | --- |
| ![Local synthetic PDF selected for upload](docs/screenshots/phase9/02-selected-upload.png) | ![Approved read-only synthetic invoice](docs/screenshots/phase9/06-approved-readonly.png) |
| Hosted financial discrepancy | Hosted duplicate block |
| ![Expected GBP 750 versus printed GBP 700](docs/screenshots/phase10d-hosted/04-financial-blocked.png) | ![Previously approved invoice blocks duplicate approval](docs/screenshots/phase10d-hosted/06-duplicate-blocked.png) |
| Hosted mobile review | |
| <img src="docs/screenshots/phase10d-hosted/08-mobile-review.png" width="240" alt="Mobile review view with document and review tabs"> | |

</details>

### Local setup

Use Python 3.12 and Node.js 22.12 or later in the Node 22 line. From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if (-not (Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
Set-Location frontend
npm.cmd ci
Set-Location ..
```

For a **new** local SQLite database, initialize the schema from `backend`. Skip initialization if you already have data. Existing schemas require a backup and the appropriate [migration procedure](docs/PHASE10B_DEPLOYMENT_SECURITY.md#configuration-and-migration).

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -c "from app.config import settings; from sqlalchemy.engine import make_url; from app.database import initialize_database; assert make_url(settings.database_url).get_backend_name() == 'sqlite'; initialize_database()"
$env:INVOICEGUARD_MODE = "development"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal, from `frontend`, run `npm.cmd run dev`. Open [localhost:5173](http://127.0.0.1:5173). Development mode is for loopback use only.

For optional live extraction **locally**, obtain your own authorized Gemini API key from Google AI Studio and set `GEMINI_API_KEY` privately in `backend/.env`. The configured model is `gemini-3.5-flash-lite`. Restart the backend and upload only a synthetic document when you have authorized the provider request and checked quota and billing. Development mode does not enforce the production extraction budget. Never put credentials in Vite variables or commit environment files.

## How I checked it works

The latest recorded regression baseline is **375 backend and 23 frontend tests, 398 total**. TypeScript, ESLint, production build and dependency checks passed. Automated tests used isolated databases and mocked provider responses. [Verification log](docs/VERIFICATION_LOG.md) and [extended test matrix](docs/EXTENDED_TEST_MATRIX.md) contain detailed evidence.

[Live Gemini verification](docs/PHASE10A_LIVE_REPORT.md) used eight authorized attempts. Five normalized successfully, one was partial and two returned HTTP 503. SYN-009 matched six line items, SYN-010 retained a missing invoice number, and SYN-011 preserved the incorrect printed total of 125 and was blocked. A quotation produced partial invoice-shaped data, and two blurred fields were overconfidently extracted. The clerk withheld confirmation. The runner initially missed the repeated-failure stop condition and was corrected afterward. These synthetic results do not establish general accuracy.

In the [live SYN-007 screenshot](docs/phase10a/SYN-007-review-before.png), **0/22** means no fields had been confirmed by a person yet. The separate [ground-truth comparison](docs/phase10a/FIELD_AUDIT.md) found **22/22** matching values and statuses. Live browser automation stopped before saving; an offline replay completed the review.

Manual review and [hosted browser checks](docs/screenshots/phase10d-hosted/report.json) covered prepared approval, blocked arithmetic, missing information and duplicates. The browser run reported no console errors and one failed request whose cause was not captured. Refreshing loses the in-memory session; signing in again creates a separate workspace. PostgreSQL retains earlier records. In a separate manual check before live extraction was enabled, the hosted application displayed the extraction budget exhausted message with the budget set to zero. This observation was reported by the project author.

To rerun the local checks from the repository root:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m pytest
..\.venv\Scripts\python.exe -m pip check
Set-Location ..\frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd test
npm.cmd run build
```

## How I used AI tools

I used ChatGPT for requirements and architecture discussions and Codex for implementation, tests, debugging and documentation. I set the scope, authorized live attempts and reviewed the results. The [live field audit](docs/phase10a/FIELD_AUDIT.md) and verification log distinguish provider output from mocked tests and manual checks.

AI transcripts — **pending**. Add authentic, privacy-reviewed ChatGPT and Codex transcript references here when available.

## What I'd do next with more time

I would add independent document classification, evaluate uncertainty on representative consented documents, and integrate authoritative supplier and council-wide duplicate records. I would also preserve authenticated sessions across page refreshes with appropriate security controls. Individual identities, retention controls and monitoring would be needed for operational use. Shared demo access and session-local history are limited to this prototype.

## Demo: \<link to a 3–5 minute video>

Video — **pending recording and URL**. Repository — [invoice-guard](https://github.com/GanjiManogna/invoice-guard).
