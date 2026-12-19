"""Furniture catalog: every own furniture model (tirol.pascal.OWN_GLBS) rendered on its own, next to the product photos,
listed vs modelled sizes and the shop page. Output: derived/_compare/furniture_catalog/ (index.html + images), published
as a claude.ai artifact from those files (docs/tools/furniture_catalog.md).

    uv run python scripts/build_furniture_catalog.py            # render (queued, skipped when the GLBs are unchanged) + page
    uv run python scripts/build_furniture_catalog.py --no-render  # page only, from the renders already there
    uv run python scripts/build_furniture_catalog.py --decor      # render only new / changed decor pictures + page
    uv run python scripts/build_furniture_catalog.py --force      # render even when the inputs are unchanged

The "Decor" section (art, curtains, cushions, lamps, plants, trial pieces) is derived from the design variants, the
lighting plans and model/trials/*.json: which pieces there are, their sizes and who uses them is never typed here.

Renders: scripts/blender/render_catalog.py (Cycles, studio floor): a three-quarter view per item and a front
orthographic view at one shared scale (PX_PER_M) for the true-scale line-up at the top of the page.
"""

from __future__ import annotations

import ast
import base64
import hashlib
import io
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from functools import cache
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/blender"))
from run import find_blender

from tirol import render_queue
from tirol.design.apply import apply_variant, list_variants, load_variant, variant_geometry
from tirol.design.library import LIBRARY
from tirol.design.model import PropFinish
from tirol.pascal import OWN_GLBS, glb_info
from tirol.paths import COMPARE_DIR
from tirol.trials import WALL_PROPS, list_trials, load_trial, trial_geometry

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
    "sofa_l_rose_velvet": "Rose L",
    "armchair_luca": "Luca",
    "armchair_evani": "Evani",
    "armchair_plump": "Plump",
    "armchair_mani": "Mani",
    "dining_chair": "Cubu",
    "dining_table_organic": "Organic table",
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
        with Image.open(p) as raw:
            raw.convert("RGB").save(p.with_suffix(".jpg"), quality=88)
        p.unlink()
    for p in RENDERS.glob("*_front.png"):  # smaller, and without Blender's render date (same picture = same file)
        with Image.open(p) as im:
            im.load()
            im.save(p, optimize=True)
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
    with Image.open(src) as raw:
        im = raw.convert("RGB")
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
        if front.exists():
            with Image.open(front) as im:
                fw, fh = im.size
        else:
            fw, fh = 0, 0
        p = None if k in OWN_DESIGN else prods.get(k)  # a variation of ours is not the shop product it derives from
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


# ---------------------------------------------------------------- decor: usage comes from the variants and trials
DECOR = OUT / "decor"
DECOR_SCRIPT = ROOT / "scripts/blender/render_catalog_decor.py"
STYLE = ROOT / "model/styles/tirol_main.json"
CARD_PX = 480  # width of a decor picture on the page
GROUPS = ["Art", "Curtains and textiles", "Table and shelf pieces", "Lamps", "Plants", "Small and built-in furniture",
          "Wall finishes and WC", "Other new pieces"]  # fmt: skip
