"""CLI parser, execution, validation and refresh pipeline for `tirol op`."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Literal, get_args, get_origin

from tirol.design.apply import apply_variant, load_recipe
from tirol.design.model import Feature, OpeningSpec, Variant, WallSpec
from tirol.design.ops.commands import COMMANDS
from tirol.design.ops.workspace import _DEFAULT_ROOT, OpError, Workspace, _ops_outputs, _ops_root, _rel, _variant_path
from tirol.design.parts import CompositionError, compose, dump_json
from tirol.paths import is_mix
from tirol.plan import Plan


def _literal_choices(annotation) -> list[str]:
    if get_origin(annotation) is Literal:
        return list(get_args(annotation))
    out: list[str] = []
    for arg in get_args(annotation):
        if get_origin(arg) is Literal:
            out.extend(get_args(arg))
    return out


FEATURE_ROLES = _literal_choices(Feature.model_fields["role"].annotation)
OPENING_KINDS = _literal_choices(OpeningSpec.model_fields["kind"].annotation)
OPENING_LEAVES = _literal_choices(OpeningSpec.model_fields["leaf"].annotation)
WALL_SIDES = _literal_choices(WallSpec.model_fields["grow"].annotation)


def _findings(variant: Variant, root: Path | None = None):
    from tirol.design.checks import check_variant

    base = Plan.load((root or _ops_root()) / variant.base)
    av = apply_variant(variant, base=base)
    rep = check_variant(av)
    return av, rep, {(f.severity, f.check, f.message) for f in rep.findings if f.severity != "info"}


def _validate_lighting(av, root: Path) -> None:
    from tirol.lighting.model import lighting_path, load_lighting, place_fixtures

    lp_path = root / "model/lighting" / f"{av.name}.json"
    if not lp_path.is_file() and root == _DEFAULT_ROOT:
        lp_path = lighting_path(av.name)
    if lp_path.is_file():
        lp = load_lighting(lp_path)
        try:
            place_fixtures(lp, {it.id: it for it in av.items})
        except KeyError as e:
            msg = e.args[0] if e.args else str(e)
            raise ValueError(f"{av.name}: lighting plan {lp_path.name} references missing item ({msg})") from e


def _affected(ws: Workspace) -> list[str]:
    names = {ws.variant}
    for others in ws.using().values():
        names |= set(others)
    return sorted(names)


def _composed_for(ws: Workspace, name: str) -> Variant:
    if name == ws.variant:
        return ws.compose().variant
    return compose(load_recipe(_variant_path(name, ws.root)), root=ws.root, part_loader=ws.loader).variant


def parser() -> argparse.ArgumentParser:
    import tirol.design.ops as _ops

    p = argparse.ArgumentParser(
        prog="tirol op", description=_ops.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    def cmd(name: str, help_: str, variant: bool = True) -> argparse.ArgumentParser:
        c = sub.add_parser(name, help=help_)
        if variant:
            c.add_argument("variant")
        c.add_argument("--dry-run", action="store_true", help="show what would change; write nothing")
        c.add_argument("--render", action="store_true", help="also redraw the 2D plan PNG + DXF")
        c.add_argument("--part", help="slot whose part takes a change to a base node (default: the recipe's tweaks)")
        return c

    c = cmd("show", "compact table of the variant: parts, walls, openings, rooms, items (with owning part)")
    c.add_argument("what", nargs="?", default="all", choices=["all", "walls", "openings", "rooms", "items"])
    c = cmd(
        "move-item", "move / rotate / raise an item: --x/--y (absolute), --dx/--dy, --rot/--drot, --z0/--dz (height)"
    )
    c.add_argument("id")
    for k in ("x", "y", "dx", "dy", "rot", "drot", "z0", "dz"):
        c.add_argument(f"--{k}", type=float)
    c = cmd("place", "place a library item (`uv run python -m tirol.design.library` lists types)")
    c.add_argument("type")
    c.add_argument("--x", type=float, required=True)
    c.add_argument("--y", type=float, required=True)
    c.add_argument("--rot", type=float, default=0)
    for k in ("w", "d", "h"):
        c.add_argument(f"--{k}", type=float)
    c.add_argument("--id")
    c.add_argument("--label")
    c.add_argument("--color")
    c.add_argument("--z0", type=float, help="mounting height (bottom above the floor, mm), overrides the library's")
    c.add_argument("--art", help="wall_art: artwork '<set>/<piece>' from assets/art/<set>/manifest.json")
    c.add_argument("--note")
    c = cmd("remove-item", "remove an item (a base item is removed via items_remove)")
    c.add_argument("id")
    c = cmd("add-appliance", "add a sink/hob/fridge/... module to a kitchen run or island")
    c.add_argument("run")
    c.add_argument("role", choices=FEATURE_ROLES)
    c.add_argument("--offset", type=float, required=True, help="mm from the run's local left end to the module centre")
    c.add_argument("--w", type=float)
    c.add_argument("--depth", type=float)
    c.add_argument("--allow-second", action="store_true")
    c = cmd("move-appliance", "move (--offset / --by) or --remove an appliance module in a run")
    c.add_argument("run")
    c.add_argument("role")
    c.add_argument("--offset", type=float)
    c.add_argument("--by", type=float)
    c.add_argument("--w", type=float)
    c.add_argument("--nth", type=int, default=0)
    c.add_argument("--remove", action="store_true")
    c = cmd("resize-run", "change a run's width; --anchor left|right|centre keeps that end (features follow)")
    c.add_argument("id")
    c.add_argument("--w", type=float, required=True)
    c.add_argument("--anchor", choices=["left", "right", "centre"], default="left")
    c = cmd("move-wall", "move a wall by --dx/--dy; its openings and the room corners on it follow")
    c.add_argument("id")
    c.add_argument("--dx", type=float)
    c.add_argument("--dy", type=float)
    c = cmd("add-wall", "add a wall: --path 'x1,y1 x2,y2 …' --grow left|right")
    c.add_argument("--id", required=True)
    c.add_argument("--path", required=True)
    c.add_argument("--grow", choices=WALL_SIDES, required=True)
    c.add_argument("--thickness", type=float, default=70)
    c.add_argument("--height", type=float, default=2450)
    c.add_argument("--type", default="partition")
    c.add_argument("--name")
    c = cmd("add-opening", "add a door/window/opening to a wall")
    c.add_argument("--id", required=True)
    c.add_argument("--wall", required=True)
    c.add_argument("--kind", choices=OPENING_KINDS, required=True)
    c.add_argument("--x-range")
    c.add_argument("--y-range")
    c.add_argument("--segment", type=int)
    c.add_argument("--height", type=float, default=2300)
    c.add_argument("--sill", type=float, default=0)
    c.add_argument("--leaf", choices=OPENING_LEAVES)
    c.add_argument("--swing", help="into[:hinge], e.g. left:end")
    c = cmd("move-opening", "move an opening: --x-range/--y-range a,b or --dx/--dy")
    c.add_argument("id")
    c.add_argument("--x-range")
    c.add_argument("--y-range")
    c.add_argument("--dx", type=float)
    c.add_argument("--dy", type=float)
    c = cmd("paint", "item colour (#rrggbb), or with --style <profile> a style material colour")
    c.add_argument("target")
    c.add_argument("color")
    c.add_argument("--style")
    c = cmd("paint-wall", "accent colour on one face of a wall (#rrggbb, or none = back to the style plaster)")
    c.add_argument("wall")
    c.add_argument("color")
    c.add_argument("--side", choices=WALL_SIDES, help="face left / right of the wall's path direction")
    c.add_argument("--room", help="the face that looks into this room")
    c.add_argument("--note")
    c = cmd("fork", "copy the recipe to a new draft variant (same part files)")
    c.add_argument("new")
    c.add_argument("--title")
    c = sub.add_parser("fork-part", help="copy a part; with --in <variant> that variant uses the copy")
    c.add_argument("slot")
    c.add_argument("part")
    c.add_argument("new")
    c.add_argument("--in", dest="variant")
    c.add_argument("--description")
    c.add_argument("--dry-run", action="store_true")
    c.add_argument("--render", action="store_true")
    c.add_argument("--part", help=argparse.SUPPRESS)
    return p


def prepare(argv: list[str], root: Path | None = None) -> tuple[Workspace, argparse.Namespace]:
    """Parse and apply an op in memory (nothing written)."""
    a = parser().parse_args(argv)
    ws = Workspace(a.variant or "", root=root or _ops_root())
    COMMANDS[a.cmd](ws, a)
    return ws, a


def run(argv: list[str], root: Path | None = None) -> int:
    ws, a = prepare(argv, root=root)
    if a.cmd == "show":
        return 0
    for line in ws.log:
        print(line)
    if a.cmd == "fork-part" and not a.variant:
        if not a.dry_run:
            for p in ws.save():
                print(f"wrote {_rel(p, ws.root)}")
        return 0
    if a.cmd == "fork":
        if not a.dry_run:
            if ws.fork_data is not None:
                ws.created[a.new].write_text(dump_json(ws.fork_data))
            print(f"next: uv run tirol render-variant {a.new}")
        return 0
    if ws.style_edits:
        if not a.dry_run:
            for p, data in ws.style_edits:
                p.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
        print("style changed: re-render in Blender only when asked (`scripts/blender/run.py --style …`)")
        return 0
    # validate: every affected variant must compose + apply (+ lighting refs), before anything is written
    names = _affected(ws)
    after = {}
    try:
        for n in names:
            after[n] = _findings(_composed_for(ws, n), ws.root)
            _validate_lighting(after[n][0], ws.root)
    except (CompositionError, KeyError, ValueError) as e:
        print(f"op {a.cmd}: rejected, nothing written:\n  {e}")
        return 2
    before = {}
    for n in names:
        try:
            before[n] = _load_disk(n, ws.root)
        except Exception:  # noqa: BLE001 - a broken on-disk state only loses the comparison
            before[n] = None
    for label, others in ws.using().items():
        if others:
            print(
                f"note: {label} is shared — this change also reaches {', '.join(others)} "
                f"(`tirol op fork-part {label.replace('/', ' ')} <new> --in {ws.variant}` to keep it local)"
            )
    for n in names:
        _av, rep, now = after[n]
        old = before[n][2] if before[n] else set()
        e0, w0 = (before[n][1].count("error"), before[n][1].count("warning")) if before[n] else ("?", "?")
        print(f"{n}: {rep.count('error')} errors (was {e0}), {rep.count('warning')} warnings (was {w0})")
        for sev, chk, msg in sorted(now - old):
            print(f"  + {sev} [{chk}] {msg}")
        for sev, chk, msg in sorted(old - now):
            print(f"  - {sev} [{chk}] {msg}")
    if a.dry_run:
        print("dry run: nothing written")
        return 0
    for p in ws.save():
        print(f"wrote {_rel(p, ws.root)}")
    for n in names:
        _refresh(n, after[n][0], after[n][1], a.render, root=ws.root)
    return 0 if all(after[n][1].ok for n in names) else 1


def _load_disk(name: str, root: Path | None = None):
    r = root or _ops_root()
    recipe = load_recipe(_variant_path(name, r))
    return _findings(compose(recipe, root=r).variant, r)


def _refresh(name: str, av, report, render: bool, root: Path | None = None) -> None:
    from tirol.design.apply import export_variant_geometry

    out = _ops_outputs(name)
    out.report.parent.mkdir(parents=True, exist_ok=True)
    out.report.write_text(report.to_text() + "\n")
    if not is_mix(name):
        export_variant_geometry(av)
    if render:
        from tirol.cad.dxf import export_variant_dxf
        from tirol.design.render_plan import render_variant_plan

        export_variant_dxf(av)
        print(f"render: {_rel(render_variant_plan(av, report), root or _ops_root())}")


def main(cmd: str, argv: list[str]) -> int:
    if cmd == "fit":
        from tirol.design.fit import main as fit_main

        return fit_main(argv)
    if not argv or argv[0] in ("-h", "--help", "help"):
        parser().print_help()
        return 0
    try:
        return run(argv)
    except (OpError, CompositionError, FileNotFoundError) as e:
        print(f"op: {e}")
        return 2
