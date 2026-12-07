"""Finishes painted in the local Pascal editor -> `tirol op paint` commands (docs/pascal_plan.md §4).

`paint_ops(pushed, edited, variant)` compares the paint of two scene graphs (the one we exported / pushed, and the
editor's graph from `tirol pascal <v> --pull`), node by node (matched on `metadata.tirol_id`), and only on paint
fields: `slots.<role>` (walls `a` / `b`, slabs and ceilings `surface`, cabinets `front` / `countertop` / ...,
doors and windows `frame` / `casing-a` / ..., items: their model's surface names), a zone's `floor.finish`
(`set_zone_intent`) and the legacy whole-node `material` / `materialPreset`. Geometry is phase 3 (`pascal_pull`).

A slot value is a plain `#rrggbb`, a library material `library:<id>` (colour = its preview colour, from
`pascal_materials.json`, extracted from the pinned editor) or a scene material `scene:<id>` (the graph's
`materials[<id>].material.properties.color`; an exact-hex paint is stored this way).

Where a paint goes (what Blender's styled renders read):

| Pascal surface | target |
|---|---|
| every interior wall face, one colour | style material `walls` (`paint <v> walls <hex> --style <s>`) |
| every floor slab Blender floors with `floor` (not the storage / technical / utility rooms), one colour | style `floor` |
| every ceiling, one colour | style `ceiling` |
| every door / window frame, casing, sill, door leaf, one colour | style `window_frames` |
| the stair (treads / body), one colour | style `stair` (one stair, one material) |
| all module fronts of one cabinet run / island / box cabinet, one colour | that item's `color` (`--part <slot>`) |
| an item's surfaces, one colour | that item's `color` (`--part <slot>`) |

Anything else is a note, never a silent drop: one wall face or one room only (the variant format has no per-wall or
per-room finish: Blender paints every wall with `walls` and every floor with `floor`), exterior faces (no facade
material), a single cabinet module's front, worktops / carcass / plinth, generated dining chairs, two colours on
one item, textured library materials (mapped to their preview colour, flagged), unknown values, unpainted resets.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from functools import cache
from pathlib import Path

LIBRARY_FILE = Path(__file__).with_name("pascal_materials.json")  # scripts/pascal_material_library.py
TERRACE_ZONES = ("storage", "technical", "utility")  # scripts/blender/build_model.py: these rooms get `terrace`
JOINERY_SLOTS = ("frame", "panel", "sill", "casing-a", "casing-b")  # pascal.opening_finish: window_frames colour
WALL_FACES = {"a": "frontSide", "b": "backSide"}
ITEM_TYPES = ("item", "cabinet", "cabinet-module")


@cache
def library() -> dict[str, dict]:
    """Pascal's material library (id -> label, category, preview colour), Pascal core 1.1.6."""
    return json.loads(LIBRARY_FILE.read_text(encoding="utf-8"))


def _hex(v: str) -> str | None:
    h = v.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        int(h, 16)
    except ValueError:
        return None
    return f"#{h.upper()}" if len(h) == 6 else None


def resolve(value, graph: dict) -> tuple[str | None, str | None]:
    """A slot value -> (#RRGGBB or None, remark or None)."""
    if value is None:
        return None, None
    if isinstance(value, dict):  # an inline material (legacy `material` field)
        c = (value.get("properties") or {}).get("color")
        return (_hex(c), "inline material: colour only") if isinstance(c, str) else (None, "inline material, no colour")
    if not isinstance(value, str):
        return None, f"unknown material {value!r}"
    if value.startswith("#"):
        h = _hex(value)
        return h, None if h else f"not a colour: {value!r}"
    if value.startswith("library:"):
        key = value.split(":", 1)[1]
        lib = library().get(key)
        if not lib:
            return None, f"library material {key!r} is not in pascal_materials.json"
        textured = lib["category"] != "colors"
        return _hex(lib["color"]), (f"{key} ({lib['label']}, {lib['category']}): textured, mapped to its preview colour"
                                    if textured else None)  # fmt: skip
    if value.startswith("scene:"):
        key = value.split(":", 1)[1]
        mat = ((graph.get("materials") or {}).get(key) or {}).get("material") or {}
        c = (mat.get("properties") or {}).get("color")
        if not isinstance(c, str):
            return None, f"scene material {key!r} has no colour"
        return _hex(c), (f"scene material {key!r} has texture maps: mapped to its colour" if mat.get("maps") else None)
    return None, f"unknown material {value!r}"


