"""Parallel multi-backend render orchestrator: Matplotlib + DXF, Blender 3D, LibreCAD 2D, FreeCAD 3D/BIM.

Usage:
    tirol render-all                              # base plan across mpl + blender + librecad + freecad
    tirol render-all --variant optie_1            # single variant across all backends in parallel
    tirol render-all --all-variants               # every variant across all backends
    tirol render-all --all --only mpl,librecad,freecad
    tirol cad --all-variants                      # LibreCAD + FreeCAD only (refreshes DXF/geometry if needed)
"""

from __future__ import annotations

import concurrent.futures
import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from tirol.cad.dxf import export_plan_dxf, export_variant_dxf
from tirol.cad.freecad import render_freecad
from tirol.cad.librecad import render_librecad
from tirol.design.apply import apply_variant, export_variant_geometry, list_variants, load_variant
from tirol.export import export_geometry
from tirol.paths import PlanOutputs, outputs
from tirol.plan import ROOT, Plan

ALL_BACKENDS = ("mpl", "blender", "librecad", "freecad")
CAD_BACKENDS = ("librecad", "freecad")
_BLENDER_VALUE_FLAGS = (
    "--engine",
    "--angles",
    "--samples",
    "--style",
    "--lighting",
    "--device",
    "--threads",
    "--resolution",
)
Status = Literal["OK", "SKIPPED", "FAILED"]


@dataclass(frozen=True)
class RenderTarget:
    name: str
    variant: str | None
    out: PlanOutputs

    @property
    def geometry(self) -> Path:
        return self.out.geometry

    @property
    def dxf(self) -> Path:
        return self.out.dxf


@dataclass
class BackendOutcome:
    target: str
    backend: str
    status: Status
    elapsed_s: float = 0.0
    message: str = ""
    outputs: list[Path] = field(default_factory=list)


@dataclass
class RunConfig:
    targets: list[RenderTarget]
    backends: list[str]
    workers: int = 4
    blender_workers: int = 1
    refresh: bool = False
    allow_fallback: bool = True
    strict: bool = False
    blender_extra: list[str] = field(default_factory=list)


def _variant_stem(arg: str) -> str:
    return Path(arg).stem if arg.endswith(".json") else arg


def make_target(variant: str | None) -> RenderTarget:
    if variant is None:
        return RenderTarget(name="current", variant=None, out=outputs())
    stem = _variant_stem(variant)
    return RenderTarget(name=stem, variant=variant, out=outputs(stem))


