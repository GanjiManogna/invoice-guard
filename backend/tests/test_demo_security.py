"""Production-mode security tests. No provider or development database is used."""
from concurrent.futures import ThreadPoolExecutor
import time

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import settings
from app.database import create_engine_for_url, create_session_factory, get_db, initialize_database
from app.main import app
from app.routers.invoices import get_extractor
from app.security import digest, reserve, release
from app.security_models import DemoSession, SecurityCounter, ExtractionLease
from app.services.extraction import ExtractionResult, validate_file
from app.services.normalization import normalize_extraction

CODE = "test-only-access-code"


@pytest.fixture
def secure(tmp_path, monkeypatch):
    engine = create_engine_for_url(f"sqlite:///{(tmp_path / 'security.sqlite3').as_posix()}")
    initialize_database(engine)
    factory = create_session_factory(engine)
    for name, value in {
        "invoiceguard_mode": "production", "demo_access_code": CODE,
        "extraction_budget": 5, "session_extraction_limit": 3,
        "login_attempts_per_minute": 100, "extraction_requests_per_minute": 10,
        "max_concurrent_extractions": 10,
    }.items():
        monkeypatch.setattr(settings, name, value)

    def db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = db
    with TestClient(app, base_url="https://testserver", raise_server_exceptions=False) as client:
        yield client, factory
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_extractor, None)
    engine.dispose()


def sign_in(client):
    response = client.post("/api/access/login", json={"code": CODE})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["token"]}


def test_login_invalid_expiry_tampering_logout_and_https(secure):
    client, factory = secure
    assert client.get("/health").status_code == 200
    assert client.post("/api/access/login", json={"code": "wrong"}).status_code == 401
    headers = sign_in(client)
    assert client.get("/api/invoices", headers=headers).status_code == 200
    assert client.get("/api/invoices", headers={"Authorization": headers["Authorization"] + "x"}).status_code == 401
    with factory() as db:
        row = db.get(DemoSession, digest(headers["Authorization"][7:]))
        row.expires_at = time.time() - 1
        db.commit()
    assert client.get("/api/invoices", headers=headers).status_code == 401
    fresh = sign_in(client)
    assert client.post("/api/access/logout", headers=fresh).status_code == 200
    assert client.get("/api/invoices", headers=fresh).status_code == 401
    assert client.post("http://testserver/api/access/login", json={"code": CODE}).status_code == 403


def test_missing_production_configuration_fails_closed(secure, monkeypatch):
    client, _ = secure
    monkeypatch.setattr(settings, "demo_access_code", "")
    assert client.post("/api/access/login", json={"code": CODE}).status_code == 503
    assert client.get("/api/invoices").status_code == 503
    assert client.get("/health").status_code == 200


def test_login_rate_limit_counts_invalid_attempts(secure, monkeypatch):
    client, _ = secure
    monkeypatch.setattr(settings, "login_attempts_per_minute", 2)
    assert client.post("/api/access/login", json={"code": "wrong"}).status_code == 401
    assert client.post("/api/access/login", json={"code": "wrong"}).status_code == 401
    assert client.post("/api/access/login", json={"code": CODE}).status_code == 429


@pytest.mark.parametrize("method,path,body", [
    ("get", "/api/invoices", None), ("get", "/api/invoices/id", None),
    ("post", "/api/invoices/extract", None), ("post", "/api/invoices/demo/valid", None),
    ("get", "/api/invoices/demo/valid/document", None),
    ("put", "/api/invoices/id/review", {"expected_version": 1, "reviewed_data": {}}),
    ("post", "/api/invoices/id/validate", {"expected_version": 1}),
    ("post", "/api/invoices/id/resolve-warning", {"expected_version": 1, "fingerprint": "x", "reason": "x"}),
    ("post", "/api/invoices/id/discard", {"expected_version": 1, "reason": "x"}),
    ("post", "/api/invoices/id/approve", {"expected_version": 1, "confirm_review": True}),
])
def test_all_invoice_routes_require_authentication(secure, method, path, body):
    client, _ = secure
    kwargs = {"json": body} if body is not None else {}
    if path.endswith("/extract"):
        kwargs = {"files": {"file": ("a.pdf", b"%PDF-test", "application/pdf")}}
    assert getattr(client, method)(path, **kwargs).status_code == 401


def test_workspace_isolation_including_mutations_and_duplicates(secure):
    client, _ = secure
    first, second = sign_in(client), sign_in(client)
    record = client.post("/api/invoices/demo/valid", headers=first).json()
    path = "/api/invoices/" + record["id"]
    assert client.get("/api/invoices", headers=second).json() == []
    assert client.get(path, headers=second).status_code == 404
    version = record["version"]
    operations = [
        ("put", "/review", {"expected_version": version, "reviewed_data": record["reviewed_data"]}),
        ("post", "/validate", {"expected_version": version}),
        ("post", "/resolve-warning", {"expected_version": version, "fingerprint": "a" * 64, "reason": "x"}),
        ("post", "/discard", {"expected_version": version, "reason": "x"}),
        ("post", "/approve", {"expected_version": version, "confirm_review": True}),
    ]
    for method, suffix, body in operations:
        assert getattr(client, method)(path + suffix, json=body, headers=second).status_code == 404
    other = client.post("/api/invoices/demo/valid", headers=second).json()
    assert not other["readiness"]["duplicates"]["findings"]
    duplicate = client.post("/api/invoices/demo/duplicate", headers=first).json()
    assert duplicate["readiness"]["duplicates"]["findings"]