NEW_GROUP = GROUPS[-1]
# kind (decor_props builder or library item type) -> (group, plain name, stage in render_catalog_decor.py[, builder's
# own colour when the data names none]). A kind that is not listed still gets a card, in "Other new pieces".
KINDS = {
    "curtain": (GROUPS[1], "Linen curtain", "window", "#E6DCCB"),
    "cushion": (GROUPS[1], "Cushion", "table"),
    "throw": (GROUPS[1], "Striped throw", "bench"),
    "mattress": (GROUPS[1], "Seat pad", "seat"),
    "rug": (GROUPS[1], "Striped rug", "rug"),
    "shag_rug": (GROUPS[1], "Shaggy runner, multicoloured", "rug"),
    "rug_round": (GROUPS[1], "Round rug", "rug"),
    "item:rug": (GROUPS[1], "Pink shag rug, rectangular", "rug"),
    "item:rug_round": (GROUPS[1], "Pink shag rug, round", "rug"),
    "vase": (GROUPS[2], "Vase with flowers", "table"),
    "branches": (GROUPS[2], "Vase with blossom branches", "table"),
    "candles": (GROUPS[2], "Candles", "table"),
    "bowl": (GROUPS[2], "Bowl", "table"),
    "books_flat": (GROUPS[2], "Stack of books", "table"),
    "mushroom_lamp": (GROUPS[3], "Mushroom table lamp", "table"),
    "lanterns": (GROUPS[3], "Paper lantern column", "hang"),
    "item:floor_lamp": (GROUPS[3], "Floor lamp", "floor", "#601B1D"),
    "item:wall_light": (GROUPS[3], "Pebble wall light", "wall"),
    "fig_tree": (GROUPS[4], "Fiddle-leaf fig tree", "floor", "#7A4E35"),
    "trailing_plant": (GROUPS[4], "Trailing shelf plant", "shelf", "#B8694A"),
    "item:plant": (GROUPS[4], "Potted plant", "floor"),
    "item:plant_hanging": (GROUPS[4], "Hanging plant on a wall bracket", "wall"),
    "slat_bench": (GROUPS[5], "Slat bench", "floor"),
    "library": (GROUPS[5], "Built-in library", "wall_floor"),
    "kidney_table": (GROUPS[5], "Kidney table", "floor"),
    "stool": (GROUPS[5], "Kids' stool", "floor"),
    "blocks": (GROUPS[5], "Toy blocks", "table"),
    "shelf": (GROUPS[5], "Wall shelf", "wall"),  # a wall_panel prop used as a plank
    "wall_panel": (GROUPS[6], "Painted wall", "wall_floor"),
    "mountains": (GROUPS[6], "Painted hills", "wall_floor"),
    "pinboard": (GROUPS[6], "Cork pinboard", "wall"),
    "mirror": (GROUPS[6], "Pebble mirror", "wall"),
    "toilet_bowl": (GROUPS[6], "Wall-hung toilet", "wall_floor"),
}
SURFACE_NAMES = {"patchwork": "Patchwork tiles", "marbled": "Marbled paper", "terracotta": "Terracotta tiles"}
PLANT_NAMES = {"potted_plant_01": "Tall potted plant (01)", "potted_plant_02": "Leafy potted plant (02)",
               "potted_plant_04": "Small potted plant (04)"}  # fmt: skip
DECOR_ITEMS = {"wall_art", "curtain", "styling", "wall_light", "floor_lamp", "rug", "rug_round"}  # + plant*
PAPER = ["#EEBF81"]  # swatch of the lanterns: their builder gives the paper as linear RGB
GLOW = {"mushroom_lamp": (-0.9, 0.5), "lanterns": (0.0, 0.35), "item:floor_lamp": (-1.0, 0.75),
        "item:wall_light": (-1.3, 0.35)}  # lit lamps: (exposure, share of the studio light)  # fmt: skip
WHOLE_SET = {"mountains"}  # the pieces of one trial wall belong together: one card, one picture
# builders that no option or trial uses at the moment: shown as "Not used yet"
SAMPLES = [
    {"kind": "rug_round", "id": "sample_rug_round", "w": 1200, "d": 1200, "h": 14, "z0": 0, "color": "#B5402F"},
    {"kind": "shag_rug", "id": "sample_shag_rug", "w": 600, "d": 1800, "h": 35, "z0": 0},
]
COLOURS = {
    "cream": "#F0E5D0", "oatmeal": "#E8DDCB", "off-white": "#F5F2EC", "coral": "#D9776A", "dusty rose": "#D4A59A",
    "dusty pink": "#D58E86", "rose pink": "#D07C8C", "soft pink": "#E3A3A0", "raspberry pink": "#C2527F",
    "peach": "#E9BCA6", "clay": "#CE8664", "terracotta": "#B5573F", "rust": "#B04E2A", "tomato red": "#C8503B",
    "brick red": "#B5402F", "wine red": "#97303A", "oxblood": "#601B1D", "plum": "#6B3A50", "orange": "#E26E34",
    "amber": "#D98A2B", "yellow": "#E3B04B", "ochre": "#C8953D", "ochre brown": "#B9803F", "sand": "#D9B27C",
    "oak": "#B98A55", "brown": "#7A4E35", "olive": "#73753C", "moss green": "#8A8A4A", "sage green": "#B4B795",
    "dark green": "#3F5E33", "light blue": "#9DBBD0", "blue": "#5B7FA8", "steel blue": "#3E5C7E", "navy": "#1F2D40",
    "grey": "#8C8C8C", "black": "#2E2624", "white": "#FFFFFF",
}  # fmt: skip
OWN, PICK, CC0 = "Own design, not a shop product", "Owner's pick", "CC0 model"


