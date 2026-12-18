# Phase 10B — Deployment preparation and security

## Security implementation

The assessment below is retained as historical evidence. The approved implementation adds production demo access, persistent workspace isolation and budget reservations. No deployment or live Gemini verification has occurred. PostgreSQL runtime verification remains pending.

### Access and isolation

Production is the default. Set a random, high-entropy `DEMO_ACCESS_CODE` of at least 16 characters in the backend secret store. The login endpoint compares SHA-256 digests in constant time and limits all login attempts through a database-backed minute window. Each successful sign-in creates a random 256-bit bearer token and a new workspace. Only the token hash is stored in the database. The browser keeps the token in memory, sends it in the Authorization header, and clears it on expiry or logout. Refresh requires sign-in again and creates a new workspace. Logout revokes the token server-side when the request succeeds. A failed logout request leaves the server token valid until expiry.

The bearer design avoids cross-origin cookies and cookie-based CSRF. A stolen token can be used until expiry or revocation. Protect the frontend against script injection, use HTTPS, and never place tokens in URLs, storage or logs. Production rejects non-HTTPS requests and missing access-code configuration. Configure the hosting proxy and Uvicorn to trust only the actual ingress proxy; verify the ASGI HTTPS scheme on the host. Do not trust arbitrary forwarded headers. CORS remains an explicit origin allowlist. Local development bypasses authentication only when `INVOICEGUARD_MODE=development` is explicitly configured.

All invoice routes require the workspace dependency. ORM invoice reads are scoped to the session workspace, including duplicate matching. Creation assigns the workspace server-side. Approved-only unique indexes include workspace identity. Existing records belong to the local workspace. This isolation is for demonstrations and does not represent a council-wide duplicate history.

### Extraction and upload policy

The production budget is a durable lifetime counter in the application database. `EXTRACTION_BUDGET` and `SESSION_EXTRACTION_LIMIT` default to zero. Each accepted extraction reserves one attempt in a transaction before invoking Gemini. Failed calls remain charged to the budget. Production forces one SDK and application attempt, so retries cannot bypass the reservation. A reservation also checks the per-session minute rate and a shared concurrency lease. Leases expire after the provider timeout plus 30 seconds if a process dies. Counters survive process restarts and are never reset automatically. A reservation can be consumed even if the process fails before sending the request. Budget increases require explicit approval and an operator decision.

The request-body middleware caps multipart streams at the file limit plus 64 KiB overhead. The existing file-size, extension, MIME and signature checks remain in place. Login bodies are limited to 4 KiB. Signatures do not prove a document is safe. Configure upstream connection, rate and body limits for public hosting, since application limits cannot prevent all network-level exhaustion. The global login limit can temporarily lock out reviewers during an attack.

### Prepared examples

The upload screen offers labelled prepared synthetic examples using bundled SYN-001, SYN-004 and SYN-003 documents and deterministic prepared data. The duplicate example repeats SYN-001. Review and approval follow the normal workflow. Approve the valid example before loading the duplicate to see an approved match. Document bytes are served only through the protected demo route and verified by hash in the browser. No provider call is made. Prepared data is not new Gemini evidence.

### Configuration and migration

Required production settings are `INVOICEGUARD_MODE=production`, a secret `DEMO_ACCESS_CODE`, a dedicated `DATABASE_URL`, and exact `ALLOWED_ORIGINS` as a JSON array. Set public `VITE_API_BASE_URL` at build time. Optional settings include `SESSION_TTL_SECONDS`, `LOGIN_ATTEMPTS_PER_MINUTE`, `EXTRACTION_BUDGET`, `SESSION_EXTRACTION_LIMIT`, `EXTRACTION_REQUESTS_PER_MINUTE`, `MAX_CONCURRENT_EXTRACTIONS`, `MAX_UPLOAD_SIZE_MB` and `GEMINI_TIMEOUT_SECONDS`. Leave extraction budgets at zero and the provider key absent for the offline demo. `GEMINI_API_KEY` is server-only if separately authorized later. Retain the existing model setting.

