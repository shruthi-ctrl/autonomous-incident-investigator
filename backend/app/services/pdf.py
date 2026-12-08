"""Dependency-free PDF export (plain text, Helvetica/Courier, wrapped and paginated). Adequate for incident reports;
not a layout engine. Characters outside Latin-1 are replaced."""
from __future__ import annotations
import re
import textwrap

PAGE_W, PAGE_H, MARGIN, LEAD = 595, 842, 50, 13
LINES_PER_PAGE = (PAGE_H - 2 * MARGIN) // LEAD
WRAP = 92


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _lines(md: str) -> list[tuple[str, bool]]:
    """(text, is_code). Strips light markdown so the PDF reads cleanly."""
    out: list[tuple[str, bool]] = []
    in_code = False
    for raw in md.splitlines():
        if raw.strip().startswith("```"):
            in_code = not in_code
            continue
        line = raw
        if not in_code:
            line = re.sub(r"^#{1,6}\s*", "", line)
            line = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
            line = re.sub(r"(?<!\w)\*(.+?)\*(?!\w)", r"\1", line).replace("`", "")
        for part in (textwrap.wrap(line, WRAP, subsequent_indent="    ") or [""]):
            out.append((part, in_code))
    return out


def text_to_pdf(md: str) -> bytes:
    lines = _lines(md)
    pages = [lines[i:i + LINES_PER_PAGE] for i in range(0, len(lines), LINES_PER_PAGE)] or [[]]
    objs: list[bytes] = []
    add = lambda b: (objs.append(b), len(objs))[1]
    add(b"<< /Type /Catalog /Pages 2 0 R >>")  # 1
    kids = " ".join(f"{5 + 2 * i} 0 R" for i in range(len(pages)))
    add(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())  # 2
    add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")  # 3
    add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>")  # 4
    for i, pg in enumerate(pages):
        body = ["BT"]
        y = PAGE_H - MARGIN
        for text, code in pg:
            body.append(f"/{'F2' if code else 'F1'} {8.5 if code else 10} Tf 1 0 0 1 {MARGIN} {y} Tm ({_esc(text)}) Tj")
            y -= LEAD
        body.append("ET")
        stream = "\n".join(body).encode("latin-1", "replace")
        page_id = 5 + 2 * i
        add((f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] /Contents {page_id + 1} 0 R "
             f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>").encode())
        add(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for n, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
