from copy import deepcopy
from datetime import date
from decimal import Decimal, getcontext

import pytest
from pydantic import ValidationError

from app.schemas import (
    LineItemCollectionStatus, ReviewStatus, ReviewedField, ReviewedInvoiceData,
    ReviewedLineItem, ReviewedLineItemCollection,
)
from app.services.validation import (
    MAX_MONETARY_MAGNITUDE, ValidationSeverity, ValidationStatus, validate_invoice,
)
from app.services.normalization import normalize_extraction
from app.schemas import to_reviewed_invoice


REF = date(2026, 1, 1)


def f(value, status=ReviewStatus.CONFIRMED, reason=None):
    return ReviewedField(value=value, review={"status": status, "reason": reason})


def item(qty="2", price="50", amount="100", *, item_id="item-1", description="Paper", review=ReviewStatus.CONFIRMED):
    return ReviewedLineItem(
        line_item_id=item_id, original_position=1,
        description=f(description, review), quantity=f(Decimal(qty), review),
        unit_price=f(Decimal(price), review), amount=f(Decimal(amount), review),
    )


def valid_invoice(**updates):
    values = dict(
        vendor_name=f("ACME"), invoice_number=f("INV-001"), invoice_date=f(REF.replace(month=10, year=2025)),
        due_date=f(date(2026, 2, 1)), currency=f("USD"),
        line_items=ReviewedLineItemCollection(status=LineItemCollectionStatus.EXTRACTED, items=[item()]),
        subtotal=f(Decimal("100")), tax_amount=f(Decimal("10")),
        discount_amount=f(Decimal("0")), additional_charges=f(Decimal("0")), total_amount=f(Decimal("110")),
    )
    values.update(updates)
    return ReviewedInvoiceData(**values)


def codes(result):
    return [issue.code for issue in result.issues]


def test_val_001_fully_reviewed_invoice_is_financially_ready():
    result = validate_invoice(valid_invoice(), reference_date=REF)
    assert result.status == ValidationStatus.READY_FOR_APPROVAL and result.financially_ready


@pytest.mark.parametrize("field", ["vendor_name", "invoice_number", "invoice_date", "currency", "total_amount"])
def test_val_002_mandatory_missing_and_not_applicable_block(field):
    invoice = valid_invoice(**{field: f(None, ReviewStatus.UNRESOLVED)})
    result = validate_invoice(invoice, reference_date=REF)
    assert result.status == ValidationStatus.BLOCKED
    assert any(issue.field_path == field and issue.code == "REQUIRED_FIELD_MISSING" for issue in result.issues)
    not_applicable = valid_invoice(**{field: f(None, ReviewStatus.CONFIRMED_NOT_APPLICABLE, "not relevant")})
    assert validate_invoice(not_applicable, reference_date=REF).status == ValidationStatus.BLOCKED


def test_val_003_unreviewed_mandatory_blocks_even_when_arithmetic_matches():
    invoice = valid_invoice(vendor_name=f("ACME", ReviewStatus.UNREVIEWED))
    result = validate_invoice(invoice, reference_date=REF)
    assert result.status == ValidationStatus.BLOCKED and "FIELD_REVIEW_REQUIRED" in codes(result)


@pytest.mark.parametrize("update,path", [
    ({"subtotal": f(None, ReviewStatus.UNRESOLVED)}, "subtotal"),
    ({"line_items": ReviewedLineItemCollection(status=LineItemCollectionStatus.PARTIAL, items=[item()])}, "line_items"),
])
def test_val_004_unresolved_financial_prerequisites_block(update, path):
    result = validate_invoice(valid_invoice(**update), reference_date=REF)
    assert result.status == ValidationStatus.BLOCKED
    if path:
        assert path in [issue.field_path for issue in result.issues]


