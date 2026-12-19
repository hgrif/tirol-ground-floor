"""Discussion sheets: owner sketch next to the Blender top-down render, with matching numbered markers.

    uv run python scripts/variant_discussion.py            # all sheets in docs/figures/variant_discussion/markers.json
    uv run python scripts/variant_discussion.py optie_2    # one sheet

Input:  docs/figures/variant_discussion/markers.json (sketch crop + markers per sheet),
        derived/<name>/views/neutral/top_ortho.png + geometry.json (run scripts/blender/run.py --variant first).
Output: docs/figures/variant_discussion/<name>.png

Sketch marker positions are pixel coordinates in the cropped sketch. They are labels for discussion only and are
never used as dimensions (CLAUDE.md core principle). Render markers are placed from geometry ids or plan mm, using
the same orthographic framing as scripts/blender/build_model.py (centre of the footprint bounds, ortho_scale =
1.06 × the larger side, image height 2000 px).
"""

from __future__ import annotations

import itertools
import json
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from tirol import render_store
from tirol.paths import BASE_NAME, outputs

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "docs/figures/variant_discussion"
SPEC = FIG / "markers.json"

PANEL_H = 1500
MARGIN = 40
RED = (205, 30, 45)
ORANGE = (235, 120, 0)
INK = (25, 25, 30)
GREY = (110, 110, 120)
FONT_PATHS = ["/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf", "DejaVuSans.ttf"]


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for p in FONT_PATHS:
        try:
            return ImageFont.truetype(p, size, index=1 if bold and p.endswith(".ttc") else 0)
        except OSError:
            continue
    return ImageFont.load_default()


# --------------------------------------------------------------------------- inputs
def load_sketch(spec: dict) -> Image.Image:
    src = ROOT / spec["file"]
    if src.suffix.lower() in {".heic", ".heif"}:  # PIL cannot read HEIC: convert a copy (originals stay untouched)
        tmp = Path(tempfile.gettempdir()) / f"tirol_sketch_{src.stem}.png"
        if not tmp.exists() or tmp.stat().st_mtime < src.stat().st_mtime:
            subprocess.run(["magick", str(src), "-auto-orient", "-strip", str(tmp)], check=True)
        im = Image.open(tmp)
    else:
        im = ImageOps.exif_transpose(Image.open(src))
    x, y, w, h = spec["crop"]
    return im.convert("RGB").crop((x, y, x + w, y + h))


def render_mapper(geo: dict, size: tuple[int, int]):
    """Plan mm -> pixel in top_ortho.png (same framing as build_model.setup_scene)."""
    pts = [p for w in geo["walls"] for p in w["polygon"]] + geo.get("footprint", [])
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    W, H = size
    span = max(maxx - minx, maxy - miny) * 1.06  # ortho_scale covers the larger image side
    s = max(W, H) / span

    def f(x: float, y: float) -> tuple[float, float]:
        return W / 2 + (x - cx) * s, H / 2 - (y - cy) * s

    return f


def centroid(poly: list) -> tuple[float, float]:
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        c = x0 * y1 - x1 * y0
        a += c
        cx += (x0 + x1) * c
        cy += (y0 + y1) * c
    if abs(a) < 1e-9:
        return sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)
    return cx / (3 * a), cy / (3 * a)


def resolve(ref, geo: dict, offset=(0, 0)) -> tuple[float, float]:
    """A render reference -> plan mm."""
    if isinstance(ref, list):
        x, y = ref
    else:
        kind, ident = ref.split(":", 1)
        coll = {"item": "items", "room": "rooms", "opening": "openings", "wall": "walls"}[kind]
        obj = next((o for o in geo[coll] if o["id"] == ident), None)
        if obj is None:
            raise KeyError(f"{ref} not in geometry")
        x, y = obj["center"] if "center" in obj else centroid(obj["polygon"])
    return x + offset[0], y + offset[1]


