"""Regenerate src/tirol/pascal_materials.json: Pascal's material library (id -> label, category, preview colour).

Read from the local editor runtime that `pascal start` installs (~/.pascal/runtime/<version>/, pinned 1.1.6), so a
pulled `library:<id>` paint can be mapped to a colour (tirol.pascal_paint). Run after a deliberate Pascal upgrade:

    uv run python scripts/pascal_material_library.py [<runtime version>]
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from tirol.pascal_live import CLI_VERSION

OUT = Path(__file__).resolve().parents[1] / "src/tirol/pascal_materials.json"
ENTRY = re.compile(
    r'\{id:"([a-z0-9\-]+)",label:"([^"]*)",category:"([a-z\-]+)",(?:surfaces:\[[^\]]*\],)?description:"[^"]*",'
    r'(?:previewThumbnailUrl:"[^"]*",)?previewColor:"(#[0-9a-fA-F]{6})"'
)


def main(version: str = CLI_VERSION) -> None:
    chunks = Path.home() / f".pascal/runtime/{version}/apps/editor/.next/server/chunks"
    lib: dict[str, dict] = {}
    for p in sorted(chunks.glob("*.js")):
        for m in ENTRY.finditer(p.read_text(encoding="utf-8", errors="replace")):
            lib[m.group(1)] = {"label": m.group(2), "category": m.group(3), "color": m.group(4).lower()}
    if not lib:
        raise SystemExit(f"no material library found under {chunks} (run `pascal start` once)")
    OUT.write_text(json.dumps(lib, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{OUT}: {len(lib)} materials")


if __name__ == "__main__":
    main(*sys.argv[1:])
