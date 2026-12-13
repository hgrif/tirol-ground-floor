"""Is the published share view (claude.ai 3D viewer, docs/tools/share_view.md) behind the local Blender models?

The page shows compressed copies of derived/<plan>/model/model_<STYLE>.glb (the styled Blender model, owner 2026-12-08). `scripts/build_share_view.py` records the sha256 of
each source GLB in site_share/source.json; after a publish, `tirol share-view-status --mark-published <version>` copies
that into the committed stamp docs/tools/share_view_published.json. The status compares the stamp with the GLBs on
disk now: a plan is stale when its Blender model changed since the publish.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

from tirol.paths import ROOT, plan_glb

STAMP = ROOT / "docs" / "tools" / "share_view_published.json"
SLUG = "75c77520-d74c-4d16-abb3-5a8bd6695d71"
URL = "https://claude.ai/artifact/FYYaQnCS8GEmXN89xSNGCY"
# Style profile of the shared models: built with `scripts/blender/run.py [--variant <v>] --style tirol_main --glb --no-render`.
STYLE = "tirol_main"
# (plan, tab label in the share view; the page is in Dutch, owner 2026-12-09)
PLANS = [
    ("current", "Huidig"),
    ("optie_1", "Optie 1"),
    ("optie_2", "Optie 2"),
    ("optie_3", "Optie 3"),
    ("optie_4", "Optie 4"),
    ("optie_5", "Optie 5"),
]


def source_glb(root: Path, plan: str) -> Path:
    return plan_glb(plan, style=STYLE, derived=root / "derived")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_stamp(stamp: Path = STAMP) -> dict:
    return json.loads(stamp.read_text()) if stamp.exists() else {}


def status(root: Path = ROOT, stamp: Path = STAMP) -> list[tuple[str, str]]:
    """[(plan, state)] with state 'current' | 'stale' | 'unpublished' | 'no model'."""
    published = load_stamp(stamp).get("sources", {})
    out = []
    for plan, _ in PLANS:
        glb = source_glb(root, plan)
        if not glb.exists():
            out.append((plan, "no model"))
        elif plan not in published:
            out.append((plan, "unpublished"))
        else:
            out.append((plan, "current" if sha256(glb) == published[plan] else "stale"))
    return out


def stale_plans(root: Path = ROOT, stamp: Path = STAMP) -> list[str]:
    return [p for p, s in status(root, stamp) if s in ("stale", "unpublished")]


def hint(root: Path = ROOT, stamp: Path = STAMP) -> str | None:
    """One line for the end of a Blender run, or None when the share view is up to date."""
    stale = stale_plans(root, stamp)
    if not stale:
        return None
    return (f"[share view] the published 3D viewer is behind for {', '.join(stale)}: ask Claude to "
            f"\"republish the share view\" ({URL})")  # fmt: skip


def mark_published(version: str, source_json: Path, stamp: Path = STAMP) -> dict:
    """Record a publish: the source hashes the bundle was built from (site_share/source.json) + artifact version."""
    sources = json.loads(source_json.read_text())
    data = {
        "slug": SLUG,
        "url": URL,
        "version": version,
        "published": dt.date.today().isoformat(),
        "sources": sources,
    }
    stamp.write_text(json.dumps(data, indent=1) + "\n")
    return data


def main(args: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="tirol share-view-status",
        description="Check whether the published 3D share view is behind the local Blender GLB models.",
    )
    ap.add_argument(
        "--mark-published",
        metavar="VERSION",
        help="record a publish of <VERSION> (using --source, default site_share/source.json)",
    )
    ap.add_argument(
        "--source",
        type=Path,
        default=None,
        help="path to source.json (only with --mark-published; default site_share/source.json)",
    )
    try:
        ns = ap.parse_args(args)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    if ns.source is not None and ns.mark_published is None:
        ap.print_usage()
        print("tirol share-view-status: error: --source requires --mark-published")
        return 2
    if ns.mark_published is not None:
        src = ns.source if ns.source is not None else ROOT / "site_share" / "source.json"
        data = mark_published(ns.mark_published, src)
        print(f"stamp {STAMP.relative_to(ROOT)}: version {data['version']}, {len(data['sources'])} plans")
        return 0
    stamp = load_stamp()
    print(f"share view {URL}: published version {stamp.get('version', '?')} on {stamp.get('published', '?')}")
    rows = status()
    for plan, state in rows:
        print(f"  {plan:<10} {state}")
    stale = [p for p, s in rows if s in ("stale", "unpublished")]
    if stale:
        print(
            f"rebuild: scripts/blender/run.py [--variant <v>] --style {STYLE} --glb --no-render, then "
            "uv run python scripts/build_share_view.py and ask Claude to publish site_share/"
        )
        return 1
    print("up to date")
    return 0
