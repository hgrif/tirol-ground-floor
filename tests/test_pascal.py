"""Pascal Editor export: coordinate mapping, wall handedness, item/cabinet placement and scene structure.

The schema check against Pascal's own zod schemas needs Node + `@pascal-app/core` installed outside the repo
(docs/tools/pascal_editor.md); it runs when PASCAL_CORE_DIR points at that package and is skipped otherwise.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import struct
from types import SimpleNamespace

import numpy as np
import pytest
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from tirol import pascal, pascal_validate
from tirol.design.apply import apply_variant, base_items, list_variants, load_variant
from tirol.design.library import LIBRARY
from tirol.design.seating import dining_chair_slots, has_own_chairs
from tirol.export import opening_boxes
from tirol.pascal import (
    OWN_GLBS,
    PASCAL_CORE_VERSION,
    build_scene,
    centreline,
    glb_info,
    layout_modules,
    local_to_pascal,
    north_rotation,
    opening_segment,
    slug,
    to_pascal,
    write_scene,
    yaw,
)
from tirol.plan import ROOT, Plan, room_polygon, wall_solid

PLAN_NAMES = ["current", *sorted(list_variants())]


@pytest.fixture(scope="session")
def plans() -> dict[str, tuple[Plan, list]]:
    plan = Plan.load()
    out: dict[str, tuple[Plan, list]] = {"current": (plan, base_items(plan))}
    for name in sorted(list_variants()):
        av = apply_variant(load_variant(name))
        out[name] = (av.plan, av.items)
    return out


@pytest.fixture(scope="session")
def exported_scenes(plans) -> dict[str, tuple[Plan, list, dict]]:
    return {name: (plan, items, build_scene(plan, items, name)) for name, (plan, items) in plans.items()}


@pytest.fixture(params=PLAN_NAMES)
def exported(request, exported_scenes):
    plan, items, scene = exported_scenes[request.param]
    return request.param, plan, items, scene


def to_plan(p: list[float]) -> tuple[float, float]:
    """Inverse of to_pascal: Pascal [x, z] metres -> plan mm."""
    return p[0] * 1000, -p[1] * 1000


# ---------------------------------------------------------------- mapping


def test_to_pascal_flips_y_and_converts_to_metres():
    assert to_pascal(5200, 8400) == [5.2, -8.4]
    assert to_pascal(0, 0) == [0.0, 0.0]


def test_plan_is_not_mirrored():
    """Pascal's top view shows +x right and +z down. The street (y < 0) must end up at the bottom (large z) and the
    garden at the top, with the party wall (+x) on the right: a rotation-free copy of our plan PNG."""
    street, garden = to_pascal(2600, -500), to_pascal(2600, 12000)
    assert street[1] > garden[1]  # street lower on screen
    left, right = to_pascal(0, 4000), to_pascal(5200, 4000)
    assert right[0] > left[0]
    # orientation preserved: a counter-clockwise plan triangle stays counter-clockwise on screen (x right, z down)
    tri = [to_pascal(0, 0), to_pascal(1000, 0), to_pascal(0, 1000)]
    screen = Polygon([(x, -z) for x, z in tri])  # screen up = -z
    assert screen.exterior.is_ccw


def _pascal_wall_quad(start, end, thickness):
    """Pascal's body of a centred wall (no justification): the line widened half the thickness each side, [x, z]."""
    dx, dz = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dz)
    nx, nz = -dz / length * thickness / 2, dx / length * thickness / 2
    return [
        (start[0] + nx, start[1] + nz),
        (end[0] + nx, end[1] + nz),
        (end[0] - nx, end[1] - nz),
        (start[0] - nx, start[1] - nz),
    ]


def test_wall_bodies_match_plan_solids(exported):
    """Exported walls, drawn the way Pascal draws them, cover our walls and stay inside them.

    A snapped end reaches into the wall it runs into (to its centreline), so per wall the excess has to lie inside
    the other walls, and together the bodies cover all our wall solids up to the outer corner of each bend (left to
    Pascal's own junction mitre).
    """
    _, plan, _, scene = exported
    walls = [n for n in scene["nodes"].values() if n["type"] == "wall"]
    assert all("justification" not in n for n in walls)
    quads = [Polygon([to_plan(p) for p in _pascal_wall_quad(n["start"], n["end"], n["thickness"])]) for n in walls]
    quads += [_column_rect(n) for n in scene["nodes"].values() if n["type"] == "column"]
    ours = unary_union([wall_solid(w) for w in plan.walls])
    theirs = unary_union(quads)
    t_max = max(w["thickness"] for w in plan.walls)
    bends = sum((len(w["path"]) - 2) * w["thickness"] ** 2 for w in plan.walls)
    # excess = the outer corner squares a snapped L now fills: right at our walls, never out in a room
    excess = theirs.difference(ours)
    assert excess.difference(ours.buffer(t_max, join_style="mitre")).area <= 1
    assert excess.area <= 2 * len(walls) * t_max**2
    assert ours.difference(theirs).area <= bends + 1


