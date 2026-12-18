"""Explicit offline browser-test server. Run only with the documented test command."""
import atexit
import hashlib
import json
import os
from pathlib import Path
import tempfile

from app.database import create_engine_for_url, create_session_factory, get_db, initialize_database
from app.main import app
from app.routers.invoices import get_extractor
from app.services import extraction
from app.services.normalization import normalize_extraction

fixtures = Path(__file__).resolve().parents[2] / "sample_invoices" / "phase6"
manifest = json.loads((fixtures / "ground_truth.json").read_text(encoding="utf-8"))
layout_dir = fixtures.parent / "phase9_layouts"
manifest += [json.loads(path.read_text(encoding="utf-8")) for path in sorted(layout_dir.glob("SYN-*.json"))]
extended_dir = fixtures.parent / "extended_verification"
manifest += [json.loads(path.read_text(encoding="utf-8")) for path in sorted(extended_dir.glob("SYN-*.json"))]
entries = {row["id"]: row for row in manifest}
def fixture_path(row):
    number = int(row["id"].split("-")[1])
    folder = fixtures if number <= 6 else layout_dir if number <= 9 else extended_dir
    return folder / row["filename"]


allowed = {hashlib.sha256(fixture_path(row).read_bytes()).hexdigest(): row for row in manifest}
clean = (fixtures / "SYN-001.pdf").read_bytes()
derived = clean.replace(b"SIM-001", b"SIM-009")
temporary = None if os.environ.get("INVOICEGUARD_BROWSER_DB_DIR") else tempfile.TemporaryDirectory(
    prefix=".browser-", dir=Path(__file__).resolve().parent)
database_dir = Path(os.environ["INVOICEGUARD_BROWSER_DB_DIR"]) if temporary is None else Path(temporary.name)
engine = create_engine_for_url(f"sqlite:///{database_dir / 'browser.sqlite3'}")
initialize_database(engine)
factory = create_session_factory(engine)


def cleanup():
    engine.dispose()
    if temporary is not None:
        temporary.cleanup()


atexit.register(cleanup)


def forbidden_client(*_args, **_kwargs):
    raise AssertionError("Live Gemini access is prohibited in browser tests")


extraction.genai.Client = forbidden_client


def db():
    with factory() as session:
        yield session


def mocked(data, name, mime):
    """Manually constructed synthetic output; never calls a provider."""
    metadata = extraction.validate_file(data, name, mime, 10)
    if name == "FAIL.pdf" and data == clean:
        return extraction.ExtractionResult(metadata, extraction._failure("provider_unavailable"),
                                           "mock", 1, 0, "provider_unavailable")
    row = allowed.get(hashlib.sha256(data).hexdigest())
    if data == derived:
        row = entries["SYN-001"]
    if row is None:
        return extraction.ExtractionResult(metadata, extraction._failure("unsupported_fixture"),
                                           "mock", 1, 0, "unsupported_fixture")
    expected = row["expected"]
    def field(value, key=None):
        status = row.get("field_statuses", {}).get(key, "not_present" if value is None else "extracted")
        return {"value": value, "status": status}
    wire = {k: field(v, k) for k, v in expected.items() if k != "line_items"}
    wire["line_items"] = {"status": "extracted" if expected["line_items"] else "not_present", "items": [
        {k: field(v) for k, v in item.items()} for item in expected["line_items"]]}
    if data == derived:
        wire["invoice_number"] = field("SIM-009")
    if name == "PARTIAL.pdf":
        wire["tax_amount"] = field("unreadable-number")
    return extraction.ExtractionResult(metadata, normalize_extraction(json.dumps(wire)), "mock", 1, 0)


app.dependency_overrides[get_db] = db
app.dependency_overrides[get_extractor] = lambda: mocked
