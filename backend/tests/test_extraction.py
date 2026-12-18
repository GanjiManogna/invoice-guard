"""Offline contract tests for the Gemini transcription boundary."""

import hashlib
import json
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from google.genai import errors
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.schemas import GeminiInvoiceWire, ReviewStatus, to_reviewed_invoice
from app.services.extraction import MAX_OUTPUT_TOKENS, SYSTEM_INSTRUCTION, extract_invoice
from app.services.normalization import ProcessingOutcome


def field(value, **metadata):
    return {"value": value, "status": "extracted", **metadata}


def payload():
    return {
        "vendor_name": field("Example Lantern", source_text="Example Lantern", page_number=1),
        "invoice_number": field("0007"),
        "subtotal": field("700"), "tax_amount": field("126"), "total_amount": field("826"),
        "line_items": {"status": "extracted", "items": [
            {"description": field("Fixture"), "quantity": field("3"),
             "unit_price": field("250"), "amount": field("700")}]},
    }


def response(text, finish="STOP", block=None):
    return SimpleNamespace(text=text, candidates=[SimpleNamespace(finish_reason=finish)],
                           prompt_feedback=SimpleNamespace(block_reason=block))


@pytest.fixture
def config():
    return Settings(_env_file=None, gemini_api_key="fake-test-key",
                    gemini_model="test-flash", gemini_timeout_seconds=5)


@pytest.fixture
def harness(config):
    client = Mock()
    client.models.generate_content.return_value = response(json.dumps(payload()))
    factory = Mock(return_value=client)
    sleep = Mock()

    def run(data=b"%PDF-original", name="invoice.pdf", mime=None):
        return extract_invoice(data, name, mime, config=config, client_factory=factory, sleep=sleep)
    return run, client, factory, sleep


def api_error(code, message="provider failure"):
    return errors.APIError(code, {"error": {"code": code, "message": message}})


def test_missing_key_and_application_endpoints():
    factory = Mock()
    result = extract_invoice(b"%PDF-x", "x.pdf", config=Settings(_env_file=None, gemini_api_key=""),
                             client_factory=factory)
    assert result.error_category == "configuration"
    assert result.attempts == 0
    factory.assert_not_called()
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/health").status_code == 200


@pytest.mark.parametrize("data,name,mime,expected", [
    (b"%PDF-x", "x.PDF", None, "application/pdf"),
    (b"\x89PNG\r\n\x1a\nx", "x.png", "image/png", "image/png"),
    (b"\xff\xd8\xffx", "x.JPEG", None, "image/jpeg"),
    (b"\xff\xd8\xffx", "x.JPG", "application/octet-stream", "image/jpeg"),
])
def test_supported_original_bytes(harness, data, name, mime, expected):
    run, client, _, _ = harness
    result = run(data, name, mime)
    request = client.models.generate_content.call_args.kwargs
    assert result.file.mime_type == expected
    assert request["contents"][0].inline_data.data == data
    assert request["contents"][0].inline_data.mime_type == expected


@pytest.mark.parametrize("data,name,mime,category", [
    (b"", "x.pdf", None, "empty_file"),
    (b"%PDF-x", "x.txt", None, "unsupported_extension"),
    (b"%PDF-x", "x.pdf", "text/plain", "mime_mismatch"),
    (b"%PDF-x", "x.png", None, "signature_mismatch"),
    (b"garbage", "x.jpg", "image/jpeg", "signature_mismatch"),
])
def test_invalid_file_never_sent(harness, data, name, mime, category):
    run, client, factory, _ = harness
    result = run(data, name, mime)
    assert result.error_category == category
    assert result.normalization["outcome"] == ProcessingOutcome.FAILED
    assert result.attempts == 0
    factory.assert_not_called()
    client.models.generate_content.assert_not_called()


def test_size_boundary(config, harness):
    config.max_upload_size_mb = 1
    run, client, _, _ = harness
    data = b"%PDF-" + b"x" * (1024 * 1024 - 5)
    assert run(data).error_category is None
    assert run(data + b"x").error_category == "file_too_large"
    assert client.models.generate_content.call_count == 1