def _column_rect(n: dict) -> Polygon:
    """A rectangular column's footprint in plan mm (local x = width, rotated by yaw about +y)."""
    (cx, _, cz), r = n["position"], n["rotation"]
    ux, uz = math.cos(r) * n["width"] / 2, -math.sin(r) * n["width"] / 2  # three.js rotation.y: local x -> (cos, -sin)
    vx, vz = math.sin(r) * n["depth"] / 2, math.cos(r) * n["depth"] / 2  # local z -> (sin, cos)
    return Polygon(
        [to_plan((cx + a * ux + b * vx, cz + a * uz + b * vz)) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    )


FREE_STANDING_MM = 300  # a loose end must be at least this far from any wall it is not already joined to


def test_wall_ends_are_joined(exported):
    """Every wall end is joined the way Pascal's mitering (core systems/wall/wall-mitering) sees it: it shares another
    wall's end point on the 1 mm grid, or lies within 1 mm on another wall's segment. The only exception is a truly
    free-standing end (against the stair or a cabinet, which are not walls in Pascal): no other wall near it."""
    name, _, _, scene = exported
    walls = [n for n in scene["nodes"].values() if n["type"] == "wall"]

    def key(p):
        return round(p[0] * 1000), round(p[1] * 1000)

    def on_segment(p, w) -> bool:
        if key(p) in (key(w["start"]), key(w["end"])):
            return False
        (sx, sz), (ex, ez) = w["start"], w["end"]
        vx, vz = ex - sx, ez - sz
        t = ((p[0] - sx) * vx + (p[1] - sz) * vz) / (vx * vx + vz * vz)
        if not 0.001 < t < 0.999:
            return False
        return math.hypot(p[0] - sx - t * vx, p[1] - sz - t * vz) < 0.001

    keys: dict = {}
    for w in walls:
        for p in (w["start"], w["end"]):
            keys.setdefault(key(p), set()).add(w["id"])
    loose = []
    for w in walls:
        for p in (w["start"], w["end"]):
            if len(keys[key(p)]) > 1 or any(on_segment(p, o) for o in walls if o is not w):
                continue
            joined = {o for k in (key(w["start"]), key(w["end"])) for o in keys[k]}
            others = [o for o in walls if o["id"] not in joined]
            d = min(LineString([o["start"], o["end"]]).distance(Point(p)) * 1000 for o in others)
            assert d > FREE_STANDING_MM, (name, w["name"], p, round(d))
            loose.append(w["name"].split(" · ")[0])
    assert len(loose) <= 2, loose


@pytest.mark.parametrize("deg", [0, 90, 180, 270, 99.43, 315])
def test_yaw_maps_item_front(deg):
    """Our front = local -y rotated CCW by the plan rotation; Pascal's front = local +z under three.js rotation.y."""
    a = math.radians(deg)
    plan_front = (math.sin(a), -math.cos(a))
    t = yaw(deg)
    pascal_front = (math.sin(t), math.cos(t))  # (0, 0, 1) rotated about +y by t, as [x, z]
    assert pascal_front[0] == pytest.approx(plan_front[0], abs=1e-6)
    assert -pascal_front[1] == pytest.approx(plan_front[1], abs=1e-6)  # z = -y


def test_openings_land_on_their_plan_position(exported):
    _, plan, _, scene = exported
    nodes = scene["nodes"]
    boxes = {b["id"]: b for b in opening_boxes(plan)}
    for n in nodes.values():
        if n["type"] not in ("door", "window"):
            continue
        b = boxes[n["metadata"]["tirol_id"]]
        wall = nodes[n["wallId"]]
        assert n["parentId"] == n["wallId"] and n["id"] in wall["children"]
        (sx, sz), (ex, ez) = wall["start"], wall["end"]
        length = math.hypot(ex - sx, ez - sz)
        along = n["position"][0]
        assert 0 <= along - n["width"] / 2 + 1e-6 and along + n["width"] / 2 <= length + 1e-6
        on_line = to_plan([sx + (ex - sx) * along / length, sz + (ez - sz) * along / length])
        # opening_boxes puts the centre half a thickness into the body: on the wall's centreline
        assert on_line == pytest.approx(tuple(b["center"]), abs=1.0)
        assert n["width"] * 1000 == pytest.approx(b["length"], abs=0.2)
        assert (n["position"][1] - n["height"] / 2) * 1000 == pytest.approx(b["z0"], abs=0.2)


def test_opening_segment_matches_x_range():
    plan = Plan.load()
    o = next(o for o in plan.openings if o["id"] == "O_rear_1")
    seg, along, width = opening_segment(plan, o)
    p = plan.wall(o["wall"])["path"][seg]
    assert width == o["x_range"][1] - o["x_range"][0]
    assert along == pytest.approx(abs((o["x_range"][0] + o["x_range"][1]) / 2 - p[0]))


# ---------------------------------------------------------------- items and kitchen runs


def test_items_and_runs_sit_on_their_footprint(exported):
    _, _, items, scene = exported
    nodes = scene["nodes"]
    for it in items:
        for n in nodes.values():
            if n["metadata"].get("tirol_id") != it.id or n["type"] not in ("item", "cabinet"):
                continue
            if n["metadata"].get("part") or "seat" in n["metadata"]:  # L-sofa parts, table chairs: own tests
                continue
            if n["metadata"].get("run_part") or n["metadata"].get("back_mm"):  # split / back runs: own test
                continue
            if n.get("wallId"):  # wall-hosted (wall-local position): own test
                continue
            assert to_plan([n["position"][0], n["position"][2]]) == pytest.approx((it.spec.x, it.spec.y), abs=0.1)
            rot = n["rotation"][1] if n["type"] == "item" else n["rotation"]
            assert rot == pytest.approx(yaw(it.spec.rotation))


def test_kitchen_features_land_in_their_module(exported):
    """Each feature (sink, hob, oven, ...) lies inside the module that carries it, in world coordinates."""
    _, _, items, scene = exported
    nodes = scene["nodes"]
    for it in items:
        if not it.spec.features:
            continue
        runs = [n for n in _front_runs(nodes, it.id)]
        if not runs:
            continue
        pts = it.feature_points()
        for run in runs:
            for mid in run["children"]:
                mod = nodes[mid]
                for role in mod["metadata"]["roles"]:
                    lx, lz = mod["position"][0], 0.0
                    centre = to_plan(local_to_pascal(run["position"], run["rotation"], lx, lz))
                    assert math.dist(centre, pts[role]) <= mod["width"] * 500 + 1, (it.id, role)


def _front_runs(nodes: dict, item_id: str) -> list[dict]:
    """The item's own cabinet runs (one, or several when split at Pascal's 3 m limit), without island back runs."""
    return [
        n
        for n in nodes.values()
        if n["type"] == "cabinet" and n["metadata"].get("tirol_id") == item_id and not n["metadata"].get("back_mm")
    ]


def test_cabinet_runs_respect_pascal_limits_and_cover_the_item(exported):
    """Runs stay within Pascal's schema limits (width <= 3 m, back overhang <= 0.45 m); split runs add up to the
    item's full width, and a two-sided island gets one back-facing run per back stretch."""
    _, _, items, scene = exported
    nodes = scene["nodes"]
    for n in nodes.values():
        if n["type"] == "cabinet":
            assert n["width"] <= 3.0 + 1e-9, n["id"]
            assert n["countertopBackOverhang"] <= 0.45 + 1e-9, n["id"]
    for it in items:
        runs = _front_runs(nodes, it.id)
        if len(runs) > 1:
            assert sum(r["width"] for r in runs) == pytest.approx(it.w / 1000, abs=1e-3), it.id
            centre = sum(np.array(to_plan([r["position"][0], r["position"][2]])) * r["width"] for r in runs)
            assert tuple(centre / sum(r["width"] for r in runs)) == pytest.approx((it.spec.x, it.spec.y), abs=0.5)
        backs = [n for n in nodes.values() if n["type"] == "cabinet" and n["metadata"].get("tirol_id") == it.id
                 and n["metadata"].get("back_mm")]  # fmt: skip
        for b in backs:
            assert b["rotation"] == pytest.approx(yaw(it.spec.rotation + 180))


def test_island_back_units_wrap_the_pier_flush_at_the_island_edge(exported):
    """optie_2 island: every back stretch (incl. the shallow 440 unit wrapping the pier, offset 160) has its back
    face at the island's end-wall edge (x 2160) and no knee overhang."""
    _, _, items, scene = exported
    isl = next((i for i in items if i.id == "K_island" and i.spec.back_cabinets), None)
    if isl is None:
        pytest.skip("no two-sided island in this variant")
    assert any(b.offset > 0 for b in isl.spec.back_cabinets)
    backs = [n for n in scene["nodes"].values() if n["type"] == "cabinet" and n["metadata"].get("tirol_id") == "K_island"
             and n["metadata"].get("back_mm")]  # fmt: skip
    assert len(backs) == len(isl.spec.back_cabinets)
    for n in backs:
        cx, _ = to_plan([n["position"][0], n["position"][2]])
        assert n["countertopBackOverhang"] == pytest.approx(0)
        assert cx - n["depth"] * 1000 / 2 == pytest.approx(isl.spec.x - isl.spec.d / 2, abs=1)
        assert n["metadata"]["back_mm"]["offset"] + n["metadata"]["back_mm"]["depth"] <= 600


@pytest.mark.parametrize(
    ("width", "features", "tier"),
    [
        (3600, [("hob", 1300), ("sink", 2600), ("dishwasher", 3250)], "base"),
        (2400, [("freezer", 300), ("oven", 900), ("oven_compact", 900), ("fridge", 1500)], "tall"),
        (2030, [], "tall"),
        (800, [("sink", 400)], "base"),
        (1000, [("sink", 100), ("hob", 200)], "base"),
    ],
)
def test_layout_modules_fill_the_run(width, features, tier):
    mods = layout_modules(width, features, tier)
    assert mods[0]["x0"] == pytest.approx(0)
    for a, b in itertools.pairwise(mods):
        assert b["x0"] == pytest.approx(a["x0"] + a["w"])
    assert mods[-1]["x0"] + mods[-1]["w"] == pytest.approx(width)
    assert all(50 <= m["w"] <= 3000 for m in mods)
    carried = [r for m in mods for r in m["roles"]]
    assert sorted(carried) == sorted(r for r, _ in features if r in carried)


def test_l_sofa_is_two_sofas_covering_the_l(monkeypatch):
    """Without our own model (OWN_GLBS empty / not built) an L-sofa falls back to two catalogue sofas."""
    monkeypatch.setattr(pascal, "OWN_GLBS", {})
    monkeypatch.setattr(pascal, "WALL_GLBS", {})  # optie_1 also hangs a wall TV (own wall model) since 2026-12-10
    av = apply_variant(load_variant("optie_1"))
    it = next(i for i in av.items if i.id == "L_sofa")
    scene = build_scene(av.plan, av.items, "optie_1")
    parts = [n for n in scene["nodes"].values() if n["metadata"].get("tirol_id") == "L_sofa"]
    assert sorted(p["metadata"]["part"] for p in parts) == ["main", "return"]
    rects = []
    for p in parts:
        cx, cy = to_plan([p["position"][0], p["position"][2]])
        w = p["asset"]["dimensions"][0] * p["scale"][0] * 1000
        d = p["asset"]["dimensions"][2] * p["scale"][2] * 1000
        r = math.degrees(p["rotation"][1])
        rects.append(affinity.translate(affinity.rotate(box(-w / 2, -d / 2, w / 2, d / 2), r, origin=(0, 0)), cx, cy))
    assert unary_union(rects).symmetric_difference(it.footprint).area < 1000  # < 10 cm2
    cid = parts[0]["collectionIds"][0]
    assert sorted(scene["collections"][cid]["nodeIds"]) == sorted(p["id"] for p in parts)
    assert "artifacts" not in scene["nodes"]["site_tirol-104"]["metadata"]["tirol_export"]


def test_explicit_classification_for_curtain_wall_tiles_wc_cabinet_and_glb_fallbacks(plans, monkeypatch):
    """curtain & wall_tiles are explicitly skipped, wc_wall_cabinet exports as a wall-tier cabinet at z0,
    and armchair_mani / rug_shag_pink / sofa_fat_joe_u fall back cleanly to catalogue items when GLBs are absent."""
    from tirol.design.apply import place_items
    from tirol.design.model import ItemSpec

    plan, items = plans["optie_2"]
    # the WC of optie_2 is papered/tiled with styling panels now, so add a wall_tiles item by hand
    tiles = place_items([ItemSpec(id="T_tiles", type="wall_tiles", x=3353, y=4, rotation=180, w=1120, h=2400)], plan)
    scene = build_scene(plan, [*items, *tiles], "optie_2")
    nodes = scene["nodes"]
    skipped_types = {s["type"] for s in _skipped(scene)}
    assert {"curtain", "wall_tiles"} <= skipped_types
    assert not any(n["metadata"].get("tirol_type") in ("curtain", "wall_tiles") for n in nodes.values())
    wc_cab = next(
        n for n in nodes.values() if n["type"] == "cabinet" and n["metadata"].get("tirol_id") == "I_wc_cabinet"
    )
    assert wc_cab["runTier"] == "wall" and wc_cab["position"][1] == pytest.approx(1.2)
    assert not wc_cab["withCountertop"] and not wc_cab["showPlinth"]

    monkeypatch.setattr(pascal, "OWN_GLBS", {})
    synthetic = place_items(
        [
            ItemSpec(id="T_mani", type="armchair_mani", x=1000, y=1000),
            ItemSpec(id="T_rug", type="rug_shag_pink", x=2000, y=2000),
            ItemSpec(id="T_sofa_u", type="sofa_fat_joe_u", x=3000, y=3000),
        ],
        plan,
    )
    fb_scene = build_scene(plan, synthetic, "fallback")
    fb_items = {
        n["metadata"]["tirol_id"]: n["asset"]["id"]
        for n in fb_scene["nodes"].values()
        if n["type"] == "item" and n["metadata"].get("tirol_id")
    }
    assert fb_items == {
        "T_mani": "livingroom-chair",
        "T_rug": "rectangular-carpet",
        "T_sofa_u": "sofa",
    }


# ---------------------------------------------------------------- own models (GLB artifacts)


def _write_glb(path, positions_min, positions_max, translation=(0, 0, 0)) -> bytes:
    """Minimal GLB: one mesh, one POSITION accessor with min/max, one node (binary chunk left out)."""
    gltf = {
        "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "translation": list(translation)}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
        "accessors": [{"componentType": 5126, "count": 8, "type": "VEC3",
                       "min": list(positions_min), "max": list(positions_max)}],
    }  # fmt: skip
    js = json.dumps(gltf).encode()
    js += b" " * (-len(js) % 4)
    data = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js)) + struct.pack("<II", len(js), 0x4E4F534A) + js
    path.write_bytes(data)
    return data


