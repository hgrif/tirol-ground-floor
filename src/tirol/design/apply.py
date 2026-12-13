"""Apply a variant to the base plan: produce a new `Plan` plus placed items and a change log.

    av = apply_variant(load_variant("optie_1"))
    av.plan            # Plan with walls/openings/rooms changed (same dict shape as plan.json)
    av.items           # PlacedItem: library spec + shapely footprint + clearance zones
    av.removed_walls   # base wall dicts that were removed (for highlighting)

The base plan.json is never modified.
"""

from __future__ import annotations

import copy
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from shapely import affinity
from shapely.geometry import Point as ShpPoint
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from tirol.design.kitchen import expand as expand_kitchen
from tirol.design.library import LibraryItem, get
from tirol.design.model import ItemSpec, Variant
from tirol.design.shapes import organic_outline
from tirol.paths import is_mix, is_reserved, outputs
from tirol.plan import ROOT, Plan, room_polygon, wall_solid

VARIANTS_DIR = ROOT / "model/variants"
SIDES = ("front", "back", "left", "right")
DRAIN_ROLES = ("sink", "dishwasher", "tap")


@dataclass
class PlacedItem:
    spec: ItemSpec
    lib: LibraryItem
    w: float
    d: float
    h: float
    footprint: Polygon
    clearances: dict[str, Polygon]  # side -> free-floor zone
    room: str | None

    @property
    def id(self) -> str:
        return self.spec.id

    @property
    def z0(self) -> float:
        return self.lib.z0 if self.spec.z0 is None else self.spec.z0

    def local_to_world(self, lx: float, ly: float) -> tuple[float, float]:
        """Item-frame point (origin = centre, front at -y) to plan coordinates."""
        a = math.radians(self.spec.rotation)
        return (
            self.spec.x + lx * math.cos(a) - ly * math.sin(a),
            self.spec.y + lx * math.sin(a) + ly * math.cos(a),
        )

    def feature_points(self) -> dict[str, tuple[float, float]]:
        """World position of each role (sink/hob/fridge/...): features of a run, or the item itself."""
        pts = {f.role: self.local_to_world(f.offset - self.w / 2, -f.depth) for f in self.spec.features}
        if self.lib.role and self.lib.role not in pts:
            pts[self.lib.role] = (self.spec.x, self.spec.y)
        return pts

    @property
    def has_drain(self) -> bool:
        """Needs a drain: a drain fixture, or a counter run/island with a sink, dishwasher or tap feature."""
        if self.lib.counter and self.lib.role is None:
            return any(f.role in DRAIN_ROLES for f in self.spec.features)
        return self.lib.drain

    def front_direction(self) -> tuple[float, float]:
        a = math.radians(self.spec.rotation)
        return (math.sin(a), -math.cos(a))


@dataclass
class AppliedVariant:
    variant: Variant
    base: Plan
    plan: Plan
    items: list[PlacedItem]
    removed_walls: list[dict] = field(default_factory=list)
    added_walls: list[dict] = field(default_factory=list)
    modified_walls: list[dict] = field(default_factory=list)
    removed_openings: list[dict] = field(default_factory=list)
    added_openings: list[dict] = field(default_factory=list)
    modified_openings: list[dict] = field(default_factory=list)
    removed_rooms: list[dict] = field(default_factory=list)
    added_rooms: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.variant.name


def variant_path(name_or_path: str | Path) -> Path:
    p = Path(name_or_path)
    if p.suffix == ".json" and p.exists():
        return p
    if is_mix(p.stem):  # throwaway mix from `tirol mix` (derived/_mix/<name>/recipe.json)
        return outputs(p.stem).root / "recipe.json"
    return VARIANTS_DIR / f"{p.stem}.json"


def load_recipe(name_or_path: str | Path) -> Variant:
    """The variant file as written (a recipe keeps its `parts` / `tweaks`); `load_variant` composes it."""
    path = variant_path(name_or_path)
    if not path.exists():
        raise FileNotFoundError(f"variant not found: {path}")
    v = Variant.model_validate_json(path.read_text())
    expected = path.parent.name if path.name == "recipe.json" else path.stem
    if v.name != expected:
        raise ValueError(f"variant name {v.name!r} must equal its file name {expected!r}")
    if is_reserved(v.name) and not is_mix(v.name):
        raise ValueError(f"variant name {v.name!r} is reserved (derived/{v.name}/ is not a variant folder)")
    return v