def _rgb(hx: str) -> tuple[int, ...]:
    return tuple(int(hx[i : i + 2], 16) for i in (1, 3, 5))


def colour_name(hx: str) -> str:
    """Nearest plain colour name (weighted RGB distance)."""
    r, g, b = _rgb(hx)

    def dist(other: str) -> float:
        r2, g2, b2 = _rgb(other)
        m = (r + r2) / 2
        return (2 + m / 256) * (r - r2) ** 2 + 4 * (g - g2) ** 2 + (2 + (255 - m) / 256) * (b - b2) ** 2

    return min(COLOURS, key=lambda n: dist(COLOURS[n]))


def builder_kinds() -> set[str]:
    src = (ROOT / "scripts/blender/decor_props.py").read_text(encoding="utf-8")
    return set(re.findall(r"^def (\w+)\(f, p, rng\)", src, re.MULTILINE))


def _piece(raw: dict, use: dict | None) -> dict | None:
    """A geometry.json item or prop -> a decor piece: `kind` (KINDS key), what it is built from, and who uses it.
    None for items that are not decor."""
    p = {**raw, **raw.get("prop", {})}
    t = raw.get("type", "")
    if "kind" not in p:
        if not (t in DECOR_ITEMS or t.startswith("plant")) or t == "styling":
            return None
        if t == "curtain":  # same builder as the prop
            p["kind"] = "curtain"
    kind = p.get("kind") or f"item:{'plant' if t == 'plant_floor' else t}"
    if p.get("kind") and kind not in builder_kinds():
        raise SystemExit(
            f"decor catalog: {p['id']} has kind {kind!r}, which scripts/blender/decor_props.py cannot build"
        )
    if kind == "wall_panel" and p["h"] < 60 and p["d"] > 100:
        kind = "shelf"
    if kind == "item:plant":
        p["asset"] = p.get("asset") or Path(json.loads(STYLE.read_text())["furniture_assets"]["plant"]["glb"]).stem
    if kind in ("item:rug", "item:rug_round"):  # tirol_main gives every library rug the same shag finish
        p["color"] = json.loads(STYLE.read_text())["materials"]["rug"]["color"]
    if kind in KINDS and len(KINDS[kind]) > 3:
        p["color"] = p.get("color") or KINDS[kind][3]
    keep = ("id", "type", "name", "kind", "center", "rotation_deg", "w", "d", "h", "z0", "asset", "features",
            *(f for f in PropFinish.model_fields if f != "kind"))  # fmt: skip
    return {"kind": kind, "spec": {k: p[k] for k in keep if p.get(k) is not None}, "use": use}


def decor_pieces() -> list[dict]:
    """Every decor piece placed in an option (items + lighting plan) or added by a trial."""
    out = []

    def add(raw: dict, status: str, variant: str, title: str = "") -> None:
        if piece := _piece(raw, {"status": status, "variant": variant, "title": title}):
            out.append(piece)

    for v in list_variants():
        geo = variant_geometry(apply_variant(load_variant(v)))
        for it in geo["items"]:
            add(it, "option", v)
        for e in geo.get("lighting", []):  # drawn at the library size (scripts/blender/light_fittings.py)
            if e["type"] in ("floor_lamp", "wall_light"):
                lib = LIBRARY[e["type"]]
                box = {"w": lib.w, "d": lib.d, "h": lib.h, "z0": lib.z0, "center": [0, 0], "rotation_deg": 0}
                add({"id": e["id"], "type": e["type"], "color": e.get("color"), **box}, "option", v)
    for name in list_trials():
        t = load_trial(name)
        geo, status = trial_geometry(t), "adopted" if t.adopted else "trial"
        own = {i.id for i in t.items}
        for it in geo["items"]:
            if it["id"] not in own:
                continue
            n = len(out)
            add(it, status, t.variant, t.title)
            if len(out) == n and it["type"] not in OWN_GLBS:
                raise SystemExit(f"decor catalog: trial {name} adds a {it['type']!r} item ({it['id']}): add the type to "
                                 "DECOR_ITEMS and KINDS in scripts/build_furniture_catalog.py")  # fmt: skip
        for p in geo["props"]:
            add(p, status, t.variant, t.title)
    used = {p["kind"] for p in out}
    out += [_piece({"center": [0, 0], "rotation_deg": 0, **s}, None) for s in SAMPLES if s["kind"] not in used]
    if idle := sorted(builder_kinds() - {p["spec"].get("kind") for p in out}):
        print(f"decor catalog: builders no option or trial uses (no card; add one to SAMPLES to show it): {idle}")
    return out


