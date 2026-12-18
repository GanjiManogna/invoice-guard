"""Pure deterministic financial and review validation for reviewed invoices."""

from __future__ import annotations

from datetime import date
from decimal import Context, Decimal, localcontext
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_serializer

from app.schemas import (
    LineItemCollectionStatus,
    ReviewStatus,
    ReviewedField,
    ReviewedInvoiceData,
    ReviewedLineItem,
)


TOLERANCE = Decimal("0.01")
SUPPORTED_CURRENCIES = frozenset({"INR", "USD", "EUR", "GBP"})
MAX_MONETARY_MAGNITUDE = Decimal("1000000000000")
MAX_QUANTITY_MAGNITUDE = Decimal("1000000")
MAX_COEFFICIENT_DIGITS = 30
MAX_FRACTIONAL_DIGITS = 15
MAX_ABS_EXPONENT = 30
ARITHMETIC_PRECISION = 96
MAX_LINE_ITEMS = 10000


class ValidationSeverity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class ValidationStatus(str, Enum):
    BLOCKED = "blocked"
    NEEDS_REVIEW = "needs_review"
    READY_FOR_APPROVAL = "ready_for_approval"


class ValidationIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    severity: ValidationSeverity
    field_path: str
    message: str
    line_item_id: str | None = None
    expected: Decimal | None = None
    actual: Decimal | None = None
    difference: Decimal | None = None

    @field_serializer("expected", "actual", "difference")
    def decimal_string(self, value: Decimal | None) -> str | None:
        return None if value is None else format(value, "f")


class ValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ValidationStatus
    financially_ready: bool
    issues: list[ValidationIssue] = Field(default_factory=list)


def _issue(code: str, severity: ValidationSeverity, path: str, message: str,
           *, item_id: str | None = None, expected: Decimal | None = None,
           actual: Decimal | None = None, difference: Decimal | None = None) -> ValidationIssue:
    return ValidationIssue(code=code, severity=severity, field_path=path, message=message,
                           line_item_id=item_id, expected=expected, actual=actual, difference=difference)


def bounded_decimal(value: Any, *, quantity: bool = False) -> tuple[Decimal | None, str | None]:
    if value is None:
        return None, "missing"
    if not isinstance(value, Decimal):
        return None, "unsupported numeric value"
    if not value.is_finite():
        return None, "non-finite numeric value"
    tup = value.as_tuple()
    if abs(tup.exponent) > MAX_ABS_EXPONENT or len(tup.digits) > MAX_COEFFICIENT_DIGITS:
        return None, "numeric precision or exponent exceeds supported bounds"
    if max(0, -tup.exponent) > MAX_FRACTIONAL_DIGITS:
        return None, "fractional precision exceeds supported bound"
    bound = MAX_QUANTITY_MAGNITUDE if quantity else MAX_MONETARY_MAGNITUDE
    if value.copy_abs() > bound:
        return None, "numeric magnitude exceeds supported bound"
    return value, None


def _field_value(field: ReviewedField[Any]) -> Decimal | str | date | None:
    return field.value


def _reviewed_numeric(field: ReviewedField[Any], path: str, issues: list[ValidationIssue], *,
                      quantity: bool = False, optional: bool = False) -> tuple[Decimal | None, bool]:
    """Return numeric value and whether its review status is ready-complete."""
    status = field.review.status
    if status == ReviewStatus.CONFIRMED_NOT_APPLICABLE:
        if optional and field.value is None:
            return Decimal("0"), True
        issues.append(_issue("REQUIRED_FIELD_MISSING", ValidationSeverity.ERROR, path,
                             "This financial value cannot be marked not applicable."))
        return None, False
    if field.value is None:
        code = "REQUIRED_FIELD_MISSING" if status in {ReviewStatus.UNRESOLVED, ReviewStatus.UNREVIEWED} else "INVALID_FINANCIAL_VALUE"
        issues.append(_issue(code, ValidationSeverity.ERROR, path, "A resolved numeric value is required."))
        return None, False
    value, problem = bounded_decimal(field.value, quantity=quantity)
    if problem:
        issues.append(_issue("NUMERIC_VALUE_UNSUPPORTED", ValidationSeverity.ERROR, path,
                             f"Financial value is unsupported: {problem}."))
        return None, False
    reviewed = status in {ReviewStatus.CONFIRMED, ReviewStatus.CORRECTED}
    if not reviewed:
        issues.append(_issue("FIELD_REVIEW_REQUIRED", ValidationSeverity.ERROR, path,
                             "A human must confirm or correct this financial value."))
    return value, reviewed


