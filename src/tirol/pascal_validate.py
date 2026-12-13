"""Check exported Pascal scenes against Pascal's own zod schemas (`scripts/pascal/validate_scene.mjs`).

Needs Node and `@pascal-app/core` at ``PASCAL_CORE_VERSION``, installed OUTSIDE the repo (docs/tools/pascal_editor.md
§Validation). Found via ``PASCAL_CORE_DIR``, else the documented ``$TMPDIR/pascal-validate`` folder. When either is
missing the check is *skipped* (``None``), never silently passed; a core at another version is an error, so a Pascal
upgrade goes through this gate deliberately.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from tirol.plan import ROOT

VALIDATOR = ROOT / "scripts/pascal/validate_scene.mjs"
INSTALL_HINT = (
    'mkdir -p "$TMPDIR/pascal-validate" && cd "$TMPDIR/pascal-validate" && npm init -y && '
    "npm i @pascal-app/core@{version}"
)


def core_dir() -> Path | None:
    """The `node_modules/@pascal-app/core` folder to validate with, or None when it is not installed."""
    env = os.environ.get("PASCAL_CORE_DIR")
    candidates = [Path(env)] if env else []
    candidates.append(Path(tempfile.gettempdir()) / "pascal-validate/node_modules/@pascal-app/core")
    for c in candidates:
        if (c / "package.json").is_file():
            return c
    return None


def skip_reason() -> str | None:
    """Why the check cannot run here (None = it can)."""
    from tirol.pascal import PASCAL_CORE_VERSION

    if not shutil.which("node"):
        return "node not found"
    if core_dir() is None:
        return "@pascal-app/core not installed; " + INSTALL_HINT.format(version=PASCAL_CORE_VERSION)
    return None


def validate_files(files: list[Path], core: Path, timeout: int = 60) -> dict:
    """Run the Node validator; returns its JSON report (``files`` → per-file ``ok``, issues, Load Build result)."""
    try:
        res = subprocess.run(
            ["node", str(VALIDATOR), *map(str, files)],
            capture_output=True,
            text=True,
            env={**os.environ, "PASCAL_CORE_DIR": str(core)},
            check=False,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"validate_scene.mjs timed out after {timeout}s") from exc
    try:
        return json.loads(res.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"validate_scene.mjs failed (exit {res.returncode}): {res.stderr.strip()[:500]}") from exc


def scene_problems(report: dict) -> list[str]:
    """One line per failing file: its node issues and Load Build errors."""
    out = []
    for f, r in report["files"].items():
        if r["ok"]:
            continue
        name = Path(f).stem
        for i in r["nodeIssues"][:10]:
            out.append(f"{name}: node {i['id']} ({i['type']}) {i['path']}: {i['message']}")
        for e in r["loadBuild"]["errors"][:10]:
            msg = e.get("message", e) if isinstance(e, dict) else e
            out.append(f"{name}: Load Build: {msg}")
        if not r["nodeIssues"] and not r["loadBuild"]["errors"]:
            out.append(f"{name}: failed ({r['loadBuild'].get('schemaIssueCount', 0)} Load Build schema issues)")
    return out


def check_scenes(root: Path = ROOT) -> list[str] | None:
    """Export current + the active variants to a temp dir and validate them. None = skipped (see `skip_reason`)."""
    from tirol.design.apply import apply_variant, base_items, load_variant
    from tirol.pascal import PASCAL_CORE_VERSION, write_scene
    from tirol.plan import Plan

    if skip_reason():
        return None
    core = core_dir()
    assert core is not None
    version = json.loads((core / "package.json").read_text(encoding="utf-8")).get("version")
    if version != PASCAL_CORE_VERSION:
        return [f"{core}: @pascal-app/core {version}, scenes are pinned to {PASCAL_CORE_VERSION}"]
    plan = Plan.load(root / "model/plan.json")
    plans = [("current", plan, base_items(plan))]
    variants_dir = root / "model/variants"
    if variants_dir.is_dir():
        for vpath in sorted(p for p in variants_dir.glob("*.json") if not p.name.endswith(".schema.json")):
            av = apply_variant(load_variant(vpath), base=plan)
            plans.append((vpath.stem, av.plan, av.items))
    with tempfile.TemporaryDirectory() as tmp:
        files = [write_scene(p, items, name, Path(tmp) / f"{name}.json") for name, p, items in plans]
        return scene_problems(validate_files(files, core))
