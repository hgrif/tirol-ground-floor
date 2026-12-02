"""Find the Blender binary and run the headless build + render.

    uv run python scripts/blender/run.py            # build .blend/.glb + renders from geometry.json
    uv run python scripts/blender/run.py --refresh  # first `tirol all` (validate + export geometry.json)
    uv run python scripts/blender/run.py --no-render --engine workbench   # extra args go to build_model.py

Blender is looked up in: $BLENDER_BIN, `blender` on PATH (Homebrew wrapper /opt/homebrew/bin/blender),
/Applications/Blender.app/Contents/MacOS/Blender.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/blender/build_model.py"
CANDIDATES = [
    os.environ.get("BLENDER_BIN"),
    shutil.which("blender"),
    "/Applications/Blender.app/Contents/MacOS/Blender",
    str(Path.home() / "Applications/Blender.app/Contents/MacOS/Blender"),
]


def find_blender() -> str:
    for c in CANDIDATES:
        if c and Path(c).exists():
            return c
    raise SystemExit("Blender not found: `brew install --cask blender` or set BLENDER_BIN=/path/to/Blender")


def main() -> None:
    args = sys.argv[1:]
    if "--refresh" in args:
        args.remove("--refresh")
        subprocess.run([sys.executable, "-m", "tirol.cli", "all"], cwd=ROOT, check=True)
    blender = find_blender()
    geometry = ROOT / "model/derived/geometry.json"
    if not geometry.exists():
        raise SystemExit(f"{geometry} missing: run `uv run tirol all` (or pass --refresh)")
    cmd = [
        blender, "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(SCRIPT), "--",
        "--geometry", str(geometry), "--out", str(ROOT / "model/derived"), *args,
    ]  # fmt: skip
    print("+", " ".join(cmd), flush=True)
    raise SystemExit(subprocess.run(cmd, check=False, cwd=ROOT).returncode)


if __name__ == "__main__":
    main()
