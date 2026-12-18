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
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://(?:[^()\s]+|\([^()\s]*\))+)\)")
# Bare sites written without Markdown syntax, e.g. linkedin.com/in/name or example.cc.
# The visible text stays exactly as written; only the PDF annotation is added.
# Full hostname: consume every label so portfolio.company and example.co.uk are
# never truncated to a listed suffix, and unlisted TLDs (example.info) match too.
# Common file extensions are excluded so names like profile.md stay plain text.
_FILE_EXTS = "md|pdf|py|js|ts|json|txt|docx?|xlsx?|pptx?|png|jpe?g|gif|svg|csv|html?|css|sh|ya?ml|toml"
BARE_SITE_RE = re.compile(
    r"(?<![\w@.-])((?:https?://|www\.)(?:[^\s|()]|\([^\s|()]*\))+"
    r"|(?:[a-z0-9-]+\.)+(?!(?:" + _FILE_EXTS + r")(?![a-z0-9-]))[a-z]{2,}(?::\d+)?(?:/(?:[^\s|()]|\([^\s|()]*\))*)?(?:\?(?:[^\s|()]|\([^\s|()]*\))*)?(?:#(?:[^\s|()]|\([^\s|()]*\))*)?)",
    re.IGNORECASE,
)
_MD_TOKEN_RE = re.compile(r"\[([^\]]+)\]\((https?://(?:[^()\s]+|\([^()\s]*\))+)\)|\*\*(.+?)\*\*")


def strip_md(s: str) -> str:
    s = s.rstrip("\n")
    s = MD_LINK_RE.sub(r"\1", s)
    s = MD_BOLD_RE.sub(r"\1", s)
    return s


def parse_text_and_links(s: str) -> Tuple[str, List[Tuple[int, int, str]]]:
    """Strip Markdown, returning visible text plus (start, end, url) link spans.

    Spans are offsets into the visible text, so a link label that wraps across
    lines can still be annotated on every rendered fragment.
    """
    out: List[str] = []
    links: List[Tuple[int, int, str]] = []
    pos = 0
    length = 0
    for m in _MD_TOKEN_RE.finditer(s):
        plain = s[pos:m.start()]
        out.append(plain)
        length += len(plain)
        if m.group(1) is not None:  # [label](url)
            label = MD_BOLD_RE.sub(r"\1", m.group(1))
            links.append((length, length + len(label), m.group(2)))
            out.append(label)
            length += len(label)
        else:  # **bold** (may wrap a link: **[label](url)**)
            inner, inner_links = parse_text_and_links(m.group(3))
            links.extend((length + b, length + e, url) for b, e, url in inner_links)
            out.append(inner)
            length += len(inner)
        pos = m.end()
    out.append(s[pos:])
    text = "".join(out)
    for m in BARE_SITE_RE.finditer(text):
        raw = m.group(1)
        trimmed = raw.rstrip(".,;:")
        start, end = m.start(1), m.start(1) + len(trimmed)
        if any(start < e and end > b for b, e, _ in links):
            continue
        url = trimmed if trimmed.lower().startswith(("http://", "https://")) else f"https://{trimmed}"
        links.append((start, end, url))
    return text, sorted(links)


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


def wrap_lines(text, font_name, font_size, max_width):
    """Like wrap_text, but each line carries a char map into the original text.

    Returns [(line, [original_index_or_None_per_char]), ...] so link spans can
    be located on whichever line(s) their label wraps onto.
    """
    words = [(m.group(), m.start()) for m in re.finditer(r"\S+", text)]
    if not words:
        return [("", [])]
    lines = []
    current = []
    for word, start in words:
        trial = " ".join(w for w, _ in current + [(word, start)])
        if stringWidth(trial, font_name, font_size) <= max_width or not current:
            current.append((word, start))
        else:
            lines.append(current)
            current = [(word, start)]
    if current:
        lines.append(current)
    result = []
    for group in lines:
        line_parts, char_map = [], []
        for i, (word, start) in enumerate(group):
            if i:
                line_parts.append(" ")
                char_map.append(None)
            line_parts.append(word)
            char_map.extend(range(start, start + len(word)))
        result.append(("".join(line_parts), char_map))
    return result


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
    links: List[Tuple[int, int, str]] = None

    def __post_init__(self):
        if self.links is None:
            self.links = []


