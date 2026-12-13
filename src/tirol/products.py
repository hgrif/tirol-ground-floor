"""Product registry: the real furniture and materials the owner picked (or is considering), as data.

One file per product in `model/products/<id>.json`. A product records where it comes from (retailer, URL, article
number, price, date), its listed vs estimated dimensions, its colour, how it is modelled in 3D, and its photos. Each
photo carries a view tag (front / three_quarter / side / back / top / detail) and its provenance (owner upload,
product page, reverse image search), so later steps can pick the photo that matches a camera angle.

Items in a variant are linked to a product by their library type (`library_keys`), or implicitly when another item's
builder draws the product (`implied_by`, a type prefix: every `dining_table*` gets Cubu chairs). Everything else in a
variant is *generic*: a procedural shape or a style stand-in GLB (`furniture_assets`), not a real product.

    uv run tirol products                         registry check (errors exit 1; warnings listed)
    uv run tirol products <variant>               which items are real products, which are generic / stand-ins
    uv run tirol products angles <id>             view coverage + reverse-image-search links for more angles
    uv run tirol products add-photo <id> <file|url> --view three_quarter [--context cutout] [--source-url U]
                                                  [--image-url U] [--method reverse_image_search] [--note ...]
"""

from __future__ import annotations

import ast
import json
import math
import os
import re
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field

from tirol.plan import ROOT

PRODUCTS_DIR = ROOT / "model" / "products"
PHOTO_DIR = ROOT / "data" / "products"  # photos added with `add-photo` (raw inputs: never edited afterwards)

KINDS = ("furniture", "material", "lighting")  # lighting: fittings used by model/lighting/<v>.json (`product`)
STATUSES = ("owner_pick", "candidate", "rejected")
VIEWS = ("front", "three_quarter", "side", "back", "top", "detail")
CONTEXTS = ("cutout", "in_situ")
METHODS = ("owner_upload", "product_page", "reverse_image_search", "manufacturer_cad")
MODEL_KINDS = ("procedural", "manufacturer_glb", "stand_in", "texture", "none")
DIM_TOLERANCE_MM = 20

# camera-to-item angle (deg, 0 = camera straight in front of the item) -> preferred photo views, best first
_VIEW_PREFERENCE = (
    (30.0, ("front", "three_quarter", "side")),
    (70.0, ("three_quarter", "front", "side")),
    (115.0, ("side", "three_quarter", "front")),
    (180.1, ("back", "side", "three_quarter")),
)


class Photo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    view: str
    context: str = "cutout"
    method: str = "owner_upload"
    source_url: str = ""  # page the photo was found on
    image_url: str = ""  # direct URL of the image itself (enables reverse image search by URL)
    retrieved: str = ""
    note: str = ""

    def file(self, root: Path = ROOT) -> Path:
        return root / self.path


