"""HTTP boundary for invoice workflows. Mutations commit only request-owned sessions."""

import hashlib
import json
from pathlib import Path, PureWindowsPath

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError
from starlette.concurrency import run_in_threadpool

from app import api_schemas as api
from app.config import settings
from app.security import increment_window, invoice_db, reserve, release
from app.services.normalization import normalize_extraction
from app.services import extraction, persistence, workflow
from app.services.workflow import WorkflowError

router = APIRouter(prefix="/api/invoices", tags=["invoices"])
DEMO_ROOT = Path(__file__).resolve().parents[1] / "demo_documents"


def demo_example(scenario: str):
    examples = json.loads(DEMO_ROOT.parent.joinpath("demo_examples.json").read_text(encoding="utf-8"))
    key = "valid" if scenario == "duplicate" else scenario
    if key not in examples:
        raise WorkflowError("UNKNOWN_DEMO", "This demonstration example is unavailable.", 404)
    return key, examples[key]


@router.get("/demo/{scenario}/document")
def prepared_document(scenario: str, _session: Session = Depends(invoice_db)):
    _, example = demo_example(scenario)
    return FileResponse(DEMO_ROOT / example["filename"], media_type="application/pdf")


@router.post("/demo/{scenario}", response_model=api.InvoiceDetail, status_code=201)
def prepared_demo(scenario: str, session: Session = Depends(invoice_db)):
    """Create a labelled synthetic draft through normal persistence and review."""
    import time
    key, example = demo_example(scenario)
    if settings.invoiceguard_mode == "production":
        try:
            increment_window(session, f"demo:{session.info['workspace_id']}:{int(time.time() // 60)}", 10)
            session.commit()
        except Exception:
            session.rollback()
            raise
    expected = example["expected"]
    field = lambda value: {"value": value, "status": "not_present" if value is None else "extracted"}
    wire = {k: field(v) for k, v in expected.items() if k != "line_items"}
    wire["line_items"] = {"status": "extracted", "items": [
        {k: field(v) for k, v in item.items()} for item in expected["line_items"]]}
    raw = json.dumps(wire, sort_keys=True)
    digest = hashlib.sha256((DEMO_ROOT / example["filename"]).read_bytes()).hexdigest()
    def save():
        record = persistence.create_invoice(session, file_name="Prepared-" + example["filename"],
            file_hash=digest, normalization_result=normalize_extraction(raw))
        return detail(session, record)
    return commit_request(session, save)


def get_extractor():
    if settings.invoiceguard_mode == "development":
        return extraction.extract_invoice
    def single_attempt(data, name, mime):
        return extraction.extract_invoice(data, name, mime, config=settings.model_copy(update={"gemini_max_attempts": 1}))
    return single_attempt


def detail(session, record):
    return api.InvoiceDetail(
        id=record.id, status=record.status, version=record.version,
        extraction_outcome=record.extraction_outcome,
        file=api.FileInfo(filename=record.file_name, sha256=record.file_hash,
                          size_bytes=record.file_size, mime_type=record.mime_type),
        original_extraction=record.original_extraction, reviewed_data=persistence.reconstruct_reviewed(record),
        extraction_issues=record.extraction_issues, warning_acknowledgements=record.warning_acknowledgements or [],
        readiness=workflow.readiness(session, record), created_at=record.created_at, updated_at=record.updated_at,
        reviewed_at=record.reviewed_at, approved_at=record.approved_at, discarded_at=record.discarded_at,
        discard_reason=record.discard_reason, retained_invoice_id=record.retained_invoice_id)


def commit_request(session, operation):
    """Only use with the request-scoped session supplied by get_db."""
    try:
        result = operation()
        session.commit()
        return result
    except StaleDataError:
        session.rollback()
        raise WorkflowError("STALE_INVOICE_VERSION", "The invoice has changed. Reload it before continuing.") from None
    except persistence.ApprovalConflict:
        session.rollback()
        raise WorkflowError("DUPLICATE_APPROVAL_CONFLICT", "An approved invoice already uses this identity or file.") from None
    except IntegrityError:
        session.rollback()
        raise WorkflowError("DATABASE_ERROR", "The invoice could not be saved.", 500) from None
    except OperationalError as exc:
        session.rollback()
        code = getattr(exc.orig, "sqlstate", None)
        if code in ("40001", "40P01") or "locked" in str(exc.orig).lower() or "busy" in str(exc.orig).lower():
            raise WorkflowError("DATABASE_TEMPORARILY_UNAVAILABLE", "Database is busy. Reload and retry.", 503) from None
        raise WorkflowError("DATABASE_ERROR", "The invoice could not be saved.", 500) from None
    except SQLAlchemyError:
        session.rollback()
        raise WorkflowError("DATABASE_ERROR", "The invoice could not be saved.", 500) from None
    except Exception:
        session.rollback()
        raise


