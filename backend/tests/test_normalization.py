import json

from app.schemas import ExtractionStatus, LineItemCollectionStatus, ReviewStatus, to_reviewed_invoice
from app.services.normalization import ProcessingOutcome, normalize_extraction


def _field(value, status="extracted"):
    return {"value": value, "status": status}


def _item(description="Paper", amount="12.00"):
    return {"description": _field(description), "quantity": _field("1.5"), "unit_price": _field("8.00"), "amount": _field(amount)}


def _response(**updates):
    data = {
        "vendor_name": _field("Northwind"), "invoice_number": _field("INV-4"),
        "invoice_date": _field("2026-05-01"), "due_date": {"status": "unknown"},
        "currency": _field("USD"), "line_items": {"status": "extracted", "items": [_item()]},
        "subtotal": _field("12.00"), "tax_amount": _field("0"),
        "discount_amount": {"status": "not_present"},
        "additional_charges": {"status": "not_applicable", "source_text": "No extra fees"},
        "total_amount": _field("99.00"),
    }
    data.update(updates)
    return json.dumps(data)


def test_valid_response_and_raw_response_are_preserved() -> None:
    raw = _response()
    result = normalize_extraction(raw)
    assert result["outcome"] == ProcessingOutcome.SUCCESSFUL
    assert result["raw_response"] == raw
    assert result["invoice_data"].line_items.items[0].quantity.value == 1.5
    assert result["invoice_data"].total_amount.value == 99  # Printed amount preserved as supplied.


def test_inconsistent_field_isolated_without_discarding_valid_fields() -> None:
    result = normalize_extraction(_response(tax_amount={"value": "18.00", "status": "unreadable"}))
    invoice = result["invoice_data"]
    assert result["outcome"] == ProcessingOutcome.PARTIAL
    assert invoice.tax_amount.status == ExtractionStatus.INVALID and invoice.tax_amount.value is None
    assert invoice.vendor_name.value == "Northwind"
    assert '"value": "18.00"' in result["raw_response"]


def test_bad_date_money_nonfinite_and_status_are_isolated() -> None:
    for name, value in (("invoice_date", _field("31/31/2026")), ("subtotal", _field("$oops")),
                        ("tax_amount", _field("NaN")), ("discount_amount", _field("1", "wat")),
                        ("additional_charges", _field("1", "invalid"))):
        invoice = normalize_extraction(_response(**{name: value}))["invoice_data"]
        assert getattr(invoice, name).status == ExtractionStatus.INVALID
        assert getattr(invoice, name).value is None


def test_missing_fields_default_and_unexpected_properties_are_reported() -> None:
    result = normalize_extraction(_response(unexpected="drop"))
    assert result["invoice_data"].due_date.status == ExtractionStatus.UNKNOWN
    assert any(issue["code"] == "UNEXPECTED_PROPERTY" for issue in result["issues"])


def test_line_items_recover_fields_and_keep_malformed_placeholder_position() -> None:
    raw = _response(line_items={"status": "extracted", "items": [
        _item("first"), {"description": _field("second"), "quantity": _field("NaN")}, "broken", _item("fourth")
    ]})
    invoice = normalize_extraction(raw)["invoice_data"]
    assert invoice.line_items.status == LineItemCollectionStatus.PARTIAL
    assert [item.original_position for item in invoice.line_items.items] == [1, 2, 3, 4]
    assert invoice.line_items.items[1].description.value == "second"
    assert invoice.line_items.items[1].quantity.status == ExtractionStatus.INVALID
    assert invoice.line_items.items[2].description.status == ExtractionStatus.UNKNOWN
    assert len({item.line_item_id for item in invoice.line_items.items}) == 4


def test_absent_and_unreadable_collection_remain_distinct() -> None:
    absent = normalize_extraction(_response(line_items={"status": "not_present", "items": []}))["invoice_data"].line_items
    unreadable = normalize_extraction(_response(line_items={"status": "unreadable", "items": []}))["invoice_data"].line_items
    assert absent.status == LineItemCollectionStatus.NOT_PRESENT
    assert unreadable.status == LineItemCollectionStatus.UNREADABLE


def test_invalid_json_duplicate_keys_and_non_object_fail_controlled() -> None:
    for raw, expected in (("{bad", "INVALID_JSON"), ('{"vendor_name":{},"vendor_name":{}}', "DUPLICATE_JSON_KEY"), ('[]', "INVALID_RESPONSE_STRUCTURE")):
        result = normalize_extraction(raw)
        assert result["outcome"] == ProcessingOutcome.FAILED
        assert result["invoice_data"] is None
        assert result["issues"][0]["code"] == expected


