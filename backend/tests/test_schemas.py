from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas import (
    ExtractionStatus, ExtractedField, ExtractedLineItem, ExtractedLineItemCollection,
    GeminiInvoiceWire, InvoiceData, LineItemCollectionStatus, ReviewStatus,
    ReviewedField, ReviewedLineItemCollection, WireCollectionStatus, to_reviewed_invoice,
    reconstruct_invoice_data,
)


def test_typed_fields_decimal_serialization_and_missing_default() -> None:
    assert ExtractedField[str](value="North", status="extracted").value == "North"
    assert ExtractedField[date](value="2026-12-17", status="extracted").value == date(2026, 12, 17)
    amount = ExtractedField[Decimal](value="0.10", status="extracted")
    assert amount.model_dump(mode="json")["value"] == "0.10"
    assert ExtractedField[Decimal]().status == ExtractionStatus.UNKNOWN
    assert InvoiceData().tax_amount.value is None


@pytest.mark.parametrize("kwargs", [
    {"value": None, "status": "extracted"},
    {"value": "  ", "status": "extracted"},
    {"value": "18", "status": "unreadable"},
    {"value": None, "status": "not_applicable"},
    {"value": "x", "status": "extracted", "page_number": 0},
    {"value": "x", "status": "extracted", "extra": True},
])
def test_inconsistent_field_rejected(kwargs: dict) -> None:
    with pytest.raises(ValidationError):
        ExtractedField[str](**kwargs)


def test_unresolved_not_applicable_and_decimal_precision_are_preserved() -> None:
    assert ExtractedField[str](status="unreadable").value is None
    assert ExtractedField[str](status="not_applicable", source_text="N/A").status == ExtractionStatus.NOT_APPLICABLE
    quantity = ExtractedField[Decimal](value="0.125", status="extracted").value
    unit_price = ExtractedField[Decimal](value="12.345678901", status="extracted").value
    assert quantity * unit_price == Decimal("1.543209862625")
    assert ExtractedField[Decimal](value="-9.99", status="extracted").value == Decimal("-9.99")
    assert ExtractedField[Decimal](value="99", status="extracted").value == Decimal("99")
    with pytest.raises(ValidationError):
        ExtractedField[date](value="not a date", status="extracted")
    with pytest.raises(ValidationError):
        ExtractedField[Decimal](value="not money", status="extracted")
    for non_finite in ("NaN", "Infinity", "-Infinity"):
        with pytest.raises(ValidationError):
            ExtractedField[Decimal](value=Decimal(non_finite), status="extracted")
    with pytest.raises(ValidationError):
        ExtractedField[str](value=None, status="invalid")


def _complete_item(position: int = 1) -> ExtractedLineItem:
    return ExtractedLineItem(
        original_position=position,
        description=ExtractedField[str](value=f"item {position}", status="extracted"),
        quantity=ExtractedField[Decimal](value="1", status="extracted"),
        unit_price=ExtractedField[Decimal](value="2", status="extracted"),
        amount=ExtractedField[Decimal](value="2", status="extracted"),
    )


def test_independent_defaults_and_collection_consistency() -> None:
    first, second = InvoiceData(), InvoiceData()
    first.line_items.items.append(_complete_item())
    assert not second.line_items.items
    assert ExtractedLineItemCollection(status="extracted", items=[_complete_item()])
    with pytest.raises(ValidationError):
        ExtractedLineItemCollection(status="extracted", items=[])
    with pytest.raises(ValidationError):
        ExtractedLineItemCollection(status="not_present", items=[_complete_item()])


def test_field_metadata_stays_with_item_when_reordered_and_review_copy_is_independent() -> None:
    one, two = _complete_item(1), _complete_item(2)
    invoice = InvoiceData(line_items=ExtractedLineItemCollection(status="extracted", items=[one, two]))
    invoice.total_amount = ExtractedField[Decimal](value="999", status="extracted")
    reviewed = to_reviewed_invoice(invoice)
    assert reviewed.total_amount.review.status == ReviewStatus.UNREVIEWED
    assert [i.description.value for i in reversed(invoice.line_items.items)] == ["item 2", "item 1"]
    reviewed.line_items.items[0].description.value = "corrected text"
    assert invoice.line_items.items[0].description.value == "item 1"
    assert invoice.line_items.items[0].description.source_text is None
    assert reviewed.tax_amount.value is None
    assert ReviewedField[Decimal](value=Decimal("0"), review={"status": "unreviewed"}).value == Decimal("0")


def test_review_rules() -> None:
    with pytest.raises(ValidationError):
        ReviewedField[str](value=None, review={"status": "confirmed"})
    with pytest.raises(ValidationError):
        ReviewedField[str](value="new", review={"status": "corrected"})
    with pytest.raises(ValidationError):
        ReviewedField[str](value="x", review={"status": "unresolved"})
    with pytest.raises(ValidationError):
        ReviewedField[str](value="x", review={"status": "confirmed_not_applicable"})
    assert ReviewedField[str](value=None, review={"status": "confirmed_not_applicable", "reason": "Not charged"})


