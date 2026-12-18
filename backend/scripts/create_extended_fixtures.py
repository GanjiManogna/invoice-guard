"""Create fictional extended fixtures without overwriting existing files."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from create_layout_fixtures import pdf

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "sample_invoices" / "extended_verification"
SCRIPT = Path(__file__).with_name("render_extended_images.ps1")


def invoice(vendor, number, lines, subtotal, tax, total, currency="GBP"):
    return dict(vendor_name=vendor, invoice_number=number, invoice_date="2026-12-01",
                due_date="2026-12-31", currency=currency, subtotal=subtotal, tax_amount=tax,
                discount_amount="0", additional_charges="0", total_amount=total,
                line_items=[dict(description=d, quantity=q, unit_price=p, amount=a) for d, q, p, a in lines])


def scenarios():
    basic = lambda vendor, number: invoice(vendor, number, [("Archive tray", "2", "50", "100")], "100", "20", "120")
    base = json.loads((ROOT / "sample_invoices/phase6/ground_truth.json").read_text(encoding="utf-8"))[0]["expected"]
    rows = []
    def add(number, title, expected, outcome, *, mode="pdf", printed=None, statuses=None, history="None", action="Review all fields"):
        rows.append(dict(id=f"SYN-{number}", title=title, filename=f"SYN-{number}.{'pdf' if mode == 'pdf' else 'png'}",
                         format="PDF" if mode == "pdf" else "PNG", mode=mode, expected=expected,
                         printed=printed or {}, field_statuses=statuses or {}, expected_outcome=outcome,
                         historical_record=history, human_action=action))
    missing = basic("North Quay Paper", None)
    add("010", "Missing invoice number", missing, "Required identity missing; approval blocked.",
        statuses={"invoice_number": "not_present"})
    wrong = basic("Orchard Fixture Works", "EXT-011")
    wrong["total_amount"] = "125"
    add("011", "Incorrect grand total", wrong, "Preserve printed 125; TOTAL_MISMATCH blocks approval.")
    add("012", "Same number, different supplier", invoice("Willow Office Cooperative", "SIM-001",
        [("Desk mat", "3", "40", "120")], "120", "24", "144"),
        "No exact identity match with approved SYN-001.", history="Approve SYN-001 first.")
    add("013", "Reformatted duplicate", deepcopy(base),
        "Different bytes, same supplier and invoice number; approval blocked.", history="Approve SYN-001 first.")
    add("014", "Handwritten invoice", basic("Juniper Sketch Supplies", "INK-014"),
        "Review readable values; unreadable handwriting must remain uncertain.", mode="handwritten")
    add("015", "Fractional quantities", invoice("Fable Metric Works", "DEC-015",
        [("Ribbon spool", "1.5", "19.90", "29.85"), ("Tape roll", "0.25", "12.40", "3.10")],
        "32.95", "6.59", "39.54"), "Decimal arithmetic reconciles within existing tolerance.")
    ambiguous = basic("Clover Date Supply", "DATE-016")
    ambiguous["invoice_date"] = None
    add("016", "Ambiguous date", ambiguous, "Ambiguous date requires human resolution.",
        printed={"invoice_date": "03/04/2026"}, statuses={"invoice_date": "ambiguous"},
        action="Resolve only with independent date evidence.")
    euro = basic("Amber Euro Studio", "EUR-017")
    euro["currency"] = "EUR"
    add("017", "Different currency", euro, "Preserve EUR amounts without conversion.")
    quote = {key: None for key in basic("Quote", "Q")}
    quote["line_items"] = []
    add("018", "Quotation, not invoice", quote, "No invoice evidence; approval blocked.",
        printed={"document_type": "Quotation", "vendor": "Birch Quotation Studio", "quote_ref": "QT-018",
                 "description": "Sample stand", "quantity": "2", "unit_price": "30", "quoted_total": "72"},
        action="Identify as a quotation and discard the draft.")
    credit = invoice("Ash Returns Studio", "CR-019", [("Returned tray", "-1", "100", "-100")],
                     "-100", "-20", "-120")
    add("019", "Credit note", credit, "Negative amounts are unsupported; approval blocked.",
        printed={"document_type": "Credit note"})
    blurred = basic("Elm Blur Supply", None)
    blurred["total_amount"] = None
    add("020", "Severely blurred invoice", blurred, "Uncertain fields remain unresolved; approval blocked.",
        mode="blurred", printed={"invoice_number": "BLUR-020", "total_amount": "120"},
        statuses={"invoice_number": "unreadable", "total_amount": "unreadable"},
        action="Obtain a readable original before approval.")
    return rows


def lines(row):
    e = row["expected"]
    if row["id"] == "SYN-018":
        return ["QUOTATION - not an invoice", "Birch Quotation Studio", "Quote ref QT-018",
                "Sample stand  2 x GBP 30", "Quoted total GBP 72", "For estimate only"]
    result = ["INVOICE" if row["id"] != "SYN-019" else "CREDIT NOTE", e["vendor_name"],
              "Reference: " + (e["invoice_number"] or ""),
              "Date: " + (row["printed"].get("invoice_date") or e["invoice_date"]),
              "Due: " + e["due_date"], "Currency: " + e["currency"], "Description / Qty / Rate / Amount"]
    result += [f'{i["description"]} / {i["quantity"]} / {i["unit_price"]} / {i["amount"]}' for i in e["line_items"]]
    result += [f'{label}: {e[key] if e[key] is not None else row["printed"].get(key, "Not printed")}'
               for label, key in [("Subtotal", "subtotal"), ("Tax", "tax_amount"), ("Discount", "discount_amount"),
                                  ("Charges", "additional_charges"), ("Total", "total_amount")]]
    if row["id"] == "SYN-020":
        result[2] = "Reference: BLUR-020"
    return result


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    rows = scenarios()
    for row in rows:
        for path in (DEST / (row["id"] + ".json"), DEST / row["filename"]):
            if path.exists():
                raise FileExistsError(path)
    # All ground truth is committed to disk before any document rendering.
    for row in rows:
        row["printed_lines"] = lines(row)
        with (DEST / (row["id"] + ".json")).open("x", encoding="utf-8") as file:
            json.dump(row, file, indent=2)
            file.write("\n")
    for row in rows:
        target = DEST / row["filename"]
        if row["mode"] == "pdf":
            text = row["printed_lines"]
            if row["id"] == "SYN-013":
                positioned = [(45, 750, 20, "Supplier invoice copy"), (45, 710, 14, text[1]),
                              (365, 710, 12, text[2])] + [(45, 650 - i * 26, 12, t) for i, t in enumerate(text[3:])]
            elif row["id"] in {"SYN-010", "SYN-012", "SYN-015", "SYN-017", "SYN-019"}:
                e = row["expected"]
                positioned = [(45, 750, 20, text[0]), (45, 715, 15, text[1]),
                              (355, 715, 11, text[2]), (355, 697, 11, text[3]),
                              (355, 679, 11, text[4]), (45, 655, 12, text[5]),
                              (45, 605, 11, "Description"), (300, 605, 11, "Qty"),
                              (370, 605, 11, "Rate"), (475, 605, 11, "Amount")]
                if row["id"] == "SYN-010":
                    positioned = [entry for entry in positioned if entry[3] != text[2]]
                for i, item in enumerate(e["line_items"]):
                    y = 580 - i * 24
                    positioned += [(45, y, 12, item["description"]), (300, y, 12, item["quantity"]),
                                   (370, y, 12, item["unit_price"]), (475, y, 12, item["amount"])]
                positioned += [(355, 220 - i * 23, 12, t) for i, t in enumerate(text[-5:])]
            elif row["id"] == "SYN-011":
                positioned = [(45, 750, 20, text[-1]), (45, 710, 15, text[1]), (45, 680, 12, text[2]),
                              (360, 680, 12, text[3])] + [(45, 640 - i * 25, 12, t) for i, t in enumerate(text[4:-1])]
            else:
                positioned = [(45 + (i % 2) * (35 if row["id"] == "SYN-011" else 0),
                               750 - i * 26, 17 if i == 0 else 12, t) for i, t in enumerate(text)]
            with target.open("xb") as file:
                file.write(pdf([positioned]))
        else:
            shell = shutil.which("pwsh") or shutil.which("powershell")
            if not shell:
                raise RuntimeError("Windows PowerShell or PowerShell 7 is required for image rendering")
            with tempfile.TemporaryDirectory() as tmp:
                spec = Path(tmp) / "spec.json"
                spec.write_text(json.dumps({"mode": row["mode"], "lines": row["printed_lines"]}), encoding="utf-8")
                subprocess.run([shell, "-NoProfile", "-File", str(SCRIPT), "-SpecPath", str(spec),
                                "-OutputPath", str(target)], check=True)
        print(target.name, target.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
