"""Budgeted live verification. Requires --execute. Never retries a generation."""
import argparse
from contextlib import ExitStack
from decimal import Decimal, InvalidOperation
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

import httpx

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "sample_invoices"
OUTPUT = ROOT / "docs" / "phase10a"
ORDER = (7, 8, 9, 10, 11, 13, 18, 20)
NUMERIC = {"subtotal", "tax_amount", "discount_amount", "additional_charges", "total_amount",
           "quantity", "unit_price", "amount"}
API = "http://127.0.0.1:18081"
WEB = "http://127.0.0.1:15174"


def load(number):
    folder = FIXTURES / ("phase9_layouts" if number <= 9 else "extended_verification")
    row = json.loads((folder / f"SYN-{number:03}.json").read_text(encoding="utf-8"))
    return row, (folder / row["filename"]).read_bytes()


def equal(key, actual, expected):
    if actual is None or expected is None:
        return actual is expected
    if key in NUMERIC:
        try:
            return Decimal(str(actual)) == Decimal(str(expected))
        except InvalidOperation:
            return False
    return str(actual) == str(expected)


def page_texts(data, row):
    if not data.startswith(b"%PDF-"):
        return [" ".join(row.get("printed_lines", []))]
    objects = {int(n): body for n, body in re.findall(rb"(\d+) 0 obj\s*(.*?)endobj", data, re.S)}
    pages = []
    for body in objects.values():
        if not re.search(rb"/Type\s*/Page\b", body):
            continue
        match = re.search(rb"/Contents\s+(\d+) 0 R", body)
        if not match:
            pages.append("")
            continue
        stream = objects[int(match.group(1))]
        parts = re.findall(rb"\(((?:\\.|[^\\)])*)\)\s*Tj", stream)
        pages.append(" ".join(re.sub(rb"\\([()\\])", rb"\1", p).decode("ascii", "replace") for p in parts))
    return pages


def compare(row, data, extracted):
    if not extracted:
        return {"status": "no_normalized_extraction"}
    pages = page_texts(data, row)
    fields, evidence, problems = {}, {}, []
    def check(key, actual, expected, path, expected_status=None):
        actual = actual or {}
        value, status = actual.get("value"), actual.get("status")
        wanted_status = expected_status or ("not_present" if expected is None else "extracted")
        matches = equal(key, value, expected)
        fields[path] = {"expected": expected, "actual": value, "expected_status": wanted_status,
                        "actual_status": status, "value_matches": matches, "status_matches": status == wanted_status}
        if not matches or status != wanted_status:
            problems.append(path)
        source, page = actual.get("source_text"), actual.get("page_number")
        if source:
            normalized = " ".join(source.split())
            texts = [" ".join(p.split()) for p in pages]
            evidence[path] = {"text": source, "page": page,
                              "text_match": any(normalized in p for p in texts),
                              "page_match": normalized in texts[page - 1] if isinstance(page, int) and 1 <= page <= len(texts) else None,
                              "image_check": "underlying print only; visual readability not established" if not data.startswith(b"%PDF-") else None}
    expected = row["expected"]
    for key, value in expected.items():
        if key != "line_items":
            check(key, extracted.get(key), value, key, row.get("field_statuses", {}).get(key))
    actual_items = (extracted.get("line_items") or {}).get("items", [])
    for index, item in enumerate(expected["line_items"]):
        actual = actual_items[index] if index < len(actual_items) else {}
        for key, value in item.items():
            check(key, actual.get(key), value, f"line_items[{index}].{key}")
    return {"fields": fields, "mismatches": problems, "source_evidence": evidence,
            "line_items_expected": len(expected["line_items"]), "line_items_actual": len(actual_items),
            "extra_line_items": max(0, len(actual_items) - len(expected["line_items"]))}


def review(client, record, row, comparison):
    # Only confirm fields whose extracted values and statuses match independent ground truth.
    # Quotations are never attested as invoices.
    if row["id"] == "SYN-018":
        return {"review": "withheld_document_is_quotation", "readiness": record["readiness"]}
    reviewed = record["reviewed_data"]
    if not reviewed or "fields" not in comparison:
        return {"review": "unavailable", "readiness": record.get("readiness")}
    for path, field in comparison["fields"].items():
        if not field["value_matches"] or not field["status_matches"] or field["actual_status"] != "extracted":
            continue
        if path.startswith("line_items["):
            match = re.fullmatch(r"line_items\[(\d+)\]\.(\w+)", path)
            target = reviewed["line_items"]["items"][int(match.group(1))][match.group(2)]
        else:
            target = reviewed[path]
        target["review"] = {"status": "confirmed", "reason": None}
    response = client.put(f"/api/invoices/{record['id']}/review",
                          json={"expected_version": record["version"], "reviewed_data": reviewed})
    if response.status_code != 200:
        return {"review": "save_failed", "http_status": response.status_code}
    saved = response.json()
    validation = client.post(f"/api/invoices/{record['id']}/validate", json={"expected_version": saved["version"]})
    return {"review": "matching_fields_confirmed", "validation_http_status": validation.status_code,
            "readiness": validation.json() if validation.status_code == 200 else None}


