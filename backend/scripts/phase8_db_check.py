"""Inspect or compare SQLite databases without initializing either one."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3


EVIDENCE = ("id", "file_name", "file_hash", "raw_extraction_response",
            "original_extraction", "reviewed_data", "extraction_issues",
            "extraction_outcome", "status", "approved_at", "created_at", "updated_at")
ADDED = {"version", "warning_acknowledgements", "reviewed_at", "discarded_at",
         "discard_reason", "retained_invoice_id", "file_size", "mime_type"}
INDEXES = {"ix_invoice_file_hash", "ix_invoice_vendor_number", "ix_invoice_created_at",
           "uq_approved_vendor_invoice", "uq_approved_file_hash"}


def inspect_database(path):
    path = path.resolve()
    if not path.is_file():
        raise ValueError("Database does not exist; no file was created.")
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        tables = [r[0] for r in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        result = {"integrity": integrity, "tables": tables}
        if "invoices" not in tables:
            return result
        columns = {r[1] for r in connection.execute("PRAGMA table_info(invoices)")}
        indexes = {r[1]: {"unique": bool(r[2]), "partial": bool(r[4])}
                   for r in connection.execute("PRAGMA index_list(invoices)")}
        index_sql = dict(connection.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='index' AND tbl_name='invoices'"))
        sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='invoices'").fetchone()[0]
        checks = {"ck_invoice_status", "ck_approved_vendor", "ck_approved_invoice_number",
                  "ck_approval_timestamp"}
        result.update(columns=sorted(columns), indexes=indexes,
                      phase7_columns_present=ADDED <= columns,
                      required_indexes_present=INDEXES <= indexes.keys(),
                      required_checks_present=all(n in sql for n in checks),
                      approved_partial_indexes=all(indexes.get(n, {}).get("unique") and
                          indexes.get(n, {}).get("partial") and
                          re.search(r"\bstatus\s*=\s*'approved'", index_sql.get(n) or "", re.I) for n in
                          ("uq_approved_vendor_invoice", "uq_approved_file_hash")),
                      discarded_in_status_constraint="'discarded'" in sql,
                      count=connection.execute("SELECT count(*) FROM invoices").fetchone()[0])
        if not set(EVIDENCE) <= columns:
            raise ValueError("Invoice evidence columns are missing; inspect manually.")
        digest = hashlib.sha256()
        for row in connection.execute("SELECT " + ", ".join(EVIDENCE) + " FROM invoices ORDER BY id"):
            digest.update(json.dumps(row, ensure_ascii=True, separators=(",", ":")).encode() + b"\n")
        result["evidence_digest"] = digest.hexdigest()
        return result
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--require-phase7", action="store_true")
    args = parser.parse_args()
    try:
        result = inspect_database(args.database)
        print(json.dumps(result, indent=2))
        if result["integrity"] != "ok":
            raise ValueError("Integrity check failed.")
        if args.require_phase7 and not all(result.get(key) for key in (
            "phase7_columns_present", "required_indexes_present", "approved_partial_indexes",
            "required_checks_present", "discarded_in_status_constraint")):
            raise ValueError("Phase 7 schema checks failed.")
        if args.compare:
            other = inspect_database(args.compare)
            if other["integrity"] != "ok" or "evidence_digest" not in result or (
                result.get("count"), result.get("evidence_digest")) != (
                other.get("count"), other.get("evidence_digest")):
                raise ValueError("Invoice count or preserved evidence differs.")
            print("Invoice count and preserved evidence match.")
    except (ValueError, sqlite3.Error, OSError) as exc:
        parser.exit(1, f"Inspection failed: {exc}\n")


if __name__ == "__main__":
    main()