def test_mapping_keeps_ai_extracted_data_unreviewed_or_unresolved_and_independent() -> None:
    invoice = normalize_extraction(_response(tax_amount={"status": "unreadable"}))["invoice_data"]
    reviewed = to_reviewed_invoice(invoice)
    assert reviewed.vendor_name.review.status == ReviewStatus.UNREVIEWED
    assert reviewed.tax_amount.review.status == ReviewStatus.UNRESOLVED
    reviewed.vendor_name.value = "Changed by clerk"
    reviewed.line_items.items[0].amount.value = 0
    assert invoice.vendor_name.value == "Northwind"
    assert invoice.line_items.items[0].amount.value == 12


def test_exact_fractional_json_number_and_zero_survive_mapping_roundtrip() -> None:
    raw = '{"subtotal":{"value":123456789.123456789,"status":"extracted"},"tax_amount":{"value":0,"status":"extracted"}}'
    result = normalize_extraction(raw)
    invoice = result["invoice_data"]
    assert invoice.subtotal.value == Decimal("123456789.123456789")
    assert invoice.tax_amount.value == Decimal("0")
    assert invoice.discount_amount.value is None
    restored = reconstruct_invoice_data(invoice.model_dump_json())
    reviewed = to_reviewed_invoice(restored)
    assert reviewed.tax_amount.value == Decimal("0")
    assert reviewed.discount_amount.value is None


def test_boolean_page_number_is_sanitized_and_raw_retained() -> None:
    raw = '{"total_amount":{"value":"4.20","status":"extracted","page_number":true}}'
    result = normalize_extraction(raw)
    field = result["invoice_data"].total_amount
    assert field.status == ExtractionStatus.INVALID
    assert field.page_number is None
    assert result["raw_response"] == raw
    assert any(issue["code"] == "INCONSISTENT_FIELD_METADATA" for issue in result["issues"])


def test_external_invalid_collection_and_scalar_status_are_reported() -> None:
    for raw in (
        '{"tax_amount":{"value":null,"status":"invalid"}}',
        '{"line_items":{"status":"invalid","items":[]}}',
    ):
        result = normalize_extraction(raw)
        assert result["outcome"] != ProcessingOutcome.SUCCESSFUL
        assert result["issues"]
        assert result["raw_response"] == raw
    collection = normalize_extraction('{"vendor_name":{"value":"Recovered","status":"extracted"},"line_items":{"status":"invalid","items":[]}}')
    assert collection["invoice_data"].vendor_name.value == "Recovered"
    assert collection["invoice_data"].line_items.status == LineItemCollectionStatus.INVALID
    assert any(issue["code"] == "INVALID_LINE_ITEM_COLLECTION" for issue in collection["issues"])


def test_empty_partial_collection_is_invalid_with_issue() -> None:
    raw = '{"line_items":{"status":"partial","items":[]}}'
    result = normalize_extraction(raw)
    assert result["invoice_data"].line_items.status == LineItemCollectionStatus.INVALID
    assert any(issue["code"] == "INVALID_LINE_ITEM_COLLECTION" for issue in result["issues"])
    assert result["outcome"] == ProcessingOutcome.PARTIAL


def test_numeric_boolean_and_ambiguous_dates_rejected_and_raw_exact_on_all_outcomes() -> None:
    cases = [
        ('{"invoice_date":{"value":20260102,"status":"extracted"}}', ProcessingOutcome.PARTIAL),
        ('{"invoice_date":{"value":true,"status":"extracted"}}', ProcessingOutcome.PARTIAL),
        ('{"x":', ProcessingOutcome.FAILED),
        ('{"tax_amount":{"value":"7","status":"unreadable"}}', ProcessingOutcome.PARTIAL),
        ('{}', ProcessingOutcome.SUCCESSFUL),
    ]
    for raw, expected in cases:
        result = normalize_extraction(raw)
        assert result["raw_response"] == raw
        assert result["outcome"] == expected


def test_boolean_monetary_value_is_rejected() -> None:
    raw = '{"subtotal":{"value":true,"status":"extracted"}}'
    result = normalize_extraction(raw)
    assert result["invoice_data"].subtotal.status == ExtractionStatus.INVALID
    assert result["invoice_data"].subtotal.value is None


from decimal import Decimal
from app.schemas import reconstruct_invoice_data
