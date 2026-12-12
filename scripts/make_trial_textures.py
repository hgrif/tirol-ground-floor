"""Generate the textures and the 'trial_prints' wall art of the decor trials (model/trials/, docs/tools/decor_trials.md).

Everything here is drawn from fixed seeds, in the spirit of the owner's boards in data/inspiratie/ but without copying
anyone's artwork or product: abstract canvases, children's prints, a patchwork tile field, a marbled paper, terracotta
wall tiles and a striped rug. Re-running gives identical files.

Output: assets/art/trial_prints/*.jpg + manifest.json, assets/textures/trials/*.jpg
Run: uv run python scripts/make_trial_textures.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_cutout_art import DEPTH_MM, blob, leaf, rgb

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "assets/art/trial_prints"
TEX = ROOT / "assets/textures/trials"
PX = 0.8  # px per mm of the art
SS = 2


def _save(img: Image.Image, path: Path, rng, grain: float = 4.0) -> np.ndarray:
    arr = np.asarray(img, dtype=np.float32) + rng.normal(0, grain, (img.height, img.width, 1))
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.4))
    img.save(path, quality=90, optimize=True)
    return np.asarray(img, dtype=np.float32)


# ------------------------------------------------------------------ art: painters (d = draw, w/h = px, r = rng)
def duo_a(d, w, h, r):
    d.rectangle([0, 0, w, h], fill=rgb("#E7B9A4"))
    d.polygon(blob(w * 0.30, h * 0.30, w * 0.42, r, amp=0.30), fill=rgb("#B5482F"))
    d.polygon(blob(w * 0.74, h * 0.46, w * 0.30, r, amp=0.34), fill=rgb("#F3E6CF"))
    d.polygon(blob(w * 0.42, h * 0.78, w * 0.40, r, amp=0.30), fill=rgb("#6E7238"))
    d.polygon(blob(w * 0.80, h * 0.86, w * 0.20, r, amp=0.25), fill=rgb("#D98A2B"))
    d.ellipse([w * 0.60, h * 0.08, w * 0.82, h * 0.08 + w * 0.22], fill=rgb("#3A2420"))


def duo_b(d, w, h, r):
    d.rectangle([0, 0, w, h], fill=rgb("#F0DFC6"))
    d.polygon(blob(w * 0.66, h * 0.28, w * 0.40, r, amp=0.32), fill=rgb("#D98A2B"))
    d.polygon(blob(w * 0.26, h * 0.52, w * 0.34, r, amp=0.30), fill=rgb("#D07C78"))
    d.polygon(blob(w * 0.66, h * 0.80, w * 0.40, r, amp=0.28), fill=rgb("#B5482F"))
    d.polygon(blob(w * 0.30, h * 0.90, w * 0.22, r, amp=0.25), fill=rgb("#3A2420"))
    d.ellipse([w * 0.12, h * 0.10, w * 0.36, h * 0.10 + w * 0.24], fill=rgb("#6E7238"))


def meadow(d, w, h, r):
    """Dining canvas: a sandy field with loose blossoms on thin stems."""
    d.rectangle([0, 0, w, h], fill=rgb("#CDB58A"))
    d.polygon([(0, h * 0.78), *[(w * i / 60, h * (0.76 + 0.03 * math.sin(i / 6))) for i in range(61)], (w, h), (0, h)],
              fill=rgb("#9C9A5C"))  # fmt: skip
    cols = ["#C8553D", "#E6A09A", "#F2E3CB", "#D98A2B", "#7F3040"]
    for k in range(13):
        x = w * (0.06 + 0.88 * (k + r.uniform(0.2, 0.8)) / 13)
        top, base = h * r.uniform(0.12, 0.58), h * r.uniform(0.84, 0.97)
        lean = w * r.uniform(-0.04, 0.04)
        d.line([(x, base), (x + lean, top)], fill=rgb("#4F5A33"), width=max(2, int(w * 0.005)))
        ln = h * r.uniform(0.10, 0.18)
        d.polygon(
            leaf(x + lean * 0.4, base - (base - top) * 0.4, ln, ln * 0.3, r.uniform(-1.2, -0.3)), fill=rgb("#5F6B3C")
        )
        rad = w * r.uniform(0.025, 0.055)
        for p in range(7):
            a = 2 * math.pi * p / 7
            cx, cy = x + lean + rad * 0.7 * math.cos(a), top + rad * 0.7 * math.sin(a)
            d.ellipse([cx - rad * 0.55, cy - rad * 0.55, cx + rad * 0.55, cy + rad * 0.55], fill=rgb(cols[k % 5]))
        d.ellipse(
            [x + lean - rad * 0.4, top - rad * 0.4, x + lean + rad * 0.4, top + rad * 0.4], fill=rgb(cols[(k + 2) % 5])
        )


def kid_fish(d, w, h, r):
    d.rectangle([0, 0, w, h], fill=rgb("#F2C4B8"))
    d.ellipse([w * 0.16, h * 0.34, w * 0.70, h * 0.64], fill=rgb("#C8452F"))
    d.polygon([(w * 0.64, h * 0.49), (w * 0.90, h * 0.34), (w * 0.90, h * 0.64)], fill=rgb("#C8452F"))
    for x in (0.38, 0.48, 0.58):
        d.line([(w * x, h * 0.37), (w * x, h * 0.61)], fill=rgb("#F2E3CB"), width=int(w * 0.03))
    d.ellipse([w * 0.24, h * 0.43, w * 0.31, h * 0.43 + w * 0.07], fill=rgb("#281B16"))


def kid_moon(d, w, h, r):
    d.rectangle([0, 0, w, h], fill=rgb("#4C6A8C"))
    d.ellipse([w * 0.22, h * 0.24, w * 0.78, h * 0.24 + w * 0.56], fill=rgb("#EFD08A"))
    d.ellipse([w * 0.40, h * 0.20, w * 0.92, h * 0.20 + w * 0.52], fill=rgb("#4C6A8C"))
    for _ in range(11):
        x, y, s = w * r.uniform(0.08, 0.92), h * r.uniform(0.06, 0.94), w * r.uniform(0.012, 0.028)
        d.ellipse([x - s, y - s, x + s, y + s], fill=rgb("#F6EFE2"))


def kid_bird(d, w, h, r):
    d.rectangle([0, 0, w, h], fill=rgb("#EFE6D6"))
    d.ellipse([w * 0.22, h * 0.38, w * 0.70, h * 0.66], fill=rgb("#5B7FA8"))
    d.ellipse([w * 0.54, h * 0.28, w * 0.78, h * 0.28 + w * 0.24], fill=rgb("#5B7FA8"))
    d.polygon([(w * 0.77, h * 0.35), (w * 0.90, h * 0.38), (w * 0.77, h * 0.41)], fill=rgb("#D98A2B"))
    d.polygon(leaf(w * 0.56, h * 0.50, w * 0.42, w * 0.16, math.pi * 0.93), fill=rgb("#2F4A6B"))
    d.ellipse([w * 0.66, h * 0.325, w * 0.695, h * 0.325 + w * 0.035], fill=rgb("#281B16"))
    for x in (0.42, 0.50):
        d.line([(w * x, h * 0.65), (w * x, h * 0.78)], fill=rgb("#281B16"), width=int(w * 0.018))
    d.line([(w * 0.10, h * 0.78), (w * 0.90, h * 0.78)], fill=rgb("#674A34"), width=int(w * 0.03))


def sunburst(d, w, h, r):
    """Dark dining print: a glowing disc in rings of amber rays."""
    d.rectangle([0, 0, w, h], fill=rgb("#1E1714"))
    cx, cy = w * 0.5, h * 0.47
    for ring, (r0, r1, n, c) in enumerate(
        [
            (0.40, 0.47, 72, "#8A5E2A"),
            (0.31, 0.385, 60, "#C8953D"),
            (0.23, 0.295, 48, "#B5662B"),
            (0.17, 0.215, 36, "#E3B567"),
        ]
    ):
        for k in range(n):
            a = 2 * math.pi * (k + 0.5 * (ring % 2)) / n
            half = math.pi / n * (0.62 - 0.05 * ring)
            o = r.uniform(-0.008, 0.008)
            d.polygon([(cx + w * q * math.cos(b), cy + w * q * math.sin(b))
                       for q, b in ((r0, a - half), (r1 + o, a - half), (r1 + o, a + half), (r0, a + half))], fill=rgb(c))  # fmt: skip
    for q, c in ((0.145, "#D98A2B"), (0.115, "#C8752A"), (0.080, "#E0A040")):
        d.ellipse([cx - w * q, cy - w * q, cx + w * q, cy + w * q], fill=rgb(c))


def portrait(d, w, h, r):
    """Cut-out style portrait of an invented figure: shapes only, nobody in particular."""
    d.rectangle([0, 0, w, h], fill=rgb("#A9C0CC"))
    d.polygon(blob(w * 0.50, h * 0.36, w * 0.33, r, amp=0.16), fill=rgb("#2F4A3B"))  # hair
    d.polygon([(w * 0.08, h), (w * 0.16, h * 0.80), (w * 0.38, h * 0.71), (w * 0.62, h * 0.71), (w * 0.84, h * 0.80),
               (w * 0.92, h)], fill=rgb("#D26A4C"))  # fmt: skip
    d.rectangle([w * 0.42, h * 0.56, w * 0.58, h * 0.74], fill=rgb("#D99A7C"))
    d.ellipse([w * 0.31, h * 0.22, w * 0.69, h * 0.62], fill=rgb("#EDB99A"))
    d.polygon([(w * 0.31, h * 0.34), (w * 0.36, h * 0.22), (w * 0.64, h * 0.20), (w * 0.69, h * 0.34), (w * 0.50, h * 0.285)],
              fill=rgb("#2F4A3B"))  # fmt: skip
    for x in (0.41, 0.59):
        d.ellipse([w * (x - 0.035), h * 0.395, w * (x + 0.035), h * 0.415], fill=rgb("#281B16"))
        d.line([(w * (x - 0.05), h * 0.370), (w * (x + 0.05), h * 0.366)], fill=rgb("#2F4A3B"), width=int(w * 0.014))
    d.line(
        [(w * 0.50, h * 0.40), (w * 0.475, h * 0.485), (w * 0.51, h * 0.488)], fill=rgb("#B8704F"), width=int(w * 0.012)
    )
    d.ellipse([w * 0.445, h * 0.525, w * 0.555, h * 0.550], fill=rgb("#B23A3A"))
    for x in (0.36, 0.64):
        d.ellipse([w * (x - 0.04), h * 0.46, w * (x + 0.04), h * 0.46 + w * 0.08], fill=rgb("#E39A86"))
    for k, c in enumerate(["#E8B84A", "#F2E3CB", "#E08A9A", "#E8B84A", "#F2E3CB"]):  # flower crown
        x, y, s = w * (0.30 + 0.10 * k), h * (0.225 - 0.035 * math.sin(math.pi * k / 4)), w * 0.06
        for p in range(6):
            a = math.pi * p / 3
            d.ellipse([x + s * 0.7 * math.cos(a) - s * 0.5, y + s * 0.7 * math.sin(a) - s * 0.5,
                       x + s * 0.7 * math.cos(a) + s * 0.5, y + s * 0.7 * math.sin(a) + s * 0.5], fill=rgb(c))  # fmt: skip
        d.ellipse([x - s * 0.35, y - s * 0.35, x + s * 0.35, y + s * 0.35], fill=rgb("#7F3040"))


def vintage_vase(d, w, h, r):
    d.rectangle([0, 0, w, h], fill=rgb("#CDBE9E"))
    d.rectangle([0, h * 0.74, w, h], fill=rgb("#8E7A58"))
    d.polygon(blob(w * 0.5, h * 0.66, w * 0.17, r, amp=0.10), fill=rgb("#5E6B5A"))
    for k in range(9):
        a = -math.pi / 2 + (k - 4) * 0.24
        ln = h * r.uniform(0.30, 0.42)
        x, y = w * 0.5 + ln * math.cos(a), h * 0.56 + ln * math.sin(a)
        d.line([(w * 0.5, h * 0.56), (x, y)], fill=rgb("#5A5A3A"), width=max(2, int(w * 0.008)))
        d.polygon(blob(x, y, w * 0.06, r, amp=0.3), fill=rgb(["#A9543F", "#E6D3B0", "#7A3A3A"][k % 3]))


def vintage_hills(d, w, h, r):
    d.rectangle([0, 0, w, h], fill=rgb("#D8C9A6"))
    d.ellipse([w * 0.64, h * 0.16, w * 0.76, h * 0.16 + w * 0.12], fill=rgb("#E9DDBF"))
    for y, amp, c, ph in ((0.50, 0.07, "#A9A27C", 0.4), (0.64, 0.06, "#7F8260", 2.0), (0.80, 0.05, "#565C42", 3.4)):
        d.polygon(
            [(0, h), *[(w * i / 60, h * (y + amp * math.sin(i / 11 + ph))) for i in range(61)], (w, h)], fill=rgb(c)
        )


def vintage_leaf(d, w, h, r):
    d.rectangle([0, 0, w, h], fill=rgb("#E2D6BA"))
    d.line([(w * 0.5, h * 0.90), (w * 0.5, h * 0.14)], fill=rgb("#5A5A3A"), width=max(2, int(w * 0.012)))
    for k in range(7):
        y, ln = h * (0.80 - 0.095 * k), w * (0.36 - 0.026 * k)
        for a in (-0.62, math.pi + 0.62):
            d.polygon(leaf(w * 0.5, y, ln, ln * 0.34, a), fill=rgb("#6A7350" if k % 2 else "#7C8460"))


PIECES = {  # id: (name, w_mm, h_mm, seed, painter)
    "duo_a": ("Abstract pair, left", 900, 1100, 21, duo_a),
    "duo_b": ("Abstract pair, right", 900, 1100, 22, duo_b),
    "meadow": ("Blossoms on a sandy field", 1700, 1250, 31, meadow),
    "kid_fish": ("Kids' print: striped fish", 400, 500, 41, kid_fish),
    "kid_moon": ("Kids' print: moon and stars", 300, 400, 42, kid_moon),
    "sunburst": ("Amber sunburst on black", 1100, 1500, 51, sunburst),
    "portrait": ("Cut-out portrait with a flower crown (invented figure)", 900, 1200, 52, portrait),
    "vintage_vase": ("Vintage-style still life", 400, 500, 53, vintage_vase),
    "vintage_hills": ("Vintage-style landscape", 500, 400, 54, vintage_hills),
    "vintage_leaf": ("Vintage-style botanical", 300, 400, 55, vintage_leaf),
    "kid_bird": ("Kids' print: blue bird", 300, 400, 43, kid_bird),
}


def make_art() -> None:
    ART.mkdir(parents=True, exist_ok=True)
    out = {}
    for pid, (name, wm, hm, seed, fn) in PIECES.items():
        rng = np.random.default_rng(seed)
        w, h = round(wm * PX), round(hm * PX)
        img = Image.new("RGB", (w * SS, h * SS))
        fn(ImageDraw.Draw(img), w * SS, h * SS, rng)
        arr = _save(img.resize((w, h), Image.Resampling.LANCZOS), ART / f"{pid}.jpg", rng)
        mean = arr.reshape(-1, 3).mean(axis=0)
        out[pid] = {
            "name": name, "shape": "rect", "image": f"assets/art/trial_prints/{pid}.jpg",
            "color": "#{:02X}{:02X}{:02X}".format(*(round(v) for v in mean)), "w_mm": wm, "h_mm": hm, "seed": seed,
        }  # fmt: skip
    manifest = {
        "set": "trial_prints",
        "name": "Canvases and children's prints of the decor trials (generated, seeded)",
        "source": "generated by scripts/make_trial_textures.py (own compositions, no copies of the boards' artworks)",
        "made_by": "scripts/make_trial_textures.py",
        "depth_mm": DEPTH_MM,
        "pieces": out,
    }
    (ART / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ repeating surfaces
def patchwork_tiles() -> None:
    """1200 x 1200 mm repeat: rows and columns of 100 and 50 mm hand-glazed tiles in pink, olive, ochre and cream."""
    rng = np.random.default_rng(2104)
    widths = [100, 50, 100, 100, 50] * 3  # = 1200
    heights = [100, 100, 50, 100, 50] * 3
    cols = ["#D9A798", "#C98572", "#E9DCC3", "#8D9464", "#A9B392", "#C9963F", "#B8745A", "#E3C3B2", "#6E7345"]
    n = 1200
    img = Image.new("RGB", (n, n), rgb("#EFE7D8"))
    d = ImageDraw.Draw(img)
    y = 0
    for hh in heights:
        x = 0
        for ww in widths:
            c = np.array(rgb(cols[rng.integers(len(cols))])) * rng.uniform(0.93, 1.06)
            d.rounded_rectangle(
                [x + 2, y + 2, x + ww - 3, y + hh - 3], radius=5, fill=tuple(int(min(255, v)) for v in c)
            )
            x += ww
        y += hh
    assert x == y == n
    _save(img, TEX / "tiles_patchwork.jpg", rng, 3.0)


def marbled_paper() -> None:
    """1200 x 1200 mm seamless marbled wallpaper: warped ochre bands on cream (integer-frequency sines = periodic)."""
    rng = np.random.default_rng(77)
    n = 1200
    v, u = np.meshgrid(np.arange(n) / n, np.arange(n) / n, indexing="ij")
    warp = np.zeros((n, n))
    for _ in range(16):
        a, b = rng.integers(-4, 5), rng.integers(-5, 6)
        warp += (
            rng.uniform(0.4, 1.0) / (1 + math.hypot(a, b)) * np.sin(2 * math.pi * (a * u + b * v) + rng.uniform(0, 6.3))
        )
    s = np.sin(2 * math.pi * (9 * v + 1.15 * warp))
    ochre, cream, dark = (np.array(rgb(c), float) for c in ("#B98627", "#F1E4C6", "#8A5E17"))
    k = np.clip((s + 0.15) * 4, 0, 1)[..., None]
    img = ochre * k + cream * (1 - k)
    line = np.exp(-((s + 0.05) ** 2) / 0.006)[..., None]
    img = img * (1 - 0.6 * line) + dark * 0.6 * line
    _save(Image.fromarray(img.astype(np.uint8)), TEX / "paper_marbled_ochre.jpg", rng, 2.0)


def terracotta_tiles() -> None:
    """900 x 800 mm repeat: upright 75 x 200 mm terracotta stone tiles with cloudy variation."""
    rng = np.random.default_rng(88)
    img = Image.new("RGB", (900, 800), rgb("#D9B79C"))
    d = ImageDraw.Draw(img)
    for i in range(12):
        for j in range(4):
            c = np.array(rgb("#C27A58"), float) * rng.uniform(0.84, 1.14) + rng.uniform(-8, 8, 3)
            d.rectangle(
                [i * 75 + 1, j * 200 + 1, i * 75 + 73, j * 200 + 198], fill=tuple(int(np.clip(v, 0, 255)) for v in c)
            )
    noise = Image.fromarray((rng.random((80, 90)) * 255).astype(np.uint8)).resize((900, 800), Image.Resampling.BICUBIC)
    arr = np.asarray(img, float) * (0.90 + 0.2 * np.asarray(noise, float)[..., None] / 255)
    _save(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)), TEX / "tiles_terracotta.jpg", rng, 3.0)


def striped_rug() -> None:
    """600 x 600 mm repeat: woven stripes across."""
    rng = np.random.default_rng(99)
    cols = ["#8C2F39", "#E8D9BE", "#C8953D", "#5B7FA8", "#E8D9BE", "#D58E86", "#737E4B", "#E8D9BE"]
    img = Image.new("RGB", (600, 600))
    d = ImageDraw.Draw(img)
    for k, c in enumerate(cols):
        d.rectangle([k * 75, 0, k * 75 + 74, 599], fill=rgb(c))
    arr = np.asarray(img, float) * (0.94 + 0.06 * np.sign(np.sin(np.arange(600) * math.pi / 3)))[:, None, None]
    _save(Image.fromarray(arr.astype(np.uint8)), TEX / "rug_stripes.jpg", rng, 7.0)


def shag_runner() -> None:
    """800 x 2400 mm (one rug, no repeat): pink islands in an ochre field with dark brown tufts."""
    rng = np.random.default_rng(111)
    w, h = 400, 1200

    def cloud(cell):
        a = rng.random((h // cell + 2, w // cell + 2)) * 255
        img = Image.fromarray(a.astype(np.uint8)).resize((w, h), Image.Resampling.BICUBIC)
        return np.asarray(img, float) / 255

    v, u = np.meshgrid(np.arange(h) / h, np.arange(w) / w, indexing="ij")
    island = np.maximum(0, 1 - ((u - 0.5) / 0.36) ** 2) * (0.5 + 0.5 * np.cos(2 * math.pi * (3 * v - 0.5)))
    f = island + 0.55 * (cloud(40) - 0.5) + 0.3 * (cloud(14) - 0.5)
    dark = cloud(22) + 0.5 * cloud(8)
    img = np.empty((h, w, 3))
    img[:] = rgb("#D9A23C")
    img[f > 0.42] = rgb("#D9829A")
    img[f > 0.72] = rgb("#C75F80")
    img[dark > 0.98] = rgb("#4A332A")
    img *= (0.82 + 0.3 * rng.random((h, w)))[..., None]
    out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))
    out.save(TEX / "rug_shag_multi.jpg", quality=90, optimize=True)


if __name__ == "__main__":
    TEX.mkdir(parents=True, exist_ok=True)
    make_art()
    patchwork_tiles()
    marbled_paper()
    terracotta_tiles()
    striped_rug()
    shag_runner()
    print("wrote", len(PIECES), "prints and 5 surfaces")