def load_variant(name_or_path: str | Path) -> Variant:
    """The flat variant: a recipe's parts + tweaks composed (`tirol.design.parts`), a monolithic file as is."""
    from tirol.design.parts import compose

    path = variant_path(name_or_path)
    recipe = load_recipe(path)
    root = ROOT if is_mix(recipe.name) else path.resolve().parents[2]
    return compose(recipe, root=root).variant


def list_variants() -> list[str]:
    return sorted(p.stem for p in VARIANTS_DIR.glob("*.json") if not p.name.endswith(".schema.json"))


def item_geometry(spec: ItemSpec, lib: LibraryItem) -> tuple[float, float, float, Polygon, dict[str, Polygon]]:
    w = spec.w if spec.w is not None else lib.w
    d = spec.d if spec.d is not None else lib.d
    h = spec.h if spec.h is not None else lib.h
    if (spec.w is not None and spec.w != lib.w or spec.d is not None and spec.d != lib.d) and not lib.resizable:
        raise ValueError(f"item {spec.id}: {lib.key} is not resizable (library {lib.w}x{lib.d})")
    if (lib.min_w and w < lib.min_w) or (lib.max_w and w > lib.max_w):
        raise ValueError(f"item {spec.id}: width {w} outside {lib.key} range {lib.min_w}..{lib.max_w}")
    if spec.art is not None:
        from tirol.design.art import art_pieces

        if lib.key != "wall_art":
            raise ValueError(f"item {spec.id}: 'art' is only for wall_art items, not {lib.key}")
        if spec.art not in art_pieces():
            raise ValueError(f"item {spec.id}: unknown artwork {spec.art!r} (assets/art/<set>/manifest.json)")
    local = {"body": box(-w / 2, -d / 2, w / 2, d / 2)}
    if lib.shape == "organic":
        local["body"] = Polygon(organic_outline(w, d))
    elif lib.shape == "circle":
        r = min(w, d) / 2
        body_c = ShpPoint(0, 0).buffer(r, quad_segs=16)
        local["body"] = affinity.scale(body_c, w / (2 * r), d / (2 * r), origin=(0, 0)) if w != d else body_c
    elif lib.shape == "oval" or (spec.prop is not None and spec.prop.kind == "rug_round"):
        local["body"] = affinity.scale(ShpPoint(0, 0).buffer(1, quad_segs=16), w / 2, d / 2, origin=(0, 0))
    leg = min(lib.l_leg, w, d) if lib.l_leg else None
    u = bool(leg) and lib.shape == "u" and w > 2 * leg and d > leg
    l_shape = bool(leg) and lib.shape != "u" and w > leg and d > leg
    if u:  # U footprint: run at the back, a leg at each end; the front-centre box is free floor
        local["body"] = local["body"].difference(box(-w / 2 + leg, -d / 2, w / 2 - leg, d / 2 - leg))
    elif l_shape:  # L footprint: the inner (front-left) corner of the bounding box is free floor
        local["body"] = local["body"].difference(box(-w / 2, -d / 2, w / 2 - leg, d / 2 - leg))
    for side, c in lib.clearance.items():
        if c <= 0:
            continue
        if u and side == "front":  # along the three inner edges of the U
            local[side] = unary_union([
                box(-w / 2 + leg, d / 2 - leg - c, w / 2 - leg, d / 2 - leg),
                box(-w / 2 + leg, -d / 2, -w / 2 + leg + c, d / 2 - leg),
                box(w / 2 - leg - c, -d / 2, w / 2 - leg, d / 2 - leg),
            ])  # fmt: skip
            continue
        if l_shape and side == "front":  # along both inner edges of the L
            local[side] = box(-w / 2, d / 2 - leg - c, w / 2 - leg, d / 2 - leg).union(
                box(w / 2 - leg - c, -d / 2, w / 2 - leg, d / 2 - leg)
            )
            continue
        local[side] = {
            "front": box(-w / 2, -d / 2 - c, w / 2, -d / 2),
            "back": box(-w / 2, d / 2, w / 2, d / 2 + c),
            "left": box(-w / 2 - c, -d / 2, -w / 2, d / 2),
            "right": box(w / 2, -d / 2, w / 2 + c, d / 2),
        }[side]
    world = {
        k: affinity.translate(affinity.rotate(g, spec.rotation, origin=(0, 0)), spec.x, spec.y)
        for k, g in local.items()
    }
    body = world.pop("body")
    return w, d, h, body, world


def _room_of(pt: ShpPoint, plan: Plan) -> str | None:
    for r in plan.rooms:
        if room_polygon(r).buffer(1).contains(pt):
            return r["id"]
    return None


