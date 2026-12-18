# Phase 10C — Repository preparation

## Repository and privacy

The workspace had no Git repository or history. A local repository was initialized on `main`. No commits, remotes or pushes were created. The [file manifest](REPOSITORY_MANIFEST.txt) lists the intended tracked files. The size reported below is the sum of their file sizes, excluding Git metadata.

The candidate scan checked configured secret values without printing them, Google key patterns, private keys, PostgreSQL URLs, bearer tokens, JWTs, local user paths and email addresses. The only pattern matches were a dummy localhost database URL in `backend/tests/test_database.py` and a reserved example email in `backend/tests/test_phase10b_configuration.py`. No configured secret matched. Screenshot contact sheets were visually reviewed for private content. Historical provider evidence contains synthetic invoice data. Pattern scanning and visual review cannot guarantee that every possible secret is absent.

Ignored files remain on the workstation. These include real environment files, local databases and sidecars, virtual environments, node_modules, caches, build output, browser profiles, key files, logs and historical ZIP archives. No existing local files were removed.

## Clean-copy verification

The Git candidate files were copied to an isolated directory without local environment files, databases, virtual environments or node_modules. A fresh Python 3.12.10 environment installed the requirements and `npm ci` installed the frontend dependencies with Node 22.14.0. Both complete suites passed, with 375 backend and 23 frontend tests. TypeScript, ESLint, build and pip check passed. The isolated Edge prepared-demo workflow passed with Gemini disabled. The temporary copy was removed after verification.

The README database initialization snippet succeeded on a fresh temporary SQLite database and refused a second run against the existing file.

Python requirements are currently unpinned. A fresh install resolved successfully on the tested date, and future dependency resolution may differ. The frontend uses its lockfile. PostgreSQL runtime and hosted HTTPS proxy behaviour remain unverified.

## Proposed publishing commands

Review the manifest and approve publication before running these commands from the repository root.

```powershell
git status --short
git add -- .gitignore README.md backend docs frontend render.yaml sample_invoices
git diff --cached --stat
git diff --cached --check
git status --short
git commit -m "Prepare InvoiceGuard take-home prototype"
```

Create an empty GitHub repository named `invoice-guard` only after approval. Choose its visibility explicitly. Do not initialize it with a README or license. Then use its actual URL:

```powershell
$repoUrl = Read-Host "GitHub repository URL"
git remote add origin $repoUrl
git remote -v
git push -u origin main
```

These staging, commit, remote and push commands have not been executed. No GitHub repository was created.

## Snapshot

See the manifest for the full candidate list and the verification log for current results. The deployment remains gated on PostgreSQL runtime testing, trusted HTTPS ingress, hosting limits and explicit deployment approval.

Candidate files: 238. Total bytes: 5907958.