Back up and stop writers before migrating. The migration adds workspace ownership with the existing records assigned to `local`, replaces approved-only unique indexes with workspace-scoped equivalents, and creates security tables. It checks recognized columns and index definitions and runs in a transaction. It refuses unknown schemas. Test a copy first. For an empty database use `initialize_database()`. For an existing current-schema database, use `python scripts/migrate_demo_security.py --database-url-env DATABASE_URL` from `backend` with the intended URL securely set in the process environment. The script never reads the URL from command-line arguments. Restore the verified backup if rollback is required. Do not run against the development database without explicit approval. PostgreSQL SQL compilation and runtime are separate checks, and a real PostgreSQL migration and concurrency test are mandatory before release.

### Reviewer and account setup

After approval, create free-tier accounts and a dedicated Supabase project without enabling paid services. Initialize the empty database from a trusted machine using its secure connection settings. Create the Render Free service with production mode, the secret access code, database URL and zero budgets. Configure the final Vercel origin in `ALLOWED_ORIGINS`. Create the Vercel project with root `frontend`, build `npm run build`, output `dist`, and the public API origin. Verify HTTPS, unauthorized access denial and isolation. Send the access code privately to reviewers. Each login starts a fresh workspace. The deployment sequence remains subject to explicit deployment approval.

### Remaining limitations

No external PostgreSQL runtime or hosted proxy has been verified. Expired workspaces remain in the database until an operator applies an approved retention policy. A shared access code grants entry to any holder, and there is no individual identity or per-person revocation. Memory-only tokens can be stolen by compromised frontend code. Public deployment requires a security review of hosting limits, TLS and database backups.

### Manual setup after release approval

