"""Artwork registry for `wall_art` items: assets/art/<set>/manifest.json (made by scripts/make_wall_art.py).

A variant item names the piece it shows with `"art": "<set>/<piece>"`; the Blender builders
(scripts/blender/wall_art.py) read the same manifest for the piece's image, shape (rect / round) and colour.
"""

from __future__ import annotations

import json
from functools import cache

from tirol.plan import ROOT

ART_DIR = ROOT / "assets/art"


@cache
def art_pieces() -> dict[str, dict]:
    """{"<set>/<piece>": piece dict (name, shape, image, color, w_mm, h_mm, ...)} over every manifest."""
    out: dict[str, dict] = {}
    for m in sorted(ART_DIR.glob("*/manifest.json")):
        data = json.loads(m.read_text(encoding="utf-8"))
        for pid, piece in data.get("pieces", {}).items():
            out[f"{m.parent.name}/{pid}"] = piece
    return out