# --------------------------------------------------------------------------- drawing
def marker(d: ImageDraw.ImageDraw, xy, n, tag: str | None, r: int = 21, color=RED) -> None:
    x, y = xy
    d.ellipse((x - r, y - r, x + r, y + r), fill=color, outline="white", width=3)
    d.text((x, y), str(n), fill="white", font=font(int(r * 1.15), bold=True), anchor="mm")
    if tag:
        f = font(21, bold=True)
        tw = d.textlength(tag, font=f)
        if x + r + 6 + tw > d.im.size[0] - 4:  # no room on the right: put the tag left of the marker
            d.text((x - r - 6, y), tag, fill=INK, font=f, anchor="rm", stroke_width=4, stroke_fill="white")
        else:
            d.text((x + r + 6, y), tag, fill=INK, font=f, anchor="lm", stroke_width=4, stroke_fill="white")


def dashed(d: ImageDraw.ImageDraw, pts, color, width=7, dash=22, gap=12) -> None:
    for (x0, y0), (x1, y1) in itertools.pairwise(pts):
        L = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        t = 0.0
        while t < L:
            t1 = min(t + dash, L)
            d.line(
                (x0 + (x1 - x0) * t / L, y0 + (y1 - y0) * t / L, x0 + (x1 - x0) * t1 / L, y0 + (y1 - y0) * t1 / L),
                fill=color,
                width=width,
            )
            t = t1 + gap


def line_label(d, pts, n, tag) -> None:
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x, y = min(xs) + 0.62 * (max(xs) - min(xs)), min(ys)  # right of centre, on the upper edge
    marker(d, (x, y - 26), n, tag, r=19, color=ORANGE)