def test_hash_is_of_original_bytes(harness):
    run, _, _, _ = harness
    first = run(b"%PDF-a", "a.pdf").file.sha256
    assert first == hashlib.sha256(b"%PDF-a").hexdigest()
    assert run(b"%PDF-a", "b.pdf").file.sha256 == first
    assert run(b"%PDF-b").file.sha256 != first


def test_structured_request(harness):
    run, client, _, _ = harness
    run()
    request = client.models.generate_content.call_args.kwargs
    cfg = request["config"]
    assert request["model"] == "test-flash"
    assert cfg.system_instruction == SYSTEM_INSTRUCTION
    assert cfg.response_mime_type == "application/json"
    assert cfg.response_json_schema == GeminiInvoiceWire.model_json_schema()
    assert cfg.max_output_tokens == MAX_OUTPUT_TOKENS
    assert cfg.automatic_function_calling.disable
    assert not cfg.tools and not cfg.tool_config
    client.close.assert_called_once()


def test_success_matches_persistence_input(harness):
    run, _, _, _ = harness
    result = run()
    normalized = result.normalization
    assert normalized["outcome"] == ProcessingOutcome.SUCCESSFUL
    assert normalized["invoice_data"].invoice_number.value == "0007"
    assert normalized["invoice_data"].line_items.items[0].original_position == 1
    assert to_reviewed_invoice(normalized["invoice_data"]).vendor_name.review.status == ReviewStatus.UNREVIEWED
    assert result.attempts == 1 and result.duration_seconds >= 0


def test_partial_recovery_and_source_evidence(harness):
    run, client, _, _ = harness
    data = payload()
    data["tax_amount"] = field("not a number")
    data["invoice_number"] = field("0007", page_number=0)
    client.models.generate_content.return_value = response(json.dumps(data))
    result = run().normalization
    assert result["outcome"] == ProcessingOutcome.PARTIAL
    assert result["invoice_data"].vendor_name.source_text == "Example Lantern"
    assert result["invoice_data"].vendor_name.page_number == 1
    assert result["invoice_data"].tax_amount.status.value == "invalid"
    assert result["issues"]


@pytest.mark.parametrize("raw", [None, "", "  ", "{broken", "not JSON", "{}",
                                '{"vendor_name":{"status":"unknown","value":null}}'])
def test_unusable_output(harness, raw):
    run, client, _, _ = harness
    client.models.generate_content.return_value = response(raw)
    result = run()
    assert result.normalization["outcome"] == ProcessingOutcome.FAILED
    assert result.normalization["invoice_data"] is None
    assert result.raw_response == raw
    assert result.attempts == 1


def test_missing_zero_and_nonapplicability_are_distinct(harness):
    run, client, _, _ = harness
    data = payload()
    data["tax_amount"] = {"status": "not_present", "value": None}
    data["discount_amount"] = field("0")
    data["additional_charges"] = {"status": "not_applicable", "value": None, "source_text": "No charges"}
    client.models.generate_content.return_value = response(json.dumps(data))
    invoice = run().normalization["invoice_data"]
    assert invoice.tax_amount.value is None
    assert invoice.discount_amount.value == Decimal("0")
    assert invoice.additional_charges.status.value == "not_applicable"
    assert to_reviewed_invoice(invoice).additional_charges.review.status == ReviewStatus.UNRESOLVED


def test_printed_discrepancy_is_not_repaired(harness):
    run, _, _, _ = harness
    invoice = run().normalization["invoice_data"]
    assert invoice.line_items.items[0].amount.value == Decimal("700")
    assert invoice.subtotal.value == Decimal("700")
    assert invoice.tax_amount.value == Decimal("126")
    assert invoice.total_amount.value == Decimal("826")


def test_raw_is_exact_even_with_extra_and_invalid_fields(harness):
    run, client, _, _ = harness
    data = payload()
    data["extra"] = "unexpected"
    data["tax_amount"] = field("bad")
    raw = " \n" + json.dumps(data) + "\n "
    client.models.generate_content.return_value = response(raw)
    result = run()
    assert result.raw_response == raw
    assert result.normalization["outcome"] == ProcessingOutcome.PARTIAL
    assert result.normalization["invoice_data"].tax_amount.value is None