def _finish(p: dict) -> tuple:
    """(what must be equal, colours that may differ slightly) for two pieces to share a card."""
    s = p["spec"]
    if p["kind"] in WHOLE_SET:
        return (p["kind"],), ()
    exact = (p["kind"], s.get("asset"), s.get("surface"), s.get("pattern") or "plain", bool(s.get("fruit")))
    return exact, (s.get("color"), s.get("color2"), *(s.get("colors") or ()))


def _same_finish(a: dict, b: dict, tol: int = 8) -> bool:
    (ea, ca), (eb, cb) = _finish(a), _finish(b)
    if ea != eb or len(ca) != len(cb):
        return False
    return all(x == y or (x and y and max(abs(i - j) for i, j in zip(_rgb(x), _rgb(y), strict=True)) <= tol)
               for x, y in zip(ca, cb, strict=True))  # fmt: skip


def _usage(pieces: list[dict]) -> list[dict]:
    """Labels per option. An adopted trial counts as its option; what the option did not take over from it (it has
    no such piece) says so instead of claiming to be in the option."""
    uses = [p["use"] for p in pieces if p["use"]]
    in_option = {u["variant"] for u in uses if u["status"] == "option"}
    labels: dict[tuple, set] = {}
    in_trial = {u["variant"] for u in uses if u["status"] == "trial"}
    for u in uses:
        if u["status"] == "adopted" and u["variant"] in in_trial - in_option:
            continue  # still an open idea for that option
        n = u["variant"].removeprefix("optie_")
        if u["status"] == "option" or (u["status"] == "adopted" and u["variant"] in in_option):
            key = (0, f"In option {n}")
        elif u["status"] == "trial":
            key = (1, f"Trial for option {n}")
        else:
            key = (2, f"Tried for option {n}, not kept")
        labels.setdefault(key, set()).add(u["title"])
    if not labels:
        return [{"label": "Not used yet", "status": "unused", "title": ""}]
    return [{"label": lab, "status": ("option", "trial", "dropped")[o], "title": "; ".join(sorted(filter(None, t)))}
            for (o, lab), t in sorted(labels.items())]  # fmt: skip


def _size(specs: list[dict]) -> str:
    def span(k: str) -> str:
        v = sorted({round(s[k]) for s in specs})
        return f"{v[0]:,}" if v[0] == v[-1] else f"{v[0]:,}–{v[-1]:,}"

    return " × ".join(span(k) for k in ("w", "d", "h"))


def _image_colours(path: Path, n: int = 5) -> list[str]:
    """The n most common colours of a picture that are clearly different from each other."""
    with Image.open(path) as raw:
        im = raw.convert("RGB").resize((120, 120), Image.Resampling.BOX).quantize(32)
    pal, out = im.getpalette(), []
    for _, i in sorted(im.getcolors(), reverse=True):
        c = pal[i * 3 : i * 3 + 3]
        if all(math.dist(c, o) > 55 for o in out):
            out.append(c)
    return ["#{:02X}{:02X}{:02X}".format(*c) for c in out[:n]]


class _Code:
    """Top-level definitions of the Blender builder modules, to find what one builder depends on."""

    MODULES = ("decor_props", "furniture", "wall_art", "materials")

    def __init__(self) -> None:
        self.src: dict[str, str] = {}
        for m in self.MODULES:
            text = (ROOT / f"scripts/blender/{m}.py").read_text(encoding="utf-8")
            for node in ast.parse(text).body:
                names = [node.name] if isinstance(node, ast.FunctionDef | ast.ClassDef) else [
                    t.id for a in ([node] if isinstance(node, ast.Assign) else []) for t in a.targets
                    if isinstance(t, ast.Name)]  # fmt: skip
                for n in names:
                    if n != "BUILDERS":  # the registry names every builder
                        self.src[n] = self.src.get(n, "") + ast.get_source_segment(text, node)

    @cache  # noqa: B019 - one instance per run
    def closure(self, entry: str) -> str:
        """Source of `entry` and of every module-level name it uses, directly or not."""
        seen, todo = set(), [entry]
        while todo:
            if (n := todo.pop()) in seen or n not in self.src:
                continue
            seen.add(n)
            todo += re.findall(r"\w+", self.src[n])
        return "\n".join(self.src[n] for n in sorted(seen))


