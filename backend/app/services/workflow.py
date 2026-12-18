"""Invoice workflow rules. The request boundary owns commit and rollback."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.models import Invoice, InvoiceStatus
from app.schemas import ExtractionStatus, LineItemCollectionStatus, ReviewStatus, ReviewedInvoiceData
from app.services import duplicates, persistence, validation
from app.services.duplicates import DuplicateDetectionResult

FIELDS = ("vendor_name", "invoice_number", "invoice_date", "due_date", "currency",
          "subtotal", "tax_amount", "discount_amount", "additional_charges", "total_amount")
ITEM_FIELDS = ("description", "quantity", "unit_price", "amount")
OPTIONAL = {"tax_amount", "discount_amount", "additional_charges"}


class WorkflowError(Exception):
    def __init__(self, code: str, message: str, status: int = 409, **details):
        super().__init__(message)
        self.code, self.message, self.status, self.details = code, message, status, details


class Readiness(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str
    can_approve: bool = False
    reasons: list[str] = Field(default_factory=list)
    financial: validation.ValidationResult | None = None
    duplicates: DuplicateDetectionResult | None = None
    unresolved_findings: list[dict] = Field(default_factory=list)
    findings: list[dict] = Field(default_factory=list)


def require_draft(record: Invoice, version: int) -> None:
    if record.version != version:
        raise WorkflowError("STALE_INVOICE_VERSION", "The invoice has changed. Reload it before continuing.")
    if record.status != InvoiceStatus.DRAFT.value:
        raise WorkflowError("INVALID_LIFECYCLE_TRANSITION", "Only active drafts can be changed.")


def _invalid_review():
    raise WorkflowError("INVALID_REVIEW_DATA", "Review values or their supporting reasons are invalid.", 422)


def _check_field(original, reviewed, name: str, *, item: bool = False):
    value, state = reviewed.value, reviewed.review.status
    if isinstance(value, Decimal):
        _, problem = validation.bounded_decimal(value, quantity=name == "quantity")
        if problem:
            _invalid_review()
    source = original.value if original.status == ExtractionStatus.EXTRACTED else None
    if state == ReviewStatus.CONFIRMED:
        if original.status != ExtractionStatus.EXTRACTED or value != source:
            _invalid_review()
    elif state == ReviewStatus.CORRECTED:
        if value is None or not (reviewed.review.reason or "").strip():
            _invalid_review()
    elif state == ReviewStatus.CONFIRMED_NOT_APPLICABLE:
        if item or name not in OPTIONAL or original.status == ExtractionStatus.EXTRACTED:
            _invalid_review()
    elif state == ReviewStatus.UNREVIEWED:
        if value != source:
            _invalid_review()
    elif state == ReviewStatus.UNRESOLVED and value is not None:
        _invalid_review()


def check_review(original, reviewed: ReviewedInvoiceData) -> None:
    if original is None:
        _invalid_review()
    for name in FIELDS:
        _check_field(getattr(original, name), getattr(reviewed, name), name)
    old, new = original.line_items, reviewed.line_items
    if [(i.line_item_id, i.original_position) for i in old.items] != [
            (i.line_item_id, i.original_position) for i in new.items]:
        _invalid_review()
    if new.status != old.status and not (
        old.status == LineItemCollectionStatus.PARTIAL and new.status == LineItemCollectionStatus.EXTRACTED
    ):
        _invalid_review()
    for source, item in zip(old.items, new.items):
        for name in ITEM_FIELDS:
            _check_field(getattr(source, name), getattr(item, name), name, item=True)


def save_review(session: Session, invoice_id: str, version: int, reviewed: ReviewedInvoiceData) -> Invoice:
    record = persistence.get_invoice(session, invoice_id)
    require_draft(record, version)
    check_review(persistence.reconstruct_original(record), reviewed)
    return persistence.update_reviewed_data(session, invoice_id, reviewed)


def _fingerprint(record: Invoice, finding: duplicates.DuplicateFinding) -> str:
    content = {"invoice_id": record.id, "reviewed_data": record.reviewed_data,
               "finding": finding.model_dump(mode="json")}
    return hashlib.sha256(json.dumps(content, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _eligible(finding: duplicates.DuplicateFinding) -> bool:
    return (finding.severity == duplicates.DuplicateSeverity.WARNING
            and finding.match_types == [duplicates.MatchType.POSSIBLE_DUPLICATE])


def readiness(session: Session, record: Invoice) -> Readiness:
    if record.status != InvoiceStatus.DRAFT.value:
        return Readiness(status="not_applicable", reasons=["LIFECYCLE_NOT_DRAFT"])
    reviewed = persistence.reconstruct_reviewed(record)
    if reviewed is None:
        return Readiness(status="blocked", reasons=["REVIEW_DATA_MISSING"])
    try:
        check_review(persistence.reconstruct_original(record), reviewed)
    except WorkflowError:
        return Readiness(status="blocked", reasons=["REVIEW_INTEGRITY_INVALID"])
    financial = validation.validate_invoice(reviewed, reference_date=date.today())
    duplicate = duplicates.detect_duplicates(session, record.id)
    acknowledged = {a.get("fingerprint") for a in record.warning_acknowledgements or []}
    findings, unresolved, reasons = [], [], []
    blocked = False
    for finding in duplicate.findings:
        fingerprint = _fingerprint(record, finding)
        eligible = _eligible(finding)
        resolved = eligible and fingerprint in acknowledged
        entry = {"fingerprint": fingerprint, "acknowledgeable": eligible, "acknowledged": resolved,
                 "finding": finding.model_dump(mode="json")}
        findings.append(entry)
        if finding.severity == duplicates.DuplicateSeverity.ERROR or (
                finding.severity == duplicates.DuplicateSeverity.WARNING and not eligible):
            blocked = True
            reasons.append(finding.code)
            unresolved.append(entry)
        elif eligible and not resolved:
            reasons.append(finding.code)
            unresolved.append(entry)
    for issue in financial.issues:
        if issue.severity == validation.ValidationSeverity.ERROR:
            blocked = True
            reasons.append(issue.code)
        elif issue.severity == validation.ValidationSeverity.WARNING:
            reasons.append(issue.code)
    if any(check.state != "completed" for check in duplicate.checks.values()):
        reasons.append("DUPLICATE_CHECKS_INCOMPLETE")
    status = "blocked" if blocked else "needs_review" if reasons else "ready"
    return Readiness(status=status, can_approve=status == "ready", reasons=list(dict.fromkeys(reasons)),
                     financial=financial, duplicates=duplicate, findings=findings, unresolved_findings=unresolved)


def acknowledge(session: Session, invoice_id: str, version: int, fingerprint: str, reason: str) -> Invoice:
    record = persistence.get_invoice(session, invoice_id)
    require_draft(record, version)
    current = readiness(session, record)
    entry = next((f for f in current.findings if f["fingerprint"] == fingerprint), None)
    if entry is None:
        raise WorkflowError("STALE_WARNING", "The finding has changed or no longer exists.")
    if not entry["acknowledgeable"] or entry["acknowledged"]:
        raise WorkflowError("WARNING_NOT_ACKNOWLEDGEABLE", "This finding cannot be acknowledged.")
    if not reason.strip():
        raise WorkflowError("INVALID_REVIEW_DATA", "An investigation reason is required.", 422)
    record.warning_acknowledgements = [*(record.warning_acknowledgements or []),
        {"fingerprint": fingerprint, "invoice_id": record.id, "finding": entry["finding"],
         "reason": reason.strip(), "timestamp": datetime.now(timezone.utc).isoformat()}]
    session.flush()
    return record


def discard(session: Session, invoice_id: str, version: int, reason: str, retained_id: str | None) -> Invoice:
    record = persistence.get_invoice(session, invoice_id)
    require_draft(record, version)
    if not reason.strip():
        raise WorkflowError("INVALID_REVIEW_DATA", "A discard reason is required.", 422)
    if retained_id:
        if retained_id == record.id:
            raise WorkflowError("INVALID_RETAINED_INVOICE", "Retained invoice must be a different record.")
        retained = persistence.get_invoice(session, retained_id)
        if retained.status not in (InvoiceStatus.DRAFT.value, InvoiceStatus.APPROVED.value):
            raise WorkflowError("INVALID_RETAINED_INVOICE", "Retained invoice must be an active or approved record.")
        findings = duplicates.detect_duplicates(session, record.id).findings
        if not any(f.matched_invoice_id == retained_id for f in findings):
            raise WorkflowError("INVALID_RETAINED_INVOICE", "No current duplicate relationship was found.")
    record.status = InvoiceStatus.DISCARDED.value
    record.discard_reason = reason.strip()
    record.discarded_at = datetime.now(timezone.utc)
    record.retained_invoice_id = retained_id
    session.flush()
    return record


def approve(session: Session, invoice_id: str, version: int) -> Invoice:
    record = persistence.get_invoice(session, invoice_id)
    require_draft(record, version)
    current = readiness(session, record)
    if not current.can_approve:
        raise WorkflowError("APPROVAL_BLOCKED", "The invoice is not ready for approval.", readiness=current.model_dump(mode="json"))
    return persistence.approve_invoice(session, invoice_id)
