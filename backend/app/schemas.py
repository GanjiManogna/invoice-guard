"""Internal extraction, reviewed data, and Gemini wire schemas."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any, Generic, TypeVar
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExtractionStatus(str, Enum):
    EXTRACTED = "extracted"
    NOT_PRESENT = "not_present"
    UNREADABLE = "unreadable"
    AMBIGUOUS = "ambiguous"
    NOT_APPLICABLE = "not_applicable"
    UNKNOWN = "unknown"
    INVALID = "invalid"  # Reserved for backend normalization.


T = TypeVar("T", str, Decimal, date)


class ExtractedField(StrictModel, Generic[T]):
    value: T | None = None
    status: ExtractionStatus = ExtractionStatus.UNKNOWN
    source_text: str | None = None
    page_number: int | None = Field(default=None, gt=0, strict=True)
    note: str | None = None

    @field_validator("status", mode="before")
    @classmethod
    def invalid_is_backend_only(cls, value: Any, info: Any) -> Any:
        if (value == ExtractionStatus.INVALID or value == "invalid") and not (info.context or {}).get("allow_internal_status", False):
            raise ValueError("invalid status is reserved for backend normalization")
        return value

    @field_validator("value", mode="before")
    @classmethod
    def reject_non_finite(cls, value: Any) -> Any:
        if isinstance(value, Decimal) and not value.is_finite():
            raise ValueError("Decimal values must be finite")
        if isinstance(value, bool):
            raise ValueError("Boolean values are not valid extraction values")
        return value

    @model_validator(mode="after")
    def check_consistency(self) -> ExtractedField[T]:
        if self.status == ExtractionStatus.EXTRACTED:
            if self.value is None:
                raise ValueError("extracted status requires a value")
            if isinstance(self.value, str) and not self.value.strip():
                raise ValueError("extracted strings cannot be blank")
        elif self.value is not None:
            raise ValueError("unresolved statuses require a null value")
        if self.status == ExtractionStatus.NOT_APPLICABLE and not (self.source_text or "").strip():
            raise ValueError("not_applicable requires supporting source_text")
        return self

    @field_serializer("value")
    def serialize_value(self, value: Any) -> Any:
        return str(value) if isinstance(value, Decimal) else value


class ExtractedLineItem(StrictModel):
    line_item_id: str = Field(default_factory=lambda: str(uuid4()))
    original_position: int = Field(gt=0)
    description: ExtractedField[str] = Field(default_factory=ExtractedField)
    quantity: ExtractedField[Decimal] = Field(default_factory=ExtractedField)
    unit_price: ExtractedField[Decimal] = Field(default_factory=ExtractedField)
    amount: ExtractedField[Decimal] = Field(default_factory=ExtractedField)

class LineItemCollectionStatus(str, Enum):
    EXTRACTED = "extracted"
    PARTIAL = "partial"
    NOT_PRESENT = "not_present"
    UNREADABLE = "unreadable"
    UNKNOWN = "unknown"
    INVALID = "invalid"


class ExtractedLineItemCollection(StrictModel):
    status: LineItemCollectionStatus = LineItemCollectionStatus.UNKNOWN
    items: list[ExtractedLineItem] = Field(default_factory=list)

    @field_validator("status", mode="before")
    @classmethod
    def invalid_is_backend_only(cls, value: Any, info: Any) -> Any:
        if (value == LineItemCollectionStatus.INVALID or value == "invalid") and not (info.context or {}).get("allow_internal_status", False):
            raise ValueError("invalid collection status is reserved for backend normalization")
        return value

    @model_validator(mode="after")
    def check_collection(self) -> ExtractedLineItemCollection:
        if self.status == LineItemCollectionStatus.EXTRACTED:
            if not self.items or any(not line_item_complete(item) for item in self.items):
                raise ValueError("extracted collection requires complete, non-empty items")
        elif self.status in {
            LineItemCollectionStatus.NOT_PRESENT,
            LineItemCollectionStatus.UNREADABLE,
            LineItemCollectionStatus.UNKNOWN,
        } and self.items:
            raise ValueError(f"{self.status.value} collection must not contain items")
        if self.status == LineItemCollectionStatus.PARTIAL and not self.items:
            raise ValueError("partial collection requires at least one retained item")
        positions = [item.original_position for item in self.items]
        if len(positions) != len(set(positions)):
            raise ValueError("line item positions must be unique")
        identifiers = [item.line_item_id for item in self.items]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("line item identifiers must be unique")
        return self


def line_item_complete(item: ExtractedLineItem) -> bool:
    return all(
        field.status == ExtractionStatus.EXTRACTED
        for field in (item.description, item.quantity, item.unit_price, item.amount)
    )


class InvoiceData(StrictModel):
    vendor_name: ExtractedField[str] = Field(default_factory=ExtractedField)
    invoice_number: ExtractedField[str] = Field(default_factory=ExtractedField)
    invoice_date: ExtractedField[date] = Field(default_factory=ExtractedField)
    due_date: ExtractedField[date] = Field(default_factory=ExtractedField)
    currency: ExtractedField[str] = Field(default_factory=ExtractedField)
    line_items: ExtractedLineItemCollection = Field(default_factory=ExtractedLineItemCollection)
    subtotal: ExtractedField[Decimal] = Field(default_factory=ExtractedField)
    tax_amount: ExtractedField[Decimal] = Field(default_factory=ExtractedField)
    discount_amount: ExtractedField[Decimal] = Field(default_factory=ExtractedField)
    additional_charges: ExtractedField[Decimal] = Field(default_factory=ExtractedField)
    total_amount: ExtractedField[Decimal] = Field(default_factory=ExtractedField)

    @classmethod
    def reconstruct_trusted(cls, value: dict[str, Any] | str) -> InvoiceData:
        """Revalidate a trusted persisted snapshot, allowing only backend invalid statuses."""
        if isinstance(value, str):
            return cls.model_validate_json(value, context={"allow_internal_status": True})
        return cls.model_validate(value, context={"allow_internal_status": True})


class ReviewStatus(str, Enum):
    UNREVIEWED = "unreviewed"
    UNRESOLVED = "unresolved"
    CONFIRMED = "confirmed"
    CORRECTED = "corrected"
    CONFIRMED_NOT_APPLICABLE = "confirmed_not_applicable"


class ReviewMetadata(StrictModel):
    status: ReviewStatus = ReviewStatus.UNREVIEWED
    reason: str | None = None


class ReviewedField(StrictModel, Generic[T]):
    value: T | None = None
    review: ReviewMetadata = Field(default_factory=ReviewMetadata)

    @model_validator(mode="after")
    def check_review(self) -> ReviewedField[T]:
        if self.review.status in (ReviewStatus.CONFIRMED, ReviewStatus.CORRECTED) and self.value is None:
            raise ValueError(f"{self.review.status.value} requires a value")
        if self.review.status in (ReviewStatus.CONFIRMED, ReviewStatus.CORRECTED) and isinstance(self.value, str) and not self.value.strip():
            raise ValueError(f"{self.review.status.value} text must be nonblank")
        if self.review.status == ReviewStatus.CORRECTED and not (self.review.reason or "").strip():
            raise ValueError("corrected requires a nonblank reason")
        if self.review.status == ReviewStatus.CONFIRMED_NOT_APPLICABLE:
            if self.value is not None or not (self.review.reason or "").strip():
                raise ValueError("confirmed_not_applicable requires null value and a reason")
        if self.review.status == ReviewStatus.UNRESOLVED and self.value is not None:
            raise ValueError("unresolved fields cannot contain a value")
        return self


class ReviewedLineItem(StrictModel):
    line_item_id: str
    original_position: int = Field(gt=0)
    description: ReviewedField[str] = Field(default_factory=ReviewedField)
    quantity: ReviewedField[Decimal] = Field(default_factory=ReviewedField)
    unit_price: ReviewedField[Decimal] = Field(default_factory=ReviewedField)
    amount: ReviewedField[Decimal] = Field(default_factory=ReviewedField)


class ReviewedLineItemCollection(StrictModel):
    status: LineItemCollectionStatus
    items: list[ReviewedLineItem] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_collection(self) -> ReviewedLineItemCollection:
        if self.status == LineItemCollectionStatus.EXTRACTED and not self.items:
            raise ValueError("complete reviewed collection cannot be empty")
        if self.status == LineItemCollectionStatus.PARTIAL and not self.items:
            raise ValueError("partial reviewed collection cannot be empty")
        if self.status == LineItemCollectionStatus.EXTRACTED and any(
            all(getattr(item, name).value is None for name in ("description", "quantity", "unit_price", "amount"))
            for item in self.items
        ):
            raise ValueError("complete reviewed collection cannot contain entirely unresolved items")
        if self.status in {LineItemCollectionStatus.NOT_PRESENT, LineItemCollectionStatus.UNREADABLE, LineItemCollectionStatus.UNKNOWN} and self.items:
            raise ValueError(f"{self.status.value} reviewed collection cannot contain items")
        ids = [item.line_item_id for item in self.items]
        positions = [item.original_position for item in self.items]
        if len(ids) != len(set(ids)) or len(positions) != len(set(positions)):
            raise ValueError("reviewed line item identifiers and positions must be unique")
        return self


class ReviewedInvoiceData(StrictModel):
    vendor_name: ReviewedField[str] = Field(default_factory=ReviewedField)
    invoice_number: ReviewedField[str] = Field(default_factory=ReviewedField)
    invoice_date: ReviewedField[date] = Field(default_factory=ReviewedField)
    due_date: ReviewedField[date] = Field(default_factory=ReviewedField)
    currency: ReviewedField[str] = Field(default_factory=ReviewedField)
    line_items: ReviewedLineItemCollection = Field(default_factory=lambda: ReviewedLineItemCollection(status=LineItemCollectionStatus.UNKNOWN))
    subtotal: ReviewedField[Decimal] = Field(default_factory=ReviewedField)
    tax_amount: ReviewedField[Decimal] = Field(default_factory=ReviewedField)
    discount_amount: ReviewedField[Decimal] = Field(default_factory=ReviewedField)
    additional_charges: ReviewedField[Decimal] = Field(default_factory=ReviewedField)
    total_amount: ReviewedField[Decimal] = Field(default_factory=ReviewedField)


def _review_field(source: ExtractedField[Any]) -> ReviewedField[Any]:
    if source.status == ExtractionStatus.EXTRACTED:
        return ReviewedField(value=source.value)
    return ReviewedField(value=None, review=ReviewMetadata(status=ReviewStatus.UNRESOLVED))


def to_reviewed_invoice(source: InvoiceData) -> ReviewedInvoiceData:
    """Create an independent clerk-editable representation; never auto-confirm."""
    data: dict[str, Any] = {}
    for name in ("vendor_name", "invoice_number", "invoice_date", "due_date", "currency",
                 "subtotal", "tax_amount", "discount_amount", "additional_charges", "total_amount"):
        data[name] = _review_field(getattr(source, name))
    data["line_items"] = ReviewedLineItemCollection(
        status=source.line_items.status,
        items=[ReviewedLineItem(
            line_item_id=item.line_item_id,
            original_position=item.original_position,
            description=_review_field(item.description),
            quantity=_review_field(item.quantity),
            unit_price=_review_field(item.unit_price),
            amount=_review_field(item.amount),
        ) for item in source.line_items.items],
    )
    return ReviewedInvoiceData(**data)


class WireExtractionStatus(str, Enum):
    EXTRACTED = "extracted"
    NOT_PRESENT = "not_present"
    UNREADABLE = "unreadable"
    AMBIGUOUS = "ambiguous"
    NOT_APPLICABLE = "not_applicable"
    UNKNOWN = "unknown"


class WireCollectionStatus(str, Enum):
    EXTRACTED = "extracted"
    PARTIAL = "partial"
    NOT_PRESENT = "not_present"
    UNREADABLE = "unreadable"
    UNKNOWN = "unknown"


class WireField(StrictModel, Generic[T]):
    value: T | None = None
    status: WireExtractionStatus = WireExtractionStatus.UNKNOWN
    source_text: str | None = None
    page_number: int | None = None
    note: str | None = None


WireStringField = WireField[str]
WireDecimalField = WireField[str]
WireDateField = WireField[str]


class WireLineItem(StrictModel):
    description: WireStringField = Field(default_factory=WireStringField)
    quantity: WireDecimalField = Field(default_factory=WireDecimalField)
    unit_price: WireDecimalField = Field(default_factory=WireDecimalField)
    amount: WireDecimalField = Field(default_factory=WireDecimalField)


class WireLineItemCollection(StrictModel):
    status: WireCollectionStatus
    items: list[WireLineItem] = Field(default_factory=list)


class GeminiInvoiceWire(StrictModel):
    vendor_name: WireStringField = Field(default_factory=WireStringField)
    invoice_number: WireStringField = Field(default_factory=WireStringField)
    invoice_date: WireDateField = Field(default_factory=WireDateField)
    due_date: WireDateField = Field(default_factory=WireDateField)
    currency: WireStringField = Field(default_factory=WireStringField)
    line_items: WireLineItemCollection = Field(default_factory=lambda: WireLineItemCollection(status=LineItemCollectionStatus.UNKNOWN))
    subtotal: WireDecimalField = Field(default_factory=WireDecimalField)
    tax_amount: WireDecimalField = Field(default_factory=WireDecimalField)
    discount_amount: WireDecimalField = Field(default_factory=WireDecimalField)
    additional_charges: WireDecimalField = Field(default_factory=WireDecimalField)
    total_amount: WireDecimalField = Field(default_factory=WireDecimalField)


def reconstruct_invoice_data(value: dict[str, Any] | str) -> InvoiceData:
    """Trusted persistence boundary for reconstructing validated extraction snapshots."""
    return InvoiceData.reconstruct_trusted(value)

