"""Where the Blender binary is: $BLENDER_BIN, `blender` on PATH, /Applications/Blender.app, ~/Applications/Blender.app.

Shared by scripts/blender/run.py (which gives up when Blender is absent), the dashboard and the render store (which
only need it to compute a checkout's render input key, and fall back when it is absent).
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Iterable
from pathlib import Path


def candidates() -> list[str | None]:
    return [
        os.environ.get("BLENDER_BIN"),
        shutil.which("blender"),
        "/Applications/Blender.app/Contents/MacOS/Blender",
        str(Path.home() / "Applications/Blender.app/Contents/MacOS/Blender"),
    ]


def locate(cands: Iterable[str | None] | None = None) -> str | None:
    """The first existing Blender binary, or None."""
    for c in candidates() if cands is None else cands:
        if c and Path(c).exists():
            return c
    return None
