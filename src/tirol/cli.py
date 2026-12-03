"""`uv run tirol <command>` — validate | export | render | rooms | all
| apply-measurements [--csv PATH] [--dry-run] [--force] | measure-docs | measurement-template [--force]."""

from __future__ import annotations

import sys

from tirol.export import export_dxf, export_geometry
from tirol.plan import Plan, footprint, room_table
from tirol.render import render
from tirol.validate import validate


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd == "apply-measurements":
        from tirol.apply_measurements import main as apply_main

        apply_main(sys.argv[2:])
        return
    if cmd == "measurement-template":
        from tirol.apply_measurements import CSV_PATH, write_template

        ok = write_template(force="--force" in sys.argv)
        print(f"{CSV_PATH} {'written' if ok else 'exists (use --force to overwrite — this wipes entered values!)'}")
        return
    if cmd == "measure-docs":
        from tirol.measure_doc import build_all

        build_all()
        return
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
        print("export: model/derived/geometry.json, model/derived/ground_floor.dxf")
    if cmd in ("render", "all"):
        render(plan)
        print("render: model/derived/ground_floor_plan.png")


if __name__ == "__main__":
    main()
