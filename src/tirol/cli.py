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
Share view:    share-view-status             is the published 3D viewer behind the Blender models? (exit 1 if so)
               share-view-status --mark-published <version>   record a publish (from site_share/source.json)
CAD & All:     cad [options]                 LibreCAD 2D (PDF/PNG) + FreeCAD 3D/BIM (.FCStd/.step/.ifc/SVG) in parallel
               render-all [options]          Matplotlib + DXF + Blender + LibreCAD + FreeCAD in parallel
CI:            check-derived                 verify derived/ geometry, reports, and variant schema are in sync
               ci                            run full local CI (hygiene, ruff, derived sync, pytest)
"""

from __future__ import annotations

import json
import sys

from tirol.export import export_dxf, export_geometry
from tirol.paths import outputs
from tirol.plan import ROOT, Plan, footprint, room_table
from tirol.render import render
from tirol.validate import validate


def _base(cmd: str) -> None:
    plan = Plan.load()
    if cmd in ("validate", "all"):
        issues = validate(plan)
        print("validate:", "OK" if not issues else "\n  " + "\n  ".join(issues))
        if issues:
            raise SystemExit(1)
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
        export_geometry(plan)
        export_dxf(plan)
        print("export: derived/current/geometry.json, derived/current/plan/plan.dxf")
    if cmd in ("render", "all"):
        render(plan)
        print("render: derived/current/plan/plan.png")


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


def main() -> None:
    args = sys.argv[1:]
    cmd = args[0] if args else "all"
    if cmd in ("validate", "export", "render", "rooms", "all"):
        _base(cmd)
        return
    if cmd == "apply-measurements":
        from tirol.apply_measurements import main as apply_main

        apply_main(args[1:])
        return
    if cmd == "measurement-template":
        from tirol.apply_measurements import CSV_PATH, write_template

        ok = write_template(force="--force" in args)
        print(f"{CSV_PATH} {'written' if ok else 'exists (use --force to overwrite — this wipes entered values!)'}")
        return
    if cmd == "measure-docs":
        from tirol.measure_doc import build_all

        build_all()
        return
    if cmd == "measure-app":
        from tirol.measure_app.serve import main as measure_app

        sys.exit(measure_app(args[1:]))
    if cmd in ("cad", "render-all"):
        from tirol.cad.parallel import ALL_BACKENDS, CAD_BACKENDS
        from tirol.cad.parallel import main as parallel_main

        rc = parallel_main(args[1:], default_backends=CAD_BACKENDS if cmd == "cad" else ALL_BACKENDS)
        raise SystemExit(rc)
    if cmd == "pascal":
        from tirol.pascal import main as pascal_main

        rest = args[1:]
        if "--only" in rest and rest.index("--only") + 1 < len(rest):  # `--only a,b` -> `--only=a,b` (one token)
            i = rest.index("--only")
            rest = [*rest[:i], f"--only={rest[i + 1]}", *rest[i + 2 :]]
        if "--mix" in rest:
            from tirol.mix import pascal_mix_args

            rest = pascal_mix_args(rest)
        pascal_main(rest)
        return
    if cmd in ("parts", "mix", "compare-slot"):
        from tirol.mix import main as mix_main

        mix_main(cmd, args[1:])
        return
    if cmd == "lighting":
        from tirol.lighting import main as lighting_main

        raise SystemExit(lighting_main(args[1:]))
    if cmd in ("op", "fit"):
        from tirol.design.ops import main as ops_main

        raise SystemExit(ops_main(cmd, args[1:]))
    if cmd == "products":
        from tirol.products import main as products_main

        raise SystemExit(products_main(args[1:]))
    if cmd == "mood":
        from tirol.style.gemini import main as mood_main

        raise SystemExit(mood_main(args[1:]))
    if cmd == "check-derived":
        from tirol.ci import main as ci_main

        raise SystemExit(ci_main(["--derived"]))
    if cmd == "ci":
        from tirol.ci import main as ci_main

        raise SystemExit(ci_main(args[1:]))
    from tirol.design.apply import VARIANTS_DIR, list_variants

    if cmd == "variants":
        print("\n".join(list_variants()) or "(no variants in model/variants/)")
    elif cmd in ("check-variant", "render-variant"):
        if len(args) < 2:
            raise SystemExit(f"usage: tirol {cmd} <name>   (available: {', '.join(list_variants())})")
        ok = run_variant(args[1], render_outputs=cmd == "render-variant")
        raise SystemExit(0 if ok else 1)
    elif cmd == "variant-all":
        import concurrent.futures
        import os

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
        raise SystemExit(0 if all(results.values()) else 1)
    elif cmd == "variant-schema":
        from tirol.design.model import json_schema, part_json_schema
        from tirol.design.parts import PARTS_DIR

        p = VARIANTS_DIR / "variant.schema.json"
        p.write_text(json.dumps(json_schema(), indent=1) + "\n")
        pp = PARTS_DIR / "part.schema.json"
        pp.write_text(json.dumps(part_json_schema(), indent=1) + "\n")
        print(f"wrote {p.relative_to(ROOT)}, {pp.relative_to(ROOT)}")
    elif cmd == "styles":
        from tirol.style import list_styles

        print("\n".join(list_styles()) or "(no style profiles in model/styles/)")
    elif cmd == "style-schema":
        from tirol.style import STYLES_DIR, style_json_schema

        STYLES_DIR.mkdir(parents=True, exist_ok=True)
        p = STYLES_DIR / "style.schema.json"
        p.write_text(json.dumps(style_json_schema(), indent=1) + "\n")
        print(f"wrote {p.relative_to(ROOT)}")
    elif cmd == "style-validate":
        from tirol.style import list_styles, load_style

        if len(args) < 2:
            raise SystemExit(f"usage: tirol style-validate <name>   (available: {', '.join(list_styles())})")
        s = load_style(args[1])
        missing_assets = [f"{k} -> {a.glb}" for k, a in s.furniture_assets.items() if not (ROOT / a.glb).exists()]
        print(
            f"style {s.name}: OK ({len(s.palette)} swatches, {len(s.materials)} materials, {len(s.furniture_assets)} GLB bindings)"
        )
        if missing_assets:
            print("WARNING missing GLB assets (will fall back to procedural meshes):")
            for m in missing_assets:
                print(f"  - {m}")
    elif cmd == "dashboard":
        from tirol.dashboard.serve import main as dashboard

        sys.exit(dashboard(args[1:]))
    elif cmd == "share-view-status":
        from tirol.share_view.status import main as share_view_status

        sys.exit(share_view_status(args[1:]))
    elif cmd == "style-status":
        from tirol.style.mood import styled_render_status

        style_name = "tirol_main"
        max_age_h = 24.0
        targets: list[str] = []
        i = 1
        while i < len(args):
            if args[i] == "--style" and i + 1 < len(args):
                style_name = args[i + 1]
                i += 2
            elif args[i].startswith("--style="):
                style_name = args[i].split("=", 1)[1]
                i += 1
            elif args[i] == "--max-age-hours" and i + 1 < len(args):
                max_age_h = float(args[i + 1])
                i += 2
            elif args[i].startswith("--max-age-hours="):
                max_age_h = float(args[i].split("=", 1)[1])
                i += 1
            else:
                targets.append(args[i])
                i += 1
        if not targets:
            targets = list_variants()
        for v in targets:
            st = styled_render_status(v, style=style_name, max_age_hours=max_age_h)
            l1 = f"{st['layer1_count']} imgs (oldest {st['layer1_oldest_age_h']}h)" if st["layer1_count"] else "none"
            mood = f"{st['mood_count']} imgs (oldest {st['mood_oldest_age_h']}h)" if st["mood_count"] else "none"
            print(f"{v:<12} {style_name:<12} {st['status']:<8} layer1={l1}; mood={mood} -> {st['action']}")
    elif cmd == "style-palette":
        from pathlib import Path

        from tirol.style.extract import extract_palette

        if len(args) < 2:
            raise SystemExit("usage: tirol style-palette <image_dir> [--name <profile_name>] [--k 10]")
        img_dir = Path(args[1])
        name = img_dir.name
        k_global = 10
        i = 2
        while i < len(args):
            if args[i] == "--name" and i + 1 < len(args):
                name = args[i + 1]
                i += 2
            elif args[i] == "--k" and i + 1 < len(args):
                k_global = int(args[i + 1])
                i += 2
            else:
                i += 1
        summary = extract_palette(img_dir, name=name, k_global=k_global)
        print(f"extracted palette from {summary['image_count']} images -> {summary['figure']}")
        for sw in summary["global_palette"]:
            print(
                f"  {sw['hex']}  {sw['pixel_share'] * 100:5.1f}%  ({sw['image_count']}/{summary['image_count']} imgs)  {sw['role']:<8} {sw['name']}"
            )
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
