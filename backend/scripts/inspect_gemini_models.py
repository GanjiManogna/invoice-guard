"""Read-only model discovery. This script never calls generate_content."""

from importlib.metadata import version
from pathlib import Path
import re
import sys

import httpx
from google import genai
from google.genai import errors, types

try:
    import httpx2
except ImportError:
    httpx2 = None

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import settings


def safe_name(value):
    text = str(value or "")
    return text if re.fullmatch(r"[A-Za-z0-9_./-]{1,160}", text) else "(unavailable)"


def report_error(operation, exc):
    if isinstance(exc, errors.APIError):
        code = exc.code if isinstance(exc.code, int) else "unknown"
        category = {400: "invalid_request", 401: "authentication", 403: "permission_or_authentication",
                    404: "model_or_resource_not_found", 429: "quota_or_rate_limit"}.get(
                        code, "temporary_provider" if isinstance(code, int) and code >= 500 else "provider_error")
        print(f"{operation}: {category}; HTTP {code}")
    elif isinstance(exc, (httpx.TimeoutException,) + ((httpx2.TimeoutException,) if httpx2 else ())):
        print(f"{operation}: timeout")
    elif isinstance(exc, (httpx.NetworkError,) + ((httpx2.NetworkError,) if httpx2 else ())):
        print(f"{operation}: network_failure")
    else:
        print(f"{operation}: SDK_or_configuration_error ({type(exc).__name__})")


def describe(model):
    actions = [safe_name(action) for action in (model.supported_actions or [])]
    return f"{safe_name(model.name)}; actions={','.join(actions) or 'not_returned'}"


def main():
    print("SDK:", version("google-genai"))
    print("Configured model:", safe_name(settings.gemini_model))
    print("Credential configured:", bool(settings.gemini_api_key.strip()))
    print("Application timeout seconds:", settings.gemini_timeout_seconds)
    print("Diagnostic timeout milliseconds: 10000; SDK attempts: 1")
    if not settings.gemini_api_key.strip():
        return
    client = genai.Client(api_key=settings.gemini_api_key, http_options=types.HttpOptions(
        timeout=10000, retry_options=types.HttpRetryOptions(attempts=1)))
    try:
        try:
            model = client.models.get(model=settings.gemini_model)
            print("Configured model lookup:", describe(model))
        except Exception as exc:
            report_error("Configured model lookup", exc)
        try:
            count = 0
            for model in client.models.list(config=types.ListModelsConfig(page_size=100)):
                count += 1
                name = model.name or ""
                actions = model.supported_actions or []
                if "flash" in name.lower() and any(str(a).lower() == "generatecontent" for a in actions):
                    print("Flash candidate:", describe(model))
            print("Models listed:", count)
        except Exception as exc:
            report_error("Model listing", exc)
    finally:
        client.close()
    print("Generation attempts: 0")


if __name__ == "__main__":
    main()
