"""Bundle the base plan + every design variant into a sketch-pad artifact folder.

Reads the exact-mm geometry from derived/ (geometry.json per plan) and writes
<out>/plans.json next to a copy of src/tirol/sketch_pad/index.html. Publish <out>/ as an
artifact; sketches drawn on it are stored in plan mm (origin = front-left inner corner of
the living room, +x to the party wall, +y to the garden), the same frame as plan.json.

    uv run python scripts/build_sketch_pad.py [--out site_sketch]
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from tirol.paths import DERIVED, is_reserved, outputs

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "src" / "tirol" / "sketch_pad" / "index.html"

ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII"}


def _pts(poly):
    return [[round(x), round(y)] for x, y in poly]


def _plan(geo: dict, pid: str, label: str, title: str) -> dict:
    walls = [{"id": w["id"], "p": _pts(w["polygon"]), "s": w.get("status", "existing")} for w in geo["walls"]]
    xs = [x for w in walls for x, _ in w["p"]]
    ys = [y for w in walls for _, y in w["p"]]
    return {
        "id": pid,
        "label": label,
        "title": title,
        "bounds": [min(xs), min(ys), max(xs), max(ys)],
        "walls": walls,
        "removed": [{"id": w["id"], "p": _pts(w["polygon"])} for w in geo.get("removed_walls", [])],
        "rooms": [{"id": r["id"], "n": r["name"], "p": _pts(r["polygon"])} for r in geo["rooms"]],
        "openings": [
            {
                "k": o["kind"],
                "c": [round(o["center"][0]), round(o["center"][1])],
                "l": round(o["length"]),
                "d": round(o["depth"]),
                "a": round(o["angle_rad"], 4),
            }
            for o in geo["openings"]
        ],
        "fixtures": [{"k": f["kind"], "p": _pts(f["polygon"])} for f in geo.get("fixtures", [])],
        "items": [
            {"n": it["name"], "c": it.get("category", ""), "p": _pts(it["polygon"])}
            for it in geo.get("items", [])
            if it.get("category") not in ("people", "person") and not it["type"].startswith("person")
        ],
    }


def build(out: Path) -> Path:
    # plan id "base" is kept for the base plan: sketches already saved in the artifact's db refer to it
    plans = [_plan(json.loads(outputs().geometry.read_text()), "base", "Current", "Current situation")]
    for gpath in sorted(DERIVED.glob("*/geometry.json")):
        name = gpath.parent.name
        if is_reserved(name):
            continue
        geo = json.loads(gpath.read_text())
        meta = geo.get("variant", {})
        num = name.rsplit("_", 1)[-1]
        label = f"Option {ROMAN.get(int(num), num)}" if num.isdigit() else name
        plans.append(_plan(geo, name, label, meta.get("title", name)))
    out.mkdir(parents=True, exist_ok=True)
    (out / "plans.json").write_text(json.dumps({"units": "mm", "plans": plans}, separators=(",", ":")))
    shutil.copy(PAGE, out / "index.html")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(ROOT / "site_sketch"))
    out = build(Path(ap.parse_args().out))
    size = (out / "plans.json").stat().st_size
    print(f"wrote {out}/index.html + plans.json ({size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
