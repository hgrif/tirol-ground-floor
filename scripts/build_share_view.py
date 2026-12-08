"""Bundle the Blender-built ground-floor GLBs into a read-only 3D "share view" folder.

Reads derived/<plan>/model/model_tirol_main.glb (status.STYLE; gitignored, built by scripts/blender/run.py --style tirol_main --glb --no-render), compresses each with
gltf-transform (quantized geometry + webp textures <= 1024; no meshopt/draco, whose WebAssembly decoders the host CSP blocks) and writes <out>/{index.html, plans.json, models/<plan>.json}.
Each model is stored as glTF JSON with its binary buffer embedded as a base64 data URI, because the artifact host
does not serve .glb files (it serves .json); GLTFLoader.parse reads either form.
Publish <out>/ as an artifact (docs/tools/share_view.md). Nothing is published or rendered here.

    uv run python scripts/build_share_view.py [--src <repo root with derived/>] [--out site_share]
"""

from __future__ import annotations

import argparse
import base64
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tirol.share_view.status import PLANS, STYLE, sha256, source_glb

PAGE = ROOT / "src" / "tirol" / "share_view" / "index.html"
GLTF_TRANSFORM = "@gltf-transform/cli@4.5.1"  # pinned


def _title(root: Path, plan: str) -> str:
    f = root / "model" / "variants" / f"{plan}.json"
    if not f.exists():
        return "Current situation (1985 house + 1995 extension)"
    return json.loads(f.read_text()).get("title", "")


def _compress(npx: str | None, src: Path, dst: Path) -> bool:
    if not npx:
        return False
    cmd = [npx, "--yes", GLTF_TRANSFORM, "optimize", str(src), str(dst)]
    cmd += ["--compress", "quantize", "--texture-compress", "webp", "--texture-size", "1024"]
    r = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"  gltf-transform failed for {src.name}: {r.stderr.strip().splitlines()[-1:]}", file=sys.stderr)
    return r.returncode == 0 and dst.exists()


def _glb_to_embedded_json(glb: Path, dst: Path) -> None:
    """GLB -> glTF JSON with the BIN chunk as a data URI on buffers[0] (bufferViews and images untouched)."""
    data = glb.read_bytes()
    if data[:4] != b"glTF":
        raise ValueError(f"{glb} is not a GLB")
    off, doc, binary = 12, None, b""
    while off < len(data):
        length = int.from_bytes(data[off : off + 4], "little")
        kind = data[off + 4 : off + 8]
        chunk = data[off + 8 : off + 8 + length]
        if kind == b"JSON":
            doc = json.loads(chunk)
        elif kind == b"BIN\x00":
            binary = chunk
        off += 8 + length
    if doc is None:
        raise ValueError(f"{glb} has no JSON chunk")
    if binary:
        buf0 = doc["buffers"][0]
        buf0["uri"] = "data:application/octet-stream;base64," + base64.b64encode(binary).decode("ascii")
        buf0["byteLength"] = buf0.get("byteLength", len(binary))
    dst.write_text(json.dumps(doc, separators=(",", ":")))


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
    sources = {}
    for plan, label in PLANS:
        src = source_glb(a.src, plan)
        if not src.exists():
            print(
                f"skip {plan}: {src} missing (build it with scripts/blender/run.py --style {STYLE} --glb --no-render)",
                file=sys.stderr,
            )
            continue
        sources[plan] = sha256(src)
        tmp = models / f"{plan}.glb"
        ok = _compress(npx, src, tmp)
        if not ok:
            shutil.copyfile(src, tmp)
        dst = models / f"{plan}.json"
        _glb_to_embedded_json(tmp, dst)
        tmp.unlink()
        before, after = src.stat().st_size, dst.stat().st_size
        print(f"{plan}: {before / 1e6:.2f} MB -> {after / 1e6:.2f} MB{'' if ok else ' (uncompressed)'}")
        manifest.append(
            {
                "name": plan,
                "label": label,
                "title": _title(a.src, plan),
                "file": f"models/{plan}.json",
                "bytes": after,
                "compressed": ok,
            }
        )
    if not manifest:
        print("no models found; nothing built", file=sys.stderr)
        return 1
    # source hashes of this bundle; after publishing: `tirol share-view-status --mark-published <version>`
    (a.out / "source.json").write_text(json.dumps(sources, indent=1) + "\n")
    (a.out / "plans.json").write_text(json.dumps({"plans": manifest}, indent=1))
    shutil.copyfile(PAGE, a.out / "index.html")
    print(f"wrote {a.out} ({len(manifest)} plans)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