def parse_args(argv: list[str], default_backends: tuple[str, ...] = ALL_BACKENDS) -> RunConfig:
    """Parse CLI arguments for `tirol render-all` and `tirol cad`."""
    variants: list[str] = []
    include_base = False
    all_variants = False
    only: list[str] | None = None
    skip: set[str] = set()
    workers = min(4, os.cpu_count() or 4)
    blender_workers = 1
    refresh = False
    allow_fallback = True
    strict = False
    blender_extra: list[str] = []

    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("base", "current"):
            include_base = True
        elif a == "--all":
            include_base = True
            all_variants = True
        elif a == "--all-variants":
            all_variants = True
        elif a == "--variant":
            if i + 1 >= len(argv):
                raise SystemExit("--variant requires a name or path")
            variants.append(argv[i + 1])
            i += 1
        elif a.startswith("--variant="):
            variants.append(a.split("=", 1)[1])
        elif a == "--only":
            if i + 1 >= len(argv):
                raise SystemExit("--only requires a comma-separated list of backends")
            only = [b.strip().lower() for b in argv[i + 1].split(",") if b.strip()]
            i += 1
        elif a.startswith("--only="):
            only = [b.strip().lower() for b in a.split("=", 1)[1].split(",") if b.strip()]
        elif a == "--skip":
            if i + 1 >= len(argv):
                raise SystemExit("--skip requires a comma-separated list of backends")
            skip.update(b.strip().lower() for b in argv[i + 1].split(",") if b.strip())
            i += 1
        elif a.startswith("--skip="):
            skip.update(b.strip().lower() for b in a.split("=", 1)[1].split(",") if b.strip())
        elif a == "--workers":
            if i + 1 >= len(argv):
                raise SystemExit("--workers requires an integer")
            workers = max(1, int(argv[i + 1]))
            i += 1
        elif a.startswith("--workers="):
            workers = max(1, int(a.split("=", 1)[1]))
        elif a == "--blender-workers":
            if i + 1 >= len(argv):
                raise SystemExit("--blender-workers requires an integer")
            blender_workers = max(1, int(argv[i + 1]))
            i += 1
        elif a.startswith("--blender-workers="):
            blender_workers = max(1, int(a.split("=", 1)[1]))
        elif a == "--refresh":
            refresh = True
        elif a == "--no-fallback":
            allow_fallback = False
        elif a == "--strict":
            strict = True
        elif a in _BLENDER_VALUE_FLAGS:
            if i + 1 >= len(argv):
                raise SystemExit(f"{a} requires a value")
            blender_extra.extend([a, argv[i + 1]])
            i += 1
        elif "=" in a and a.split("=", 1)[0] in _BLENDER_VALUE_FLAGS:
            flag, val = a.split("=", 1)
            if not val:
                raise SystemExit(f"{flag} requires a value")
            blender_extra.extend([flag, val])
        elif a in ("--no-render", "--passes", "--glb", "--no-glb"):
            blender_extra.append(a)
        elif a in ("-h", "--help"):
            raise SystemExit(__doc__)
        else:
            raise SystemExit(f"unknown argument: {a}")
        i += 1

    if all_variants:
        for v in list_variants():
            if v not in variants:
                variants.append(v)

    targets: list[RenderTarget] = []
    if include_base or (not variants and not all_variants):
        targets.append(make_target(None))
    for v in variants:
        targets.append(make_target(v))

    if only is not None:
        unknown = [b for b in only if b not in ALL_BACKENDS]
        if unknown:
            raise SystemExit(f"unknown backend(s): {', '.join(unknown)} (valid: {', '.join(ALL_BACKENDS)})")
        backends = [b for b in only if b not in skip]
    else:
        backends = [b for b in default_backends if b not in skip]

    return RunConfig(
        targets=targets,
        backends=backends,
        workers=workers,
        blender_workers=blender_workers,
        refresh=refresh,
        allow_fallback=allow_fallback,
        strict=strict,
        blender_extra=blender_extra,
    )


def _prep_target(target: RenderTarget, render_mpl: bool, refresh: bool) -> BackendOutcome:
    """Stage 1: ensure geometry.json & architectural DXF exist, and optionally render Matplotlib PNGs."""
    t0 = time.monotonic()
    need_prep = render_mpl or refresh or not target.geometry.exists() or not target.dxf.exists()
    if not need_prep:
        return BackendOutcome(target=target.name, backend="mpl", status="OK", elapsed_s=0.0, message="cached")

    outputs: list[Path] = []
    try:
        if target.variant is None:
            plan = Plan.load()
            export_geometry(plan, out=target.geometry)
            outputs.append(target.geometry)
            export_plan_dxf(plan, out=target.dxf)
            outputs.append(target.dxf)
            if render_mpl:
                from tirol.render import render

                png = target.out.plan_png
                render(plan, out=png)
                outputs.append(png)
        else:
            from tirol.design.checks import check_variant

            av = apply_variant(load_variant(target.variant))
            report = check_variant(av)
            report_path = target.out.report
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(report.to_text() + "\n")
            export_variant_geometry(av)
            outputs.append(target.geometry)
            export_variant_dxf(av, out=target.dxf)
            outputs.append(target.dxf)
            if render_mpl:
                from tirol.design.render_plan import render_variant_plan

                png = render_variant_plan(av, report)
                outputs.append(png)
        return BackendOutcome(
            target=target.name,
            backend="mpl",
            status="OK",
            elapsed_s=round(time.monotonic() - t0, 2),
            message="OK",
            outputs=outputs,
        )
    except Exception as exc:  # noqa: BLE001
        return BackendOutcome(
            target=target.name,
            backend="mpl",
            status="FAILED",
            elapsed_s=round(time.monotonic() - t0, 2),
            message=str(exc),
        )


