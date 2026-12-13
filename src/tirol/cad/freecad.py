"""FreeCAD headless 3D parametric BIM runner (`freecadcmd scripts/cad/build_freecad.py`)."""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from tirol.plan import ROOT

SCRIPT = ROOT / "scripts/cad/build_freecad.py"

FREECAD_CANDIDATES = [
    "/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd",
    "/Applications/FreeCAD.app/Contents/Resources/bin/FreeCADCmd",
    "/Applications/FreeCAD.app/Contents/MacOS/FreeCADCmd",
    str(Path.home() / "Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd"),
    str(Path.home() / "Applications/FreeCAD.app/Contents/MacOS/FreeCADCmd"),
]


@dataclass
class FreeCADResult:
    ok: bool
    skipped: bool = False
    fcstd: Path | None = None
    step: Path | None = None
    ifc: Path | None = None
    plan_svg: Path | None = None
    iso_svg: Path | None = None
    elapsed_s: float = 0.0
    message: str = ""


def find_freecad() -> str | None:
    """Locate headless freecadcmd via $FREECAD_BIN, PATH, or /Applications/FreeCAD.app."""
    env_bin = os.environ.get("FREECAD_BIN")
    candidates = [env_bin, shutil.which("freecadcmd"), shutil.which("FreeCADCmd"), *FREECAD_CANDIDATES]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


def freecad_cmd(freecad_bin: str, script: Path = SCRIPT) -> list[str]:
    """Build the headless `freecadcmd` command line (parameters passed via TIROL_FC_* env vars)."""
    return [freecad_bin, str(script)]


def render_freecad(
    geometry_path: Path,
    out_dir: Path,
    name: str = "model",
    script: Path = SCRIPT,
    plan_dir: Path | None = None,
) -> FreeCADResult:
    """Run headless FreeCAD to build .FCStd, .step, .ifc, and SVG CAD projections into `out_dir`.

    With `plan_dir`, the 2D plan projection (freecad_plan.svg) is moved there, next to the other 2D drawings.
    """
    t0 = time.monotonic()
    if not geometry_path.exists():
        return FreeCADResult(ok=False, message=f"missing geometry.json: {geometry_path}")

    fc = find_freecad()
    if fc is None:
        return FreeCADResult(
            ok=False,
            skipped=True,
            elapsed_s=round(time.monotonic() - t0, 2),
            message="FreeCAD not found: `brew install --cask freecad` or set FREECAD_BIN=/path/to/freecadcmd",
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["TIROL_FC_GEOMETRY"] = str(geometry_path.resolve())
    env["TIROL_FC_OUT"] = str(out_dir.resolve())
    env["TIROL_FC_NAME"] = name

    with contextlib.ExitStack() as stack:
        explicit_home = env.get("FREECAD_USER_HOME")
        if explicit_home:
            fc_home = Path(explicit_home)
            fc_home.mkdir(parents=True, exist_ok=True)
        else:
            fc_home = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="tirol_freecad_")))
            env["FREECAD_USER_HOME"] = str(fc_home)
        env.setdefault("FREECAD_USER_DATA", str(fc_home))
        env.setdefault("FREECAD_USER_TEMP", str(fc_home))

        proc = subprocess.run(freecad_cmd(fc, script), capture_output=True, text=True, check=False, env=env)
    elapsed = round(time.monotonic() - t0, 2)

    fcstd = out_dir / f"{name}.FCStd"
    step = out_dir / f"{name}.step"
    ifc = out_dir / f"{name}.ifc"
    plan_svg = out_dir / "freecad_plan.svg"
    iso_svg = out_dir / "freecad_iso.svg"
    if plan_dir is not None and plan_svg.exists():
        plan_dir.mkdir(parents=True, exist_ok=True)
        plan_svg = plan_svg.replace(plan_dir / plan_svg.name)

    if proc.returncode != 0 or not fcstd.exists():
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-5:]
        return FreeCADResult(
            ok=False,
            elapsed_s=elapsed,
            message=f"freecadcmd failed (rc={proc.returncode}): {' | '.join(tail)}",
        )

    notes = []
    if not ifc.exists():
        notes.append("IFC skipped (ifcopenshell unavailable)")
    return FreeCADResult(
        ok=True,
        fcstd=fcstd,
        step=step if step.exists() else None,
        ifc=ifc if ifc.exists() else None,
        plan_svg=plan_svg if plan_svg.exists() else None,
        iso_svg=iso_svg if iso_svg.exists() else None,
        elapsed_s=elapsed,
        message="; ".join(notes) if notes else "OK",
    )
