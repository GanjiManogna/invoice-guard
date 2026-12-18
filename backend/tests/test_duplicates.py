from datetime import date
from decimal import Decimal
import json

import pytest
from sqlalchemy import event, select
from sqlalchemy.exc import IntegrityError, OperationalError

from app.database import create_engine_for_url, create_session_factory, initialize_database
from app.models import Invoice, InvoiceStatus
from app.services.duplicates import (
    DuplicateStatus, MatchType, PendingInvoiceChanges, calculate_file_hash, detect_duplicates,
)
from app.services.normalization import normalize_extraction
from app.services.persistence import (
    ApprovalConflict, RecordNotFound, approve_invoice, canonical_decimal, create_invoice,
    reconstruct_reviewed, update_reviewed_data,
)


@pytest.fixture
def factory(tmp_path):
    engine = create_engine_for_url(f"sqlite:///{tmp_path / 'duplicates.sqlite3'}")
    initialize_database(engine)
    yield create_session_factory(engine)
    engine.dispose()


def add(session, *, vendor="ACME Supplies", number="INV-001", day="2026-01-02",
        currency="USD", total="100.00", digest="a"*64, filename="invoice.pdf", failed=False):
    values = {"vendor_name": vendor, "invoice_number": number, "invoice_date": day,
              "currency": currency, "total_amount": total}
    raw = json.dumps({k: {"value": v, "status": "extracted"} for k, v in values.items() if v is not None})
    result = normalize_extraction("{broken" if failed else raw)
    return create_invoice(session, file_name=filename, file_hash=digest, normalization_result=result)


def check(session, record):
    return detect_duplicates(session, record.id)


def codes(result):
    return [f.code for f in result.findings]


def test_dup_001_no_matches(factory):
    with factory.begin() as s:
        add(s, vendor="Other", number="B", digest="b"*64)
        current = add(s)
        result = check(s, current)
        assert result.status == DuplicateStatus.NO_MATCHES and result.duplicate_checks_passed
        assert all(c.state == "completed" for c in result.checks.values())
        assert not result.findings


@pytest.mark.parametrize("state,code,severity,status", [
    ("approved", "DUPLICATE_FILE_APPROVED", "error", "blocked"),
    ("draft", "DUPLICATE_FILE_DRAFT", "warning", "needs_review"),
    ("failed", "PREVIOUS_EXTRACTION_FAILED", "info", "no_matches"),
])
def test_dup_002_003_004_005_exact_file(factory, state, code, severity, status):
    with factory.begin() as s:
        old = add(s, vendor="Old", number="old", failed=state == "failed", filename="old.pdf")
        if state == "approved":
            approve_invoice(s, old.id)
        current = add(s, vendor="New", number="new", filename="new.pdf")
        result = check(s, current)
        finding = result.findings[0]
        assert (finding.code, finding.severity, finding.matched_invoice_id) == (code, severity, old.id)
        assert result.status == status
        assert result.duplicate_checks_passed == (state == "failed")


def test_dup_005_same_name_different_bytes_not_a_match(factory):
    with factory.begin() as s:
        add(s, vendor="Other", number="B", digest=calculate_file_hash(b"one"))
        current = add(s, digest=calculate_file_hash(b"two"))
        assert not check(s, current).findings


@pytest.mark.parametrize("approved,code", [(True,"DUPLICATE_IDENTITY_APPROVED"),(False,"DUPLICATE_IDENTITY_DRAFT")])
def test_dup_006_007_008_identity_normalized_even_different_total(factory, approved, code):
    with factory.begin() as s:
        old = add(s, vendor="  ABC   Supplies ", number=" INV-001 ")
        if approved:
            approve_invoice(s, old.id)
        current = add(s, vendor="abc supplies", number="inv-001", total="999", digest="b"*64)
        result = check(s, current)
        assert codes(result) == [code]
        assert result.findings[0].severity == ("error" if approved else "warning")


@pytest.mark.parametrize("old,new", [("INV-001","INV001"),("00125","125")])
def test_dup_009_preserves_number_punctuation_and_zeros(factory, old, new):
    with factory.begin() as s:
        add(s, number=old)
        current = add(s, number=new, digest="b"*64, total="200")
        assert "DUPLICATE_IDENTITY_DRAFT" not in codes(check(s,current))


def test_dup_010_different_vendors(factory):
    with factory.begin() as s:
        add(s, vendor="ACME Supplies Ltd")
        current = add(s, digest="b"*64)
        assert not check(s,current).findings