def test_shared_session_budget_rate_and_restart(secure, monkeypatch):
    client, factory = secure
    headers = sign_in(client)
    with factory() as db:
        workspace = db.get(DemoSession, digest(headers["Authorization"][7:])).workspace_id
    monkeypatch.setattr(settings, "extraction_budget", 2)
    monkeypatch.setattr(settings, "session_extraction_limit", 1)
    with factory() as db:
        lease = reserve(db, workspace)
        release(db, lease)
    with factory() as db, pytest.raises(HTTPException) as error:
        reserve(db, workspace)
    assert error.value.detail["code"] == "SESSION_BUDGET_EXHAUSTED"
    other = sign_in(client)
    with factory() as db:
        other_workspace = db.get(DemoSession, digest(other["Authorization"][7:])).workspace_id
        release(db, reserve(db, other_workspace))
    with factory() as db:
        assert db.get(SecurityCounter, "extraction:total").value == 2
    restarted = create_engine_for_url(str(factory.kw["bind"].url))
    try:
        with create_session_factory(restarted)() as db, pytest.raises(HTTPException) as error:
            reserve(db, other_workspace)
        assert error.value.detail["code"] == "EXTRACTION_BUDGET_EXHAUSTED"
    finally:
        restarted.dispose()
    # New sessions use the same durable database counter.
    with factory() as db:
        assert db.get(SecurityCounter, "extraction:total").value == 2


def test_concurrent_reservations_cannot_overspend(secure, monkeypatch):
    client, factory = secure
    headers = sign_in(client)
    with factory() as db:
        workspace = db.get(DemoSession, digest(headers["Authorization"][7:])).workspace_id
    monkeypatch.setattr(settings, "extraction_budget", 3)
    monkeypatch.setattr(settings, "session_extraction_limit", 20)
    def attempt(_):
        with factory() as db:
            try:
                lease = reserve(db, workspace)
                release(db, lease)
                return True
            except HTTPException:
                return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(attempt, range(12))) == 3
    with factory() as db:
        assert db.get(SecurityCounter, "extraction:total").value == 3
        assert not list(db.scalars(select(ExtractionLease)))


def test_failed_provider_consumes_one_reservation(secure):
    client, factory = secure
    headers = sign_in(client)
    calls = []
    def failed(data, name, mime):
        calls.append(name)
        meta = validate_file(data, name, mime, 10)
        return ExtractionResult(meta, normalize_extraction("invalid"), "mock", 1, 0, "provider_unavailable")
    app.dependency_overrides[get_extractor] = lambda: failed
    response = client.post("/api/invoices/extract", headers=headers,
                           files={"file": ("a.pdf", b"%PDF-test", "application/pdf")})
    assert response.status_code == 503
    assert len(calls) == 1
    assert "mock" not in response.text
    with factory() as db:
        assert db.get(SecurityCounter, "extraction:total").value == 1
        assert not list(db.scalars(select(ExtractionLease)))


def test_upload_limits_and_invalid_signatures(secure):
    client, _ = secure
    headers = sign_in(client)
    assert client.post("/api/invoices/extract", headers={**headers, "Content-Length": str(11 * 1024 * 1024)},
                       content=b"x").status_code == 413
    response = client.post("/api/invoices/extract", headers=headers,
                           files={"file": ("bad.pdf", b"not a pdf", "application/pdf")})
    assert response.status_code == 415
    assert "not a pdf" not in response.text
    malformed = client.post("/api/invoices/extract", headers={**headers, "Content-Type": "multipart/form-data"},
                            content=b"invalid")
    assert malformed.status_code in (400, 422)
    chunks = iter([b"x" * (1024 * 1024)] * 11)
    oversized = client.post("/api/invoices/extract", headers={**headers, "Content-Type": "multipart/form-data; boundary=x"},
                            content=chunks)
    assert oversized.status_code == 413


def test_concurrency_and_rate_limits_roll_back_reservations(secure, monkeypatch):
    client, factory = secure
    headers = sign_in(client)
    with factory() as db:
        workspace = db.get(DemoSession, digest(headers["Authorization"][7:])).workspace_id
    monkeypatch.setattr(settings, "max_concurrent_extractions", 1)
    monkeypatch.setattr(settings, "extraction_requests_per_minute", 1)
    with factory() as db:
        lease = reserve(db, workspace)
    with factory() as db, pytest.raises(HTTPException):
        reserve(db, workspace)
    with factory() as db:
        release(db, lease)
    with factory() as db, pytest.raises(HTTPException) as error:
        reserve(db, workspace)
    assert error.value.detail["code"] == "RATE_LIMITED"
    with factory() as db:
        assert db.get(SecurityCounter, "extraction:total").value == 1


def test_zero_budget_never_calls_extractor(secure, monkeypatch):
    client, _ = secure
    monkeypatch.setattr(settings, "extraction_budget", 0)
    called = []
    app.dependency_overrides[get_extractor] = lambda: lambda *args: called.append(args)
    response = client.post("/api/invoices/extract", headers=sign_in(client),
                           files={"file": ("a.pdf", b"%PDF-test", "application/pdf")})
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "EXTRACTION_BUDGET_EXHAUSTED"
    assert not called


def test_prepared_examples_use_normal_workflow_and_no_budget(secure):
    client, factory = secure
    headers = sign_in(client)
    for key in ("valid", "financial-discrepancy", "missing-information"):
        response = client.post("/api/invoices/demo/" + key, headers=headers)
        assert response.status_code == 201
        record = response.json()
        assert record["status"] == "draft"
        assert client.get("/api/invoices/demo/" + key + "/document", headers=headers).content.startswith(b"%PDF")
        if key != "valid":
            assert not record["readiness"]["can_approve"]
    with factory() as db:
        assert db.get(SecurityCounter, "extraction:total") is None