@dataclass
class Paint:
    """One painted surface: a node's slot whose value differs between pushed and edited."""

    node: dict  # the pushed node
    slot: str
    before: object
    after: object
    hex: str | None
    remark: str | None

    @property
    def meta(self) -> dict:
        return self.node.get("metadata") or {}

    @property
    def tid(self) -> str:
        return self.meta["tirol_id"]

    @property
    def label(self) -> str:
        seg = self.meta.get("segment")
        return f"{self.tid}{f'#{seg}' if seg is not None else ''}"


def _nodes(graph: dict) -> dict[str, dict]:
    nodes = graph.get("nodes") or {}
    return nodes if isinstance(nodes, dict) else {n["id"]: n for n in nodes}


def _paint_fields(node: dict) -> dict[str, object]:
    out = {k: v for k, v in (node.get("slots") or {}).items()}
    if node.get("type") == "zone":
        out["floor"] = (node.get("floor") or {}).get("finish")
    for k in ("material", "materialPreset"):
        if k in node:
            out[f"*{k}"] = node[k]
    return out


def changes(pushed: dict, edited: dict) -> list[Paint]:
    """Every paint field that differs, on nodes present in both graphs with the same `tirol_id`."""
    pn, en = _nodes(pushed), _nodes(edited)
    out: list[Paint] = []
    for nid, p in pn.items():
        e = en.get(nid)
        tid = (p.get("metadata") or {}).get("tirol_id")
        if e is None or not tid or (e.get("metadata") or {}).get("tirol_id") != tid:
            continue
        before, after = _paint_fields(p), _paint_fields(e)
        for slot in sorted(set(before) | set(after)):
            b, a = before.get(slot), after.get(slot)
            if a == b:
                continue
            hb, _ = resolve(b, pushed)
            ha, remark = resolve(a, edited)
            if ha is not None and ha == hb:  # same colour, other spelling (case, #rgb)
                continue
            out.append(Paint(p, slot, b, a, ha, remark))
    return out


def _zone_floors_to_slabs(paints: list[Paint], pushed: dict) -> list[Paint]:
    """A zone's floor finish (set_zone_intent) counts as paint on its room's slabs, unless a slab was painted itself."""
    slabs = [n for n in _nodes(pushed).values() if n.get("type") == "slab"]
    own = {id(p.node) for p in paints if p.node.get("type") == "slab" and p.slot == "surface"}
    out = []
    for p in paints:
        if p.node.get("type") == "zone" and p.slot == "floor":
            for s in slabs:
                if p.node["id"] in (s.get("zoneIds") or []) and id(s) not in own:
                    out.append(Paint(s, "surface", (s.get("slots") or {}).get("surface"), p.after, p.hex, p.remark))
            continue
        out.append(p)
    return out


def _style_class(node: dict, slot: str) -> str | None:
    """The style material a (node, slot) surface belongs to, or None (not a style surface)."""
    t, meta = node.get("type"), node.get("metadata") or {}
    if t == "wall" and slot in WALL_FACES:
        return "walls" if node.get(WALL_FACES[slot]) == "interior" else None
    if t == "slab" and slot == "surface":
        return None if meta.get("zone") in TERRACE_ZONES else "floor"
    if t == "ceiling" and slot == "surface":
        return "ceiling"
    if t in ("door", "window") and slot in JOINERY_SLOTS:
        return "window_frames"
    if t in ("stair", "stair-segment") and slot in ("treads", "body"):
        return "stair"
    return None


def _population(pushed: dict, cls: str) -> list[tuple[str, str]]:
    """Every (node id, slot) of the pushed scene that Blender draws with style material `cls`."""
    out = []
    for n in _nodes(pushed).values():
        if not (n.get("metadata") or {}).get("tirol_id"):
            continue
        t = n.get("type")
        if t == "wall":
            slots = list(WALL_FACES)
        elif t in ("slab", "ceiling"):
            slots = ["surface"]
        elif t in ("door", "window"):
            slots = [k for k in (n.get("slots") or {}) if k in JOINERY_SLOTS]  # frameless passages have none
        else:
            continue  # the stair: one node, painting any part of it is the whole stair (see paint_ops)
        out += [(n["id"], s) for s in slots if _style_class(n, s) == cls]
    return out


