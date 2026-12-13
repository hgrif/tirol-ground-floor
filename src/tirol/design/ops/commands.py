"""Edit command handlers (`op_*`) for `tirol.design.ops`."""

from __future__ import annotations

import copy
import itertools
import json
import math

from shapely.geometry import LineString
from shapely.geometry import Point as ShpPoint

from tirol.design.apply import apply_variant
from tirol.design.library import LIBRARY, get
from tirol.design.model import Part
from tirol.design.ops.geometry import (
    _check_features,
    _path,
    _range_args,
    _slide,
    _width,
    wall_side_towards,
)
from tirol.design.ops.workspace import _DEFAULT_ROOT, KINDS, OpError, Workspace, _r, _rel, _variant_path
from tirol.design.parts import TWEAKS, part_path
from tirol.plan import room_polygon, wall_solid


def _item_entry(ws: Workspace, item_id: str, part_slot: str | None = None) -> tuple[str, dict]:
    """The editable entry of an item; a base-plan item is copied into the tweaks (and removed from the base)."""
    hit = ws.find("item", item_id)
    if hit:
        return hit[0], hit[1]
    plan = ws.base_plan()
    base = next((i for i in plan.items if i["id"] == item_id), None)
    if base is None:
        known = sorted(it.id for it in apply_variant(ws.compose().variant, base=plan).items)
        raise OpError(f"no item {item_id!r} in {ws.variant}; items: {', '.join(known)}")
    label = ws.default_label(part_slot)
    doc = ws.doc(label)
    doc.setdefault("items_remove", []).append(item_id)
    entry = copy.deepcopy(base)
    doc.setdefault("items", []).append(entry)
    ws.log.append(f"base item {item_id} copied into {label} (and removed from the base) so it can be edited")
    zone_label = ws.label_for_point(base["x"], base["y"], get(base["type"]).category) if ws.is_recipe else label
    if not part_slot and zone_label not in (label, TWEAKS):
        ws.log.append(
            f"  (it stands in the {zone_label.split('/')[0]} zone: `--part {zone_label.split('/')[0]}` "
            f"puts it in {zone_label} instead, shared by every variant using that part)"
        )
    return label, entry


def _run(ws: Workspace, run_id: str) -> tuple[str, dict]:
    label, e = _item_entry(ws, run_id)
    lib = get(e["type"])
    if not lib.counter and not lib.key.startswith("kitchen"):
        raise OpError(f"{run_id} ({lib.key}) is not a kitchen run / island / counter")
    return label, e


def _wall_entry(ws: Workspace, wall_id: str, part_slot: str | None) -> tuple[str, dict, dict]:
    """(label, editable wall dict, composed wall before the edit). Base walls get a `walls_modify` entry."""
    av = apply_variant(ws.compose().variant, base=ws.base_plan())
    wall = next((w for w in av.plan.walls if w["id"] == wall_id), None)
    if wall is None:
        raise OpError(f"no wall {wall_id!r} in {ws.variant}")
    hit = ws.find("wall", wall_id)
    if hit:
        label, e, coll = hit
        if coll == "walls_modify" and "path" not in e:
            e["path"] = copy.deepcopy(wall["path"])
        return label, e, copy.deepcopy(wall)
    label = ws.default_label(part_slot)
    e = {"id": wall_id, "path": copy.deepcopy(wall["path"])}
    ws.doc(label).setdefault("walls_modify", []).append(e)
    return label, e, copy.deepcopy(wall)


def _edit_entry(ws: Workspace, kind: str, node_id: str, fallback: str) -> tuple[str, dict]:
    """Entry that adds/modifies a node, or a new `<kind>s_modify` entry in `fallback` for a base node."""
    hit = ws.find(kind, node_id)
    if hit:
        return hit[0], hit[1]
    e = {"id": node_id}
    ws.doc(fallback).setdefault(KINDS[kind][1], []).append(e)
    return fallback, e