class Product(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_ref: str | None = Field(default=None, alias="$schema", exclude=True)
    id: str
    name: str
    kind: str = "furniture"
    status: str = "owner_pick"
    picked: str = ""
    brand: str = ""
    retailer: str = ""
    article: str = ""
    url: str = ""
    price_eur: float | None = None
    retrieved: str = ""
    library_keys: list[str] = Field(default_factory=list)
    implied_by: list[str] = Field(default_factory=list)
    style_material: str = ""
    dimensions_mm: dict = Field(default_factory=dict)  # {"listed": {...}, "estimated": {...}, "source": "..."}
    colour: dict = Field(default_factory=dict)  # {"name", "hex", "source"}
    model3d: dict = Field(default_factory=dict)  # {"kind", "builder", "glb", "note"}
    photos: list[Photo] = Field(default_factory=list)
    notes: str = ""
    path: Path | None = Field(default=None, exclude=True)

    @property
    def label(self) -> str:
        who = self.brand or self.retailer
        return f"{who} '{self.name}'" if who else self.name

    def matches(self, item: dict) -> str:
        """'direct' if the item *is* this product, 'implied' if its builder draws it, '' otherwise."""
        t = str(item.get("type", ""))
        if t in self.library_keys:
            return "direct"
        if any(t.startswith(p) for p in self.implied_by) and not item.get("own_chairs"):
            return "implied"
        return ""


def load_product(path: Path) -> Product:
    d = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(d, dict):
        raise TypeError(f"{path}: expected a JSON object")
    if "path" in d:
        raise ValueError(f"{path}: unexpected field 'path' in product JSON")
    return Product.model_validate(d).model_copy(update={"path": path})


def load_products(directory: Path = PRODUCTS_DIR) -> dict[str, Product]:
    return {p.stem: load_product(p) for p in sorted(directory.glob("*.json")) if not p.name.endswith(".schema.json")}


def active(products: dict[str, Product]) -> list[Product]:
    return [p for p in products.values() if p.status == "owner_pick"]


# ---------------------------------------------------------------- validation


def _builder_exists(src: Path, func: str, _seen: set[Path] | None = None) -> bool:
    """True when `func` is defined in `src` or re-exported from a sibling Python module."""
    resolved = src.resolve()
    seen = _seen if _seen is not None else set()
    if resolved in seen or not src.is_file():
        return False
    seen.add(resolved)
    try:
        tree = ast.parse(src.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return False
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func:
            return True
    for node in tree.body:
        if not isinstance(node, ast.ImportFrom) or not node.module:
            continue
        for alias in node.names:
            exported = alias.asname or alias.name
            if exported != func and alias.name != "*":
                continue
            target_name = func if alias.name == "*" else alias.name
            mod_rel = Path(*node.module.split("."))
            for cand in (src.parent / f"{mod_rel}.py", src.parent / mod_rel / "__init__.py"):
                if cand.is_file() and _builder_exists(cand, target_name, seen):
                    return True
    return False


def check_product(p: Product, root: Path = ROOT) -> tuple[list[str], list[str]]:
    """(errors, warnings) for one product."""
    from tirol.design.library import LIBRARY

    err: list[str] = []
    warn: list[str] = []
    if p.path is not None and p.path.stem != p.id:
        err.append(f"id '{p.id}' != file name '{p.path.stem}'")
    if p.kind not in KINDS:
        err.append(f"kind '{p.kind}' not in {KINDS}")
    if p.status not in STATUSES:
        err.append(f"status '{p.status}' not in {STATUSES}")
    if not (p.url or p.article):
        warn.append("no source: neither url nor article number")
    for k in p.library_keys:
        if k not in LIBRARY:
            err.append(f"library key '{k}' not in src/tirol/design/library.py")
    if p.kind == "furniture" and not (p.library_keys or p.implied_by):
        warn.append("furniture product without library_keys / implied_by: no variant item can use it")
    if p.kind == "material" and not p.style_material:
        warn.append("material product without style_material")
    mk = (p.model3d or {}).get("kind", "none")
    if mk not in MODEL_KINDS:
        err.append(f"model3d.kind '{mk}' not in {MODEL_KINDS}")
    builder = (p.model3d or {}).get("builder", "")
    if builder:
        fpath, _, func = builder.partition(":")
        src = root / fpath
        if not src.is_file() or (func and not _builder_exists(src, func)):
            err.append(f"model3d.builder '{builder}' not found")
    glb = (p.model3d or {}).get("glb", "")
    if glb and not (root / glb).is_file():
        warn.append(f"model3d.glb missing: {glb}")
    if not p.photos:
        warn.append("no photos")
    for ph in p.photos:
        if ph.view not in VIEWS:
            err.append(f"photo {ph.path}: view '{ph.view}' not in {VIEWS}")
        if ph.context not in CONTEXTS:
            err.append(f"photo {ph.path}: context '{ph.context}' not in {CONTEXTS}")
        if ph.method not in METHODS:
            err.append(f"photo {ph.path}: method '{ph.method}' not in {METHODS}")
        if not ph.file(root).is_file():
            warn.append(f"photo missing on disk (untracked or not yet added?): {ph.path}")
    listed = (p.dimensions_mm or {}).get("listed") or {}
    for k in p.library_keys:
        lib = LIBRARY.get(k)
        if lib is None or not all(x in listed for x in ("w", "d", "h")):
            continue
        a = sorted((listed["w"], listed["d"]))  # footprints compared orientation-free (Fat Joe is modelled w/d swapped)
        b = sorted((lib.w, lib.d))
        off = max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(listed["h"] - lib.h))
        if off > DIM_TOLERANCE_MM:
            warn.append(
                f"library '{k}' {lib.w}x{lib.d}x{lib.h} differs from listed "
                f"{listed['w']}x{listed['d']}x{listed['h']} by {off:.0f} mm"
            )
    views = {ph.view for ph in p.photos}
    if p.kind == "furniture" and p.photos and not views & {"three_quarter", "side", "back"}:
        warn.append("only one angle (front): add three_quarter / side / back photos (`tirol products angles`)")
    return err, warn


def check_all(products: dict[str, Product] | None = None, root: Path = ROOT) -> tuple[list[str], list[str]]:
    products = load_products(root / "model" / "products") if products is None else products
    errors: list[str] = []
    warnings: list[str] = []
    keys: dict[str, str] = {}
    for p in products.values():
        e, w = check_product(p, root)
        errors += [f"{p.id}: {m}" for m in e]
        warnings += [f"{p.id}: {m}" for m in w]
        if p.status != "owner_pick":
            continue
        for k in p.library_keys:
            if k in keys:
                errors.append(f"{p.id}: library key '{k}' already claimed by picked product '{keys[k]}'")
            keys[k] = p.id
    return errors, warnings


# ---------------------------------------------------------------- variants


def _dims_label(p: Product) -> str:
    est = (p.dimensions_mm or {}).get("estimated") or {}
    if (p.dimensions_mm or {}).get("listed"):
        return "listed" + (f" (+ estimated {', '.join(est)})" if est else "")
    # no shop listing (e.g. a product known only from a photo)
    return f"estimated only ({', '.join(est)})" if est else "unknown"


def product_for_item(item: dict, products: list[Product]) -> Product | None:
    """The picked product this item *is* (library type match); implied products are handled per variant."""
    return next((p for p in products if p.matches(item) == "direct"), None)


def implied_products(items: list[dict], products: list[Product]) -> list[tuple[Product, dict]]:
    """(product, host item) for products a builder draws on top of an item (chairs around a table). Skipped when the
    variant places that product itself (the table then has its own chairs, as in the Blender/Pascal rule)."""
    direct = {p.id for it in items for p in products if p.matches(it) == "direct"}
    return [(p, it) for it in items for p in products if p.id not in direct and p.matches(it) == "implied"]


def variant_report(geo: dict, products: dict[str, Product], style: dict | None = None) -> list[dict]:
    """One row per item type in a variant: real product (direct / implied) or generic (stand-in GLB / procedural)."""
    picks = [p for p in active(products) if p.kind == "furniture"]
    assets = (style or {}).get("furniture_assets") or {}
    items = [it for it in geo.get("items", []) if not str(it.get("type", "")).startswith("person_")]
    rows: dict[str, dict] = {}
    for it in items:
        t = str(it.get("type", ""))
        p = product_for_item(it, picks)
        row = rows.setdefault(t, {"type": t, "count": 0, "product": "", "how": "", "model": "", "dims": ""})
        row["count"] += 1
        if p is not None:
            row.update(product=p.id, how="direct", model=(p.model3d or {}).get("kind", "none"), dims=_dims_label(p))
        else:
            row.update(model="stand_in GLB" if t in assets else "procedural", dims="library")
    for p, host in implied_products(items, picks):
        key = f"+ {p.id} via {host.get('type')}"
        row = rows.setdefault(key, {"type": key, "count": 0, "product": p.id, "how": "implied", "dims": _dims_label(p)})
        row["count"] += 1
        row["model"] = (p.model3d or {}).get("kind", "none")
    return sorted(rows.values(), key=lambda r: (r["product"] == "", r["type"]))


# ---------------------------------------------------------------- photo choice per camera


def front_vector(item: dict) -> tuple[float, float]:
    """Plan direction the item's front faces (local -y rotated by rotation_deg, counter-clockwise)."""
    r = math.radians(float(item.get("rotation_deg", 0.0)))
    return math.sin(r), -math.cos(r)


def view_angle(item: dict, cam_xy: tuple[float, float]) -> float:
    """Angle (deg, 0..180) between the item's front and the direction to the camera."""
    cx, cy = item["center"][:2]
    vx, vy = cam_xy[0] - cx, cam_xy[1] - cy
    n = math.hypot(vx, vy)
    if n < 1e-6:
        return 0.0
    fx, fy = front_vector(item)
    return math.degrees(math.acos(max(-1.0, min(1.0, (fx * vx + fy * vy) / n))))


def choose_photo(p: Product, angle_deg: float | None, root: Path = ROOT) -> Photo | None:
    """Best existing photo for a camera seeing the product at `angle_deg` (None = no angle known -> front)."""
    photos = [ph for ph in p.photos if ph.file(root).is_file()]
    if not photos:
        return None
    prefs: tuple[str, ...] = ("front", "three_quarter", "side")
    if angle_deg is not None:
        for limit, order in _VIEW_PREFERENCE:
            if angle_deg < limit:
                prefs = order
                break

    def rank(ph: Photo) -> tuple[int, int]:
        v = prefs.index(ph.view) if ph.view in prefs else len(prefs) + (ph.view == "detail")
        return v, 0 if ph.context == "cutout" else 1

    return min(photos, key=rank)


# ---------------------------------------------------------------- more angles


def lens_links(image_url: str) -> dict[str, str]:
    q = quote(image_url, safe="")
    return {
        "google_lens": f"https://lens.google.com/uploadbyurl?url={q}",
        "bing_visual": f"https://www.bing.com/images/search?view=detailv2&iss=sbi&q=imgurl:{q}",
        "tineye": f"https://tineye.com/search?url={q}",
    }


def angles_report(p: Product, root: Path = ROOT) -> str:
    have = {v: [ph for ph in p.photos if ph.view == v] for v in VIEWS}
    lines = [f"{p.id}: {p.label}"]
    lines.append("  views: " + ", ".join(f"{v} {'x' * len(have[v]) or '-'}" for v in VIEWS))
    missing = [v for v in ("front", "three_quarter", "side", "back") if not have[v]]
    if missing:
        lines.append(f"  missing: {', '.join(missing)}")
    if p.url:
        lines.append(f"  - product page (gallery usually has front/side/back/detail): {p.url}")
    urls = [ph.image_url for ph in p.photos if ph.image_url]
    if urls:
        lines.append("  - reverse image search on a known image URL (finds other shops/listings of the same product):")
        for u in urls[:3]:
            for name, link in lens_links(u).items():
                lines.append(f"     {name:<12} {link}")
    else:
        local = [ph.path for ph in p.photos if ph.file(root).is_file()]
        lines.append(
            "  - no image URL recorded: upload a local photo at https://lens.google.com (camera icon)"
            + (f", e.g. {local[0]}" if local else "")
        )
    q = quote(" ".join(x for x in (p.brand or p.retailer, p.name) if x))
    lines.append(f"  - image search by name: https://www.google.com/search?tbm=isch&q={q}")
    lines.append(
        f"  then: uv run tirol products add-photo {p.id} <file|url> --view <{'|'.join(VIEWS)}> "
        "--method reverse_image_search --source-url <page>"
    )
    return "\n".join(lines)


def add_photo(
    p: Product,
    src: str,
    view: str,
    *,
    context: str = "cutout",
    method: str = "owner_upload",
    source_url: str = "",
    image_url: str = "",
    note: str = "",
    root: Path = ROOT,
) -> Photo:
    """Copy (or download) a photo into data/products/<id>/ and append it to the product file."""
    if view not in VIEWS or context not in CONTEXTS or method not in METHODS:
        raise ValueError(f"view in {VIEWS}, context in {CONTEXTS}, method in {METHODS}")
    if p.path is None:
        raise ValueError(f"product '{p.id}' has no file path; cannot record photo")
    dest_dir = root / "data" / "products" / p.id
    dest_dir.mkdir(parents=True, exist_ok=True)
    is_url = src.startswith(("http://", "https://"))
    ext = Path(src.split("?")[0]).suffix.lower() or ".jpg"
    if ext not in (".jpg", ".jpeg", ".png", ".webp", ".avif", ".heic"):
        ext = ".jpg"
    max_n = 0
    for existing in dest_dir.iterdir():
        m = re.match(r"^(\d+)_", existing.name)
        if m:
            max_n = max(max_n, int(m.group(1)))
    n = max_n + 1
    dest = dest_dir / f"{n:02d}_{view}{ext}"
    while dest.exists():
        n += 1
        dest = dest_dir / f"{n:02d}_{view}{ext}"
    if is_url:
        import urllib.request

        req = urllib.request.Request(src, headers={"User-Agent": "tirol-products/1.0"})
        fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp", dir=dest_dir)
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as f, urllib.request.urlopen(req, timeout=30) as r:
                shutil.copyfileobj(r, f)
            os.replace(tmp_path, dest)
        except BaseException:
            tmp_path.unlink(missing_ok=True)
            raise
        image_url = image_url or src
    else:
        shutil.copyfile(Path(src).expanduser(), dest)
    ph = Photo(
        path=str(dest.relative_to(root)),
        view=view,
        context=context,
        method=method,
        source_url=source_url,
        image_url=image_url,
        retrieved=date.today().isoformat(),
        note=note,
    )
    d = json.loads(p.path.read_text(encoding="utf-8"))
    d.setdefault("photos", []).append({k: v for k, v in ph.model_dump().items() if v != ""})
    p.path.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    p.photos.append(ph)
    return ph


# ---------------------------------------------------------------- CLI


def _print_variant(name: str) -> int:
    from tirol.paths import outputs

    out = outputs(name)
    if not out.geometry.is_file():
        raise SystemExit(f"no {out.geometry.relative_to(ROOT)}: run `uv run tirol render-variant {name}` first")
    geo = json.loads(out.geometry.read_text())
    style_path = ROOT / "model" / "styles" / "tirol_main.json"
    style = json.loads(style_path.read_text()) if style_path.is_file() else {}
    rows = variant_report(geo, load_products(), style)
    w = max(30, max((len(r["type"]) + 2 for r in rows), default=30))
    pw = max(20, max((len(r["product"]) + 2 for r in rows), default=20))
    print(f"{'item type':<{w}}{'n':>3}  {'product':<{pw}}{'link':<9}{'3D model':<14}dimensions")
    for r in rows:
        print(
            f"{r['type']:<{w}}{r['count']:>3}  {r['product'] or '-':<{pw}}{r['how'] or '-':<9}{r['model']:<14}"
            f"{r['dims']}"
        )
    n_real = sum(1 for r in rows if r["product"])
    print(f"{n_real} of {len(rows)} item types are real products (tirol_main stand-ins: generic GLBs)")
    return 0


def main(argv: list[str]) -> int:
    import argparse

    usage = "usage: tirol products [<variant> | angles [<id> ...] | add-photo <id> <file|url> --view <view> ...]"
    if argv and argv[0] in ("-h", "--help"):
        print(usage)
        return 0
    if argv and argv[0] == "angles":
        products = load_products()
        ids = argv[1:] or [p.id for p in active(products) if p.kind == "furniture"]
        for i in ids:
            if i not in products:
                raise SystemExit(f"unknown product '{i}' (model/products/)")
            print(angles_report(products[i]))
        return 0
    if argv and argv[0] == "add-photo":
        ap = argparse.ArgumentParser(prog="tirol products add-photo")
        ap.add_argument("id")
        ap.add_argument("src", help="local file or http(s) URL of the image")
        ap.add_argument("--view", required=True, choices=VIEWS)
        ap.add_argument("--context", default="cutout", choices=CONTEXTS)
        ap.add_argument("--method", default="owner_upload", choices=METHODS)
        ap.add_argument("--source-url", default="")
        ap.add_argument("--image-url", default="")
        ap.add_argument("--note", default="")
        a = ap.parse_args(argv[1:])
        products = load_products()
        if a.id not in products:
            raise SystemExit(f"unknown product '{a.id}' (model/products/)")
        ph = add_photo(
            products[a.id],
            a.src,
            a.view,
            context=a.context,
            method=a.method,
            source_url=a.source_url,
            image_url=a.image_url,
            note=a.note,
        )
        print(f"added {ph.path} ({ph.view}, {ph.context}, {ph.method}) to model/products/{a.id}.json")
        return 0
    if argv:
        if argv[0].startswith("-"):
            raise SystemExit(f"unknown option: {argv[0]}\n{usage}")
        if len(argv) > 1:
            raise SystemExit(f"unexpected arguments: {' '.join(argv[1:])}\n{usage}")
        return _print_variant(argv[0])
    products = load_products()
    errors, warnings = check_all(products)
    for p in products.values():
        views = ",".join(sorted({ph.view for ph in p.photos})) or "-"
        print(f"{p.id:<22}{p.status:<12}{p.kind:<10}{(p.model3d or {}).get('kind', 'none'):<18}{views:<28}{p.label}")
    for w in warnings:
        print(f"  warn  {w}")
    for e in errors:
        print(f"  ERROR {e}")
    print(f"{len(products)} product(s): {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
