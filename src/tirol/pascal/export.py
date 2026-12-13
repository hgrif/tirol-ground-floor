"""Hosted item placement, furniture, stairs, style/finish painting, and Pascal scene building/export."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon

from tirol.design.library import is_person
from tirol.glb import glb_info
from tirol.pascal.cabinets import add_cabinet_run, cabinet_materials
from tirol.pascal.catalog import (
    BOX_CABINETS,
    CATALOG,
    CATALOG_CDN,
    CATALOG_EXTRA,
    HANGING_PLANT_H,
    HANGING_POT_DROP,
    ITEM_MAP,
    ITEM_SLOTS,
    SKIPPED,
    WALL_REACH,
    WALL_SPAN_SLACK,
    active_own_glbs,
    active_wall_glbs,
    hosted_attach,
    own_glb,
    own_wall_glb,
)
from tirol.pascal.coords import (
    DEFAULT_STYLE,
    GENERATOR,
    PASCAL_CORE_VERSION,
    TERRACE_FLOOR,
    TERRACE_ZONES,
    Scene,
    _meta,
    _name,
    m,
    nid,
    north_rotation,
    slug,
    to_pascal,
    yaw,
)
from tirol.pascal.walls import add_rooms, add_slabs, add_walls
from tirol.paths import outputs
from tirol.plan import Plan
from tirol.stair import is_stair, stair_layout

FLOOR_LIBRARY_MAX_DIST = 40  # RGB distance: a library parquet further than this from the style colour is not used


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def library_parquet(colour: str) -> str:
    """``library:<id>`` of the Pascal parquet (textured, `pascal_materials.json`) closest to ``colour``, or the hex
    itself when none is close (a parquet texture reads like the styled renders' Versailles oak far better than a flat
    colour)."""
    from tirol.pascal_paint import library

    best = min(
        ((math.dist(_rgb(v["color"]), _rgb(colour)), k) for k, v in library().items() if "parquet" in k),
        default=None,
    )
    return f"library:{best[1]}" if best and best[0] <= FLOOR_LIBRARY_MAX_DIST else colour


@dataclass(frozen=True)
class Finish:
    """Surface colours of the export, from a style profile (``model/styles/<style>.json``): the same materials the
    styled Blender renders use (docs/tools/pascal_editor.md, Finishes)."""

    style: str
    wall: str  # interior wall faces: materials.walls.color (plaster)
    joinery: str  # window + door frames, casings, sills, door leaves: materials.window_frames.color
    mats: dict = field(default_factory=dict)  # style material -> "#rrggbb" (lower case), every material of the style
    secondary: dict = field(default_factory=dict)  # style material -> its secondary_color, where it has one
    floor: str = ""  # floor slabs: a Pascal library parquet (textured) nearest to materials.floor.color, else the hex
    metal: dict = field(default_factory=dict)  # style material -> (roughness, metallic) where metallic > 0 (RVS)

    @classmethod
    def from_style(cls, style: str = DEFAULT_STYLE) -> Finish:
        from tirol.style.model import load_style

        mats = load_style(style).materials
        missing = [k for k in ("walls", "window_frames") if k not in mats]
        if missing:
            raise ValueError(f"style {style!r} has no materials {missing}: needed for the Pascal wall / frame colours")
        colours = {k: v.color.lower() for k, v in mats.items()}
        secondary = {k: v.secondary_color.lower() for k, v in mats.items() if getattr(v, "secondary_color", None)}
        floor = colours.get("floor", "")
        metal = {k: (v.roughness, v.metallic) for k, v in mats.items() if v.metallic > 0}
        return cls(
            style,
            colours["walls"],
            colours["window_frames"],
            colours,
            secondary,
            library_parquet(floor) if floor else "",
            metal,
        )

    def get(self, material: str, fallback: str) -> str:
        return self.mats.get(material) or self.mats.get(fallback) or self.wall

    def ref(self, scene: Scene, material: str, fallback: str) -> str:
        """Slot value for a style material: its hex, or for a metal (brushed RVS) a scene material with the style's
        roughness / metalness (``scene:<id>``, registered in ``scene.materials``), so it reads as steel."""
        colour = self.get(material, fallback)
        if material not in self.metal:
            return colour
        rough, metal = self.metal[material]
        mid = f"mat_tirol_{slug(material).replace('-', '_')}"
        scene.materials[mid] = {
            "id": mid,
            "name": f"{material} ({self.style})",
            "material": {
                "properties": {
                    "color": colour,
                    "roughness": rough,
                    "metalness": metal,
                    "opacity": 1,
                    "transparent": False,
                    "side": "front",
                }
            },
        }
        return f"scene:{mid}"


# ---------------------------------------------------------------- furniture: catalogue & own models


def _item_node(item_id: str, tirol_id: str, name: str, cat_id: str, centre_mm, rot_deg, w, h, d, z0, meta) -> dict:
    cname, category, dims, offset, surface = CATALOG[cat_id]
    asset = {
        "id": cat_id,
        "category": category,
        "name": cname,
        "thumbnail": f"{CATALOG_CDN}{cat_id}/thumbnail.png",
        "floorPlanUrl": f"{CATALOG_CDN}{cat_id}/floor-plan.png",
        "src": f"{CATALOG_CDN}{cat_id}/model.glb",
        "dimensions": dims,
        "offset": offset,
        "rotation": [0, 0, 0],
        "scale": [1, 1, 1],
        "source": "library",
    }
    if surface is not None:
        asset["surface"] = {"height": surface}
    asset |= CATALOG_EXTRA.get(cat_id, {})
    scale = [round(w / 1000 / dims[0], 4), round(max(h, 10) / 1000 / dims[1], 4), round(d / 1000 / dims[2], 4)]
    return {
        "id": item_id,
        "type": "item",
        "name": _name(tirol_id, name),
        "position": [m(centre_mm[0]), m(z0), m(-centre_mm[1])],
        "rotation": [0, yaw(rot_deg), 0],
        "scale": scale,
        "children": [],
        "asset": asset,
        "metadata": meta,
    }


def add_hanging_plant(scene: Scene, it, name: str) -> str:
    """Wall-bracket plant as a small catalogue ``indoor-plant`` lifted to hang at the bracket. The library item spans
    ``z0`` .. ``z0 + h`` (bracket at the top, foliage trailing down); the plant sits in its upper part: pot bottom at
    ``z0 + h - HANGING_POT_DROP``, ``HANGING_PLANT_H`` tall, 0.8 x the footprint wide. ``position`` y is the base
    elevation, ``scale`` shrinks the model; the footprint centre is the item centre (pot ~ 250 off the wall)."""
    w, d = min(it.w, it.d) * 0.8, min(it.w, it.d) * 0.8
    base = it.z0 + it.h - HANGING_POT_DROP
    meta = _meta(
        it.id,
        "design",
        None,
        tirol_type=it.lib.key,
        footprint_mm={"w": it.w, "d": it.d, "h": it.h},
        pot_bottom_mm=base,
        hanging=True,
    )
    node = _item_node(
        nid("item", it.id),
        it.id,
        name,
        "indoor-plant",
        (it.spec.x, it.spec.y),
        it.spec.rotation,
        w,
        HANGING_PLANT_H,
        d,
        base,
        meta,
    )
    return scene.add(node, scene.level_id)


def add_dining_chairs(scene: Scene, it, table_id: str, items) -> list[str]:
    """Catalogue ``dining-chair`` items around a dining table, from ``tirol.design.seating`` (the Blender layout),
    rotated with the table, facing it. Skipped when the variant already has explicit ``dining_chair`` items at this
    table (centre within the table's chair ring, ``tirol.design.seating.has_own_chairs``). Each chair is our own
    dining-chair model (``OWN_GLBS["dining_chair"]``, the Cubu) when built, else the catalogue one at the library size.
    Returns the chair node ids."""
    from tirol.design.library import LIBRARY
    from tirol.design.seating import dining_chair_slots, has_own_chairs

    slots = dining_chair_slots(it.lib.key, it.w, it.d)
    chairs = [(o.spec.x, o.spec.y) for o in items if o.lib.key == "dining_chair"]
    if has_own_chairs((it.spec.x, it.spec.y), it.w, it.d, chairs):
        return []
    lib = LIBRARY["dining_chair"]
    own = own_glb("dining_chair")
    ids = []
    for k, (lx, ly, rot, _accent) in enumerate(slots):
        centre = it.local_to_world(lx * 1000, ly * 1000)
        meta = _meta(
            it.id,
            "design",
            None,
            tirol_type="dining_chair",
            seat=k,
            table=it.id,
            footprint_mm={"w": lib.w, "d": lib.d, "h": lib.h},
            **({"accent": True} if _accent else {}),
        )
        node_id, name = nid("item", it.id, f"chair{k + 1:02d}"), f"{it.spec.label or it.lib.name} chair {k + 1}"
        if own:
            node = _own_model_node(
                scene,
                node_id,
                _name(it.id, name),
                "dining_chair",
                *own,
                centre,
                it.spec.rotation + rot,
                it.z0,
                [1, 1, 1],
                meta | {"model": own[0]},
            )
        else:
            node = _item_node(
                node_id,
                it.id,
                name,
                "dining-chair",
                centre,
                it.spec.rotation + rot,
                lib.w,
                lib.h,
                lib.d,
                0,
                meta,
            )
        ids.append(scene.add(node, scene.level_id))
    return ids


def add_l_sofa(scene: Scene, it, name: str) -> list[str]:
    """L-shaped sofa (library ``l_leg``) as two catalogue sofas: the main run along local x (full width, back at
    local +y) and the return leg along local y (back at local +x, front facing local -x)."""
    w, d, h, leg = it.w, it.d, it.h, min(it.lib.l_leg, it.w, it.d)
    parts = [
        ("main", it.local_to_world(0, d / 2 - leg / 2), it.spec.rotation, w, leg),
        ("return", it.local_to_world(w / 2 - leg / 2, -leg / 2), it.spec.rotation + 270, d - leg, leg),
    ]
    ids = []
    for part, centre, rot, pw, pd in parts:
        meta = _meta(
            it.id,
            "design",
            None,
            tirol_type=it.lib.key,
            part=part,
            footprint_mm={"w": w, "d": d, "h": h, "leg": leg},
        )
        node = _item_node(nid("item", it.id, part), it.id, f"{name} ({part})", "sofa", centre, rot, pw, h, pd, 0, meta)
        ids.append(scene.add(node, scene.level_id))
    return ids


def add_own_item(scene: Scene, it, name: str, rel: str, path: Path) -> str:
    """One item node with our own model: ``asset.src = artifact://<sha256>`` (``source: mine``), dimensions = the
    GLB's bbox, placed at the item's footprint centre with its rotation. The model is built at the library size, so
    the scale is 1 unless the variant resized the item (then stretched by item / library size per axis)."""
    return scene.add(_own_item_node(scene, it, name, rel, path, active_own_glbs()[it.lib.key]), scene.level_id)


def _own_item_node(scene: Scene, it, name: str, rel: str, path: Path, entry: dict) -> dict:
    """Item node (level frame) with our own model ``rel`` as ``artifact://<sha256>``, registered for upload."""
    lib = it.lib
    scale = [round(it.w / lib.w, 4), round(max(it.h, 10) / lib.h, 4), round(it.d / lib.d, 4)]
    footprint = {"w": it.w, "d": it.d, "h": it.h} | ({"leg": min(lib.l_leg, it.w, it.d)} if lib.l_leg else {})
    meta = _meta(it.id, "design", None, tirol_type=lib.key, footprint_mm=footprint, model=rel)
    return _own_model_node(
        scene,
        nid("item", it.id),
        _name(it.id, name),
        lib.key,
        rel,
        path,
        (it.spec.x, it.spec.y),
        it.spec.rotation,
        it.z0,
        scale,
        meta,
        entry,
    )


def _own_model_node(
    scene: Scene,
    node_id: str,
    name: str,
    key: str,
    rel: str,
    path: Path,
    centre_mm,
    rot_deg: float,
    z0: float,
    scale,
    meta: dict,
    entry: dict | None = None,
) -> dict:
    """Item node with our own model ``rel`` (library ``key``) as ``artifact://<sha256>``, registered for upload."""
    entry = entry or active_own_glbs()[key]
    info = glb_info(path)
    scene.artifacts[info["sha256"]] = rel
    asset = {
        "id": f"tirol-{slug(key)}",
        "category": entry.get("category", "furniture"),
        "name": entry["name"],
        "thumbnail": "",
        "src": f"artifact://{info['sha256']}",
        "dimensions": info["dimensions"],
        "offset": [0, 0, 0],
        "rotation": [0, 0, 0],
        "scale": [1, 1, 1],
        "source": "mine",
    }
    if entry.get("attachTo"):
        asset["attachTo"] = entry["attachTo"]
    return {
        "id": node_id,
        "type": "item",
        "name": name,
        "position": [m(centre_mm[0]), m(z0), m(-centre_mm[1])],
        "rotation": [0, yaw(rot_deg), 0],
        "scale": scale,
        "children": [],
        "asset": asset,
        "metadata": meta,
    }


# ---------------------------------------------------------------- furniture: hosted on a wall or a ceiling


def wall_host(scene: Scene, back_mm, centre_mm) -> tuple[dict, float, bool] | None:
    """The exported wall segment whose body is nearest to a wall item's back (plan mm), within ``WALL_REACH``.
    Returns (wall node, along = projection of the item centre in m from the wall start, front side?) or None.
    Pascal's wall frame: local x from ``start`` to ``end``, local +z = the wall's left in [x, z] = its *front*."""
    bx, bz = to_pascal(*back_mm)
    cx, cz = to_pascal(*centre_mm)
    best, best_key = None, None
    for n in scene.nodes.values():
        if n["type"] != "wall":
            continue
        (sx, sz), (ex, ez) = n["start"], n["end"]
        length = math.dist((sx, sz), (ex, ez))
        if length < 1e-6:
            continue
        gap = max(0.0, LineString([(sx, sz), (ex, ez)]).distance(Point(bx, bz)) - n["thickness"] / 2)
        along = ((cx - sx) * (ex - sx) + (cz - sz) * (ez - sz)) / length
        key = gap + (0 if 0 <= along <= length else WALL_SPAN_SLACK / 1000)
        if gap * 1000 <= WALL_REACH and (best_key is None or key < best_key):
            front = -(ez - sz) * (cx - sx) + (ex - sx) * (cz - sz) >= 0
            best, best_key = (n, along, front), key
    return best


def add_wall_item(scene: Scene, it, node: dict) -> str | None:
    """Hang an item node on the nearest wall face (Pascal ``attachTo: wall-side``): parent = the wall segment,
    ``position`` wall-local [along, bottom = z0, face offset ±thickness / 2], turned to face the room on the side the
    item centre is on (back face: rotation pi), centre kept on the segment and top under the wall's height (a wide
    item may overhang the segment end where the wall continues as another segment). None if no wall in reach."""
    host = wall_host(scene, it.local_to_world(0, it.d / 2), (it.spec.x, it.spec.y))
    if host is None:
        return None
    wall, along, front = host
    (sx, sz), (ex, ez) = wall["start"], wall["end"]
    length = math.dist((sx, sz), (ex, ez))
    h = it.h / 1000
    along = min(max(along, 0.0), length)  # centre on the segment; it may overhang onto a collinear neighbour
    bottom = min(max(it.z0 / 1000, 0.0), max(wall["height"] - h, 0.0))
    t = wall["thickness"] / 2
    node |= {
        "position": [round(along, 4) + 0.0, round(bottom, 4) + 0.0, t if front else -t],
        "rotation": [0, 0 if front else round(math.pi, 6), 0],
        "side": "front" if front else "back",
        "wallId": wall["id"],
        "wallT": round(along / length, 6),
    }
    node["metadata"] |= {"host": wall["metadata"].get("tirol_id"), "host_side": node["side"]}
    return scene.add(node, wall["id"])


def ceiling_host(scene: Scene, centre_mm) -> dict | None:
    """The exported ceiling (one per room) over a plan point; the smallest when rooms overlap."""
    p = Point(*to_pascal(*centre_mm))
    hits = [n for n in scene.nodes.values() if n["type"] == "ceiling" and Polygon(n["polygon"]).covers(p)]
    return min(hits, key=lambda n: Polygon(n["polygon"]).area) if hits else None


def add_ceiling_item(scene: Scene, it, name: str) -> str | None:
    """A ceiling-hung item (pendant) as a catalogue item parented to the ceiling of the room it is in (Pascal
    ``attachTo: ceiling``): plan position in the ceiling's frame (= level [x, z]), y relative to the ceiling. It hangs
    with its top on the ceiling and its bottom at the library ``z0`` (cord + shade: the model is stretched to that
    drop), footprint w x d. None if the point is under no room's ceiling."""
    ceiling = ceiling_host(scene, (it.spec.x, it.spec.y))
    if ceiling is None:
        return None
    ceiling_mm = ceiling["height"] * 1000
    drop = max(ceiling_mm - it.z0, it.h)  # z0 above the ceiling: just the shade
    key = it.lib.key
    meta = _meta(
        it.id,
        "design",
        None,
        tirol_type=key,
        footprint_mm={"w": it.w, "d": it.d, "h": it.h},
        host=ceiling["metadata"].get("tirol_id"),
        drop_mm=round(drop),
    )
    node = _item_node(
        nid("item", it.id),
        it.id,
        name,
        ITEM_MAP[key],
        (it.spec.x, it.spec.y),
        it.spec.rotation,
        it.w,
        drop,
        it.d,
        0,
        meta,
    )
    node["position"][1] = m(-drop)
    return scene.add(node, ceiling["id"])


def add_catalogue_item(scene: Scene, it, name: str) -> str:
    """One catalogue item scaled to the library item's w x h x d at its footprint centre."""
    key = it.lib.key
    meta = _meta(it.id, "design", None, tirol_type=key, footprint_mm={"w": it.w, "d": it.d, "h": it.h})
    node = _item_node(
        nid("item", it.id),
        it.id,
        name,
        ITEM_MAP[key],
        (it.spec.x, it.spec.y),
        it.spec.rotation,
        it.w,
        it.h,
        it.d,
        it.z0,
        meta,
    )
    return scene.add(node, scene.level_id)


def add_items(scene: Scene, items) -> tuple[list[dict], dict]:
    """Furniture, kitchen and sanitary items. Returns (skipped [{id, type, reason}], collections)."""
    skipped, collections = [], {}
    for it in items:
        key, name = it.lib.key, it.spec.label or it.lib.name
        features = [(f.role, f.offset) for f in it.spec.features]
        if is_person(key):
            skipped.append({"id": it.id, "type": key, "reason": "scale figure"})
        elif key in SKIPPED:
            skipped.append({"id": it.id, "type": key, "reason": SKIPPED[key]})
        elif it.lib.kitchen_tier is not None and it.lib.role is None:
            add_cabinet_run(scene, it, it.lib.kitchen_tier, features, name, freestanding=it.lib.freestanding)
        elif it.lib.kitchen_tier is not None and it.lib.role is not None:
            add_cabinet_run(scene, it, it.lib.kitchen_tier, [(it.lib.role, it.w / 2)], name)
        elif key in BOX_CABINETS:
            add_cabinet_run(scene, it, BOX_CABINETS[key], [], name)
        elif key == "plant_hanging":
            add_hanging_plant(scene, it, name)
        elif (attach := hosted_attach(key)) == "ceiling":
            if add_ceiling_item(scene, it, name) is None:
                skipped.append({"id": it.id, "type": key, "reason": "ceiling-hung, but under no room's ceiling"})
        elif attach == "wall-side":
            if (own := own_wall_glb(key)) is not None:
                node = _own_item_node(scene, it, name, *own, active_wall_glbs()[key])
            else:
                node = _item_node(
                    nid("item", it.id),
                    it.id,
                    name,
                    ITEM_MAP[key],
                    (it.spec.x, it.spec.y),
                    it.spec.rotation,
                    it.w,
                    it.h,
                    it.d,
                    it.z0,
                    _meta(it.id, "design", None, tirol_type=key, footprint_mm={"w": it.w, "d": it.d, "h": it.h}),
                )
            if add_wall_item(scene, it, node) is None:
                skipped.append(
                    {
                        "id": it.id,
                        "type": key,
                        "reason": f"wall-hung, but no wall face within {WALL_REACH} mm of its back",
                    }
                )
        elif (own := own_glb(key)) or key.startswith("dining_table"):
            table = add_own_item(scene, it, name, *own) if own else add_catalogue_item(scene, it, name)
            chairs = add_dining_chairs(scene, it, table, items)
            if chairs:
                cid = nid("collection", it.id)
                collections[cid] = {"id": cid, "name": _name(it.id, name), "nodeIds": [table, *chairs]}
                for i in [table, *chairs]:
                    scene.nodes[i]["collectionIds"] = [cid]
        elif key in ITEM_MAP and it.lib.l_leg and it.lib.shape != "u":
            ids = add_l_sofa(scene, it, name)
            cid = nid("collection", it.id)
            collections[cid] = {"id": cid, "name": _name(it.id, name), "nodeIds": ids}
            for i in ids:
                scene.nodes[i]["collectionIds"] = [cid]
        elif key in ITEM_MAP:
            add_catalogue_item(scene, it, name)
        else:  # unknown library type: keep it visible as a parametric box
            add_cabinet_run(scene, it, "tall" if it.h > 1200 else "base", [], name)
    return skipped, collections


# ---------------------------------------------------------------- stairs


def add_stairs(scene: Scene, plan: Plan) -> list[dict]:
    """Native Pascal ``stair`` (+ ``stair-segment`` children) for every stair fixture; returns [] or skip records.

    Numbers come from ``tirol.stair.stair_layout`` (the same layout Blender builds): a straight flight of
    ``risers - turn_steps`` steps rising towards the rear (plan +y) and, when the fixture has ``turn_steps``, a square
    winder segment with the remaining steps (``innerGap`` 0, walking line at half the width, equal going). The stair
    is rotated by pi so its local +z (travel) is plan +y; Pascal's ``left`` winder turns towards local -x = plan +x, so
    the physical left turn (plan -x) is exported as ``right`` (and vice versa). ``totalRise`` = the storey height.
    """
    skipped = []
    for f in plan.fixtures:
        if not is_stair(f):
            continue
        lay = stair_layout(f, plan.raw.get("levels"))
        x0, y0, x1, _ = lay["box"]
        rise = m(lay["rise"])
        sid = nid("stair", f["id"])
        segments = [
            {
                "id": nid("sseg", f["id"], "flight"),
                "type": "stair-segment",
                "name": _name(f["id"], "straight flight"),
                "segmentType": "stair",
                "width": m(lay["width"]),
                "length": m(lay["straight_length"]),
                "height": round(rise * lay["straight_steps"], 6),
                "stepCount": lay["straight_steps"],
                "attachmentSide": "front",
                "fillToFloor": True,
                "thickness": 0.25,
            }
        ]
        if lay["turn"]:
            segments.append(
                {
                    "id": nid("sseg", f["id"], "winder"),
                    "type": "stair-segment",
                    "name": _name(f["id"], "quarter turn (winder)"),
                    "segmentType": "stair",
                    "width": m(lay["width"]),
                    "length": m(lay["width"]),
                    "height": round(rise * lay["turn_steps"], 6),
                    "stepCount": lay["turn_steps"],
                    "attachmentSide": "front",
                    "fillToFloor": True,
                    "thickness": 0.25,
                    "winder": {
                        "turn": "right" if lay["turn"] == "left" else "left",
                        "innerGap": 0,
                        "walkingLineOffset": m(lay["width"]) / 2,
                        "division": "equal-going",
                    },
                }
            )
        scene.add(
            {
                "id": sid,
                "type": "stair",
                "name": _name(f["id"], f["kind"]),
                "children": [],
                "position": [m((x0 + x1) / 2), 0, m(-y0)],
                "rotation": round(math.pi, 6),
                "stairType": "straight",
                "fromLevelId": scene.level_id,
                "width": m(lay["width"]),
                "totalRise": m(lay["storey"]),
                "stepCount": lay["risers"],
                "fillToFloor": True,
                "thickness": 0.25,
                "metadata": _meta(
                    f["id"],
                    f.get("confidence"),
                    f.get("source"),
                    risers=lay["risers"],
                    turn=lay["turn"],
                    turn_steps=lay["turn_steps"],
                    footprint_mm=f["polygon"],
                ),
            },
            scene.level_id,
        )
        for seg in segments:
            seg["metadata"] = _meta(f["id"], f.get("confidence"), f.get("source"), part=seg["name"].split(" · ")[1])
            scene.add(seg, sid)
    return skipped


# ---------------------------------------------------------------- finishes on floors, ceilings, cabinets, items


def paint_scene(scene: Scene, finish: Finish, items) -> None:
    """Style finishes on what the export left unpainted: floors (library parquet), ceilings, cabinet runs + modules
    (fronts, carcass, worktop, plinth) and catalogue furniture surfaces. An item's own ``color`` (variant data) wins
    over the style, as in Blender. Own models (``source: mine``) carry their Blender materials already."""
    by_id = {it.id: it for it in items}
    for n in scene.nodes.values():
        t, meta = n["type"], n.get("metadata") or {}
        slots: dict[str, str] = {}
        if t == "slab":
            slots["surface"] = TERRACE_FLOOR if meta.get("zone") in TERRACE_ZONES else (finish.floor or finish.wall)
        elif t == "ceiling":
            slots["surface"] = finish.get("ceiling", "walls")
        elif t in ("cabinet", "cabinet-module"):
            it = by_id.get(meta.get("tirol_id"))
            key = meta.get("tirol_type") or (it.lib.key if it else "")
            front_m, top_m = cabinet_materials(key)
            front = (it.spec.color.lower() if it and it.spec.color else None) or finish.ref(
                scene, front_m, "storage_fronts"
            )
            slots |= {"front": front, "carcass": front, "plinth": finish.get("metal_hardware", "walls")}
            if t == "cabinet" and n.get("withCountertop"):
                slots["countertop"] = finish.ref(scene, top_m, "kitchen_worktop")
        elif t == "item" and (n.get("asset") or {}).get("source") == "library":
            it = by_id.get(meta.get("tirol_id"))
            own = it.spec.color.lower() if it and it.spec.color and not meta.get("table") else None
            accent = meta.get("table") and meta.get("accent")
            for surface, spec in ITEM_SLOTS.get(n["asset"]["id"], {}).items():
                mat, _, which = spec.lstrip("*").partition(":")
                if spec.startswith("*") and own:
                    slots[surface] = own
                elif spec.startswith("*") and accent:
                    slots[surface] = finish.get("accent_primary", mat)
                elif which == "secondary":
                    slots[surface] = finish.secondary.get(mat) or finish.get("accent_primary", mat)
                elif mat in finish.mats:
                    slots[surface] = finish.mats[mat]
        if slots:
            n["slots"] = {**slots, **(n.get("slots") or {})}  # paint set while building wins


# ---------------------------------------------------------------- scene assembly & file export


def build_scene(plan: Plan, items, name: str, floor_top_mm: float = 0.0, style: str = DEFAULT_STYLE) -> dict:
    finish = Finish.from_style(style)
    levels = plan.raw.get("levels") or {}
    storey = levels.get("first_floor_finish", 2700) - levels.get("ground_floor_finish", 0)
    site_id, building_id, level_id = nid("site", "tirol-104"), nid("building", "tirol-104"), nid("level", "ground")
    scene = Scene({}, level_id)
    scene.add(
        {
            "id": site_id,
            "type": "site",
            "name": f"Tirol 104 · {name}",
            "children": [],
            "northRotation": north_rotation(plan.garden_azimuth_deg),
        },
        None,
    )
    scene.add(
        {
            "id": building_id,
            "type": "building",
            "name": "Tirol 104",
            "children": [],
            "position": [0, 0, 0],
            "rotation": [0, 0, 0],
        },
        site_id,
    )
    scene.add(
        {
            "id": level_id,
            "type": "level",
            "name": "Ground floor (begane grond)",
            "level": 0,
            "height": m(storey),
            "baseElevation": 0,
            "children": [],
            "metadata": _meta("ground_floor", "original_drawing", levels.get("source")),
        },
        building_id,
    )
    add_walls(scene, plan, finish)
    add_rooms(scene, plan)
    add_slabs(scene, plan, floor_top_mm)
    skipped, collections = add_items(scene, items)
    add_stairs(scene, plan)
    paint_scene(scene, finish, items)
    skipped += [
        {"id": f["id"], "type": f["kind"], "reason": "fixture (ceiling box) not exported"}
        for f in plan.fixtures
        if not is_stair(f)
    ]
    scene.nodes[site_id]["metadata"] = {
        "tirol_export": {
            "plan": name,
            "generator": GENERATOR,
            "pascal_core_version": PASCAL_CORE_VERSION,
            "units": "m; plan (x, y) mm -> [x/1000, y up, -y/1000]",
            "garden_azimuth_deg": plan.garden_azimuth_deg,
            "garden_azimuth_confidence": plan.site.get("confidence", "estimate"),
            "style": {"name": finish.style, "walls": finish.wall, "joinery": finish.joinery, "floor": finish.floor},
            "skipped": skipped,
        }
    }
    if scene.artifacts:  # own models: pascal_live.push uploads them to the editor's /api/artifacts/<sha256>
        scene.nodes[site_id]["metadata"]["tirol_export"]["artifacts"] = [
            {"sha256": sha, "path": rel} for sha, rel in sorted(scene.artifacts.items(), key=lambda kv: kv[1])
        ]
    out = {"nodes": scene.nodes, "rootNodeIds": [site_id]}
    if collections:
        out["collections"] = collections
    if scene.materials:
        out["materials"] = dict(sorted(scene.materials.items()))
    return out


def scene_path(name: str | None = None) -> Path:
    return outputs(name).pascal_scene


def tag_parts(scene: dict, part_owner: dict[tuple[str, str], str]) -> int:
    """`metadata.tirol_part` = "slot/part" (or "tweaks") next to `tirol_id` on every node a recipe part owns, so a
    pulled edit can be written back into the right file (docs/pascal_plan.md §2b/§3). Returns the tagged count."""
    by_id = {i: part for (_, i), part in part_owner.items()}
    n = 0
    for node in scene["nodes"].values():
        meta = node.get("metadata") or {}
        part = by_id.get(meta.get("tirol_id"))
        if part:
            meta["tirol_part"] = part
            n += 1
    return n


def write_scene(
    plan: Plan,
    items,
    name: str,
    out: Path,
    floor_top_mm: float = 0.0,
    style: str = DEFAULT_STYLE,
    part_owner: dict | None = None,
) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    scene = build_scene(plan, items, name, floor_top_mm, style)
    if part_owner:
        tag_parts(scene, part_owner)
    out.write_text(json.dumps(scene, indent=1, ensure_ascii=False) + "\n")
    return out


def export_base(plan: Plan | None = None, style: str = DEFAULT_STYLE) -> Path:
    from tirol.design.apply import base_items

    plan = plan or Plan.load()
    return write_scene(plan, base_items(plan), "current", scene_path(), style=style)


def export_variant(name: str, style: str = DEFAULT_STYLE) -> Path:
    from tirol.design.apply import apply_variant, load_variant

    av = apply_variant(load_variant(name))
    floor_top = max(av.variant.floor_buildup.added_height_mm, 0.0)  # raised finished floor (UFH build-up), if any
    return write_scene(av.plan, av.items, av.name, scene_path(av.name), floor_top, style, av.variant._part_owner)