@pytest.mark.parametrize("code,category", [(401, "authentication"), (403, "authentication"),
                                          (404, "model_unavailable"), (400, "invalid_request"),
                                          (422, "provider_error")])
def test_permanent_errors_do_not_retry(harness, code, category):
    run, client, _, sleep = harness
    client.models.generate_content.side_effect = api_error(code, "fake-test-key")
    result = run()
    assert result.error_category == category and result.attempts == 1
    assert "fake-test-key" not in repr(result)
    sleep.assert_not_called()


@pytest.mark.parametrize("failure", [httpx.ReadTimeout("secret"), httpx.ConnectError("secret"),
                                      api_error(429), api_error(503)])
def test_transient_retry_then_success(harness, failure):
    run, client, _, sleep = harness
    client.models.generate_content.side_effect = [failure, response(json.dumps(payload()))]
    result = run()
    assert result.attempts == 2 and result.error_category is None
    assert client.models.generate_content.call_count == 2
    sleep.assert_called_once()


def test_retry_exhaustion_and_quota(harness):
    run, client, _, sleep = harness
    client.models.generate_content.side_effect = httpx.ReadTimeout("secret")
    result = run()
    assert result.error_category == "timeout" and result.attempts == 2
    sleep.assert_called_once()
    client.models.generate_content.reset_mock()
    client.models.generate_content.side_effect = api_error(429, "daily quota exhausted")
    assert run().error_category == "quota_exhausted"
    assert client.models.generate_content.call_count == 1


def test_provider_retry_guidance_is_bounded(harness):
    run, client, _, sleep = harness
    failure = api_error(429)
    failure.response = SimpleNamespace(headers={"retry-after": "20"})
    client.models.generate_content.side_effect = failure
    assert run().attempts == 1
    sleep.assert_not_called()


def test_optional_sdk_httpx2_network_errors(harness):
    httpx2 = pytest.importorskip("httpx2")
    run, client, _, sleep = harness
    client.models.generate_content.side_effect = [
        httpx2.ConnectError("private"), response(json.dumps(payload())),
    ]
    assert run().attempts == 2
    sleep.assert_called_once()


def test_oversized_response_preserved_but_not_parsed(harness, monkeypatch):
    from app.services import extraction
    monkeypatch.setattr(extraction, "MAX_RESPONSE_CHARS", 4)
    run, client, _, _ = harness
    client.models.generate_content.return_value = response("12345")
    result = run()
    assert result.error_category == "response_too_large"
    assert result.raw_response == "12345"
    assert result.normalization["invoice_data"] is None


@pytest.mark.parametrize("finish,block,category", [("MAX_TOKENS", None, "truncated"),
                                                  ("SAFETY", None, "safety_blocked"),
                                                  ("STOP", "SAFETY", "safety_blocked"),
                                                  ("OTHER", None, "incomplete_response")])
def test_incomplete_provider_response_is_not_usable(harness, finish, block, category):
    run, client, _, _ = harness
    raw = json.dumps(payload())
    client.models.generate_content.return_value = response(raw, finish, block)
    result = run()
    assert result.error_category == category
    assert result.raw_response == raw
    assert result.normalization["invoice_data"] is None
    assert result.attempts == 1


def test_secret_not_in_settings_or_errors(config, harness, caplog):
    run, client, _, _ = harness
    client.models.generate_content.side_effect = api_error(403, config.gemini_api_key)
    result = run()
    assert config.gemini_api_key not in repr(config)
    assert config.gemini_api_key not in repr(result)
    assert config.gemini_api_key not in caplog.text


def test_no_database_or_input_mutation(harness, monkeypatch):
    from app.services import duplicates, persistence
    forbidden = Mock(side_effect=AssertionError("unexpected persistence or duplicate call"))
    monkeypatch.setattr(persistence, "create_invoice", forbidden)
    monkeypatch.setattr(persistence, "approve_invoice", forbidden, raising=False)
    monkeypatch.setattr(duplicates, "detect_duplicates", forbidden, raising=False)
    run, _, _, _ = harness
    data = b"%PDF-original"
    result = run(data)
    assert data == b"%PDF-original"
    assert result.normalization["outcome"] == ProcessingOutcome.SUCCESSFUL
    forbidden.assert_not_called()
