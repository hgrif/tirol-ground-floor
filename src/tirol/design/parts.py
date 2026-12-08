"""Mix and match: variants built from parts (docs/pascal_plan.md §2b).

    model/parts/slots.json            the slots, in composition order, each with a zone (or none)
    model/parts/<slot>/<part>.json    one choice for one slot: a `Part` (same change lists as a variant)
    model/variants/<name>.json        a recipe: {"parts": {"shed": "sofa_nook", ...}, "tweaks": {...}}

`compose(recipe)` turns a recipe into the flat `Variant` every exporter already understands: the parts' change lists
are concatenated in slot order, then the recipe's `tweaks`. Rules (errors name both parts):

- ids are owned once: the same id added, modified or removed by two parts is an error;
- a part refers only to base-plan ids, its own ids, or ids of a part it `requires` ("slot:part" or "slot" = any);
- `requires` must be met and `conflicts` must not be;
- a slot with a zone keeps its new walls, rooms and item centres inside that zone; a part in a slot without a zone
  (main floor) may not put item centres inside an `exclusive` zone (wc, hall, shed: same extent in every option).

The design checks always run on the composed plan, so cross-zone problems still show up in `report.md`.
`Composed.owner` maps every id a part (or the tweaks) touches to "slot/part" (or "tweaks") for `tirol op` and the
Pascal export (`metadata.tirol_part`).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel
from shapely.geometry import Point as ShpPoint
from shapely.geometry import Polygon

from tirol.design.model import DELTA_FIELDS, Delta, Part, Variant
from tirol.plan import ROOT, Plan

PARTS_DIR = ROOT / "model/parts"
TWEAKS = "tweaks"
ZONE_TOL = 60.0  # mm: walls / rooms may touch a zone edge (wall thickness, rounding)

# (collection, how ids are found in it) -> what kind of node it is
ADD_KEYS = {"walls_add": "wall", "openings_add": "opening", "rooms_add": "room", "items": "item",
            "walls_paint": "wall_paint"}  # fmt: skip
MOD_KEYS = {"walls_modify": "wall", "openings_modify": "opening", "rooms_modify": "room"}
REMOVE_KEYS = {"walls_remove": "wall", "openings_remove": "opening", "rooms_remove": "room", "items_remove": "item"}


class CompositionError(ValueError):
    pass


class Slot(BaseModel):
    name: str
    description: str = ""
    zone: list[tuple[float, float]] | None = None  # plan polygon (mm); None = main floor (no fixed zone)
    structural: bool = False  # walls/beams/pillars for the structural engineer, separate from the fit-out
    exclusive: bool = False  # main-floor parts may not put items in this zone (its extent is the same in every option)

    def polygon(self) -> Polygon | None:
        return Polygon(self.zone) if self.zone else None


@dataclass
class Composed:
    variant: Variant  # flat: every change list filled, parts = {}, tweaks = None
    recipe: Variant  # as written in model/variants/<name>.json
    owner: dict[tuple[str, str], str] = field(default_factory=dict)  # (kind, id) -> "slot/part" | "tweaks"

    def part_of(self, node_id: str) -> str | None:
        """'slot/part' (or 'tweaks') that adds, modifies or removes `node_id`, of any kind."""
        return next((o for (_, i), o in self.owner.items() if i == node_id), None)


def parts_dir(root: Path | None = None) -> Path:
    return (root or ROOT) / "model/parts"


def load_slots(root: Path | None = None) -> list[Slot]:
    data = json.loads((parts_dir(root) / "slots.json").read_text())
    return [Slot.model_validate(s) for s in data["slots"]]


def part_path(slot: str, part: str, root: Path | None = None) -> Path:
    return parts_dir(root) / slot / f"{part}.json"


def load_part(slot: str, part: str, root: Path | None = None) -> Part:
    p = part_path(slot, part, root)
    if not p.exists():
        avail = ", ".join(list_parts(slot, root)) or "none"
        raise CompositionError(f"part {slot}/{part} not found ({p.relative_to(parts_dir(root).parent.parent)}); "
                               f"{slot} parts: {avail}")  # fmt: skip
    return Part.model_validate_json(p.read_text())


def list_parts(slot: str, root: Path | None = None) -> list[str]:
    d = parts_dir(root) / slot
    return sorted(p.stem for p in d.glob("*.json")) if d.is_dir() else []


def recipes_using(slot: str, part: str, root: Path | None = None) -> list[str]:
    vdir = (root or ROOT) / "model/variants"
    out = []
    for p in sorted(vdir.glob("*.json")):
        if p.name.endswith(".schema.json"):
            continue
        if json.loads(p.read_text()).get("parts", {}).get(slot) == part:
            out.append(p.stem)
    return out


def _ids(delta: Delta, keys: dict[str, str]) -> list[tuple[str, str, str]]:
    """(collection, kind, id) for every entry of the given collections."""
    out = []
    for key, kind in keys.items():
        for entry in getattr(delta, key):
            out.append((key, kind, entry if isinstance(entry, str) else entry.id))
    return out


def _refs(delta: Delta) -> list[tuple[str, str]]:
    """(kind, id) of nodes a delta refers to without creating them."""
    refs = [(kind, i) for _, kind, i in _ids(delta, MOD_KEYS) + _ids(delta, REMOVE_KEYS)]
    refs += [("wall", o.wall) for o in delta.openings_add]
    refs += [("wall", p.wall) for p in delta.walls_paint]
    refs += [("wall", w) for it in delta.items for w in it.encloses]
    return refs


def _base_ids(plan: Plan) -> set[tuple[str, str]]:
    raw = plan.raw
    return (
        {("wall", w["id"]) for w in raw["walls"]}
        | {("opening", o["id"]) for o in raw["openings"]}
        | {("room", r["id"]) for r in raw["rooms"]}
        | {("item", i["id"]) for i in raw.get("items", [])}
    )


def _matches(req: str, chosen: dict[str, str]) -> bool:
    slot, _, part = req.partition(":")
    return slot in chosen and (not part or chosen[slot] == part)


def _zone_problems(label: str, part: Part, slot: Slot, others: list[Slot]) -> list[str]:
    from tirol.design.apply import item_geometry  # local: apply imports this module
    from tirol.design.library import get

    probs = []
    zone = slot.polygon()
    if zone is not None:
        loose = zone.buffer(ZONE_TOL)
        for w in part.walls_add:
            if not all(loose.contains(ShpPoint(p)) for p in w.path):
                probs.append(f"{label}: wall {w.id} leaves the {slot.name} zone")
        for r in [*part.rooms_add, *(m for m in part.rooms_modify if m.polygon)]:
            if not all(loose.contains(ShpPoint(p)) for p in r.polygon):
                probs.append(f"{label}: room {r.id} leaves the {slot.name} zone")
        for it in part.items:
            if not zone.contains(ShpPoint(it.x, it.y)):
                probs.append(f"{label}: item {it.id} ({it.x:.0f}, {it.y:.0f}) is outside the {slot.name} zone")
    else:
        for it in part.items:
            item_geometry(it, get(it.type))  # validates sizes early, with the part named
            for o in others:
                if o.zone and o.exclusive and o.polygon().contains(ShpPoint(it.x, it.y)):
                    probs.append(f"{label}: item {it.id} ({it.x:.0f}, {it.y:.0f}) lies in the {o.name} zone; "
                                 f"put it in a {o.name} part")  # fmt: skip
    return probs


def compose(
    recipe: Variant,
    base: Plan | None = None,
    root: Path | None = None,
    part_loader=None,
) -> Composed:
    """Flatten a recipe. Monolithic variants (no `parts`) pass through with every id owned by the variant itself.
    `part_loader(slot, part) -> Part` overrides reading model/parts/ (used by `tirol op` to validate before writing).
    """
    if not recipe.parts:
        owner = {(kind, i): recipe.name for _, kind, i in _ids(recipe, ADD_KEYS | MOD_KEYS | REMOVE_KEYS)}
        return Composed(recipe, recipe, owner)
    base = base or Plan.load((root or ROOT) / recipe.base)
    loader = part_loader or (lambda s, p: load_part(s, p, root))
    slots = load_slots(root)
    by_name = {s.name: s for s in slots}
    unknown = sorted(set(recipe.parts) - set(by_name))
    if unknown:
        raise CompositionError(f"{recipe.name}: unknown slot(s) {unknown}; slots: {', '.join(by_name)}")

    layers: list[tuple[str, Delta, Slot | None]] = []
    for s in slots:
        if s.name in recipe.parts:
            layers.append((f"{s.name}/{recipe.parts[s.name]}", loader(s.name, recipe.parts[s.name]), s))
    if recipe.tweaks:
        layers.append((TWEAKS, recipe.tweaks, None))

    problems: list[str] = []
    owner: dict[tuple[str, str], str] = {}
    created: dict[str, set[tuple[str, str]]] = {}
    for label, delta, slot in layers:
        mine = set()
        for _, kind, i in _ids(delta, ADD_KEYS | MOD_KEYS | REMOVE_KEYS):
            if (kind, i) in owner and owner[(kind, i)] != label:
                problems.append(f"{kind} {i} is used by both {owner[(kind, i)]} and {label}")
            owner.setdefault((kind, i), label)
            mine.add((kind, i))
        created[label] = {(k, i) for _, k, i in _ids(delta, ADD_KEYS)}
        if isinstance(delta, Part):
            for req in delta.requires:
                if not _matches(req, recipe.parts):
                    problems.append(f"{label} requires {req}, recipe has {recipe.parts.get(req.split(':')[0])}")
            for con in delta.conflicts:
                if _matches(con, recipe.parts):
                    problems.append(f"{label} conflicts with {con}")
            others = [o for o in slots if o is not slot]
            problems += _zone_problems(label, delta, slot, others)

    known_base = _base_ids(base)
    for label, delta, _slot in layers:
        allowed = set(known_base) | created[label]
        if isinstance(delta, Part):
            for req in delta.requires:
                for other, ids in created.items():
                    if _matches(req, {other.split("/")[0]: other.split("/")[-1]}) and other != TWEAKS:
                        allowed |= ids
        else:  # tweaks may refer to anything in the recipe
            allowed |= {k for ids in created.values() for k in ids}
        for kind, i in _refs(delta):
            if (kind, i) in allowed:
                continue
            src = next((lbl for lbl, ids in created.items() if (kind, i) in ids), None)
            if src:
                problems.append(
                    f'{label} refers to {kind} {i} of {src} without `requires: ["{src.replace("/", ":")}"]`'
                )
            else:
                problems.append(f"{label} refers to unknown {kind} {i}")
    if problems:
        raise CompositionError(f"{recipe.name}: cannot compose\n  - " + "\n  - ".join(problems))

    flat = recipe.model_dump(by_alias=True, exclude={"parts", "tweaks", *DELTA_FIELDS})
    for key in DELTA_FIELDS:
        flat[key] = [
            e.model_dump(exclude_unset=True, by_alias=True) if isinstance(e, BaseModel) else e
            for _, d, _ in layers
            for e in getattr(d, key)
        ]
    variant = Variant.model_validate(flat)
    variant._part_owner = owner
    return Composed(variant, recipe, owner)


def mix_recipe(recipe: Variant, choices: dict[str, str], name: str | None = None) -> Variant:
    """A copy of `recipe` with some slots swapped; named `_mix_<variant>_<slot>-<part>…` unless `name` is given."""
    if not recipe.parts:
        raise CompositionError(f"{recipe.name} is not a recipe of parts (no `parts`); mixing needs one")
    parts = dict(recipe.parts) | choices
    auto = "_mix_" + recipe.name + "".join(f"_{s}-{p}" for s, p in sorted(choices.items()))
    return recipe.model_copy(update={"name": name or auto, "parts": parts, "status": "draft",
                                     "title": f"{recipe.title} [mix: {', '.join(f'{s}={p}' for s, p in choices.items())}]"})  # fmt: skip


def dump_json(data, indent: int = 1, width: int = 118) -> str:
    """JSON with short arrays / objects on one line (points, ranges, small items): parts stay a few dozen lines."""

    def fmt(v, level: int) -> str:
        one = json.dumps(v, ensure_ascii=False)
        if not isinstance(v, (list, dict)) or len(one) + indent * level <= width:
            return one
        pad, inner = " " * indent * level, " " * indent * (level + 1)
        if isinstance(v, list):
            return "[\n" + ",\n".join(inner + fmt(x, level + 1) for x in v) + "\n" + pad + "]"
        body = ",\n".join(f"{inner}{json.dumps(k, ensure_ascii=False)}: {fmt(x, level + 1)}" for k, x in v.items())
        return "{\n" + body + "\n" + pad + "}"

    return fmt(data, 0) + "\n"
