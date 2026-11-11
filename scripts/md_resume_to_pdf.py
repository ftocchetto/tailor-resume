#!/usr/bin/env python3

"""Minimal Markdown resume -> 1-page PDF renderer.

Supports a small subset of Markdown used in this repo:
- "# " title line (name)
- plain contact line(s)
- "## " section headers
- "**...**" emphasis (stripped)
- "- " bullets

Goal: generate an ATS-friendly, single-page PDF with conservative styling.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Tuple

from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas


MD_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")

# A bullet that is really an experience header ("- Role, Company — Jan 2020 – Present")
# must not render with a "-". Detected by a trailing date range.
_DATE = r"(?:[A-Za-zÀ-ÿ]{3,}\.?\s+(?:de\s+)?)?\d{4}"
_END = r"(?:" + _DATE + r"|Present|Presente|atual|Atual|Current)"
DATE_RANGE_END_RE = re.compile(r"[|—,·]\s*" + _DATE + r"\s*[–—-]\s*" + _END + r"\s*$")


def is_job_header(text: str) -> bool:
    t = text.strip()
    if t.startswith("**") and t.endswith("**"):
        return True
    return bool(DATE_RANGE_END_RE.search(strip_md(t))) and len(strip_md(t)) <= 140


def strip_md(s: str) -> str:
    s = s.rstrip("\n")
    s = MD_BOLD_RE.sub(r"\1", s)
    return s


# Contacts that become clickable in the PDF: email, phone, web addresses.
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE_RE = re.compile(r"\+\d[\d\s().-]{7,}\d")
# Lowercase domains only, so "ASP.NET" or "Node.js" never turn into links.
URL_RE = re.compile(
    r"(?<![\w.@/])(?:https?://)?(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*"
    r"\.(?:com|me|io|dev|net|org|br|co|app|design|xyz|site|page|link)"
    r"(?:\.[a-z]{2})?(?:/[^\s|,;)]*)?(?!\w|\.\w)"
)


def find_links(line: str) -> List[Tuple[int, int, str]]:
    """Return (start, end, uri) for each email, phone or URL in a line."""
    spans: List[Tuple[int, int, str]] = []

    def free(a: int, b: int) -> bool:
        return all(b <= s or a >= e for s, e, _ in spans)

    for m in EMAIL_RE.finditer(line):
        spans.append((m.start(), m.end(), "mailto:" + m.group()))
    for m in PHONE_RE.finditer(line):
        if free(m.start(), m.end()):
            # Phones open a WhatsApp chat (wa.me takes digits only, with country code).
            spans.append((m.start(), m.end(), "https://wa.me/" + re.sub(r"\D", "", m.group())))
    for m in URL_RE.finditer(line):
        if free(m.start(), m.end()):
            url = m.group().rstrip(".")
            uri = url if url.startswith("http") else "https://" + url
            spans.append((m.start(), m.start() + len(url), uri))
    return sorted(spans)


LINK_COLOR = (0, 0.2, 0.6)


def draw_line(c: canvas.Canvas, x: float, y: float, line: str, font: str, size: float) -> None:
    """Draw a line; contacts in it are blue, underlined and clickable."""
    found = find_links(line)
    if not found:
        c.drawString(x, y, line)
        return
    pos = 0
    for start, end, uri in found + [(len(line), len(line), "")]:
        if start > pos:
            c.drawString(x + stringWidth(line[:pos], font, size), y, line[pos:start])
        if not uri:
            break
        x0 = x + stringWidth(line[:start], font, size)
        x1 = x + stringWidth(line[:end], font, size)
        c.saveState()
        c.setFillColorRGB(*LINK_COLOR)
        c.setStrokeColorRGB(*LINK_COLOR)
        c.setLineWidth(0.5)
        c.drawString(x0, y, line[start:end])
        c.line(x0, y - 1.2, x1, y - 1.2)
        c.restoreState()
        c.linkURL(uri, (x0, y - size * 0.25, x1, y + size), relative=0, thickness=0)
        pos = end


def wrap_text(text: str, font_name: str, font_size: float, max_width: float) -> List[str]:
    """Greedy word wrap using reportlab stringWidth."""
    text = text.strip()
    if not text:
        return [""]

    words = text.split()
    lines: List[str] = []
    current: List[str] = []

    for w in words:
        trial = (" ".join(current + [w])).strip()
        if stringWidth(trial, font_name, font_size) <= max_width or not current:
            current.append(w)
        else:
            lines.append(" ".join(current))
            current = [w]

    if current:
        lines.append(" ".join(current))
    return lines


@dataclass
class Style:
    font: str
    size: float
    leading: float
    bold: bool = False


@dataclass
class Block:
    kind: str  # title, contact, h2, job, bullet, para, spacer
    text: str


def parse_blocks(md_lines: Iterable[str]) -> List[Block]:
    blocks: List[Block] = []

    for raw in md_lines:
        line = raw.rstrip("\n")
        if not line.strip():
            blocks.append(Block("spacer", ""))
            continue

        if line.startswith("# "):
            blocks.append(Block("title", strip_md(line[2:].strip())))
            continue

        if line.startswith("## "):
            blocks.append(Block("h2", strip_md(line[3:].strip())))
            continue

        if line.startswith("### "):
            blocks.append(Block("job", strip_md(line[4:].strip())))
            continue

        if line.startswith("- "):
            item = line[2:].strip()
            kind = "job" if is_job_header(item) else "bullet"
            blocks.append(Block(kind, strip_md(item)))
            continue

        # Job/header lines are bolded in the source (e.g., **Role | Company | Dates**)
        if line.lstrip().startswith("**") and ("|" in line or is_job_header(line)):
            blocks.append(Block("job", strip_md(line.strip())))
            continue

        # Everything else is a paragraph/contact line
        blocks.append(Block("para", strip_md(line.strip())))

    # Trim leading/trailing spacers
    while blocks and blocks[0].kind == "spacer":
        blocks.pop(0)
    while blocks and blocks[-1].kind == "spacer":
        blocks.pop()
    return blocks


def layout_height(
    blocks: List[Block],
    page_width: float,
    page_height: float,
    margin: float,
    body_size: float,
) -> float:
    content_width = page_width - 2 * margin
    y = page_height - margin

    # Derived sizes
    name_size = max(14.0, body_size * 1.75)
    h2_size = body_size + 1.2
    job_size = body_size + 0.3
    para_leading = body_size + 2.0
    tight_leading = body_size + 1.4
    h2_leading = h2_size + 2.0
    name_leading = name_size + 3.0

    for b in blocks:
        if b.kind == "spacer":
            y -= body_size * 0.65
            continue

        if b.kind == "title":
            y -= name_leading
            continue

        if b.kind == "h2":
            y -= h2_leading
            y -= 2.0  # underline gap
            continue

        if b.kind == "job":
            lines = wrap_text(b.text, "Helvetica-Bold", job_size, content_width)
            y -= len(lines) * tight_leading
            y -= body_size * 0.25
            continue

        if b.kind == "bullet":
            bullet_indent = 12.0
            lines = wrap_text(b.text, "Helvetica", body_size, content_width - bullet_indent)
            y -= len(lines) * tight_leading
            continue

        # para
        lines = wrap_text(b.text, "Helvetica", body_size, content_width)
        y -= len(lines) * para_leading
        continue

    return y


def block_height(block: Block, content_width: float, body_size: float) -> float:
    name_size = max(14.0, body_size * 1.75)
    h2_size = body_size + 1.2
    job_size = body_size + 0.3
    para_leading = body_size + 2.0
    tight_leading = body_size + 1.4
    h2_leading = h2_size + 2.0
    name_leading = name_size + 3.0

    if block.kind == "spacer":
        return body_size * 0.65

    if block.kind == "title":
        return name_leading

    if block.kind == "h2":
        return h2_leading + 4.0

    if block.kind == "job":
        lines = wrap_text(block.text, "Helvetica-Bold", job_size, content_width)
        return len(lines) * tight_leading + body_size * 0.25

    if block.kind == "bullet":
        bullet_indent = 12.0
        lines = wrap_text(block.text, "Helvetica", body_size, content_width - bullet_indent)
        return len(lines) * tight_leading

    lines = wrap_text(block.text, "Helvetica", body_size, content_width)
    return len(lines) * para_leading


def render_pdf(md_path: Path, pdf_path: Path) -> None:
    blocks = parse_blocks(md_path.read_text(encoding="utf-8").splitlines(True))

    page_w, page_h = letter
    margin = 0.60 * inch

    # Fit-to-one-page: start at a readable size, reduce if needed
    body = 9.2
    min_body = 7.4
    safety_padding = 24.0
    while True:
        bottom_y = layout_height(blocks, page_w, page_h, margin, body)
        if bottom_y >= margin + body * 1.6 + safety_padding:
            break
        body -= 0.2
        if body < min_body:
            # Render anyway; caller can adjust content.
            break

    c = canvas.Canvas(str(pdf_path), pagesize=letter)
    content_w = page_w - 2 * margin
    y = page_h - margin

    name_size = max(14.0, body * 1.75)
    h2_size = body + 1.2
    job_size = body + 0.3
    para_leading = body + 2.0
    tight_leading = body + 1.4
    h2_leading = h2_size + 2.0
    name_leading = name_size + 3.0

    for i, b in enumerate(blocks):
        needed = block_height(b, content_w, body)
        # Keep section and experience headers with the line that follows them.
        if b.kind in ("h2", "job"):
            nxt = next((n for n in blocks[i + 1:] if n.kind != "spacer"), None)
            if nxt is not None:
                needed += block_height(nxt, content_w, body)
        if y - needed < margin:
            c.showPage()
            y = page_h - margin

        if b.kind == "spacer":
            y -= body * 0.65
            continue

        if b.kind == "title":
            c.setFont("Helvetica-Bold", name_size)
            c.drawCentredString(page_w / 2.0, y - name_size, b.text)
            y -= name_leading
            continue

        if b.kind == "h2":
            c.setFont("Helvetica-Bold", h2_size)
            text = b.text.upper()
            c.drawString(margin, y - h2_size, text)
            y -= h2_leading
            # underline
            c.setLineWidth(0.6)
            c.line(margin, y, margin + content_w, y)
            y -= 4.0
            continue

        if b.kind == "job":
            c.setFont("Helvetica-Bold", job_size)
            for line in wrap_text(b.text, "Helvetica-Bold", job_size, content_w):
                c.drawString(margin, y - job_size, line)
                y -= tight_leading
            y -= body * 0.25
            continue

        if b.kind == "bullet":
            bullet_indent = 12.0
            c.setFont("Helvetica", body)
            c.drawString(margin, y - body, "-")
            x = margin + bullet_indent
            for i, line in enumerate(wrap_text(b.text, "Helvetica", body, content_w - bullet_indent)):
                draw_line(c, x, y - body, line, "Helvetica", body)
                y -= tight_leading
            continue

        # para
        c.setFont("Helvetica", body)
        for line in wrap_text(b.text, "Helvetica", body, content_w):
            draw_line(c, margin, y - body, line, "Helvetica", body)
            y -= para_leading

    c.showPage()
    c.save()


def main(argv: List[str]) -> int:
    if len(argv) != 3:
        print("Usage: md_resume_to_pdf.py INPUT.md OUTPUT.pdf", file=sys.stderr)
        return 2
    md_path = Path(argv[1]).expanduser().resolve()
    pdf_path = Path(argv[2]).expanduser().resolve()
    if not md_path.exists():
        print(f"Input not found: {md_path}", file=sys.stderr)
        return 2
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    render_pdf(md_path, pdf_path)
    print(str(pdf_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
