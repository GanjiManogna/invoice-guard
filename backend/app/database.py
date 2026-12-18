"""SQLAlchemy engine and session setup; table creation is always explicit."""

from collections.abc import Generator
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.orm import with_loader_criteria

from app.config import settings


class Base(DeclarativeBase):
    pass


@event.listens_for(Session, "do_orm_execute")
def scope_invoice_queries(state):
    workspace = state.session.info.get("workspace_id")
    if workspace and state.is_select:
        from app.models import Invoice
        state.statement = state.statement.options(
            with_loader_criteria(Invoice, Invoice.workspace_id == workspace, include_aliases=True))


def create_engine_for_url(database_url: str, **kwargs: Any) -> Engine:
    options = dict(kwargs)
    options.setdefault("hide_parameters", True)
    if database_url.startswith("sqlite:"):
        options.setdefault("connect_args", {"check_same_thread": False})
    elif database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(database_url, **options)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection: Any, _record: Any) -> None:
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, class_=Session)


engine = create_engine_for_url(settings.database_url)
SessionLocal = create_session_factory(engine)


def get_db() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def initialize_database(target_engine: Engine = engine) -> None:
    from app import models  # noqa: F401 - register tables without import-time creation
    from app import security_models  # noqa: F401

    Base.metadata.create_all(bind=target_engine)
