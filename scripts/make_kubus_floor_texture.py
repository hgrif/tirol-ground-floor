"""Build a seamless tile texture of an oak "kubus" (tumbling-blocks) floor from the owner's photo.

Source: data/inspiratie/floor_cubic.png (Dutz Floors "Kubusvloer", top-down photo; owner 2026-12-08). Each rhombus
("wybertje") has 60/120 degree corners and, per the owner, a side of about 140 mm. Three rhombi make one cube
(top face + left face + right face); in the photo the cubes' vertical edges run up/down the image.

Method (no eyeballed geometry in the output): the photo's rhombus lattice is given below as pixel vectors, measured
on its joint lines (x = 237/518/796 px vertical joints, diagonals of slope ~0.573). Every rhombus of the output tile
is filled by an affine copy of one whole rhombus cut out of the photo (slightly inset so the photo's own joints do not
show), picked pseudo-randomly per cube and optionally turned 180 degrees, so the real oak grain, knots and colour
variation are kept. Fresh joints are then drawn at a fixed real width. The tile holds 4 x 2 lattice periods
(16 cubes), so the repeat is 4*sqrt(3)*a wide and 6*a high (a = rhombus side), and wraps seamlessly.

Output: assets/textures/floor_kubus_oak_<a>.jpg ; style uses it via pattern "image_tile" with tile_size_mm (width)
and tile_size_y_mm (height). Run: uv run python scripts/make_kubus_floor_texture.py [--side-mm 140] [--tone 0.93] [--contrast 0.55] [--joint-dark 0.40]
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/inspiratie/floor_cubic.png"

# Photo lattice (px, y down). C = top vertex of a cube hexagon; faces hang below it.
P_SRC = np.array([280.0, 161.0])  # down-right edge
Q_SRC = np.array([-280.0, 161.0])  # down-left edge
W_SRC = np.array([0.0, 322.0])  # vertical edge
# The five whole rhombi in the photo, as (face type, cube top vertex C). Any of them fills any face (mapped edge to
# edge), so the grain direction varies per rhombus as it does in the photo; rhombi cut by the photo edge are not used.
SOURCES = [
    ("top", (518, 465)),
    ("left", (518, 465)),
    ("right", (518, 465)),
    ("right", (239, -15)),
    ("left", (798, -15)),
]
INSET = 0.05  # sample the inner 91 % of a source rhombus: keeps the photo's joints out
PX_PER_MM = 2.0
JOINT_MM = 0.9


def face_frame(kind: str, c: np.ndarray, p: np.ndarray, q: np.ndarray, w: np.ndarray):
    """Origin and two edge vectors of a cube face (P = O + s*e1 + t*e2, s,t in [0,1])."""
    if kind == "top":
        return c, p, q
    if kind == "left":
        return c + q, p, w
    return c + p, q, w  # right


def sample_bilinear(img: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    x = np.clip(x, 0, w - 1.001)
    y = np.clip(y, 0, h - 1.001)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    a, b = img[y0, x0], img[y0, x0 + 1]
    c, d = img[y0 + 1, x0], img[y0 + 1, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def build(
    side_mm: float, tone: float = 1.0, contrast: float = 1.0, joint_dark: float = 0.55, seed: int = 7
) -> Image.Image:
    src = np.asarray(Image.open(SRC).convert("RGB")).astype(np.float32)
    rng = np.random.default_rng(seed)

    a = side_mm * PX_PER_MM
    nx, ny = 4, 2  # lattice periods in the tile
    width, height = round(nx * math.sqrt(3) * a), round(ny * 3 * a)
    hx = width / (2 * nx)  # = a*sqrt(3)/2, snapped so the tile wraps exactly
    av = height / (3 * ny)  # = a, snapped
    p, q, w = np.array([hx, av / 2]), np.array([-hx, av / 2]), np.array([0.0, av])

    # darken warmly: blue drops most, red least, so the oak deepens to honey instead of going grey
    warm = (tone ** np.array([1.0, 1.6, 2.5])).astype(np.float32)
    out = np.zeros((height, width, 3), np.float32)
    shade = np.ones((height, width), np.float32)  # joint darkening, applied after the contrast step
    filled = np.zeros((height, width), bool)
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    joint_px = JOINT_MM * PX_PER_MM
    face_h = av * math.sqrt(3) / 2  # rhombus height across a pair of edges (60/120 degree rhombus)

    choice: dict[tuple, tuple] = {}
    for j in range(-2, 2 * ny + 2):
        for i in range(-2 - (j + 1) // 2 - 1, nx + 2):
            c = np.array([i * 2 * hx + j * hx, j * 1.5 * av])
            key = (round(c[0] % width, 1) % round(width, 1), round(c[1] % height, 1) % round(height, 1))
            if key not in choice:  # same cube in the next repeat -> same wood (seamless)
                choice[key] = tuple(
                    (int(rng.integers(len(SOURCES))), bool(rng.integers(2)), float(rng.normal(1.0, 0.035)))
                    for _ in range(3)
                )
            for f_idx, kind in enumerate(("top", "left", "right")):
                o, e1, e2 = face_frame(kind, c, p, q, w)
                corners = np.array([o, o + e1, o + e2, o + e1 + e2])
                x0, y0 = np.floor(corners.min(0)).astype(int)
                x1, y1 = np.ceil(corners.max(0)).astype(int) + 1
                x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, width), min(y1, height)
                if x0 >= x1 or y0 >= y1:
                    continue
                m = np.linalg.inv(np.column_stack([e1, e2]))
                dx, dy = xx[y0:y1, x0:x1] - o[0], yy[y0:y1, x0:x1] - o[1]
                s = m[0, 0] * dx + m[0, 1] * dy
                t = m[1, 0] * dx + m[1, 1] * dy
                eps = 1e-3  # pixels exactly on a shared edge: first face to claim them wins
                inside = (s >= -eps) & (s < 1 + eps) & (t >= -eps) & (t < 1 + eps) & ~filled[y0:y1, x0:x1]
                s, t = np.clip(s, 0.0, 1.0), np.clip(t, 0.0, 1.0)
                if not inside.any():
                    continue
                src_idx, flip, gain = choice[key][f_idx]
                skind, sc = SOURCES[src_idx]
                so, se1, se2 = face_frame(skind, np.array(sc, float), P_SRC, Q_SRC, W_SRC)
                ss, tt = s[inside], t[inside]
                if flip:
                    ss, tt = 1 - ss, 1 - tt
                ss = INSET + ss * (1 - 2 * INSET)
                tt = INSET + tt * (1 - 2 * INSET)
                sx = so[0] + ss * se1[0] + tt * se2[0]
                sy = so[1] + ss * se1[1] + tt * se2[1]
                col = sample_bilinear(src, sx, sy) * (gain * warm)
                d = np.minimum.reduce([s[inside], 1 - s[inside], t[inside], 1 - t[inside]]) * face_h
                joint = np.clip(d / joint_px, 0.0, 1.0)
                sub = out[y0:y1, x0:x1]
                sub[inside] = col
                sh = shade[y0:y1, x0:x1]
                sh[inside] = 1.0 - joint_dark + joint_dark * joint * joint * (3 - 2 * joint)
                filled[y0:y1, x0:x1] |= inside
    if not filled.all():
        raise SystemExit(f"tile has {int((~filled).sum())} unfilled px: lattice loop too small")
    # calmer floor: pull every rhombus's wood towards the tile's mean colour (grain, knots and the per-rhombus shift
    # all shrink by `contrast`; 1 = the photo as is), then draw the joints
    mean = out.reshape(-1, 3).mean(0)
    out = (mean + (out - mean) * contrast) * shade[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--side-mm", type=float, default=140.0, help="rhombus side length (owner: ~140 mm)")
    ap.add_argument(
        "--tone",
        type=float,
        default=0.93,
        help="warm darkening of the photo's wood (red x tone, green x tone^1.6, blue x tone^2.5) (owner 2026-12-08: the raw photo renders too light -> 0.87; 2026-12-09: a touch lighter -> 0.93)",
    )
    ap.add_argument(
        "--contrast",
        type=float,
        default=0.55,
        help="colour spread of the wood around the tile mean (1 = photo as is; owner 2026-12-09: calmer -> 0.55)",
    )
    ap.add_argument(
        "--joint-dark", type=float, default=0.40, help="how dark the joints are (0 = none, 0.55 = the 2026-12-08 tile)"
    )
    args = ap.parse_args()
    img = build(args.side_mm, args.tone, args.contrast, args.joint_dark)
    dst = ROOT / f"assets/textures/floor_kubus_oak_{round(args.side_mm)}.jpg"
    img.save(dst, quality=90)
    arr = np.asarray(img).reshape(-1, 3)
    med = np.median(arr, 0).astype(int)
    p20, p80 = (np.percentile(arr.mean(1), k) for k in (20, 80))
    a = args.side_mm
    print(f"{dst.relative_to(ROOT)}  {img.size[0]}x{img.size[1]} px")
    print(f"tile_size_mm = {4 * math.sqrt(3) * a:.1f} (x), tile_size_y_mm = {6 * a:.1f} (y)")
    print(f"median colour #{med[0]:02X}{med[1]:02X}{med[2]:02X}  (grey p20/p80 {p20:.0f}/{p80:.0f})")


if __name__ == "__main__":
    main()
