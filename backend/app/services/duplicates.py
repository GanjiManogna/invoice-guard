"""Read-only, deterministic duplicate checks over persisted invoice history."""

from __future__ import annotations

import hashlib
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import Enum

from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Invoice, InvoiceStatus
from app.services.persistence import (
    PersistenceError, RecordNotFound, canonical_decimal, normalize_currency, normalize_identity,
)
from app.services.validation import SUPPORTED_CURRENCIES, bounded_decimal


class DuplicateSeverity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class MatchType(str, Enum):
    EXACT_FILE = "exact_file"
    INVOICE_IDENTITY = "invoice_identity"
    POSSIBLE_DUPLICATE = "possible_duplicate"


class DuplicateStatus(str, Enum):
    BLOCKED = "blocked"
    NEEDS_REVIEW = "needs_review"
    INCOMPLETE = "incomplete"
    NO_MATCHES = "no_matches"


class CheckState(BaseModel):
    state: str
    reason: str | None = None


class DuplicateFinding(BaseModel):
    code: str
    severity: DuplicateSeverity
    matched_invoice_id: str
    matched_status: InvoiceStatus
    matched_version: int = 1
    match_types: list[MatchType]
    message: str
    vendor_name: str | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    currency: str | None = None
    total_amount: str | None = None


class DuplicateDetectionResult(BaseModel):
    status: DuplicateStatus
    duplicate_checks_passed: bool
    checks: dict[str, CheckState]
    findings: list[DuplicateFinding] = Field(default_factory=list)


class PendingInvoiceChanges(PersistenceError):
    """The caller must flush current invoice changes before checking."""


def calculate_file_hash(file_bytes: bytes) -> str:
    """Hash original uploaded bytes on the server."""
    return hashlib.sha256(file_bytes).hexdigest()


def _hash(value: str | None) -> str | None:
    return value.lower() if isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{64}", value) else None


def _total(value: str | None) -> str | None:
    # Bound input length before parsing, then reuse the financial numeric policy.
    if not isinstance(value, str) or len(value) > 128:
        return None
    try:
        number = Decimal(value)
        _, problem = bounded_decimal(number)
        return None if problem else canonical_decimal(number)
    except (InvalidOperation, ValueError):
        return None


def _columns():
    return (Invoice.id, Invoice.status, Invoice.version, Invoice.file_hash, Invoice.vendor_name,
            Invoice.vendor_normalized, Invoice.invoice_number, Invoice.invoice_number_normalized,
            Invoice.invoice_date, Invoice.currency, Invoice.total_amount)


def _finding(row, types: list[MatchType]) -> DuplicateFinding:
    primary = types[0]
    status = InvoiceStatus(row.status)
    if status == InvoiceStatus.EXTRACTION_FAILED:
        code, severity, message = "PREVIOUS_EXTRACTION_FAILED", DuplicateSeverity.INFO, "This file was previously submitted with a failed extraction."
    elif primary == MatchType.POSSIBLE_DUPLICATE:
        code = "POSSIBLE_DUPLICATE_APPROVED" if status == InvoiceStatus.APPROVED else "POSSIBLE_DUPLICATE_DRAFT"
        severity, message = DuplicateSeverity.WARNING, "Supplier, date, currency and total match another invoice. Investigate the possible duplicate."
    elif status == InvoiceStatus.APPROVED:
        code = "DUPLICATE_FILE_APPROVED" if primary == MatchType.EXACT_FILE else "DUPLICATE_IDENTITY_APPROVED"
        severity, message = DuplicateSeverity.ERROR, "This invoice matches an invoice previously approved in InvoiceGuard."
    else:
        code = "DUPLICATE_FILE_DRAFT" if primary == MatchType.EXACT_FILE else "DUPLICATE_IDENTITY_DRAFT"
        severity, message = DuplicateSeverity.WARNING, "Another draft matches this invoice. Investigate the submission."
    return DuplicateFinding(code=code, severity=severity, matched_invoice_id=row.id, matched_version=row.version,
                            matched_status=status, match_types=types, message=message,
                            vendor_name=row.vendor_name, invoice_number=row.invoice_number,
                            invoice_date=row.invoice_date, currency=normalize_currency(row.currency),
                            total_amount=_total(row.total_amount))