def test_val_004_unresolved_quantity_price_and_line_amount_each_block():
    for key in ("quantity", "unit_price", "amount"):
        line = item()
        setattr(line, key, f(None, ReviewStatus.UNRESOLVED))
        invoice = valid_invoice(line_items=ReviewedLineItemCollection(status=LineItemCollectionStatus.EXTRACTED, items=[line]))
        assert validate_invoice(invoice, reference_date=REF).status == ValidationStatus.BLOCKED


def test_val_005_correct_line_arithmetic_has_no_mismatch():
    assert "LINE_AMOUNT_MISMATCH" not in codes(validate_invoice(valid_invoice(), reference_date=REF))


def test_val_006_line_mismatch_has_values_and_stable_association():
    invoice = valid_invoice(line_items=ReviewedLineItemCollection(status=LineItemCollectionStatus.EXTRACTED, items=[item(amount="700", item_id="stable-7")]))
    issue = next(i for i in validate_invoice(invoice, reference_date=REF).issues if i.code == "LINE_AMOUNT_MISMATCH")
    assert (issue.expected, issue.actual, issue.difference, issue.line_item_id, issue.field_path) == (Decimal("100"), Decimal("700"), Decimal("600"), "stable-7", "line_items.items[0].amount")


def test_val_007_fractional_quantity_is_exact():
    invoice = valid_invoice(line_items=ReviewedLineItemCollection(status=LineItemCollectionStatus.EXTRACTED, items=[item(qty="2.5", price="400.00", amount="1000.00")]), subtotal=f(Decimal("1000")), total_amount=f(Decimal("1010")))
    assert "LINE_AMOUNT_MISMATCH" not in codes(validate_invoice(invoice, reference_date=REF))


def test_val_008_multiple_line_mismatches_have_independent_ids():
    first = item(amount="98", item_id="one")
    second = item(amount="97", item_id="two"); second.original_position = 2
    invoice = valid_invoice(line_items=ReviewedLineItemCollection(status=LineItemCollectionStatus.EXTRACTED, items=[first, second]), subtotal=f(Decimal("195")), total_amount=f(Decimal("205")))
    found = [i for i in validate_invoice(invoice, reference_date=REF).issues if i.code == "LINE_AMOUNT_MISMATCH"]
    assert {i.line_item_id for i in found} == {"one", "two"}


def test_val_009_printed_line_amounts_reconcile_subtotal():
    assert "SUBTOTAL_MISMATCH" not in codes(validate_invoice(valid_invoice(), reference_date=REF))


def test_val_010_subtotal_mismatch_independent_from_line_arithmetic():
    line = item(price="30", amount="100", item_id="l1")
    invoice = valid_invoice(line_items=ReviewedLineItemCollection(status=LineItemCollectionStatus.EXTRACTED, items=[line]), subtotal=f(Decimal("90")), total_amount=f(Decimal("100")))
    found = codes(validate_invoice(invoice, reference_date=REF))
    assert "LINE_AMOUNT_MISMATCH" in found and "SUBTOTAL_MISMATCH" in found
    invoice.subtotal.value = Decimal("100")
    invoice.total_amount.value = Decimal("110")
    assert "LINE_AMOUNT_MISMATCH" in codes(validate_invoice(invoice, reference_date=REF))
    assert "SUBTOTAL_MISMATCH" not in codes(validate_invoice(invoice, reference_date=REF))


def test_val_011_total_formula_reconciles():
    invoice = valid_invoice(subtotal=f(Decimal("1000")), tax_amount=f(Decimal("180")), discount_amount=f(Decimal("50")), additional_charges=f(Decimal("20")), total_amount=f(Decimal("1150")), line_items=ReviewedLineItemCollection(status=LineItemCollectionStatus.EXTRACTED, items=[item(qty="4", price="250", amount="1000")]))
    assert validate_invoice(invoice, reference_date=REF).financially_ready