def _compare(expected: Decimal, actual: Decimal, *, code: str, path: str, message: str,
             issues: list[ValidationIssue], item_id: str | None = None) -> None:
    with localcontext(Context(prec=ARITHMETIC_PRECISION)):
        difference = (expected - actual).copy_abs()
    if difference > TOLERANCE:
        issues.append(_issue(code, ValidationSeverity.ERROR, path, message, item_id=item_id,
                             expected=expected, actual=actual, difference=difference))
    elif difference > 0:
        issues.append(_issue("ROUNDING_DIFFERENCE", ValidationSeverity.INFO, path,
                             "Difference is within the provisional 0.01 tolerance.", item_id=item_id,
                             expected=expected, actual=actual, difference=difference))


def _validate_input(invoice: ReviewedInvoiceData) -> ReviewedInvoiceData:
    if not isinstance(invoice, ReviewedInvoiceData):
        return ReviewedInvoiceData.model_validate(invoice)
    # Revalidation catches objects mutated after their original Pydantic construction.
    return ReviewedInvoiceData.model_validate(invoice.model_dump(mode="python"))


def validate_invoice(reviewed_invoice: ReviewedInvoiceData, *, reference_date: date) -> ValidationResult:
    """Validate financial consistency and review completeness; never approves or persists."""
    try:
        invoice = _validate_input(reviewed_invoice)
    except (ValidationError, TypeError, ValueError, AttributeError) as exc:
        issue = _issue("INVALID_REVIEWED_INVOICE", ValidationSeverity.ERROR, "$",
                       "Reviewed invoice structure is invalid and cannot be evaluated.")
        return ValidationResult(status=ValidationStatus.BLOCKED, financially_ready=False, issues=[issue])

    issues: list[ValidationIssue] = []
    ready_review = {ReviewStatus.CONFIRMED, ReviewStatus.CORRECTED}

    # Mandatory identity and date fields.
    for name in ("vendor_name", "invoice_number", "invoice_date", "currency"):
        field = getattr(invoice, name)
        path = name
        if field.review.status == ReviewStatus.CONFIRMED_NOT_APPLICABLE or field.value is None or (isinstance(field.value, str) and not field.value.strip()):
            issues.append(_issue("REQUIRED_FIELD_MISSING", ValidationSeverity.ERROR, path, "A mandatory invoice field is required."))
        elif field.review.status not in ready_review:
            issues.append(_issue("FIELD_REVIEW_REQUIRED", ValidationSeverity.ERROR, path, "A mandatory invoice field requires human review."))
    currency = invoice.currency.value
    if isinstance(currency, str) and currency.strip() and currency.strip().upper() not in SUPPORTED_CURRENCIES:
        issues.append(_issue("UNSUPPORTED_CURRENCY", ValidationSeverity.ERROR, "currency", "Currency is not in the MVP allowlist."))

    invoice_date = invoice.invoice_date.value
    if isinstance(invoice_date, date) and invoice_date > reference_date:
        issues.append(_issue("FUTURE_INVOICE_DATE", ValidationSeverity.WARNING, "invoice_date", "Invoice date is later than the reference date."))
    due_field = invoice.due_date
    due_date = due_field.value
    if due_date is None:
        code = "DUE_DATE_MISSING" if due_field.review.status not in {ReviewStatus.UNRESOLVED} else "DUE_DATE_UNRESOLVED"
        issues.append(_issue(code, ValidationSeverity.WARNING, "due_date", "The invoice does not contain a resolved due date."))
    elif due_field.review.status not in ready_review:
        issues.append(_issue("FIELD_REVIEW_REQUIRED", ValidationSeverity.WARNING, "due_date", "Due date has not been reviewed."))
    if isinstance(invoice_date, date) and isinstance(due_date, date) and due_field.review.status in ready_review:
        if due_date < invoice_date:
            issues.append(_issue("DUE_DATE_BEFORE_INVOICE_DATE", ValidationSeverity.WARNING, "due_date", "Due date is earlier than invoice date."))
        elif due_date < reference_date:
            issues.append(_issue("INVOICE_OVERDUE", ValidationSeverity.INFO, "due_date", "Invoice due date is earlier than the reference date."))

    if invoice.line_items.status != LineItemCollectionStatus.EXTRACTED or not invoice.line_items.items:
        issues.append(_issue("LINE_ITEM_COLLECTION_INCOMPLETE", ValidationSeverity.ERROR, "line_items", "A complete line-item collection is required for reconciliation."))

    line_amounts: list[Decimal] = []
    collection_amounts_complete = bool(invoice.line_items.items) and invoice.line_items.status == LineItemCollectionStatus.EXTRACTED
    if len(invoice.line_items.items) > MAX_LINE_ITEMS:
        issues.append(_issue("LINE_ITEM_LIMIT_EXCEEDED", ValidationSeverity.ERROR, "line_items", "Collection exceeds the supported line-item limit."))
        collection_amounts_complete = False
    for index, item in enumerate(invoice.line_items.items[:MAX_LINE_ITEMS]):
        prefix = f"line_items.items[{index}]"
        if item.description.value is None or item.description.review.status in {ReviewStatus.UNRESOLVED, ReviewStatus.UNREVIEWED}:
            issues.append(_issue("DESCRIPTION_REVIEW_RECOMMENDED", ValidationSeverity.WARNING, f"{prefix}.description", "Line-item description is missing or unreviewed.", item_id=item.line_item_id))
        qty, qty_reviewed = _reviewed_numeric(item.quantity, f"{prefix}.quantity", issues, quantity=True)
        price, price_reviewed = _reviewed_numeric(item.unit_price, f"{prefix}.unit_price", issues)
        amount, amount_reviewed = _reviewed_numeric(item.amount, f"{prefix}.amount", issues)
        if qty is not None and qty < 0:
                issues.append(_issue("NEGATIVE_AMOUNT", ValidationSeverity.ERROR, f"{prefix}.quantity", "Negative quantities are unsupported.", item_id=item.line_item_id))
        if price is not None and price < 0:
                issues.append(_issue("NEGATIVE_AMOUNT", ValidationSeverity.ERROR, f"{prefix}.unit_price", "Negative unit prices are unsupported.", item_id=item.line_item_id))
        if amount is not None and amount < 0:
                issues.append(_issue("NEGATIVE_AMOUNT", ValidationSeverity.ERROR, f"{prefix}.amount", "Negative printed line amounts are unsupported.", item_id=item.line_item_id))
        if qty == 0:
                issues.append(_issue("ZERO_QUANTITY", ValidationSeverity.WARNING, f"{prefix}.quantity", "Line item has zero quantity.", item_id=item.line_item_id))
        if price == 0:
                issues.append(_issue("ZERO_PRICED_LINE_ITEM", ValidationSeverity.INFO, f"{prefix}.amount", "Line item has a zero price or amount.", item_id=item.line_item_id))
        if qty is None or price is None or amount is None:
            collection_amounts_complete = False
        else:
            line_amounts.append(amount)
            with localcontext(Context(prec=ARITHMETIC_PRECISION)):
                expected = qty * price
            _compare(expected, amount, code="LINE_AMOUNT_MISMATCH", path=f"{prefix}.amount",
                     message="Printed line amount does not match quantity multiplied by unit price.",
                     issues=issues, item_id=item.line_item_id)
        if not (qty_reviewed and price_reviewed and amount_reviewed):
            # The numeric helper already reports each review failure; keep calculations provisional only.
            pass

    subtotal, _ = _reviewed_numeric(invoice.subtotal, "subtotal", issues)
    subtotal_calc_available = collection_amounts_complete and subtotal is not None
    if not collection_amounts_complete:
        issues.append(_issue("SUBTOTAL_RECONCILIATION_UNAVAILABLE", ValidationSeverity.ERROR, "subtotal", "Subtotal cannot be reconciled without a complete collection and all printed line amounts."))
    elif subtotal is not None:
        with localcontext(Context(prec=ARITHMETIC_PRECISION)):
            expected_subtotal = sum(line_amounts, Decimal("0"))
        _compare(expected_subtotal, subtotal, code="SUBTOTAL_MISMATCH", path="subtotal",
                 message="Printed subtotal does not match the sum of printed line amounts.", issues=issues)
    if subtotal is not None and subtotal < 0:
        issues.append(_issue("NEGATIVE_AMOUNT", ValidationSeverity.ERROR, "subtotal", "Negative subtotals are unsupported."))

    optional_values: dict[str, Decimal | None] = {}
    for name in ("tax_amount", "discount_amount", "additional_charges"):
        value, _ = _reviewed_numeric(getattr(invoice, name), name, issues, optional=True)
        optional_values[name] = value
        if value is not None and value < 0:
            issues.append(_issue("NEGATIVE_AMOUNT", ValidationSeverity.ERROR, name, "Negative financial components are unsupported."))

    total, _ = _reviewed_numeric(invoice.total_amount, "total_amount", issues)
    components = (subtotal, optional_values["tax_amount"], optional_values["discount_amount"], optional_values["additional_charges"], total)
    if any(value is None for value in components):
        issues.append(_issue("TOTAL_RECONCILIATION_UNAVAILABLE", ValidationSeverity.ERROR, "total_amount", "Total cannot be reconciled because one or more financial components are unresolved."))
    else:
        with localcontext(Context(prec=ARITHMETIC_PRECISION)):
            expected_total = subtotal + optional_values["tax_amount"] - optional_values["discount_amount"] + optional_values["additional_charges"]
        _compare(expected_total, total, code="TOTAL_MISMATCH", path="total_amount",
                 message="Printed invoice total does not match subtotal plus tax minus discount plus charges.", issues=issues)
        if optional_values["discount_amount"] > subtotal:
            issues.append(_issue("DISCOUNT_EXCEEDS_SUBTOTAL", ValidationSeverity.ERROR, "discount_amount", "Discount exceeds subtotal under the supported invoice model."))
    if total is not None and total < 0:
        issues.append(_issue("NEGATIVE_AMOUNT", ValidationSeverity.ERROR, "total_amount", "Negative invoice totals are unsupported."))
    if total == 0:
        issues.append(_issue("ZERO_INVOICE_TOTAL", ValidationSeverity.WARNING, "total_amount", "Invoice total is zero."))

    # Human review completeness for financially relevant line values, subtotal and total.
    # Unreviewed values can be used above for arithmetic only; helper errors block readiness.
    errors = any(issue.severity == ValidationSeverity.ERROR for issue in issues)
    warnings = any(issue.severity == ValidationSeverity.WARNING for issue in issues)
    if errors:
        status = ValidationStatus.BLOCKED
    elif warnings:
        status = ValidationStatus.NEEDS_REVIEW
    else:
        status = ValidationStatus.READY_FOR_APPROVAL
    return ValidationResult(status=status, financially_ready=status == ValidationStatus.READY_FOR_APPROVAL, issues=issues)