def detect_duplicates(session: Session, current_invoice_id: str) -> DuplicateDetectionResult:
    """Check flushed database state. Database errors propagate to the transaction owner."""
    # Reading columns avoids returning stale or dirty ORM identity-map objects.
    with session.no_autoflush:
        for obj in session.dirty:
            if isinstance(obj, Invoice) and obj.id == current_invoice_id and session.is_modified(obj):
                raise PendingInvoiceChanges("Flush current invoice changes before duplicate detection")
        if any(isinstance(obj, Invoice) and obj.id == current_invoice_id for obj in session.deleted):
            raise PendingInvoiceChanges("Flush current invoice deletion before duplicate detection")
        current = session.execute(select(*_columns()).where(Invoice.id == current_invoice_id)).one_or_none()
        if current is None:
            raise RecordNotFound("Invoice record was not found")

        digest = _hash(current.file_hash)
        # A failed extraction has no reliable business attributes.
        usable = current.status != InvoiceStatus.EXTRACTION_FAILED.value
        vendor = normalize_identity(current.vendor_normalized) if usable else None
        number = normalize_identity(current.invoice_number_normalized) if usable else None
        currency = normalize_currency(current.currency) if usable else None
        total = _total(current.total_amount) if usable else None
        checks = {
            "exact_file": CheckState(state="completed") if digest else CheckState(state="unavailable", reason="A valid SHA-256 hash is required."),
            "invoice_identity": CheckState(state="completed") if vendor and number else CheckState(state="unavailable", reason="A usable supplier and invoice number are required."),
            "possible_duplicate": CheckState(state="completed") if vendor and current.invoice_date and currency in SUPPORTED_CURRENCIES and total is not None else CheckState(state="unavailable", reason="Supplier, date, supported currency and bounded total are required."),
        }
        matches: dict[str, tuple[object, list[MatchType]]] = {}

        def collect(condition, match_type: MatchType, *, business: bool = False, compare_total: bool = False):
            query = select(*_columns()).where(Invoice.id != current.id, Invoice.status != InvoiceStatus.DISCARDED.value, condition)
            if business:
                query = query.where(Invoice.status.in_([InvoiceStatus.DRAFT.value, InvoiceStatus.APPROVED.value]))
            for row in session.execute(query):
                if match_type == MatchType.EXACT_FILE and _hash(row.file_hash) != digest:
                    continue
                if compare_total:
                    historical_total = _total(row.total_amount)
                    if historical_total is None:
                        checks["possible_duplicate"] = CheckState(state="unavailable", reason="A candidate has an unusable total.")
                        continue
                    if historical_total != total:
                        continue
                if row.id not in matches:
                    matches[row.id] = (row, [])
                matches[row.id][1].append(match_type)

        if digest:
            collect(func.lower(Invoice.file_hash) == digest, MatchType.EXACT_FILE)
        if vendor and number:
            collect((Invoice.vendor_normalized == vendor) & (Invoice.invoice_number_normalized == number),
                    MatchType.INVOICE_IDENTITY, business=True)
        if checks["possible_duplicate"].state == "completed":
            collect((Invoice.vendor_normalized == vendor) & (Invoice.invoice_date == current.invoice_date)
                    & (func.upper(func.trim(Invoice.currency)) == currency),
                    MatchType.POSSIBLE_DUPLICATE, business=True, compare_total=True)

    findings = [_finding(row, types) for row, types in matches.values()]
    severity_order = {DuplicateSeverity.ERROR: 0, DuplicateSeverity.WARNING: 1, DuplicateSeverity.INFO: 2}
    type_order = {kind: index for index, kind in enumerate(MatchType)}
    findings.sort(key=lambda f: (severity_order[f.severity], type_order[f.match_types[0]], f.matched_invoice_id))
    severities = {finding.severity for finding in findings}
    complete = all(check.state == "completed" for check in checks.values())
    if DuplicateSeverity.ERROR in severities:
        status = DuplicateStatus.BLOCKED
    elif DuplicateSeverity.WARNING in severities:
        status = DuplicateStatus.NEEDS_REVIEW
    elif not complete:
        status = DuplicateStatus.INCOMPLETE
    else:
        status = DuplicateStatus.NO_MATCHES
    return DuplicateDetectionResult(status=status, duplicate_checks_passed=complete and status == DuplicateStatus.NO_MATCHES,
                                    checks=checks, findings=findings)
