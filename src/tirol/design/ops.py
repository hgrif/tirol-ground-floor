"""Edit commands: `tirol op <command> <variant> …` (docs/pascal_plan.md §2; reference: docs/tools/ops.md).

The agent's way in, and the target format for Pascal imports (phase 3). Every command:

1. loads the variant's recipe and its part files into memory (a monolithic variant is its own single file);
2. finds the file that **owns** the node (the part that adds / modifies / removes it; base-plan nodes go to the
   recipe's `tweaks`, or to `--part <slot>`);
3. edits it, then validates by composing + applying the variant *and every other variant that uses a changed part*;
4. writes the JSON (unless `--dry-run`), re-runs the design checks, and prints what changed in the findings;
5. refreshes `derived/<variant>/geometry.json` + `report.md` (so `tirol check-derived` stays green);
   `--render` also redraws the 2D plan PNG + DXF.

A change to a shared part reaches every variant that uses it (the summary lists them). To change one variant only,
`op fork-part <slot> <part> <new> --in <variant>` first.
"""

from __future__ import annotations

import argparse
import copy
import itertools
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from shapely.geometry import LineString
from shapely.geometry import Point as ShpPoint

from tirol.design.apply import apply_variant, load_recipe, variant_path
from tirol.design.library import LIBRARY, get
from tirol.design.model import Part, Variant
from tirol.design.parts import (
    TWEAKS,
    Composed,
    CompositionError,
    compose,
    dump_json,
    load_slots,
    part_path,
    recipes_using,
)
from tirol.paths import is_mix, outputs
from tirol.plan import ROOT, Plan, wall_solid

_DEFAULT_ROOT = ROOT


def _rel(p: Path, root: Path) -> Path:
    try:
        return p.relative_to(root)
    except ValueError:
        return p


def _variant_path(name_or_path: str | Path, root: Path) -> Path:
    p = Path(name_or_path)
    if p.suffix == ".json" and p.exists():
        return p
    if is_mix(p.stem):
        return outputs(p.stem).root / "recipe.json"
    if root != _DEFAULT_ROOT:
        return root / "model/variants" / f"{p.stem}.json"
    return variant_path(name_or_path)


KINDS = {"wall": ("walls_add", "walls_modify", "walls_remove"),
         "opening": ("openings_add", "openings_modify", "openings_remove"),
         "room": ("rooms_add", "rooms_modify", "rooms_remove"),
         "item": ("items", None, "items_remove")}  # fmt: skip
MAX_PUSH = 150  # mm: a module the run layout has to push further than this from its offset does not fit there
CATEGORY_SLOT = {"kitchen": "kitchen", "dining": "dining", "living": "living", "storage": "storage"}


class OpError(ValueError):
    pass


def _r(v: float) -> float:
    """Round to 0.1 mm and drop a trailing .0 (keeps the JSON short and stable)."""
    v = round(float(v), 1)
    return int(v) if v == int(v) else v


# ---------------------------------------------------------------- workspace