def _where(ps: list[Paint], limit: int = 8) -> str:
    names = sorted({f"{p.label} {p.slot}" if p.node.get("type") == "wall" else p.label for p in ps})
    more = f" (+{len(names) - limit} more)" if len(names) > limit else ""
    return ", ".join(names[:limit]) + more


def _describe(p: Paint) -> str:
    return p.hex or f"{p.after!r}"


def _style_name(pushed: dict) -> str:
    from tirol.pascal import DEFAULT_STYLE

    for n in _nodes(pushed).values():
        if n.get("type") == "site":
            export = (n.get("metadata") or {}).get("tirol_export") or {}
            return (export.get("style") or {}).get("name") or DEFAULT_STYLE
    return DEFAULT_STYLE


def _style_colour(style: str, material: str) -> str | None:
    try:
        from tirol.style.model import load_style

        m = load_style(style).materials.get(material)
    except (FileNotFoundError, ValueError):
        return None
    return m.color.upper() if m else None


def _part_args(meta: dict) -> list[str]:
    """`--part <slot>` for a node a recipe part owns (`tirol_part` = "slot/part"); base items go to the tweaks."""
    part = meta.get("tirol_part")
    return ["--part", part.split("/", 1)[0]] if part and "/" in part else []


def paint_ops(pushed: dict, edited: dict, variant: str) -> tuple[list[list[str]], list[str]]:
    """`tirol op` argv lists for the finishes painted in Pascal (`edited` vs `pushed`), plus notes for paint that has
    no place in the variant / style format (reported, not applied). See the module docstring for the mapping."""
    paints = _zone_floors_to_slabs(changes(pushed, edited), pushed)
    style = _style_name(pushed)
    ops: list[list[str]] = []
    notes: list[str] = []
    for r in sorted({p.remark for p in paints if p.remark}):
        notes.append(f"material: {r}")
    unset = [p for p in paints if p.after is None]
    if unset:
        notes.append(f"paint removed (back to the editor's default) on {_where(unset)}: not applied")
    paints = [p for p in paints if p.after is not None]
    bad = [p for p in paints if p.hex is None]
    if bad:
        what = ", ".join(sorted({f"{p.label} {p.slot}={p.after!r}" for p in bad}))
        notes.append(f"no colour for {what}: not applied")
    paints = [p for p in paints if p.hex is not None]

    # 1. style materials: a change that covers every surface of that material, in one colour
    by_class: dict[str, list[Paint]] = defaultdict(list)
    rest: list[Paint] = []
    for p in paints:
        cls = _style_class(p.node, p.slot)
        (by_class[cls] if cls else rest).append(p)
    for cls, ps in sorted(by_class.items()):
        colours = sorted({p.hex for p in ps})
        painted = {(p.node["id"], p.slot): p.hex for p in ps}
        everywhere = cls == "stair" or all(painted.get(k) == colours[0] for k in _population(pushed, cls))
        if len(colours) == 1 and everywhere:
            if colours[0] != _style_colour(style, cls):
                ops.append(["paint", variant, cls, colours[0], "--style", style])
            continue
        for c in colours:
            some = [p for p in ps if p.hex == c]
            notes.append(
                f"{cls}: {c} on {_where(some)} only ({len(some)} of {len(_population(pushed, cls)) or len(ps)} "
                f"surfaces): the variant format has no per-wall / per-room finish (Blender draws every one with "
                f"style `{cls}`); paint all of them one colour to change `{cls}` in style {style}. Not applied"
            )

    # 2. items: one colour per item (cabinet runs: every module front)
    items: dict[str, list[Paint]] = defaultdict(list)
    for p in rest:
        t = p.node.get("type")
        if t in ITEM_TYPES and p.meta.get("table"):
            notes.append(f"{p.label}: a generated dining chair ({p.slot} {_describe(p)}); chairs follow style "
                         f"`dining_chairs` / `accent_primary`. Not applied")  # fmt: skip
        elif t in ITEM_TYPES:
            items[p.tid].append(p)
        elif t == "wall" and p.slot in WALL_FACES:
            notes.append(f"{p.label} face {p.slot} (exterior) {p.hex}: no facade material in the style "
                         f"(Blender's walls are one material). Not applied")  # fmt: skip
        elif t == "slab" and p.slot == "surface":
            notes.append(f"{p.label} floor {p.hex}: a {p.meta.get('zone')} room, drawn with Blender's fixed "
                         f"`terrace` floor (not a style material). Not applied")  # fmt: skip
        else:
            notes.append(f"{p.label} ({p.node.get('type')}) {p.slot} {_describe(p)}: no target in the variant / "
                         f"style format. Not applied")  # fmt: skip
    pushed_nodes = _nodes(pushed).values()
    for tid, ps in sorted(items.items()):
        meta = ps[0].meta
        cab = any(p.node.get("type") != "item" for p in ps)
        if cab:
            fronts = [p for p in ps if p.slot == "front"]
            others = [p for p in ps if p.slot != "front"]
            for p in others:
                notes.append(f"{tid} {p.slot} {_describe(p)}: cabinets take one item colour (the fronts); "
                             f"worktop / carcass / plinth stay style materials. Not applied")  # fmt: skip
            modules = [n["id"] for n in pushed_nodes
                       if n.get("type") == "cabinet-module" and (n.get("metadata") or {}).get("tirol_id") == tid]  # fmt: skip
            on = {p.node["id"]: p.hex for p in fronts if p.node.get("type") == "cabinet-module"}
            colours = sorted(set(on.values()))
            if not fronts:
                continue
            if not on:
                notes.append(f"{tid}: only the run's end / back panels painted {fronts[0].hex}; the fronts are "
                             f"per module: paint every module's front to change its colour. Not applied")  # fmt: skip
            elif len(colours) == 1 and all(m in on for m in modules):
                ops.append(["paint", variant, tid, colours[0], *_part_args(meta)])
                panels = sorted({p.hex for p in fronts if p.node.get("type") == "cabinet"} - {colours[0]})
                if panels:
                    notes.append(f"{tid}: end / back panels painted {', '.join(panels)}, fronts {colours[0]}: "
                                 f"the item takes the front colour")  # fmt: skip
            else:
                notes.append(f"{tid}: module fronts painted {', '.join(colours)} on {len(on)} of {len(modules)} "
                             f"modules: an item has one front colour; paint every module the same. Not applied")  # fmt: skip
            continue
        colours = sorted({p.hex for p in ps})
        if len(colours) == 1:
            ops.append(["paint", variant, tid, colours[0], *_part_args(meta)])
        else:
            slots = ", ".join(f"{p.slot} {p.hex}" for p in ps)
            notes.append(f"{tid}: {len(colours)} colours ({slots}): an item has one colour. Not applied")
    return ops, list(dict.fromkeys(notes))  # a run split in parts repeats the same note