def _extract_style(extra: list[str]) -> str | None:
    for i, a in enumerate(extra):
        if a == "--style" and i + 1 < len(extra):
            return Path(extra[i + 1]).stem
        if a.startswith("--style="):
            return Path(a.split("=", 1)[1]).stem
    return None


def _run_blender_job(
    target: RenderTarget,
    extra: list[str],
    sem: threading.Semaphore,
) -> BackendOutcome:
    t0 = time.monotonic()
    with sem:
        # Stage 1 already exported fresh geometry.json; pass --skip-export so run.py doesn't re-run render-variant
        cmd = [sys.executable, str(ROOT / "scripts/blender/run.py"), "--skip-export"]
        if target.variant is not None:
            cmd += ["--variant", str(target.variant)]
        cmd += extra
        env = os.environ.copy()
        env.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False, env=env)
        elapsed = round(time.monotonic() - t0, 2)
        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-3:]
            msg = " | ".join(tail) if tail else f"exit code {proc.returncode}"
            status: Status = "SKIPPED" if "Blender not found" in msg else "FAILED"
            return BackendOutcome(target=target.name, backend="blender", status=status, elapsed_s=elapsed, message=msg)
        style = _extract_style(extra)
        stem = f"{PlanOutputs.MODEL_STEM}_{style}" if style else PlanOutputs.MODEL_STEM
        outputs = [
            p
            for p in [
                target.out.model_dir / f"{stem}.blend",
                target.out.model_dir / f"{stem}.glb",
                target.out.view_dir(style) / "overview.png",
            ]
            if p.exists()
        ]
        return BackendOutcome(
            target=target.name,
            backend="blender",
            status="OK",
            elapsed_s=elapsed,
            message="OK",
            outputs=outputs,
        )


def _run_librecad_job(target: RenderTarget, allow_fallback: bool) -> BackendOutcome:
    res = render_librecad(target.dxf, target.out.plan_dir, allow_fallback=allow_fallback)
    if res.ok:
        outputs = [p for p in (res.pdf, res.png) if p is not None]
        msg = "OK (librecad)" if res.renderer == "librecad" else f"OK ({res.renderer})"
        return BackendOutcome(
            target=target.name,
            backend="librecad",
            status="OK",
            elapsed_s=res.elapsed_s,
            message=msg,
            outputs=outputs,
        )
    status: Status = "SKIPPED" if res.renderer == "skipped" else "FAILED"
    return BackendOutcome(
        target=target.name, backend="librecad", status=status, elapsed_s=res.elapsed_s, message=res.message
    )


def _run_freecad_job(target: RenderTarget) -> BackendOutcome:
    res = render_freecad(
        target.geometry, target.out.model_dir, name=PlanOutputs.MODEL_STEM, plan_dir=target.out.plan_dir
    )
    if res.ok:
        outputs = [p for p in (res.fcstd, res.step, res.ifc, res.plan_svg, res.iso_svg) if p is not None]
        return BackendOutcome(
            target=target.name,
            backend="freecad",
            status="OK",
            elapsed_s=res.elapsed_s,
            message=res.message,
            outputs=outputs,
        )
    status: Status = "SKIPPED" if res.skipped else "FAILED"
    return BackendOutcome(
        target=target.name, backend="freecad", status=status, elapsed_s=res.elapsed_s, message=res.message
    )