def test_wire_contract_is_json_compatible_and_excludes_backend_values() -> None:
    wire = GeminiInvoiceWire.model_validate({
        "invoice_date": {"value": "2026-01-02", "status": "extracted"},
        "line_items": {"status": "extracted", "items": [{"quantity": {"value": "0.25", "status": "extracted"}}]},
        "subtotal": {"value": "10.123", "status": "extracted"},
    })
    payload = wire.model_dump(mode="json")
    assert payload["subtotal"]["value"] == "10.123"
    assert payload["invoice_date"]["value"] == "2026-01-02"
    assert payload["line_items"]["items"][0]["quantity"]["value"] == "0.25"
    assert "line_item_id" not in str(payload)
    with pytest.raises(ValidationError):
        GeminiInvoiceWire.model_validate({"subtotal": {"status": "invalid"}})
    assert "invalid" not in {status.value for status in WireCollectionStatus}
    with pytest.raises(ValidationError):
        GeminiInvoiceWire.model_validate({"line_items": {"status": "invalid", "items": []}})


@pytest.mark.parametrize("trusted", [False, True])
@pytest.mark.parametrize("payload,accepted", [
    ({"value": "ok", "status": "extracted"}, True),
    ({"value": None, "status": "invalid"}, None),
    ({"value": "bad", "status": "invalid"}, False),
    ({"value": None, "status": "extracted"}, False),
    ({"value": "ok", "status": "extracted", "page_number": True}, False),
    ({"value": None, "status": "not_applicable"}, False),
    ({"value": "NaN", "status": "extracted"}, False),
    ({"value": "ok", "status": "extracted", "unexpected": 1}, False),
])
def test_trusted_context_adds_only_internal_invalid_status_permission(trusted, payload, accepted) -> None:
    context = {"allow_internal_status": True} if trusted else None
    if payload["status"] == "invalid" and payload["value"] is None:
        expected = trusted
    else:
        expected = accepted
    validate = lambda: ExtractedField[Decimal if payload.get("value") == "NaN" else str].model_validate(payload, context=context)
    if expected:
        validate()
    else:
        with pytest.raises(ValidationError):
            validate()


def test_trusted_reconstruction_round_trips_invalid_nested_fields() -> None:
    raw = {
        "vendor_name": {"value": "Northwind", "status": "extracted", "source_text": "Vendor Northwind", "page_number": 1},
        "invoice_date": {"value": "2026-01-05", "status": "extracted"},
        "tax_amount": {"value": None, "status": "invalid", "note": "Bad source amount"},
        "line_items": {"status": "partial", "items": [
            {"line_item_id": "a", "original_position": 1, "description": {"value": None, "status": "invalid", "page_number": 2}},
            {"line_item_id": "b", "original_position": 2, "quantity": {"value": "0.125", "status": "extracted", "source_text": "1/8"}},
        ]},
        "subtotal": {"value": "123456789.123456789", "status": "extracted"},
    }
    original = reconstruct_invoice_data(raw)
    json_text = original.model_dump_json()
    restored = reconstruct_invoice_data(json_text)
    restored_dict = reconstruct_invoice_data(original.model_dump(mode="json"))
    assert restored.tax_amount.status == ExtractionStatus.INVALID
    assert restored.subtotal.value == Decimal("123456789.123456789")
    assert restored.invoice_date.value == date(2026, 1, 5)
    assert [(item.line_item_id, item.original_position) for item in restored.line_items.items] == [("a", 1), ("b", 2)]
    assert restored.line_items.items[0].description.status == ExtractionStatus.INVALID
    assert restored.line_items.items[1].quantity.value == Decimal("0.125")
    assert restored_dict.line_items.status == LineItemCollectionStatus.PARTIAL


@pytest.mark.parametrize("bad", [
    {"tax_amount": {"value": "5", "status": "invalid"}},
    {"vendor_name": {"value": None, "status": "invalid", "page_number": True}},
    {"vendor_name": {"value": None, "status": "not_applicable"}},
    {"subtotal": {"value": "NaN", "status": "extracted"}},
    {"unexpected": "field"},
    {"line_items": {"status": "extracted", "items": []}},
])
def test_trusted_reconstruction_does_not_bypass_validation(bad) -> None:
    with pytest.raises(ValidationError):
        reconstruct_invoice_data(bad)


