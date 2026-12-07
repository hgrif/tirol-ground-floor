"""Pascal Editor export: coordinate mapping, wall handedness, item/cabinet placement and scene structure.

The schema check against Pascal's own zod schemas needs Node + `@pascal-app/core` installed outside the repo
(docs/tools/pascal_editor.md); it runs when PASCAL_CORE_DIR points at that package and is skipped otherwise.
"""

from __future__ import annotations

import itertools
import json
import math
import os
import shutil
import subprocess

import numpy as np
import pytest
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from tirol.design.apply import apply_variant, base_items, list_variants, load_variant
from tirol.export import opening_boxes
from tirol.pascal import (
    PASCAL_CORE_VERSION,
    build_scene,
    layout_modules,
    local_to_pascal,
    north_rotation,
    opening_segment,
    to_pascal,
    wall_lines,
    write_scene,
    yaw,
)
from tirol.plan import ROOT, Plan, room_polygon, wall_solid

VARIANTS = [n for n in list_variants() if n != "optie_4"]  # optie_4 is paused (not exported)


def _plans():
    plan = Plan.load()
    yield "current", plan, base_items(plan)
    for name in VARIANTS:
        av = apply_variant(load_variant(name))
        yield name, av.plan, av.items


PLANS = {name: (plan, items) for name, plan, items in _plans()}


@pytest.fixture(scope="module", params=sorted(PLANS))
def exported(request):
    plan, items = PLANS[request.param]
    return request.param, plan, items, build_scene(plan, items, request.param)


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
    ours = unary_union([wall_solid(w) for w in plan.walls])
    theirs = unary_union(quads)
    t_max = max(w["thickness"] for w in plan.walls)
    bends = sum((len(w["path"]) - 2) * w["thickness"] ** 2 for w in plan.walls)
    # excess = the outer corner squares a snapped L now fills: right at our walls, never out in a room
    excess = theirs.difference(ours)
    assert excess.difference(ours.buffer(t_max, join_style="mitre")).area <= 1
    assert excess.area <= 2 * len(walls) * t_max**2
    assert ours.difference(theirs).area <= bends + 1


PASCAL_JUNCTION_MM = 80  # core lib/room-graph WALL_JUNCTION_TOLERANCE (0.08 m)


def test_wall_ends_are_joined(exported):
    """A wall end inside another wall's body ends on some other wall's centreline (Pascal: joined), unless the two
    walls run in line (a parallel continuation, which Pascal cannot join either)."""
    _, plan, _, _ = exported
    lines = wall_lines(plan)
    for ln in lines:
        ux, uy = ln.end[0] - ln.start[0], ln.end[1] - ln.start[1]
        last = len(ln.wall["path"]) - 2
        if ln.unsnapped:  # a pillar shorter than the walls it meets is kept as drawn, inside their bodies
            continue
        free = ([Point(ln.start)] if ln.i == 0 else []) + ([Point(ln.end)] if ln.i == last else [])
        for e in free:  # bends inside one wall are joined by construction
            others = [o for o in lines if o.wall is not ln.wall]
            if any(LineString([o.start, o.end]).distance(e) <= PASCAL_JUNCTION_MM for o in others):
                continue
            for o in others:
                seg = LineString([o.start, o.end])
                if seg.buffer(o.wall["thickness"] / 2, cap_style="flat").distance(e) < 1:
                    ox, oy = o.end[0] - o.start[0], o.end[1] - o.start[1]
                    sin = abs(ux * oy - uy * ox) / math.hypot(ox, oy) / math.hypot(ux, uy)
                    assert sin < 0.2, (ln.wall["id"], ln.i, o.wall["id"], e)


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
            if n["metadata"].get("part"):  # L-sofa parts: checked separately
                continue
            if n["metadata"].get("run_part") or n["metadata"].get("back_mm"):  # split / back runs: own test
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


def test_l_sofa_is_two_sofas_covering_the_l():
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


# ---------------------------------------------------------------- structure


def test_scene_structure(exported):
    name, _, _, scene = exported
    nodes = scene["nodes"]
    assert scene["rootNodeIds"] == ["site_tirol-104"]
    for nid_, n in nodes.items():
        assert n["id"] == nid_ and nid_.startswith(n["type"] + "_"), nid_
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


def test_export_is_deterministic(tmp_path):
    av = apply_variant(load_variant("optie_1"))
    a = write_scene(av.plan, av.items, "optie_1", tmp_path / "a.json").read_text()
    b = write_scene(av.plan, av.items, "optie_1", tmp_path / "b.json").read_text()
    assert a == b
    json.loads(a)


# ---------------------------------------------------------------- Pascal's own schemas (optional)

CORE_DIR = os.environ.get("PASCAL_CORE_DIR")


@pytest.mark.skipif(not (CORE_DIR and shutil.which("node")), reason="PASCAL_CORE_DIR / node not available")
def test_nodes_validate_against_pascal_core(tmp_path):
    files = []
    for name, (plan, items) in PLANS.items():
        files.append(str(write_scene(plan, items, name, tmp_path / f"{name}.json")))
    res = subprocess.run(
        ["node", str(ROOT / "scripts/pascal/validate_scene.mjs"), *files],
        capture_output=True, text=True, env={**os.environ, "PASCAL_CORE_DIR": CORE_DIR}, check=False,
    )  # fmt: skip
    report = json.loads(res.stdout)
    bad = {f: (r["nodeIssues"], r["loadBuild"]["errors"]) for f, r in report["files"].items() if not r["ok"]}
    assert res.returncode == 0 and not bad, bad
