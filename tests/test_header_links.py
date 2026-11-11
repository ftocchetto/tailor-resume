"""Header contacts must be clickable, look like links, and the phone opens WhatsApp.

Run: python3 tests/test_header_links.py
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]

SAMPLE = """# Alex Silva

São Paulo, Brasil | +55 11 90000-0000 | alex.silva@example.com | linkedin.com/in/alexsilva | alexsilva.dev

## Summary

Built ASP.NET and Node.js apps for Chess.com; shipped v2.0 in 2021 – 2022. Demo at www.alexsilva.dev.
"""

EXPECTED = {
    "https://wa.me/5511900000000",
    "mailto:alex.silva@example.com",
    "https://linkedin.com/in/alexsilva",
    "https://alexsilva.dev",
    "https://www.alexsilva.dev",
}


def links(pdf: Path) -> set:
    found = set()
    for page in PdfReader(str(pdf)).pages:
        for annot in page.get("/Annots") or []:
            a = annot.get_object().get("/A")
            if a and a.get("/URI"):
                found.add(str(a["/URI"]))
    return found


def link_text_is_styled(pdf: Path) -> bool:
    """Link text is drawn in the link color and underlined."""
    content = PdfReader(str(pdf)).pages[0].get_contents().get_data().decode("latin-1")
    return LINK_RGB in content and " l S" in content.replace("\n", " ")


LINK_RGB = "0 .2 .6 rg"


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        md, pdf = Path(tmp, "r.md"), Path(tmp, "r.pdf")
        md.write_text(SAMPLE, encoding="utf-8")
        subprocess.run([sys.executable, str(ROOT / "scripts/md_resume_to_pdf.py"), str(md), str(pdf)],
                       check=True, capture_output=True)
        got = links(pdf)
        styled = link_text_is_styled(pdf)
    missing, extra = EXPECTED - got, got - EXPECTED
    if missing or extra or not styled:
        print(f"FAIL missing={sorted(missing)} unexpected={sorted(extra)} styled={styled}")
        return 1
    print(f"PASS {len(got)} links: {sorted(got)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
