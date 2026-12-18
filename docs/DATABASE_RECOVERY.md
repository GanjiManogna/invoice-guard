# Local SQLite preparation and recovery

Phase 8 found the configured file at `D:\InvoiceGuard\council_invoice_verifier.db` absent. There is no schema to migrate. Fresh initialization is needed before using invoice endpoints. The commands below are prepared for later explicit authorization. None were run against the development database in Phase 8.

## Stop writers

Stop Uvicorn with Ctrl+C in its terminal. Stop other processes, scripts and database tools using this file. Keep all writers stopped through backup, migration, verification and any recovery. Check the listener with `Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue` and investigate any remaining process.

```powershell
Set-Location D:\InvoiceGuard
$py = "D:\InvoiceGuard\.venv\Scripts\python.exe"
$db = "D:\InvoiceGuard\council_invoice_verifier.db"
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backup = "$db.pre-phase7-$stamp.bak"
$migrationBackup = "$db.migration-$stamp.bak"
& $py backend\scripts\phase8_db_check.py --database $db
if ($LASTEXITCODE -ne 0) { throw "Inspection failed or database absent. Stop here." }
```

These migration steps apply only to an existing recognized legacy SQLite database. Review the inspection first. For an absent file, obtain approval for fresh initialization instead. Confirm the effective configuration still points to the path above before any operation. The migration script rejects unrecognized schemas and checks for an already-current schema.

## Consistent backup and migration

SQLite's backup API includes committed WAL data. The destination is created exclusively. Keep the backup private because it contains invoice evidence.

```powershell
$backupCode = @'
import sqlite3, sys
from pathlib import Path
source, target = map(Path, sys.argv[1:])
if not source.is_file() or source.resolve() == target.resolve():
    raise SystemExit("Invalid source or destination")
with target.open("xb"):
    pass
src = sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
dst = sqlite3.connect(target)
try:
    src.backup(dst)
    if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise SystemExit("Backup integrity failed")
finally:
    dst.close()
    src.close()
'@
$backupCode | & $py - $db $backup
if ($LASTEXITCODE -ne 0) { throw "Backup failed. Stop here." }
& $py backend\scripts\phase8_db_check.py --database $backup --compare $db
if ($LASTEXITCODE -ne 0) { throw "Backup comparison failed. Stop here." }
& $py backend\scripts\migrate_phase7.py --database $db --backup $migrationBackup
if ($LASTEXITCODE -ne 0) { throw "Migration failed. Keep writers stopped and inspect recovery options." }
& $py backend\scripts\phase8_db_check.py --database $db --require-phase7 --compare $backup
if ($LASTEXITCODE -ne 0) { throw "Post-migration verification failed. Keep writers stopped." }
```

The check verifies integrity, expected column/index presence, partial unique indexes, the discarded lifecycle marker, counts and a digest of preserved evidence and lifecycle fields. Review the reported schema and index definitions when investigating unexpected databases. The migration makes its own additional backup.

## Restore after a failed migration

Keep writers stopped. Preserve the failed database separately using the same backup API if it is readable, using a new filename. If it is unreadable, preserve the database and its associated WAL, SHM and journal files together for recovery and seek manual review. Do not delete sidecars or replace only the main file while writers are active. Restore only after explicit approval and verification of the pre-migration backup.

```powershell
& $py backend\scripts\phase8_db_check.py --database $backup
if ($LASTEXITCODE -ne 0) { throw "Backup verification failed." }
$restoreCode = @'
import sqlite3, sys
from pathlib import Path
source, target = (Path(p).resolve() for p in sys.argv[1:])
if not source.is_file() or not target.is_file() or source == target:
    raise SystemExit("Invalid restore paths")
src = sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
dst = sqlite3.connect(target.as_uri() + "?mode=rw", uri=True)
try:
    if src.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise SystemExit("Invalid backup")
    src.backup(dst)
    if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise SystemExit("Restored database integrity failed")
finally:
    dst.close()
    src.close()
'@
$restoreCode | & $py - $backup $db
if ($LASTEXITCODE -ne 0) { throw "Restore failed. Keep writers stopped." }
& $py backend\scripts\phase8_db_check.py --database $db --compare $backup
if ($LASTEXITCODE -ne 0) { throw "Restore comparison failed." }
```

## Fresh initialization

For the currently absent database, after approval and confirming the configured path, run from the backend directory. This creates the current schema. It does not upgrade an existing schema.

```powershell
Set-Location D:\InvoiceGuard\backend
& ..\.venv\Scripts\python.exe -c "from app.database import initialize_database; initialize_database()"
```
