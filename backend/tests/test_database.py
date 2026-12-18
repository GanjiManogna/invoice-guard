from datetime import date, timezone
from decimal import Decimal, localcontext

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.database import Base, create_engine_for_url, create_session_factory, initialize_database
from app.models import Invoice, InvoiceStatus
from app.schemas import InvoiceData, ReviewStatus, reconstruct_invoice_data, to_reviewed_invoice
from app.services.normalization import normalize_extraction
from app.services.persistence import (
    ApprovalConflict, ImmutableApprovedInvoice, InvalidInvoiceMetadata, InvalidTransition,
    approve_invoice, canonical_decimal, create_invoice, get_invoice, list_invoices,
    normalize_identity, reconstruct_original, reconstruct_reviewed, update_reviewed_data,
)


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "test-invoices.sqlite3"
    engine = create_engine_for_url(f"sqlite:///{path}")
    initialize_database(engine)
    factory = create_session_factory(engine)
    yield engine, factory, path
    engine.dispose()


def raw_invoice(vendor="  ACME   Supplies  ", number="INV-001", total="100.00", status="extracted"):
    data = {"vendor_name": {"value": vendor, "status": "extracted"},
            "invoice_number": {"value": number, "status": "extracted"},
            "invoice_date": {"value": "2026-02-01", "status": "extracted"},
            "currency": {"value": "USD", "status": "extracted"},
            "total_amount": {"value": total, "status": "extracted"}}
    return normalize_extraction(__import__("json").dumps(data))


def add_invoice(factory, *, vendor="  ACME   Supplies  ", number="INV-001", total="100.00", digest="a" * 64, result=None):
    with factory() as session:
        record = create_invoice(session, file_name="invoice.pdf", file_hash=digest,
                                normalization_result=result or raw_invoice(vendor, number, total))
        session.commit()
        return record.id


def test_db_001_engine_isolation_fk_and_no_import_time_tables(db):
    engine, factory, path = db
    assert path.exists()
    with engine.connect() as conn:
        assert conn.scalar(text("PRAGMA foreign_keys")) == 1
    assert "postgresql+psycopg" in str(create_engine_for_url("postgresql://user:pass@localhost/db").url)
    pg = create_engine_for_url("postgresql://u:p@localhost/db")
    pg.dispose()
    assert factory().is_active


def test_db_002_indexes_constraints_and_repeat_initialization(db):
    engine, _, _ = db
    initialize_database(engine)
    inspector = inspect(engine)
    assert "invoices" in inspector.get_table_names()
    indexes = {i["name"]: i for i in inspector.get_indexes("invoices")}
    assert indexes["uq_approved_vendor_invoice"]["unique"]
    assert indexes["uq_approved_file_hash"]["unique"]
    assert indexes["uq_approved_file_hash"]["dialect_options"]["sqlite_where"].text == "status = 'approved'"
    assert {c["name"] for c in inspector.get_check_constraints("invoices")} >= {"ck_invoice_status", "ck_approval_timestamp"}


def test_db_003_create_retrieve_and_missing_record(db):
    _, factory, _ = db
    invoice_id = add_invoice(factory)
    with factory() as session:
        record = get_invoice(session, invoice_id)
        assert record.id == invoice_id and len(record.id) == 36
        assert record.status == "draft" and record.file_name == "invoice.pdf"
        assert record.vendor_normalized == "acme supplies"
        assert record.invoice_number_normalized == "inv-001"
        assert record.total_amount == "100"
        assert record.created_at and record.updated_at
        assert record.original_extraction and record.reviewed_data
        with pytest.raises(Exception):
            get_invoice(session, "missing")


def test_db_004_invalid_extraction_reconstructed(db):
    _, factory, _ = db
    raw = '{"tax_amount":{"value":"4","status":"unreadable"},"line_items":{"status":"invalid","items":[]}}'
    result = normalize_extraction(raw)
    invoice_id = add_invoice(factory, result=result)
    with factory() as session:
        restored = reconstruct_original(get_invoice(session, invoice_id))
        assert restored.tax_amount.status.value == "invalid"
        assert restored.line_items.status.value == "invalid"
        with pytest.raises(Exception):
            InvoiceData.model_validate(restored.model_dump(mode="json"))


def test_db_005_nested_line_item_identity_and_metadata(db):
    _, factory, _ = db
    raw = __import__("json").dumps({"line_items":{"status":"partial","items":[
        {"description":{"value":"A","status":"extracted","source_text":"A text","page_number":2},"quantity":{"value":"0.25","status":"extracted"}},
        "broken"]}})
    invoice_id = add_invoice(factory, result=normalize_extraction(raw))
    with factory() as session:
        original = reconstruct_original(get_invoice(session, invoice_id))
        reviewed = reconstruct_reviewed(get_invoice(session, invoice_id))
        assert original.line_items.items[0].line_item_id == reviewed.line_items.items[0].line_item_id
        assert original.line_items.items[0].original_position == 1
        assert original.line_items.items[0].description.page_number == 2
        assert original.line_items.items[1].original_position == 2


@pytest.mark.parametrize("value,expected", [(Decimal("100"),"100"),(Decimal("100.0"),"100"),(Decimal("100.00"),"100"),(Decimal("100.5000"),"100.5"),(Decimal("0.000"),"0"),(Decimal("-0.00"),"0"),(Decimal("123456789.123456789"),"123456789.123456789"),(None,None)])
def test_db_006_canonical_decimal(value, expected):
    with localcontext() as ctx:
        ctx.prec = 4
        assert canonical_decimal(value) == expected
    with pytest.raises(TypeError):
        canonical_decimal(1.2)
    with pytest.raises(ValueError):
        canonical_decimal(Decimal("NaN"))


