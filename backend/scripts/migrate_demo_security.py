"""Explicit additive security migration. Back up the database before running."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import inspect, text

from app.database import create_engine_for_url
from app.models import Invoice
from app.security_models import DemoSession, ExtractionLease, SecurityCounter


def migrate(engine):
    if engine.dialect.name not in {"sqlite", "postgresql"}:
        raise ValueError("Only SQLite and PostgreSQL are supported.")
    with engine.connect() as connection:
        if engine.dialect.name == "sqlite":
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        else:
            connection.begin()
        try:
            inspector = inspect(connection)
            if "invoices" not in inspector.get_table_names():
                raise ValueError("Initialize a new empty database separately.")
            columns = {c["name"] for c in inspector.get_columns("invoices")}
            expected = set(Invoice.__table__.columns.keys())
            if columns not in (expected, expected - {"workspace_id"}):
                raise ValueError("Unexpected invoice schema; migration stopped.")
            changed = "workspace_id" not in columns
            indexes_found = {i["name"]: i for i in inspector.get_indexes("invoices")}
            prefix = [] if changed else ["workspace_id"]
            for name, columns_expected in (
                ("uq_approved_vendor_invoice", prefix + ["vendor_normalized", "invoice_number_normalized"]),
                ("uq_approved_file_hash", prefix + ["file_hash"]),
            ):
                index = indexes_found.get(name)
                if not index or not index["unique"] or index["column_names"] != columns_expected:
                    raise ValueError("Unexpected approval indexes; migration stopped.")
                predicate = str(index.get("dialect_options", {}).get(engine.dialect.name + "_where", ""))
                normalized = predicate.lower().replace("::text", "").replace("(", "").replace(")", "").replace(" ", "")
                if normalized != "status='approved'":
                    raise ValueError("Unexpected approval index predicate; migration stopped.")
            if changed:
                connection.execute(text("ALTER TABLE invoices ADD COLUMN workspace_id VARCHAR(36) NOT NULL DEFAULT 'local'"))
                indexes = {i.name: i for i in Invoice.__table__.indexes}
                for name in ("uq_approved_vendor_invoice", "uq_approved_file_hash"):
                    connection.exec_driver_sql(f"DROP INDEX {name}")
                    indexes[name].create(connection)
            for model in (DemoSession, SecurityCounter, ExtractionLease):
                model.__table__.create(connection, checkfirst=True)
            connection.commit()
            return changed
        except Exception:
            connection.rollback()
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url-env", required=True, help="Name of environment variable containing the URL")
    args = parser.parse_args()
    import os
    engine = create_engine_for_url(os.environ[args.database_url_env])
    try:
        print("Security migration applied." if migrate(engine) else "Schema already current.")
    finally:
        engine.dispose()
