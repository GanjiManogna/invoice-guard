"""Create fictional layout fixtures. Existing files are never overwritten."""
import hashlib
import json
from pathlib import Path

DEST = Path(__file__).resolve().parents[2] / "sample_invoices" / "phase9_layouts"


def pdf(pages):
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    page_ids = []
    for lines in pages:
        page_id = len(objects) + 1
        page_ids.append(page_id)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {page_id + 1} 0 R >>".encode())
        stream = bytearray()
        for x, y, size, text in lines:
            escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            stream.extend(f"BT /F1 {size} Tf {x} {y} Td ({escaped}) Tj ET\n".encode("ascii"))
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"endstream")
    objects[1] = f"<< /Type /Pages /Count {len(page_ids)} /Kids [{' '.join(f'{i} 0 R' for i in page_ids)}] >>".encode()
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    start = len(output)
    output.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode())
    return bytes(output)


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    fixtures = [
        ("007", "Harbour Paper Works", [("Archive box", 2, 15), ("Folder pack", 3, 8), ("Label roll", 1, 12)]),
        ("008", "Meadow Office Studio", [("Desk tray", 2, 25), ("Pen set", 2, 10)]),
        ("009", "Cedar Civic Materials", [("Binder", 2, 10), ("Divider", 3, 4), ("Tray", 1, 18),
          ("Folder", 4, 3), ("Label pack", 2, 5), ("Clip box", 2, 6)]),
    ]
    for number, vendor, items in fixtures:
        filename = f"SYN-{number}"
        subtotal = sum(q * price for _, q, price in items)
        tax = f"{subtotal * 20 / 100:.2f}"
        total = f"{subtotal * 120 / 100:.2f}"
        expected = dict(vendor_name=vendor, invoice_number=f"LAY-{number}", invoice_date="2026-12-01",
                        due_date="2026-12-31", currency="GBP", subtotal=str(subtotal), tax_amount=tax,
                        discount_amount="0", additional_charges="0", total_amount=total,
                        line_items=[dict(description=d, quantity=str(q), unit_price=str(p), amount=str(q*p))
                                    for d, q, p in items])
        truth = DEST / f"{filename}.json"
        document = DEST / f"{filename}.pdf"
        if truth.exists() or document.exists():
            raise FileExistsError(filename)
        with truth.open("x", encoding="utf-8") as file:
            json.dump({"id": filename, "filename": document.name, "expected": expected}, file, indent=2)
            file.write("\n")
        header = [(40, 750, 18, vendor), (370, 750, 12, f"Invoice: LAY-{number}"),
                  (370, 730, 11, "Date: 2026-12-01"), (370, 713, 11, "Due: 2026-12-31")]
        def rows(entries, y):
            result = [(40, y, 11, "Description"), (300, y, 11, "Qty"), (370, y, 11, "Unit GBP"), (475, y, 11, "Amount GBP")]
            for index, (desc, qty, price) in enumerate(entries, 1):
                yy = y - 24 * index
                result += [(40, yy, 12, desc), (300, yy, 12, str(qty)), (370, yy, 12, str(price)), (475, yy, 12, str(qty*price))]
            return result
        totals = [(360, 170, 12, f"Net amount GBP {subtotal}"), (360, 150, 12, f"VAT GBP {tax}"),
                  (360, 130, 12, "Discount GBP 0"), (360, 110, 12, "Additional charges GBP 0"),
                  (360, 85, 14, f"Total GBP {total}")]
        if number == "007":
            pages = [header + rows(items, 610) + totals]
        elif number == "008":
            pages = [[(40, 750, 20, f"Invoice total GBP {total}"), (40, 710, 12, "Invoice Ref: LAY-008"),
                      (40, 690, 12, "Due: 2026-12-31"), (40, 670, 12, "Issued: 2026-12-01"),
                      (40, 640, 12, f"Supplier: {vendor}")] + rows(items, 560) + totals[:-1]]
        else:
            pages = [header + rows(items[:3], 610) + [(40, 100, 11, "Continued on next page")],
                     [(40, 750, 16, "Invoice LAY-009 - continued")] + rows(items[3:], 700) + totals]
        with document.open("xb") as file:
            file.write(pdf(pages))
        print(f"{document.name} SHA-256 {hashlib.sha256(document.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
