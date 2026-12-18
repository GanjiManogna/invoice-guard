"""Offline replay of the captured normalized SYN-007 response. No provider access."""
import json
import os
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import settings
from app.database import create_engine_for_url, create_session_factory, get_db, initialize_database
from app.main import app
from app.routers.invoices import get_extractor
from app.schemas import InvoiceData
from app.services import extraction
from app.services.normalization import ProcessingOutcome

out = Path(os.environ["PHASE10A_OUTPUT"]).resolve()
directory = Path(os.environ["PHASE10A_DB_DIR"]).resolve()
if not directory.is_dir():
    raise RuntimeError("Temporary database directory required")
engine = create_engine_for_url(f"sqlite:///{directory.as_posix()}/replay.sqlite3")
initialize_database(engine)
factory = create_session_factory(engine)
captured = json.loads((out / "result-SYN-007.json").read_text(encoding="utf-8"))
invoice = InvoiceData.model_validate(captured["extracted"], context={"allow_internal_status": True})
source = Path(__file__).resolve().parents[2] / "sample_invoices/phase9_layouts/SYN-007.pdf"


def forbidden(*args, **kwargs):
    raise AssertionError("Live generation is prohibited during replay")


extraction.genai.Client = forbidden


def db():
    with factory() as session:
        yield session


def replay(data, name, mime):
    if name != source.name or data != source.read_bytes():
        raise ValueError("Unexpected replay document")
    metadata = extraction.validate_file(data, name, mime, settings.max_upload_size_mb)
    return extraction.ExtractionResult(metadata, {"raw_response": None, "invoice_data": invoice,
        "issues": [], "outcome": ProcessingOutcome.SUCCESSFUL}, "captured-normalized-replay", 0, 0)


app.dependency_overrides[get_db] = db
app.dependency_overrides[get_extractor] = lambda: replay
with TestClient(app) as client:
    response = client.post("/api/invoices/extract", files={"file": (source.name, source.read_bytes(), "application/pdf")})
    response.raise_for_status()
    (out / "browser-replay-seed.json").write_text(json.dumps({"invoice_id": response.json()["id"]}), encoding="utf-8")
