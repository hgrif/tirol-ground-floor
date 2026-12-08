"""Build a seamless shag-rug tile texture from the owner's rug photo.

Source: data/inspiratie/tirol-meubels/rug_pattern_pinterest.jpg (owner-provided Pinterest pin, 2026-12-08): a living
room on a high-pile pink/orchid wool shag rug. The rug texture is cut from the evenly lit, unobstructed foreground pile
(SRC_BOX, px, below the stool and right of the floor cushions; no orange tufts, no furniture).

Method: the source window is flattened first (its large-scale light fall-off divided out, so the tile has no
gradient), then the tile is filled by soft-edged (feathered round) patches cut at random from the window and pasted at
random positions with wrap-around, so the tile repeats seamlessly; the real fibres, their shadows and colour are kept.
Finally the tile's median colour is set to the photo window's median colour.

Output: assets/textures/rug_shag_pink.jpg; style tirol_main uses it for `rug` (pattern "image_tile", mapping
"object": tiled in each rug's own frame, so a round rug shows the pile clipped to its circle).
Run: uv run python scripts/make_rug_texture.py [--size 512] [--seed 7]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/inspiratie/tirol-meubels/rug_pattern_pinterest.jpg"
OUT = ROOT / "assets/textures/rug_shag_pink.jpg"
SRC_BOX = (400, 1010, 820, 1195)  # x0, y0, x1, y1 (px): pink pile only
PATCH = 120  # px: patch diameter (a few tufts)


def flatten(a: np.ndarray) -> np.ndarray:
    """Divide out the large-scale brightness (light fall-off across the window), keep the median level."""
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    low = np.asarray(img.filter(ImageFilter.GaussianBlur(40)), dtype=np.float64)
    med = np.median(a.reshape(-1, 3), axis=0)
    return a / np.maximum(low, 1.0) * med


def build(size: int, seed: int) -> tuple[Image.Image, str]:
    src = np.asarray(Image.open(SRC).convert("RGB"), dtype=np.float64)
    x0, y0, x1, y1 = SRC_BOX
    raw = src[y0:y1, x0:x1]
    win = flatten(raw)
    med = np.median(win.reshape(-1, 3), axis=0)
    raw_med = np.median(raw.reshape(-1, 3), axis=0)
    rng = np.random.default_rng(seed)
    acc = np.ones((size, size, 3)) * med * 1e-3  # pixels no patch reaches stay at the median colour
    wsum = np.full((size, size, 1), 1e-3)
    yy, xx = np.mgrid[0:PATCH, 0:PATCH]
    r = np.hypot(xx - PATCH / 2 + 0.5, yy - PATCH / 2 + 0.5) / (PATCH / 2)
    mask = np.clip((1.0 - r) / 0.45, 0.0, 1.0)[..., None] ** 1.5  # feathered disc
    n = int(12 * (size / PATCH) ** 2)  # every pixel covered several times
    for _ in range(n):
        sx = rng.integers(0, win.shape[1] - PATCH)
        sy = rng.integers(0, win.shape[0] - PATCH)
        patch = win[sy : sy + PATCH, sx : sx + PATCH]
        if rng.random() < 0.5:
            patch = patch[:, ::-1]
        tx, ty = rng.integers(0, size, 2)
        rows = (np.arange(PATCH) + ty) % size
        cols = (np.arange(PATCH) + tx) % size
        # later patches dominate (pile looks crisp, not averaged): blend with a high weight
        acc[np.ix_(rows, cols)] = acc[np.ix_(rows, cols)] * (1 - mask * 0.85) + patch * mask * 0.85
        wsum[np.ix_(rows, cols)] = wsum[np.ix_(rows, cols)] * (1 - mask * 0.85) + mask * 0.85
    tile = acc / np.maximum(wsum, 1e-6)
    tile = tile / np.median(tile.reshape(-1, 3), axis=0) * raw_med  # the photo's median pile colour
    hexc = "#{:02X}{:02X}{:02X}".format(*(round(c) for c in np.median(tile.reshape(-1, 3), axis=0)))
    return Image.fromarray(np.clip(tile, 0, 255).astype(np.uint8)), hexc


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--size", type=int, default=512)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    img, hexc = build(a.size, a.seed)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, quality=90)
    print(f"wrote {OUT.relative_to(ROOT)} ({a.size} px); median colour {hexc}")


if __name__ == "__main__":
    main()
