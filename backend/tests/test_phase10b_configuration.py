"""Offline checks for deployment settings and PostgreSQL DDL compilation."""

import pytest
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from app.config import Settings
from app.database import create_engine_for_url
from app.models import Invoice
from app.security_models import DemoSession, ExtractionLease, SecurityCounter
from sqlalchemy.dialects.postgresql import insert as pg_insert


@pytest.mark.parametrize("origin", ["*", "https://example.com/", "https://user@example.com", "null"])
def test_reject_unsafe_origins(origin):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, allowed_origins=[origin])


def test_explicit_origin_and_postgresql_ddl():
    assert Settings(_env_file=None, allowed_origins=["https://review.example.com"]).allowed_origins
    dialect = postgresql.dialect()
    assert "CREATE TABLE invoices" in str(CreateTable(Invoice.__table__).compile(dialect=dialect))
    indexes = {i.name: str(CreateIndex(i).compile(dialect=dialect)) for i in Invoice.__table__.indexes}
    for name in ("uq_approved_vendor_invoice", "uq_approved_file_hash"):
        assert "CREATE UNIQUE INDEX" in indexes[name]
        assert "WHERE status = 'approved'" in indexes[name]


def test_engine_hides_bound_parameters():
    engine = create_engine_for_url("sqlite://")
    try:
        assert engine.hide_parameters
    finally:
        engine.dispose()


def test_security_postgresql_ddl_and_reservation_insert_compile():
    dialect = postgresql.dialect()
    for model in (DemoSession, ExtractionLease, SecurityCounter):
        assert model.__tablename__ in str(CreateTable(model.__table__).compile(dialect=dialect))
    statement = pg_insert(SecurityCounter).values(name="example", value=0).on_conflict_do_nothing(index_elements=["name"])
    assert "ON CONFLICT" in str(statement.compile(dialect=dialect))
    indexes = {i.name: i for i in Invoice.__table__.indexes}
    assert [c.name for c in indexes["uq_approved_file_hash"].columns] == ["workspace_id", "file_hash"]
