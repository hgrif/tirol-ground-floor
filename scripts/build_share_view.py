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
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tirol import render_store
from tirol.share_view.status import PLANS, STYLE, sha256, source_glb

PAGE = ROOT / "src" / "tirol" / "share_view" / "index.html"
GLTF_TRANSFORM = "@gltf-transform/cli@4.5.1"  # pinned


# The page is in Dutch (owner 2026-12-09). Tab tooltips: Dutch translation of each plan's English title, used only
# while the title is unchanged; a changed title falls back to English with a warning (update the translation then).
TITLES_NL = {
    "current": (
        "Current situation (1985 house + 1995 extension)",
        "Huidige situatie (woning 1985 + uitbouw 1995)",
    ),
    "optie_1": (
        (
            "Owner sketch option I \u2014 counter pier to pier on the 1985 rear wall, shed with storage wall + reading chair,"
            " hall as on the 1985 drawing, kids' corner, living at the front"
        ),
        (
            "Schets optie I \u2014 aanrecht van penant tot penant langs de achtergevel van 1985, schuur met kastenwand +"
            " leesstoel, hal zoals op de tekening van 1985, kinderhoek, wonen aan de voorkant"
        ),
    ),
    "optie_2": (
        (
            "Owner sketch option II - island perpendicular to the 1985 rear wall, party-wall run wrapping into the old shed,"
            " hall as on the 1985 drawing, Fat Joe U-couch along the end wall, play zone beside it"
        ),
        (
            "Schets optie II \u2014 kookeiland haaks op de achtergevel van 1985, keukenblok langs de woningscheidende wand"
            " dat doorloopt in de oude schuur, hal zoals op de tekening van 1985, Fat Joe U-bank langs de kopgevel, speelhoek ernaast"
        ),
    ),
    "optie_3": (
        (
            "Owner sketch option III \u2014 through-wall counter, shed as recessed appliance cabinets, storage door to the"
            " living room, chaise sofa by the front window, 8-seat organic table"
        ),
        (
            "Schets optie III \u2014 aanrecht door de muur heen, schuur als inbouwkasten voor apparatuur, bergingsdeur naar de"
            " woonkamer, bank met chaise longue bij het voorraam, organische tafel voor 8 personen"
        ),
    ),
    "optie_4": (
        "Owner sketch option IV - living behind the stair, kitchen run from the shrunk storage + island, pier removed",
        "Schets optie IV \u2014 wonen achter de trap, keukenblok vanaf de verkleinde berging + kookeiland, penant verwijderd",
    ),
    "optie_5": (
        (
            "Owner sketch option V - kitchen run on the slanted wall + island, 2.40 m table where the pier was, glass wall,"
            " U-couch on the end wall, two chairs in the shed"
        ),
        (
            "Schets optie V \u2014 keukenblok langs de schuine wand + kookeiland, tafel van 2,40 m waar het penant was, glaze"
            "n wand, U-bank langs de kopgevel, twee fauteuils in de oude schuur"
        ),
    ),
}


def _title(root: Path, plan: str) -> str:
    f = root / "model" / "variants" / f"{plan}.json"
    en = json.loads(f.read_text()).get("title", "") if f.exists() else TITLES_NL["current"][0]
    src, nl = TITLES_NL.get(plan, ("", ""))
    if en == src:
        return nl
    print(f"  {plan}: title changed, no Dutch translation in TITLES_NL; using English", file=sys.stderr)
    return en


def _house(root: Path, plan: str) -> list[float] | None:
    """Plan-coordinate bounds [xmin, ymin, xmax, ymax] (mm) of the walls: the page frames its views on the house
    only, not on the garden/street backdrops around it."""
    f = root / "derived" / plan / "geometry.json"
    if not f.exists():
        return None
    pts = [pt for w in json.loads(f.read_text())["walls"] for pt in w["polygon"]]
    xs, ys = [x for x, _ in pts], [y for _, y in pts]
    return [min(xs), min(ys), max(xs), max(ys)]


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

    if a.src.resolve() == ROOT.resolve():  # GLBs published by a render in another checkout
        render_store.sync_quietly([plan for plan, _ in PLANS])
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
                "house": _house(a.src, plan),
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
    (a.out / "index.html").write_text(PAGE.read_text().replace("__UPDATED__", updated_nl()))  # build date on the page
    print(f"wrote {a.out} ({len(manifest)} plans)")
    return 0


NL_MONTHS = [
    "januari",
    "februari",
    "maart",
    "april",
    "mei",
    "juni",
    "juli",
    "augustus",
    "september",
    "oktober",
    "november",
    "december",
]


def updated_nl(d: date | None = None) -> str:
    """'Bijgewerkt 19 december 2026': the build date (local), shown in the page header."""
    d = d or date.today()
    return f"Bijgewerkt {d.day} {NL_MONTHS[d.month - 1]} {d.year}"


if __name__ == "__main__":
    sys.exit(main())
