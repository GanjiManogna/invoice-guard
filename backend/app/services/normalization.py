"""Deterministic recovery of independently parseable invoice extraction fields."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import ValidationError

from app.schemas import (
    ExtractionStatus,
    ExtractedField,
    ExtractedLineItem,
    ExtractedLineItemCollection,
    InvoiceData,
    LineItemCollectionStatus,
)


class ProcessingOutcome(str, Enum):
    SUCCESSFUL = "successful"
    PARTIAL = "partial"
    FAILED = "failed"


class ProcessingIssue(dict):
    """Small JSON-ready issue record with required field_path/code/message keys."""

    def __init__(self, field_path: str, code: str, message: str) -> None:
        super().__init__(field_path=field_path, code=code, message=message)


class DuplicateKeyError(ValueError):
    pass


def _object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateKeyError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> Any:
    raise ValueError(f"Non-standard JSON numeric constant: {value}")


def _field(raw: Any, path: str, kind: type, issues: list[ProcessingIssue]) -> ExtractedField[Any]:
    if raw is None:
        return ExtractedField()
    if not isinstance(raw, dict):
        issues.append(ProcessingIssue(path, "INVALID_FIELD_VALUE", "Field must be an object."))
        return _invalid_field()
    extra = set(raw) - {"value", "status", "source_text", "page_number", "note"}
    if extra:
        for key in sorted(extra):
            issues.append(ProcessingIssue(f"{path}.{key}", "UNEXPECTED_PROPERTY", "Unexpected property excluded."))
    status_raw = raw.get("status", "unknown")
    try:
        status = ExtractionStatus(status_raw)
        if status == ExtractionStatus.INVALID:
            raise ValueError("Backend-only status is not accepted in input.")
    except (ValueError, TypeError):
        issues.append(ProcessingIssue(f"{path}.status", "INVALID_EXTRACTION_STATUS", "Extraction status is not allowed."))
        return _invalid_field(source_text=raw.get("source_text"), note=raw.get("note"))
    value = raw.get("value")
    source_text, note = _optional_string(raw.get("source_text")), _optional_string(raw.get("note"))
    page = raw.get("page_number")
    malformed_metadata = (("source_text" in raw and source_text is None and raw["source_text"] is not None)
                          or ("note" in raw and note is None and raw["note"] is not None)
                          or (page is not None and (not isinstance(page, int) or isinstance(page, bool) or page <= 0)))
    extra_issue = bool(extra)
    if malformed_metadata:
        issues.append(ProcessingIssue(path, "INCONSISTENT_FIELD_METADATA", "Field metadata has an invalid type or page number."))
    if status == ExtractionStatus.EXTRACTED:
        try:
            if value is None:
                raise ValueError("extracted field requires a value")
            if kind is Decimal:
                if isinstance(value, bool) or isinstance(value, (dict, list)):
                    raise ValueError("expected a decimal number or numeric string")
                parsed = Decimal(str(value))
                if not parsed.is_finite():
                    raise ValueError("decimal must be finite")
            elif kind is date:
                if not isinstance(value, str):
                    raise ValueError("date must be an ISO date string")
                parsed = date.fromisoformat(value)
            else:
                if not isinstance(value, str) or not value.strip():
                    raise ValueError("string value must be nonblank")
                parsed = value
            if malformed_metadata or extra_issue:
                raise ValueError("field includes malformed or unexpected metadata")
            return ExtractedField[kind].model_validate({"value": parsed, "status": status, "source_text": source_text, "page_number": page, "note": note})
        except (ValueError, InvalidOperation, TypeError, ValidationError) as exc:
            issues.append(ProcessingIssue(path, "INVALID_FIELD_VALUE", str(exc)))
            return _invalid_field(source_text=source_text, page_number=page, note=note)
    if value is not None:
        issues.append(ProcessingIssue(path, "INCONSISTENT_FIELD_METADATA", "Non-extracted status supplied with a value; value retained only in raw response."))
        return _invalid_field(source_text=source_text, page_number=page, note=note)
    if malformed_metadata or extra_issue:
        issues.append(ProcessingIssue(path, "INCONSISTENT_FIELD_METADATA", "Unresolved field metadata is malformed; field marked invalid."))
        return _invalid_field(source_text=source_text, page_number=page, note=note)
    try:
        return ExtractedField(status=status, source_text=source_text, page_number=page, note=note)
    except ValidationError as exc:
        issues.append(ProcessingIssue(path, "INCONSISTENT_FIELD_METADATA", str(exc)))
        return _invalid_field()


def _invalid_field(**metadata: Any) -> ExtractedField[Any]:
    page = metadata.get("page_number")
    if not isinstance(page, int) or isinstance(page, bool) or page <= 0:
        metadata["page_number"] = None
    metadata["source_text"] = _optional_string(metadata.get("source_text"))
    metadata["note"] = _optional_string(metadata.get("note"))
    return ExtractedField[Any].model_validate({"value": None, "status": "invalid", **metadata}, context={"allow_internal_status": True})


def _optional_string(value: Any) -> str | None:
    return value if isinstance(value, str) else None


_FIELD_TYPES: dict[str, type] = {
    "vendor_name": str, "invoice_number": str, "invoice_date": date,
    "due_date": date, "currency": str, "subtotal": Decimal,
    "tax_amount": Decimal, "discount_amount": Decimal,
    "additional_charges": Decimal, "total_amount": Decimal,
}


def normalize_extraction(raw_response: str) -> dict[str, Any]:
    """Return exact raw input, partially recovered data, issues, and outcome."""
    issues: list[ProcessingIssue] = []
    try:
        payload = json.loads(raw_response, object_pairs_hook=_object_pairs, parse_constant=_reject_constant, parse_float=Decimal)
    except DuplicateKeyError as exc:
        return {"raw_response": raw_response, "invoice_data": None, "issues": [ProcessingIssue("$", "DUPLICATE_JSON_KEY", str(exc))], "outcome": ProcessingOutcome.FAILED}
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        return {"raw_response": raw_response, "invoice_data": None, "issues": [ProcessingIssue("$", "INVALID_JSON", str(exc))], "outcome": ProcessingOutcome.FAILED}
    if not isinstance(payload, dict):
        return {"raw_response": raw_response, "invoice_data": None, "issues": [ProcessingIssue("$", "INVALID_RESPONSE_STRUCTURE", "Top-level JSON value must be an object.")], "outcome": ProcessingOutcome.FAILED}

    expected = set(_FIELD_TYPES) | {"line_items"}
    for key in sorted(set(payload) - expected):
        issues.append(ProcessingIssue(key, "UNEXPECTED_PROPERTY", "Unexpected invoice property excluded."))
    fields = {name: _field(payload.get(name), name, kind, issues) for name, kind in _FIELD_TYPES.items()}
    fields["line_items"] = _line_collection(payload.get("line_items"), issues)
    try:
        invoice = InvoiceData.model_validate(fields, context={"allow_internal_status": True})
    except ValidationError as exc:
        issues.append(ProcessingIssue("$", "INVALID_RESPONSE_STRUCTURE", str(exc)))
        return {"raw_response": raw_response, "invoice_data": None, "issues": issues, "outcome": ProcessingOutcome.FAILED}
    outcome = ProcessingOutcome.PARTIAL if issues else ProcessingOutcome.SUCCESSFUL
    return {"raw_response": raw_response, "invoice_data": invoice, "issues": issues, "outcome": outcome}


def _line_collection(raw: Any, issues: list[ProcessingIssue]) -> ExtractedLineItemCollection:
    path = "line_items"
    if raw is None:
        return ExtractedLineItemCollection()
    if not isinstance(raw, dict):
        issues.append(ProcessingIssue(path, "INVALID_LINE_ITEM_COLLECTION", "Line item collection must be an object."))
        return _invalid_collection()
    allowed = {"status", "items"}
    extras = set(raw) - allowed
    for key in sorted(extras):
        issues.append(ProcessingIssue(f"{path}.{key}", "UNEXPECTED_PROPERTY", "Unexpected collection property excluded."))
    status_raw = raw.get("status", "unknown")
    try:
        status = LineItemCollectionStatus(status_raw)
        if status == LineItemCollectionStatus.INVALID:
            raise ValueError("Backend-only status is not accepted from extraction input.")
    except (ValueError, TypeError):
        issues.append(ProcessingIssue(f"{path}.status", "INVALID_LINE_ITEM_COLLECTION", "Unknown collection status."))
        status = LineItemCollectionStatus.INVALID
    items_raw = raw.get("items", [])
    if not isinstance(items_raw, list):
        issues.append(ProcessingIssue(f"{path}.items", "INVALID_LINE_ITEM_COLLECTION", "Items must be an array."))
        return _invalid_collection()
    items: list[ExtractedLineItem] = []
    for index, item_raw in enumerate(items_raw, start=1):
        item_path = f"{path}.items[{index - 1}]"
        if not isinstance(item_raw, dict):
            issues.append(ProcessingIssue(item_path, "MALFORMED_LINE_ITEM", "Malformed item retained as unresolved placeholder."))
            items.append(ExtractedLineItem.model_validate({"line_item_id": str(uuid4()), "original_position": index}, context={"allow_internal_status": True}))
            continue
        allowed_fields = {"description", "quantity", "unit_price", "amount"}
        for key in sorted(set(item_raw) - allowed_fields):
            issues.append(ProcessingIssue(f"{item_path}.{key}", "UNEXPECTED_PROPERTY", "Unexpected item property excluded."))
        parsed: dict[str, Any] = {}
        for name, kind in (("description", str), ("quantity", Decimal), ("unit_price", Decimal), ("amount", Decimal)):
            before = len(issues)
            parsed[name] = _field(item_raw.get(name), f"{item_path}.{name}", kind, issues)
            if len(issues) > before:
                # Field-level failure is retained on its item as invalid metadata.
                pass
        items.append(ExtractedLineItem.model_validate({"line_item_id": str(uuid4()), "original_position": index, **parsed}, context={"allow_internal_status": True}))
    has_incomplete = any(not _item_complete(item) for item in items)
    if extras:
        status = LineItemCollectionStatus.INVALID
    elif status == LineItemCollectionStatus.EXTRACTED and has_incomplete:
        issues.append(ProcessingIssue(path, "INVALID_LINE_ITEM_COLLECTION", "Collection claimed extracted but contains incomplete items."))
        status = LineItemCollectionStatus.PARTIAL
    elif status == LineItemCollectionStatus.EXTRACTED and not items:
        issues.append(ProcessingIssue(path, "INVALID_LINE_ITEM_COLLECTION", "Empty list cannot establish successful extraction."))
        status = LineItemCollectionStatus.INVALID
    elif status in (LineItemCollectionStatus.UNKNOWN, LineItemCollectionStatus.NOT_PRESENT, LineItemCollectionStatus.UNREADABLE) and items:
        issues.append(ProcessingIssue(path, "INVALID_LINE_ITEM_COLLECTION", "Items conflict with collection status."))
        status = LineItemCollectionStatus.PARTIAL if has_incomplete else LineItemCollectionStatus.INVALID
    elif has_incomplete and status != LineItemCollectionStatus.INVALID:
        status = LineItemCollectionStatus.PARTIAL
    if status == LineItemCollectionStatus.PARTIAL and not items:
        issues.append(ProcessingIssue(path, "INVALID_LINE_ITEM_COLLECTION", "Partial collection cannot be empty."))
        status = LineItemCollectionStatus.INVALID
    try:
        return ExtractedLineItemCollection.model_validate({"status": status, "items": items}, context={"allow_internal_status": True})
    except ValidationError as exc:
        issues.append(ProcessingIssue(path, "INVALID_LINE_ITEM_COLLECTION", str(exc)))
        return _invalid_collection()


def _invalid_collection() -> ExtractedLineItemCollection:
    return ExtractedLineItemCollection.model_validate(
        {"status": "invalid", "items": []}, context={"allow_internal_status": True}
    )


def _item_complete(item: ExtractedLineItem) -> bool:
    return all(field.status == ExtractionStatus.EXTRACTED for field in (item.description, item.quantity, item.unit_price, item.amount))

