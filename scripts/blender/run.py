"""Find the Blender binary and run the headless build + render.

    uv run python scripts/blender/run.py            # build .blend/.glb + renders from geometry.json
    uv run python scripts/blender/run.py --refresh  # first `tirol all` (validate + export geometry.json)
    uv run python scripts/blender/run.py --no-render --engine workbench   # extra args go to build_model.py

    uv run python scripts/blender/run.py --variant <name>   # `tirol render-variant <name>`, then build + render
                                                            # into derived/<name>/
    uv run python scripts/blender/run.py --all-variants     # the same for every model/variants/*.json

Outputs (layout: src/tirol/paths.py): derived/<name>/model/model.blend/.glb, the renders in
derived/<name>/views/<style>/ (<style> = "neutral" without --style) and conditioning passes in
derived/<name>/_work/passes/<style>/. After every successful render, all PNGs of that views folder, its eye/
and angles/ (cut-away views around the floor, `--angles N`, default 4, 0 = off) are combined into overview.png.

<name> may also be a path to a variant .json (its file stem is the variant name). A variant with design
errors (non-zero exit of render-variant) is still built, as long as its geometry.json was written.

Render queue + skip (src/tirol/render_queue.py): every Blender job waits for a machine-wide render slot (shared by all
worktrees and agents; `TIROL_RENDER_SLOTS`, default 1), and is skipped when its inputs (geometry.json, Blender scripts,
assets, styles, arguments) match the `render_inputs.json` stamp in its views folder. `--force` renders anyway;
`--no-render` and `--passes` runs are never skipped.

Shared render store (src/tirol/render_store.py, docs/tools/render_store.md): when the stamp is not current, a render
with exactly these arguments + inputs is copied in from the machine-wide store instead of rendering (`[store]` lines);
after a successful render the job's outputs + overview are published there (also with `--force`).

Blender is looked up in: $BLENDER_BIN, `blender` on PATH (Homebrew wrapper /opt/homebrew/bin/blender),
/Applications/Blender.app/Contents/MacOS/Blender.
"""

from __future__ import annotations

import concurrent.futures
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from tirol import blender_bin, render_queue, render_store
from tirol.paths import BASE_NAME, PlanOutputs, compare_sheet, outputs

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/blender/build_model.py"
CANDIDATES = blender_bin.candidates()


def find_blender() -> str:
    if found := blender_bin.locate(CANDIDATES):
        return found
    raise SystemExit("Blender not found: `brew install --cask blender` or set BLENDER_BIN=/path/to/Blender")


@dataclass
class Job:
    """One Blender build: optional variant export first, then build_model.py into derived/<name>/."""

    variant: str | None = None  # name or path of the variant json (None = base model)

    @property
    def name(self) -> str:
        return BASE_NAME if self.variant is None else variant_name(self.variant)

    @property
    def paths(self) -> PlanOutputs:
        return outputs(self.name)

    @property
    def geometry(self) -> Path:
        return self.paths.geometry

    @property
    def out(self) -> Path:
        return self.paths.root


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
        return refresh, [Job()], rest
    jobs = [Job(v) for v in variants]
    return refresh, jobs, rest


def list_variants() -> list[str]:
    from tirol.design.apply import list_variants as _lv

    return _lv()


def extract_style_name(extra: list[str]) -> str | None:
    """Read `--style <name_or_path>` from pass-through args, returning its stem (or None)."""
    for i, a in enumerate(extra):
        if a == "--style" and i + 1 < len(extra):
            return Path(extra[i + 1]).stem
        if a.startswith("--style="):
            return Path(a.split("=", 1)[1]).stem
    return None


def renders_subdir_for(extra: list[str]) -> str:
    for i, a in enumerate(extra):
        if a == "--renders-subdir" and i + 1 < len(extra):
            return extra[i + 1]
        if a.startswith("--renders-subdir="):
            return a.split("=", 1)[1]
    return outputs().view_dir(extract_style_name(extra)).relative_to(outputs().root).as_posix()


def extract_workers(extra: list[str]) -> int:
    """Read `--workers N` from pass-through args (default 1)."""
    for i, a in enumerate(extra):
        if a == "--workers" and i + 1 < len(extra):
            return max(1, int(extra[i + 1]))
        if a.startswith("--workers="):
            return max(1, int(a.split("=", 1)[1]))
    return 1


