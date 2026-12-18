"""Check fixture integrity without a provider or third-party PDF/image library."""
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib

ROOT = Path(__file__).resolve().parents[2] / "sample_invoices"


def check_pdf(data):
    assert data.startswith(b"%PDF-") and data.rstrip().endswith(b"%%EOF")
    start = int(re.search(rb"startxref\s+(\d+)", data).group(1))
    assert data[start:start + 4] == b"xref"
    entries = data[start:].splitlines()
    count = int(entries[1].split()[1])
    for index in range(1, count):
        offset = int(entries[index + 2].split()[0])
        assert data[offset:].startswith(f"{index} 0 obj".encode())


def check_png(data):
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    offset = 8
    kinds = []
    while offset < len(data):
        length = struct.unpack_from(">I", data, offset)[0]
        kind = data[offset + 4:offset + 8]
        chunk = data[offset + 8:offset + 8 + length]
        crc = struct.unpack_from(">I", data, offset + 8 + length)[0]
        assert zlib.crc32(kind + chunk) & 0xffffffff == crc
        kinds.append(kind)
        offset += 12 + length
    assert kinds[0] == b"IHDR" and b"IDAT" in kinds and kinds[-1] == b"IEND"


def main():
    original = json.loads((ROOT / "phase6/ground_truth.json").read_text(encoding="utf-8"))
    for row in original:
        digest = hashlib.sha256((ROOT / "phase6" / row["filename"]).read_bytes()).hexdigest()
        assert digest == row["sha256"], row["id"]
        print(row["id"], "original hash verified", digest)
    for number in range(7, 21):
        folder = ROOT / ("phase9_layouts" if number <= 9 else "extended_verification")
        row = json.loads((folder / f"SYN-{number:03}.json").read_text(encoding="utf-8"))
        data = (folder / row["filename"]).read_bytes()
        (check_png if row["filename"].endswith(".png") else check_pdf)(data)
        print(row["id"], "structure verified", hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
