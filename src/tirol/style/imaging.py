"""Shared image-encoding and mood-output path helpers for ``tirol.style``."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageOps

from tirol.paths import ROOT, outputs

INPUT_MAX_SIDE = 1536  # downscale every input image (fewer input tokens, smaller requests)


def rel_path(p: Path, root: Path = ROOT) -> str:
    try:
        return str(p.relative_to(root))
    except ValueError:
        return str(p)


def check_path(mood: Path) -> Path:
    return mood.with_name(mood.stem + ".check.json")


def image_bytes(path: Path, max_side: int = INPUT_MAX_SIDE) -> bytes:
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=90)
        return buf.getvalue()


def aspect_ratio(path: Path) -> str:
    with Image.open(path) as im:
        r = im.width / im.height
    options = {"1:1": 1, "4:3": 4 / 3, "3:2": 1.5, "16:9": 16 / 9, "3:4": 0.75, "2:3": 2 / 3, "9:16": 9 / 16}
    return min(options, key=lambda k: abs(options[k] - r))


def attempt_path(job, attempts_dir: Path | None = None, root: Path = ROOT) -> Path:
    """Next free ``<camera>_<n>.png`` in the variant's ``_work/mood_attempts/<style>/``."""
    d = attempts_dir or outputs(job.variant, derived=root / "derived").mood_attempts_dir(job.style)
    d.mkdir(parents=True, exist_ok=True)
    taken = [p.stem.rsplit("_", 1)[1] for p in d.glob(f"{job.camera}_*.png")]
    return d / f"{job.camera}_{1 + max((int(n) for n in taken if n.isdigit()), default=0)}.png"
