"""(Re)build our own furniture GLBs for the Pascal export with Blender (headless; no render, no render queue).

    uv run python scripts/build_item_glbs.py                  # every key in tirol.pascal.OWN_GLBS
    uv run python scripts/build_item_glbs.py sofa_fat_joe     # just these library keys

Writes assets/furniture/<key>.glb (committed: small, and the Pascal export then works without Blender). The models
come from the styled builders in scripts/blender/furniture.py (see scripts/blender/build_item_glbs.py). Rebuild after
changing those builders, then re-export (`uv run tirol pascal <name> --open`): the scene references each file by its
sha256 (`artifact://<sha256>`), so a rebuilt file is a new artifact. See docs/tools/pascal_editor.md.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/blender"))
from run import find_blender

from tirol.pascal import OWN_GLBS, glb_info


def main(keys: list[str]) -> None:
    unknown = sorted(set(keys) - set(OWN_GLBS))
    if unknown:
        raise SystemExit(f"not an own GLB: {unknown}; known: {sorted(OWN_GLBS)}")
    keys = keys or sorted(OWN_GLBS)
    script = ROOT / "scripts/blender/build_item_glbs.py"
    cmd = [find_blender(), "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(script), "--",
           str(ROOT), *keys]  # fmt: skip
    subprocess.run(cmd, check=True)
    for k in keys:
        info = glb_info(ROOT / OWN_GLBS[k]["path"])
        dims = " x ".join(f"{v:.3f}" for v in info["dimensions"])
        print(f"{k}: {OWN_GLBS[k]['path']}  {dims} m (w x h x d)  sha256 {info['sha256'][:12]}…")


if __name__ == "__main__":
    main(sys.argv[1:])
