"""Explicit SQLite Phase 6 → 7 migration. Back up first; never run at app startup."""

import argparse
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import inspect
from app.database import create_engine_for_url
from app.models import Invoice

ADDED = {"workspace_id", "version", "warning_acknowledgements", "reviewed_at", "discarded_at",
         "discard_reason", "retained_invoice_id", "file_size", "mime_type"}
UNIQUE = {"uq_approved_vendor_invoice", "uq_approved_file_hash"}
INDEXES = UNIQUE | {"ix_invoice_file_hash", "ix_invoice_vendor_number", "ix_invoice_created_at"}
CHECKS = {"ck_invoice_status", "ck_approved_vendor", "ck_approved_invoice_number", "ck_approval_timestamp"}


def migrate(engine):
    if engine.dialect.name != "sqlite":
        raise ValueError("This migration supports SQLite only.")
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        try:
            inspector = inspect(connection)
            tables = inspector.get_table_names()
            if "invoices" not in tables or "invoices_phase6_backup" in tables:
                raise ValueError("Unexpected database tables.")
            columns = {c["name"] for c in inspector.get_columns("invoices")}
            expected = set(Invoice.__table__.columns.keys())
            indexes = inspector.get_indexes("invoices")
            checks = inspector.get_check_constraints("invoices")
            if ({i["name"] for i in indexes} != INDEXES or
                {c["name"] for c in checks} != CHECKS or
                inspector.get_foreign_keys("invoices") or inspector.get_unique_constraints("invoices")):
                raise ValueError("Unrecognized invoice constraints or indexes; migration stopped.")
            if not UNIQUE <= {i["name"] for i in indexes if i["unique"]}:
                raise ValueError("Approved uniqueness indexes are missing.")
            if columns == expected:
                if not any(c["name"] == "ck_invoice_status" and "discarded" in c["sqltext"] for c in checks):
                    raise ValueError("Invoice lifecycle constraint is not current.")
                connection.rollback()
                return False
            if columns != expected - ADDED:
                raise ValueError("Unrecognized invoice schema; migration stopped.")
            for table in tables:
                if any(fk["referred_table"] == "invoices" for fk in inspector.get_foreign_keys(table)):
                    raise ValueError("External invoice references require a reviewed migration.")
            quote = connection.dialect.identifier_preparer.quote
            count = connection.exec_driver_sql("SELECT count(*) FROM invoices").scalar_one()
            connection.exec_driver_sql("ALTER TABLE invoices RENAME TO invoices_phase6_backup")
            for index in indexes:
                connection.exec_driver_sql(f"DROP INDEX {quote(index['name'])}")
            Invoice.__table__.create(connection)
            names = ", ".join(quote(name) for name in sorted(columns))
            connection.exec_driver_sql(f"INSERT INTO invoices ({names}) SELECT {names} FROM invoices_phase6_backup")
            if connection.exec_driver_sql("SELECT count(*) FROM invoices").scalar_one() != count:
                raise ValueError("Invoice count changed.")
            connection.exec_driver_sql("DROP TABLE invoices_phase6_backup")
            if connection.exec_driver_sql("PRAGMA foreign_key_check").first():
                raise ValueError("Foreign-key check failed.")
            connection.commit()
            return True
        except Exception:
            connection.rollback()
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path, help="Existing SQLite database path")
    parser.add_argument("--backup", required=True, type=Path, help="New backup file path")
    args = parser.parse_args()
    database, backup = args.database.resolve(), args.backup.resolve()
    if not database.is_file() or database == backup:
        parser.error("Provide an existing database and a distinct new backup path.")
    # Exclusive creation avoids overwriting an existing backup.
    with backup.open("xb"):
        pass
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as source, sqlite3.connect(backup) as target:
        source.backup(target)
    engine = create_engine_for_url(f"sqlite:///{database.as_posix()}")
    try:
        print("Migration applied." if migrate(engine) else "Schema already current.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