1. Create a Supabase Free organization and dedicated project. In the Connect dialog, copy the session-pooler connection parameters if IPv4 is required. Use a least-privilege application role, URL-encode its password and require TLS. Initialize an empty database from a trusted machine, then verify PostgreSQL migrations and concurrent reservations on a disposable database.
2. Generate a long random access code in a password manager. Keep it in the Render secret settings and share it privately with reviewers. Leave Gemini credentials unset and both extraction budgets at zero for the prepared demo.
3. In Render, create a Free Web Service from the approved repository. Set root to `backend`, build to `pip install -r requirements.txt`, start to `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, and health path to `/health`. Set production mode, database URL, access code and the exact frontend origin. Verify the trusted ingress reports HTTPS correctly.
4. In Vercel, import the approved repository with root `frontend`, Vite preset, build `npm run build` and output `dist`. Set `VITE_API_BASE_URL` to the Render HTTPS origin. Update Render's allowlist with the final Vercel origin if necessary.
5. Verify unauthenticated denial, isolated workspaces, prepared review and logout over the hosted URLs. Check usage limits and logs. Share access only after acceptance. No account or service was created during this implementation.

Preparation only. No services were provisioned, deployed or connected to a production database. No live Gemini calls were made. **Do not publish the current API.** Reviewer access controls and a shared extraction budget remain unimplemented.

## Proposed architecture and costs

Use Vercel Hobby for the Vite static frontend, Render Free for FastAPI and Supabase Free for a dedicated PostgreSQL database, subject to provider terms and approval. No paid resources are required for a small demo within allowances. This is a non-commercial personal take-home demo only if eligible under Vercel's terms. Confirm eligibility before creating an account. No cost guarantee applies to usage beyond allowances or Gemini billing.

- [Vercel Hobby](https://vercel.com/docs/plans/hobby) is free, personal/non-commercial only, with 1 million included edge requests. Limits can interrupt service. [Terms](https://vercel.com/legal/terms).
- [Render Free](https://render.com/docs/free) provides 750 instance hours per workspace per month. Services sleep after 15 minutes idle and typically take about a minute to wake. Local storage is ephemeral. Outbound bandwidth and build overages can incur charges with a payment method; high external database/API traffic can trigger suspension. Do not add payment details or upgrade without approval. Render recommends free instances for demos rather than production.
- [Supabase Free](https://supabase.com/pricing) includes 500 MB database storage and 5 GB egress, with two active free projects. Inactive projects may pause after a week. Automatic backups and point-in-time recovery are not included. Pro starts at $25/month and is not authorized. Keep a separate backup plan.
- Render's free PostgreSQL expires after 30 days, so it is less suitable for a persistent reviewer demo. [Render limitations](https://render.com/docs/free).

Provider documentation reviewed 18 December 2026. Recheck plans and terms before deployment.

## Security findings

| Severity | Observation and release action |
| --- | --- |
| Critical | `/api/invoices` and detail, review, validate, warning resolution, discard and approve routes have no authentication or record authorization. Anyone reaching the service can read or mutate records. Block public deployment until server enforcement is tested. |
| Critical | Upload extraction is anonymous and has no shared request budget or rate limiter. SDK retries are disabled, but the application can make up to two attempts by default. A per-request limit cannot protect a shared quota. Add a server-side atomic budget and rate limits before enabling live extraction. |
| High | Multipart parsing occurs before the endpoint's 10 MB read limit. The endpoint checks size, extension, declared MIME and file signatures, but a large request can reach the parser first. Enforce a request-body cap at the edge or in ASGI before parsing, with multipart overhead accounted for. Signature checks do not establish document safety. |
| High | The application cannot independently classify quotations and may overstate blurred fields. Preserve explicit document-type attestation and human review. Use synthetic documents only; do not treat extraction or arithmetic as approval. |
| Medium | CORS previously had no cross-origin configuration. Explicit allowlisted origins are now opt-in, with no wildcard or credential cookies. CORS is not authorization. Disable public API docs if desired after protection is in place. |
| Medium | Public deployment needs a reproducible Python dependency lock and a tested PostgreSQL migration/runtime path. Current requirements are unpinned. `create_all` only initializes empty databases and does not migrate existing schemas. |
| Low | FastAPI debugging is disabled. Error handlers return generic messages; workflow errors include intended user-facing details. SQLAlchemy now hides bound parameters and settings hide validation inputs. Uvicorn access logs can contain record IDs. Unhandled tracebacks may still contain sensitive details. Do not log request bodies, credentials, database URLs or raw provider exceptions. Restrict log access and retention. |

Secret review scanned repository files and generated frontend assets, excluding local environment files, databases, archives and dependency directories. No exact configured Gemini key appeared in scanned bytes. No Google-key or private-key patterns matched. One PostgreSQL credential-pattern match was the dummy localhost URL in `test_database.py`. The configured key was never printed. The scan covered screenshot bytes and a visual review of the live review screenshot; it is not OCR or a guarantee that every image is safe. Review all screenshots and historical evidence before sharing. Local `.env` remains excluded. No Git repository exists in this workspace, so a staged-file audit was unavailable.

The frontend contains only a public API URL setting. The production bundle was scanned along with source. The npm advisory audit reported zero findings; OSV returned no affected packages among 50 installed Python distributions queried. These point-in-time checks do not prove absence of vulnerabilities. `pip check` checks dependency compatibility only.

## Proposed reviewer access — approval required

Keep the public landing page informational. For a small reviewer group, use an expiring reviewer invitation exchanged over HTTPS for a short-lived server-signed bearer session. Keep the token in memory and require sign-in again on refresh. Store signing secrets only on the server, rotate them and support revocation. Scope records to the reviewer or isolated demo workspace. Enforce authentication and ownership on every history and mutation route, including extraction and approval. Use constant-time secret comparison and rate-limit the login exchange. Do not expose secrets through Vite variables.

Default live extraction to disabled. Prefer a clearly labelled, isolated pre-extracted synthetic demo. If live extraction is later explicitly enabled, reserve each generation attempt atomically in PostgreSQL before calling the provider, including failures and retries. Set a finite global budget, per-reviewer rate limit, concurrency cap and maximum upload size. Reject when the budget store is unavailable. Allow only approved synthetic fixture hashes for the public demo. Prevent SDK retries and count any application retry against the same budget. Return safe errors and avoid automatic retry on quota or provider failures. Test unauthenticated and cross-reviewer access, concurrent reservations, expiry, revocation and disabled extraction before deployment. This design is a proposal for approval, not an implemented safeguard.

## Configuration and database

`APP_NAME` defaults to InvoiceGuard. `DATABASE_URL` defaults to local SQLite. `GEMINI_API_KEY` is server-only. `GEMINI_MODEL` retains the existing default. `GEMINI_TIMEOUT_SECONDS`, `GEMINI_MAX_ATTEMPTS` and `MAX_UPLOAD_SIZE_MB` control provider timeout, attempts per request and file size. `ALLOWED_ORIGINS` is a JSON array of exact origins, for example `["https://review.example.com"]`. No trailing slash or wildcard. `VITE_API_BASE_URL` is the public HTTPS API origin, set at frontend build time. Never prefix secrets with `VITE_`.

Use a dedicated least-privilege PostgreSQL role and an encrypted connection with `sslmode=require` or stricter verification where supported. SQLAlchemy converts `postgresql://` to `postgresql+psycopg://`. [Supabase connection options](https://supabase.com/docs/guides/database/connecting-to-postgres) include a direct IPv6 endpoint and a shared session pooler on port 5432 for IPv4. Copy the actual connection parameters from the dashboard and URL-encode passwords. Do not use transaction pooling without checking driver prepared-statement compatibility.

