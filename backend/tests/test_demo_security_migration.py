from sqlalchemy import inspect, text
import pytest

from app.database import create_engine_for_url, initialize_database
from scripts.migrate_demo_security import migrate


def test_upgrade_preserves_existing_invoice_and_indexes(tmp_path):
    engine = create_engine_for_url(f"sqlite:///{(tmp_path / 'old.sqlite3').as_posix()}")
    initialize_database(engine)
    with engine.begin() as db:
        db.exec_driver_sql("DROP INDEX uq_approved_vendor_invoice")
        db.exec_driver_sql("DROP INDEX uq_approved_file_hash")
        db.exec_driver_sql("ALTER TABLE invoices DROP COLUMN workspace_id")
        db.exec_driver_sql("CREATE UNIQUE INDEX uq_approved_vendor_invoice ON invoices (vendor_normalized, invoice_number_normalized) WHERE status = 'approved'")
        db.exec_driver_sql("CREATE UNIQUE INDEX uq_approved_file_hash ON invoices (file_hash) WHERE status = 'approved'")
        db.exec_driver_sql("""INSERT INTO invoices
          (id, file_name, file_hash, raw_extraction_response, extraction_issues, extraction_outcome,
           status, created_at, updated_at, version, warning_acknowledgements)
          VALUES ('old', 'original.pdf', 'hash', 'evidence', '[]', 'failed',
          'extraction_failed', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 1, '[]')""")
    assert migrate(engine)
    assert not migrate(engine)
    with engine.connect() as db:
        assert db.execute(text("SELECT workspace_id, raw_extraction_response FROM invoices")).one() == ("local", "evidence")
    indexes = {i["name"]: i for i in inspect(engine).get_indexes("invoices")}
    assert indexes["uq_approved_file_hash"]["column_names"] == ["workspace_id", "file_hash"]
    engine.dispose()


def test_migration_rejects_unknown_schema(tmp_path):
    engine = create_engine_for_url(f"sqlite:///{(tmp_path / 'unknown.sqlite3').as_posix()}")
    with engine.begin() as db:
        db.exec_driver_sql("CREATE TABLE invoices (id TEXT PRIMARY KEY)")
    with pytest.raises(ValueError, match="Unexpected"):
        migrate(engine)
    engine.dispose()
