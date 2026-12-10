"""Furniture catalog: every own furniture model (tirol.pascal.OWN_GLBS) rendered on its own, next to the product photos,
listed vs modelled sizes and the shop page. Output: derived/_compare/furniture_catalog/ (index.html + images), published
as a claude.ai artifact from those files (docs/tools/furniture_catalog.md).

    uv run python scripts/build_furniture_catalog.py            # render (queued, skipped when the GLBs are unchanged) + page
    uv run python scripts/build_furniture_catalog.py --no-render  # page only, from the renders already there
    uv run python scripts/build_furniture_catalog.py --force      # render even when the inputs are unchanged

Renders: scripts/blender/render_catalog.py (Cycles, studio floor): a three-quarter view per item and a front
orthographic view at one shared scale (PX_PER_M) for the true-scale line-up at the top of the page.
"""

from __future__ import annotations

import base64
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/blender"))
from run import find_blender

from tirol import render_queue
from tirol.pascal import OWN_GLBS, glb_info
from tirol.paths import COMPARE_DIR

OUT = COMPARE_DIR / "furniture_catalog"
RENDERS = OUT / "renders"
PHOTOS = OUT / "photos"
PX_PER_M = 220  # front views: same scale for every item (line-up)
RES = 960
RENDER_SCRIPT = ROOT / "scripts/blender/render_catalog.py"
TEMPLATE = ROOT / "scripts/furniture_catalog.html"
SHORT = {
    "sofa_fat_joe": "Fat Joe",
    "sofa_fat_joe_right": "Fat Joe right",
    "sofa_fat_joe_u": "Fat Joe U",
    "armchair_luca": "Luca",
    "armchair_evani": "Evani",
    "armchair_plump": "Plump",
    "armchair_mani": "Mani",
    "dining_chair": "Cubu",
    "dining_table_organic": "Organic table",
    "dining_table_oval_lacquer": "Oval table",
    "rug_shag_pink": "Shag rug",
}  # line-up labels, in page order
ORDER = list(SHORT)
OWN_DESIGN = {  # own models without a shop product
    "sofa_fat_joe_right": {
        "name": "Fat Joe, chaise right (mirrored)", "brand": "Own variation", "note": "The Fat Joe mirrored: chaise "
        "on the right seen from the front, arm on the left; same 3200 x 1700 x 670 and tufted ochre velvet. Loods 5 "
        "lists the 'links' version (our pick); whether a 'rechts' version is sold is not checked.",
        "listed": {}, "builder": "scripts/blender/build_item_glbs.py:_fat_joe_chaises",
    },
    "sofa_fat_joe_u": {
        "name": "Fat Joe U, chaise on both ends", "brand": "Own variation", "note": "The Fat Joe with a second "
        "chaise in place of the arm: the 3200 backed run with a backless 1000 x 1700 chaise at each end, a 1200 x "
        "700 seating well between them. Our own design from the Fat Joe parts, not a Loods 5 product.",
        "listed": {}, "builder": "scripts/blender/build_item_glbs.py:_fat_joe_chaises",
    },
    "dining_table_organic": {
        "name": "Organic dining table", "brand": "Own design", "note": "Pebble top 2400 x 1100 on two oval "
        "pedestals (tirol.design.shapes.organic_outline); no shop product picked yet.",
        "listed": {}, "builder": "scripts/blender/build_item_glbs.py:build_dining_table_organic",
    },
}  # fmt: skip


# deg: render with the seat towards the camera (the Fat Joe GLB is modelled in the sofa_l frame, w/d swapped)
YAW = {"sofa_fat_joe": 90}


def _glbs() -> list[Path]:
    return [ROOT / OWN_GLBS[k]["path"] for k in ORDER]


def _stamp() -> str:
    h = hashlib.sha256()
    for p in [*_glbs(), RENDER_SCRIPT]:
        h.update(p.name.encode() + p.read_bytes())
    h.update(f"{PX_PER_M} {RES} {YAW}".encode())
    return h.hexdigest()


def render(force: bool) -> None:
    stamp_file = RENDERS / "render_inputs.json"
    stamp = _stamp()
    if not force and stamp_file.exists() and json.loads(stamp_file.read_text()).get("sha256") == stamp:
        print("renders up to date (inputs unchanged); --force to render anyway")
        return
    RENDERS.mkdir(parents=True, exist_ok=True)
    cmd = [find_blender(), "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(RENDER_SCRIPT), "--",
           str(RENDERS), str(PX_PER_M), str(RES), *[f"{g}@{YAW.get(k, 0)}" for k, g in zip(ORDER, _glbs(), strict=True)]]  # fmt: skip
    with render_queue.render_slot("furniture_catalog", root=ROOT):
        subprocess.run(cmd, check=True)
    for p in RENDERS.glob("*_three_quarter.png"):  # the perspective views as JPEG (no alpha; 5x smaller)
        Image.open(p).convert("RGB").save(p.with_suffix(".jpg"), quality=88)
        p.unlink()
    stamp_file.write_text(json.dumps({"sha256": stamp}, indent=2) + "\n")