SQLite tests cover lifecycle, transactions and approved-only uniqueness. Offline PostgreSQL dialect compilation checks the table and both partial unique indexes with `WHERE status = 'approved'`. The version column supports optimistic concurrency; approval flush catches uniqueness conflicts and request handlers roll back. PostgreSQL serialization/deadlock errors map to a retryable busy response. PostgreSQL runtime concurrency, timezone and driver behaviour remain unverified. The Phase 7 migration is SQLite-only. For a new empty PostgreSQL database, explicitly run `python -c "from app.database import initialize_database; initialize_database()"` with the intended URL set securely. Existing databases require a reviewed migration and backup; `create_all` will not upgrade them. Do not point these commands at the development database.

`render.yaml` specifies a free service, manual deploy triggers, build/start commands and `/health`. `frontend/vercel.json` provides SPA routing. The health route is shallow and does not establish database or Gemini availability. Startup command is `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Free Render lacks shell access, so initialize the new database from a trusted machine before service creation using the securely supplied connection. Keep secrets in hosting environment settings.

## Reliability and evidence

Warm the service with a normal health request before a scheduled review and allow for cold start. If Gemini returns 503 or quota is exhausted, show the safe error and stop; inspect history before any manual retry. No further live attempts are authorized. Use a separately labelled offline walkthrough with existing synthetic fixtures and captured or mocked responses in an isolated local database. Preserve original extraction evidence and label replay as replay. If hosting is unavailable, run the same walkthrough locally. Quotation recognition, overconfident blurred fields, live duplicate verification and incomplete live frontend review remain limitations from [Phase 10A](PHASE10A_LIVE_REPORT.md).

## Manual setup and Phase 10D sequence

1. After approval, confirm Vercel eligibility and free plans, create accounts with no paid upgrades, and confirm usage limits. Do not connect repositories or create services yet.
2. Complete Phase 10C access controls and offline security tests first. Pin dependencies and review the commit candidate list with `git status --ignored` once a repository exists. Confirm no secrets or private evidence are staged. Obtain explicit push and deployment approval.
3. Create a dedicated Supabase Free project and role, record connection details securely, and initialize the empty database from a trusted machine. Run PostgreSQL runtime tests against a separate disposable database before using the demo database.
4. Create Render Free web service from the approved repository with root `backend`, the blueprint commands and secure environment variables. Set the final exact frontend origin in `ALLOWED_ORIGINS`; leave live extraction disabled. Confirm `/health` and database access.
5. Create a Vercel project with root `frontend`, Vite preset, `npm ci`, `npm run build`, output `dist`. Set `VITE_API_BASE_URL` to the Render HTTPS origin and build. Configure the exact final origin on Render and redeploy manually if needed.
6. Verify sign-in, unauthorized API denial, cross-reviewer isolation, labelled synthetic replay, review and approval safeguards, deep links, cold starts and provider failure handling. Review logs and usage. Do not perform live generation without new explicit authorization.
7. Share the URL and reviewer invitation privately only after acceptance. Roll back or disable access if checks fail. No deployment has been performed in Phase 10B.

## Readiness

Phase 10C can be considered after approval of the access design. Public release is blocked by missing authentication, authorization, request limits and shared budget, plus unverified PostgreSQL runtime. No actual PostgreSQL instance or deployed workflow was tested.