@dataclass
class Workspace:
    """A variant plus every file it is made of, held in memory until `save()`."""

    variant: str
    root: Path = field(default_factory=lambda: ROOT)
    recipe_path: Path = field(init=False)
    recipe: dict = field(init=False)
    parts: dict[str, dict] = field(default_factory=dict)  # "slot/part" -> raw part JSON
    dirty: set[str] = field(default_factory=set)  # labels: "slot/part", TWEAKS, or the variant name
    created: dict[str, Path] = field(default_factory=dict)  # new files (fork-part, fork)
    log: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.variant:
            self.recipe_path = self.root
            self.recipe = {}
            return
        self.recipe_path = _variant_path(self.variant, self.root)
        if not self.recipe_path.exists():
            raise OpError(f"variant not found: {self.variant}")
        self.recipe = json.loads(self.recipe_path.read_text())
        for slot, part in self.recipe.get("parts", {}).items():
            self.parts[f"{slot}/{part}"] = json.loads(part_path(slot, part, self.root).read_text())

    def base_plan(self) -> Plan:
        return Plan.load(self.root / self.recipe.get("base", "model/plan.json"))

    @property
    def is_recipe(self) -> bool:
        return bool(self.recipe.get("parts"))

    def doc(self, label: str) -> dict:
        """The change lists of a file: a part, the recipe's tweaks, or a monolithic variant itself."""
        if label in self.parts:
            return self.parts[label]
        if label == TWEAKS:
            return self.recipe.setdefault("tweaks", {})
        if label == self.recipe["name"]:
            return self.recipe
        raise OpError(f"{self.variant} has no part {label!r} (parts: {', '.join(self.parts) or 'none'})")

    def touch(self, label: str) -> None:
        self.dirty.add(label)

    def path_of(self, label: str) -> Path:
        if label in self.parts:
            slot, part = label.split("/")
            return part_path(slot, part, self.root)
        return self.recipe_path

    def recipe_model(self) -> Variant:
        return Variant.model_validate(self.recipe)

    def loader(self, slot: str, part: str) -> Part:
        label = f"{slot}/{part}"
        if label in self.parts:
            return Part.model_validate(self.parts[label])
        return Part.model_validate_json(part_path(slot, part, self.root).read_text())

    def compose(self, recipe: Variant | None = None) -> Composed:
        return compose(recipe or self.recipe_model(), root=self.root, part_loader=self.loader)

    def owner(self, kind: str, node_id: str) -> str | None:
        """Label of the file that adds / modifies / removes this node, None for an untouched base node."""
        return self.compose().owner.get((kind, node_id))

    def default_label(self, part_slot: str | None = None) -> str:
        """Where a change to a base node goes: `--part <slot>` of the recipe, else the tweaks (or the variant)."""
        if not self.is_recipe:
            return self.recipe["name"]
        if part_slot:
            parts = self.recipe["parts"]
            if part_slot == TWEAKS:
                return TWEAKS
            if part_slot not in parts:
                raise OpError(f"--part {part_slot}: {self.variant} has no {part_slot} slot ({', '.join(parts)})")
            return f"{part_slot}/{parts[part_slot]}"
        return TWEAKS

    def label_for_point(self, x: float, y: float, category: str | None = None, part_slot: str | None = None) -> str:
        """A new node's file: --part, else the slot whose zone holds the point, else by item category, else tweaks."""
        if part_slot or not self.is_recipe:
            return self.default_label(part_slot)
        parts = self.recipe["parts"]
        for s in load_slots(self.root):
            if s.zone and s.name in parts and s.polygon().contains(ShpPoint(x, y)):
                if s.structural and category:  # items go to the fit-out slot of the same zone
                    continue
                return f"{s.name}/{parts[s.name]}"
        slot = CATEGORY_SLOT.get(category or "")
        if slot in parts:
            return f"{slot}/{parts[slot]}"
        if not category and "layout" in parts:
            return f"layout/{parts['layout']}"
        return TWEAKS

    def find(self, kind: str, node_id: str) -> tuple[str, dict, str] | None:
        """(label, entry, collection) of the entry that adds or modifies `node_id`, or None."""
        add, mod, _ = KINDS[kind]
        labels = list(self.parts) + ([TWEAKS] if self.is_recipe else [self.recipe["name"]])
        for coll in (add, mod):
            if coll is None:
                continue
            for label in labels:
                doc = self.recipe.get("tweaks") or {} if label == TWEAKS else self.doc(label)
                for e in doc.get(coll, []):
                    if e["id"] == node_id:
                        return label, e, coll
        return None

    def using(self) -> dict[str, list[str]]:
        """Changed part -> variants that use it (other than this one)."""
        out = {}
        for label in self.dirty:
            if label in self.parts:
                slot, part = label.split("/")
                out[label] = [v for v in recipes_using(slot, part, self.root) if v != self.variant]
        return out

    def save(self) -> list[Path]:
        written = []
        for label in sorted(self.dirty):
            p = self.path_of(label)
            data = self.recipe if p == self.recipe_path else self.parts[label]
            if p == self.recipe_path and "tweaks" in data and not any(data["tweaks"].values()):
                del data["tweaks"]
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(dump_json(data))
            written.append(p)
        return written


# ---------------------------------------------------------------- helpers


def _pair(s: str) -> tuple[float, float]:
    a, b = (float(v) for v in s.replace(" ", "").split(","))
    return a, b


def _path(s: str) -> list[list[float]]:
    return [[_r(v) for v in _pair(p)] for p in s.split()]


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


def _width(e: dict) -> float:
    return e.get("w") or get(e["type"]).w