def op_move_item(ws: Workspace, a) -> None:
    label, e = _item_entry(ws, a.id, a.part)
    before = (e["x"], e["y"], e.get("rotation", 0))
    if a.x is not None or a.y is not None:
        e["x"], e["y"] = _r(a.x if a.x is not None else e["x"]), _r(a.y if a.y is not None else e["y"])
    e["x"], e["y"] = _r(e["x"] + (a.dx or 0)), _r(e["y"] + (a.dy or 0))
    if a.rot is not None:
        e["rotation"] = _r(a.rot % 360)
    if a.drot:
        e["rotation"] = _r((e.get("rotation", 0) + a.drot) % 360)
    height = ""
    if a.z0 is not None or a.dz:
        z0_before = e.get("z0", get(e["type"]).z0)
        e["z0"] = _r((a.z0 if a.z0 is not None else z0_before) + (a.dz or 0))
        height = f", z0 {_r(z0_before)} -> {e['z0']}"
    ws.touch(label)
    ws.log.append(
        f"{a.id}: ({_r(before[0])}, {_r(before[1])}) rot {_r(before[2])} -> ({e['x']}, {e['y']}) "
        f"rot {_r(e.get('rotation', 0))}{height} in {label}"
    )


def op_place(ws: Workspace, a) -> None:
    if a.type not in LIBRARY:
        close = [k for k in LIBRARY if a.type.split("_")[0] in k][:8]
        raise OpError(f"unknown library type {a.type!r}" + (f"; similar: {', '.join(close)}" if close else ""))
    lib = get(a.type)
    existing = {it.id for it in apply_variant(ws.compose().variant, base=ws.base_plan()).items}
    item_id = a.id
    if not item_id:
        prefix = {"kitchen": "K", "dining": "D", "living": "L", "storage": "S", "sanitary": "W"}.get(lib.category, "X")
        n = 1
        while f"{prefix}_{a.type}_{n}" in existing:
            n += 1
        item_id = f"{prefix}_{a.type}_{n}"
    if item_id in existing:
        raise OpError(f"item id {item_id} already exists in {ws.variant}")
    entry = {"id": item_id, "type": a.type, "x": _r(a.x), "y": _r(a.y), "rotation": _r((a.rot or 0) % 360)}
    for k in ("w", "d", "h"):
        if getattr(a, k) is not None:
            entry[k] = _r(getattr(a, k))
    if a.label:
        entry["label"] = a.label
    if a.color:
        entry["color"] = a.color
    if a.z0 is not None:
        entry["z0"] = _r(a.z0)
    if a.art:
        from tirol.design.art import art_pieces

        if a.type != "wall_art" or a.art not in art_pieces():
            raise OpError(f"--art {a.art!r}: only for wall_art, one of {', '.join(sorted(art_pieces()))}")
        entry["art"] = a.art
    if a.note:
        entry["note"] = a.note
    label = ws.label_for_point(a.x, a.y, lib.category, a.part)
    ws.doc(label).setdefault("items", []).append(entry)
    ws.touch(label)
    ws.log.append(
        f"placed {item_id} ({a.type} {_width(entry):.0f} x {entry.get('d') or lib.d:.0f}) at "
        f"({entry['x']}, {entry['y']}) rot {entry['rotation']} in {label}"
    )


def op_remove_item(ws: Workspace, a) -> None:
    hit = ws.find("item", a.id)
    if hit:
        label, e, _ = hit
        doc = ws.doc(label)
        doc["items"] = [i for i in doc["items"] if i["id"] != a.id]
        if a.id in doc.get("items_remove", []):  # a base item that was copied in: keep it removed
            ws.log.append(f"{a.id} stays removed from the base ({label})")
        ws.touch(label)
        ws.log.append(f"removed {a.id} ({e['type']}) from {label}")
        return
    plan = ws.base_plan()
    if not any(i["id"] == a.id for i in plan.items):
        raise OpError(f"no item {a.id!r} in {ws.variant}")
    label = ws.default_label(a.part)
    ws.doc(label).setdefault("items_remove", []).append(a.id)
    ws.touch(label)
    ws.log.append(f"base item {a.id} removed via {label}")


def op_add_appliance(ws: Workspace, a) -> None:
    label, e = _run(ws, a.run)
    feats = e.setdefault("features", [])
    if any(f["role"] == a.role for f in feats) and not a.allow_second:
        raise OpError(f"{a.run} already has a {a.role}; use move-appliance (or --allow-second)")
    f = {"role": a.role, "offset": _r(a.offset)}
    if a.w:
        f["w"] = _r(a.w)
    if a.depth:
        f["depth"] = _r(a.depth)
    feats.append(f)
    feats.sort(key=lambda f: f["offset"])
    _check_features(e)
    ws.touch(label)
    ws.log.append(f"{a.run}: + {a.role} at {f['offset']} mm from the left end in {label}")


