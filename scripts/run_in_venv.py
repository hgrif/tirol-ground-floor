#!/usr/bin/env python3
"""Run a project tool from .venv, working cleanly from both main checkouts and git worktrees.

Usage:
    python3 scripts/run_in_venv.py <tool> [args...]

Examples:
    python3 scripts/run_in_venv.py ruff check src tests scripts
    python3 scripts/run_in_venv.py python -m pytest -q
    python3 scripts/run_in_venv.py python -m tirol.cli validate

Resolves `.venv/bin/<tool>` in the current repository root first, then falls back to the
shared git common directory's parent `.venv` (for git worktrees), then `$VIRTUAL_ENV`,
then `PATH`. Also prepends `<repo_root>/src` to `PYTHONPATH` so worktrees always import
their own checkout rather than the main worktree's editable install, and sets
`MPLCONFIGDIR` if unset so Matplotlib avoids cold font-cache rebuilds.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _git_common_root() -> Path | None:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--git-common-dir"],
            cwd=REPO_ROOT,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    common = Path(out)
    if not common.is_absolute():
        common = (REPO_ROOT / common).resolve()
    return common.parent


def resolve_tool(tool: str) -> str:
    candidates: list[Path] = [REPO_ROOT / ".venv/bin" / tool]
    common_root = _git_common_root()
    if common_root and common_root != REPO_ROOT:
        candidates.append(common_root / ".venv/bin" / tool)
    if venv := os.environ.get("VIRTUAL_ENV"):
        candidates.append(Path(venv) / "bin" / tool)

    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)

    if found := shutil.which(tool):
        return found

    raise SystemExit(
        f"run_in_venv.py: could not find '{tool}' in .venv or PATH. Run 'uv sync' to create the environment."
    )


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args:
        raise SystemExit("usage: run_in_venv.py <tool> [args...]")

    tool_path = resolve_tool(args[0])
    env = os.environ.copy()
    src_dir = str(REPO_ROOT / "src")
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{src_dir}{os.pathsep}{existing_pp}" if existing_pp else src_dir
    env.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

    proc = subprocess.run([tool_path, *args[1:]], env=env, check=False)
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