def _module_w(role: str, f: dict) -> float:
    from tirol.design.kitchen import APPLIANCES

    return f.get("w") or (APPLIANCES[role].w if role in APPLIANCES else 600)


def _check_features(e: dict) -> None:
    w = _width(e)
    for f in e.get("features", []):
        half = _module_w(f["role"], f) / 2
        if f["offset"] - half < -1 or f["offset"] + half > w + 1:
            raise OpError(f"{e['id']}: {f['role']} at offset {f['offset']} (module {2 * half:.0f}) does not fit in "
                          f"the {w:.0f} run")  # fmt: skip
    # the shared kitchen model (kitchen.layout_modules) pushes a module aside when it collides with its neighbour and
    # stacks modules at the same offset (oven + compact oven, hob over oven); refuse only real displacements
    from tirol.design.kitchen import kitchen_tier, layout_modules, roles_for

    tier = kitchen_tier(e["type"])
    if not tier:
        return
    table = roles_for(tier)
    groups: dict[float, list[dict]] = {}
    for f in sorted(e.get("features", []), key=lambda f: f["offset"]):
        if f["role"] in table:
            groups.setdefault(f["offset"], []).append(f)
    sorted_groups = sorted(groups.items())
    feats = [(f["role"], f["offset"], f.get("w")) for f in e.get("features", [])]
    role_mods = [mod for mod in layout_modules(w, feats, tier) if mod["roles"]]
    if len(role_mods) < len(sorted_groups):
        off, grp = sorted_groups[len(role_mods)]
        roles_str = " + ".join(f["role"] for f in grp)
        raise OpError(f"{e['id']}: no room for the {roles_str} module at offset {off}; its neighbours are in the way")
    for (off, grp), mod in zip(sorted_groups, role_mods, strict=True):
        ovens = [_module_w(f["role"], f) for f in grp if f["role"] in ("oven", "oven_compact")]
        want = max(ovens or [_module_w(f["role"], f) for f in grp])
        moved = abs(mod["x0"] + mod["w"] / 2 - off)
        if moved > MAX_PUSH or mod["w"] < want - 1:
            raise OpError(f"{e['id']}: no room for the {' + '.join(mod['roles'])} module at offset "
                          f"{off}: the run layout puts it at {mod['x0'] + mod['w'] / 2:.0f} "
                          f"({mod['w']:.0f} wide); its neighbours are in the way")  # fmt: skip


# ---------------------------------------------------------------- commands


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
    ws.log.append(f"{a.id}: ({_r(before[0])}, {_r(before[1])}) rot {_r(before[2])} -> ({e['x']}, {e['y']}) "
                  f"rot {_r(e.get('rotation', 0))}{height} in {label}")  # fmt: skip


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
    ws.log.append(f"placed {item_id} ({a.type} {_width(entry):.0f} x {entry.get('d') or lib.d:.0f}) at "
                  f"({entry['x']}, {entry['y']}) rot {entry['rotation']} in {label}")  # fmt: skip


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
    plan = Plan.load(ws.root / ws.recipe.get("base", "model/plan.json"))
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


def _face_lines(w: dict) -> list[tuple[tuple[float, float], tuple[float, float], float]]:
    """Both faces of every segment of a wall: (start point, unit direction, segment length)."""
    out = []
    pts = w["path"]
    for (x1, y1), (x2, y2) in itertools.pairwise(pts):
        L = math.hypot(x2 - x1, y2 - y1)
        if L <= 1e-6:
            continue
        ux, uy = (x2 - x1) / L, (y2 - y1) / L
        nx, ny = (-uy, ux) if w["grow"] == "left" else (uy, -ux)
        t = w["thickness"]
        out += [((x1, y1), (ux, uy), L), ((x1 + nx * t, y1 + ny * t), (ux, uy), L)]
    return out


