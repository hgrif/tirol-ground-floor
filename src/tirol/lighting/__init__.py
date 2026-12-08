"""Lighting & electrical plans per variant (`model/lighting/<variant>.json`): model, checks, 2D sheet, DXF.

    uv run tirol lighting <variant> | --all     # check + derived/<variant>/lighting/{report.md,lighting.png,lighting.dxf}

See docs/tools/lighting.md.
"""

from __future__ import annotations

import sys


def run(name: str, render: bool = True) -> bool:
    from tirol.design.apply import apply_variant, load_variant
    from tirol.lighting.checks import check_lighting, report_text
    from tirol.lighting.model import load_lighting
    from tirol.paths import ROOT, outputs

    lp = load_lighting(name)
    av = apply_variant(load_variant(lp.variant))
    rep = check_lighting(av, lp)
    text = report_text(rep, lp)
    out = outputs(av.name)
    out.lighting_report.parent.mkdir(parents=True, exist_ok=True)
    out.lighting_report.write_text(text)
    print(f"{av.name}: {rep.count('error')} errors · {rep.count('warning')} warnings · {rep.count('info')} info")
    for f in rep.findings:
        if f.severity != "info":
            print(f"  {f.severity}: {f.message}")
    written = [out.lighting_report]
    if render and rep.ok:
        from tirol.lighting.dxf import export_lighting_dxf
        from tirol.lighting.render import render_lighting

        written += [render_lighting(av, lp, rep), export_lighting_dxf(av, lp, rep)]
    print("wrote: " + ", ".join(str(p.relative_to(ROOT)) for p in written))
    return rep.ok


def main(args: list[str]) -> int:
    from tirol.lighting.model import LIGHTING_DIR, json_schema, list_lighting

    if "--schema" in args:
        import json

        path = LIGHTING_DIR / "lighting.schema.json"
        path.write_text(json.dumps(json_schema(), indent=1) + "\n")
        print(f"wrote {path}")
        return 0
    names = list_lighting() if "--all" in args else [a for a in args if not a.startswith("-")]
    if not names:
        print(
            f"usage: tirol lighting <variant> | --all | --schema   (plans: {', '.join(list_lighting()) or 'none'})",
            file=sys.stderr,
        )
        return 2
    ok = [run(n, render="--no-render" not in args) for n in names]
    return 0 if all(ok) else 1
