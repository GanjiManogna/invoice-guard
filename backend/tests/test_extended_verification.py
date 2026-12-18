"""Extended fixture workflows using synthetic responses and isolated SQLite."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest

from test_api import action, confirm, save
from test_release_e2e import release  # pytest fixture with a forbidden live provider

ROOT = Path(__file__).resolve().parents[2] / "sample_invoices"


def load(number):
    folder = ROOT / ("phase9_layouts" if number <= 9 else "extended_verification")
    row = json.loads((folder / f"SYN-{number:03}.json").read_text(encoding="utf-8"))
    return row, (folder / row["filename"]).read_bytes()


def wire_for(row):
    def field(name, value):
        status = row.get("field_statuses", {}).get(name, "not_present" if value is None else "extracted")
        return {"value": value, "status": status}
    expected = row["expected"]
    items = expected["line_items"]
    return {**{k: field(k, v) for k, v in expected.items() if k != "line_items"},
            "line_items": {"status": "extracted" if items else "not_present",
                           "items": [{k: field(k, v) for k, v in item.items()} for item in items]}}


def upload(release, number, wire=None):
    row, data = load(number)
    release.wires[row["filename"]] = wire if wire is not None else wire_for(row)
    response = release.client.post("/api/invoices/extract", files={
        "file": (row["filename"], data, "image/png" if row["filename"].endswith(".png") else "application/pdf")})
    assert response.status_code == 201, response.text
    record = response.json()
    assert record["file"]["sha256"] == hashlib.sha256(data).hexdigest()
    return record


@pytest.mark.parametrize("number", range(7, 21))
def test_extended_fixture_workflow(release, number):
    if number in (12, 13):
        historical = release.approve(release.reviewed(release.record("SYN-001")))
        assert historical.status_code == 200
    record = upload(release, number)
    original = release.stored(record)
    assert not record["readiness"]["can_approve"]
    reviewed = release.reviewed(record)
    state = action(release.client, reviewed, "validate").json()
    codes = {issue["code"] for issue in state["financial"]["issues"]}
    findings = {entry["finding"]["code"] for entry in state["findings"]}
    if number == 11:
        assert reviewed["reviewed_data"]["total_amount"]["value"] == "125"
        assert "TOTAL_MISMATCH" in codes
    if number == 12:
        assert not findings
    if number == 13:
        assert record["file"]["sha256"] != historical.json()["file"]["sha256"]
        assert "DUPLICATE_IDENTITY_APPROVED" in findings
    if number == 16:
        assert record["original_extraction"]["invoice_date"]["status"] == "ambiguous"
        assert reviewed["reviewed_data"]["invoice_date"]["value"] is None
    if number == 17:
        assert reviewed["reviewed_data"]["currency"]["value"] == "EUR"
    if number == 19:
        assert "NEGATIVE_AMOUNT" in codes
    blocked = number in (10, 11, 13, 16, 18, 19, 20)
    assert state["can_approve"] is not blocked
    result = release.approve(reviewed)
    assert result.status_code == (409 if blocked else 200), result.text
    saved = release.stored(reviewed)
    assert saved["original"] == original["original"] and saved["raw"] == original["raw"]


def test_extraction_mistake_correction_preserves_evidence(release):
    row, _ = load(15)
    wire = wire_for(row)
    wire["total_amount"]["value"] = "49.54"  # simulated extraction error
    record = upload(release, 15, wire)
    before = release.stored(record)
    reviewed = confirm(record)
    reviewed["total_amount"] = {"value": "39.54", "review": {"status": "corrected", "reason": "Read printed total"}}
    response = save(release.client, record, reviewed)
    assert response.status_code == 200
    after = release.stored(response.json())
    assert after["raw"] == before["raw"] and after["original"] == before["original"]
    assert after["reviewed"]["total_amount"]["value"] == "39.54"
    assert response.json()["readiness"]["can_approve"]


def test_invented_unreviewed_value_cannot_approve(release):
    row, _ = load(10)
    wire = wire_for(row)
    wire["invoice_number"] = {"value": "INVENTED", "status": "extracted"}
    record = upload(release, 10, wire)
    assert release.approve(record).status_code == 409
    assert not record["readiness"]["can_approve"]


def test_quote_with_fabricated_invoice_requires_trusted_human(release):
    # The current schema has no document-type verdict. A plausible fabricated
    # response cannot be independently authenticated by arithmetic validation.
    plausible, _ = load(15)
    record = upload(release, 18, wire_for(plausible))
    assert release.approve(record).status_code == 409
    # Simulate an incorrect human attestation to document the trust boundary.
    reviewed = release.reviewed(record)
    assert reviewed["readiness"]["can_approve"]
    assert release.approve(reviewed).status_code == 200