def _products() -> dict[str, dict]:
    """OWN_GLBS key -> product file (by library_keys)."""
    out = {}
    for f in sorted((ROOT / "model/products").glob("*.json")):
        p = json.loads(f.read_text())
        for k in p.get("library_keys", []):
            out[k] = p
    return out


def _photo(src: Path, name: str) -> str:
    PHOTOS.mkdir(parents=True, exist_ok=True)
    dst = PHOTOS / f"{name}.jpg"
    im = Image.open(src).convert("RGB")
    im.thumbnail((1100, 1100))
    im.save(dst, quality=85)
    return f"photos/{dst.name}"


def _mm(d: dict) -> dict:
    return {k: round(v) for k, v in d.items() if isinstance(v, int | float)}  # skips lists (e.g. leg positions)


def items() -> list[dict]:
    prods = _products()
    out = []
    for k in ORDER:
        info = glb_info(ROOT / OWN_GLBS[k]["path"])
        w, h, d = (round(v * 1000) for v in info["dimensions"])
        stem = Path(OWN_GLBS[k]["path"]).stem
        front = RENDERS / f"{stem}_front.png"
        fw, fh = Image.open(front).size if front.exists() else (0, 0)
        p = prods.get(k)
        if p:
            dims = p.get("dimensions_mm", {})
            rec = {
                "name": p["name"], "brand": p.get("brand", ""), "retailer": p.get("retailer", ""),
                "url": p.get("url", ""), "price_eur": p.get("price_eur"), "article": p.get("article", ""),
                "colour": p.get("colour", {}).get("name", ""), "note": p.get("notes", ""),
                "listed": _mm(dims.get("listed", {})), "estimated": _mm(dims.get("estimated", {})),
                "dims_source": dims.get("source", ""), "builder": p.get("model3d", {}).get("builder", ""),
                "product_id": p["id"], "picked": p.get("picked", ""),
                "photos": [{"src": _photo(ROOT / ph["path"], f"{p['id']}_{i:02d}"), "view": ph.get("view", ""),
                            "context": ph.get("context", ""), "method": ph.get("method", "")}
                           for i, ph in enumerate(p.get("photos", []))],
            }  # fmt: skip
        else:
            o = OWN_DESIGN[k]
            rec = {"name": o["name"], "brand": o["brand"], "retailer": "", "url": "", "price_eur": None, "article": "",
                   "colour": "", "note": o["note"], "listed": o["listed"], "estimated": {}, "dims_source": "",
                   "builder": o["builder"], "product_id": "", "picked": "", "photos": []}  # fmt: skip
        lw, ld = rec["listed"].get("w"), rec["listed"].get("d")
        turned = bool(lw and ld and abs(w - ld) + abs(d - lw) < abs(w - lw) + abs(d - ld))
        if turned:  # e.g. Fat Joe: modelled in the sofa_l frame with w/d swapped; compare footprints orientation-free
            w, d = d, w
        rec.update(key=k, short=SHORT[k], glb=OWN_GLBS[k]["path"], model={"w": w, "d": d, "h": h}, turned=turned,
                   three_quarter=f"renders/{stem}_three_quarter.jpg", front=f"renders/{stem}_front.png",
                   front_px=[fw, fh])  # fmt: skip
        out.append(rec)
    return out


def materials() -> list[dict]:
    out = []
    for f in sorted((ROOT / "model/products").glob("*.json")):
        p = json.loads(f.read_text())
        if p.get("kind") != "material":
            continue
        tex = p.get("model3d", {}).get("texture")
        out.append({
            "name": p["name"], "brand": p.get("brand", ""), "url": p.get("url", ""), "note": p.get("notes", ""),
            "colour": p.get("colour", {}), "estimated": p.get("dimensions_mm", {}).get("estimated", {}),
            "texture": _photo(ROOT / tex, f"{p['id']}_texture") if tex else "",
            "photos": [{"src": _photo(ROOT / ph["path"], f"{p['id']}_{i:02d}"), "view": ph.get("view", "")}
                       for i, ph in enumerate(p.get("photos", []))],
        })  # fmt: skip
    return out


def _inline(v):
    """Image paths (photos/…, renders/…) -> data: URIs. The claude.ai viewer does not load the artifact's own image
    files by relative path, so the page carries its images inline (~2 MB; the files stay on disk too)."""
    if isinstance(v, dict):
        return {k: _inline(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_inline(x) for x in v]
    if isinstance(v, str) and v.startswith(("photos/", "renders/")):
        mime = "image/png" if v.endswith(".png") else "image/jpeg"
        return f"data:{mime};base64," + base64.b64encode((OUT / v).read_bytes()).decode()
    return v


def page() -> Path:
    data = _inline({"px_per_m": PX_PER_M, "items": items(), "materials": materials()})
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    out = OUT / "index.html"
    out.write_text(TEMPLATE.read_text().replace("/*DATA*/null", blob))
    print(f"wrote {out.relative_to(ROOT)} ({len(data['items'])} items, {len(data['materials'])} materials)")
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--no-render" not in a:
        render(force="--force" in a)
    page()
