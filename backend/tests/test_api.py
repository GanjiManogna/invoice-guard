"""Offline API contract and workflow tests using isolated SQLite files."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier
import hashlib
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import create_engine_for_url, create_session_factory, get_db, initialize_database
from app.main import app
from app.routers.invoices import get_extractor
from app.services import extraction, persistence, workflow, duplicates
from app.services.normalization import normalize_extraction


def field(value):
    return {"value": value, "status": "extracted"}


def document(number="A"):
    return {
        "vendor_name": field("Example"), "invoice_number": field(number),
        "invoice_date": field("2025-01-01"), "due_date": field("2099-01-01"),
        "currency": field("GBP"), "subtotal": field("100"), "tax_amount": field("20"),
        "discount_amount": field("0"), "additional_charges": field("0"), "total_amount": field("120"),
        "line_items": {"status": "extracted", "items": [
            {"description": field("Lamp"), "quantity": field("2"),
             "unit_price": field("50"), "amount": field("100")}]},
    }


def fake_result(data, name, payload=None, category=None):
    raw = json.dumps(document(name.split(".")[0]) if payload is None else payload)
    normalized = extraction._failure(category) if category else normalize_extraction(raw)
    meta = extraction.validate_file(data, name, None, 10)
    return extraction.ExtractionResult(meta, normalized, "mock", 1, 0.01, category)


@pytest.fixture
def api(tmp_path, monkeypatch):
    engine = create_engine_for_url(f"sqlite:///{tmp_path / 'api.sqlite3'}",
                                   connect_args={"check_same_thread": False, "timeout": 2})
    initialize_database(engine)
    factory = create_session_factory(engine)
    calls = []

    def db():
        with factory() as session:
            yield session

    def stub(data, name, mime):
        calls.append((data, name))
        return fake_result(data, name)

    def forbidden(*args, **kwargs):
        raise AssertionError("Live Gemini calls are forbidden")

    monkeypatch.setattr(extraction.genai, "Client", forbidden)
    app.dependency_overrides[get_db] = db
    app.dependency_overrides[get_extractor] = lambda: stub
    with TestClient(app) as client:
        yield client, factory, calls
    app.dependency_overrides.clear()
    engine.dispose()


def upload(client, name="A.pdf", data=None, mime="application/pdf"):
    return client.post("/api/invoices/extract", files={"file": (name, data or b"%PDF-" + name.encode(), mime)})


def confirm(detail):
    reviewed = deepcopy(detail["reviewed_data"])

    def mark(value):
        if isinstance(value, dict):
            if "value" in value and "review" in value:
                if value["value"] is not None:
                    value["review"] = {"status": "confirmed", "reason": None}
            else:
                for child in value.values():
                    mark(child)
        elif isinstance(value, list):
            for child in value:
                mark(child)
    mark(reviewed)
    return reviewed


def save(client, record, reviewed=None):
    return client.put(f"/api/invoices/{record['id']}/review", json={
        "expected_version": record["version"], "reviewed_data": reviewed or confirm(record)})


def action(client, record, name, **body):
    return client.post(f"/api/invoices/{record['id']}/{name}",
                       json={"expected_version": record["version"], **body})


def ready(client, name="A.pdf", data=None):
    record = upload(client, name, data).json()
    response = save(client, record)
    assert response.status_code == 200, response.text
    return response.json()


def override_extractor(fn):
    app.dependency_overrides[get_extractor] = lambda: fn


def test_api_001_success_and_012_evidence(api):
    client, factory, calls = api
    response = upload(client)
    assert response.status_code == 201
    record = response.json()
    assert record["status"] == "draft" and record["version"] == 1
    assert record["file"]["sha256"] == hashlib.sha256(calls[0][0]).hexdigest()
    assert record["reviewed_data"]["vendor_name"]["review"]["status"] == "unreviewed"
    with factory() as session:
        stored = persistence.get_invoice(session, record["id"])
        raw, original = stored.raw_extraction_response, deepcopy(stored.original_extraction)
    updated = save(client, record).json()
    assert action(client, updated, "validate").status_code == 200
    approved = action(client, updated, "approve", confirm_review=True)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["approved_at"] and approved.json()["version"] == 3
    with factory() as session:
        stored = persistence.get_invoice(session, record["id"])
        assert stored.raw_extraction_response == raw and stored.original_extraction == original


def test_api_002_partial(api):
    client, factory, _ = api
    payload = document()
    payload["tax_amount"] = field("invalid")
    override_extractor(lambda data, name, mime: fake_result(data, name, payload))
    response = upload(client)
    assert response.status_code == 201
    record = response.json()
    assert record["extraction_outcome"] == "partial" and record["extraction_issues"]
    assert record["original_extraction"]["tax_amount"]["status"] == "invalid"
    assert record["reviewed_data"]["tax_amount"]["value"] is None
    with factory() as session:
        assert persistence.get_invoice(session, record["id"]).status == "draft"


@pytest.mark.parametrize("category,status", [("timeout", 504), ("provider_unavailable", 503),
                                             ("configuration", 500)])
def test_api_003_036_provider_failure(api, category, status):
    client, factory, _ = api
    override_extractor(lambda data, name, mime: fake_result(data, name, category=category))
    response = upload(client)
    assert response.status_code == status
    body = response.json()
    with factory() as session:
        record = persistence.get_invoice(session, body["invoice_id"])
        assert record.status == "extraction_failed" and record.raw_extraction_response is None


def test_api_004_malformed_raw(api):
    client, factory, _ = api
    def malformed(data, name, mime):
        result = fake_result(data, name)
        return extraction.ExtractionResult(result.file, normalize_extraction(" {broken "), "mock", 1, 0, "invalid_response")
    override_extractor(malformed)
    response = upload(client)
    assert response.status_code == 502
    with factory() as session:
        assert persistence.get_invoice(session, response.json()["invoice_id"]).raw_extraction_response == " {broken "


@pytest.mark.parametrize("name,data,mime,status", [
    ("a.pdf", b"", "application/pdf", 400), ("a.txt", b"%PDF-x", "text/plain", 415),
    ("a.png", b"%PDF-x", "image/png", 415), ("a.pdf", b"%PDF-x", "image/png", 415),
])
def test_api_005_007_invalid_upload(api, name, data, mime, status):
    client, _, calls = api
    response = client.post("/api/invoices/extract", files={"file": (name, data, mime)})
    assert response.status_code == status and not calls


def test_api_006_size(api, monkeypatch):
    client, _, calls = api
    monkeypatch.setattr(settings, "max_upload_size_mb", 1)
    data = b"%PDF-" + b"x" * (1024 * 1024 - 5)
    assert upload(client, data=data).status_code == 201
    assert upload(client, data=data + b"x").status_code == 413
    assert len(calls) == 1


def test_api_008_009_history_and_duplicates(api):
    client, _, _ = api
    first = upload(client, data=b"%PDF-same").json()
    second = upload(client, data=b"%PDF-same").json()
    assert first["id"] != second["id"] and first["file"]["sha256"] == second["file"]["sha256"]
    assert second["readiness"]["duplicates"]["findings"]
    history = client.get("/api/invoices?limit=1").json()
    assert len(history) == 1 and "raw_extraction_response" not in history[0]
    assert client.get("/api/invoices?limit=101").status_code == 422
    assert client.get("/api/invoices/missing").status_code == 404
    assert client.get(f"/api/invoices/{first['id']}").status_code == 200
    assert client.get("/api/invoices").json() == client.get("/api/invoices").json()


@pytest.mark.parametrize("state,value,reason", [
    ("confirmed", "800", None), ("corrected", "800", ""), ("confirmed_not_applicable", None, "skip"),
])
def test_api_010_011_reg_701_702_false_confirmation(api, state, value, reason):
    client, _, _ = api
    record = upload(client).json()
    reviewed = confirm(record)
    reviewed["subtotal"] = {"value": value, "review": {"status": state, "reason": reason}}
    assert save(client, record, reviewed).status_code == 422


def test_api_011_valid_correction(api):
    client, _, _ = api
    record = upload(client).json()
    reviewed = confirm(record)
    reviewed["invoice_number"] = {"value": "B", "review": {"status": "corrected", "reason": "Read original document"}}
    response = save(client, record, reviewed)
    assert response.status_code == 200
    assert response.json()["original_extraction"]["invoice_number"]["value"] == "A"
    assert client.get("/api/invoices").json()[0]["invoice_number"] == "B"


def test_api_013_reg_703_missing(api):
    client, _, _ = api
    payload = document()
    payload["tax_amount"] = {"value": None, "status": "not_present"}
    override_extractor(lambda data, name, mime: fake_result(data, name, payload))
    record = upload(client).json()
    reviewed = confirm(record)
    reviewed["tax_amount"] = {"value": "0", "review": {"status": "confirmed"}}
    assert save(client, record, reviewed).status_code == 422
    reviewed["tax_amount"] = {"value": None, "review": {"status": "confirmed_not_applicable", "reason": "Supplier states no tax"}}
    assert save(client, record, reviewed).status_code == 200


@pytest.mark.parametrize("change", ["delete", "id", "position", "duplicate"])
def test_api_014_reg_704_line_integrity(api, change):
    client, _, _ = api
    record = upload(client).json()
    reviewed = confirm(record)
    items = reviewed["line_items"]["items"]
    if change == "delete":
        items.clear()
        reviewed["line_items"]["status"] = "unknown"
    elif change == "id":
        items[0]["line_item_id"] = "invented"
    elif change == "position":
        items[0]["original_position"] = 2
    else:
        items.append(deepcopy(items[0]))
    assert save(client, record, reviewed).status_code == 422


@pytest.mark.parametrize("value", ["1e999999", "1e-999999", "NaN", "Infinity", True, 1.25, "1000000000001"])
def test_api_015_numeric_bounds(api, value):
    client, _, _ = api
    record = upload(client).json()
    reviewed = confirm(record)
    reviewed["subtotal"] = {"value": value, "review": {"status": "corrected", "reason": "Clerk correction"}}
    response = save(client, record, reviewed)
    assert response.status_code == 422
    assert len(response.text) < 500


def test_unsafe_extracted_total_is_preserved_and_blocked(api):
    client, factory, _ = api
    payload = document()
    payload["total_amount"] = field("1e999999")
    override_extractor(lambda data, name, mime: fake_result(data, name, payload))
    response = upload(client)
    assert response.status_code == 201
    record = response.json()
    assert record["readiness"]["status"] == "blocked"
    assert not record["readiness"]["can_approve"]
    with factory() as session:
        stored = persistence.get_invoice(session, record["id"])
        assert stored.total_amount is None and "1e999999" in stored.raw_extraction_response


@pytest.mark.parametrize("protected", ["original_extraction", "raw_extraction_response", "status",
                                       "approved_at", "validation_results", "context", "reviewed_at",
                                       "source_text", "page_number"])
def test_api_016_reg_705_protected(api, protected):
    client, _, _ = api
    record = upload(client).json()
    body = {"expected_version": 1, "reviewed_data": confirm(record), protected: "tampered"}
    assert client.put(f"/api/invoices/{record['id']}/review", json=body).status_code == 422
    body = {"expected_version": 1, "reviewed_data": confirm(record)}
    body["reviewed_data"]["vendor_name"][protected] = "tampered"
    assert client.put(f"/api/invoices/{record['id']}/review", json=body).status_code == 422


@pytest.mark.parametrize("endpoint,body", [
    ("discard", {"reason": "Abandoned", "discarded_at": "2000-01-01T00:00:00Z"}),
    ("approve", {"confirm_review": True, "approved_at": "2000-01-01T00:00:00Z"}),
    ("resolve-warning", {"fingerprint": "a" * 64, "reason": "Checked", "timestamp": "2000-01-01"}),
])
def test_reg_705_server_timestamps(api, endpoint, body):
    client, _, _ = api
    record = upload(client).json()
    assert action(client, record, endpoint, **body).status_code == 422


def test_api_017_030_stale(api):
    client, _, _ = api
    record = upload(client).json()
    newer = save(client, record).json()
    assert newer["version"] == 2
    assert save(client, record).status_code == 409
    assert action(client, record, "approve", confirm_review=True).status_code == 409
    assert client.get(f"/api/invoices/{record['id']}").json()["version"] == 2


@pytest.mark.parametrize("scenario", ["arithmetic", "warning"])
def test_api_018_019_financial_blocks(api, scenario):
    client, _, _ = api
    payload = document()
    if scenario == "arithmetic":
        payload["line_items"]["items"][0]["amount"] = field("90")
    else:
        payload["due_date"] = {"status": "not_present", "value": None}
    override_extractor(lambda data, name, mime: fake_result(data, name, payload))
    record = ready(client)
    readiness = action(client, record, "validate").json()
    assert not readiness["can_approve"]
    assert ("LINE_AMOUNT_MISMATCH" if scenario == "arithmetic" else "DUE_DATE_UNRESOLVED") in readiness["reasons"]
    assert action(client, record, "approve", confirm_review=True).status_code == 409


@pytest.mark.parametrize("same_file", [True, False])
def test_api_020_021_710_approved_duplicates_cannot_be_overridden(api, same_file):
    client, _, _ = api
    first = ready(client, "A.pdf", b"%PDF-first")
    assert action(client, first, "approve", confirm_review=True).status_code == 200
    second = ready(client, "A.pdf", b"%PDF-first" if same_file else b"%PDF-different")
    current = action(client, second, "validate").json()
    assert current["status"] == "blocked"
    finding = current["findings"][0]
    assert not finding["acknowledgeable"]
    assert action(client, second, "resolve-warning", fingerprint=finding["fingerprint"], reason="Checked").status_code == 409
    assert action(client, second, "approve", confirm_review=True).status_code == 409


def test_api_022_023_024_reg_709_possible_acknowledgements(api):
    client, factory, _ = api
    first, second, current = (ready(client, name) for name in ("A.pdf", "B.pdf", "C.pdf"))
    with factory() as session:
        stored = persistence.get_invoice(session, current["id"])
        raw, original = stored.raw_extraction_response, deepcopy(stored.original_extraction)
    state = action(client, current, "validate").json()
    assert state["status"] == "needs_review" and len(state["unresolved_findings"]) == 2
    fingerprints = [f["fingerprint"] for f in state["findings"]]
    response = action(client, current, "resolve-warning", fingerprint=fingerprints[0], reason="Investigated first")
    assert response.status_code == 200
    current = response.json()
    assert len(current["readiness"]["unresolved_findings"]) == 1
    response = action(client, current, "resolve-warning", fingerprint=fingerprints[1], reason="Investigated second")
    assert response.status_code == 200
    current = response.json()
    assert current["readiness"]["can_approve"]
    assert len(current["readiness"]["duplicates"]["findings"]) == 2
    assert all(f["acknowledged"] for f in current["readiness"]["findings"])
    # A historical revision invalidates only its own finding.
    assert save(client, first).status_code == 200
    fresh = action(client, current, "validate").json()
    assert len(fresh["unresolved_findings"]) == 1
    old_fingerprint = next(f["fingerprint"] for f in state["findings"]
                           if f["finding"]["matched_invoice_id"] == first["id"])
    assert action(client, current, "resolve-warning", fingerprint=old_fingerprint, reason="Old").status_code == 409
    ready(client, "D.pdf")
    assert len(action(client, current, "validate").json()["unresolved_findings"]) == 2
    with factory() as session:
        stored = persistence.get_invoice(session, current["id"])
        assert stored.raw_extraction_response == raw and stored.original_extraction == original


def test_api_024_review_invalidates_acknowledgements(api):
    client, _, _ = api
    ready(client, "A.pdf")
    current = ready(client, "B.pdf")
    fingerprint = current["readiness"]["findings"][0]["fingerprint"]
    current = action(client, current, "resolve-warning", fingerprint=fingerprint, reason="Checked").json()
    assert current["readiness"]["can_approve"]
    current = save(client, current).json()
    # Saving an identical review clears acknowledgements too.
    assert not current["warning_acknowledgements"]
    assert action(client, current, "approve", confirm_review=True).status_code == 409


def test_reg_710_overlapping_finding_not_eligible(api, monkeypatch):
    client, _, _ = api
    ready(client, "A.pdf")
    current = ready(client, "B.pdf")
    original = duplicates.detect_duplicates
    def overlap(session, invoice_id):
        result = original(session, invoice_id)
        finding = result.findings[0]
        finding.match_types.append(duplicates.MatchType.INVOICE_IDENTITY)
        return result
    monkeypatch.setattr(duplicates, "detect_duplicates", overlap)
    state = action(client, current, "validate").json()
    finding = state["findings"][0]
    assert not finding["acknowledgeable"] and state["status"] == "blocked"
    assert action(client, current, "resolve-warning", fingerprint=finding["fingerprint"], reason="Checked").status_code == 409


def test_api_025_unavailable_checks_block(api):
    client, _, _ = api
    payload = document()
    payload["currency"] = {"value": None, "status": "not_present"}
    override_extractor(lambda data, name, mime: fake_result(data, name, payload))
    record = ready(client)
    state = action(client, record, "validate").json()
    assert not state["can_approve"] and "DUPLICATE_CHECKS_INCOMPLETE" in state["reasons"]
    assert action(client, record, "approve", confirm_review=True).status_code == 409


def test_api_026_027_reg_712_discard(api):
    client, _, _ = api
    first = ready(client, "A.pdf", b"%PDF-identical")
    second = ready(client, "A.pdf", b"%PDF-identical")
    assert action(client, second, "discard", reason="Duplicate", retained_invoice_id=second["id"]).status_code == 409
    assert action(client, second, "discard", reason="Duplicate", retained_invoice_id="missing").status_code == 404
    discarded = action(client, second, "discard", reason="Duplicate", retained_invoice_id=first["id"]).json()
    assert discarded["status"] == "discarded" and discarded["discarded_at"]
    assert discarded["readiness"]["status"] == "not_applicable"
    assert client.get(f"/api/invoices/{second['id']}").status_code == 200
    assert save(client, discarded).status_code == 409
    assert action(client, discarded, "discard", reason="Again").status_code == 409
    fresh = action(client, first, "validate").json()
    assert fresh["can_approve"] and not fresh["duplicates"]["findings"]
    approved = action(client, first, "approve", confirm_review=True)
    assert approved.status_code == 200
    assert action(client, approved.json(), "discard", reason="No").status_code == 409


@pytest.mark.parametrize("confirmation", [None, False, "true", 1, 0])
def test_api_029_strict_confirmation(api, confirmation):
    client, _, _ = api
    record = ready(client)
    body = {} if confirmation is None else {"confirm_review": confirmation}
    assert action(client, record, "approve", **body).status_code == 422


def test_api_031_fresh_duplicate_check(api):
    client, _, _ = api
    record = ready(client, "A.pdf", b"%PDF-a")
    assert action(client, record, "validate").json()["can_approve"]
    later = ready(client, "A.pdf", b"%PDF-b")
    # Simulate a historical approval committed after the earlier validation.
    _, factory, _ = api
    with factory() as session:
        persistence.approve_invoice(session, later["id"])
        session.commit()
    response = action(client, record, "approve", confirm_review=True)
    assert response.status_code == 409
    assert response.json()["readiness"]["duplicates"]["status"] == "blocked"


def test_api_034_approved_immutable(api):
    client, _, _ = api
    record = ready(client)
    approved = action(client, record, "approve", confirm_review=True).json()
    assert save(client, approved).status_code == 409
    assert action(client, approved, "resolve-warning", fingerprint="a" * 64, reason="No").status_code == 409
    assert action(client, approved, "discard", reason="No").status_code == 409
    assert client.get(f"/api/invoices/{approved['id']}").json()["original_extraction"] == approved["original_extraction"]


def test_api_035_rollback_after_flush(api, monkeypatch):
    client, factory, _ = api
    record = ready(client)
    def fail_commit(_self):
        raise SQLAlchemyError("secret connection detail")
    with monkeypatch.context() as patch:
        patch.setattr(Session, "commit", fail_commit)
        response = action(client, record, "approve", confirm_review=True)
    assert response.status_code == 500 and "secret" not in response.text
    with factory() as session:
        stored = persistence.get_invoice(session, record["id"])
        assert stored.status == "draft" and stored.approved_at is None and stored.version == record["version"]


def test_reg_711_failed_persistence_does_not_claim_saved(api, monkeypatch):
    client, factory, _ = api
    override_extractor(lambda data, name, mime: fake_result(data, name, category="timeout"))
    def fail(*args, **kwargs):
        raise SQLAlchemyError("secret database detail")
    monkeypatch.setattr(persistence, "create_invoice", fail)
    response = upload(client)
    assert response.status_code == 500 and "invoice_id" not in response.json() and "secret" not in response.text
    with factory() as session:
        assert not persistence.list_invoices(session)


def test_reg_708_read_only_transaction_ownership(api):
    _, factory, _ = api
    with factory() as session:
        record = persistence.create_invoice(session, file_name="A.pdf", file_hash="a" * 64,
                                            normalization_result=normalize_extraction(json.dumps(document())))
        session.commit()
        record.file_name = "unrelated pending change"
        # Read-only duplicate detection rejects pending changes to the current record.
        with pytest.raises(duplicates.PendingInvoiceChanges):
            duplicates.detect_duplicates(session, record.id)
        session.rollback()
        record.file_name = "pending"
        other = persistence.create_invoice(session, file_name="B.pdf", file_hash="b" * 64,
                                           normalization_result=normalize_extraction(json.dumps(document("B"))))
        session.commit()
        record.file_name = "pending again"
        duplicates.detect_duplicates(session, other.id)
        workflow.readiness(session, other)
        assert record in session.dirty
        session.rollback()
        assert persistence.get_invoice(session, record.id).file_name == "pending"


def test_api_036_safe_errors(api, monkeypatch):
    client, _, _ = api
    def fail(*args, **kwargs):
        raise SQLAlchemyError("password=secret")
    monkeypatch.setattr(persistence, "list_invoices", fail)
    response = client.get("/api/invoices")
    assert response.status_code == 500 and "secret" not in response.text
    assert response.json()["error"]["code"] == "DATABASE_ERROR"


def synchronized_draft_check(monkeypatch):
    barrier = Barrier(2, timeout=8)
    original = workflow.require_draft
    def check(record, version):
        original(record, version)
        barrier.wait()
    monkeypatch.setattr(workflow, "require_draft", check)


def concurrent_calls(*calls):
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(call) for call in calls]
        return [future.result(timeout=15) for future in futures]


def test_reg_707_concurrent_review(api, monkeypatch):
    client, _, _ = api
    record = upload(client).json()
    synchronized_draft_check(monkeypatch)
    results = concurrent_calls(lambda: save(client, record), lambda: save(client, record))
    print("Concurrent review HTTP statuses:", sorted(r.status_code for r in results))
    assert sorted(r.status_code for r in results) in ([200, 409], [200, 503])


def test_api_033_simultaneous_same_invoice(api, monkeypatch):
    client, factory, _ = api
    record = ready(client)
    synchronized_draft_check(monkeypatch)
    results = concurrent_calls(lambda: action(client, record, "approve", confirm_review=True),
                               lambda: action(client, record, "approve", confirm_review=True))
    print("Concurrent same-invoice approval HTTP statuses:", sorted(r.status_code for r in results))
    assert sum(r.status_code == 200 for r in results) == 1
    assert all(r.status_code in (200, 409, 503) for r in results)
    with factory() as session:
        stored = persistence.get_invoice(session, record["id"])
        assert stored.status == "approved" and stored.version == record["version"] + 1


def test_api_032_033_simultaneous_conflicting_drafts_database_guard(api, monkeypatch):
    client, factory, _ = api
    first = ready(client, "A.pdf", b"%PDF-first")
    second = ready(client, "A.pdf", b"%PDF-second")
    # Simulate both checks seeing no conflicting historical approval. The DB must still reject one.
    def no_matches(session, invoice_id):
        return duplicates.DuplicateDetectionResult(status="no_matches", duplicate_checks_passed=True,
            checks={name: duplicates.CheckState(state="completed") for name in
                    ("exact_file", "invoice_identity", "possible_duplicate")})
    monkeypatch.setattr(duplicates, "detect_duplicates", no_matches)
    synchronized_draft_check(monkeypatch)
    results = concurrent_calls(lambda: action(client, first, "approve", confirm_review=True),
                               lambda: action(client, second, "approve", confirm_review=True))
    print("Concurrent conflicting-draft approval HTTP statuses:", sorted(r.status_code for r in results))
    assert sum(r.status_code == 200 for r in results) == 1
    assert all(r.status_code in (200, 409, 503) for r in results)
    with factory() as session:
        assert sum(persistence.get_invoice(session, r["id"]).status == "approved" for r in (first, second)) == 1


@pytest.mark.parametrize("same_identity", [True, False])
def test_api_032_approved_unique_indexes(api, same_identity, monkeypatch):
    client, factory, _ = api
    first = ready(client, "A.pdf", b"%PDF-first")
    second = ready(client, "A.pdf" if same_identity else "B.pdf",
                   b"%PDF-second" if same_identity else b"%PDF-first")
    with factory() as session:
        persistence.approve_invoice(session, first["id"])
        session.commit()
    with factory() as session:
        with pytest.raises(persistence.ApprovalConflict):
            persistence.approve_invoice(session, second["id"])
        session.rollback()
        record = persistence.get_invoice(session, second["id"])
        assert record.status == "draft" and record.approved_at is None
    # Even a stale or incomplete application-level match result cannot bypass the index.
    monkeypatch.setattr(duplicates, "detect_duplicates", lambda *_: duplicates.DuplicateDetectionResult(
        status="no_matches", duplicate_checks_passed=True,
        checks={name: duplicates.CheckState(state="completed") for name in
                ("exact_file", "invoice_identity", "possible_duplicate")}))
    response = action(client, second, "approve", confirm_review=True)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DUPLICATE_APPROVAL_CONFLICT"
