"""Bundle the Blender-built ground-floor GLBs into a read-only 3D "share view" folder.

Reads derived/<plan>/model/model.glb (gitignored, built by scripts/blender/run.py), compresses each with
gltf-transform (meshopt + webp textures <= 1024) and writes <out>/{index.html, plans.json, models/<plan>.glb}.
Publish <out>/ as an artifact (docs/tools/share_view.md). Nothing is published or rendered here.

    uv run python scripts/build_share_view.py [--src <repo root with derived/>] [--out site_share]
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "src" / "tirol" / "share_view" / "index.html"
GLTF_TRANSFORM = "@gltf-transform/cli@4.5.1"  # pinned
# optie_4 is paused (CLAUDE.md), so it is not shared.
PLANS = [("current", "Current"), ("optie_1", "Option 1"), ("optie_2", "Option 2"), ("optie_3", "Option 3")]


def _title(root: Path, plan: str) -> str:
    f = root / "model" / "variants" / f"{plan}.json"
    if not f.exists():
        return "Current situation (1985 house + 1995 extension)"
    return json.loads(f.read_text()).get("title", "")


def _compress(npx: str | None, src: Path, dst: Path) -> bool:
    if not npx:
        return False
    cmd = [npx, "--yes", GLTF_TRANSFORM, "optimize", str(src), str(dst)]
    cmd += ["--compress", "meshopt", "--texture-compress", "webp", "--texture-size", "1024"]
    r = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"  gltf-transform failed for {src.name}: {r.stderr.strip().splitlines()[-1:]}", file=sys.stderr)
    return r.returncode == 0 and dst.exists()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--src", type=Path, default=ROOT, help="repo root containing derived/ (default: this repo)")
    ap.add_argument("--out", type=Path, default=ROOT / "site_share")
    a = ap.parse_args()

    npx = shutil.which("npx")
    if not npx:
        print("npx not found: copying GLBs UNCOMPRESSED (~24 MB each). Install Node.js to compress.", file=sys.stderr)

    models = a.out / "models"
    models.mkdir(parents=True, exist_ok=True)
    manifest = []
    for plan, label in PLANS:
        src = a.src / "derived" / plan / "model" / "model.glb"
        if not src.exists():
            print(f"skip {plan}: {src} missing (build it with scripts/blender/run.py)", file=sys.stderr)
            continue
        dst = models / f"{plan}.glb"
        ok = _compress(npx, src, dst)
        if not ok:
            shutil.copyfile(src, dst)
        before, after = src.stat().st_size, dst.stat().st_size
        print(f"{plan}: {before / 1e6:.2f} MB -> {after / 1e6:.2f} MB{'' if ok else ' (uncompressed)'}")
        manifest.append(
            {
                "name": plan,
                "label": label,
                "title": _title(a.src, plan),
                "file": f"models/{plan}.glb",
                "bytes": after,
                "meshopt": ok,
            }
        )
    if not manifest:
        print("no models found; nothing built", file=sys.stderr)
        return 1
    (a.out / "plans.json").write_text(json.dumps({"plans": manifest}, indent=1))
    shutil.copyfile(PAGE, a.out / "index.html")
    print(f"wrote {a.out} ({len(manifest)} plans)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
