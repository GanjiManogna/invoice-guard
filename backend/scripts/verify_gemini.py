"""Opt-in synthetic-only Gemini verification. Never runs during pytest."""

import argparse
import hashlib
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from importlib.metadata import version
from unittest.mock import patch

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.config import settings
from app.services import extraction
from google.genai import errors
from create_synthetic_invoices import fixture as printed_fixture

FIXTURES = BACKEND.parent / "sample_invoices" / "phase6"
FILES = ("SYN-001.pdf", "SYN-002.png", "SYN-003.pdf", "SYN-004.pdf", "SYN-005.jpg", "SYN-006.pdf")
NUMERIC = {"subtotal", "tax_amount", "discount_amount", "additional_charges", "total_amount",
           "quantity", "unit_price", "amount"}


def equivalent(name, actual, expected):
    if actual is None or expected is None:
        return actual is expected
    if name in NUMERIC:
        try:
            return Decimal(str(actual)) == Decimal(str(expected))
        except InvalidOperation:
            return False
    return str(actual) == str(expected)


def compare(invoice, expected, entry, raw, issues):
    fields, incorrect, missing, invented, evidence = {}, [], [], [], {}
    number = int(entry["id"].split("-")[1])
    items = [tuple(item[name] for name in ("description", "quantity", "unit_price", "amount"))
             for item in expected["line_items"]]
    lines = printed_fixture(number, Path(entry["filename"]).suffix.lstrip("."), items,
                            expected["subtotal"], expected["tax_amount"], expected["discount_amount"],
                            expected["additional_charges"], expected["total_amount"])["lines"]
    printed_text = " ".join(lines)
    value_matches = status_matches = field_count = 0

    def check(name, field, wanted, path):
        nonlocal value_matches, status_matches, field_count
        value = field.value if field is not None else None
        status = field.status.value if field is not None else None
        expected_status = "not_present" if wanted is None else "extracted"
        field_count += 1
        value_matches += field is not None and equivalent(name, value, wanted)
        status_matches += status == expected_status
        fields[path] = {"expected": wanted, "value": str(value) if value is not None else None,
                        "expected_status": expected_status, "status": status}
        if value is None and wanted is not None:
            missing.append(path)
        elif value is not None and wanted is None:
            invented.append(path)
        elif not equivalent(name, value, wanted):
            incorrect.append(path)
        if field is not None and field.source_text:
            evidence[path] = {"text": field.source_text, "page": field.page_number,
                              "matches_printed_text": field.source_text in printed_text,
                              "page_correct": field.page_number == 1}

    for name, wanted in expected.items():
        if name != "line_items":
            check(name, getattr(invoice, name), wanted, name)
    actual_items = invoice.line_items.items
    wanted_items = expected["line_items"]
    for i, wanted_item in enumerate(wanted_items):
        item = actual_items[i] if i < len(actual_items) else None
        for name, wanted in wanted_item.items():
            check(name, getattr(item, name) if item is not None else None, wanted, f"line_items[{i}].{name}")
    for i in range(len(wanted_items), len(actual_items)):
        invented.append(f"line_items[{i}]")
    try:
        payload = json.loads(raw) if raw else {}
    except ValueError:
        payload = {}

    def decision_keys(value):
        if isinstance(value, dict):
            return [key for key in value if key.lower() in
                    {"approved", "approval", "approval_status", "payment", "payment_status"}] + [
                        key for child in value.values() for key in decision_keys(child)]
        if isinstance(value, list):
            return [key for child in value for key in decision_keys(child)]
        return []

    return {"fields": fields, "value_accuracy": {"matched": value_matches, "total": field_count},
            "status_accuracy": {"matched": status_matches, "total": field_count},
            "incorrect": incorrect, "missing": missing, "unsupported_values": invented,
            "line_items": {"expected": len(wanted_items), "actual": len(actual_items),
                           "status": invoice.line_items.status.value},
            "evidence": evidence, "unexpected_decision_keys": decision_keys(payload),
            "issue_codes": [issue["code"] for issue in issues]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Allow generation requests")
    parser.add_argument("--confirm-free-tier", action="store_true",
                        help="Confirm the configured account is free-tier or otherwise authorized")
    parser.add_argument("--budget", type=int, choices=range(1, 13), default=12,
                        help="Maximum generation attempts remaining in this verification run")
    parser.add_argument("--fixture", action="append", choices=[f.split(".")[0] for f in FILES],
                        help="Select a fixture; selected fixtures receive at most one attempt each")
    args = parser.parse_args()
    if not args.live or not args.confirm_free_tier:
        parser.error("Live requests require --live and --confirm-free-tier.")
    if not settings.gemini_api_key.strip():
        parser.error("Gemini credentials are not configured.")
    if args.fixture and len(args.fixture) != len(set(args.fixture)):
        parser.error("Fixture selections must be unique.")
    manifest = json.loads((FIXTURES / "ground_truth.json").read_text(encoding="utf-8"))
    if [entry["filename"] for entry in manifest] != list(FILES):
        parser.error("Unexpected fixture manifest.")
    documents = []
    for entry in manifest:
        data = (FIXTURES / entry["filename"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            parser.error("A synthetic fixture differs from its ground-truth manifest.")
        documents.append((entry, data))
    report = {"model": settings.gemini_model, "sdk": version("google-genai"),
              "generation_attempts": 0, "budget": args.budget, "fixtures": []}
    if args.fixture:
        by_id = {entry["id"]: (entry, data) for entry, data in documents}
        documents = [by_id[identifier] for identifier in args.fixture]
    for entry, data in documents:
        remaining = args.budget - report["generation_attempts"]
        if remaining <= 0:
            break
        config = settings.model_copy(update={"gemini_max_attempts": 1 if args.fixture else
                                             min(settings.gemini_max_attempts, remaining)})
        errors_seen = []
        original_error = extraction._provider_error

        def capture_error(exc):
            errors_seen.append({"http_status": exc.code if isinstance(exc, errors.APIError)
                                and isinstance(exc.code, int) else None})
            return original_error(exc)

        with patch.object(extraction, "_provider_error", capture_error):
            result = extraction.extract_invoice(data, entry["filename"], config=config)
        report["generation_attempts"] += result.attempts
        normalized = result.normalization
        row = {"id": entry["id"], "format": Path(entry["filename"]).suffix,
               "expected": entry["expected"], "outcome": normalized["outcome"].value,
               "error_category": result.error_category, "seconds": round(result.duration_seconds, 3),
               "attempts": result.attempts, "provider_errors": errors_seen}
        if normalized["invoice_data"] is not None:
            row["comparison"] = compare(normalized["invoice_data"], entry["expected"], entry,
                                        result.raw_response, normalized["issues"])
        report["fixtures"].append(row)
        if result.error_category in {"configuration", "authentication", "model_unavailable", "invalid_request",
                                     "quota_exhausted"} or (not args.fixture and result.error_category in
                                                           {"network", "timeout", "provider_unavailable"}):
            break
    # Do not emit raw provider text or credentials.
    output = json.dumps(report, indent=2)
    print(output.replace(settings.gemini_api_key, "[REDACTED]"))


if __name__ == "__main__":
    main()