def _swatches(kind: str, s: dict, code: _Code) -> list[str]:
    if kind == "shag_rug" or s.get("surface") or kind == "rug":
        stem = {"shag_rug": "rug_shag_multi", "rug": "rug_stripes"}.get(kind) or next(
            p.stem for p in (ROOT / "assets/textures/trials").glob("*.jpg") if s["surface"] in p.stem)  # fmt: skip
        return _image_colours(ROOT / f"assets/textures/trials/{stem}.jpg")
    if kind == "lanterns":
        return PAPER
    if cols := [c for c in (s.get("color"), s.get("color2"), *(s.get("colors") or ())) if c]:
        return cols
    if kind.startswith("item:"):
        products = _products()
        return [products[kind[5:]]["colour"]["hex"]] if kind[5:] in products else []
    if kind not in code.src:
        return []
    source = code.src[kind] + (code.src["BOOKS"] if "BOOKS" in code.src[kind] else "")
    return list(dict.fromkeys(re.findall(r"#[0-9A-Fa-f]{6}", source)))[:6]


def _card_name(kind: str, s: dict) -> str:
    base = KINDS[kind][1] if kind in KINDS else kind.removeprefix("item:").replace("_", " ").capitalize()
    if s.get("surface"):
        return SURFACE_NAMES.get(s["surface"], s["surface"].replace("_", " ").capitalize())
    if kind == "item:plant":
        return PLANT_NAMES.get(s["asset"], s["asset"].replace("_", " ").capitalize())
    if (kind.startswith("item:") and kind != "item:floor_lamp") or kind in WHOLE_SET or kind in ("shag_rug", "rug"):
        return base
    if kind == "bowl" and s.get("fruit"):
        base = "Fruit bowl"
    if kind == "curtain" and s.get("color2"):
        base = "Striped curtain"
    if kind == "cushion":
        base = {"stripe": "Striped cushion", "check": "Checked cushion", "band": "Banded cushion"}.get(
            s.get("pattern"), base)  # fmt: skip
    cols = [c for c in (s.get("color"), s.get("color2"), *(s.get("colors") or ())) if c]
    names = list(dict.fromkeys(colour_name(c) for c in cols))
    if kind == "library":  # second colour = a shade darker inside
        names = names[:1]
    if kind in KINDS and KINDS[kind][0] == "Plants":
        return f"{base}, {names[0]} pot"
    return f"{base}, {', '.join(names[:-1]) + ' and ' + names[-1] if len(names) > 1 else names[0]}" if names else base


def _what(kind: str, s: dict) -> dict:
    """{what, url, shop_note, photo}: own design, the owner's pick (model/products/) or a CC0 model."""
    if kind == "item:plant":
        manifest = json.loads((ROOT / "assets/furniture/manifest.json").read_text())
        if s["asset"] not in manifest["models"]:
            raise SystemExit(f"decor catalog: plant model {s['asset']!r} is not in assets/furniture/manifest.json")
        source = re.match(r"(\w+ \w+) CC0", manifest["note"])
        licence = re.search(r"https://\S+?/license", manifest["note"])
        return {"what": f"{CC0} ({source[1]})" if source else CC0, "url": licence[0] if licence else "",
                "link": "Licence"}  # fmt: skip
    key = {"art:colour_block": "wall_art"}.get(kind, kind.removeprefix("item:") if kind.startswith("item:") else "")
    p = _products().get(key)
    if not p or p.get("status") != "owner_pick":
        return {"what": OWN, "url": "", "link": ""}
    return {"what": PICK, "url": p.get("url", ""), "link": "Open the shop page ↗", "product_id": p["id"],
            "note": "" if p.get("url") else "No shop found yet",
            "photo": p["photos"][0]["path"] if p.get("photos") else ""}  # fmt: skip