def test_glb_info_reads_sha_and_bbox(tmp_path):
    data = _write_glb(tmp_path / "a.glb", [-0.5, 0, -1.6], [0.5, 0.7, 1.6], translation=(0.1, 0, 0))
    info = glb_info(tmp_path / "a.glb")
    assert info["sha256"] == hashlib.sha256(data).hexdigest()
    assert info["dimensions"] == [1.0, 0.7, 3.2]
    assert info["min"] == [-0.4, 0.0, -1.6] and info["max"] == [0.6, 0.7, 1.6]


def test_own_glbs_are_built_and_sit_on_the_floor():
    for key, entry in OWN_GLBS.items():
        info = glb_info(ROOT / entry["path"])
        lib = LIBRARY[key]
        assert info["min"][1] == pytest.approx(0, abs=1e-3), key  # bottom on the floor
        assert info["dimensions"] == pytest.approx([lib.w / 1000, lib.h / 1000, lib.d / 1000], abs=0.03), key


def test_own_glb_item_replaces_the_catalogue_model():
    av = apply_variant(load_variant("optie_1"))
    scene = build_scene(av.plan, av.items, "optie_1")
    nodes = scene["nodes"]
    arts = nodes["site_tirol-104"]["metadata"]["tirol_export"]["artifacts"]
    by_path = {a["path"]: a["sha256"] for a in arts}
    used = {i.spec.type for i in av.items}
    if any(t.startswith("dining_table") for t in used):  # its chairs (generated or explicit) are the Cubu model
        used.add("dining_chair")
    own = {**OWN_GLBS, **pascal.WALL_GLBS}  # floor-standing and wall-hung own models
    assert set(by_path) == {g["path"] for k, g in own.items() if k in used}
    sofa = [n for n in nodes.values() if n["metadata"].get("tirol_id") == "L_sofa"]
    assert len(sofa) == 1 and "collection_l-sofa" not in scene.get("collections", {})  # not the two-sofa split
    n, it = sofa[0], next(i for i in av.items if i.id == "L_sofa")
    info = glb_info(ROOT / OWN_GLBS["sofa_fat_joe"]["path"])
    assert n["id"] == "item_l-sofa"
    assert (
        n["asset"]["src"] == f"artifact://{info['sha256']}" == f"artifact://{by_path[OWN_GLBS['sofa_fat_joe']['path']]}"
    )
    assert n["asset"]["source"] == "mine" and n["asset"]["dimensions"] == info["dimensions"]
    assert n["scale"] == [1.0, 1.0, 1.0]
    assert to_plan([n["position"][0], n["position"][2]]) == pytest.approx((it.spec.x, it.spec.y), abs=0.1)
    assert n["rotation"][1] == pytest.approx(yaw(it.spec.rotation))
    assert n["metadata"]["tirol_type"] == "sofa_fat_joe" and n["metadata"]["footprint_mm"]["leg"] == 1000


