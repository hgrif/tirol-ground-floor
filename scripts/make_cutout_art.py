"""Generate the 'tirol_cutouts' wall-art set: playful paper cut-out prints in the tirol_main palette, fully seeded.

The owner's living-room boards (data/inspiratie/tirol-woonkamer/13, 14, 16) hang large, flat, playful prints: organic
cut-out shapes, arches, suns and leaves in terracotta, ochre, olive, pink and a dusty blue on a warm paper ground. We
do not copy those artworks (they are other people's work); this script draws its own compositions *in that spirit*,
from the style palette (model/styles/tirol_main.json) and a fixed seed per piece, so every run gives the same pixels.

Each piece is a gallery-wrapped canvas (frameless, 30 mm deep) for scripts/blender/wall_art.py: variant items name
one with `"art": "tirol_cutouts/<piece>"` and use the piece's w_mm x h_mm as their w x h.

Output: assets/art/tirol_cutouts/<piece>.jpg + manifest.json.
Run: uv run python scripts/make_cutout_art.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets/art/tirol_cutouts"
PX_PER_MM = 0.8  # texture resolution: a 1500 mm canvas -> 1200 px
SS = 2  # supersampling for clean cut edges
DEPTH_MM = 30

# tirol_main palette (model/styles/tirol_main.json) + the colour-block group's pink and blue (assets/art/colour_block)
C = {
    "paper": "#EFE6D6",
    "putty": "#E3DFD8",
    "pink_pale": "#E9C9BE",
    "pink": "#D89A9A",
    "terracotta": "#C26450",
    "ochre": "#C8953D",
    "olive": "#737E4B",
    "olive_dark": "#4F5A33",
    "walnut": "#674A34",
    "espresso": "#281B16",
    "blue": "#5B7FA8",
    "cream": "#F6EFE2",
}

# piece id -> (name, w_mm, h_mm, seed, ground, composition, colours)
PIECES: dict[str, tuple] = {
    "dining_leaves": ("Large cut-out leaves and sun", 1200, 1500, 104, "paper", "leaves",
                      ["olive", "terracotta", "ochre", "olive_dark", "pink"]),
    "living_arches": ("Arches and a low sun", 900, 1200, 1985, "pink_pale", "arches",
                      ["terracotta", "ochre", "olive", "blue", "cream"]),
    "play_dots": ("Dots and a wave (play corner)", 1000, 700, 7, "paper", "dots",
                  ["ochre", "terracotta", "blue", "pink", "olive"]),
    "kitchen_blob": ("Organic blobs", 600, 800, 2027, "olive", "blobs",
                     ["cream", "terracotta", "ochre", "pink_pale"]),
    "strip_coral": ("Coral blobs (kitchen strip)", 500, 700, 312, "paper", "blobs",
                    ["pink", "terracotta", "pink_pale", "ochre"]),
    "tv_dots": ("Olive dots and a wave (above the TV)", 1400, 560, 4105, "paper", "dots",
                ["olive", "ochre", "olive_dark", "terracotta", "pink_pale"]),
}  # fmt: skip


def rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def blob(cx, cy, r, rng, lobes=4, amp=0.18, n=180):
    """Closed organic outline: a circle with a few low-frequency radial wobbles."""
    ks = range(2, 2 + lobes)
    a = [rng.uniform(0.3, 1.0) * amp / k * 2 for k in ks]
    ph = [rng.uniform(0, 2 * math.pi) for _ in ks]
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        rr = r * (1 + sum(ai * math.cos(k * t + p) for ai, k, p in zip(a, ks, ph, strict=True)))
        pts.append((cx + rr * math.cos(t), cy + rr * math.sin(t)))
    return pts


def leaf(x0, y0, length, width, angle, n=60):
    """Pointed leaf outline from (x0, y0) along `angle` (radians)."""
    side = []
    for i in range(n + 1):
        s = i / n
        half = width / 2 * math.sin(math.pi * s) ** 0.8
        side.append((s * length, half))
    outline = side + [(x, -y) for x, y in reversed(side[1:-1])]
    ca, sa = math.cos(angle), math.sin(angle)
    return [(x0 + x * ca - y * sa, y0 + x * sa + y * ca) for x, y in outline]


def arch(x0, y_base, w, h):
    """Arch: a rectangle with a half-disc on top, base at y_base (image y grows down)."""
    r = w / 2
    pts = [(x0, y_base), (x0, y_base - (h - r))]
    for i in range(41):
        t = math.pi + math.pi * i / 40
        pts.append((x0 + r + r * math.cos(t), y_base - (h - r) + r * math.sin(t)))
    pts += [(x0 + w, y_base)]
    return pts


def compose(draw: ImageDraw.ImageDraw, kind: str, W: int, H: int, cols: list[str], rng) -> None:
    pick = [rgb(C[c]) for c in cols]
    if kind == "leaves":
        draw.ellipse([W * 0.55, H * 0.08, W * 0.92, H * 0.08 + W * 0.37], fill=pick[2])  # sun
        draw.polygon(blob(W * 0.35, H * 0.62, W * 0.30, rng, amp=0.22), fill=pick[4])  # pink ground shape
        for k in range(7):
            ang = -math.pi / 2 + rng.uniform(-0.9, 0.9)
            ln = H * rng.uniform(0.35, 0.6)
            x0 = W * rng.uniform(0.18, 0.82)
            draw.polygon(leaf(x0, H * 0.97, ln, ln * rng.uniform(0.22, 0.34), ang), fill=pick[k % 2 * 3])
        draw.polygon(blob(W * 0.72, H * 0.80, W * 0.13, rng, amp=0.3), fill=pick[1])
    elif kind == "arches":
        draw.rectangle([0, H * 0.78, W, H], fill=pick[4])
        draw.ellipse([W * 0.30, H * 0.48, W * 0.70, H * 0.48 + W * 0.40], fill=pick[1])  # low sun behind
        xs = [0.06, 0.38, 0.68]
        for i, x in enumerate(xs):
            w = W * 0.26
            h = H * rng.uniform(0.45, 0.62)
            draw.polygon(arch(W * x, H * 0.82, w, h), fill=pick[[0, 2, 3][i]])
            draw.polygon(arch(W * x + w * 0.25, H * 0.82, w * 0.5, h * 0.55), fill=pick[4])
        draw.ellipse([W * 0.78, H * 0.10, W * 0.90, H * 0.10 + W * 0.12], fill=pick[0])
    elif kind == "dots":
        wave = [(x, H * 0.62 + H * 0.10 * math.sin(x / W * 2 * math.pi * 1.5)) for x in np.linspace(0, W, 120)]
        draw.polygon([*wave, (W, H), (0, H)], fill=pick[2])
        for k in range(9):
            r = W * rng.uniform(0.04, 0.10)
            cx, cy = W * rng.uniform(0.08, 0.92), H * rng.uniform(0.12, 0.55)
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=pick[k % 5 if k % 5 != 2 else 0])
    elif kind == "blobs":
        for k, (cx, cy, r) in enumerate([(0.42, 0.35, 0.36), (0.62, 0.70, 0.30), (0.30, 0.78, 0.18)]):
            draw.polygon(blob(W * cx, H * cy, W * r, rng, amp=0.25), fill=pick[k % len(pick)])
        draw.ellipse([W * 0.70, H * 0.12, W * 0.84, H * 0.12 + W * 0.14], fill=pick[3])
    else:
        raise ValueError(kind)


def make_piece(pid: str, spec: tuple) -> dict:
    name, w_mm, h_mm, seed, ground, kind, cols = spec
    rng = np.random.default_rng(seed)
    W, H = round(w_mm * PX_PER_MM), round(h_mm * PX_PER_MM)
    img = Image.new("RGB", (W * SS, H * SS), rgb(C[ground]))
    compose(ImageDraw.Draw(img), kind, W * SS, H * SS, cols, rng)
    img = img.resize((W, H), Image.Resampling.LANCZOS)
    # paper grain: seeded low-amplitude noise, softened, so flat areas read as printed paper, not plastic
    grain = rng.normal(0, 5.0, (H, W, 1))
    arr = np.asarray(img, dtype=np.float32) + grain
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.4))
    path = OUT / f"{pid}.jpg"
    img.save(path, quality=90, optimize=True)
    mean = np.asarray(img, dtype=np.float32).reshape(-1, 3).mean(axis=0)
    return {
        "name": name,
        "shape": "rect",
        "image": path.relative_to(ROOT).as_posix(),
        "color": "#{:02X}{:02X}{:02X}".format(*(round(v) for v in mean)),
        "w_mm": w_mm,
        "h_mm": h_mm,
        "seed": seed,
        "composition": kind,
        "colours": cols,
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {
        "set": "tirol_cutouts",
        "name": "Playful paper cut-out prints in the tirol_main palette (generated, seeded)",
        "source": "generated by scripts/make_cutout_art.py (in the spirit of data/inspiratie/tirol-woonkamer/13, 14, 16)",
        "made_by": "scripts/make_cutout_art.py",
        "depth_mm": DEPTH_MM,
        "pieces": {pid: make_piece(pid, spec) for pid, spec in PIECES.items()},
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    for pid, p in manifest["pieces"].items():
        print(f"{pid}: {p['w_mm']} x {p['h_mm']} mm, mean {p['color']} -> {p['image']}")


if __name__ == "__main__":
    main()