@pytest.mark.parametrize("approved,code", [(True,"POSSIBLE_DUPLICATE_APPROVED"),(False,"POSSIBLE_DUPLICATE_DRAFT")])
def test_dup_011_012_possible_duplicate(factory, approved, code):
    with factory.begin() as s:
        old = add(s)
        if approved:
            approve_invoice(s, old.id)
        current = add(s, number="OTHER", digest="b"*64)
        result = check(s,current)
        assert codes(result) == [code]
        assert result.findings[0].severity == "warning" and result.status == "needs_review"


@pytest.mark.parametrize("a,b", [("100","100.00"),("100.0","100.00"),("100.5000","100.5"),("0","-0.00")])
def test_dup_013_exact_canonical_amount(factory, a, b):
    with factory.begin() as s:
        add(s, total=a)
        current = add(s, number="B", total=b, digest="b"*64)
        assert codes(check(s,current)) == ["POSSIBLE_DUPLICATE_DRAFT"]


@pytest.mark.parametrize("change", [{"total":"100.01"},{"currency":"EUR"},{"day":"2026-01-03"}])
def test_dup_014_015_016_possible_requires_exact_attributes(factory, change):
    with factory.begin() as s:
        add(s)
        current = add(s, number="B", digest="b"*64, **change)
        assert not check(s,current).findings


def test_dup_015_currency_normalized_for_storage_and_matching(factory):
    with factory.begin() as s:
        add(s, currency=" usd ")
        current = add(s, number="B", currency="Usd", digest="b"*64)
        assert current.currency == "USD"
        assert codes(check(s,current)) == ["POSSIBLE_DUPLICATE_DRAFT"]


@pytest.mark.parametrize("field,unavailable", [
    ("file_hash", {"exact_file"}), ("vendor_normalized", {"invoice_identity","possible_duplicate"}),
    ("invoice_number_normalized", {"invoice_identity"}), ("invoice_date", {"possible_duplicate"}),
    ("currency", {"possible_duplicate"}), ("total_amount", {"possible_duplicate"}),
])
def test_dup_017_unavailable_attributes(factory, field, unavailable):
    with factory.begin() as s:
        current = add(s)
        # Legacy unusable values, including a malformed hash, can exist outside service writes.
        setattr(current, field, "bad" if field == "file_hash" else None)
        s.flush()
        result = check(s,current)
        assert result.status == "incomplete" and not result.duplicate_checks_passed
        assert {k for k,v in result.checks.items() if v.state == "unavailable"} == unavailable


@pytest.mark.parametrize("approved", [False, True])
def test_dup_018_self_exclusion(factory, approved):
    with factory.begin() as s:
        current = add(s)
        if approved:
            approve_invoice(s,current.id)
        assert not check(s,current).findings
        other = add(s, digest="b"*64)
        assert [f.matched_invoice_id for f in check(s,current).findings] == [other.id]


def test_dup_019_020_all_records_and_consolidation(factory):
    with factory.begin() as s:
        a = add(s); approve_invoice(s,a.id)
        b = add(s)
        current = add(s)
        result = check(s,current)
        assert len(result.findings) == 2
        assert result.findings[0].code == "DUPLICATE_FILE_APPROVED"
        assert all(f.match_types == list(MatchType) for f in result.findings)
        assert {f.matched_invoice_id for f in result.findings} == {a.id,b.id}


def test_dup_021_failed_metadata_ignored(factory):
    with factory.begin() as s:
        failed = add(s, failed=True)
        failed.vendor_normalized = "acme supplies"; failed.invoice_number_normalized = "inv-001"
        failed.invoice_date = date(2026,1,2); failed.currency = "USD"; failed.total_amount = "100"
        s.flush()
        current = add(s)
        result = check(s,current)
        assert codes(result) == ["PREVIOUS_EXTRACTION_FAILED"]
        assert result.findings[0].match_types == [MatchType.EXACT_FILE]


def test_dup_022_review_corrections_used_without_changing_evidence(factory):
    with factory.begin() as s:
        add(s, digest="a"*64)
        current = add(s, vendor="Other", number="B", total="200", currency="EUR", digest="b"*64)
        original, raw = current.original_extraction, current.raw_extraction_response
        assert not check(s,current).findings
        reviewed = reconstruct_reviewed(current)
        reviewed.vendor_name.value = "ACME Supplies"; reviewed.invoice_number.value = "INV-001"
        reviewed.total_amount.value = Decimal("100"); reviewed.currency.value = "usd"
        update_reviewed_data(s,current.id,reviewed); s.flush()
        assert codes(check(s,current)) == ["DUPLICATE_IDENTITY_DRAFT"]
        assert MatchType.POSSIBLE_DUPLICATE in check(s,current).findings[0].match_types
        assert current.original_extraction == original and current.raw_extraction_response == raw