def _art_cards(pieces: list[dict]) -> list[dict]:
    """One card per artwork of assets/art/*/manifest.json (hung as canvas or inside a `framed` prop); the
    colour-block panels are one group."""
    by_art: dict[str, list[dict]] = {}
    for p in pieces:
        if p["kind"] in ("item:wall_art", "framed"):
            if not (art := p["spec"].get("art")):
                raise SystemExit(f"decor catalog: {p['spec']['id']} names no artwork (`art`)")
            by_art.setdefault(art, []).append(p)
    cards = []
    for f in sorted((ROOT / "assets/art").glob("*/manifest.json")):
        m = json.loads(f.read_text())
        if m["set"] == "colour_block":
            used = [p for k in m["pieces"] for p in by_art.pop(f"{m['set']}/{k}", [])]
            w, h = m["group_mm"]
            cards.append({
                "key": "art_colour_block", "name": "Colour-block panels, group of nine", "kinds": ["item:wall_art"],
                "size": f"{w:,} × {m['depth_mm']} × {h:,}", "img": "decor/art_colour_block.jpg",
                "swatches": [p["color"] for p in m["pieces"].values()], "usage": _usage(used),
                **_what("art:colour_block", {}),
            })  # fmt: skip
            continue
        for k, a in m["pieces"].items():
            used = by_art.pop(f"{m['set']}/{k}", [])
            plain = [p["spec"] for p in used if p["kind"] != "framed"]
            framed = [p["spec"] for p in used if p["kind"] == "framed"]
            size = f"{a['w_mm']:,} × {m['depth_mm']} × {a['h_mm']:,}"
            if used:
                size = _size(plain) if plain else _size(framed) + ", framed"
            cards.append({
                "key": f"art_{m['set']}_{k}", "name": a["name"], "size": size, "img": a["image"],
                "kinds": sorted({p["kind"] for p in used}), "swatches": _image_colours(ROOT / a["image"]),
                "usage": _usage(used), **_what("", {}),
            })  # fmt: skip
    if by_art:
        raise SystemExit(f"decor catalog: artworks without a manifest entry: {sorted(by_art)}")
    return [{**c, "group": "Art"} for c in cards]


def _job(kind: str, rep: dict, cluster: list[dict]) -> dict:
    """What render_catalog_decor.py needs: the piece at the origin, front towards the camera."""
    spec = rep["spec"]
    stage = KINDS[kind][2] if kind in KINDS else (
        "wall" if kind in WALL_PROPS else "table" if spec.get("z0", 0) > 300 else "floor")  # fmt: skip
    group = [rep]
    if kind in WHOLE_SET:
        group += [p for p in cluster if p is not rep and p["use"] == rep["use"]
                  and p["spec"].get("rotation_deg") == spec.get("rotation_deg")]  # fmt: skip
    (x0, y0), a = spec["center"], math.radians(spec.get("rotation_deg", 0))
    parts = []
    for p in group:
        s = {k: v for k, v in p["spec"].items() if k not in ("name", "kind")}
        dx, dy = s["center"][0] - x0, s["center"][1] - y0
        s["center"] = [round(dx * math.cos(a) + dy * math.sin(a), 1), round(dy * math.cos(a) - dx * math.sin(a), 1)]
        s["rotation_deg"] = 0
        s["z0"] = s.get("z0", 0) if stage in ("wall", "wall_floor", "window", "hang", "shelf", "bench", "seat") else 0
        if not kind.startswith("item:"):
            s["kind"] = p["spec"]["kind"]
        parts.append(s)
    return {"stage": stage, "glow": GLOW.get(kind), "parts": parts}