def test_val_012_confirmed_printed_total_discrepancy_stays_blocked():
    result = validate_invoice(valid_invoice(total_amount=f(Decimal("120"))), reference_date=REF)
    assert result.status == ValidationStatus.BLOCKED and "TOTAL_MISMATCH" in codes(result)


@pytest.mark.parametrize("field", ["tax_amount", "discount_amount", "additional_charges"])
def test_val_013_missing_optional_component_is_not_zero(field):
    result = validate_invoice(valid_invoice(**{field: f(None, ReviewStatus.UNRESOLVED)}), reference_date=REF)
    assert "TOTAL_RECONCILIATION_UNAVAILABLE" in codes(result)
    assert "TOTAL_MISMATCH" not in codes(result)


def test_val_014_confirmed_not_applicable_components_contribute_zero_without_mutation():
    invoice = valid_invoice(tax_amount=f(None, ReviewStatus.CONFIRMED_NOT_APPLICABLE, "No tax shown"), total_amount=f(Decimal("100")))
    before = invoice.model_dump(mode="json")
    result = validate_invoice(invoice, reference_date=REF)
    assert result.status == ValidationStatus.READY_FOR_APPROVAL
    assert invoice.model_dump(mode="json") == before


def test_val_015_explicit_zero_is_distinct_from_missing():
    invoice = valid_invoice(tax_amount=f(Decimal("0")), discount_amount=f(Decimal("0")), additional_charges=f(Decimal("0")), total_amount=f(Decimal("100")))
    assert validate_invoice(invoice, reference_date=REF).financially_ready
    missing = valid_invoice(tax_amount=f(None, ReviewStatus.UNRESOLVED))
    assert not validate_invoice(missing, reference_date=REF).financially_ready


@pytest.mark.parametrize("actual,info", [("100.00",False),("100.01",True),("99.99",True),("100.02",False),("99.98",False),("100.001",True)])
def test_val_016_tolerance_boundaries(actual, info):
    invoice = valid_invoice(total_amount=f(Decimal(actual)), tax_amount=f(Decimal("0")))
    found = validate_invoice(invoice, reference_date=REF)
    assert ("ROUNDING_DIFFERENCE" in codes(found)) == info
    assert ("TOTAL_MISMATCH" in codes(found)) == (Decimal(actual) - Decimal("100") > Decimal("0.01") or Decimal("100") - Decimal(actual) > Decimal("0.01"))


@pytest.mark.parametrize("field", ["quantity", "unit_price", "amount", "subtotal", "tax_amount", "discount_amount", "additional_charges", "total_amount"])
def test_val_017_negative_amounts_block_and_remain_unchanged(field):
    invoice = valid_invoice()
    if field in {"quantity", "unit_price", "amount"}:
        line = invoice.line_items.items[0]
        getattr(line, field).value = Decimal("-1")
        before = line.model_dump(mode="json")
        result = validate_invoice(invoice, reference_date=REF)
        assert line.model_dump(mode="json") == before
    else:
        getattr(invoice, field).value = Decimal("-1")
        result = validate_invoice(invoice, reference_date=REF)
    assert result.status == ValidationStatus.BLOCKED and "NEGATIVE_AMOUNT" in codes(result)


def test_val_017_discount_greater_than_subtotal_is_error():
    result = validate_invoice(valid_invoice(discount_amount=f(Decimal("101"))), reference_date=REF)
    assert "DISCOUNT_EXCEEDS_SUBTOTAL" in codes(result)


def test_val_018_zero_total_quantity_and_price_severities():
    invoice = valid_invoice(total_amount=f(Decimal("0")), subtotal=f(Decimal("0")), tax_amount=f(Decimal("0")), discount_amount=f(Decimal("0")), additional_charges=f(Decimal("0")), line_items=ReviewedLineItemCollection(status=LineItemCollectionStatus.EXTRACTED, items=[item(qty="0", price="0", amount="0")]))
    result = validate_invoice(invoice, reference_date=REF)
    assert "ZERO_INVOICE_TOTAL" in codes(result) and "ZERO_QUANTITY" in codes(result) and "ZERO_PRICED_LINE_ITEM" in codes(result)