def test_dup_023_024_aggregation_and_determinism(factory):
    with factory.begin() as s:
        approved = add(s); approve_invoice(s,approved.id)
        add(s, failed=True)
        current = add(s)
        first = check(s,current)
        assert first.status == "blocked" and not first.duplicate_checks_passed
        assert first.model_dump() == check(s,current).model_dump()
        assert first.findings[0].severity == "error"


def test_dup_025_no_autoflush_commit_or_rollback(factory):
    with factory.begin() as s:
        current = add(s)
        current_id = current.id
    with factory() as s:
        pending = Invoice(file_name="pending", file_hash="b"*64, extraction_outcome="failed")
        s.add(pending)
        flushes = []
        event.listen(s, "before_flush", lambda *args: flushes.append(True))
        result = detect_duplicates(s,current_id)
        assert result.status == "no_matches" and pending.id is None and not flushes
        s.flush()
        assert pending.id and flushes
        s.rollback()
    with factory() as s:
        assert not s.scalars(select(Invoice).where(Invoice.file_name == "pending")).all()
        current = s.get(Invoice,current_id)
        current.currency = "EUR"
        with pytest.raises(PendingInvoiceChanges):
            detect_duplicates(s,current_id)
        s.rollback()


def test_dup_026_missing_and_database_failure_propagate(factory, monkeypatch):
    with factory() as s:
        with pytest.raises(RecordNotFound):
            detect_duplicates(s,"missing")
        def fail(*args, **kwargs):
            raise OperationalError("select", {}, Exception("test failure"))
        monkeypatch.setattr(s,"execute",fail)
        with pytest.raises(OperationalError):
            detect_duplicates(s,"missing")
        s.rollback()


def test_dup_027_database_constraints_still_block_approvals(factory):
    with factory.begin() as s:
        first = add(s); approve_invoice(s,first.id)
        identity = add(s,digest="b"*64)
        file = add(s, vendor="Other", number="B")
        ids = [identity.id,file.id]
    for invoice_id in ids:
        with factory() as s:
            assert detect_duplicates(s,invoice_id).status == "blocked"
            with pytest.raises(ApprovalConflict):
                approve_invoice(s,invoice_id)
            s.rollback()


@pytest.mark.parametrize("value", [Decimal("1E+1000000000"),Decimal("1E-1000000000"),Decimal("NaN"),Decimal("1000000000001")])
def test_dup_028_numeric_safety(factory, value):
    with pytest.raises(ValueError):
        canonical_decimal(value)
    with factory.begin() as s:
        current = add(s)
        current.total_amount = str(value); s.flush()
        result = check(s,current)
        assert result.status == "incomplete" and not result.duplicate_checks_passed
        assert result.checks["possible_duplicate"].state == "unavailable"
    assert canonical_decimal(Decimal("123456789.123456789")) == "123456789.123456789"


def test_dup_023_warning_precedes_incomplete_and_info_does_not_clear(factory):
    with factory.begin() as s:
        add(s, failed=True)
        current = add(s, number=None)
        result = check(s, current)
        assert result.status == "incomplete" and not result.duplicate_checks_passed
        add(s, vendor="Other", number="B")
        result = check(s, current)
        assert result.status == "needs_review" and not result.duplicate_checks_passed


def test_dup_028_unusable_historical_total_prevents_clearance(factory):
    with factory.begin() as s:
        old = add(s, digest="b"*64, number="B")
        old.total_amount = "1E+1000000000"
        s.flush()
        current = add(s)
        result = check(s, current)
        assert result.checks["possible_duplicate"].state == "unavailable"
        assert result.status == "incomplete" and not result.duplicate_checks_passed


def test_dup_025_pending_current_update_rejected_without_flushing_others(factory):
    with factory.begin() as s:
        current_id = add(s).id
    with factory() as s:
        current = s.get(Invoice, current_id)
        current.currency = "EUR"
        pending = Invoice(file_name="pending", file_hash="b"*64, extraction_outcome="failed")
        s.add(pending)
        with pytest.raises(PendingInvoiceChanges):
            detect_duplicates(s, current_id)
        assert pending.id is None
        s.rollback()