def decor_cards() -> list[dict]:
    """The decor section: one card per distinct piece, grouped, with usage, size, colours and its picture."""
    pieces = decor_pieces()
    cards, code = _art_cards(pieces), _Code()
    clusters: list[list[dict]] = []
    for p in pieces:
        if p["kind"] in ("item:wall_art", "framed"):
            continue
        for c in clusters:
            if _same_finish(c[0], p):
                c.append(p)
                break
        else:
            clusters.append([p])
    rank = {"option": 0, "adopted": 1, "trial": 1}
    for c in clusters:
        kind = c[0]["kind"]
        # pictured: the biggest one, of an option if there is one
        rep = min(c, key=lambda p: (rank[p["use"]["status"]] if p["use"] else 0,
                                    -p["spec"]["w"] * p["spec"]["h"], -p["spec"]["d"]))  # fmt: skip
        s = rep["spec"]
        finish = [s.get("asset"), s.get("surface"), s.get("pattern") if s.get("pattern") != "plain" else None,
                  "fruit" if s.get("fruit") else None,
                  *(x.lstrip("#").lower() for x in (s.get("color"), s.get("color2"), *(s.get("colors") or ())) if x)]  # fmt: skip
        key = "_".join([kind.replace("item:", ""), *(x for x in finish if x and kind not in WHOLE_SET)])
        if kind.startswith("item:rug"):
            key = f"library_{kind[5:]}"
        cards.append({
            "key": key, "group": KINDS[kind][0] if kind in KINDS else NEW_GROUP, "kinds": [c[0]["spec"].get("kind", kind)],
            "name": _card_name(kind, s), "size": _size([p["spec"] for p in c]) + (", per stack" if kind == "curtain" else ""), "img": f"decor/{key}.jpg",
            "swatches": _swatches(kind, s, code) if kind not in WHOLE_SET else sorted({p["spec"]["color"] for p in c}),
            "usage": _usage(c), **_what(kind, s), "job": _job(kind, rep, c),
        })  # fmt: skip
        if kind not in KINDS:
            print(f"decor catalog: new kind {kind!r} shown under {NEW_GROUP!r}; give it a name and stage in KINDS")
    keys = [c["key"] for c in cards]
    if dup := sorted({k for k in keys if keys.count(k) > 1}):
        raise SystemExit(f"decor catalog: two cards with the same key: {dup}")
    order = list(KINDS)
    at = lambda c: order.index(c["kinds"][0]) if c["group"] != "Art" and c["kinds"][0] in order else len(order)
    return sorted(cards, key=lambda c: (GROUPS.index(c["group"]), at(c) if c["group"] != "Art" else 0))


def _job_stamp(job: dict, code: _Code) -> str:
    """Hash of everything one decor picture depends on: its job, the studio script, the code of its builder (only the
    functions it reaches, so a new builder does not re-render the rest) and the textures / model it loads."""
    h = hashlib.sha256(json.dumps(job, sort_keys=True).encode() + DECOR_SCRIPT.read_bytes())
    h.update(code.closure("StyledItemFrame").encode())
    part = job["parts"][0]
    if part.get("kind"):
        source = code.closure(part["kind"])
        h.update(source.encode())
        for tex in sorted((ROOT / "assets/textures/trials").glob("*.jpg")):
            if tex.stem in source:
                h.update(tex.read_bytes())
    elif part.get("asset"):
        h.update(code.closure("try_import_glb").encode())
        h.update((ROOT / f"assets/furniture/{part['asset']}.glb").read_bytes())
    elif part["type"] in ("floor_lamp", "wall_light"):
        h.update(code.closure(f"build_{part['type']}").encode())
    else:  # drawn by the style (rugs, hanging plant)
        h.update(code.closure("build_styled_item").encode() + STYLE.read_bytes())
        h.update((ROOT / json.loads(STYLE.read_text())["materials"]["rug"]["texture"]).read_bytes())
    return h.hexdigest()


def render_decor(force: bool) -> None:
    """One picture per decor card without an artwork jpg; only those whose inputs changed (decor/render_inputs.json)."""
    DECOR.mkdir(parents=True, exist_ok=True)
    stamp_file, code = DECOR / "render_inputs.json", _Code()
    stamps = json.loads(stamp_file.read_text()) if stamp_file.exists() else {}
    jobs = {c["key"]: c["job"] for c in decor_cards() if "job" in c}
    want = {k: _job_stamp(j, code) for k, j in jobs.items()}
    todo = [k for k in jobs if force or stamps.get(k) != want[k] or not (DECOR / f"{k}.jpg").exists()]
    print(f"decor pictures: {len(todo)} to render, {len(jobs) - len(todo)} up to date")
    for i in range(0, len(todo), 12):  # in batches: other Blender jobs get their turn in the queue
        batch = todo[i : i + 12]
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "jobs.json"
            spec.write_text(json.dumps([{"out": f"{tmp}/{k}.jpg", **jobs[k]} for k in batch]))
            cmd = [find_blender(), "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(DECOR_SCRIPT),
                   "--", str(spec)]  # fmt: skip
            with render_queue.render_slot("furniture_catalog decor", root=ROOT):
                r = subprocess.run(cmd, capture_output=True, text=True, check=False)
            print("\n".join(x for x in r.stdout.splitlines() if x.startswith(("decor picture", "[furniture]"))))
            if r.returncode:
                raise SystemExit(f"decor render failed:\n{(r.stdout + r.stderr)[-3000:]}")
            for k in batch:
                shutil.move(f"{tmp}/{k}.jpg", DECOR / f"{k}.jpg")
                stamps[k] = want[k]
        stamp_file.write_text(json.dumps({k: v for k, v in sorted(stamps.items()) if k in jobs}, indent=2) + "\n")
    for p in DECOR.glob("*.jpg"):  # pieces that no longer exist
        if p.stem not in jobs and p.stem != "art_colour_block":
            p.unlink()
            print(f"removed {p.name}: no such decor piece any more")