# ---------------------------------------------------------------- CLI: tirol pascal <v> --pull --paint [--apply]


def baseline(name: str) -> dict:
    """The graph we pushed: `pushed.json`'s `graph` if it keeps one, else the exported `scene.json` (what `--open`
    sends; only the paint fields are compared, so a geometry change since the push does not matter)."""
    from tirol.paths import outputs

    out = outputs(name)
    if out.pascal_push_state.exists():
        state = json.loads(out.pascal_push_state.read_text())
        if isinstance(state.get("graph"), dict):
            return state["graph"]
    if not out.pascal_scene.exists():
        raise FileNotFoundError(f"no {out.pascal_scene}: run `tirol pascal {name} --open` first")
    return json.loads(out.pascal_scene.read_text(encoding="utf-8"))


def run(name: str, apply: bool = False, edited_path: Path | None = None) -> int:
    """Print the paint ops for `name` (dry run), or apply them through `tirol op` with `apply`."""
    from tirol.design.ops import main as op_main
    from tirol.paths import outputs

    path = edited_path or outputs(name).pascal_edited_dir / "latest.json"
    if not path.exists():
        raise FileNotFoundError(f"no {path}: run `tirol pascal {name} --pull` first")
    ops, notes = paint_ops(baseline(name), json.loads(path.read_text(encoding="utf-8")), name)
    print(f"paint: {len(ops)} op(s), {len(notes)} note(s) for {name}")
    for o in ops:
        print("  uv run tirol op " + " ".join(o))
    for n in notes:
        print(f"  note: {n}")
    if not apply:
        if ops:
            print("dry run: add --apply to write them")
        return 0
    rc = 0
    for o in ops:
        print(f"$ tirol op {' '.join(o)}")
        rc = max(rc, op_main("op", o))
    return rc


__all__ = ["baseline", "changes", "library", "paint_ops", "resolve", "run"]
