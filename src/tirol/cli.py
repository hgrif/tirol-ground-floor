"""`uv run tirol <command>`.

Base plan:     validate | export | render | rooms | all
Measurements:  apply-measurements [--csv PATH] [--dry-run] [--force]
               measure-app [--port 8771] [--session PATH] [--remeasure PATH] [--status]   phone Wi-Fi measurement app
               measure-docs                  regenerate measurement plan tables, mapping and A4 sheets
               measurement-template [--force]
Variants:      variants                      list model/variants/*.json
               check-variant <name>          apply + validate + design checks -> report (exit 1 on errors)
               render-variant <name>         check + geometry.json + plan/{plan.png,plan.dxf} (derived/<name>/)
               variant-all                   render-variant for every variant
               lighting <name> | --all       lighting & electrical plan: checks + derived/<name>/lighting/
               cost <name> ... | --all       cost range from quantities x sourced prices (model/costs/); --prices lists them
               variant-schema                write model/variants/variant.schema.json + model/parts/part.schema.json
Styles:        styles                        list model/styles/*.json
               style-palette <dir> [--name N] extract Lab pixel palette + moodboard PNG from inspiration images
               style-validate <name>         validate a style profile + check any referenced GLB assets
               style-status [variant ...]    check age/staleness (> 24h) of styled & AI mood renders
               mood <variant> [options]      Layer-2 AI mood renders via Gemini (dry run unless --yes; budget cap)
               mood <variant> --cam <c> --fix|--add "…" [--box …]   repair one mood / add a decor item (paid, dry run)
               mood --spend                  show the Gemini spend ledger vs. GEMINI_BUDGET_EUR
               style-schema                  write model/styles/style.schema.json
Products:      products                      check the product registry model/products/*.json (exit 1 on errors)
               products <variant>            which items are real products, which are generic / stand-ins
               products angles [<id> ...]    view coverage + product-page / reverse-image-search links for more angles
               products add-photo <id> <file|url> --view V [--context C] [--method M] [--source-url U]
Pascal:        pascal [<variant> ...] [--all] [--style=S] [--open|--pull] Pascal Editor scene (derived/<name>/pascal/); --open = into the local editor
               pascal <variant> --pull [--apply] [--no-fetch]   editor edits -> `tirol op` commands (dry run; --apply runs them)
               pascal --mix <variant> --<slot> <part> ... [--open]   push a mix-and-match variant
               pascal <variant> [--open] --shots [--only a,b]   pictures from the local editor at the Blender cameras
                                             (derived/<name>/views/pascal/; run as `uv run --group shots tirol …`)
Parts (mix):   parts [<slot>]                slots, parts and which variants use them (model/parts/)
               mix <variant> --<slot> <part> ... [--save <name>]   throwaway _mix_ variant: checks + 2D plan
               compare-slot <slot> --on <variant>   every part of a slot side by side (derived/_compare/)
Edit ops:      op <command> <variant> ...    edit a variant / its parts and re-run the checks (`tirol op help`)
               fit <op command ...>          fits / does not fit / insufficient evidence for an op, without writing
Dashboard:     dashboard [--text]            live page: what is up to date, what is behind (http://localhost:8770)
               dashboard --mark-published <page> <version>   record a publish of a claude.ai page
Renders:       renders status [<plan> ...]   shared render store: current / behind / fetchable / unpublished per folder
               renders sync [<plan> ...] [--dry-run] [--quiet]   publish local renders, fetch the best version
               renders publish [<plan> ...]  publish local renders (first-time import; keyed where a stamp is current)
               renders gc [--keep N] [--days D] [--dry-run]   prune old store entries + unreferenced blobs
Share view:    share-view-status             is the published 3D viewer behind the Blender models? (exit 1 if so)
               share-view-status --mark-published <version>   record a publish (from site_share/source.json)
CAD & All:     cad [options]                 LibreCAD 2D (PDF/PNG) + FreeCAD 3D/BIM (.FCStd/.step/.ifc/SVG) in parallel
               render-all [options]          Matplotlib + DXF + Blender + LibreCAD + FreeCAD in parallel
CI:            check-derived                 verify derived/ geometry, reports, and variant schema are in sync
               ci                            run full local CI (hygiene, ruff, derived sync, pytest)
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path

from tirol.paths import ROOT, outputs


def _parse_no_args(cmd: str, desc: str, argv: list[str]) -> None:
    argparse.ArgumentParser(prog=f"tirol {cmd}", description=desc).parse_args(argv)


def _base(cmd: str, argv: list[str] | None = None) -> int:
    _parse_no_args(cmd, f"Run base-plan action '{cmd}'.", argv or [])
    from tirol.plan import Plan, footprint, room_table

    plan = Plan.load()
    if cmd in ("validate", "all"):
        from tirol.validate import validate

        issues = validate(plan)
        print("validate:", "OK" if not issues else "\n  " + "\n  ".join(issues))
        if issues:
            return 1
    if cmd in ("rooms", "all"):
        rows = room_table(plan)
        print(f"{'room':<30}{'m²':>7}{'w':>7}{'d':>7}{'h':>6}  confidence")
        for r in rows:
            print(
                f"{r['name']:<30}{r['area_m2']:>7}{r['bbox_w_m']:>7}{r['bbox_d_m']:>7}{r['ceiling_m']:>6}  {r['confidence']}"
            )
        print(f"{'TOTAL net room area':<30}{sum(r['area_m2'] for r in rows):>7.1f}")
        print(f"{'Gross footprint (incl. walls)':<30}{footprint(plan).area / 1e6:>7.1f}")
    if cmd in ("export", "all"):
        from tirol.export import export_dxf, export_geometry

        export_geometry(plan)
        export_dxf(plan)
        print("export: derived/current/geometry.json, derived/current/plan/plan.dxf")
    if cmd in ("render", "all"):
        from tirol.render import render

        render(plan)
        print("render: derived/current/plan/plan.png")
    return 0


def run_variant(name: str, render_outputs: bool) -> bool:
    """Apply, validate and check a variant; optionally export geometry + render the plan. Returns report.ok."""
    from tirol.design.apply import apply_variant, export_variant_geometry, load_variant
    from tirol.design.checks import check_variant

    av = apply_variant(load_variant(name))
    report = check_variant(av)
    text = report.to_text()
    print(text)
    report_path = outputs(av.name).report
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(text + "\n")
    if render_outputs:
        from tirol.cad.dxf import export_variant_dxf
        from tirol.design.render_plan import render_variant_plan

        geo = export_variant_geometry(av)
        dxf = export_variant_dxf(av)
        png = render_variant_plan(av, report)
        print(
            f"render: {geo.relative_to(ROOT)}, {dxf.relative_to(ROOT)}, {png.relative_to(ROOT)}, "
            f"{report_path.relative_to(ROOT)}"
        )
    return report.ok


def _run_variant_captured(name: str) -> tuple[str, bool, str]:
    """Run `run_variant(name, render_outputs=True)` in a worker process and return (name, ok, stdout)."""
    import io
    from contextlib import redirect_stdout

    buf = io.StringIO()
    with redirect_stdout(buf):
        ok = run_variant(name, render_outputs=True)
    return name, ok, buf.getvalue()


# --------------------------------------------------------------------------- command handlers (lazy imports)
def _cmd_apply_measurements(argv: list[str]) -> int:
    from tirol.apply_measurements import main as apply_main

    apply_main(argv)
    return 0


def _cmd_measurement_template(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="tirol measurement-template",
        description="Write a blank model/measurements.csv template.",
    )
    ap.add_argument("--force", action="store_true", help="overwrite an existing CSV (wipes entered values)")
    ns = ap.parse_args(argv)
    from tirol.apply_measurements import CSV_PATH, write_template

    ok = write_template(force=ns.force)
    print(f"{CSV_PATH} {'written' if ok else 'exists (use --force to overwrite — this wipes entered values!)'}")
    return 0


def _cmd_measure_docs(argv: list[str]) -> int:
    _parse_no_args("measure-docs", "Regenerate measurement plan tables, mapping, and A4 sheets.", argv)
    from tirol.measure_doc import build_all

    build_all()
    return 0


def _cmd_measure_app(argv: list[str]) -> int:
    from tirol.measure_app.serve import main as measure_app

    return int(measure_app(argv) or 0)


def _cmd_cad(argv: list[str]) -> int:
    from tirol.cad.parallel import CAD_BACKENDS
    from tirol.cad.parallel import main as parallel_main

    return int(parallel_main(argv, default_backends=CAD_BACKENDS) or 0)


def _cmd_render_all(argv: list[str]) -> int:
    from tirol.cad.parallel import ALL_BACKENDS
    from tirol.cad.parallel import main as parallel_main

    return int(parallel_main(argv, default_backends=ALL_BACKENDS) or 0)


def _cmd_pascal(argv: list[str]) -> int:
    from tirol.pascal import main as pascal_main

    rest = list(argv)
    if "--only" in rest and rest.index("--only") + 1 < len(rest):  # `--only a,b` -> `--only=a,b` (one token)
        i = rest.index("--only")
        rest = [*rest[:i], f"--only={rest[i + 1]}", *rest[i + 2 :]]
    if "--mix" in rest:
        from tirol.mix import pascal_mix_args

        rest = pascal_mix_args(rest)
    pascal_main(rest)
    return 0


def _cmd_mix_family(cmd: str) -> Callable[[list[str]], int]:
    def _run(argv: list[str]) -> int:
        from tirol.mix import main as mix_main

        mix_main(cmd, argv)
        return 0

    return _run


def _cmd_lighting(argv: list[str]) -> int:
    from tirol.lighting import main as lighting_main

    return int(lighting_main(argv) or 0)


def _cmd_cost(argv: list[str]) -> int:
    from tirol.cost import main as cost_main

    return int(cost_main(argv) or 0)


def _cmd_ops_family(cmd: str) -> Callable[[list[str]], int]:
    def _run(argv: list[str]) -> int:
        from tirol.design.ops import main as ops_main

        return int(ops_main(cmd, argv) or 0)

    return _run


def _cmd_products(argv: list[str]) -> int:
    from tirol.products import main as products_main

    return int(products_main(argv) or 0)


def _cmd_mood(argv: list[str]) -> int:
    from tirol.style.gemini import main as mood_main

    return int(mood_main(argv) or 0)


def _cmd_check_derived(argv: list[str]) -> int:
    _parse_no_args("check-derived", "Verify derived/ geometry, reports, and schemas are in sync.", argv)
    from tirol.ci import main as ci_main

    return int(ci_main(["--derived"]) or 0)


def _cmd_ci(argv: list[str]) -> int:
    from tirol.ci import main as ci_main

    return int(ci_main(argv) or 0)


def _cmd_variants(argv: list[str]) -> int:
    _parse_no_args("variants", "List design variants in model/variants/.", argv)
    from tirol.design.apply import list_variants

    print("\n".join(list_variants()) or "(no variants in model/variants/)")
    return 0


def _cmd_variant_one(render_outputs: bool) -> Callable[[list[str]], int]:
    cmd = "render-variant" if render_outputs else "check-variant"

    def _run(argv: list[str]) -> int:
        ap = argparse.ArgumentParser(
            prog=f"tirol {cmd}",
            description="Apply, validate, check, and optionally render a design variant.",
        )
        ap.add_argument("name", help="variant name (see `tirol variants`)")
        ns = ap.parse_args(argv)
        return 0 if run_variant(ns.name, render_outputs=render_outputs) else 1

    return _run


def _cmd_variant_all(argv: list[str]) -> int:
    _parse_no_args("variant-all", "Run render-variant for every variant in model/variants/.", argv)
    import concurrent.futures
    import os

    from tirol.design.apply import list_variants

    vnames = list_variants()
    if len(vnames) > 1:
        workers = min(4, os.cpu_count() or 4, len(vnames))
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as pool:
            rows = list(pool.map(_run_variant_captured, vnames))
        results: dict[str, bool] = {}
        for n, ok, out_text in rows:
            if out_text:
                print(out_text, end="")
            results[n] = ok
    else:
        results = {n: run_variant(n, render_outputs=True) for n in vnames}
    print("\n".join(f"{n}: {'OK' if ok else 'ERRORS'}" for n, ok in results.items()))
    return 0 if all(results.values()) else 1


def _cmd_variant_schema(argv: list[str]) -> int:
    _parse_no_args("variant-schema", "Write variant.schema.json and part.schema.json.", argv)
    from tirol.design.apply import VARIANTS_DIR
    from tirol.design.model import json_schema, part_json_schema
    from tirol.design.parts import PARTS_DIR

    p = VARIANTS_DIR / "variant.schema.json"
    p.write_text(json.dumps(json_schema(), indent=1) + "\n")
    pp = PARTS_DIR / "part.schema.json"
    pp.write_text(json.dumps(part_json_schema(), indent=1) + "\n")
    print(f"wrote {p.relative_to(ROOT)}, {pp.relative_to(ROOT)}")
    return 0


def _cmd_styles(argv: list[str]) -> int:
    _parse_no_args("styles", "List style profiles in model/styles/.", argv)
    from tirol.style import list_styles

    print("\n".join(list_styles()) or "(no style profiles in model/styles/)")
    return 0


def _cmd_style_schema(argv: list[str]) -> int:
    _parse_no_args("style-schema", "Write model/styles/style.schema.json.", argv)
    from tirol.style import STYLES_DIR, style_json_schema

    STYLES_DIR.mkdir(parents=True, exist_ok=True)
    p = STYLES_DIR / "style.schema.json"
    p.write_text(json.dumps(style_json_schema(), indent=1) + "\n")
    print(f"wrote {p.relative_to(ROOT)}")
    return 0


def _cmd_style_validate(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="tirol style-validate",
        description="Validate a style profile and check any referenced GLB assets.",
    )
    ap.add_argument("name", help="style profile name (see `tirol styles`)")
    ns = ap.parse_args(argv)
    from tirol.style import load_style

    s = load_style(ns.name)
    missing_assets = [f"{k} -> {a.glb}" for k, a in s.furniture_assets.items() if not (ROOT / a.glb).exists()]
    print(
        f"style {s.name}: OK ({len(s.palette)} swatches, {len(s.materials)} materials, "
        f"{len(s.furniture_assets)} GLB bindings)"
    )
    if missing_assets:
        print("WARNING missing GLB assets (will fall back to procedural meshes):")
        for m in missing_assets:
            print(f"  - {m}")
    return 0


def _cmd_style_status(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="tirol style-status",
        description="Check age/staleness of styled Layer-1 and AI mood renders.",
    )
    ap.add_argument("variants", nargs="*", help="variant names (default: all variants)")
    ap.add_argument("--style", default="tirol_main", help="style profile name (default: tirol_main)")
    ap.add_argument(
        "--max-age-hours",
        type=float,
        default=24.0,
        help="staleness threshold in hours (default: 24.0)",
    )
    ns = ap.parse_args(argv)
    from tirol.style.mood import styled_render_status

    targets = ns.variants
    if not targets:
        from tirol.design.apply import list_variants

        targets = list_variants()
    for v in targets:
        st = styled_render_status(v, style=ns.style, max_age_hours=ns.max_age_hours)
        l1 = f"{st['layer1_count']} imgs (oldest {st['layer1_oldest_age_h']}h)" if st["layer1_count"] else "none"
        mood = f"{st['mood_count']} imgs (oldest {st['mood_oldest_age_h']}h)" if st["mood_count"] else "none"
        print(f"{v:<12} {ns.style:<12} {st['status']:<8} layer1={l1}; mood={mood} -> {st['action']}")
    return 0


def _cmd_style_palette(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="tirol style-palette",
        description="Extract CIE Lab pixel palette and moodboard PNG from inspiration images.",
    )
    ap.add_argument("image_dir", type=Path, help="directory containing inspiration images")
    ap.add_argument("--name", default=None, help="profile name (default: directory name)")
    ap.add_argument("--k", type=int, default=10, help="number of global swatches (default: 10)")
    ns = ap.parse_args(argv)
    from tirol.style.extract import extract_palette

    name = ns.name if ns.name is not None else ns.image_dir.name
    summary = extract_palette(ns.image_dir, name=name, k_global=ns.k)
    print(f"extracted palette from {summary['image_count']} images -> {summary['figure']}")
    for sw in summary["global_palette"]:
        print(
            f"  {sw['hex']}  {sw['pixel_share'] * 100:5.1f}%  ({sw['image_count']}/{summary['image_count']} imgs)  "
            f"{sw['role']:<8} {sw['name']}"
        )
    return 0


def _cmd_dashboard(argv: list[str]) -> int:
    from tirol.dashboard.serve import main as dashboard

    return int(dashboard(argv) or 0)


def _cmd_renders(argv: list[str]) -> int:
    """`tirol renders status|sync|publish|gc` (docs/tools/render_store.md)."""
    import os

    from tirol import render_store

    ap = argparse.ArgumentParser(prog="tirol renders", description="Shared render store (docs/tools/render_store.md).")
    sub = ap.add_subparsers(dest="action", required=True)
    for name, desc in (
        ("status", "per plan/folder: current / behind / fetchable / missing / unpublished"),
        ("sync", "publish unpublished local renders, then fetch the best version of every render"),
        ("publish", "publish local renders (keyed where a render stamp is current) without fetching"),
    ):
        p = sub.add_parser(name, help=desc, description=desc)
        p.add_argument("plans", nargs="*", help="plans (current, optie_1, _trials); default: all")
        if name == "sync":
            p.add_argument("--dry-run", action="store_true", help="only say what would be copied")
            p.add_argument("--quiet", action="store_true", help="one line, only when something changed; never fails")
    p = sub.add_parser("gc", help="prune old entries and unreferenced blobs")
    p.add_argument("--keep", type=int, default=render_store.KEEP, help="newest entries kept per job (default 3)")
    p.add_argument("--days", type=float, default=render_store.KEEP_DAYS, help="always keep younger entries (14)")
    p.add_argument("--dry-run", action="store_true")
    ns = ap.parse_args(argv)
    plans = (ns.plans or None) if ns.action != "gc" else None
    if ns.action == "sync" and ns.quiet:
        if os.environ.get("PRE_COMMIT_CHECKOUT_TYPE") == "0":
            return 0  # post-checkout of single files, not a branch/worktree checkout
        try:
            render_store.sync(plans, quiet=True)
        except Exception as exc:  # noqa: BLE001 - runs from git hooks: never fail a checkout or merge
            print(f"[store] warning: render sync failed ({type(exc).__name__}: {exc}); run `uv run tirol renders sync`")
        return 0
    if ns.action == "sync":
        render_store.sync(plans, dry_run=ns.dry_run)
    elif ns.action == "publish":
        render_store.sync(plans, publish_only=True, attribute_all=True)
    elif ns.action == "gc":
        render_store.gc(ns.keep, ns.days, dry_run=ns.dry_run)
    else:
        res = render_store.status(plans)
        if res.store is None:
            print(res.summary())
            return 0
        print(f"render store: {res.store}")
        print(f"{'folder':<44} {'state':<12} files  unpublished  to fetch  keys current")
        for g in sorted(res.groups.values(), key=lambda g: g.group):
            keys = f"{g.keys_current}/{g.keys_total}" if g.keys_total else "-"
            print(f"{g.group:<44} {g.state:<12} {g.files:>5}  {g.unpublished:>11}  {g.to_fetch:>8}  {keys:>12}")
    return 0


def _cmd_share_view_status(argv: list[str]) -> int:
    from tirol.share_view.status import main as share_view_status

    return int(share_view_status(argv) or 0)


COMMANDS: dict[str, Callable[[list[str]], int]] = {
    "validate": lambda argv: _base("validate", argv),
    "export": lambda argv: _base("export", argv),
    "render": lambda argv: _base("render", argv),
    "rooms": lambda argv: _base("rooms", argv),
    "all": lambda argv: _base("all", argv),
    "apply-measurements": _cmd_apply_measurements,
    "measurement-template": _cmd_measurement_template,
    "measure-docs": _cmd_measure_docs,
    "measure-app": _cmd_measure_app,
    "cad": _cmd_cad,
    "render-all": _cmd_render_all,
    "pascal": _cmd_pascal,
    "parts": _cmd_mix_family("parts"),
    "mix": _cmd_mix_family("mix"),
    "compare-slot": _cmd_mix_family("compare-slot"),
    "lighting": _cmd_lighting,
    "cost": _cmd_cost,
    "op": _cmd_ops_family("op"),
    "fit": _cmd_ops_family("fit"),
    "products": _cmd_products,
    "mood": _cmd_mood,
    "check-derived": _cmd_check_derived,
    "ci": _cmd_ci,
    "variants": _cmd_variants,
    "check-variant": _cmd_variant_one(render_outputs=False),
    "render-variant": _cmd_variant_one(render_outputs=True),
    "variant-all": _cmd_variant_all,
    "variant-schema": _cmd_variant_schema,
    "styles": _cmd_styles,
    "style-schema": _cmd_style_schema,
    "style-validate": _cmd_style_validate,
    "style-status": _cmd_style_status,
    "style-palette": _cmd_style_palette,
    "dashboard": _cmd_dashboard,
    "share-view-status": _cmd_share_view_status,
    "renders": _cmd_renders,
}


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else list(argv)
    if args and args[0] in ("-h", "--help", "help"):
        print(__doc__)
        raise SystemExit(0)
    cmd = args[0] if args else "all"
    handler = COMMANDS.get(cmd)
    if handler is None:
        print(f"tirol: unknown command {cmd!r} (run `tirol --help` for usage)", file=sys.stderr)
        raise SystemExit(2)
    rc = handler(args[1:])
    if rc:
        raise SystemExit(rc)


if __name__ == "__main__":
    main()