def _slide(p, d, along, walls: list[dict], tol: float = 5.0) -> tuple[list[float], str | None]:
    """Move point `p` by `d`; if it sits on the face of a wall that crosses the moved wall (e.g. the slanted wall),
    keep it on that face: the intersection of the moved wall's line with that face. Returns (point, wall id)."""
    tx, ty = p[0] + d[0], p[1] + d[1]
    best = None
    for w in walls:
        for (fx, fy), (ux, uy), seg_len in _face_lines(w):
            cross = along[0] * uy - along[1] * ux
            if abs(cross) < 0.1:  # parallel to the moved wall: not a crossing wall
                continue
            dist = abs((p[0] - fx) * uy - (p[1] - fy) * ux)  # distance to the face line
            proj = (p[0] - fx) * ux + (p[1] - fy) * uy
            seg_ok = -tol <= proj <= seg_len + tol
            if dist < tol and seg_ok and (best is None or dist < best[0]):
                # line through (tx, ty) along `along` ∩ face line
                s_ = ((fx - tx) * uy - (fy - ty) * ux) / cross
                best = (dist, [tx + along[0] * s_, ty + along[1] * s_], w["id"])
    if best is None:
        return [_r(tx), _r(ty)], None
    return [_r(best[1][0]), _r(best[1][1])], best[2]


def _near_wall_end(p, w: dict, tol: float = 5) -> bool:
    return any(math.hypot(p[0] - q[0], p[1] - q[1]) <= tol + w["thickness"] for q in (w["path"][0], w["path"][-1]))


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
    joins = [w["id"] for w in av.plan.walls if w["id"] != a.id
             and any(solid.contains(ShpPoint(p)) for p in (w["path"][0], w["path"][-1]))]  # fmt: skip
    if joins:
        ws.log.append(f"  check the joints: wall ends of {', '.join(joins)} touched the old position "
                      "(not moved; `op move-wall` / `op add-wall` them if needed)")  # fmt: skip