def place_items(specs: list[ItemSpec], plan: Plan) -> list[PlacedItem]:
    out = []
    for spec in specs:
        lib = get(spec.type)
        w, d, h, body, clear = item_geometry(spec, lib)
        room = spec.room or _room_of(ShpPoint(spec.x, spec.y), plan)
        out.append(PlacedItem(spec, lib, w, d, h, body, clear, room))
    return out


def base_items(plan: Plan) -> list[PlacedItem]:
    """The plan's own existing fittings (plan.json "items"), placed like variant items."""
    return place_items([ItemSpec.model_validate(i) for i in plan.items], plan)


def items_geometry(items: list[PlacedItem]) -> list[dict]:
    """geometry.json "items" entries."""
    return [
        {
            "id": it.id,
            "type": it.lib.key,
            "name": it.spec.label or it.lib.name,
            "category": it.lib.category,
            "polygon": [[round(x, 1), round(y, 1)] for x, y in list(it.footprint.exterior.coords)[:-1]],
            "center": [it.spec.x, it.spec.y],
            "rotation_deg": it.spec.rotation,
            "w": it.w,
            "d": it.d,
            "z0": it.z0,
            "h": it.h,
            "features": {k: [round(x, 1), round(y, 1)] for k, (x, y) in it.feature_points().items()},
            "feature_offsets": [
                {
                    "role": f.role,
                    "offset": f.offset,
                    **({"depth": f.depth} if f.depth else {}),
                    **({"w": f.w} if f.w else {}),
                }
                for f in it.spec.features
            ],
            **({"kitchen": k} if (k := expand_kitchen(it)) else {}),
            **({"back_cabinets": [b.model_dump() for b in it.spec.back_cabinets]} if it.spec.back_cabinets else {}),
            **({"style_tag": it.spec.style_tag} if it.spec.style_tag else {}),
            **({"color": it.spec.color} if it.spec.color else {}),
            **({"art": it.spec.art} if it.spec.art else {}),
            **({"asset": it.spec.asset} if it.spec.asset else {}),
            **({"prop": it.spec.prop.model_dump(exclude_none=True)} if it.spec.prop else {}),
            **({"l_leg": min(it.lib.l_leg, it.w, it.d)} if it.lib.l_leg else {}),
        }
        for it in items
    ]


def apply_variant(variant: Variant, base: Plan | None = None) -> AppliedVariant:
    base = base or Plan.load(ROOT / variant.base)
    raw = copy.deepcopy(base.raw)
    av = AppliedVariant(variant=variant, base=base, plan=Plan(raw), items=[])

    def _take(collection: list[dict], ids: list[str], what: str) -> list[dict]:
        known = {o["id"] for o in collection}
        missing = [i for i in ids if i not in known]
        if missing:
            raise KeyError(f"{variant.name}: cannot remove unknown {what} {missing}")
        removed = [o for o in collection if o["id"] in ids]
        collection[:] = [o for o in collection if o["id"] not in ids]
        return removed

    # walls
    av.removed_walls = _take(raw["walls"], variant.walls_remove, "wall")
    walls_by_id = {w["id"]: w for w in raw["walls"]}
    for m in variant.walls_modify:
        if m.id not in walls_by_id:
            raise KeyError(f"{variant.name}: cannot modify unknown wall {m.id}")
        w = walls_by_id[m.id]
        before = copy.deepcopy(w)
        for k, val in m.model_dump(exclude_none=True, exclude={"id"}).items():
            w[k] = [list(q) for q in val] if k == "path" else val
        w["modified_by_variant"] = True
        av.modified_walls.append({"before": before, "after": w})
    for w in variant.walls_add:
        d = w.model_dump()
        d["path"] = [list(p) for p in d["path"]]
        d["added_by_variant"] = True
        raw["walls"].append(d)
        av.added_walls.append(d)

    # accent paint on single wall faces (geometry.json carries the face line: tirol.export)
    walls_by_id = {w["id"]: w for w in raw["walls"]}
    for wp in variant.walls_paint:
        if wp.wall not in walls_by_id:
            raise KeyError(f"{variant.name}: cannot paint unknown (or removed) wall {wp.wall}")
        walls_by_id[wp.wall].setdefault("paint", {})[wp.side] = wp.color.upper()

    # openings: removing a wall removes its openings
    gone = {w["id"] for w in av.removed_walls}
    orphan = [o["id"] for o in raw["openings"] if o["wall"] in gone and o["id"] not in variant.openings_remove]
    if orphan:
        av.notes.append(f"openings removed with their wall: {orphan}")
    av.removed_openings = _take(raw["openings"], list(variant.openings_remove) + orphan, "opening")
    by_id = {o["id"]: o for o in raw["openings"]}
    for m in variant.openings_modify:
        if m.id not in by_id:
            raise KeyError(f"{variant.name}: cannot modify unknown opening {m.id}")
        o = by_id[m.id]
        before = copy.deepcopy(o)
        for k, val in m.model_dump(exclude_none=True, exclude={"id"}).items():
            o[k] = list(val) if isinstance(val, tuple) else val
        o["modified_by_variant"] = True
        av.modified_openings.append({"before": before, "after": o})
    for op in variant.openings_add:
        d = op.model_dump(exclude_none=True)
        for k in ("x_range", "y_range"):
            if k in d:
                d[k] = list(d[k])
        d["added_by_variant"] = True
        raw["openings"].append(d)
        av.added_openings.append(d)

    # rooms
    av.removed_rooms = _take(raw["rooms"], variant.rooms_remove, "room")
    for r in variant.rooms_add:
        d = r.model_dump()
        d["polygon"] = [list(p) for p in d["polygon"]]
        if d["ceiling_height"] is None:
            c = Polygon(d["polygon"]).representative_point()
            src = [b for b in base.rooms if room_polygon(b).buffer(1).contains(c)]
            d["ceiling_height"] = src[0].get("ceiling_height", 2350) if src else 2350
        d["added_by_variant"] = True
        raw["rooms"].append(d)
        av.added_rooms.append(d)

    rooms_by_id = {r["id"]: r for r in raw["rooms"]}
    for m in variant.rooms_modify:
        if m.id not in rooms_by_id:
            raise KeyError(f"{variant.name}: cannot modify unknown room {m.id}")
        r = rooms_by_id[m.id]
        for k, val in m.model_dump(exclude_none=True, exclude={"id"}).items():
            r[k] = [list(p) for p in val] if k == "polygon" else val
        r["modified_by_variant"] = True

    # items: the base plan's existing fittings (minus items_remove), then the variant's own
    base_items = raw.get("items", [])
    unknown = sorted(set(variant.items_remove) - {i["id"] for i in base_items})
    if unknown:
        raise KeyError(f"{variant.name}: cannot remove unknown base item {unknown}")
    raw["items"] = [i for i in base_items if i["id"] not in variant.items_remove]
    specs = [ItemSpec.model_validate(i) for i in raw["items"]] + list(variant.items)
    av.items = place_items(specs, av.plan)

    ids = [i.id for i in av.items]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ValueError(f"{variant.name}: duplicate item ids {sorted(dupes)}")
    return av