@router.post("/extract", response_model=api.InvoiceDetail, status_code=201)
async def extract(file: UploadFile = File(...), session: Session = Depends(invoice_db), extractor=Depends(get_extractor)):
    name = file.filename or ""
    mime = file.content_type
    try:
        if not name.strip() or len(name) > 512 or PureWindowsPath(name).name != name or "/" in name:
            raise WorkflowError("INVALID_FILE", "A valid filename is required.", 400)
        limit = settings.max_upload_size_mb * 1024 * 1024
        data = bytearray()
        while chunk := await file.read(min(65536, limit + 1 - len(data))):
            data.extend(chunk)
            if len(data) > limit:
                raise WorkflowError("FILE_TOO_LARGE", "File exceeds the upload limit.", 413)
    finally:
        await file.close()
    original = bytes(data)
    try:
        metadata = extraction.validate_file(original, name, mime, settings.max_upload_size_mb)
    except extraction.FileValidationError as exc:
        if str(exc) == "empty_file":
            raise WorkflowError("INVALID_FILE", "The file is empty.", 400) from None
        raise WorkflowError("UNSUPPORTED_FILE_TYPE", "File type or signature is unsupported.", 415) from None
    lease = reserve(session, session.info["workspace_id"])
    try:
        result = await run_in_threadpool(extractor, original, name, mime)
    finally:
        release(session, lease)

    def save():
        record = persistence.create_invoice(session, file_name=name, file_hash=metadata.sha256,
            file_size=metadata.size_bytes, mime_type=metadata.mime_type, normalization_result=result.normalization)
        if result.normalization["outcome"].value == "failed":
            return record.id
        return detail(session, record)

    saved = commit_request(session, save)
    if result.normalization["outcome"].value == "failed":
        category = result.error_category
        status, code, retryable = {
            "timeout": (504, "EXTRACTION_TIMEOUT", True),
            "network": (503, "EXTRACTION_PROVIDER_UNAVAILABLE", True),
            "provider_unavailable": (503, "EXTRACTION_PROVIDER_UNAVAILABLE", True),
            "rate_limited": (503, "EXTRACTION_PROVIDER_UNAVAILABLE", True),
            "quota_exhausted": (503, "EXTRACTION_PROVIDER_UNAVAILABLE", False),
            "configuration": (500, "EXTRACTION_CONFIGURATION_ERROR", False),
            "authentication": (500, "EXTRACTION_CONFIGURATION_ERROR", False),
        }.get(category, (502, "EXTRACTION_FAILED", False))
        return JSONResponse(status_code=status, content={"error": {"code": code,
            "message": "Invoice extraction could not be completed.", "retryable": retryable},
            "invoice_id": saved, "status": "extraction_failed"})
    return saved


@router.get("", response_model=list[api.InvoiceSummary])
def history(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
            session: Session = Depends(invoice_db)):
    return [api.InvoiceSummary(id=r.id, filename=r.file_name, vendor_name=r.vendor_name,
            invoice_number=r.invoice_number, invoice_date=r.invoice_date, currency=r.currency,
            total_amount=r.total_amount, status=r.status, version=r.version,
            created_at=r.created_at, updated_at=r.updated_at)
            for r in persistence.list_invoices(session, limit=limit, offset=offset)]


@router.get("/{invoice_id}", response_model=api.InvoiceDetail)
def retrieve(invoice_id: str, session: Session = Depends(invoice_db)):
    with session.no_autoflush:
        return detail(session, persistence.get_invoice(session, invoice_id))


@router.put("/{invoice_id}/review", response_model=api.InvoiceDetail)
def review(invoice_id: str, body: api.ReviewRequest, session: Session = Depends(invoice_db)):
    return commit_request(session, lambda: detail(session, workflow.save_review(
        session, invoice_id, body.expected_version, body.reviewed_data)))


@router.post("/{invoice_id}/validate", response_model=workflow.Readiness)
def validate(invoice_id: str, body: api.VersionRequest, session: Session = Depends(invoice_db)):
    with session.no_autoflush:
        record = persistence.get_invoice(session, invoice_id)
        if record.version != body.expected_version:
            raise WorkflowError("STALE_INVOICE_VERSION", "The invoice has changed. Reload it before continuing.")
        return workflow.readiness(session, record)


@router.post("/{invoice_id}/resolve-warning", response_model=api.InvoiceDetail)
def resolve(invoice_id: str, body: api.WarningRequest, session: Session = Depends(invoice_db)):
    return commit_request(session, lambda: detail(session, workflow.acknowledge(
        session, invoice_id, body.expected_version, body.fingerprint, body.reason)))


@router.post("/{invoice_id}/discard", response_model=api.InvoiceDetail)
def discard(invoice_id: str, body: api.DiscardRequest, session: Session = Depends(invoice_db)):
    return commit_request(session, lambda: detail(session, workflow.discard(
        session, invoice_id, body.expected_version, body.reason, body.retained_invoice_id)))


@router.post("/{invoice_id}/approve", response_model=api.InvoiceDetail)
def approve(invoice_id: str, body: api.ApproveRequest, session: Session = Depends(invoice_db)):
    return commit_request(session, lambda: detail(session, workflow.approve(session, invoice_id, body.expected_version)))
