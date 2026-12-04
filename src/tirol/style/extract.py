"""Extract pixel-verified colour palettes and moodboard sheets from a folder of inspiration images.

Uses CIE Lab k-means clustering (OpenCV + Pillow + NumPy) so hex values and recurrence statistics are always
computed from image pixels rather than estimated by eye. Raw images in `data/inspiratie/` are never modified.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import cv2
import matplotlib
import numpy as np
from PIL import Image, ImageOps

from tirol.plan import ROOT

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".avif"}


def _register_heif() -> None:
    try:
        import pillow_heif

        pillow_heif.register_heif_opener()
    except ImportError:
        pass


def list_inspiration_images(image_dir: Path, recursive: bool = True) -> list[Path]:
    if not image_dir.is_dir():
        return []
    it = image_dir.rglob("*") if recursive else image_dir.iterdir()
    return sorted(
        (p for p in it if p.is_file() and p.suffix.lower() in IMAGE_EXTS and not p.name.startswith(".")),
        key=lambda p: p.relative_to(image_dir).as_posix(),
    )


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


def _lab_to_rgb(lab: np.ndarray) -> tuple[int, int, int]:
    """Convert a single OpenCV uint8-scale Lab triplet (L:0..255, a:0..255, b:0..255) to RGB 0..255."""
    px = np.clip(np.round(lab), 0, 255).astype(np.uint8).reshape(1, 1, 3)
    rgb = cv2.cvtColor(px, cv2.COLOR_LAB2RGB)[0, 0]
    return int(rgb[0]), int(rgb[1]), int(rgb[2])


def _classify_swatch(lab: np.ndarray) -> tuple[str, str]:
    """Heuristic role & short human label from OpenCV Lab triplet."""
    L, a, b = float(lab[0]), float(lab[1]) - 128.0, float(lab[2]) - 128.0
    chroma = math.hypot(a, b)
    hue_deg = math.degrees(math.atan2(b, a)) % 360.0
    lightness = L / 2.55  # 0..100

    if chroma < 9.0:
        if lightness > 80:
            return "neutral", "warm white" if b > 2 else "off-white"
        if lightness > 55:
            return "neutral", "light greige" if b > 2 else "light grey"
        if lightness > 30:
            return "metal", "warm taupe" if b > 2 else "mid grey"
        return "metal", "charcoal"
    if 15.0 <= hue_deg <= 90.0 and chroma < 38.0 and 25.0 <= lightness <= 78.0:
        return "wood", "light oak" if lightness > 55 else "warm oak/walnut"
    if 90.0 < hue_deg <= 175.0:
        return "foliage", "sage/olive green" if chroma < 28 else "vibrant green"
    if chroma >= 22.0 or hue_deg > 175.0 or hue_deg < 15.0:
        if hue_deg < 35 or hue_deg > 330:
            return "accent", "terracotta/coral"
        if 35 <= hue_deg < 85:
            return "accent", "ochre/mustard"
        if 175 <= hue_deg < 265:
            return "accent", "cobalt/slate blue"
        return "accent", "plum/berry accent"
    return "neutral", "warm sand"


def _kmeans_lab(pixels_lab: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
    """Deterministic OpenCV k-means returning (centers_lab, share) sorted by share descending."""
    n = len(pixels_lab)
    k = max(1, min(k, n))
    if n == 0:
        return np.zeros((0, 3), dtype=np.float32), np.zeros((0,), dtype=np.float32)
    cv2.setRNGSeed(42)
    data = pixels_lab.astype(np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.5)
    _, labels, centers = cv2.kmeans(data, k, None, criteria, 5, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.ravel(), minlength=k).astype(np.float64)
    shares = counts / counts.sum()
    order = np.argsort(-shares)
    return centers[order], shares[order]


def _load_rgb_pixels(path: Path, max_dim: int = 384, thumb_out: Path | None = None) -> tuple[np.ndarray, Image.Image]:
    _register_heif()
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        if thumb_out is not None:
            thumb_out.parent.mkdir(parents=True, exist_ok=True)
            im.save(thumb_out, format="JPEG", quality=88)
        arr = np.asarray(im, dtype=np.uint8)
        return arr, im.copy()


def _sample_lab_pixels(rgb_arr: np.ndarray, max_samples: int = 12000) -> np.ndarray:
    lab = cv2.cvtColor(rgb_arr, cv2.COLOR_RGB2LAB).reshape(-1, 3)
    # Exclude clipped blacks and blown highlights unless that drops almost everything
    mask = (lab[:, 0] >= 12) & (lab[:, 0] <= 248)
    filtered = lab[mask] if mask.sum() > 200 else lab
    if len(filtered) > max_samples:
        idx = np.linspace(0, len(filtered) - 1, max_samples, dtype=int)
        filtered = filtered[idx]
    return filtered


def extract_palette(
    image_dir: Path,
    name: str = "inspiratie",
    k_global: int = 10,
    k_per_image: int = 5,
    out_converted: Path | None = None,
    out_figure: Path | None = None,
    max_sheet_images: int = 80,
) -> dict:
    """Compute per-image and global Lab palettes from `image_dir`, plus a moodboard contact sheet PNG."""
    images = list_inspiration_images(image_dir)
    if not images:
        raise FileNotFoundError(f"no supported inspiration images found in {image_dir}")

    conv_dir = out_converted or (ROOT / "data/converted/inspiratie" / name)
    conv_dir.mkdir(parents=True, exist_ok=True)
    fig_path = out_figure or (ROOT / "docs/figures" / f"style_palette_{name}.png")
    fig_path.parent.mkdir(parents=True, exist_ok=True)

    per_image: list[dict] = []
    all_samples: list[np.ndarray] = []
    per_image_samples: list[np.ndarray] = []
    thumbs: list[tuple[str, Image.Image, list[dict]]] = []

    for img_path in images:
        rel = img_path.relative_to(image_dir)
        rel_key = rel.as_posix()
        thumb_stem = "__".join(rel.with_suffix("").parts)
        thumb_path = conv_dir / f"{thumb_stem}.jpg"
        rgb_arr, pil_im = _load_rgb_pixels(img_path, max_dim=400, thumb_out=thumb_path)
        lab_px = _sample_lab_pixels(rgb_arr, max_samples=6000)
        per_image_samples.append(lab_px)
        all_samples.append(lab_px)

        centers, shares = _kmeans_lab(lab_px, k_per_image)
        swatches = []
        for c, sh in zip(centers, shares):
            rgb = _lab_to_rgb(c)
            role, label = _classify_swatch(c)
            swatches.append(
                {
                    "hex": _rgb_to_hex(rgb),
                    "rgb": list(rgb),
                    "role": role,
                    "name": label,
                    "pixel_share": round(float(sh), 4),
                }
            )
        per_image.append(
            {
                "file": rel_key,
                "swatches": swatches,
                "mean_warmth_b": round(float(np.mean(lab_px[:, 2]) - 128.0), 2),
                "mean_chroma": round(
                    float(np.mean(np.hypot(lab_px[:, 1].astype(float) - 128.0, lab_px[:, 2].astype(float) - 128.0))),
                    2,
                ),
            }
        )
        thumbs.append((rel.with_suffix("").as_posix(), pil_im, swatches))

    stacked = np.vstack(all_samples)
    g_centers, g_shares = _kmeans_lab(stacked, k_global)

    global_swatches: list[dict] = []
    for c, sh in zip(g_centers, g_shares):
        rgb = _lab_to_rgb(c)
        role, label = _classify_swatch(c)
        # Count how many images have >= 2% pixels within Lab distance 20 of this cluster centre
        img_hits = 0
        for px in per_image_samples:
            dists = np.linalg.norm(px.astype(np.float32) - c.reshape(1, 3), axis=1)
            if float(np.mean(dists < 20.0)) >= 0.02:
                img_hits += 1
        global_swatches.append(
            {
                "hex": _rgb_to_hex(rgb),
                "rgb": list(rgb),
                "role": role,
                "name": label,
                "pixel_share": round(float(sh), 4),
                "image_count": img_hits,
            }
        )

    summary = {
        "name": name,
        "source_dir": str(image_dir),
        "image_count": len(images),
        "images": [p.relative_to(image_dir).as_posix() for p in images],
        "mean_warmth_b": round(float(np.mean(stacked[:, 2]) - 128.0), 2),
        "mean_chroma": round(
            float(np.mean(np.hypot(stacked[:, 1].astype(float) - 128.0, stacked[:, 2].astype(float) - 128.0))),
            2,
        ),
        "global_palette": global_swatches,
        "per_image": per_image,
        "figure": str(fig_path),
    }

    (conv_dir / "palette_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    sheet_thumbs = thumbs
    if len(thumbs) > max_sheet_images:
        sample_idx = np.linspace(0, len(thumbs) - 1, max_sheet_images, dtype=int)
        sheet_thumbs = [thumbs[i] for i in sample_idx]
    _render_moodboard_sheet(sheet_thumbs, global_swatches, summary, fig_path)
    return summary


def _render_moodboard_sheet(
    thumbs: list[tuple[str, Image.Image, list[dict]]],
    global_swatches: list[dict],
    summary: dict,
    out_path: Path,
) -> None:
    n = len(thumbs)
    total_n = int(summary.get("image_count", n))
    cols = min(5, max(1, n))
    rows = math.ceil(n / cols)
    fig_w = max(12.0, cols * 3.0)
    fig_h = rows * 3.1 + 3.2

    fig = plt.figure(figsize=(fig_w, fig_h), dpi=150, facecolor="#FAF9F6")
    gs = fig.add_gridspec(rows + 1, cols, height_ratios=[*([1.0] * rows), 0.95], hspace=0.35, wspace=0.14)

    sample_note = f", showing {n} sampled" if n < total_n else ""
    fig.suptitle(
        f"Tirol 104 — Pixel-extracted style palette ({summary['name']}, {total_n} images{sample_note}, "
        f"warmth b*={summary['mean_warmth_b']:+.1f}, chroma={summary['mean_chroma']:.1f})",
        fontsize=12,
        fontweight="bold",
        y=0.985,
    )

    for idx, (stem, im, swatches) in enumerate(thumbs):
        r, c = divmod(idx, cols)
        ax = fig.add_subplot(gs[r, c])
        ax.imshow(im)
        ax.set_xticks([])
        ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_edgecolor("#CCCCCC")
            sp.set_linewidth(0.6)
        ax.set_title(stem[:24], fontsize=8, pad=3)

        # Draw per-image colour bar underneath
        bar_ax = ax.inset_axes([0.0, -0.14, 1.0, 0.11])
        bar_ax.set_xlim(0, 1)
        bar_ax.set_ylim(0, 1)
        bar_ax.axis("off")
        x0 = 0.0
        for sw in swatches:
            w = sw["pixel_share"]
            bar_ax.add_patch(Rectangle((x0, 0), w, 1, facecolor=sw["hex"], edgecolor="none"))
            x0 += w

    # Hide unused grid slots
    for idx in range(n, rows * cols):
        r, c = divmod(idx, cols)
        fig.add_subplot(gs[r, c]).axis("off")

    # Bottom row: global swatches with hex, role, share %, and recurrence
    ax_pal = fig.add_subplot(gs[rows, :])
    ax_pal.set_xlim(0, max(1, len(global_swatches)))
    ax_pal.set_ylim(0, 1.25)
    ax_pal.axis("off")
    ax_pal.set_title("Global dominant palette (CIE Lab k-means across all inspiration images)", fontsize=10, pad=6)

    for i, sw in enumerate(global_swatches):
        ax_pal.add_patch(
            Rectangle((i + 0.06, 0.44), 0.88, 0.72, facecolor=sw["hex"], edgecolor="#666666", linewidth=0.7)
        )
        pct = sw["pixel_share"] * 100.0
        txt = f"{sw['hex']}\n{sw['role']}: {sw['name']}\n{pct:.1f}% ({sw['image_count']}/{total_n} imgs)"
        ax_pal.text(i + 0.5, 0.37, txt, ha="center", va="top", fontsize=7.5, color="#222222")

    fig.savefig(out_path, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