def execute(config: RunConfig) -> list[BackendOutcome]:
    """Run Stage 1 prep followed by Stage 2 parallel rendering across all configured targets & backends."""
    outcomes: list[BackendOutcome] = []
    run_mpl = "mpl" in config.backends
    stage2_backends = [b for b in config.backends if b != "mpl"]

    # Stage 1: prepare geometry.json + architectural DXF (+ optional Matplotlib renders)
    # Run in parallel processes when there are multiple targets so Matplotlib + Shapely checks overlap across cores
    prep_ok: set[str] = set()
    if len(config.targets) > 1 and config.workers > 1 and (run_mpl or config.refresh):
        max_prep = min(config.workers, len(config.targets))
        with concurrent.futures.ProcessPoolExecutor(max_workers=max_prep) as pool:
            futs = [pool.submit(_prep_target, t, run_mpl, config.refresh) for t in config.targets]
            prep_results = [f.result() for f in futs]
    else:
        prep_results = [_prep_target(t, render_mpl=run_mpl, refresh=config.refresh) for t in config.targets]
    for res in prep_results:
        if run_mpl or res.status == "FAILED":
            outcomes.append(res)
        if res.status == "OK":
            prep_ok.add(res.target)

    if not stage2_backends:
        return outcomes

    # Stage 2: run Blender, LibreCAD, and FreeCAD concurrently
    blender_sem = threading.Semaphore(config.blender_workers)
    jobs: list[tuple[RenderTarget, str]] = [
        (t, b) for t in config.targets if t.name in prep_ok for b in stage2_backends
    ]

    def _dispatch(target: RenderTarget, backend: str) -> BackendOutcome:
        if backend == "blender":
            return _run_blender_job(target, config.blender_extra, blender_sem)
        if backend == "librecad":
            return _run_librecad_job(target, allow_fallback=config.allow_fallback)
        if backend == "freecad":
            return _run_freecad_job(target)
        return BackendOutcome(
            target=target.name, backend=backend, status="FAILED", message=f"unknown backend {backend}"
        )

    results_map: dict[tuple[str, str], BackendOutcome] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=config.workers) as pool:
        fut_map = {pool.submit(_dispatch, t, b): (t.name, b) for t, b in jobs}
        for fut in concurrent.futures.as_completed(fut_map):
            key = fut_map[fut]
            try:
                out = fut.result()
            except Exception as exc:  # noqa: BLE001
                out = BackendOutcome(target=key[0], backend=key[1], status="FAILED", message=str(exc))
            results_map[key] = out
            print(
                f"[{out.backend:<8}] {out.target:<28} {out.status:<7} ({out.elapsed_s:5.1f}s) {out.message}", flush=True
            )

    for t, b in jobs:
        outcomes.append(results_map[(t.name, b)])
    return outcomes


def format_summary(outcomes: list[BackendOutcome]) -> str:
    lines = [
        "",
        f"{'target':<32} {'backend':<10} {'status':<8} {'time':>6}  details",
        "-" * 88,
    ]
    for o in outcomes:
        rel_outs = []
        for p in o.outputs:
            try:
                rel_outs.append(str(p.relative_to(ROOT)))
            except ValueError:
                rel_outs.append(str(p))
        detail = o.message if o.status != "OK" or not rel_outs else f"{o.message} -> {', '.join(rel_outs)}"
        lines.append(f"{o.target:<32} {o.backend:<10} {o.status:<8} {o.elapsed_s:5.1f}s  {detail}")
    return "\n".join(lines)


def main(argv: list[str] | None = None, default_backends: tuple[str, ...] = ALL_BACKENDS) -> int:
    t0 = time.monotonic()
    cfg = parse_args(sys.argv[1:] if argv is None else argv, default_backends=default_backends)
    outcomes = execute(cfg)
    print(format_summary(outcomes))
    print(f"\nTotal wall time: {time.monotonic() - t0:.1f}s")
    failed = any(o.status == "FAILED" for o in outcomes)
    skipped_fail = cfg.strict and any(o.status == "SKIPPED" for o in outcomes)
    return 1 if (failed or skipped_fail) else 0


if __name__ == "__main__":
    raise SystemExit(main())