def soil_stack_point(plan: Plan) -> tuple[float, float]:
    """Centre of the pipe shaft (W_shaft) that holds the soil/vent stack, from the base geometry."""
    shaft = next((w for w in plan.walls if w["id"] == "W_shaft"), None)
    if shaft is None:
        raise KeyError("W_shaft (soil stack) not in plan")
    c = wall_solid(shaft).centroid
    return (round(c.x, 1), round(c.y, 1))


def variant_geometry(av: AppliedVariant) -> dict:
    """geometry.json for the variant (same shape as the base export) plus items and change markers."""
    from tirol.export import export_geometry

    geo = export_geometry(av.plan, out=None)
    added_w = {w["id"] for w in av.added_walls}
    for w in geo["walls"]:
        w["status"] = "added" if w["id"] in added_w else "existing"
    geo["removed_walls"] = [
        {"id": w["id"], "polygon": [[round(x, 1), round(y, 1)] for x, y in list(wall_solid(w).exterior.coords)[:-1]],
         "height": w["height"], "type": w["type"]}
        for w in av.removed_walls
    ]  # fmt: skip
    zones = {r["id"]: r.get("zone") for r in av.plan.rooms}
    for r in geo["rooms"]:
        r["zone"] = zones.get(r["id"])
    geo["items"] = items_geometry(av.items)
    geo["variant"] = {"name": av.name, "title": av.variant.title, "status": av.variant.status}
    if av.variant.camera:
        geo["variant"]["camera"] = av.variant.camera.model_dump(exclude_none=True)
    if av.variant.cameras:
        geo["variant"]["cameras"] = {k: c.model_dump(exclude_none=True) for k, c in av.variant.cameras.items()}
    from tirol.lighting.model import fixtures_geometry, lighting_path, load_lighting

    if lighting_path(av.name).is_file():  # the variant's light fittings, drawn by the Blender build
        geo["lighting"] = fixtures_geometry(load_lighting(av.name), {it.id: it for it in av.items}, geo)
    return geo


def export_variant_geometry(av: AppliedVariant) -> Path:
    path = outputs(av.name).geometry
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(variant_geometry(av), indent=1))
    return path