def _strip_run_flags(extra: list[str]) -> list[str]:
    """Remove run.py-only flags (--compare, --skip-export, --force, --workers) before invoking build_model.py."""
    clean: list[str] = []
    i = 0
    while i < len(extra):
        a = extra[i]
        if a in ("--compare", "--skip-export", "--force"):
            i += 1
            continue
        if a == "--workers":
            i += 2
            continue
        if a.startswith("--workers="):
            i += 1
            continue
        clean.append(a)
        i += 1
    return clean


def blender_cmd(blender: str, job: Job, extra: list[str], *, auto_threads: int | None = None) -> list[str]:
    clean_extra = _strip_run_flags(extra)
    cmd = [
        blender, "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(SCRIPT), "--",
        "--geometry", str(job.geometry), "--out", str(job.out), *clean_extra,
    ]  # fmt: skip
    if not any(a.startswith("--renders-subdir") for a in clean_extra):
        cmd += ["--renders-subdir", renders_subdir_for(clean_extra)]
    if not any(a.startswith("--passes-dir") for a in clean_extra):
        cmd += ["--passes-dir", str(job.paths.passes_dir(extract_style_name(clean_extra)))]
    if auto_threads and not any(a == "--threads" or a.startswith("--threads=") for a in clean_extra):
        cmd += ["--threads", str(auto_threads)]
    return cmd


ORBIT_ORDER = ["front_left", "front_right", "rear_right", "rear_left"]  # as build_model.py renders them
EYE_ORDER = [
    "living_to_kitchen", "kitchen_to_dining", "dining_wide", "dining_to_living", "living_front",
    "backroom_to_street", "front_to_garden", "entrance_to_stairs", "hall_to_toilet", "dining_to_shed",
]  # fmt: skip


def overview_sources(renders: Path) -> list[Path]:
    """The renders that go on the contact sheet: main views, then eye/* views, then angles/* in orbit order."""
    main = sorted(f for f in renders.glob("*.png") if f.stem != "overview") if renders.is_dir() else []
    eyes = sorted((renders / "eye").glob("*.png"), key=lambda f: (
        EYE_ORDER.index(f.stem) if f.stem in EYE_ORDER else len(EYE_ORDER), f.stem))  # fmt: skip
    angles = sorted((renders / "angles").glob("*.png"), key=lambda f: (
        ORBIT_ORDER.index(f.stem) if f.stem in ORBIT_ORDER else len(ORBIT_ORDER), f.stem))  # fmt: skip
    return main + eyes + angles


