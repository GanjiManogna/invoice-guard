"""Generate a field audit from saved Phase 10A evidence. Makes no network calls."""
import json
from pathlib import Path

from scripts.phase10a_live import OUTPUT, equal, load, page_texts


def cell(value):
    if value is None:
        return "null"
    return str(value).replace("|", "\\|").replace("\n", " ")


def main():
    reports = json.loads((OUTPUT / "comparison.json").read_text(encoding="utf-8"))
    lines = ["# Phase 10A field audit", "", "Generated from saved evidence without provider calls.",
             "Source checks are literal text matches against the synthetic PDF text or underlying image print.",
             "They cannot establish visual readability or prove the field interpretation is correct.", ""]
    for report in reports:
        number = int(report["fixture"].split("-")[1])
        row, data = load(number)
        result = json.loads((OUTPUT / f"result-{report['fixture']}.json").read_text(encoding="utf-8"))
        extracted = result["extracted"]
        lines += [f"## {report['fixture']}", "",
                  f"Provider HTTP {result['http_statuses'] or 'unavailable'}, {result['duration_seconds']} seconds.",
                  ""]
        if not extracted:
            lines += [f"No normalized extraction. Category: {result['error_category']}.", ""]
            continue
        pages = [" ".join(text.split()) for text in page_texts(data, row)]
        expected = row["expected"]
        lines += ["| Field | Expected | Actual | Status expected / actual | Value and status match | Source excerpt | Source check |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]

        def add(path, key, wanted, actual, status=None):
            actual = actual or {}
            value = actual.get("value")
            expected_status = status or ("not_present" if wanted is None else "extracted")
            actual_status = actual.get("status")
            source, page = actual.get("source_text"), actual.get("page_number")
            excerpt = source or "—"
            if not source:
                evidence = "not supplied"
            else:
                text = " ".join(source.split())
                match = any(text in p for p in pages)
                page_match = isinstance(page, int) and 1 <= page <= len(pages) and text in pages[page - 1]
                evidence = f"text {'match' if match else 'no match'}, page {page or 'unspecified'}, page match {page_match}"
                if number == 20 and path in ("invoice_number", "total_amount"):
                    evidence += "; blurred region, readability unverified"
            match = equal(key, value, wanted) and actual_status == expected_status
            lines.append(f"| {cell(path)} | {cell(wanted)} | {cell(value)} | {cell(expected_status)} / {cell(actual_status)} | "
                         f"{match} | {cell(excerpt)} | {cell(evidence)} |")

        for key, value in expected.items():
            if key != "line_items":
                add(key, key, value, extracted.get(key), row.get("field_statuses", {}).get(key))
        actual_items = (extracted.get("line_items") or {}).get("items", [])
        wanted_items = expected["line_items"]
        for index in range(max(len(actual_items), len(wanted_items))):
            wanted = wanted_items[index] if index < len(wanted_items) else {}
            actual = actual_items[index] if index < len(actual_items) else {}
            for key in ("description", "quantity", "unit_price", "amount"):
                add(f"line_items[{index}].{key}", key, wanted.get(key), actual.get(key))
        lines += ["", f"Line items expected {len(wanted_items)}, actual {len(actual_items)}. "
                  f"Collection status {extracted['line_items']['status']}.", ""]
    (OUTPUT / "FIELD_AUDIT.md").write_text("\n".join(lines), encoding="utf-8")
    print("Field audit written without provider calls.")


if __name__ == "__main__":
    main()
