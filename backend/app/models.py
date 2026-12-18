"""Portable single-table invoice persistence model."""

from datetime import date, datetime, timezone
from enum import Enum
from uuid import uuid4

from sqlalchemy import CheckConstraint, Date, DateTime, Index, Integer, JSON, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class InvoiceStatus(str, Enum):
    DRAFT = "draft"
    EXTRACTION_FAILED = "extraction_failed"
    APPROVED = "approved"
    DISCARDED = "discarded"


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'extraction_failed', 'approved', 'discarded')", name="ck_invoice_status"),
        CheckConstraint("status != 'approved' OR (vendor_normalized IS NOT NULL AND length(trim(vendor_normalized)) > 0)", name="ck_approved_vendor"),
        CheckConstraint("status != 'approved' OR (invoice_number_normalized IS NOT NULL AND length(trim(invoice_number_normalized)) > 0)", name="ck_approved_invoice_number"),
        CheckConstraint("(status = 'approved' AND approved_at IS NOT NULL) OR (status != 'approved' AND approved_at IS NULL)", name="ck_approval_timestamp"),
        Index("ix_invoice_file_hash", "file_hash"),
        Index("ix_invoice_vendor_number", "vendor_normalized", "invoice_number_normalized"),
        Index("ix_invoice_created_at", "created_at"),
        Index("uq_approved_vendor_invoice", "workspace_id", "vendor_normalized", "invoice_number_normalized", unique=True,
              sqlite_where=text("status = 'approved'"), postgresql_where=text("status = 'approved'")),
        Index("uq_approved_file_hash", "workspace_id", "file_hash", unique=True,
              sqlite_where=text("status = 'approved'"), postgresql_where=text("status = 'approved'")),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, default="local", server_default="local")
    file_name: Mapped[str] = mapped_column(String(512), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int | None] = mapped_column(Integer)
    mime_type: Mapped[str | None] = mapped_column(String(64))
    vendor_name: Mapped[str | None] = mapped_column(String(512))
    vendor_normalized: Mapped[str | None] = mapped_column(String(512))
    invoice_number: Mapped[str | None] = mapped_column(String(256))
    invoice_number_normalized: Mapped[str | None] = mapped_column(String(256))
    invoice_date: Mapped[date | None] = mapped_column(Date)
    currency: Mapped[str | None] = mapped_column(String(16))
    total_amount: Mapped[str | None] = mapped_column(Text)
    raw_extraction_response: Mapped[str | None] = mapped_column(Text)
    original_extraction: Mapped[dict | None] = mapped_column(JSON)
    extraction_issues: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    extraction_outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    reviewed_data: Mapped[dict | None] = mapped_column(JSON)
    validation_results: Mapped[dict | list | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=InvoiceStatus.DRAFT.value)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    warning_acknowledgements: Mapped[list] = mapped_column(JSON, nullable=False, default=list, server_default=text("'[]'"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discard_reason: Mapped[str | None] = mapped_column(Text)
    retained_invoice_id: Mapped[str | None] = mapped_column(String(36))

    __mapper_args__ = {"version_id_col": version}