# ---------------------------------------------------------------- dining chairs, hanging plant


def _seat_count(it) -> int:
    return len(dining_chair_slots(it.lib.key, it.w, it.d))


def test_dining_tables_get_chairs_facing_the_table(exported):
    """Every dining table gets its chairs (count from the shared layout), in the table's collection, each one a
    catalogue dining-chair at the slot position, rotated with the table, front towards the table centre."""
    _, _, items, scene = exported
    nodes = scene["nodes"]
    for it in (i for i in items if i.lib.key.startswith("dining_table")):
        chairs = [n for n in nodes.values() if n["metadata"].get("table") == it.id]
        own = [(o.spec.x, o.spec.y) for o in items if o.lib.key == "dining_chair"]
        if has_own_chairs((it.spec.x, it.spec.y), it.w, it.d, own):
            assert chairs == [], it.id  # explicit dining_chair items (e.g. optie_1) replace the generated ones
            continue
        assert len(chairs) == _seat_count(it) > 0, it.id
        coll = scene["collections"][f"collection_{slug(it.id)}"]
        table = [n for n in nodes.values() if n["metadata"].get("tirol_id") == it.id and "seat" not in n["metadata"]]
        assert set(coll["nodeIds"]) == {n["id"] for n in chairs + table}
        for n in chairs:
            assert n["asset"]["id"] in ("dining-chair", "tirol-dining-chair") and n["collectionIds"] == [coll["id"]]
            cx, cy = to_plan([n["position"][0], n["position"][2]])
            # Pascal item front = local +z; yaw r -> front direction (sin r, cos r) in [x, z] = plan (sin r, -cos r)
            r = n["rotation"][1]
            front = (math.sin(r), -math.cos(r))
            to_table = (it.spec.x - cx, it.spec.y - cy)
            cosang = (front[0] * to_table[0] + front[1] * to_table[1]) / math.hypot(*to_table)
            assert cosang > 0.5, (it.id, n["id"], cosang)  # looks towards the table (side chairs are off-centre)
            assert math.hypot(*to_table) > min(it.w, it.d) / 2  # outside the table's inner half