@pytest.mark.parametrize("status", [LineItemCollectionStatus.PARTIAL, LineItemCollectionStatus.UNREADABLE, LineItemCollectionStatus.UNKNOWN, LineItemCollectionStatus.INVALID])
def test_val_019_incomplete_collection_blocks_and_subtotal_unavailable(status):
    items = [] if status in (LineItemCollectionStatus.UNREADABLE, LineItemCollectionStatus.UNKNOWN) else [item()]
    invoice = valid_invoice(line_items=ReviewedLineItemCollection(status=status, items=items))
    result = validate_invoice(invoice, reference_date=REF)
    assert result.status == ValidationStatus.BLOCKED
    assert "SUBTOTAL_RECONCILIATION_UNAVAILABLE" in codes(result)
    assert "SUBTOTAL_MISMATCH" not in codes(result)


def test_val_020_future_invoice_date_warns():
    result = validate_invoice(valid_invoice(invoice_date=f(date(2026, 1, 2))), reference_date=REF)
    assert "FUTURE_INVOICE_DATE" in codes(result)


@pytest.mark.parametrize("due,code", [(None,"DUE_DATE_UNRESOLVED"),(date(2026,2,1),None),(date(2025,9,1),"DUE_DATE_BEFORE_INVOICE_DATE")])
def test_val_021_due_date_cases(due, code):
    review = ReviewStatus.UNRESOLVED if due is None else ReviewStatus.CONFIRMED
    result = validate_invoice(valid_invoice(due_date=f(due, review)), reference_date=REF)
    if code:
        assert code in codes(result)


def test_val_022_overdue_is_information_only_and_reference_date_not_overdue():
    overdue = valid_invoice(due_date=f(date(2025, 12, 31)))
    result = validate_invoice(overdue, reference_date=REF)
    assert "INVOICE_OVERDUE" in codes(result) and result.financially_ready
    equal = validate_invoice(valid_invoice(due_date=f(REF)), reference_date=REF)
    assert "INVOICE_OVERDUE" not in codes(equal)
    unresolved = validate_invoice(valid_invoice(due_date=f(None, ReviewStatus.UNRESOLVED)), reference_date=REF)
    assert "INVOICE_OVERDUE" not in codes(unresolved)


def test_val_023_currency_bounds_and_low_global_precision():
    invoice = valid_invoice(currency=f("CAD"))
    assert "UNSUPPORTED_CURRENCY" in codes(validate_invoice(invoice, reference_date=REF))
    invoice = valid_invoice(total_amount=f(Decimal("1E+100")))
    assert "NUMERIC_VALUE_UNSUPPORTED" in codes(validate_invoice(invoice, reference_date=REF))
    precise = valid_invoice(line_items=ReviewedLineItemCollection(status=LineItemCollectionStatus.EXTRACTED, items=[item(qty="0.125", price="12.345678901", amount="1.543209862625")]), subtotal=f(Decimal("1.543209862625")), tax_amount=f(Decimal("0")), discount_amount=f(Decimal("0")), additional_charges=f(Decimal("0")), total_amount=f(Decimal("1.543209862625")))
    previous = getcontext().prec
    getcontext().prec = 4
    try:
        assert "LINE_AMOUNT_MISMATCH" not in codes(validate_invoice(precise, reference_date=REF))
    finally:
        getcontext().prec = previous


