"""Render decor trials (model/trials/<name>.json, docs/tools/decor_trials.md) in Blender, style tirol_main.

    uv run python scripts/blender/render_trial.py <name> [<name> …] | --all [--check] [--engine eevee|cycles]
                                                  [--samples N] [--resolution WxH]

Each trial: fit check -> derived/_trials/<name>/geometry.json -> its cameras -> derived/_trials/<name>/<camera>.png
(plus derived/_trials/overview.jpg with every trial).
`--check` stops after the fit check. Uses the shared render queue (src/tirol/render_queue.py).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import SCRIPT, find_blender

from tirol import render_queue, render_store
from tirol.paths import ROOT, trials_dir
from tirol.render_store import TRIALS
from tirol.trials import check_trial, export_trial, list_trials, load_trial, out_dir


def overview() -> Path | None:
    """derived/_trials/overview.jpg: every trial picture with its title (landscape cells; portraits are fitted)."""
    from PIL import Image, ImageDraw, ImageFont

    shots = [(t, out_dir(n) / f"{c}.png") for n in list_trials() for t in [load_trial(n)] for c in t.render]
    shots = [(t, f) for t, f in shots if f.is_file()]
    if not shots:
        return None
    w, h, cap, cols = 900, 600, 40, 3
    sheet = Image.new("RGB", (cols * (w + 10) + 10, -(-len(shots) // cols) * (h + cap + 10) + 10), "white")
    draw, font = ImageDraw.Draw(sheet), ImageFont.load_default(size=22)
    for k, (t, f) in enumerate(shots):
        x, y = 10 + (k % cols) * (w + 10), 10 + (k // cols) * (h + cap + 10)
        draw.text((x, y + 6), f"{t.title} ({t.variant}, {f.stem})", fill="black", font=font)
        with Image.open(f) as im:
            im = im.convert("RGB")
            im.thumbnail((w, h), Image.Resampling.LANCZOS)
            sheet.paste(im, (x + (w - im.width) // 2, y + cap))
    path = out_dir("overview.jpg")
    sheet.save(path, quality=88)
    return path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--check", action="store_true", help="fit check only, no Blender")
    ap.add_argument("--engine", choices=["eevee", "cycles", "workbench"], default="cycles")
    ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--resolution", default="1200x800")
    a = ap.parse_args()
    names = [n for n in list_trials() if not load_trial(n).adopted] if a.all else a.names
    if not names:
        ap.error("name a trial or use --all: " + ", ".join(list_trials()))
    failed = []
    for name in names:
        t = load_trial(name)
        if t.adopted:
            print(f"## {name}: adopted in {t.variant}, not rendered as a trial")
            continue
        geometry = export_trial(t)
        problems = check_trial(t)
        print(f"## {name} ({t.variant}): {t.title}")
        for p in problems:
            print("  ", p)
        hard = [p for p in problems if not p.startswith(("note:", "warning:"))]
        if hard:
            print(f"   {len(hard)} item(s) do not fit: not rendered")
            failed.append(name)
            continue
        if a.check:
            continue
        work = out_dir(name) / "_work"
        cmd = [
            find_blender(), "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(SCRIPT), "--",
            "--geometry", str(geometry), "--out", str(work), "--style", "tirol_main", "--renders-subdir", "views",
            "--only", ",".join(f"eye/{c}" for c in t.render), "--angles", "0", "--engine", a.engine,
            "--samples", str(a.samples), "--resolution", a.resolution,
        ]  # fmt: skip
        with render_queue.render_slot(f"trial {name}", root=ROOT):
            r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
        for line in (r.stdout + r.stderr).splitlines():
            if any(k in line for k in ("WARNING", "Error:", "Traceback", "[build_model] rendered")):
                print("  ", line)
        if r.returncode:
            print((r.stdout + r.stderr)[-3000:])
            failed.append(name)
            continue
        for c in t.render:
            (work / "views/eye" / f"{c}.png").replace(out_dir(name) / f"{c}.png")
        # share the trial pictures with other checkouts (docs/tools/render_store.md)
        render_store.publish_keyless(TRIALS, trials_dir(), [out_dir(name) / f"{c}.png" for c in t.render])
    if not a.check:
        print("overview:", overview())
    print("failed:", ", ".join(failed) if failed else "none")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