def op_add_wall(ws: Workspace, a) -> None:
    path = _path(a.path)
    if len(path) < 2:
        raise OpError("--path needs at least two points: 'x1,y1 x2,y2'")
    wall = {"id": a.id, "name": a.name or "", "path": path, "thickness": _r(a.thickness), "grow": a.grow,
            "height": _r(a.height), "type": a.type, "load_bearing": False, "confidence": "design",
            "source": "variant: tirol op add-wall"}  # fmt: skip
    mid = path[len(path) // 2 - 1] if len(path) > 2 else [(path[0][0] + path[1][0]) / 2, (path[0][1] + path[1][1]) / 2]
    label = ws.label_for_point(*mid, part_slot=a.part)
    ws.doc(label).setdefault("walls_add", []).append(wall)
    ws.touch(label)
    ws.log.append(f"added wall {a.id} {path} ({a.thickness:.0f} thick, grows {a.grow}) in {label}")


def _range_args(a) -> dict:
    out = {}
    if a.x_range:
        out["x_range"] = [_r(v) for v in _pair(a.x_range)]
    if a.y_range:
        out["y_range"] = [_r(v) for v in _pair(a.y_range)]
    return out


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
        ws.style_edits = [(p, data)]  # type: ignore[attr-defined]
        ws.log.append(f"style {a.style}: {a.target} {old} -> {a.color} (every variant rendered in this style)")
        return
    label, e = _item_entry(ws, a.target, a.part)
    old = e.get("color")
    e["color"] = a.color
    ws.touch(label)
    ws.log.append(f"{a.target}: colour {old or '(style default)'} -> {a.color} in {label}")


def wall_side_towards(wall: dict, room: dict) -> str:
    """ "left" / "right": the face of ``wall`` that looks into ``room`` (a probe 100 mm off each face's middle)."""
    from shapely.geometry import Polygon

    from tirol.plan import wall_face

    poly = Polygon(room["polygon"])
    best = None
    for side in ("left", "right"):
        face = wall_face(wall, side)
        hits = 0
        for (x1, y1), (x2, y2) in itertools.pairwise(face):
            L = math.hypot(x2 - x1, y2 - y1) or 1.0
            ux, uy = (x2 - x1) / L, (y2 - y1) / L
            nx, ny = (-uy, ux) if side == "left" else (uy, -ux)
            hits += poly.contains(ShpPoint((x1 + x2) / 2 + nx * 100, (y1 + y2) / 2 + ny * 100))
        if hits and (best is None or hits > best[0]):
            best = (hits, side)
    if best is None:
        raise OpError(f"wall {wall['id']} has no face towards room {room['id']}")
    return best[1]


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
    data = copy.deepcopy(ws.recipe) | {"name": a.new, "status": "draft",
                                        "title": a.title or f"{ws.recipe['title']} (fork of {ws.variant})"}  # fmt: skip
    ws.created[a.new] = dest
    ws.fork_data = data  # type: ignore[attr-defined]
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


# ---------------------------------------------------------------- show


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
        from tirol.plan import room_polygon

        for rm in av.plan.rooms:
            print(
                f"{rm['id']:<20}{rm.get('zone') or ''!s:<15}{room_polygon(rm).area / 1e6:>6.1f}  {own.get(rm['id'], 'base')}"
            )
    if a.what in ("all", "items"):
        print(f"\n{'item':<22}{'type':<26}{'x':>8}{'y':>8}{'rot':>6}{'w x d':>12}  {'room':<16} part")
        for it in av.items:
            feats = " ".join(f"{f.role}@{_r(f.offset)}" for f in it.spec.features)
            print(f"{it.id:<22}{it.lib.key:<26}{_r(it.spec.x):>8}{_r(it.spec.y):>8}{_r(it.spec.rotation):>6}"
                  f"{f'{it.w:.0f}x{it.d:.0f}':>12}  {it.room or ''!s:<16} {own.get(it.id, 'base')}"
                  + (f"  [{feats}]" if feats else ""))  # fmt: skip


# ---------------------------------------------------------------- run


def _findings(variant: Variant, root: Path | None = None):
    from tirol.design.checks import check_variant

    base = Plan.load((root or ROOT) / variant.base)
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


COMMANDS = {
    "show": op_show, "move-item": op_move_item, "place": op_place, "remove-item": op_remove_item,
    "add-appliance": op_add_appliance, "move-appliance": op_move_appliance, "resize-run": op_resize_run,
    "move-wall": op_move_wall, "add-wall": op_add_wall, "add-opening": op_add_opening,
    "move-opening": op_move_opening, "paint": op_paint, "paint-wall": op_paint_wall, "fork": op_fork, "fork-part": op_fork_part,
}  # fmt: skip


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tirol op", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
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
    c.add_argument("role", choices=["sink", "hob", "fridge", "freezer", "oven", "oven_compact", "dishwasher", "tap"])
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
    c.add_argument("--grow", choices=["left", "right"], required=True)
    c.add_argument("--thickness", type=float, default=70)
    c.add_argument("--height", type=float, default=2450)
    c.add_argument("--type", default="partition")
    c.add_argument("--name")
    c = cmd("add-opening", "add a door/window/opening to a wall")
    c.add_argument("--id", required=True)
    c.add_argument("--wall", required=True)
    c.add_argument("--kind", choices=["door", "door_pair", "sliding_door", "window", "opening"], required=True)
    c.add_argument("--x-range")
    c.add_argument("--y-range")
    c.add_argument("--segment", type=int)
    c.add_argument("--height", type=float, default=2300)
    c.add_argument("--sill", type=float, default=0)
    c.add_argument("--leaf", choices=["closed", "glass", "cabinet", "fluted_oak"])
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
    c.add_argument("--side", choices=["left", "right"], help="face left / right of the wall's path direction")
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
    ws = Workspace(a.variant or "", root=root or ROOT)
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
            ws.fork_data and ws.created[a.new].write_text(dump_json(ws.fork_data))  # type: ignore[attr-defined]
            print(f"next: uv run tirol render-variant {a.new}")
        return 0
    if getattr(ws, "style_edits", None):
        if not a.dry_run:
            for p, data in ws.style_edits:  # type: ignore[attr-defined]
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
            print(f"note: {label} is shared — this change also reaches {', '.join(others)} "
                  f"(`tirol op fork-part {label.replace('/', ' ')} <new> --in {ws.variant}` to keep it local)")  # fmt: skip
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
    r = root or ROOT
    recipe = load_recipe(_variant_path(name, r))
    return _findings(compose(recipe, root=r).variant, r)


def _refresh(name: str, av, report, render: bool, root: Path | None = None) -> None:
    from tirol.design.apply import export_variant_geometry

    out = outputs(name)
    out.report.parent.mkdir(parents=True, exist_ok=True)
    out.report.write_text(report.to_text() + "\n")
    if not is_mix(name):
        export_variant_geometry(av)
    if render:
        from tirol.cad.dxf import export_variant_dxf
        from tirol.design.render_plan import render_variant_plan

        export_variant_dxf(av)
        print(f"render: {_rel(render_variant_plan(av, report), root or ROOT)}")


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


__all__ = ["COMMANDS", "OpError", "Workspace", "main", "prepare", "run"]
