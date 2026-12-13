"""Download the Poly Haven (CC0) furniture models + HDRI listed in assets/furniture/manifest.json.

Models come as glTF (+ textures) and are packed into a single self-contained .glb with Blender, so the styled
render (`scripts/blender/furniture.py::try_import_glb`) can load them. Files that already exist are skipped.

    uv run python scripts/fetch_assets.py            # fetch what is missing
    uv run python scripts/fetch_assets.py --force    # re-download everything
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "assets/furniture/manifest.json"
FURN_DIR = ROOT / "assets/furniture"
HDRI_DIR = ROOT / "assets/hdri"
API = "https://api.polyhaven.com"
UA = {"User-Agent": "tirol-ground-floor-renderer/1.0"}

sys.path.insert(0, str(ROOT / "scripts/blender"))
from run import find_blender

PACK_GLB = """
import bpy, sys
src, dst = sys.argv[sys.argv.index('--') + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
bpy.ops.export_scene.gltf(filepath=dst, export_format='GLB', export_image_format='AUTO')
"""


def get_json(url: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.load(r)


def _safe_subpath(base: Path, rel: str) -> Path:
    base_resolved = base.resolve()
    target = (base_resolved / rel).resolve()
    if not target.is_relative_to(base_resolved) or target == base_resolved:
        raise ValueError(f"refusing unsafe remote path outside temp dir: {rel!r}")
    return target


def download(url: str, dest: Path, md5: str | None = None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp", dir=dest.parent)
    tmp_path = Path(tmp_name)
    try:
        h = hashlib.md5()
        with (
            os.fdopen(fd, "wb") as f,
            urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r,
        ):
            while chunk := r.read(65536):
                f.write(chunk)
                h.update(chunk)
        if md5 and h.hexdigest() != md5:
            raise SystemExit(f"md5 mismatch for {url}")
        os.replace(tmp_path, dest)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def fetch_model(asset: str, res: str, blender: str, force: bool) -> Path:
    out = FURN_DIR / f"{asset}.glb"
    if out.exists() and not force:
        print(f"[skip] {out.relative_to(ROOT)}")
        return out
    files = get_json(f"{API}/files/{asset}")
    g = files["gltf"][res]["gltf"]
    with tempfile.TemporaryDirectory() as tmp:
        tmpd = Path(tmp)
        gltf = _safe_subpath(tmpd, Path(g["url"].split("?")[0]).name)
        download(g["url"], gltf, g.get("md5"))
        for rel, inc in g.get("include", {}).items():
            download(inc["url"], _safe_subpath(tmpd, rel), inc.get("md5"))
        script = tmpd / "pack.py"
        script.write_text(PACK_GLB)
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp_out = out.parent / f".{out.stem}.{os.getpid()}.tmp.glb"
        try:
            subprocess.run(
                [
                    blender,
                    "-b",
                    "--factory-startup",
                    "--python-exit-code",
                    "1",
                    "--python",
                    str(script),
                    "--",
                    str(gltf),
                    str(tmp_out),
                ],
                check=True,
                capture_output=True,
            )
            os.replace(tmp_out, out)
        except BaseException:
            tmp_out.unlink(missing_ok=True)
            raise
    print(f"[ok]   {out.relative_to(ROOT)} ({out.stat().st_size / 1e6:.1f} MB)")
    return out


def fetch_hdri(asset: str, res: str, force: bool) -> Path:
    out = HDRI_DIR / f"{asset}_{res}.hdr"
    if out.exists() and not force:
        print(f"[skip] {out.relative_to(ROOT)}")
        return out
    f = get_json(f"{API}/files/{asset}")["hdri"][res]["hdr"]
    download(f["url"], out, f.get("md5"))
    print(f"[ok]   {out.relative_to(ROOT)} ({out.stat().st_size / 1e6:.1f} MB)")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    man = json.loads(MANIFEST.read_text())
    blender = find_blender()
    res = man.get("resolution", "1k")
    for asset in man.get("models", {}):
        fetch_model(asset, res, blender, args.force)
    for asset, spec in man.get("hdris", {}).items():
        fetch_hdri(asset, spec.get("resolution", "2k"), args.force)
    if shutil.which("du"):
        subprocess.run(["du", "-sh", str(FURN_DIR), str(HDRI_DIR)], check=False)


if __name__ == "__main__":
    main()