@pytest.mark.parametrize("result", [raw_invoice(), normalize_extraction('{"tax_amount":{"value":"2","status":"unreadable"}}'), normalize_extraction("{malformed")])
def test_db_007_raw_text_preserved(result, db):
    _, factory, _ = db
    invoice_id = add_invoice(factory, result=result)
    with factory() as session:
        assert get_invoice(session, invoice_id).raw_extraction_response == result["raw_response"]


def test_db_008_review_update_syncs_search_columns_without_touching_evidence(db):
    _, factory, _ = db
    invoice_id = add_invoice(factory)
    with factory() as session:
        record = get_invoice(session, invoice_id)
        original = record.original_extraction.copy()
        raw = record.raw_extraction_response
        reviewed = reconstruct_reviewed(record)
        reviewed.vendor_name.value = "New Supplier"
        reviewed.invoice_number.value = "INV/009"
        reviewed.total_amount.value = Decimal("12.300")
        update_reviewed_data(session, invoice_id, reviewed)
        session.commit()
    with factory() as session:
        record = get_invoice(session, invoice_id)
        assert (record.vendor_normalized, record.invoice_number_normalized, record.total_amount) == ("new supplier", "inv/009", "12.3")
        assert record.original_extraction == original and record.raw_extraction_response == raw
        reviewed = reconstruct_reviewed(record)
        reviewed.vendor_name.value = None
        reviewed.vendor_name.review.status = ReviewStatus.UNRESOLVED
        update_reviewed_data(session, invoice_id, reviewed)
        assert record.vendor_normalized is None


def test_db_009_file_database_survives_engine_reopen_and_lists_history(tmp_path):
    path = tmp_path / "persistent.sqlite3"
    engine = create_engine_for_url(f"sqlite:///{path}"); initialize_database(engine); factory = create_session_factory(engine)
    ids = [add_invoice(factory, number=f"INV-{n}", digest=f"{n:064x}") for n in range(3)]
    engine.dispose()
    engine2 = create_engine_for_url(f"sqlite:///{path}"); factory2 = create_session_factory(engine2)
    with factory2() as session:
        assert len(list_invoices(session)) == 3
        assert set(i.id for i in list_invoices(session)) == set(ids)
    engine2.dispose()


def test_db_010_failed_extraction_saved_but_cannot_approve(db):
    _, factory, _ = db
    result = normalize_extraction("{malformed")
    invoice_id = add_invoice(factory, result=result)
    with factory() as session:
        record = get_invoice(session, invoice_id)
        assert record.status == InvoiceStatus.EXTRACTION_FAILED.value
        assert record.original_extraction is None and record.reviewed_data is None
        assert record.extraction_issues and record.raw_extraction_response == "{malformed"
        with pytest.raises(InvalidTransition):
            approve_invoice(session, invoice_id)


def test_db_011_duplicate_approvals_blocked_by_indexes_and_drafts_allowed(db):
    engine, factory, _ = db
    first = add_invoice(factory)
    duplicate_identity = add_invoice(factory, digest="b"*64)
    duplicate_file = add_invoice(factory, vendor="Other", number="OTHER-2", digest="a"*64)
    with factory() as session:
        approve_invoice(session, first); session.commit()
    for duplicate in (duplicate_identity, duplicate_file):
        with factory() as session:
            with pytest.raises(ApprovalConflict):
                approve_invoice(session, duplicate)
            session.rollback()
            assert get_invoice(session, duplicate).status == "draft"
    with factory() as session:
        direct = Invoice(file_name="direct", file_hash="c"*64, vendor_normalized="acme supplies", invoice_number_normalized="inv-001", extraction_outcome="successful", status="approved", approved_at=__import__("datetime").datetime.now(timezone.utc))
        session.add(direct)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()
    with factory() as session:
        bad = Invoice(file_name="bad", file_hash="d"*64, extraction_outcome="successful", status="approved", approved_at=None)
        session.add(bad)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()
    with factory() as session:
        # Direct ORM update is constrained by the same partial unique index.
        other = get_invoice(session, duplicate_identity)
        other.vendor_normalized = "acme supplies"
        other.invoice_number_normalized = "inv-001"
        other.status = "approved"
        other.approved_at = __import__("datetime").datetime.now(timezone.utc)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()


def test_db_012_rollback_keeps_first_approval_and_session_recovers(db):
    _, factory, _ = db
    first = add_invoice(factory)
    second = add_invoice(factory, digest="b"*64)
    with factory() as session:
        approve_invoice(session, first); session.commit()
    with factory() as session:
        with pytest.raises(ApprovalConflict):
            approve_invoice(session, second)
        session.rollback()
        assert get_invoice(session, first).status == "approved"
        assert get_invoice(session, second).status == "draft"
    third = add_invoice(factory, vendor="Other", number="INV-99", digest="c"*64)
    with factory() as session:
        approve_invoice(session, third); session.commit()


def test_approved_record_is_immutable_through_review_update(db):
    _, factory, _ = db
    invoice_id = add_invoice(factory)
    with factory() as session:
        approve_invoice(session, invoice_id); session.commit()
    with factory() as session:
        record = get_invoice(session, invoice_id)
        reviewed = reconstruct_reviewed(record)
        reviewed.total_amount.value = Decimal("5")
        with pytest.raises(ImmutableApprovedInvoice):
            update_reviewed_data(session, invoice_id, reviewed)


def test_identity_normalization_is_conservative():
    assert normalize_identity("  ACME   Supplies ") == normalize_identity("acme supplies")
    assert normalize_identity("INV-001") != normalize_identity("INV-1")
    assert normalize_identity("INV/001") != normalize_identity("INV-001")