def annotate_sketch(im: Image.Image, sheet: dict) -> Image.Image:
    s = PANEL_H / im.height
    im = im.resize((round(im.width * s), PANEL_H), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    for ln in sheet.get("lines", []):
        if ln.get("sketch"):
            pts = [(x * s, y * s) for x, y in ln["sketch"]]
            dashed(d, pts, ORANGE)
            line_label(d, pts, ln["n"], ln["tag"])
    for m in sheet["markers"]:
        if m.get("sketch"):
            marker(d, (m["sketch"][0] * s, m["sketch"][1] * s), m["n"], m["tag"])
    return im


def annotate_render(path: Path, geo: dict | None, sheet: dict) -> Image.Image:
    im = Image.open(path).convert("RGB")
    d = ImageDraw.Draw(im)
    if geo is not None:
        f = render_mapper(geo, im.size)
        for ln in sheet.get("lines", []):
            ref = ln.get("render")
            if not ref:
                continue
            if isinstance(ref, str) and ref.startswith("wall:"):
                wall = next(w for w in geo["walls"] if w["id"] == ref[5:])
                poly = [f(*p) for p in wall["polygon"]]
                d.polygon(poly, outline=ORANGE, width=7)
                pts = poly
            else:
                pts = [f(*p) for p in ref]
                dashed(d, pts, ORANGE)
            line_label(d, pts, ln["n"], ln["tag"])
        for m in sheet["markers"]:
            if m.get("render") is not None:
                marker(d, f(*resolve(m["render"], geo, m.get("offset", (0, 0)))), m["n"], m["tag"])
    s = PANEL_H / im.height
    return im.resize((round(im.width * s), PANEL_H), Image.LANCZOS)


def legend_rows(sheet: dict) -> list[tuple[str, str, str, tuple]]:
    rows = [(str(ln["n"]), ln["tag"], ln.get("note", ""), ORANGE) for ln in sheet.get("lines", [])]
    for m in sheet["markers"]:
        flags = []
        if sheet.get("sketch") and not m.get("sketch"):
            flags.append("not on the sketch")
        if sheet.get("variant", True) and m.get("render") is None:
            flags.append("not in the render")
        note = m.get("note", "") + (f" [{'; '.join(flags)}]" if flags else "")
        rows.append((str(m["n"]), m["tag"], note, RED))
    return rows


def build_sheet(sheet: dict) -> Path:
    name = sheet["name"]
    is_variant = sheet.get("variant", True)
    if is_variant:
        vout = outputs(name)
        geo = json.loads(vout.geometry.read_text())
        right = annotate_render(vout.view_dir() / "top_ortho.png", geo, sheet)
        right_cap = "Model: Blender top-down render (dimensions from plan.json + furniture library)"
    else:
        right = annotate_render(ROOT / sheet["right"], None, sheet)
        right_cap = sheet.get("right_caption", "")
    if sheet.get("sketch"):
        left = annotate_sketch(load_sketch(sheet["sketch"]), sheet)
        left_cap = f"Owner sketch: {sheet['sketch']['file']} (cropped; intent only, not to scale)"
    else:
        left = Image.open(outputs().view_dir() / "top_ortho.png").convert("RGB")
        left = left.resize((round(left.width * PANEL_H / left.height), PANEL_H), Image.LANCZOS)
        left_cap = "No sketch (worked example). Left: current situation (base model) for reference."

    width = MARGIN * 3 + left.width + right.width
    # legend in two columns
    rows = legend_rows(sheet)
    col_w = (width - 3 * MARGIN) // 2
    fnote, ftag = font(22), font(23, bold=True)
    chars = max(40, int(col_w / 11.2) - 6)
    wrapped = [(n, tag, textwrap.wrap(note, chars) or [""], c) for n, tag, note, c in rows]
    heights = [34 + 27 * len(w) + 12 for _, _, w, _ in wrapped]
    half = (len(wrapped) + 1) // 2
    leg_h = max(sum(heights[:half]), sum(heights[half:]) or 0) + 20
    title_h, cap_h = 110, 50
    H = title_h + PANEL_H + cap_h + leg_h + MARGIN
    canvas = Image.new("RGB", (width, H), "white")
    d = ImageDraw.Draw(canvas)
    d.text((MARGIN, 28), sheet["title"], fill=INK, font=font(38, bold=True))
    d.text((MARGIN, 76), f"Variant: {name}" if is_variant else "Sketch only", fill=GREY, font=font(22))
    y0 = title_h
    canvas.paste(left, (MARGIN, y0))
    canvas.paste(right, (MARGIN * 2 + left.width, y0))
    d.rectangle((MARGIN, y0, MARGIN + left.width, y0 + PANEL_H), outline=(200, 200, 205), width=2)
    d.rectangle(
        (MARGIN * 2 + left.width, y0, MARGIN * 2 + left.width + right.width, y0 + PANEL_H),
        outline=(200, 200, 205),
        width=2,
    )
    fcap = font(20)
    d.text((MARGIN, y0 + PANEL_H + 12), left_cap, fill=GREY, font=fcap)
    d.text((MARGIN * 2 + left.width, y0 + PANEL_H + 12), right_cap, fill=GREY, font=fcap)
    d.text((width - MARGIN, 40), "top = garden  ·  bottom = street", fill=GREY, font=font(22), anchor="ra")

    ly = y0 + PANEL_H + cap_h + 10
    for col, chunk in enumerate((wrapped[:half], wrapped[half:])):
        x = MARGIN + col * (col_w + MARGIN)
        y = ly
        for n, tag, lines, c in chunk:
            r = 16
            d.ellipse((x, y, x + 2 * r, y + 2 * r), fill=c)
            d.text((x + r, y + r), n, fill="white", font=font(19, bold=True), anchor="mm")
            d.text((x + 2 * r + 12, y + 2), tag, fill=INK, font=ftag)
            yy = y + 34
            for t in lines:
                d.text((x + 2 * r + 12, yy), t, fill=(60, 60, 70), font=fnote)
                yy += 27
            y = yy + 12
    out = FIG / f"{name}.png"
    canvas.save(out, optimize=True)
    return out


def main(argv: list[str]) -> int:
    spec = json.loads(SPEC.read_text())
    wanted = set(argv)
    names = [s["name"] for s in spec["sheets"] if s.get("variant", True) and (not wanted or s["name"] in wanted)]
    render_store.sync_quietly([BASE_NAME, *names])  # top_ortho renders from the shared store
    for sheet in spec["sheets"]:
        if wanted and sheet["name"] not in wanted:
            continue
        print(build_sheet(sheet).relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