def test_seat_counts():
    assert len(dining_chair_slots("dining_table_organic", 2400, 1100)) == 8  # 3 + 3 + 1 + 1
    assert len(dining_chair_slots("dining_table_4", 1400, 900)) == 4
    assert len(dining_chair_slots("dining_table_6", 1800, 900)) == 6
    assert len(dining_chair_slots("dining_table_oval", 2000, 1000)) == 8
    assert len(dining_chair_slots("dining_table_round", 1200, 1200)) == 4
    assert len(dining_chair_slots("dining_table_round_d140", 1400, 1400)) == 6
    assert dining_chair_slots("coffee_table", 1000, 600) == []


def test_explicit_chairs_at_the_table_suppress_generated_ones():
    av = apply_variant(load_variant("optie_1"))
    table = next(i for i in av.items if i.lib.key == "dining_table_organic")
    scene = pascal.Scene({"level_x": {"id": "level_x"}}, "level_x")
    near = SimpleNamespace(lib=LIBRARY["dining_chair"], spec=SimpleNamespace(x=table.spec.x + 500, y=table.spec.y))
    far = SimpleNamespace(lib=LIBRARY["dining_chair"], spec=SimpleNamespace(x=table.spec.x + 9000, y=table.spec.y))
    assert pascal.add_dining_chairs(scene, table, "t", [table, near]) == []
    assert len(pascal.add_dining_chairs(scene, table, "t", [table, far])) == 8


def test_has_own_chairs_ring():
    """The shared rule (Pascal export + both Blender paths, furniture.mark_own_chairs): a dining_chair within
    max(w, d) / 2 + 600 of the table centre seats the table itself, so it gets no automatic chairs."""
    assert has_own_chairs((0, 0), 2400, 1100, [(1700, 0)])  # 1200 + 600 = 1800 ring
    assert has_own_chairs((0, 0), 2400, 1100, [(9000, 0), (0, -800)])
    assert not has_own_chairs((0, 0), 2400, 1100, [(1900, 0)])
    assert not has_own_chairs((0, 0), 2400, 1100, [])


def test_generated_chairs_use_the_cubu_model():
    """Without explicit chairs a table's generated chairs are our own Cubu model (OWN_GLBS["dining_chair"])."""
    av = apply_variant(load_variant("optie_1"))
    table = next(i for i in av.items if i.lib.key == "dining_table_organic")
    scene = pascal.Scene({"level_x": {"id": "level_x"}}, "level_x")
    ids = pascal.add_dining_chairs(scene, table, "t", [table])
    info = glb_info(ROOT / OWN_GLBS["dining_chair"]["path"])
    assert len(ids) == 8
    for i in ids:
        n = scene.nodes[i]
        assert n["asset"]["src"] == f"artifact://{info['sha256']}" and n["asset"]["source"] == "mine"
        assert n["metadata"]["tirol_type"] == "dining_chair" and n["metadata"]["table"] == table.id


def test_hanging_plant_is_visible_and_lifted(exported):
    _, _, items, scene = exported
    for it in (i for i in items if i.lib.key == "plant_hanging"):
        (n,) = [n for n in scene["nodes"].values() if n["metadata"].get("tirol_id") == it.id]
        assert n["asset"]["id"] == "indoor-plant"
        assert to_plan([n["position"][0], n["position"][2]]) == pytest.approx((it.spec.x, it.spec.y), abs=0.1)
        top = n["position"][1] + n["scale"][1] * n["asset"]["dimensions"][1]
        assert n["position"][1] == pytest.approx((it.z0 + it.h - pascal.HANGING_POT_DROP) / 1000)
        assert it.z0 / 1000 < n["position"][1] < top <= 2.45  # between the bracket height and the ceiling
        assert not any(s["type"] == "plant_hanging" for s in _skipped(scene))
        assert it.spec.x < 600  # on the end wall of the living room
        assert it.spec.y < 5160  # in the living room (optie_2: past the chaise since 2026-12-10)


def _skipped(scene: dict) -> list[dict]:
    return scene["nodes"]["site_tirol-104"]["metadata"]["tirol_export"]["skipped"]


# ---------------------------------------------------------------- hosted items: ceiling (pendants), wall (art, TV)

HOSTED = {"pendant_light", "wall_art", "tv_wall"}


def _item_nodes(scene: dict, tirol_id: str) -> list[dict]:
    return [n for n in scene["nodes"].values() if n["type"] == "item" and n["metadata"].get("tirol_id") == tirol_id]


def test_hosted_items_are_exported_not_skipped(exported):
    _, _, items, scene = exported
    assert not HOSTED & {s["type"] for s in _skipped(scene)}
    assert not HOSTED & set(pascal.SKIPPED)
    for it in (i for i in items if i.lib.key in HOSTED):
        (n,) = _item_nodes(scene, it.id)
        assert n["metadata"]["tirol_type"] == it.lib.key


