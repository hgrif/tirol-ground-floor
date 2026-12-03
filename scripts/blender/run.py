"""Find the Blender binary and run the headless build + render.

    uv run python scripts/blender/run.py            # build .blend/.glb + renders from geometry.json
    uv run python scripts/blender/run.py --refresh  # first `tirol all` (validate + export geometry.json)
    uv run python scripts/blender/run.py --no-render --engine workbench   # extra args go to build_model.py

    uv run python scripts/blender/run.py --variant <name>   # `tirol render-variant <name>`, then build + render
                                                            # into model/derived/variants/<name>/
    uv run python scripts/blender/run.py --all-variants     # the same for every model/variants/*.json

<name> may also be a path to a variant .json (its file stem is the variant name). A variant with design
errors (non-zero exit of render-variant) is still built, as long as its geometry.json was written.

Blender is looked up in: $BLENDER_BIN, `blender` on PATH (Homebrew wrapper /opt/homebrew/bin/blender),
/Applications/Blender.app/Contents/MacOS/Blender.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/blender/build_model.py"
BASE_GEOMETRY = ROOT / "model/derived/geometry.json"
BASE_OUT = ROOT / "model/derived"
VARIANTS_OUT = ROOT / "model/derived/variants"
CANDIDATES = [
    os.environ.get("BLENDER_BIN"),
    shutil.which("blender"),
    "/Applications/Blender.app/Contents/MacOS/Blender",
    str(Path.home() / "Applications/Blender.app/Contents/MacOS/Blender"),
]


def find_blender() -> str:
    for c in CANDIDATES:
        if c and Path(c).exists():
            return c
    raise SystemExit("Blender not found: `brew install --cask blender` or set BLENDER_BIN=/path/to/Blender")


@dataclass
class Job:
    """One Blender build: optional variant export first, then build_model.py on `geometry` into `out`."""

    geometry: Path
    out: Path
    variant: str | None = None  # name or path of the variant json (None = base model)

    @property
    def name(self) -> str:
        return "base" if self.variant is None else variant_name(self.variant)


def variant_name(arg: str) -> str:
    return Path(arg).stem if arg.endswith(".json") else arg


def parse(argv: list[str]) -> tuple[bool, list[Job], list[str]]:
    """Split run.py's own flags from the pass-through args for build_model.py.

    Returns (refresh, jobs, extra_args). Pure function (no I/O except listing variants for --all-variants).
    """
    args = list(argv)
    refresh = "--refresh" in args
    args = [a for a in args if a != "--refresh"]
    variants: list[str] = []
    all_variants = "--all-variants" in args
    args = [a for a in args if a != "--all-variants"]
    rest: list[str] = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--variant":
            if i + 1 >= len(args):
                raise SystemExit("--variant needs a name (or a path to a variant .json)")
            variants.append(args[i + 1])
            i += 2
            continue
        if a.startswith("--variant="):
            variants.append(a.split("=", 1)[1])
        else:
            rest.append(a)
        i += 1
    if all_variants:
        variants += [v for v in list_variants() if v not in variants]
    if not variants and not all_variants:
        return refresh, [Job(BASE_GEOMETRY, BASE_OUT)], rest
    jobs = [Job(VARIANTS_OUT / variant_name(v) / "geometry.json", VARIANTS_OUT / variant_name(v), v) for v in variants]
    return refresh, jobs, rest


def list_variants() -> list[str]:
    from tirol.design.apply import list_variants as _lv

    return _lv()


def blender_cmd(blender: str, job: Job, extra: list[str]) -> list[str]:
    cmd = [
        blender, "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(SCRIPT), "--",
        "--geometry", str(job.geometry), "--out", str(job.out), *extra,
    ]  # fmt: skip
    if job.variant is not None and not any(a.startswith("--blend-name") for a in extra):
        cmd += ["--blend-name", job.name]
    return cmd


def export_variant(job: Job) -> None:
    """(Re)create the variant's geometry.json via `tirol render-variant`; design errors only print a note."""
    cmd = [sys.executable, "-m", "tirol.cli", "render-variant", str(job.variant)]
    print("+", " ".join(cmd), flush=True)
    rc = subprocess.run(cmd, check=False, cwd=ROOT).returncode
    if rc != 0:
        print(f"NOTE: render-variant {job.name} exited {rc} (design check errors?); building the 3D model anyway",
              flush=True)  # fmt: skip


def main() -> None:
    refresh, jobs, extra = parse(sys.argv[1:])
    if refresh:
        subprocess.run([sys.executable, "-m", "tirol.cli", "all"], cwd=ROOT, check=True)
    if not jobs:
        raise SystemExit("no variants found in model/variants/")
    blender = find_blender()
    failed = []
    for job in jobs:
        if job.variant is not None:
            export_variant(job)
        if not job.geometry.exists():
            msg = f"{job.geometry} missing: " + (
                "run `uv run tirol all` (or pass --refresh)" if job.variant is None else "variant export failed"
            )
            if len(jobs) == 1:
                raise SystemExit(msg)
            print("ERROR:", msg, flush=True)
            failed.append(job.name)
            continue
        cmd = blender_cmd(blender, job, extra)
        print("+", " ".join(cmd), flush=True)
        rc = subprocess.run(cmd, check=False, cwd=ROOT).returncode
        if len(jobs) == 1:
            raise SystemExit(rc)
        if rc != 0:
            failed.append(job.name)
    if len(jobs) > 1:
        print("\n".join(f"{j.name}: {'FAILED' if j.name in failed else 'OK'}" for j in jobs))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