def contact_sheet(renders: Path, cols: int = 3, cell_w: int = 960, title: str = "") -> Path | None:
    """Combine the renders into overview.png: a grid of `cols` columns, each image captioned."""
    from PIL import Image, ImageDraw, ImageFont

    files = overview_sources(renders)
    if not files:
        return None
    caption_h, pad, title_h = 34, 12, 48 if title else 0
    thumbs = []
    for f in files:
        with Image.open(f) as im:
            im = im.convert("RGB")
            im.thumbnail((cell_w, cell_w), Image.Resampling.LANCZOS)
            thumbs.append((f.relative_to(renders).with_suffix("").as_posix(), im))
    rows = [thumbs[i : i + cols] for i in range(0, len(thumbs), cols)]
    row_h = [max(im.height for _, im in row) + caption_h for row in rows]
    width = pad + cols * (cell_w + pad)
    sheet = Image.new("RGB", (width, title_h + pad + sum(h + pad for h in row_h)), "white")
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.load_default(size=22)
    except TypeError:  # very old Pillow
        font = ImageFont.load_default()
    if title:
        draw.text((pad, pad), title, fill="black", font=font)
    y = title_h + pad
    for row, h in zip(rows, row_h):
        for i, (name, im) in enumerate(row):
            x = pad + i * (cell_w + pad)
            draw.text((x, y + 4), name, fill="black", font=font)
            sheet.paste(im, (x + (cell_w - im.width) // 2, y + caption_h))
        y += h + pad
    out = renders / "overview.png"
    sheet.save(out, optimize=True)
    return out


def export_variant(job: Job) -> None:
    """(Re)create the variant's geometry.json via `tirol render-variant`; design errors only print a note."""
    cmd = [sys.executable, "-m", "tirol.cli", "render-variant", str(job.variant)]
    print("+", " ".join(cmd), flush=True)
    rc = subprocess.run(cmd, check=False, cwd=ROOT).returncode
    if rc != 0:
        print(f"NOTE: render-variant {job.name} exited {rc} (design check errors?); building the 3D model anyway",
              flush=True)  # fmt: skip


def write_pass_prompts(job: Job, style_name: str | None) -> None:
    """If conditioning passes exist and a style profile is active, write prompt.txt into each passes/<cam>/ dir."""
    passes_root = job.paths.passes_dir(style_name)
    if not style_name or not passes_root.is_dir():
        return
    import json

    from tirol.style import load_style
    from tirol.style.mood import build_mood_prompt

    geo = json.loads(job.geometry.read_text())
    style = load_style(style_name)
    for cam_dir in sorted(p for p in passes_root.iterdir() if p.is_dir()):
        (cam_dir / "prompt.txt").write_text(build_mood_prompt(geo, style, cam_dir.name))
        print(f"[run] prompt {cam_dir / 'prompt.txt'}", flush=True)


def write_comparison_matrix(jobs: list[Job], extra: list[str]) -> Path | None:
    """Combine styled renders across multiple variants into derived/_compare/<style>.png."""
    if len(jobs) < 2 or "--no-render" in extra:
        return None
    from tirol.style.mood import compose_variant_grid

    subdir = renders_subdir_for(extra)
    style_name = extract_style_name(extra) or "diagnostic"
    cols_data: list[tuple[str, dict[str, Path]]] = []
    for j in jobs:
        rdir = j.out / subdir
        cam_map: dict[str, Path] = {}
        if (rdir / "birdseye.png").exists():
            cam_map["birdseye"] = rdir / "birdseye.png"
        if (rdir / "eye").is_dir():
            for f in sorted((rdir / "eye").glob("*.png")):
                cam_map[f.stem] = f
        elif (rdir / "eye_level.png").exists():
            cam_map["eye_level"] = rdir / "eye_level.png"
        cols_data.append((j.name, cam_map))
    cam_order = ["birdseye", *EYE_ORDER, "eye_level"]
    out_path = compare_sheet(style_name)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    res = compose_variant_grid(cols_data, cam_order, out_path, title=f"Tirol 104 comparison ({style_name})")
    if res:
        print(f"[run] compare {res}", flush=True)
    return res


def _share_view_hint() -> None:
    """After a render: say when the published share view (claude.ai 3D viewer) is behind the new Blender models."""
    try:
        from tirol.share_view.status import hint

        msg = hint()
    except (OSError, ValueError, KeyError) as e:  # never let the hint fail a render
        msg = f"[share view] status check failed: {e}"
    if msg:
        print(msg, flush=True)


def _rel_display(path: Path, root: Path) -> Path:
    try:
        return path.relative_to(root)
    except ValueError:
        return path


def run_job(
    job: Job,
    blender: str,
    extra: list[str],
    *,
    subdir: str,
    style_name: str | None,
    force: bool = False,
    auto_threads: int | None = None,
    single_job: bool = False,
    root: Path = ROOT,
) -> tuple[str, int]:
    """Run one Blender build/render job with pre-slot and in-slot cache checks and in-slot stamp recording."""
    if not job.geometry.exists():
        msg = f"{job.geometry} missing: " + (
            "run `uv run tirol all` (or pass --refresh)" if job.variant is None else "variant export failed"
        )
        if single_job:
            raise SystemExit(msg)
        print("ERROR:", msg, flush=True)
        return job.name, 1
    cmd = blender_cmd(blender, job, extra, auto_threads=auto_threads)
    build_args = cmd[cmd.index("--") + 1 :]
    rdir = job.out / subdir
    renders = "--no-render" not in extra
    cacheable = renders and "--passes" not in extra
    expected = render_queue.expected_outputs(job.geometry, rdir, build_args, job.out) if cacheable else None
    key = render_queue.input_key(job.geometry, build_args, blender, root=root) if cacheable else None
    if key and not force and render_queue.is_current(rdir, build_args, key, expected_outputs=expected):
        print(
            f"[run] {job.name}: renders in {_rel_display(rdir, root)} are current (inputs unchanged); "
            "skipping Blender (--force to render anyway)",
            flush=True,
        )
        return job.name, 0
    if key and not force and _fetch(job, subdir, rdir, build_args, key, expected, root):
        return job.name, 0
    # a .glb export is stamped on its own (also with --no-render), so `tirol dashboard` can tell a stale 3D model
    exports_glb = "--glb" in extra or (style_name is None and "--no-glb" not in extra)
    default_name = not any(a.startswith(("--blend-name", "--model-subdir")) for a in extra)
    glb = job.paths.model_dir / (f"{job.paths.MODEL_STEM}_{style_name}.glb" if style_name else "model.glb")
    glb_key = (
        render_queue.input_key(job.geometry, render_queue.glb_args(style_name), blender, root=root)
        if exports_glb and default_name
        else None
    )
    skipped_in_slot = False
    with render_queue.render_slot(f"{job.name} [{subdir}]", root=root):
        if key and not force and render_queue.is_current(rdir, build_args, key, expected_outputs=expected):
            print(
                f"[run] {job.name}: renders in {_rel_display(rdir, root)} became current while queued; "
                "skipping Blender (--force to render anyway)",
                flush=True,
            )
            skipped_in_slot = True
            rc = 0
        elif key and not force and _fetch(job, subdir, rdir, build_args, key, expected, root):
            skipped_in_slot = True
            rc = 0
        else:
            print("+", " ".join(cmd), flush=True)
            rc = subprocess.run(cmd, check=False, cwd=root).returncode
            if rc == 0 and key:
                render_queue.record(rdir, build_args, key)
            if rc == 0 and glb_key and glb.is_file():
                render_queue.record_glb(glb, glb_key)
    if skipped_in_slot:
        return job.name, 0
    if rc == 0 and renders:
        title = f"Tirol 104 ground floor: {job.name}" + (f" ({style_name})" if style_name else "")
        sheet = contact_sheet(rdir, title=title)
        if sheet:
            print(f"[run] overview {sheet}", flush=True)
        write_pass_prompts(job, style_name)
    if rc == 0 and key and expected:
        recorded_glb = glb if glb_key and glb.is_file() else None
        render_store.publish_job(
            job.name, job.out, subdir, build_args, key, expected,
            extra=[p for p in [rdir / "overview.png"] if p.is_file()],
            glb=recorded_glb, glb_key=glb_key if recorded_glb else None, style=style_name, root=root,
        )  # fmt: skip
    elif rc == 0 and glb_key and glb.is_file():
        models = render_queue.expected_outputs(job.geometry, rdir, build_args, job.out)
        files = [p for p in models if p.suffix in render_store.MODEL_SUFFIXES and p.is_file()]
        render_store.publish_glb(job.name, job.out, glb, glb_key, files, style=style_name, root=root)
    return job.name, rc


def _fetch(job: Job, subdir: str, rdir: Path, build_args: list[str], key: str, expected, root: Path) -> bool:
    """Copy this exact render (arg key + input key) in from the shared render store instead of rendering it."""
    if not render_store.fetch_job(job.name, job.out, subdir, build_args, key, expected or [], root=root):
        return False
    return render_queue.is_current(rdir, build_args, key, expected_outputs=expected)


def main() -> None:
    t0 = time.monotonic()
    refresh, jobs, extra = parse(sys.argv[1:])
    if refresh:
        subprocess.run([sys.executable, "-m", "tirol.cli", "all"], cwd=ROOT, check=True)
    if not jobs:
        raise SystemExit("no variants found in model/variants/")
    blender = find_blender()
    style_name = extract_style_name(extra)
    subdir = renders_subdir_for(extra)
    skip_export = "--skip-export" in extra
    force = "--force" in extra
    # parallel Blender jobs are bounded by the machine-wide render slots; split the cores over those slots
    queue_slots = render_queue.slots() if render_queue.queue_enabled() else len(jobs)
    workers = min(extract_workers(extra), len(jobs), queue_slots)
    n_parallel = max(workers, render_queue.slots() if render_queue.queue_enabled() else 1)
    auto_threads = max(1, (os.cpu_count() or 4) // n_parallel) if n_parallel > 1 else None

    # Export variant geometry.json files (in parallel when running multiple variants)
    variant_jobs = [j for j in jobs if j.variant is not None and not skip_export]
    if len(variant_jobs) > 1:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(variant_jobs))) as pool:
            list(pool.map(export_variant, variant_jobs))
    else:
        for job in variant_jobs:
            export_variant(job)

    def _run_one(job: Job) -> tuple[str, int]:
        return run_job(
            job,
            blender,
            extra,
            subdir=subdir,
            style_name=style_name,
            force=force,
            auto_threads=auto_threads,
            single_job=len(jobs) == 1,
            root=ROOT,
        )

    failed: list[str] = []
    if workers > 1:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(_run_one, jobs))
    else:
        results = [_run_one(j) for j in jobs]
    if any(rc == 0 for _, rc in results):
        _share_view_hint()
    for name, rc in results:
        if len(jobs) == 1:
            raise SystemExit(rc)
        if rc != 0:
            failed.append(name)
    if len(jobs) > 1:
        if "--compare" in extra or (style_name and not failed):
            write_comparison_matrix([j for j in jobs if j.name not in failed], extra)
        print("\n".join(f"{j.name}: {'FAILED' if j.name in failed else 'OK'}" for j in jobs))
        print(f"[run] total wall time: {time.monotonic() - t0:.1f}s")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
