"""Caller-transaction-owned persistence operations for invoice snapshots."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Invoice, InvoiceStatus
from app.schemas import InvoiceData, ReviewedInvoiceData, reconstruct_invoice_data, to_reviewed_invoice
from app.services.validation import bounded_decimal


class PersistenceError(Exception):
    """Safe base exception for persistence operations."""


class RecordNotFound(PersistenceError):
    pass


class ImmutableApprovedInvoice(PersistenceError):
    pass


class InvalidTransition(PersistenceError):
    pass


class ApprovalConflict(PersistenceError):
    pass


class InvalidInvoiceMetadata(PersistenceError):
    pass


def canonical_decimal(value: Decimal | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, Decimal):
        raise TypeError("Expected a Decimal value")
    if not value.is_finite():
        raise ValueError("Decimal must be finite")
    _, problem = bounded_decimal(value)
    if problem:
        raise ValueError("Decimal exceeds supported numeric bounds")
    if value == 0:
        return "0"
    result = format(value, "f")
    return result.rstrip("0").rstrip(".") if "." in result else result


def normalize_identity(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = " ".join(value.split()).casefold()
    return normalized or None


def normalize_currency(value: str | None) -> str | None:
    return (value.strip().upper() or None) if value is not None else None


def _sha256(value: str) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-fA-F]{64}", value) is None:
        raise InvalidInvoiceMetadata("file_hash must be a 64-character SHA-256 hexadecimal digest")
    return value.lower()


def _text_field(invoice: InvoiceData, name: str) -> str | None:
    field = getattr(invoice, name)
    return field.value if field.status.value == "extracted" else None


def _searchable_values(reviewed: ReviewedInvoiceData, *, allow_unsearchable_total: bool = False) -> dict[str, Any]:
    vendor = reviewed.vendor_name.value if reviewed.vendor_name.review.status.value in {"unreviewed", "confirmed", "corrected"} else None
    number = reviewed.invoice_number.value if reviewed.invoice_number.review.status.value in {"unreviewed", "confirmed", "corrected"} else None
    date_field = reviewed.invoice_date.value if reviewed.invoice_date.review.status.value in {"unreviewed", "confirmed", "corrected"} else None
    currency = reviewed.currency.value if reviewed.currency.review.status.value in {"unreviewed", "confirmed", "corrected"} else None
    total = reviewed.total_amount.value if reviewed.total_amount.review.status.value in {"unreviewed", "confirmed", "corrected"} else None
    # Preserve an unsupported extracted value in the snapshot, but never format
    # it into a searchable column. Financial validation will block readiness.
    _, total_problem = bounded_decimal(total)
    searchable_total = None if total_problem and allow_unsearchable_total else canonical_decimal(total)
    return {
        "vendor_name": vendor, "vendor_normalized": normalize_identity(vendor),
        "invoice_number": number, "invoice_number_normalized": normalize_identity(number),
        "invoice_date": date_field, "currency": normalize_currency(currency), "total_amount": searchable_total,
    }


def create_invoice(session: Session, *, file_name: str, file_hash: str, normalization_result: dict[str, Any],
                   file_size: int | None = None, mime_type: str | None = None) -> Invoice:
    digest = _sha256(file_hash)
    if not isinstance(file_name, str) or not file_name.strip() or len(file_name) > 512:
        raise InvalidInvoiceMetadata("file_name must be nonblank and at most 512 characters")
    outcome = normalization_result.get("outcome")
    outcome = getattr(outcome, "value", outcome)
    if outcome not in {"successful", "partial", "failed"}:
        raise InvalidInvoiceMetadata("Unsupported extraction outcome")
    raw = normalization_result.get("raw_response")
    if raw is not None and not isinstance(raw, str):
        raise InvalidInvoiceMetadata("raw_response must be text or null")
    source = normalization_result.get("invoice_data")
    if outcome == "failed":
        if source is not None:
            raise InvalidInvoiceMetadata("Failed extraction cannot contain normalized invoice data")
        record = Invoice(file_name=file_name.strip(), file_hash=digest, raw_extraction_response=raw,
                         original_extraction=None, extraction_issues=list(normalization_result.get("issues", [])),
                         extraction_outcome=outcome, reviewed_data=None, status=InvoiceStatus.EXTRACTION_FAILED.value)
    else:
        if not isinstance(source, InvoiceData):
            raise InvalidInvoiceMetadata("Successful or partial result requires normalized InvoiceData")
        snapshot = source.model_dump(mode="json")
        reviewed = to_reviewed_invoice(reconstruct_invoice_data(snapshot))
        record = Invoice(file_name=file_name.strip(), file_hash=digest, raw_extraction_response=raw,
                         original_extraction=snapshot, extraction_issues=list(normalization_result.get("issues", [])),
                         extraction_outcome=outcome, reviewed_data=reviewed.model_dump(mode="json"),
                         status=InvoiceStatus.DRAFT.value, **_searchable_values(reviewed, allow_unsearchable_total=True))
    record.file_size = file_size
    record.mime_type = mime_type
    record.workspace_id = session.info.get("workspace_id", "local")
    session.add(record)
    session.flush()
    return record


def get_invoice(session: Session, invoice_id: str) -> Invoice:
    invoice = session.get(Invoice, invoice_id)
    if invoice is None:
        raise RecordNotFound("Invoice record was not found")
    return invoice


def reconstruct_original(invoice: Invoice) -> InvoiceData | None:
    if invoice.original_extraction is None:
        return None
    return reconstruct_invoice_data(invoice.original_extraction)


def reconstruct_reviewed(invoice: Invoice) -> ReviewedInvoiceData | None:
    if invoice.reviewed_data is None:
        return None
    return ReviewedInvoiceData.model_validate(invoice.reviewed_data)


def list_invoices(session: Session, *, limit: int = 100, offset: int = 0) -> list[Invoice]:
    return list(session.scalars(select(Invoice).order_by(Invoice.created_at.desc(), Invoice.id).limit(limit).offset(offset)))


def update_reviewed_data(session: Session, invoice_id: str, reviewed: ReviewedInvoiceData | dict[str, Any]) -> Invoice:
    invoice = get_invoice(session, invoice_id)
    if invoice.status == InvoiceStatus.APPROVED.value:
        raise ImmutableApprovedInvoice("Approved invoice records cannot be changed through ordinary review updates")
    if invoice.status != InvoiceStatus.DRAFT.value:
        raise InvalidTransition("Only draft invoices can be reviewed")
    payload = reviewed.model_dump(mode="json") if isinstance(reviewed, ReviewedInvoiceData) else reviewed
    try:
        validated = ReviewedInvoiceData.model_validate(payload)
    except ValidationError as exc:
        raise InvalidInvoiceMetadata("Reviewed invoice data is invalid") from exc
    invoice.reviewed_data = validated.model_dump(mode="json")
    invoice.warning_acknowledgements = []
    invoice.validation_results = None
    invoice.reviewed_at = datetime.now(timezone.utc)
    for name, value in _searchable_values(validated).items():
        setattr(invoice, name, value)
    invoice.updated_at = datetime.now(timezone.utc)
    session.flush()
    return invoice


def approve_invoice(session: Session, invoice_id: str) -> Invoice:
    invoice = get_invoice(session, invoice_id)
    if invoice.status != InvoiceStatus.DRAFT.value:
        raise InvalidTransition("Only draft invoices can be approved")
    reviewed = reconstruct_reviewed(invoice)
    if reviewed is None:
        raise InvalidTransition("Approval requires a reviewed invoice snapshot")
    searchable = _searchable_values(reviewed)
    if not searchable["vendor_normalized"] or not searchable["invoice_number_normalized"]:
        raise InvalidTransition("Approval requires usable vendor and invoice number identities")
    for name, value in searchable.items():
        setattr(invoice, name, value)
    invoice.status = InvoiceStatus.APPROVED.value
    now = datetime.now(timezone.utc)
    invoice.approved_at = now
    invoice.updated_at = now
    try:
        session.flush()
    except IntegrityError as exc:
        constraint_text = str(getattr(exc.orig, "args", [""])[0]).lower()
        if "uq_approved_vendor_invoice" in constraint_text or "uq_approved_file_hash" in constraint_text or "unique constraint failed: invoices." in constraint_text:
            raise ApprovalConflict("An approved invoice already uses this identity or file") from exc
        raise
    return invoice