def test_pendants_hang_from_the_ceiling_of_their_room(exported):
    """A pendant is a catalogue ceiling lamp, child of the ceiling of the (smallest) room it is in, at its plan
    position in the ceiling frame; top flush with the ceiling (y = -drop), bottom at the library z0."""
    _, plan, items, scene = exported
    nodes = scene["nodes"]
    for it in (i for i in items if i.lib.key == "pendant_light"):
        (n,) = _item_nodes(scene, it.id)
        ceiling = nodes[n["parentId"]]
        assert ceiling["type"] == "ceiling" and n["id"] in ceiling["children"]
        assert n["asset"]["id"] == "ceiling-lamp" and n["asset"]["attachTo"] == "ceiling"
        rooms = [r for r in plan.rooms if Polygon(r["polygon"]).covers(Point(it.spec.x, it.spec.y))]
        room = min(rooms, key=lambda r: Polygon(r["polygon"]).area)
        assert ceiling["id"] == f"ceiling_{slug(room['id'])}" and n["metadata"]["host"] == room["id"]
        assert to_plan([n["position"][0], n["position"][2]]) == pytest.approx((it.spec.x, it.spec.y), abs=0.1)
        drop = n["scale"][1] * n["asset"]["dimensions"][1]
        assert n["position"][1] == pytest.approx(-drop, abs=1e-3)  # top on the ceiling
        assert ceiling["height"] - drop == pytest.approx(it.z0 / 1000, abs=1e-3)  # bottom at z0
        assert n["scale"][0] * n["asset"]["dimensions"][0] == pytest.approx(it.w / 1000, abs=1e-3)
        assert n["rotation"] == [0, yaw(it.spec.rotation), 0]


def _wall_frame(wall: dict, along: float, z: float) -> tuple[float, float]:
    """Wall-local (along, z = towards the wall's left) -> plan mm."""
    (sx, sz), (ex, ez) = wall["start"], wall["end"]
    length = math.dist((sx, sz), (ex, ez))
    tx, tz = (ex - sx) / length, (ez - sz) / length
    return to_plan([sx + tx * along - tz * z, sz + tz * along + tx * z])


def test_wall_items_hang_on_the_wall_face_behind_them(exported):
    """Wall art (catalogue picture) and the wall TV (own flat-panel model, no foot) are children of the wall segment
    behind them, on the face towards the room, bottom at z0, facing the item's front direction."""
    _, _, items, scene = exported
    nodes = scene["nodes"]
    for it in (i for i in items if i.lib.key in ("wall_art", "tv_wall")):
        (n,) = _item_nodes(scene, it.id)
        wall = nodes[n["parentId"]]
        assert wall["type"] == "wall" and n["id"] in wall["children"] and n["wallId"] == wall["id"]
        assert n["asset"]["attachTo"] == "wall-side"
        along, bottom, z = n["position"]
        assert abs(z) == pytest.approx(wall["thickness"] / 2)
        assert n["side"] == ("front" if z > 0 else "back")
        assert n["rotation"][1] == pytest.approx(0 if z > 0 else math.pi)
        assert n["wallT"] == pytest.approx(along / math.dist(wall["start"], wall["end"]), abs=1e-5)
        assert bottom == pytest.approx(it.z0 / 1000)
        # the back centre of the item lies on that face
        back = it.local_to_world(0, it.d / 2)
        assert _wall_frame(wall, along, z) == pytest.approx(back, abs=2)
        # it faces where the item's front faces: the wall's normal on that side = the item's front direction
        (sx, sz), (ex, ez) = wall["start"], wall["end"]
        nx, nz = -(ez - sz), ex - sx  # left normal in Pascal [x, z]
        sign = 1 if z > 0 else -1
        front_plan = (math.sin(math.radians(it.spec.rotation)), -math.cos(math.radians(it.spec.rotation)))
        front_pascal = (front_plan[0], -front_plan[1])
        assert sign * (nx * front_pascal[0] + nz * front_pascal[1]) / math.hypot(nx, nz) > 0.99
        if it.lib.key == "tv_wall":
            assert n["asset"]["src"].startswith("artifact://") and n["asset"]["source"] == "mine"
            arts = scene["nodes"]["site_tirol-104"]["metadata"]["tirol_export"]["artifacts"]
            assert {
                "sha256": n["asset"]["src"].removeprefix("artifact://"),
                "path": "assets/furniture/tv_wall.glb",
            } in arts
        else:
            assert n["asset"]["id"] == "picture"


def test_hosted_items_in_the_variants(plans):
    """optie_2/3 have wall art, a wall TV and the pebble wall lights on the pier (2026-12-11); no pendants since
    2026-12-08: all exported, none skipped."""
    expected = (HOSTED - {"pendant_light"}) | {"wall_light"}
    for name in ("optie_2", "optie_3"):
        plan, items = plans[name]
        scene = build_scene(plan, items, name)
        hosted = [n for n in scene["nodes"].values() if n["type"] == "item" and n["asset"].get("attachTo")]
        assert {n["metadata"]["tirol_type"] for n in hosted} == expected, name


def test_wall_item_without_a_wall_in_reach_is_skipped(plans):
    plan, items = plans["optie_2"]
    art = next(i for i in items if i.lib.key == "wall_art")
    moved = SimpleNamespace(**{k: getattr(art, k) for k in ("id", "lib", "w", "h", "d", "z0")},
                            spec=SimpleNamespace(**{**vars(art.spec), "x": 1500.0, "y": 2500.0}))  # fmt: skip
    moved.local_to_world = lambda lx, ly: (1500.0 + lx, 2500.0 + ly)
    scene = build_scene(plan, [moved], "t")
    assert _item_nodes(scene, art.id) == []
    (skip,) = [s for s in _skipped(scene) if s["id"] == art.id]
    assert skip["type"] == "wall_art" and "no wall face" in skip["reason"]


def test_tv_wall_glb_matches_its_generator():
    from tirol.glb import MODELS

    for rel, make in MODELS.items():
        assert (ROOT / rel).read_bytes() == make(), f"{rel} is stale: run `uv run python -m tirol.glb`"
    info = glb_info(ROOT / pascal.WALL_GLBS["tv_wall"]["path"])
    lib = LIBRARY["tv_wall"]
    assert info["dimensions"] == pytest.approx([lib.w / 1000, lib.h / 1000, lib.d / 1000])
    assert info["min"][1] == 0 and info["min"][2] == 0  # bottom of its back at the origin (the wall face)