def wait_ready(url, process):
    with httpx.Client(trust_env=False, timeout=2) as client:
        for _ in range(150):
            if process.poll() is not None:
                raise RuntimeError("Verification server exited")
            try:
                if client.get(url).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(.2)
    raise RuntimeError("Verification server did not start")


def close_process(process):
    if process.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, check=False)
        else:
            process.terminate()
        process.wait(timeout=15)
        if os.name == "nt":
            time.sleep(.75)


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare-only", action="store_true")
    mode.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    # Import configuration without displaying credentials.
    from app.config import settings
    if not settings.gemini_api_key.strip():
        raise SystemExit("Credential is not configured; no requests made.")
    for port in (18081, 15174):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))
    for number in ORDER:
        load(number)
    with ExitStack() as stack:
        temp = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="invoiceguard-phase10a-",
                                                                    ignore_cleanup_errors=True)))
        if args.execute:
            OUTPUT.mkdir(exist_ok=False)  # Never resume or repeat a prior budget automatically.
            output = OUTPUT
        else:
            output = temp / "preflight"
            output.mkdir()
        env = {**os.environ, "PHASE10A_OUTPUT": str(output), "PHASE10A_DB_DIR": str(temp),
               "PHASE10A_ENABLED": "1" if args.execute else "0",
               "INVOICEGUARD_API_PROXY": API}
        quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "scripts.phase10a_server:app",
                                   "--host", "127.0.0.1", "--port", "18081", "--no-access-log",
                                   "--log-level", "critical"], cwd=ROOT / "backend", env=env, **quiet)
        stack.callback(close_process, server)
        wait_ready(API + "/health", server)
        node = shutil.which("node")
        if not node:
            raise RuntimeError("Node is required")
        vite = subprocess.Popen([node, "node_modules/vite/bin/vite.js", "--port", "15174"],
                                cwd=ROOT / "frontend", env=env, **quiet)
        stack.callback(close_process, vite)
        wait_ready(WEB, vite)
        if args.prepare_only:
            print("Preflight passed. Isolated history and servers ready. No generation enabled.")
            return
        browser = subprocess.run([node, "scripts/phase10a-live-browser.mjs"], cwd=ROOT / "frontend",
                                 env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=360)
        ledger = output / "attempts.jsonl"
        if not ledger.exists():
            print("Browser did not initiate a generation. Stopped without retry.")
            return
        reports = []
        with httpx.Client(base_url=API, trust_env=False, timeout=300) as client:
            for index, number in enumerate(ORDER):
                identifier = f"SYN-{number:03}"
                row, data = load(number)
                if index == 0:
                    br_path = output / "browser-report.json"
                    br = json.loads(br_path.read_text(encoding="utf-8")) if br_path.exists() else {}
                    invoice_id = br.get("invoice_id")
                    http_status = br.get("upload_http_status")
                else:
                    if (output / "stop.txt").exists():
                        break
                    response = client.post("/api/invoices/extract",
                        files={"file": (row["filename"], data, "application/pdf" if row["filename"].endswith(".pdf") else "image/png")})
                    http_status = response.status_code
                    body = response.json()
                    invoice_id = body.get("id") or body.get("invoice_id")
                result_path = output / f"result-{identifier}.json"
                if not result_path.exists():
                    break
                result = json.loads(result_path.read_text(encoding="utf-8"))
                comparison = compare(row, data, result["extracted"])
                record = client.get(f"/api/invoices/{invoice_id}").json() if invoice_id else None
                if number == 7:
                    workflow = {"review": "frontend", "readiness": record.get("readiness") if record else None}
                elif record and http_status == 201:
                    workflow = review(client, record, row, comparison)
                else:
                    workflow = {"review": "unavailable"}
                reports.append({"fixture": identifier, "format": Path(row["filename"]).suffix,
                    "upload_http_status": http_status, "sha256": hashlib.sha256(data).hexdigest(),
                    "provider": {k: result[k] for k in ("model", "attempts", "http_statuses", "duration_seconds",
                                                       "outcome", "error_category", "provider_error_categories")},
                    "comparison": comparison, "workflow": workflow})
                (output / "comparison.json").write_text(json.dumps(reports, indent=2), encoding="utf-8")
                if (output / "stop.txt").exists():
                    break
        print(f"Completed {len(reports)} fixture reports. Browser exit code {browser.returncode}. See docs/phase10a.")


if __name__ == "__main__":
    main()
