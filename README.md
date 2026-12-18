# The Invoice That Almost Got Paid: Manogna Ganji

InvoiceGuard is a SmartDocs Associate Developer take-home prototype for council invoice review. It combines AI-assisted extraction with deterministic checks and a human approval decision.

![Prepared synthetic review](docs/screenshots/phase10b-security/02-prepared-review.png)

## The problem, in my words

A council can receive an invoice with an incorrect total or a duplicate submission. Manual entry makes those problems easier to miss. A clerk needs to compare the supplier document with the extracted evidence, investigate discrepancies and decide whether approval is appropriate. InvoiceGuard records approval only. It never initiates a payment.

## Questions I asked (and the answers), and questions I'd still ask

The project records working questions about supported formats, currencies, rounding, missing fields, duplicate identity, retention and reviewer authority. No customer answers are recorded as confirmed policy. I would still ask who owns council-wide history, how quotations should be identified, and what evidence is required for unreadable fields. See [questions and assumptions](docs/QUESTIONS_AND_ASSUMPTIONS.md).

## Assumptions I made

The prototype accepts PDF, PNG and JPEG files up to 10 MiB. INR, USD, EUR and GBP are supported with a provisional absolute tolerance of 0.01. Decimal values preserve financial precision. Duplicate checks use file hashes, normalized supplier and invoice number, and possible matches on supplier, date, currency and total. Missing values remain unresolved until reviewed. Optional financial components require explicit non-applicability decisions where appropriate.

Fixtures and demonstrations are synthetic. Demo workspaces have isolated duplicate histories. Approval records a decision after human review and server validation. It does not initiate payment or establish that a supplier was paid.

## What I built and how to run it

```text
Document upload → Gemini extraction → structured evidence → human review
                                                       ↓
                    protected approval ← duplicate and financial checks
```

React, Vite and Tailwind CSS provide the interface. FastAPI and Pydantic handle the API and structured data. SQLAlchemy uses SQLite locally and supports PostgreSQL configuration. Gemini extraction is separate from deterministic validation.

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

Copy the environment example only for a new setup. Keep the resulting file private. The example explicitly enables local development mode. Never expose that mode publicly.

Initialize a new local database from `backend`:

```powershell
Set-Location backend
$code = @'
from pathlib import Path
from sqlalchemy.engine import make_url
from app.config import settings
from app.database import initialize_database
url = make_url(settings.database_url)
assert url.get_backend_name() == "sqlite"
with Path(url.database).open("xb"):
    pass
initialize_database()
'@
$code | & ..\.venv\Scripts\python.exe -
$env:INVOICEGUARD_MODE = "development"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal, from `frontend`:

```powershell
npm.cmd run dev
```

Open [the local interface](http://127.0.0.1:5173) or [API health](http://127.0.0.1:8000/health). On macOS or Linux use `.venv/bin/python` and `npm` with the equivalent commands. Windows is the verified development platform.

For an existing database, stop writers, back it up and follow the [security migration instructions](docs/PHASE10B_DEPLOYMENT_SECURITY.md#configuration-and-migration). Initialization creates missing tables and does not migrate existing schemas.

### Prepared demonstration and access

Open Upload invoice and choose a prepared synthetic example. Review each field, save and validate, then confirm approval when eligible. Load the duplicate after approving the valid example to see the block. The discrepancy and missing-information examples demonstrate blocked readiness. Prepared data makes no Gemini requests.

Production mode requires a backend-only `DEMO_ACCESS_CODE` of at least 16 characters, HTTPS, an initialized database and explicit `ALLOWED_ORIGINS` for a separate frontend. Use a random code and share it privately. Each sign-in creates a new workspace. The token stays in browser memory and expires. Refresh requires sign-in again.

For local production-mode testing, use a trusted local HTTPS certificate with Uvicorn's `--ssl-keyfile` and `--ssl-certfile` options, set `INVOICEGUARD_MODE=production`, configure the code and allow the frontend origin. Set the public HTTPS API origin in `frontend/.env.local` as `VITE_API_BASE_URL`. Never put secrets in Vite variables.

Optional live extraction requires separate authorization, a server-side `GEMINI_API_KEY`, and explicitly configured `EXTRACTION_BUDGET` and `SESSION_EXTRACTION_LIMIT`. Production defaults both to zero. No further live requests are authorized for this project. See [deployment and security](docs/PHASE10B_DEPLOYMENT_SECURITY.md).

### Run checks

From the repository root:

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

## How I checked it works

The latest regression run passed **375 backend tests and 23 frontend tests**, for **398 total**. TypeScript, ESLint, the production build and dependency checks passed. The project includes 20 synthetic invoice fixtures with independent ground truth.

Automated tests use isolated databases and mocked provider responses. They cover financial discrepancies, duplicate blocking, review, approval and security isolation. [Edge security evidence](docs/screenshots/phase10b-security/report.json) records a separate browser workflow using prepared examples.

[Phase 10A live verification](docs/PHASE10A_LIVE_REPORT.md) used eight authorized attempts. Five responses normalized successfully, one was partial and two returned HTTP 503. Multi-page extraction matched the tested fields. A missing invoice number and a printed incorrect total remained blocked. The quotation produced partial invoice-shaped data, and two blurred fields were overconfidently extracted. The live frontend review stopped before saving; an offline replay completed it.

The live runner initially stopped only on consecutive failures. It should have stopped after the second 503, before two subsequent requests. The stop condition was corrected and regression-tested. Extraction accuracy is not guaranteed.

See the [complete verification log](docs/VERIFICATION_LOG.md), [extended test matrix](docs/EXTENDED_TEST_MATRIX.md) and [design decisions](docs/DESIGN_DECISIONS.md).

Repository preparation and publication steps are in [Phase 10C](docs/PHASE10C_REPOSITORY_PREPARATION.md).

## How I used AI tools

I used ChatGPT for iterative planning, requirements and architecture discussions. Codex generated and revised implementation, tests and documentation, ran checks and investigated failures. I supplied requirements, made scope and approval decisions, and reviewed the work through manual observations and staged verification. The code includes AI-generated work. The verification records distinguish automated checks, live provider results and manual review.

AI conversation transcripts: **Pending — add actual transcript links here.**

## What I'd do next with more time

Add independent document classification and improve uncertainty handling. Integrate supplier master data and council-wide duplicate history with individual identities and role-based authorization. Evaluate credit notes, more complex financial structures and broader real-world invoices. Add monitoring, retention controls and operational security. PostgreSQL runtime and hosted HTTPS proxy verification remain release gates. Shared access codes and session-local histories are suitable for a limited demo.

## Demo: <link to a 3–5 minute video>

Video link: **Pending — add the recorded demo URL here.**

Live deployment: **Pending successful deployment verification.**