def op_move_appliance(ws: Workspace, a) -> None:
    label, e = _run(ws, a.run)
    hits = [f for f in e.get("features", []) if f["role"] == a.role]
    if not hits:
        raise OpError(f"{a.run} has no {a.role} ({', '.join(f['role'] for f in e.get('features', [])) or 'none'})")
    f = hits[a.nth]
    old = f["offset"]
    if a.remove:
        e["features"].remove(f)
        ws.log.append(f"{a.run}: - {a.role} (was at {old}) in {label}")
    else:
        f["offset"] = _r(a.offset if a.offset is not None else old + (a.by or 0))
        if a.w:
            f["w"] = _r(a.w)
        e["features"].sort(key=lambda f: f["offset"])
        ws.log.append(f"{a.run}: {a.role} {old} -> {f['offset']} mm in {label}")
    _check_features(e)
    ws.touch(label)


def op_resize_run(ws: Workspace, a) -> None:
    label, e = _item_entry(ws, a.id)
    lib = get(e["type"])
    if not lib.resizable:
        raise OpError(f"{a.id} ({lib.key}) is not resizable")
    w0 = _width(e)
    w1 = float(a.w)
    rot = math.radians(e.get("rotation", 0))
    ux, uy = math.cos(rot), math.sin(rot)  # local +x in plan coordinates
    shift = {"left": (w1 - w0) / 2, "right": -(w1 - w0) / 2, "centre": 0.0}[a.anchor]
    e["x"], e["y"] = _r(e["x"] + ux * shift), _r(e["y"] + uy * shift)
    e["w"] = _r(w1)
    feat_shift = {"left": 0.0, "right": w1 - w0, "centre": (w1 - w0) / 2}[a.anchor]
    for f in e.get("features", []):
        f["offset"] = _r(f["offset"] + feat_shift)
    if "back_cabinets" in e:
        kept = []
        for b in e["back_cabinets"]:
            s = _r(min(w1, max(0.0, b["start"] + feat_shift)))
            end = _r(min(w1, max(0.0, b["end"] + feat_shift)))
            if s < end:
                b["start"], b["end"] = s, end
                kept.append(b)
        if kept:
            e["back_cabinets"] = kept
        else:
            del e["back_cabinets"]
    _check_features(e)
    ws.touch(label)
    ws.log.append(f"{a.id}: width {w0:.0f} -> {w1:.0f} ({a.anchor} end fixed), centre ({e['x']}, {e['y']}) in {label}")


def op_move_wall(ws: Workspace, a) -> None:
    dx, dy = a.dx or 0.0, a.dy or 0.0
    av = apply_variant(ws.compose().variant, base=ws.base_plan())
    label, e, old = _wall_entry(ws, a.id, a.part)
    others = [w for w in av.plan.walls if w["id"] != a.id]
    pts = old["path"]

    def along_at(q) -> tuple[float, float]:  # direction of the moved wall's segment nearest to q
        segs = list(itertools.pairwise(pts))
        (x1, y1), (x2, y2) = min(segs, key=lambda s_: LineString(s_).distance(ShpPoint(q)))
        L = math.hypot(x2 - x1, y2 - y1) or 1.0
        return (x2 - x1) / L, (y2 - y1) / L

    new_path = [[_r(x + dx), _r(y + dy)] for x, y in e["path"]]
    for k in (0, len(new_path) - 1):  # wall ends on a crossing wall slide along it
        q, hit = _slide(pts[k], (dx, dy), along_at(pts[k]), others)
        if hit:
            new_path[k] = q
            ws.log.append(f"  end {k and 'last' or 'first'} slides along {hit} to {q}")
    e["path"] = new_path
    ws.touch(label)
    ws.log.append(f"{a.id}: moved ({_r(dx)}, {_r(dy)}) in {label}")
    # openings in this wall keep their place along it
    for o in av.plan.openings:
        if o["wall"] != a.id:
            continue
        updates = {k: [_r(v + d) for v in o[k]] for k, d in (("x_range", dx), ("y_range", dy)) if k in o and d}
        if not updates:
            continue
        ol, oe = _edit_entry(ws, "opening", o["id"], label)
        oe.update(updates)
        ws.touch(ol)
        ws.log.append(f"  opening {o['id']} follows ({ol})")
    # room corners on the wall's faces move with it
    solid = wall_solid(old).buffer(5)
    for r in av.plan.rooms:
        poly = r["polygon"]
        moved = [
            _slide((x, y), (dx, dy), along_at((x, y)), others)[0] if solid.contains(ShpPoint(x, y)) else [x, y]
            for x, y in poly
        ]
        if moved == [list(p) for p in poly]:
            continue
        rl, re_ = _edit_entry(ws, "room", r["id"], label)
        re_["polygon"] = moved
        ws.touch(rl)
        ws.log.append(f"  room {r['id']} corners on the wall follow ({rl})")
    joins = [
        w["id"]
        for w in av.plan.walls
        if w["id"] != a.id and any(solid.contains(ShpPoint(p)) for p in (w["path"][0], w["path"][-1]))
    ]
    if joins:
        ws.log.append(
            f"  check the joints: wall ends of {', '.join(joins)} touched the old position "
            "(not moved; `op move-wall` / `op add-wall` them if needed)"
        )


