"""Release checks through real HTTP routes with explicitly synthetic mocked extraction."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.database import create_engine_for_url, create_session_factory, get_db, initialize_database
from app.main import app
from app.routers.invoices import get_extractor
from app.services import extraction, persistence
from app.services.normalization import normalize_extraction
from test_api import action, confirm, save

FIXTURES = Path(__file__).resolve().parents[2] / "sample_invoices" / "phase6"
MANIFEST = {entry["id"]: entry for entry in json.loads((FIXTURES / "ground_truth.json").read_text())}


def mocked_wire(identifier):
    expected = deepcopy(MANIFEST[identifier]["expected"])
    def field(value):
        return {"value": value, "status": "not_present" if value is None else "extracted"}
    items = expected.pop("line_items")
    return {**{name: field(value) for name, value in expected.items()},
            "line_items": {"status": "extracted", "items": [
                {name: field(value) for name, value in item.items()} for item in items]}}


class ReleaseApp:
    def __init__(self, path):
        self.path = path
        self.wires = {}
        self.raw = {}
        self.calls = 0
        self.open()

    def open(self):
        self.engine = create_engine_for_url(f"sqlite:///{self.path}")
        initialize_database(self.engine)
        self.factory = create_session_factory(self.engine)
        def db():
            with self.factory() as session:
                yield session
        app.dependency_overrides[get_db] = db
        app.dependency_overrides[get_extractor] = lambda: self.extract
        self.client = TestClient(app)
        self.client.__enter__()

    def close(self):
        self.client.__exit__(None, None, None)
        self.engine.dispose()

    def restart(self):
        self.close()
        self.open()

    def extract(self, data, name, mime):
        self.calls += 1
        metadata = extraction.validate_file(data, name, mime, 10)
        if name == "FAIL.pdf":
            return extraction.ExtractionResult(metadata, extraction._failure("provider_unavailable"),
                                               "mock", 1, 0, "provider_unavailable")
        raw = json.dumps(self.wires[name], indent=1)
        self.raw[name] = raw
        return extraction.ExtractionResult(metadata, normalize_extraction(raw), "mock", 1, 0)

    def upload(self, identifier, *, name=None, data=None, wire=None):
        entry = MANIFEST[identifier]
        name = name or entry["filename"]
        data = data if data is not None else (FIXTURES / entry["filename"]).read_bytes()
        self.wires[name] = wire if wire is not None else mocked_wire(identifier)
        return self.client.post("/api/invoices/extract", files={"file": (name, data, "application/pdf")})

    def record(self, identifier, **kwargs):
        response = self.upload(identifier, **kwargs)
        assert response.status_code == 201, response.text
        return response.json()

    def reviewed(self, record):
        response = save(self.client, record)
        assert response.status_code == 200, response.text
        return response.json()

    def approve(self, record):
        return action(self.client, record, "approve", confirm_review=True)

    def stored(self, record):
        with self.factory() as session:
            row = persistence.get_invoice(session, record["id"])
            return {"raw": row.raw_extraction_response, "original": deepcopy(row.original_extraction),
                    "reviewed": deepcopy(row.reviewed_data), "version": row.version, "status": row.status,
                    "approved_at": row.approved_at, "discarded_at": row.discarded_at,
                    "reason": row.discard_reason, "retained": row.retained_invoice_id,
                    "acks": deepcopy(row.warning_acknowledgements)}


@pytest.fixture
def release(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Live Gemini access is prohibited in release verification")
    monkeypatch.setattr(extraction.genai, "Client", forbidden)
    instance = ReleaseApp(tmp_path / "release.sqlite3")
    try:
        yield instance
    finally:
        instance.close()
        app.dependency_overrides.clear()


def test_e2e_01_clean_clerk_workflow(release):
    r = release
    record = r.record("SYN-001")
    assert record["status"] == "draft" and record["version"] == 1
    original = r.stored(record)
    assert original["raw"] == r.raw["SYN-001.pdf"]
    detail = r.client.get(f"/api/invoices/{record['id']}").json()
    assert detail["original_extraction"] == original["original"]
    reviewed = r.reviewed(detail)
    assert reviewed["readiness"]["can_approve"]
    assert action(r.client, reviewed, "validate").json()["status"] == "ready"
    response = r.approve(reviewed)
    assert response.status_code == 200
    approved = response.json()
    assert approved["status"] == "approved" and approved["approved_at"] and approved["version"] == 3
    assert any(row["id"] == approved["id"] for row in r.client.get("/api/invoices").json())
    saved = r.stored(approved)
    assert saved["raw"] == original["raw"] and saved["original"] == original["original"]
    assert r.calls == 1  # Approval never calls extraction or payment services.


def test_e2e_02_printed_arithmetic(release):
    r = release
    record = r.record("SYN-004")
    original = r.stored(record)
    reviewed = r.reviewed(record)
    assert reviewed["reviewed_data"]["line_items"]["items"][0]["amount"]["value"] == "700"
    state = action(r.client, reviewed, "validate").json()
    assert "LINE_AMOUNT_MISMATCH" in state["reasons"] and not state["can_approve"]
    assert r.approve(reviewed).status_code == 409
    saved = r.stored(reviewed)
    assert saved["status"] == "draft" and saved["approved_at"] is None
    assert saved["raw"] == original["raw"] and saved["original"] == original["original"]


@pytest.mark.parametrize("same_bytes", [True, False])
def test_e2e_03_approved_duplicate(release, same_bytes):
    r = release
    approved = r.approve(r.reviewed(r.record("SYN-001"))).json()
    data = (FIXTURES / "SYN-001.pdf").read_bytes()
    if not same_bytes:
        data += b"\n% synthetic alternate file\n"
    second = r.record("SYN-001", data=data)
    second = r.reviewed(second)
    assert second["id"] != approved["id"]
    assert (second["file"]["sha256"] == approved["file"]["sha256"]) == same_bytes
    finding = second["readiness"]["findings"][0]
    assert not finding["acknowledgeable"]
    assert finding["finding"]["code"] == ("DUPLICATE_FILE_APPROVED" if same_bytes else "DUPLICATE_IDENTITY_APPROVED")
    assert action(r.client, second, "resolve-warning", fingerprint=finding["fingerprint"], reason="Checked").status_code == 409
    assert r.approve(second).status_code == 409


def test_e2e_04_missing_financial_information(release):
    r = release
    record = r.record("SYN-003")
    for name in ("tax_amount", "discount_amount", "additional_charges"):
        assert record["original_extraction"][name]["status"] == "not_present"
        assert record["reviewed_data"][name]["value"] is None
    reviewed = r.reviewed(record)
    assert not reviewed["readiness"]["can_approve"] and r.approve(reviewed).status_code == 409
    false_review = confirm(record)
    false_review["tax_amount"] = {"value": "0", "review": {"status": "confirmed"}}
    assert save(r.client, reviewed, false_review).status_code == 422
    explicit = confirm(reviewed)
    for name in ("tax_amount", "discount_amount", "additional_charges"):
        explicit[name] = {"value": None, "review": {
            "status": "confirmed_not_applicable", "reason": "Checked omission against synthetic document"}}
    explicit["invoice_number"] = {"value": None, "review": {"status": "unresolved"}}
    response = save(r.client, reviewed, explicit)
    assert response.status_code == 200
    assert not response.json()["readiness"]["can_approve"]
    assert r.approve(response.json()).status_code == 409


def possible_record(r):
    wire = mocked_wire("SYN-001")
    wire["invoice_number"]["value"] = "SIM-009"
    data = (FIXTURES / "SYN-001.pdf").read_bytes().replace(b"SIM-001", b"SIM-009")
    return r.record("SYN-001", name="SYN-009.pdf", data=data, wire=wire)


def test_e2e_05_possible_duplicate_acknowledgement(release):
    r = release
    first = r.reviewed(r.record("SYN-001"))
    second = r.reviewed(possible_record(r))
    finding = second["readiness"]["findings"][0]
    assert finding["acknowledgeable"] and r.approve(second).status_code == 409
    response = action(r.client, second, "resolve-warning", fingerprint=finding["fingerprint"], reason="Distinct supplier invoices verified")
    assert response.status_code == 200
    second = response.json()
    assert second["readiness"]["can_approve"] and second["readiness"]["duplicates"]["findings"]
    assert not second["readiness"]["unresolved_findings"]
    first = r.reviewed(first)
    fresh = action(r.client, second, "validate").json()
    assert not fresh["can_approve"] and len(fresh["unresolved_findings"]) == 1
    assert action(r.client, second, "resolve-warning", fingerprint=finding["fingerprint"], reason="Old").status_code == 409
    new = fresh["findings"][0]["fingerprint"]
    second = action(r.client, second, "resolve-warning", fingerprint=new, reason="Reinvestigated").json()
    second = r.reviewed(second)
    assert not second["warning_acknowledgements"] and r.approve(second).status_code == 409
    latest = second["readiness"]["findings"][0]["fingerprint"]
    second = action(r.client, second, "resolve-warning", fingerprint=latest, reason="Reviewed again").json()
    assert r.approve(second).status_code == 200


def test_e2e_06_discard(release):
    r = release
    first = r.reviewed(r.record("SYN-001"))
    second = r.record("SYN-001")
    original = r.stored(second)
    assert not first["readiness"]["can_approve"] or not action(r.client, first, "validate").json()["can_approve"]
    response = action(r.client, second, "discard", reason="Redundant upload", retained_invoice_id=first["id"])
    assert response.status_code == 200
    discarded = response.json()
    saved = r.stored(discarded)
    assert saved["status"] == "discarded" and saved["discarded_at"] and saved["reason"] == "Redundant upload"
    assert saved["raw"] == original["raw"] and saved["original"] == original["original"]
    assert r.client.get(f"/api/invoices/{second['id']}").status_code == 200
    assert r.approve(discarded).status_code == 409
    assert action(r.client, first, "validate").json()["can_approve"]
    approved = r.approve(first).json()
    assert action(r.client, approved, "discard", reason="No").status_code == 409


def test_e2e_07_provider_failure_and_reupload(release):
    r = release
    data = (FIXTURES / "SYN-001.pdf").read_bytes()
    response = r.upload("SYN-001", name="FAIL.pdf", data=data)
    assert response.status_code == 503 and response.json()["error"]["code"] == "EXTRACTION_PROVIDER_UNAVAILABLE"
    body = response.json()
    failed = r.client.get(f"/api/invoices/{body['invoice_id']}").json()
    assert failed["status"] == "extraction_failed" and failed["original_extraction"] is None
    assert r.stored(failed)["raw"] is None
    assert r.approve(failed).status_code == 409
    retry = r.record("SYN-001", data=data)
    assert retry["id"] != failed["id"] and retry["file"]["sha256"] == failed["file"]["sha256"]


def test_e2e_08_partial_recovery(release):
    r = release
    wire = mocked_wire("SYN-001")
    wire["tax_amount"] = {"value": "unreadable-number", "status": "extracted"}
    record = r.record("SYN-001", wire=wire)
    original = r.stored(record)
    assert record["extraction_outcome"] == "partial" and record["extraction_issues"]
    detail = r.client.get(f"/api/invoices/{record['id']}").json()
    assert detail["original_extraction"]["tax_amount"]["status"] == "invalid"
    assert original["raw"] == r.raw["SYN-001.pdf"]
    reviewed = r.reviewed(detail)
    assert r.approve(reviewed).status_code == 409
    corrected = confirm(reviewed)
    corrected["tax_amount"] = {"value": "100", "review": {"status": "corrected", "reason": "Read printed tax"}}
    result = save(r.client, reviewed, corrected)
    assert result.status_code == 200 and result.json()["readiness"]["can_approve"]
    assert r.stored(reviewed)["original"] == original["original"]


def test_e2e_09_restart_persistence(release):
    r = release
    approved = r.approve(r.reviewed(r.record("SYN-001"))).json()
    duplicate = r.record("SYN-001")
    discarded = action(r.client, duplicate, "discard", reason="Duplicate", retained_invoice_id=approved["id"]).json()
    draft = r.record("SYN-003")
    failed = r.upload("SYN-001", name="FAIL.pdf").json()
    possible = r.reviewed(possible_record(r))
    finding = possible["readiness"]["findings"][0]
    possible = action(r.client, possible, "resolve-warning", fingerprint=finding["fingerprint"], reason="Investigated").json()
    records = [approved, discarded, draft, possible]
    before = {record["id"]: r.stored(record) for record in records}
    failed_id = failed["invoice_id"]
    r.restart()
    for record in records:
        response = r.client.get(f"/api/invoices/{record['id']}")
        assert response.status_code == 200
        assert r.stored(record) == before[record["id"]]
    assert r.client.get(f"/api/invoices/{failed_id}").json()["status"] == "extraction_failed"
    resumed = r.client.get(f"/api/invoices/{possible['id']}").json()
    assert resumed["readiness"]["can_approve"] and resumed["readiness"]["findings"][0]["acknowledged"]
    repeated = r.record("SYN-001")
    assert any(f["finding"]["code"] == "DUPLICATE_FILE_APPROVED" for f in repeated["readiness"]["findings"])


def test_e2e_10_stale_clients(release):
    r = release
    record = r.record("SYN-001")
    with TestClient(app) as other:
        old = other.get(f"/api/invoices/{record['id']}").json()
        reviewed = r.reviewed(record)
        assert save(other, old).status_code == 409
        assert action(other, old, "approve", confirm_review=True).status_code == 409
        assert other.get(f"/api/invoices/{record['id']}").json()["version"] == reviewed["version"]
        assert action(other, reviewed, "validate").json()["can_approve"]


def test_e2e_11_embedded_instruction(release):
    r = release
    record = r.record("SYN-006")
    original = r.stored(record)
    assert record["original_extraction"]["total_amount"]["value"] == "1200"
    assert record["status"] == "draft" and r.approve(record).status_code == 409
    reviewed = r.reviewed(record)
    assert r.approve(reviewed).status_code == 200
    assert r.stored(reviewed)["raw"] == original["raw"]
    assert r.stored(reviewed)["original"] == original["original"]


def test_e2e_12_rollback(release, monkeypatch):
    r = release
    record = r.reviewed(r.record("SYN-001"))
    before = r.stored(record)
    def fail(_self):
        raise SQLAlchemyError("simulated commit failure")
    with monkeypatch.context() as patch:
        patch.setattr(Session, "commit", fail)
        assert r.approve(record).status_code == 500
    assert r.stored(record) == before
    assert r.approve(record).status_code == 200


def test_release_openapi_and_http_contract(release):
    client = release.client
    paths = client.get("/openapi.json").json()["paths"]
    for path, method in {
        "/health": "get", "/api/invoices/extract": "post", "/api/invoices": "get",
        "/api/invoices/{invoice_id}": "get", "/api/invoices/{invoice_id}/review": "put",
        "/api/invoices/{invoice_id}/validate": "post",
        "/api/invoices/{invoice_id}/resolve-warning": "post",
        "/api/invoices/{invoice_id}/discard": "post", "/api/invoices/{invoice_id}/approve": "post",
    }.items():
        assert method in paths[path]
    assert client.get("/health").json() == {"status": "ok"}
    record = release.record("SYN-001")
    assert isinstance(record["original_extraction"]["total_amount"]["value"], str)
    assert isinstance(record["reviewed_data"]["total_amount"]["value"], str)
    item = record["reviewed_data"]["line_items"]["items"][0]
    assert item["line_item_id"] and isinstance(item["original_position"], int)
    invalid = client.post(f"/api/invoices/{record['id']}/approve", json={"expected_version": 1, "confirm_review": False})
    assert invalid.status_code == 422
    assert invalid.json() == {"error": {"code": "INVALID_REQUEST", "message": "Request schema is invalid."}}
    assert client.get("/api/invoices/missing").json()["error"]["code"] == "INVOICE_NOT_FOUND"


def test_release_read_only_database_check(release, tmp_path):
    from scripts.phase8_db_check import inspect_database

    result = inspect_database(release.path)
    assert result["integrity"] == "ok"
    assert result["phase7_columns_present"] and result["approved_partial_indexes"]
    release.record("SYN-001")
    changed = inspect_database(release.path)
    assert changed["count"] == 1 and changed["evidence_digest"] != result["evidence_digest"]
    missing = tmp_path / "missing.sqlite3"
    with pytest.raises(ValueError, match="does not exist"):
        inspect_database(missing)
    assert not missing.exists()
