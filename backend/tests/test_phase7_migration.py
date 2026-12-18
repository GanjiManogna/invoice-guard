"""Exercise the explicit migration on a file containing the previous schema."""

import json
import sqlite3

import pytest

from app.database import create_engine_for_url, create_session_factory, initialize_database
from app.services import persistence
from app.services.normalization import normalize_extraction
from scripts.migrate_phase7 import ADDED, migrate
from app.models import Invoice


LEGACY_SCHEMA = """
CREATE TABLE invoices (
 id VARCHAR(36) NOT NULL PRIMARY KEY, file_name VARCHAR(512) NOT NULL,
 file_hash VARCHAR(64) NOT NULL, vendor_name VARCHAR(512), vendor_normalized VARCHAR(512),
 invoice_number VARCHAR(256), invoice_number_normalized VARCHAR(256), invoice_date DATE,
 currency VARCHAR(16), total_amount TEXT, raw_extraction_response TEXT, original_extraction JSON,
 extraction_issues JSON NOT NULL, extraction_outcome VARCHAR(32) NOT NULL, reviewed_data JSON,
 validation_results JSON, status VARCHAR(32) NOT NULL, created_at DATETIME NOT NULL,
 updated_at DATETIME NOT NULL, approved_at DATETIME,
 CONSTRAINT ck_invoice_status CHECK (status IN ('draft','extraction_failed','approved')),
 CONSTRAINT ck_approved_vendor CHECK (status != 'approved' OR (vendor_normalized IS NOT NULL AND length(trim(vendor_normalized)) > 0)),
 CONSTRAINT ck_approved_invoice_number CHECK (status != 'approved' OR (invoice_number_normalized IS NOT NULL AND length(trim(invoice_number_normalized)) > 0)),
 CONSTRAINT ck_approval_timestamp CHECK ((status = 'approved' AND approved_at IS NOT NULL) OR (status != 'approved' AND approved_at IS NULL))
);
CREATE INDEX ix_invoice_file_hash ON invoices(file_hash);
CREATE INDEX ix_invoice_vendor_number ON invoices(vendor_normalized, invoice_number_normalized);
CREATE INDEX ix_invoice_created_at ON invoices(created_at);
CREATE UNIQUE INDEX uq_approved_vendor_invoice ON invoices(vendor_normalized, invoice_number_normalized) WHERE status = 'approved';
CREATE UNIQUE INDEX uq_approved_file_hash ON invoices(file_hash) WHERE status = 'approved';
"""


def test_reg_706_migration_preserves_snapshots_and_uniqueness(tmp_path):
    source = tmp_path / "source.sqlite3"
    old = tmp_path / "legacy.sqlite3"
    engine = create_engine_for_url(f"sqlite:///{source}")
    initialize_database(engine)
    factory = create_session_factory(engine)
    raw = json.dumps({"vendor_name": {"value": "Supplier", "status": "extracted"},
                      "invoice_number": {"value": "001", "status": "extracted"}})
    with factory() as session:
        first = persistence.create_invoice(session, file_name="a.pdf", file_hash="a" * 64,
                                           normalization_result=normalize_extraction(raw))
        second = persistence.create_invoice(session, file_name="b.pdf", file_hash="b" * 64,
                                            normalization_result=normalize_extraction(raw))
        session.flush()
        first_id, second_id = first.id, second.id
        persistence.approve_invoice(session, first_id)
        session.commit()
    columns = sorted(set(Invoice.__table__.columns.keys()) - ADDED)
    names = ", ".join(columns)
    with sqlite3.connect(source) as current, sqlite3.connect(old) as legacy:
        legacy.executescript(LEGACY_SCHEMA)
        rows = current.execute(f"SELECT {names} FROM invoices").fetchall()
        legacy.executemany(f"INSERT INTO invoices ({names}) VALUES ({','.join('?' for _ in columns)})", rows)
        legacy.commit()
    engine.dispose()
    engine = create_engine_for_url(f"sqlite:///{old}")
    assert migrate(engine) is True
    assert migrate(engine) is False
    with sqlite3.connect(old) as migrated:
        assert migrated.execute(f"SELECT {names} FROM invoices ORDER BY id").fetchall() == sorted(rows, key=lambda r: r[columns.index("id")])
    with create_session_factory(engine)() as session:
        first = persistence.get_invoice(session, first_id)
        assert first.version == 1 and first.status == "approved" and first.approved_at
        assert first.raw_extraction_response == raw and first.original_extraction and first.reviewed_data
        with pytest.raises(persistence.ApprovalConflict):
            persistence.approve_invoice(session, second_id)
        session.rollback()
        assert persistence.get_invoice(session, second_id).status == "draft"
    engine.dispose()


def test_migration_refuses_unknown_schema(tmp_path):
    path = tmp_path / "unknown.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE invoices (id TEXT PRIMARY KEY)")
        db.execute("INSERT INTO invoices VALUES ('keep')")
    engine = create_engine_for_url(f"sqlite:///{path}")
    with pytest.raises(ValueError, match="Unrecognized"):
        migrate(engine)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT id FROM invoices").fetchall() == [("keep",)]
    engine.dispose()