def test_glb_guards_and_main_creates_parent_dir(tmp_path, monkeypatch):
    from tirol import glb as glb_mod
    from tirol import plan as plan_mod

    assert glb_mod.glb_info is glb_info

    with pytest.raises(ValueError, match="requires at least one box"):
        glb_mod.boxes_glb([])

    with pytest.raises(ValueError, match="lo .* must be <= hi"):
        glb_mod.Box("bad", (1.0, 0.0, 0.0), (0.5, 1.0, 1.0), (0.5, 0.5, 0.5))

    with pytest.raises(ValueError, match="not a glTF 2.0 binary"):
        bad = tmp_path / "short.glb"
        bad.write_bytes(b"short")
        glb_mod.glb_info(bad)

    box_bytes = glb_mod.boxes_glb([glb_mod.Box("unit", (0.0, 0.0, 0.0), (1.0, 2.0, 0.5), (0.2, 0.3, 0.4))])
    unit_path = tmp_path / "unit.glb"
    unit_path.write_bytes(box_bytes)
    assert glb_mod.glb_info(unit_path)["dimensions"] == [1.0, 2.0, 0.5]

    monkeypatch.setattr(plan_mod, "ROOT", tmp_path)
    monkeypatch.setattr(glb_mod, "MODELS", {"nested/dir/model.glb": lambda: box_bytes})
    glb_mod.main()
    assert (tmp_path / "nested/dir/model.glb").read_bytes() == box_bytes


# ---------------------------------------------------------------- structure


def test_scene_structure(exported):
    name, _, _, scene = exported
    nodes = scene["nodes"]
    assert scene["rootNodeIds"] == ["site_tirol-104"]
    for nid_, n in nodes.items():
        assert n["id"] == nid_ and nid_.startswith({"stair-segment": "sseg"}.get(n["type"], n["type"]) + "_"), nid_
        assert " · " in n.get("name", " · ") or n["type"] in ("site", "building", "level")
        if n["parentId"] is not None:
            assert nid_ in nodes[n["parentId"]]["children"]
        for c in n.get("children", []):
            assert nodes[c]["parentId"] == nid_
        if n["type"] not in ("site", "building", "level"):
            assert n["metadata"]["tirol_id"]
    meta = nodes["site_tirol-104"]["metadata"]["tirol_export"]
    assert meta["plan"] == name and meta["pascal_core_version"] == PASCAL_CORE_VERSION


def _slab_polygon(n: dict) -> Polygon:
    return Polygon([to_plan(p) for p in n["polygon"]], [[to_plan(p) for p in h] for h in n["holes"]])


def test_floor_slabs_cover_every_room_once(exported):
    """One floor slab per room (cut where rooms overlap): together they cover the rooms, without double tops."""
    _, plan, _, scene = exported
    slabs = [n for n in scene["nodes"].values() if n["type"] == "slab"]
    zones = {n["id"] for n in scene["nodes"].values() if n["type"] == "zone"}
    assert {z for s in slabs for z in s["zoneIds"]} == zones
    polys = [_slab_polygon(s) for s in slabs]
    assert all(p.is_valid for p in polys)
    for a, b in itertools.combinations(polys, 2):
        assert a.intersection(b).area < 1e4  # < 0.01 m2
    rooms = unary_union([room_polygon(r) for r in plan.rooms])
    assert unary_union(polys).symmetric_difference(rooms).area < 5e4  # < 0.05 m2 (simplify / sliver tolerance)
    for s in slabs:
        assert s["parentId"] == "level_ground" and s["elevation"] >= 0 and s["thickness"] > 0


@pytest.mark.parametrize(("garden", "north_deg"), [(0, 0), (90, 270), (180, 180), (270, 90), (78, 282)])
def test_north_rotation_is_clockwise_from_plan_up(garden, north_deg):
    """Pascal northRotation = true north, clockwise from plan up (= plan +y, the garden)."""
    assert math.degrees(north_rotation(garden)) == pytest.approx(north_deg)
    # rotating the garden direction (plan up, bearing `garden`) clockwise by north_deg lands on north (bearing 0)
    assert (garden + north_deg) % 360 == 0


def test_site_carries_the_plan_bearing(exported):
    _, plan, _, scene = exported
    site = scene["nodes"]["site_tirol-104"]
    assert site["northRotation"] == north_rotation(plan.garden_azimuth_deg)
    assert site["metadata"]["tirol_export"]["garden_azimuth_deg"] == plan.garden_azimuth_deg


def test_cabinet_runs_follow_pascal_rules(exported):
    """CabinetNode / CabinetModuleNode ranges (core schema) and validateCabinetRun (nodes/cabinet/validation.ts):
    tiers match, modules are contiguous along the run without overlaps."""
    _, _, _, scene = exported
    nodes = scene["nodes"]
    for run in (n for n in nodes.values() if n["type"] == "cabinet"):
        assert 0.05 <= run["width"] <= 3 and 0.3 <= run["depth"] <= 1.2 and 0.4 <= run["carcassHeight"] <= 2.4
        mods = sorted((nodes[c] for c in run["children"]), key=lambda m: m["position"][0])
        assert mods
        for mod in mods:
            assert 0.05 <= mod["width"] <= 3 and 0.4 <= mod["carcassHeight"] <= 2.4
            assert (mod["cabinetType"] == "tall") == (run["runTier"] == "tall")
        for a, b in itertools.pairwise(mods):
            gap = (b["position"][0] - b["width"] / 2) - (a["position"][0] + a["width"] / 2)
            assert abs(gap) <= 1e-4, (run["id"], a["id"], b["id"])


# ---------------------------------------------------------------- finishes (style) + glass doors

# the openings that must be glass doors per plan: garden doors in the extension rear glazing + the hall door
GLASS_DOORS = {
    # 2026-12-19: the trapkast door O_stair_kast (base plan, every option) has the same fluted_oak leaf
    "current": {"O_dining_doors", "O_kitchen_doors", "O_stair_kast"},
    # 2026-12-08: optie_1 glass wall removed; optie_1-3 hall back to the 1985 drawing; 2026-12-10: its hall door
    # is an oak door with a fluted glass panel (leaf "fluted_oak"), glazed in Pascal like a glass door
    "optie_1": {"O_dining_doors", "O_kitchen_doors", "O_living_hall_1985", "O_stair_kast"},
    "optie_2": {"O_dining_doors", "O_kitchen_doors", "O_living_hall_1985", "O_stair_kast"},
    "optie_3": {"O_dining_doors", "O_kitchen_doors", "O_living_hall_1985", "O_stair_kast"},
    "optie_4": {"O_dining_doors", "O_kitchen_doors", "O_living_hall", "O_stair_kast"},
}