def test_invalid_extraction_collection_requires_trusted_validation() -> None:
    payload = {"line_items": {"status": "invalid", "items": []}}
    with pytest.raises(ValidationError):
        InvoiceData.model_validate(payload)
    with pytest.raises(ValidationError):
        InvoiceData.model_validate_json(__import__("json").dumps(payload))
    assert reconstruct_invoice_data(payload).line_items.status == LineItemCollectionStatus.INVALID
    assert reconstruct_invoice_data(__import__("json").dumps(payload)).line_items.status == LineItemCollectionStatus.INVALID


def test_trusted_invalid_collection_still_checks_structure() -> None:
    with pytest.raises(ValidationError):
        reconstruct_invoice_data({"line_items": {"status": "invalid", "items": [_complete_item().model_dump(mode="json"), _complete_item().model_dump(mode="json")]}})


@pytest.mark.parametrize("status,items", [
    (LineItemCollectionStatus.EXTRACTED, []),
    (LineItemCollectionStatus.NOT_PRESENT, [_complete_item()]),
])
def test_reviewed_collection_rejects_contradictions(status, items) -> None:
    from app.schemas import ReviewedLineItem
    converted = [ReviewedLineItem(line_item_id=i.line_item_id, original_position=i.original_position) for i in items]
    with pytest.raises(ValidationError):
        ReviewedLineItemCollection(status=status, items=converted)


def test_reviewed_collection_rejects_duplicate_ids_and_positions() -> None:
    from app.schemas import ReviewedLineItem
    duplicate_id = [ReviewedLineItem(line_item_id="same", original_position=n) for n in (1, 2)]
    duplicate_pos = [ReviewedLineItem(line_item_id=str(n), original_position=1) for n in (1, 2)]
    for items in (duplicate_id, duplicate_pos):
        with pytest.raises(ValidationError):
            ReviewedLineItemCollection(status=LineItemCollectionStatus.PARTIAL, items=items)


def test_reviewed_collection_rejects_empty_partial_and_unresolved_complete_item() -> None:
    from app.schemas import ReviewedLineItem
    with pytest.raises(ValidationError):
        ReviewedLineItemCollection(status=LineItemCollectionStatus.PARTIAL, items=[])
    with pytest.raises(ValidationError):
        ReviewedLineItemCollection(status=LineItemCollectionStatus.EXTRACTED, items=[ReviewedLineItem(line_item_id="x", original_position=1)])


def test_reviewed_collection_accepts_partial_and_unreviewed_extracted_values() -> None:
    from app.schemas import ReviewedLineItem
    partial = ReviewedLineItemCollection(status=LineItemCollectionStatus.PARTIAL, items=[ReviewedLineItem(line_item_id="partial", original_position=1)])
    complete = ReviewedLineItemCollection(status=LineItemCollectionStatus.EXTRACTED, items=[ReviewedLineItem(
        line_item_id="extracted", original_position=1,
        description={"value": "chairs", "review": {"status": "unreviewed"}},
    )])
    assert partial.status == LineItemCollectionStatus.PARTIAL
    assert complete.items[0].description.review.status == ReviewStatus.UNREVIEWED


@pytest.mark.parametrize("status", ["confirmed", "corrected"])
@pytest.mark.parametrize("value", ["", "   ", "\t"])
def test_blank_reviewed_text_cannot_be_confirmed_or_corrected(status, value) -> None:
    payload = {"status": status, "reason": "Correction"} if status == "corrected" else {"status": status}
    with pytest.raises(ValidationError):
        ReviewedField[str](value=value, review=payload)


@pytest.mark.parametrize("reason", [None, "", "   "])
def test_confirmed_not_applicable_requires_nonblank_reason(reason) -> None:
    with pytest.raises(ValidationError):
        ReviewedField[str](value=None, review={"status": "confirmed_not_applicable", "reason": reason})


def test_reviewed_invoice_roundtrip_preserves_review_and_collection_data() -> None:
    from app.schemas import ReviewedInvoiceData, ReviewedLineItem
    reviewed = ReviewedInvoiceData(
        invoice_date={"value": date(2026, 2, 3), "review": {"status": "corrected", "reason": "Clerk checked source"}},
        total_amount={"value": Decimal("123456789.123456789"), "review": {"status": "confirmed"}},
        line_items={"status": "partial", "items": [ReviewedLineItem(
            line_item_id="stable-id", original_position=4,
            quantity={"value": Decimal("0.25"), "review": {"status": "unreviewed"}},
        )]},
    )
    restored = ReviewedInvoiceData.model_validate_json(reviewed.model_dump_json())
    assert restored.invoice_date.value == date(2026, 2, 3)
    assert restored.invoice_date.review.reason == "Clerk checked source"
    assert restored.total_amount.value == Decimal("123456789.123456789")
    assert restored.line_items.status == LineItemCollectionStatus.PARTIAL
    assert restored.line_items.items[0].line_item_id == "stable-id"
    assert restored.line_items.items[0].original_position == 4
    assert restored.line_items.items[0].quantity.value == Decimal("0.25")
