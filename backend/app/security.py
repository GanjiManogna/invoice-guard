"""Persistent, workspace-scoped demo access and extraction reservations."""
import hashlib
import hmac
import secrets
import time
from uuid import uuid4

from fastapi import Depends, HTTPException, Request
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.security_models import DemoSession, ExtractionLease, SecurityCounter


def deny(status: int, code: str, message: str):
    raise HTTPException(status, detail={"code": code, "message": message})


def production_request(request: Request):
    if settings.invoiceguard_mode == "production":
        if len(settings.demo_access_code) < 16:
            deny(503, "SECURITY_NOT_CONFIGURED", "Demo access is unavailable.")
        if request.url.scheme != "https":
            deny(403, "HTTPS_REQUIRED", "Secure transport is required.")


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def ensure_counter(db: Session, name: str):
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    db.execute(insert(SecurityCounter).values(name=name, value=0).on_conflict_do_nothing(index_elements=["name"]))


def increment_window(db: Session, name: str, limit: int):
    ensure_counter(db, name)
    result = db.execute(update(SecurityCounter).where(
        SecurityCounter.name == name, SecurityCounter.value < limit
    ).values(value=SecurityCounter.value + 1))
    if result.rowcount != 1:
        deny(429, "RATE_LIMITED", "Too many requests. Please wait before trying again.")


def login(db: Session, code: str) -> dict:
    # Commit failed attempts too. The global window survives process restarts.
    try:
        increment_window(db, f"login:{int(time.time() // 60)}", settings.login_attempts_per_minute)
        db.commit()
    except Exception:
        db.rollback()
        raise
    if not hmac.compare_digest(digest(code), digest(settings.demo_access_code)):
        deny(401, "INVALID_ACCESS_CODE", "The demo access code is incorrect.")
    token = secrets.token_urlsafe(32)
    expires = time.time() + settings.session_ttl_seconds
    db.add(DemoSession(token_hash=digest(token), workspace_id=str(uuid4()), expires_at=expires, attempts=0))
    db.commit()
    return {"token": token, "expires_at": expires}


def bearer(request: Request) -> str:
    value = request.headers.get("authorization", "")
    if not value.startswith("Bearer ") or len(value) > 200:
        deny(401, "SESSION_REQUIRED", "Please sign in to the demo.")
    return digest(value[7:])


def require_workspace(request: Request, db: Session = Depends(get_db)) -> str:
    if settings.invoiceguard_mode == "development":
        return "local"
    production_request(request)
    session = db.get(DemoSession, bearer(request))
    if not session or session.expires_at <= time.time():
        deny(401, "SESSION_EXPIRED", "Your demo session has expired. Please sign in again.")
    return session.workspace_id


def invoice_db(workspace: str = Depends(require_workspace), db: Session = Depends(get_db)):
    db.info["workspace_id"] = workspace
    return db


def logout(request: Request, db: Session):
    if settings.invoiceguard_mode != "development":
        production_request(request)
        db.execute(delete(DemoSession).where(DemoSession.token_hash == bearer(request)))
        db.commit()


def reserve(db: Session, workspace: str) -> str | None:
    """One reservation permits exactly one provider attempt. Fail closed on errors."""
    if settings.invoiceguard_mode == "development":
        return None
    now = time.time()
    lease = str(uuid4())
    try:
        ensure_counter(db, "extraction:total")
        # This write serializes reservations on SQLite and PostgreSQL.
        result = db.execute(update(SecurityCounter).where(
            SecurityCounter.name == "extraction:total", SecurityCounter.value < settings.extraction_budget
        ).values(value=SecurityCounter.value + 1))
        if result.rowcount != 1:
            deny(429, "EXTRACTION_BUDGET_EXHAUSTED", "The demo extraction budget is exhausted.")
        result = db.execute(update(DemoSession).where(
            DemoSession.workspace_id == workspace, DemoSession.expires_at > now,
            DemoSession.attempts < settings.session_extraction_limit
        ).values(attempts=DemoSession.attempts + 1))
        if result.rowcount != 1:
            deny(429, "SESSION_BUDGET_EXHAUSTED", "This session's extraction limit has been reached.")
        increment_window(db, f"extract:{workspace}:{int(now // 60)}", settings.extraction_requests_per_minute)
        db.execute(delete(ExtractionLease).where(ExtractionLease.expires_at <= now))
        active = db.scalar(select(func.count()).select_from(ExtractionLease)) or 0
        if active >= settings.max_concurrent_extractions:
            deny(429, "EXTRACTION_BUSY", "The demo is busy. Please try again later.")
        db.add(ExtractionLease(id=lease, expires_at=now + settings.gemini_timeout_seconds + 30))
        db.commit()
        return lease
    except Exception:
        db.rollback()
        raise


def release(db: Session, lease: str | None):
    if lease:
        db.execute(delete(ExtractionLease).where(ExtractionLease.id == lease))
        db.commit()