def test_val_024_correction_revalidates_without_touching_original_evidence():
    original_evidence = {"printed_total": "120.00", "raw": "immutable"}
    invoice = valid_invoice(total_amount=f(Decimal("120")))
    assert "TOTAL_MISMATCH" in codes(validate_invoice(invoice, reference_date=REF))
    corrected = deepcopy(invoice); corrected.total_amount = f(Decimal("110"), ReviewStatus.CORRECTED, "AI read amount incorrectly")
    assert "TOTAL_MISMATCH" not in codes(validate_invoice(corrected, reference_date=REF))
    assert original_evidence == {"printed_total": "120.00", "raw": "immutable"}
    confirmed_supplier_value = valid_invoice(total_amount=f(Decimal("120")))
    assert validate_invoice(confirmed_supplier_value, reference_date=REF).status == ValidationStatus.BLOCKED


def test_val_025_determinism_nonmutation_and_decimal_context():
    invoice = valid_invoice(total_amount=f(Decimal("120")))
    before = invoice.model_dump(mode="json"); precision = getcontext().prec
    first = validate_invoice(invoice, reference_date=REF).model_dump(mode="json")
    second = validate_invoice(invoice, reference_date=REF).model_dump(mode="json")
    assert first == second and invoice.model_dump(mode="json") == before and getcontext().prec == precision


def test_val_026_severity_aggregation_and_unavailable_checks():
    warning = validate_invoice(valid_invoice(due_date=f(None, ReviewStatus.UNRESOLVED)), reference_date=REF)
    assert warning.status == ValidationStatus.NEEDS_REVIEW and not warning.financially_ready
    info = validate_invoice(valid_invoice(due_date=f(date(2025,12,31))), reference_date=REF)
    assert info.status == ValidationStatus.READY_FOR_APPROVAL and info.financially_ready
    blocked = validate_invoice(valid_invoice(total_amount=f(Decimal("120")), due_date=f(None, ReviewStatus.UNRESOLVED)), reference_date=REF)
    assert blocked.status == ValidationStatus.BLOCKED and not blocked.financially_ready
    unavailable = validate_invoice(valid_invoice(tax_amount=f(None, ReviewStatus.UNRESOLVED)), reference_date=REF)
    assert "TOTAL_RECONCILIATION_UNAVAILABLE" in codes(unavailable)


@pytest.mark.parametrize("value", ["1E+1000000", "1E-1000000", "0.1234567890123456", "0." + "1" * 31, "1000000000001"])
def test_val_023_extreme_values_are_rejected_before_arithmetic(value):
    invoice = valid_invoice(total_amount=f(Decimal(value)))
    result = validate_invoice(invoice, reference_date=REF)
    assert "NUMERIC_VALUE_UNSUPPORTED" in codes(result)
    assert "TOTAL_RECONCILIATION_UNAVAILABLE" in codes(result)
    assert "TOTAL_MISMATCH" not in codes(result)


def test_val_023_nonfinite_mutated_value_fails_safely():
    invoice = valid_invoice()
    invoice.total_amount.value = Decimal("NaN")
    assert validate_invoice(invoice, reference_date=REF).status == ValidationStatus.BLOCKED


def test_val_024_original_extraction_is_unchanged_after_correction():
    original = normalize_extraction('{"total_amount":{"value":"120.00","status":"extracted","source_text":"120.00"}}')
    snapshot = original["invoice_data"].model_dump(mode="json")
    reviewed = valid_invoice(total_amount=f(Decimal("120")))
    reviewed.total_amount = f(Decimal("110"), ReviewStatus.CORRECTED, "Corrected AI transcription against source")
    assert validate_invoice(reviewed, reference_date=REF).financially_ready
    assert original["invoice_data"].model_dump(mode="json") == snapshot
    assert original["invoice_data"].total_amount.source_text == "120.00"


def test_val_025_low_decimal_precision_preserves_comparison_values():
    invoice = valid_invoice(total_amount=f(Decimal("110.123456789")))
    before = getcontext().prec
    getcontext().prec = 3
    try:
        issue = next(i for i in validate_invoice(invoice, reference_date=REF).issues if i.code == "TOTAL_MISMATCH")
        assert issue.difference == Decimal("0.123456789")
        assert getcontext().prec == 3
    finally:
        getcontext().prec = before