def test_finish_comes_from_the_style_profile():
    style = json.loads((ROOT / "model/styles/tirol_main.json").read_text())["materials"]
    f = pascal.Finish.from_style()
    assert f.style == pascal.DEFAULT_STYLE == "tirol_main"
    assert f.wall == style["walls"]["color"].lower()
    assert f.joinery == style["window_frames"]["color"].lower()


def _luminance(hex_colour: str) -> float:
    r, g, b = (int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def test_walls_and_frames_are_painted_from_the_style(exported):
    _, _, _, scene = exported
    f = pascal.Finish.from_style()
    assert _luminance(f.joinery) > 0.7  # frames light, explicitly not Pascal's dark default
    nodes = scene["nodes"].values()
    for w in (n for n in nodes if n["type"] == "wall"):
        sides = {"a": w["frontSide"], "b": w["backSide"]}
        assert "interior" in sides.values(), w["id"]  # every wall borders the house on at least one side
        accent = w["metadata"].get("accent") or {}  # variant walls_paint faces carry their own colour
        want = {face: f.wall for face, s in sides.items() if s == "interior"} | accent
        assert w.get("slots", {}) == want, w["id"]
    for o in (n for n in nodes if n["type"] in ("door", "window") and n.get("openingKind") != "opening"):
        oak = o["metadata"].get("leaf") == "fluted_oak"  # oak door: frame and casing in oak, not the joinery colour
        want = pascal.FLUTED_OAK_COLOUR if oak else f.joinery
        assert o["slots"]["frame"] == o["slots"]["casing-a"] == o["slots"]["casing-b"] == want, o["id"]
    assert scene["nodes"]["site_tirol-104"]["metadata"]["tirol_export"]["style"]["name"] == f.style


def test_facade_faces_outside_are_exterior(plans):
    """The garden-side face of the extension rear facade lies outside the footprint, its living side inside."""
    plan, items = plans["current"]
    nodes = build_scene(plan, items, "current")["nodes"]
    w = next(n for n in nodes.values() if n["type"] == "wall" and n["metadata"]["tirol_id"] == "X_rear_dining")
    assert sorted([w["frontSide"], w["backSide"]]) == ["exterior", "interior"]


@pytest.mark.parametrize("name", sorted(GLASS_DOORS))
def test_glass_doors_are_glazed(name, plans):
    if name in plans:
        plan, items = plans[name]
    else:
        av = apply_variant(load_variant(name))
        plan, items = av.plan, av.items
    nodes = build_scene(plan, items, name)["nodes"].values()
    glass = {n["metadata"]["tirol_id"] for n in nodes if n["type"] == "door" and n.get("segments")}
    assert glass == GLASS_DOORS[name]
    for n in nodes:
        if n["type"] == "door" and n["metadata"]["tirol_id"] in glass:
            assert [s["type"] for s in n["segments"]] == ["glass"] and n["segments"][0]["heightRatio"] == 1
            assert n["metadata"]["leaf"] in ("glass", "fluted_oak")


def test_doors_in_glass_walls_are_glass_in_the_data():
    """A door in a glass partition (a wall with floor-to-ceiling windows) is glass in Blender; the data must say
    so (leaf "glass"), so Pascal and Blender agree without guessing from ids or wall types."""
    for name in ["current", *list_variants()]:
        plan = Plan.load() if name == "current" else apply_variant(load_variant(name)).plan
        glass_walls = {
            o["wall"] for o in plan.openings
            if o["kind"] == "window" and o.get("sill", 0) <= 0 and plan.wall(o["wall"])["thickness"] < 120
        }  # fmt: skip
        for o in plan.openings:
            if o["kind"] == "door" and o["wall"] in glass_walls:
                assert o.get("leaf") == "glass", (name, o["id"])


def test_export_is_deterministic(tmp_path):
    av = apply_variant(load_variant("optie_1"))
    a = write_scene(av.plan, av.items, "optie_1", tmp_path / "a.json").read_text()
    b = write_scene(av.plan, av.items, "optie_1", tmp_path / "b.json").read_text()
    assert a == b
    json.loads(a)


# ---------------------------------------------------------------- Pascal's own schemas (optional)


@pytest.mark.skipif(pascal_validate.skip_reason() is not None, reason="node / @pascal-app/core not available")
def test_nodes_validate_against_pascal_core(tmp_path, plans):
    files = [write_scene(plan, items, name, tmp_path / f"{name}.json") for name, (plan, items) in plans.items()]
    report = pascal_validate.validate_files(files, pascal_validate.core_dir())
    assert report["pascalCoreVersion"] == PASCAL_CORE_VERSION
    assert not pascal_validate.scene_problems(report)


@pytest.mark.parametrize("grow", ["left", "right"])
def test_centreline_is_half_thickness_from_face(grow):
    path = [[0, 0], [1000, 0], [1000, 800], [1600, 1400]]
    cl = centreline(path, 200, grow)
    for i in range(len(path) - 1):  # each centreline segment runs parallel to its face segment at 100 mm
        face_line = LineString([path[i], path[i + 1]])
        p, q = LineString([cl[i], cl[i + 1]]).boundary.geoms
        (fx1, fy1), (fx2, fy2) = path[i], path[i + 1]
        for pt in (p, q):  # distance to the infinite face line
            cross = (fx2 - fx1) * (pt.y - fy1) - (fy2 - fy1) * (pt.x - fx1)
            assert abs(cross) / face_line.length == pytest.approx(100, abs=0.01)
    side = 1 if grow == "left" else -1
    assert cl[0][1] == pytest.approx(100 * side)
