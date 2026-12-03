"""OCR the photographed 1985 construction documents.

Each page photo is auto-rotated (tesseract OSD), then OCR'd in Dutch.
Output: one markdown file per page in data/converted/ocr/ plus a combined file.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytesseract
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/converted/originele_bouw_documenten"
OUT = ROOT / "data/converted/ocr"


def autorotate(img: Image.Image) -> tuple[Image.Image, int]:
    try:
        osd = pytesseract.image_to_osd(img, config="--psm 0")
        angle = int(re.search(r"Rotate: (\d+)", osd).group(1))
    except (pytesseract.TesseractError, AttributeError, ValueError):
        angle = 0
    return (img.rotate(-angle, expand=True) if angle else img), angle


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    combined = []
    pages = sorted(SRC.glob("*.jpg"))
    for i, p in enumerate(pages, 1):
        img = Image.open(p).convert("L")
        img, angle = autorotate(img)
        text = pytesseract.image_to_string(img, lang="nld", config="--psm 3")
        body = f"# Page {i:02d} — {p.name} (rotated {angle}°)\n\n{text.strip()}\n"
        (OUT / f"page_{i:02d}.md").write_text(body)
        combined.append(body)
        print(f"{i:02d} {p.name} rot={angle} chars={len(text)}", file=sys.stderr)
    (OUT / "all_pages.md").write_text("\n\n".join(combined))


if __name__ == "__main__":
    main()