def _colour_block_group() -> None:
    """decor/art_colour_block.jpg: the nine panel jpgs laid out as they hang (manifest centres, y up)."""
    m = json.loads((ROOT / "assets/art/colour_block/manifest.json").read_text())
    scale, pad, ss = 0.45, 120, 2
    w, h = m["group_mm"]
    im = Image.new("RGB", tuple(round((v + 2 * pad) * scale * ss) for v in (w, h)), "#DDD5C8")
    for p in m["pieces"].values():
        size = (round(p["w_mm"] * scale * ss), round(p["h_mm"] * scale * ss))
        with Image.open(ROOT / p["image"]) as raw:
            art = raw.convert("RGB").resize(size)
        mask = Image.new("L", size, 0 if p["shape"] == "round" else 255)
        if p["shape"] == "round":
            ImageDraw.Draw(mask).ellipse((0, 0, size[0] - 1, size[1] - 1), fill=255)
        cx, cy = p["centre_mm"]
        at = (round((cx + pad) * scale * ss - size[0] / 2), round((h - cy + pad) * scale * ss - size[1] / 2))
        im.paste(art, at, mask)
    DECOR.mkdir(parents=True, exist_ok=True)
    im.resize((im.width // ss, im.height // ss), Image.Resampling.LANCZOS).save(
        DECOR / "art_colour_block.jpg", quality=88
    )


def decor_section() -> list[dict]:
    """The page's data: [{group, cards}], pictures as paths (inlined by `_inline`)."""
    _colour_block_group()
    cards = decor_cards()
    for c in cards:
        c.pop("job", None)
        c.pop("kinds")
        if not (ROOT / c["img"]).exists() and not (OUT / c["img"]).exists():
            print(f"WARNING no picture yet for decor piece {c['key']}: run without --no-render")
            c["img"] = ""
    return [{"group": g, "cards": cs} for g in GROUPS if (cs := [c for c in cards if c["group"] == g])]


def _inline(v):
    """Image paths (photos/…, renders/…) -> data: URIs. The claude.ai viewer does not load the artifact's own image
    files by relative path, so the page carries its images inline (~2 MB; the files stay on disk too)."""
    if isinstance(v, dict):
        return {k: _inline(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_inline(x) for x in v]
    if isinstance(v, str) and v.startswith(("decor/", "assets/art/", "data/products/")):  # small pictures of the cards
        src = (OUT if v.startswith("decor/") else ROOT) / v
        if not src.exists():
            raise SystemExit(
                f"furniture catalog: missing image {src} (run scripts/build_furniture_catalog.py without --no-render)"
            )
        with Image.open(src) as raw:
            im = raw.convert("RGB")
        im.thumbnail((CARD_PX, CARD_PX), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=78, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    if isinstance(v, str) and v.startswith(("photos/", "renders/")):
        src = OUT / v
        if not src.exists():
            raise SystemExit(
                f"furniture catalog: missing render/photo {src} "
                "(run scripts/build_furniture_catalog.py without --no-render to generate renders)"
            )
        mime = "image/png" if v.endswith(".png") else "image/jpeg"
        return f"data:{mime};base64," + base64.b64encode(src.read_bytes()).decode()
    return v


def page() -> Path:
    data = _inline({"px_per_m": PX_PER_M, "items": items(), "materials": materials(), "decor": decor_section()})
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    out = OUT / "index.html"
    updated = f"Updated {date.today():%-d %B %Y}"  # build date (local)
    out.write_text(TEMPLATE.read_text().replace("/*DATA*/null", blob).replace("__UPDATED__", updated))
    print(f"wrote {out.relative_to(ROOT)} ({len(data['items'])} items, {len(data['materials'])} materials, "
          f"{sum(len(g['cards']) for g in data['decor'])} decor cards, {out.stat().st_size / 1e6:.1f} MB)")  # fmt: skip
    for g in data["decor"]:
        print(f"  {g['group']}: {len(g['cards'])}")
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--no-render" not in a:
        if "--decor" not in a:
            render(force="--force" in a)
        render_decor(force="--force" in a)
    page()
