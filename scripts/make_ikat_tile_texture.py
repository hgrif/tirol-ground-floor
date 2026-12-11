"""Seamless texture of a fluted 'ikat' wall tile for the kitchen backsplash (assets/textures/tile_ikat_fluted_150.png).

Kitchen backsplash of tirol_main. Reference: data/inspiratie/tirol-keuken/05_504121752063000338.jpg (owner pin): square glossy cream tiles with fine
vertical fluting and a soft-edged, stepped ikat blot in olive and caramel; the blot turns from tile to tile, so the
wall reads as a loose zigzag. Tile size ~150 mm is read from the photo (about 3.5 rows between worktop and wall units),
not measured: indicative only.

The texture is COLS x ROWS tiles (each `--px` pixels incl. half a grout joint on every side), so it repeats seamlessly
at COLS*150 x ROWS*150 mm (style `tile_size_mm` / `tile_size_y_mm`).

    uv run python scripts/make_ikat_tile_texture.py [--seed 7] [--px 200]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets/textures/tile_ikat_fluted_150.png"
COLS, ROWS = 6, 4

CREAM = np.array([236, 228, 214], float)
OLIVE = np.array([162, 152, 94], float)
CARAMEL = np.array([200, 158, 112], float)
GROUT = np.array([222, 212, 196], float)


def _motif(n: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Two soft masks (olive, caramel) on an n x n tile: a staircase of blocks across the tile, feathered vertically."""
    olive = np.zeros((n, n))
    caramel = np.zeros((n, n))
    steps = 3
    b = n // steps
    for i in range(steps):  # staircase from bottom-left to top-right
        x0 = i * b
        y0 = n - (i + 1) * b - b // 3
        y0 = max(0, y0)
        hh = int(b * rng.uniform(0.9, 1.5))
        ww = int(b * rng.uniform(0.7, 1.0))
        target = olive if (i + rng.integers(0, 2)) % 2 == 0 else caramel
        target[y0 : y0 + hh, x0 : x0 + ww] = 1.0
        # caramel shoulder next to every olive block (the two colours touch in the photo)
        other = caramel if target is olive else olive
        other[y0 + hh // 3 : y0 + hh, min(n - 1, x0 + ww) : min(n, x0 + ww + b // 2)] = 0.85
    # ikat feathering: each vertical thread column starts / ends a little off, then a soft blur
    for m in (olive, caramel):
        for x in range(0, n, 6):
            shift = int(rng.normal(0, n * 0.06))
            m[:, x : x + 6] = np.roll(m[:, x : x + 6], shift, axis=0)
    soft = []
    for m in (olive, caramel):
        im = Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(n * 0.045))
        im = im.resize((n, n)).filter(ImageFilter.BoxBlur(1))
        a = np.asarray(im, float) / 255.0
        # stronger blur along y than x (threads)
        a = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(n * 0.012)), float)
        soft.append(np.clip(a / 255.0 * 1.15, 0, 1))
    return soft[0], soft[1]


def make(px: int, seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    img = np.zeros((ROWS * px, COLS * px, 3))
    grout = max(2, round(px * 2.0 / 150))  # 2 mm joint
    half = grout // 2
    flutes = 11
    xs = np.arange(px)
    flute = 0.5 - 0.5 * np.cos(2 * np.pi * xs * flutes / px)  # 0 at the groove, 1 on the rib
    for r in range(ROWS):
        for c in range(COLS):
            ol, ca = _motif(px, rng)
            k = int(rng.integers(0, 4))
            ol, ca = np.rot90(ol, k), np.rot90(ca, k)
            if rng.random() < 0.5:
                ol, ca = ol[:, ::-1], ca[:, ::-1]
            if rng.random() < 0.2:  # a few nearly plain tiles
                ol, ca = ol * 0.3, ca * 0.3
            tot = ol + ca
            over = np.maximum(tot, 1.0)  # where the colours overlap they share the tile, never exceed it
            ol, ca = ol / over, ca / over
            tile = CREAM[None, None, :] * (1 - ol - ca)[..., None].clip(0, 1)
            tile += OLIVE[None, None, :] * ol[..., None] + CARAMEL[None, None, :] * ca[..., None]
            tint = rng.uniform(-6, 6)  # glaze variation per tile
            shade = (0.93 + 0.07 * flute)[None, :, None]
            tile = tile * shade + tint
            tile[:half] = tile[-half:] = GROUT
            tile[:, :half] = tile[:, -half:] = GROUT
            img[r * px : (r + 1) * px, c * px : (c + 1) * px] = tile
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--px", type=int, default=200, help="pixels per tile")
    a = ap.parse_args()
    im = make(a.px, a.seed)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    im.save(OUT, optimize=True)
    print(f"wrote {OUT.relative_to(ROOT)} ({im.width}x{im.height}, repeats every {COLS * 150} x {ROWS * 150} mm)")


if __name__ == "__main__":
    main()