def op_add_wall(ws: Workspace, a) -> None:
    path = _path(a.path)
    if len(path) < 2:
        raise OpError("--path needs at least two points: 'x1,y1 x2,y2'")
    wall = {
        "id": a.id,
        "name": a.name or "",
        "path": path,
        "thickness": _r(a.thickness),
        "grow": a.grow,
        "height": _r(a.height),
        "type": a.type,
        "load_bearing": False,
        "confidence": "design",
        "source": "variant: tirol op add-wall",
    }
    mid = path[len(path) // 2 - 1] if len(path) > 2 else [(path[0][0] + path[1][0]) / 2, (path[0][1] + path[1][1]) / 2]
    label = ws.label_for_point(*mid, part_slot=a.part)
    ws.doc(label).setdefault("walls_add", []).append(wall)
    ws.touch(label)
    ws.log.append(f"added wall {a.id} {path} ({a.thickness:.0f} thick, grows {a.grow}) in {label}")


def op_add_opening(ws: Workspace, a) -> None:
    rng = _range_args(a)
    if not rng and a.segment is None:
        raise OpError("give --x-range a,b or --y-range a,b (or --segment)")
    o = {"id": a.id, "wall": a.wall, "kind": a.kind, **rng, "height": _r(a.height), "sill": _r(a.sill)}
    if a.segment is not None:
        o["segment"] = a.segment
    if a.leaf:
        o["leaf"] = a.leaf
    if a.swing:
        into, _, hinge = a.swing.partition(":")
        o["swing"] = {"into": into, "hinge": hinge or "start"}
    hit = ws.find("wall", a.wall)
    label = hit[0] if hit and hit[2] == "walls_add" and not a.part else ws.default_label(a.part)
    ws.doc(label).setdefault("openings_add", []).append(o)
    ws.touch(label)
    ws.log.append(f"added {a.kind} {a.id} in {a.wall} {rng or {'segment': a.segment}} in {label}")


def op_move_opening(ws: Workspace, a) -> None:
    av = apply_variant(ws.compose().variant, base=ws.base_plan())
    o = next((o for o in av.plan.openings if o["id"] == a.id), None)
    if o is None:
        raise OpError(f"no opening {a.id!r} in {ws.variant}")
    label, e = _edit_entry(ws, "opening", a.id, ws.default_label(a.part))
    new = _range_args(a)
    for k, d in (("x_range", a.dx), ("y_range", a.dy)):
        if d and k in o:
            new[k] = [_r(v + d) for v in o[k]]
    if not new:
        raise OpError("give --x-range/--y-range or --dx/--dy")
    e.update(new)
    ws.touch(label)
    ws.log.append(f"{a.id}: { ({k: o.get(k) for k in new}) } -> {new} in {label}")


def op_paint(ws: Workspace, a) -> None:
    if a.style:
        from tirol.style import STYLES_DIR

        styles_dir = ws.root / "model/styles" if ws.root != _DEFAULT_ROOT else STYLES_DIR
        p = styles_dir / f"{a.style}.json"
        data = json.loads(p.read_text())
        mats = data.get("materials", {})
        if a.target not in mats:
            raise OpError(f"style {a.style} has no material {a.target!r} ({', '.join(mats)})")
        old = mats[a.target]["color"]
        mats[a.target]["color"] = a.color
        ws.style_edits = [(p, data)]
        ws.log.append(f"style {a.style}: {a.target} {old} -> {a.color} (every variant rendered in this style)")
        return
    label, e = _item_entry(ws, a.target, a.part)
    old = e.get("color")
    e["color"] = a.color
    ws.touch(label)
    ws.log.append(f"{a.target}: colour {old or '(style default)'} -> {a.color} in {label}")


def op_paint_wall(ws: Workspace, a) -> None:
    """Accent colour on one face of a wall (`walls_paint`); `none` removes it (back to the style's plaster)."""
    av = apply_variant(ws.compose().variant, base=ws.base_plan())
    wall = next((w for w in av.plan.walls if w["id"] == a.wall), None)
    if wall is None:
        raise OpError(f"no wall {a.wall!r} in {ws.variant}")
    if bool(a.side) == bool(a.room):
        raise OpError("give --side left|right or --room <room id>")
    side = a.side
    if a.room:
        room = next((r for r in av.plan.rooms if r["id"] == a.room), None)
        if room is None:
            raise OpError(f"no room {a.room!r} in {ws.variant}")
        side = wall_side_towards(wall, room)
    colour = None if a.color.lower() == "none" else a.color.upper()
    if colour is not None and not (
        len(colour) == 7 and colour[0] == "#" and all(c in "0123456789ABCDEF" for c in colour[1:])
    ):
        raise OpError(f"colour {a.color!r}: give #rrggbb or none")
    labels = list(ws.parts) + ([TWEAKS] if ws.is_recipe else [ws.recipe["name"]])
    for label in labels:
        doc = ws.recipe.get("tweaks") or {} if label == TWEAKS else ws.doc(label)
        entries = doc.get("walls_paint", [])
        for e in entries:
            if e["wall"] == a.wall and e["side"] == side:
                old = e["color"]
                if colour is None:
                    entries.remove(e)
                    if not entries:
                        del doc["walls_paint"]
                else:
                    e["color"] = colour
                ws.touch(label)
                ws.log.append(f"{a.wall} {side} face: {old} -> {colour or '(style plaster)'} in {label}")
                return
    if colour is None:
        raise OpError(f"{a.wall} {side} face has no accent colour in {ws.variant}")
    owner = None if a.part else ws.owner("wall", a.wall)
    # a wall a part adds goes with that part (so a mix with another part for that slot drops it); base walls: tweaks
    label = owner if owner in ws.parts and ws.find("wall", a.wall) else ws.default_label(a.part)
    entry = {"wall": a.wall, "side": side, "color": colour, **({"note": a.note} if a.note else {})}
    ws.doc(label).setdefault("walls_paint", []).append(entry)
    ws.touch(label)
    ws.log.append(f"{a.wall} {side} face: (style plaster) -> {colour} in {label}")


def op_fork(ws: Workspace, a) -> None:
    dest = _variant_path(a.new, ws.root)
    if dest.exists():
        raise OpError(f"{_rel(dest, ws.root)} exists")
    data = copy.deepcopy(ws.recipe) | {
        "name": a.new,
        "status": "draft",
        "title": a.title or f"{ws.recipe['title']} (fork of {ws.variant})",
    }
    ws.created[a.new] = dest
    ws.fork_data = data
    ws.log.append(f"fork {ws.variant} -> {_rel(dest, ws.root)} (status draft; shares the same part files)")


def op_fork_part(ws: Workspace, a) -> None:
    src = part_path(a.slot, a.part, ws.root)
    dest = part_path(a.slot, a.new, ws.root)
    if not src.exists():
        raise OpError(f"no part {a.slot}/{a.part}")
    if dest.exists():
        raise OpError(f"{_rel(dest, ws.root)} exists")
    raw = src.read_text()
    Part.model_validate_json(raw)
    data = json.loads(raw)
    if ws.variant or a.description:
        data["description"] = (a.description or f"Fork of {a.slot}/{a.part}: " + data.get("description", "")).strip()
    ws.created[f"{a.slot}/{a.new}"] = dest
    ws.parts[f"{a.slot}/{a.new}"] = data
    ws.touch(f"{a.slot}/{a.new}")
    if not ws.variant:
        ws.log.append(
            f"fork-part: {_rel(src, ws.root)} -> {_rel(dest, ws.root)}"
            f"{' (dry run)' if a.dry_run else ''}; use it with: tirol mix <variant> --{a.slot} {a.new}"
        )
        return
    ws.log.append(f"fork-part {a.slot}/{a.part} -> {a.slot}/{a.new}")
    if ws.is_recipe and ws.recipe["parts"].get(a.slot) == a.part:
        ws.recipe["parts"][a.slot] = a.new
        ws.touch(TWEAKS)  # the recipe file
        ws.log.append(f"{ws.variant} now uses {a.slot}/{a.new}")


def op_show(ws: Workspace, a) -> None:
    comp = ws.compose()
    av = apply_variant(comp.variant, base=ws.base_plan())
    own = {i: lbl for (_, i), lbl in comp.owner.items()}
    r = ws.recipe
    print(f"{r['name']} — {r['title']}")
    if ws.is_recipe:
        print(
            "parts: " + ", ".join(f"{s}={p}" for s, p in r["parts"].items()) + ("  + tweaks" if r.get("tweaks") else "")
        )
    if a.what in ("all", "walls"):
        v = comp.variant
        print(f"\nwalls removed: {', '.join(f'{w} [{own.get(w)}]' for w in v.walls_remove) or '-'}")
        print(f"{'wall':<24}{'path':<46}{'t':>5} grow  part")
        for w in av.plan.walls:
            if w["id"] in own:
                path = " ".join(f"{_r(x)},{_r(y)}" for x, y in w["path"])
                print(f"{w['id']:<24}{path[:45]:<46}{w['thickness']:>5.0f} {w['grow']:<5} {own[w['id']]}")
        paints = [(wp, comp.owner.get(("wall_paint", wp.id), "")) for wp in v.walls_paint]
        if paints:
            print("\naccent faces: " + ", ".join(f"{wp.wall} {wp.side} {wp.color} [{o}]" for wp, o in paints))
    if a.what in ("all", "openings"):
        print(f"\n{'opening':<24}{'wall':<22}{'kind':<13}{'range':<20} part")
        for o in av.plan.openings:
            if o["id"] in own:
                rng = o.get("x_range") or o.get("y_range") or f"seg {o.get('segment')}"
                print(f"{o['id']:<24}{o['wall']:<22}{o['kind']:<13}{rng!s:<20} {own[o['id']]}")
    if a.what in ("all", "rooms"):
        print(f"\n{'room':<20}{'zone':<15}{'m2':>6}  part")
        for rm in av.plan.rooms:
            print(
                f"{rm['id']:<20}{rm.get('zone') or ''!s:<15}{room_polygon(rm).area / 1e6:>6.1f}  {own.get(rm['id'], 'base')}"
            )
    if a.what in ("all", "items"):
        print(f"\n{'item':<22}{'type':<26}{'x':>8}{'y':>8}{'rot':>6}{'w x d':>12}  {'room':<16} part")
        for it in av.items:
            feats = " ".join(f"{f.role}@{_r(f.offset)}" for f in it.spec.features)
            print(
                f"{it.id:<22}{it.lib.key:<26}{_r(it.spec.x):>8}{_r(it.spec.y):>8}{_r(it.spec.rotation):>6}"
                f"{f'{it.w:.0f}x{it.d:.0f}':>12}  {it.room or ''!s:<16} {own.get(it.id, 'base')}"
                + (f"  [{feats}]" if feats else "")
            )


COMMANDS = {
    "show": op_show,
    "move-item": op_move_item,
    "place": op_place,
    "remove-item": op_remove_item,
    "add-appliance": op_add_appliance,
    "move-appliance": op_move_appliance,
    "resize-run": op_resize_run,
    "move-wall": op_move_wall,
    "add-wall": op_add_wall,
    "add-opening": op_add_opening,
    "move-opening": op_move_opening,
    "paint": op_paint,
    "paint-wall": op_paint_wall,
    "fork": op_fork,
    "fork-part": op_fork_part,
}