def parse_blocks(md_lines: Iterable[str]) -> List[Block]:
    blocks: List[Block] = []

    for raw in md_lines:
        line = raw.rstrip("\n")
        if not line.strip():
            blocks.append(Block("spacer", ""))
            continue

        if line.startswith("# "):
            text, links = parse_text_and_links(line[2:].strip())
            blocks.append(Block("title", text, links))
            continue

        if line.startswith("## "):
            text, links = parse_text_and_links(line[3:].strip())
            blocks.append(Block("h2", text, links))
            continue

        if line.startswith("### "):
            text, links = parse_text_and_links(line[4:].strip())
            blocks.append(Block("job", text, links))
            continue

        if line.startswith("- "):
            text, links = parse_text_and_links(line[2:].strip())
            blocks.append(Block("bullet", text, links))
            continue

        # Job/header lines are bolded in the source (e.g., **Role** | Company | Dates)
        if line.lstrip().startswith("**") and "|" in line:
            text, links = parse_text_and_links(line.strip())
            blocks.append(Block("job", text, links))
            continue

        # Everything else is a paragraph/contact line
        text, links = parse_text_and_links(line.strip())
        blocks.append(Block("para", text, links))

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


def draw_line_with_links(c, line, x, y, font, size, links, char_map=None):
    c.setFont(font, size)
    c.drawString(x, y, line)
    if char_map is None:
        char_map = list(range(len(line)))
    for start, end, url in links:
        idxs = [i for i, orig in enumerate(char_map) if orig is not None and start <= orig < end]
        if not idxs:
            continue
        # One annotation per contiguous fragment on this line.
        groups = [[idxs[0]]]
        for i in idxs[1:]:
            if i <= groups[-1][-1] + 2:  # bridge the single space between words
                groups[-1].append(i)
            else:
                groups.append([i])
        for g in groups:
            lx = x + stringWidth(line[: g[0]], font, size)
            lw = stringWidth(line[g[0] : g[-1] + 1], font, size)
            c.linkURL(url, (lx, y - 2, lx + lw, y + size), relative=0)
            c.setLineWidth(0.4)
            c.line(lx, y - 1.5, lx + lw, y - 1.5)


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

    for b in blocks:
        needed = block_height(b, content_w, body)
        if y - needed < margin:
            c.showPage()
            y = page_h - margin

        if b.kind == "spacer":
            y -= body * 0.65
            continue

        if b.kind == "title":
            title_x = (page_w - stringWidth(b.text, "Helvetica-Bold", name_size)) / 2.0
            draw_line_with_links(c, b.text, title_x, y - name_size, "Helvetica-Bold", name_size, b.links)
            y -= name_leading
            continue

        if b.kind == "h2":
            text = b.text.upper()
            draw_line_with_links(c, text, margin, y - h2_size, "Helvetica-Bold", h2_size, b.links)
            y -= h2_leading
            # underline
            c.setLineWidth(0.6)
            c.line(margin, y, margin + content_w, y)
            y -= 4.0
            continue

        if b.kind == "job":
            for line, cmap in wrap_lines(b.text, "Helvetica-Bold", job_size, content_w):
                draw_line_with_links(c, line, margin, y - job_size, "Helvetica-Bold", job_size, b.links, cmap)
                y -= tight_leading
            y -= body * 0.25
            continue

        if b.kind == "bullet":
            bullet_indent = 12.0
            c.setFont("Helvetica", body)
            c.drawString(margin, y - body, "-")
            x = margin + bullet_indent
            for line, cmap in wrap_lines(b.text, "Helvetica", body, content_w - bullet_indent):
                draw_line_with_links(c, line, x, y - body, "Helvetica", body, b.links, cmap)
                y -= tight_leading
            continue

        # para
        c.setFont("Helvetica", body)
        for line, cmap in wrap_lines(b.text, "Helvetica", body, content_w):
            draw_line_with_links(c, line, margin, y - body, "Helvetica", body, b.links, cmap)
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
