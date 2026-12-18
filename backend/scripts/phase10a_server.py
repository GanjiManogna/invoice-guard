"""Temporary, isolated Phase 10A verification server. Never run as the application server."""
import hashlib
import json
import os
from pathlib import Path
from threading import Lock
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
import httpx
from google import genai
from google.genai import errors, types

from app.config import settings
from app.database import create_engine_for_url, create_session_factory, get_db, initialize_database
from app.main import app
from app.routers.invoices import get_extractor
from app.services import extraction
from app.services.normalization import normalize_extraction
from scripts.phase10a_budget import count_failures, should_stop

ROOT = Path(__file__).resolve().parents[2] / "sample_invoices"
ORDER = (7, 8, 9, 10, 11, 13, 18, 20)
OUT = Path(os.environ["PHASE10A_OUTPUT"]).resolve()
DB_DIR = Path(os.environ["PHASE10A_DB_DIR"]).resolve()
if not DB_DIR.is_dir() or not OUT.is_dir():
    raise RuntimeError("Isolated verification directories are required")
engine = create_engine_for_url(f"sqlite:///{DB_DIR.as_posix()}/phase10a.sqlite3")
initialize_database(engine)
factory = create_session_factory(engine)
lock = Lock()
ledger = OUT / "attempts.jsonl"
stop = OUT / "stop.txt"


def db():
    with factory() as session:
        yield session


def safe(value):
    if isinstance(value, str):
        return value.replace(settings.gemini_api_key, "[REDACTED]") if settings.gemini_api_key else value
    if isinstance(value, list):
        return [safe(v) for v in value]
    if isinstance(value, dict):
        return {safe(k): safe(v) for k, v in value.items()}
    return value


def document(number):
    folder = "phase9_layouts" if number <= 9 else "extended_verification"
    directory = ROOT / folder
    row = json.loads((directory / f"SYN-{number:03}.json").read_text(encoding="utf-8"))
    return row, (directory / row["filename"]).read_bytes()


def historical_record():
    # Only this historical record is synthetic and mocked. It consumes no generation.
    directory = ROOT / "phase6"
    row = json.loads((directory / "ground_truth.json").read_text(encoding="utf-8"))[0]
    expected = row["expected"]
    field = lambda v: {"value": v, "status": "not_present" if v is None else "extracted"}
    wire = {k: field(v) for k, v in expected.items() if k != "line_items"}
    wire["line_items"] = {"status": "extracted", "items": [
        {k: field(v) for k, v in item.items()} for item in expected["line_items"]]}

    def mock(data, name, mime):
        meta = extraction.validate_file(data, name, mime, settings.max_upload_size_mb)
        return extraction.ExtractionResult(meta, normalize_extraction(json.dumps(wire)), "historical-mock", 0, 0)

    app.dependency_overrides[get_extractor] = lambda: mock
    try:
        with TestClient(app) as client:
            response = client.post("/api/invoices/extract", files={
                "file": (row["filename"], (directory / row["filename"]).read_bytes(), "application/pdf")})
            response.raise_for_status()
            record = response.json()
            reviewed = record["reviewed_data"]

            def confirm(value):
                if isinstance(value, dict):
                    if "review" in value and "value" in value:
                        if value["value"] is not None:
                            value["review"] = {"status": "confirmed", "reason": None}
                    else:
                        for child in value.values():
                            confirm(child)
                elif isinstance(value, list):
                    for child in value:
                        confirm(child)
            confirm(reviewed)
            response = client.put(f"/api/invoices/{record['id']}/review",
                                  json={"expected_version": record["version"], "reviewed_data": reviewed})
            response.raise_for_status()
            record = response.json()
            response = client.post(f"/api/invoices/{record['id']}/approve",
                                   json={"expected_version": record["version"], "confirm_review": True})
            response.raise_for_status()
            assert response.json()["status"] == "approved"
    finally:
        app.dependency_overrides.pop(get_extractor, None)


def live_extract(data, name, mime):
    with lock:
        if os.environ.get("PHASE10A_ENABLED") != "1" or stop.exists():
            raise HTTPException(409, "Live verification is stopped")
        attempts = [json.loads(line) for line in ledger.read_text().splitlines()] if ledger.exists() else []
        if len(attempts) >= len(ORDER):
            raise HTTPException(409, "Generation budget exhausted")
        number = ORDER[len(attempts)]
        row, expected_bytes = document(number)
        if name != row["filename"] or hashlib.sha256(data).digest() != hashlib.sha256(expected_bytes).digest():
            raise HTTPException(409, "Unexpected fixture or order")
        # Commit the budget reservation before invoking the provider.
        with ledger.open("a", encoding="utf-8") as file:
            file.write(json.dumps({"attempt": len(attempts) + 1, "fixture": row["id"]}) + "\n")
            file.flush()
            os.fsync(file.fileno())
        statuses, errors_seen = [], []

        def response_hook(response):
            statuses.append(response.status_code)

        def client_factory(config):
            return genai.Client(api_key=config.gemini_api_key, http_options=types.HttpOptions(
                timeout=config.gemini_timeout_seconds * 1000,
                retry_options=types.HttpRetryOptions(attempts=1),
                client_args={"event_hooks": {"response": [response_hook]}}))

        original_error = extraction._provider_error

        def capture(exc):
            if isinstance(exc, errors.APIError) and isinstance(exc.code, int):
                statuses.append(exc.code)
            category = original_error(exc)
            errors_seen.append(category[0])
            return category

        try:
            config = settings.model_copy(update={"gemini_max_attempts": 1})
            with patch.object(extraction, "_provider_error", capture):
                result = extraction.extract_invoice(data, name, mime, config=config, client_factory=client_factory)
            invoice = result.normalization["invoice_data"]
            structured_failure = None
            if invoice is None and result.raw_response:
                try:
                    candidate = json.loads(result.raw_response)
                    if isinstance(candidate, dict):
                        structured_failure = candidate
                except (ValueError, TypeError):
                    pass
            report = {"fixture": row["id"], "model": config.gemini_model, "attempts": result.attempts,
                      "http_statuses": list(dict.fromkeys(statuses)), "duration_seconds": round(result.duration_seconds, 3),
                      "outcome": result.normalization["outcome"].value, "error_category": result.error_category,
                      "provider_error_categories": errors_seen,
                      "extracted": invoice.model_dump(mode="json") if invoice is not None else None,
                      "structured_failure": structured_failure,
                      "normalization_issue_codes": [i["code"] for i in result.normalization["issues"]]}
            previous_categories = []
            for previous_number in ORDER[:len(attempts)]:
                old = OUT / f"result-SYN-{previous_number:03}.json"
                if old.exists():
                    previous_categories.append(json.loads(old.read_text(encoding="utf-8"))["error_category"])
            previous_failures = count_failures(previous_categories)
            category = result.error_category
            if should_stop(category, previous_failures):
                stop.write_text(category, encoding="utf-8")
            (OUT / f"result-{row['id']}.json").write_text(json.dumps(safe(report), indent=2), encoding="utf-8")
            return result
        except Exception:
            stop.write_text("verification_exception", encoding="utf-8")
            raise


app.dependency_overrides[get_db] = db
historical_record()
app.dependency_overrides[get_extractor] = lambda: live_extract
