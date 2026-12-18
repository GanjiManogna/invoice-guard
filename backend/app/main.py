from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.routers.invoices import router
from app.routers.access import router as access_router
from app.upload_limits import UploadLimitMiddleware
from app.config import settings
from app.services.persistence import RecordNotFound
from app.services.workflow import WorkflowError

app = FastAPI(title="InvoiceGuard", debug=False)
app.add_middleware(UploadLimitMiddleware, max_bytes=settings.max_upload_size_mb * 1024 * 1024 + 65536)
if settings.allowed_origins:
    app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins,
                       allow_methods=["GET", "POST", "PUT"], allow_headers=["Content-Type", "Authorization"],
                       allow_credentials=False)
app.include_router(router)
app.include_router(access_router)


@app.middleware("http")
async def prevent_api_caching(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(StarletteHTTPException)
async def http_error(_request: Request, exc: StarletteHTTPException):
    error = exc.detail if isinstance(exc.detail, dict) else {"code": "HTTP_ERROR", "message": "Request could not be completed."}
    return JSONResponse(status_code=exc.status_code, content={"error": error}, headers=exc.headers)


@app.exception_handler(WorkflowError)
async def workflow_error(_request: Request, exc: WorkflowError):
    return JSONResponse(status_code=exc.status, content={"error": {
        "code": exc.code, "message": exc.message}, **exc.details})


@app.exception_handler(RecordNotFound)
async def missing_record(_request: Request, _exc: RecordNotFound):
    return JSONResponse(status_code=404, content={"error": {"code": "INVOICE_NOT_FOUND", "message": "Invoice not found."}})


@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, _exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"error": {"code": "INVALID_REQUEST", "message": "Request schema is invalid."}})


@app.exception_handler(SQLAlchemyError)
async def database_error(_request: Request, _exc: SQLAlchemyError):
    return JSONResponse(status_code=500, content={"error": {"code": "DATABASE_ERROR", "message": "Database operation failed."}})


@app.exception_handler(Exception)
async def unexpected_error(_request: Request, _exc: Exception):
    return JSONResponse(status_code=500, content={"error": {"code": "INTERNAL_ERROR", "message": "Request could not be completed."}})


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "Council Invoice Verifier API"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
