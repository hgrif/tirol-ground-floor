"""Cut the owner's wall-art reference into per-piece textures + a manifest (sizes, colours, arrangement).

Source: data/inspiratie/tirol-woonkamer/16_504121752062056105.jpg (owner Pinterest pin, 686 x 961 px): a gallery
group of nine frameless, monochrome, fabric/leather-wrapped panels (~2-3 cm thick, no frames, soft edges) on an olive
wall: seven rectangles/squares and two discs. No artist or brand visible.

Method (measured in code, never by eye):
1. Each piece's edges are found on a 16 px band through a hand-seeded box (SEEDS, px): the first pixel from outside
   that is closer to the piece's centre colour than to the wall colour (WALL, median of the empty wall). The drop
   shadows (right/bottom) are wall-coloured enough to be excluded.
2. Perspective / aspect correction: the two discs measure ~1.07 x wider than tall, i.e. the photo is squashed
   vertically (camera slightly off-axis / resampled). Every vertical size is multiplied by the mean disc w/h; the
   squares then come out square (pink 255 x 258, ochre 167 x 166, peach 127 x 127 px corrected), the rest as 4:5 and
   2:3 formats, which confirms it. The photo is otherwise frontal (edges are axis-aligned), so no keystone warp.
3. Scale: the photo has no reference, so the largest (pink) square is ASSUMED 500 mm (REF_MM): the whole group is
   then ~1.14 x 1.25 m, which leaves ~250 mm to a 2.45 m ceiling with the bottom at ~950 above the floor (above a
   sofa back). Sizes are rounded to 10 mm; the arrangement (gaps, offsets) is kept as in the photo.
4. Textures: each piece cropped with `magick -auto-orient` (rectangles inset 4 px from the found edges; discs: the
   inscribed square of the disc, so the disc face only ever samples the panel), stretched by the vertical correction
   and resampled to TEX_PX on the long side.

Output: assets/art/colour_block/<piece>.jpg + manifest.json (read by scripts/blender/wall_art.py; variant items name
a piece with `"art": "colour_block/<piece>"`).
Run: uv run python scripts/make_wall_art.py
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/inspiratie/tirol-woonkamer/16_504121752062056105.jpg"
OUT = ROOT / "assets/art/colour_block"
REF_PIECE, REF_MM = "pink_large", 500.0
TEX_PX = 512
BAND = 8

# id: (name, shape, seed box x0, y0, x1, y1 in px, a little larger than the piece)
SEEDS = {
    "pink_large": ("Large pale-pink square", "rect", (233, 148, 489, 389)),
    "terracotta": ("Terracotta portrait panel", "rect", (55, 240, 207, 418)),
    "peach": ("Peach square", "rect", (138, 435, 266, 556)),
    "yellow": ("Pale-yellow portrait panel", "rect", (291, 411, 444, 593)),
    "olive_disc": ("Dark olive disc", "round", (480, 397, 607, 520)),
    "ochre": ("Ochre square", "rect", (471, 543, 631, 693)),
    "red_small": ("Small brick-red square", "rect", (108, 582, 175, 642)),
    "navy_disc": ("Navy disc", "round", (225, 618, 354, 743)),
    "blue": ("Small blue portrait panel", "rect", (379, 613, 444, 703)),
}


def _edge(profile: np.ndarray, inner: np.ndarray, wall: np.ndarray, frm: int, to: int) -> int:
    step = 1 if to > frm else -1
    for i in range(frm, to, step):
        if np.linalg.norm(profile[i] - inner) < np.linalg.norm(profile[i] - wall):
            return i
    raise ValueError("no edge found")


def measure(im: np.ndarray | Image.Image) -> tuple[np.ndarray, dict[str, dict]]:
    if isinstance(im, Image.Image):
        im = np.asarray(ImageOps.exif_transpose(im).convert("RGB"), dtype=np.float64)
    wall = np.median(np.concatenate([im[:100].reshape(-1, 3), im[-150:].reshape(-1, 3)]), axis=0)
    out = {}
    for pid, (_name, _shape, (x0, y0, x1, y1)) in SEEDS.items():
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        inner = np.median(im[cy - 15 : cy + 15, cx - 15 : cx + 15].reshape(-1, 3), axis=0)
        row = im[cy - BAND : cy + BAND].mean(axis=0)
        col = im[:, cx - BAND : cx + BAND].mean(axis=1)
        box = (
            _edge(row, inner, wall, x0 - 20, cx),
            _edge(col, inner, wall, y0 - 20, cy),
            _edge(row, inner, wall, x1 + 20, cx),
            _edge(col, inner, wall, y1 + 20, cy),
        )
        out[pid] = {"box": box, "rgb": inner}
    return wall, out


def crop(box: tuple[int, int, int, int], shape: str, vcorr: float, dest: Path) -> None:
    x0, y0, x1, y1 = box
    w, h = x1 - x0 + 1, y1 - y0 + 1
    if shape == "round":  # inscribed square of the (squashed) disc
        sw, sh = round(w / 2**0.5) - 2, round(h / 2**0.5) - 2
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        gx, gy = round(cx - sw / 2), round(cy - sh / 2)
    else:
        sw, sh, gx, gy = w - 8, h - 8, x0 + 4, y0 + 4
    cw, ch = sw, sh * vcorr
    s = TEX_PX / max(cw, ch)
    tw, th = round(cw * s), round(ch * s)
    cmd = ["magick", str(SRC), "-auto-orient", "-crop", f"{sw}x{sh}+{gx}+{gy}", "+repage"]
    cmd += ["-filter", "Lanczos", "-resize", f"{tw}x{th}!", "-strip", "-quality", "92", str(dest)]
    subprocess.run(cmd, check=True)


def main() -> None:
    with Image.open(SRC) as raw:
        im = np.asarray(ImageOps.exif_transpose(raw).convert("RGB"), dtype=np.float64)
    wall, found = measure(im)
    discs = [found[p]["box"] for p, s in SEEDS.items() if s[1] == "round"]
    vcorr = float(np.mean([(b[2] - b[0] + 1) / (b[3] - b[1] + 1) for b in discs]))
    ref = found[REF_PIECE]["box"]
    mm_px = REF_MM / (ref[2] - ref[0] + 1)
    gx0 = min(f["box"][0] for f in found.values())
    gy1 = max(f["box"][3] for f in found.values())
    OUT.mkdir(parents=True, exist_ok=True)
    pieces = {}
    for pid, (name, shape, _seed) in SEEDS.items():
        x0, y0, x1, y1 = found[pid]["box"]
        w_mm = (x1 - x0 + 1) * mm_px
        h_mm = (y1 - y0 + 1) * mm_px * vcorr
        if shape == "round":
            w_mm = h_mm = (w_mm + h_mm) / 2
        dest = OUT / f"{pid}.jpg"
        crop((x0, y0, x1, y1), shape, vcorr, dest)
        r, g, b = (round(float(c)) for c in found[pid]["rgb"])
        pieces[pid] = {
            "name": name,
            "shape": shape,
            "image": str(dest.relative_to(ROOT)),
            "color": f"#{r:02X}{g:02X}{b:02X}",
            "photo_px": [int(x0), int(y0), int(x1), int(y1)],
            "w_mm": round(w_mm / 10) * 10,
            "h_mm": round(h_mm / 10) * 10,
            # piece centre in the group frame: from the group's left edge (as seen facing the wall) and its bottom
            "centre_mm": [
                round(((x0 + x1 + 1) / 2 - gx0) * mm_px / 10) * 10,
                round((gy1 + 1 - (y0 + y1 + 1) / 2) * mm_px * vcorr / 10) * 10,
            ],
        }
    gx1 = max(f["box"][2] for f in found.values())
    gy0 = min(f["box"][1] for f in found.values())
    manifest = {
        "set": "colour_block",
        "name": "Colour-block panel group (nine frameless monochrome panels)",
        "source": str(SRC.relative_to(ROOT)),
        "made_by": "scripts/make_wall_art.py",
        "wall_rgb": [round(float(c)) for c in wall],
        "vertical_correction": round(vcorr, 4),
        "mm_per_px": round(mm_px, 4),
        "scale_assumption": f"{REF_PIECE} = {REF_MM:.0f} mm wide (estimate: no reference in the photo)",
        "depth_mm": 30,
        "group_mm": [round((gx1 - gx0 + 1) * mm_px), round((gy1 - gy0 + 1) * mm_px * vcorr)],
        "pieces": pieces,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    for pid, p in pieces.items():
        print(f"{pid:12s} {p['shape']:5s} {p['w_mm']:4d} x {p['h_mm']:4d} mm  centre {p['centre_mm']}  {p['color']}")
    print("group", manifest["group_mm"], "mm; vcorr", manifest["vertical_correction"], "mm/px", manifest["mm_per_px"])


if __name__ == "__main__":
    main()
