"""Public API contracts. Control fields are deliberately strict."""

from datetime import date, datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StringConstraints, field_validator

from app.schemas import ReviewedInvoiceData
from app.services.validation import MAX_LINE_ITEMS
from app.services.workflow import Readiness


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


Version = Annotated[StrictInt, Field(gt=0)]
Reason = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=2000)]


class VersionRequest(Contract):
    expected_version: Version


class ReviewRequest(VersionRequest):
    reviewed_data: ReviewedInvoiceData

    @field_validator("reviewed_data", mode="before")
    @classmethod
    def exact_numeric_inputs(cls, value):
        # JSON fractional numbers have already passed through binary float.
        if not isinstance(value, dict):
            return value
        numeric = [value.get(name) for name in
                   ("subtotal", "tax_amount", "discount_amount", "additional_charges", "total_amount")]
        collection = value.get("line_items")
        if isinstance(collection, dict) and isinstance(collection.get("items"), list):
            if len(collection["items"]) > MAX_LINE_ITEMS:
                raise ValueError("Too many line items")
            for item in collection["items"]:
                if isinstance(item, dict):
                    numeric.extend(item.get(name) for name in ("quantity", "unit_price", "amount"))
        for field in numeric:
            if isinstance(field, dict):
                amount = field.get("value")
                if isinstance(amount, (float, bool)) or isinstance(amount, str) and len(amount) > 128:
                    raise ValueError("Numeric values must be bounded decimal strings or integers")
        for name, limit in (("vendor_name", 512), ("invoice_number", 256), ("currency", 16)):
            field = value.get(name)
            if isinstance(field, dict) and isinstance(field.get("value"), str) and len(field["value"]) > limit:
                raise ValueError("Text exceeds the supported length")
        return value


class WarningRequest(VersionRequest):
    fingerprint: Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9a-f]{64}$")]
    reason: Reason


class DiscardRequest(VersionRequest):
    reason: Reason
    retained_invoice_id: str | None = Field(default=None, max_length=36)


class ApproveRequest(VersionRequest):
    confirm_review: StrictBool

    @field_validator("confirm_review")
    @classmethod
    def must_confirm(cls, value):
        if value is not True:
            raise ValueError("Explicit confirmation is required")
        return value


class FileInfo(Contract):
    filename: str
    sha256: str
    size_bytes: int | None
    mime_type: str | None


class InvoiceSummary(Contract):
    id: str
    filename: str
    vendor_name: str | None
    invoice_number: str | None
    invoice_date: date | None
    currency: str | None
    total_amount: str | None
    status: str
    version: int
    created_at: datetime
    updated_at: datetime


class InvoiceDetail(Contract):
    id: str
    status: str
    version: int
    extraction_outcome: str
    file: FileInfo
    original_extraction: dict[str, Any] | None
    reviewed_data: ReviewedInvoiceData | None
    extraction_issues: list[dict]
    warning_acknowledgements: list[dict]
    readiness: Readiness
    created_at: datetime
    updated_at: datetime
    reviewed_at: datetime | None
    approved_at: datetime | None
    discarded_at: datetime | None
    discard_reason: str | None
    retained_invoice_id: str | None
