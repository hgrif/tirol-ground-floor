"""Stair layout (tirol.stair) shared by the Pascal export and the Blender build (geometry.json)."""

from __future__ import annotations

import math

import pytest
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from tirol.design.apply import apply_variant, base_items, list_variants, load_variant
from tirol.export import export_geometry
from tirol.pascal import build_scene
from tirol.plan import Plan
from tirol.stair import stair_layout

PLANS = {"current": (Plan.load(), None)}
for _name in list_variants():
    _av = apply_variant(load_variant(_name))
    PLANS[_name] = (_av.plan, _av.items)


def _fixture(plan: Plan) -> dict:
    return next(f for f in plan.fixtures if f["id"] == "F_stair")


def _rotate_xz(x: float, z: float, a: float) -> tuple[float, float]:
    """Pascal's stair-frame rotation (core/dist/systems/stair/stair-footprint.js: rotateXZ)."""
    return x * math.cos(a) + z * math.sin(a), -x * math.sin(a) + z * math.cos(a)


def test_plan_stair_data_is_m22():
    f = _fixture(Plan.load())
    assert (f["risers"], f["turn"], f["turn_steps"]) == (13, "left", 5)


def test_layout_risers_turn_and_storey():
    plan = Plan.load()
    lay = stair_layout(_fixture(plan), plan.raw["levels"])
    assert lay["risers"] == len(lay["steps"]) == 13
    assert (lay["straight_steps"], lay["turn_steps"]) == (8, 5)
    assert lay["storey"] == 2700
    tops = [s["elevation"] for s in lay["steps"]]
    assert tops[-1] == pytest.approx(2700)  # the last tread is the first-floor level
    assert all(b - a == pytest.approx(2700 / 13, abs=0.01) for a, b in zip([0] + tops, tops))
    assert lay["exit_dir"] == [-1.0, 0.0]  # turns left walking +y: out through the living-room side


def test_steps_tile_the_footprint_box():
    plan = Plan.load()
    lay = stair_layout(_fixture(plan), plan.raw["levels"])
    x0, y0, x1, y1 = lay["box"]
    polys = [Polygon(s["polygon"]) for s in lay["steps"]]
    assert all(p.is_valid and p.area > 1000 for p in polys)
    union = unary_union(polys)
    assert union.symmetric_difference(box(x0, y0, x1, y1)).area < 1.0
    assert sum(p.area for p in polys) == pytest.approx(union.area, rel=1e-6)  # no overlaps
    # the fan pivots on the left (turn) side of the walking direction
    winder = polys[8:]
    assert all(Polygon(s["front"] + [[x0, 4160]]).bounds[0] <= x0 + 1e-6 for s in lay["steps"][8:])
    assert min(p.bounds[1] for p in winder) == pytest.approx(y1 - lay["width"])


def test_straight_stair_without_turn():
    f = dict(_fixture(Plan.load()), turn_steps=0)
    lay = stair_layout(f, {"first_floor_finish": 2700})
    assert lay["turn"] is None and lay["straight_steps"] == 13 and lay["exit_dir"] == [0.0, 1.0]
    assert stair_layout({"id": "F_x", "kind": "ceiling_koof", "polygon": []}, None) is None


@pytest.mark.parametrize("name", sorted(PLANS))
def test_geometry_json_carries_the_layout(name):
    plan, _ = PLANS[name]
    geo = export_geometry(plan, out=None)
    stair = next(f for f in geo["fixtures"] if f["id"] == "F_stair")
    assert stair["stair"]["risers"] == 13 and len(stair["stair"]["steps"]) == 13
    assert all("stair" not in f for f in geo["fixtures"] if f["id"] != "F_stair")


@pytest.mark.parametrize("name", sorted(PLANS))
def test_pascal_scene_has_a_native_stair(name):
    plan, items = PLANS[name]
    scene = build_scene(plan, items if items is not None else base_items(plan), name)
    nodes = scene["nodes"]
    stairs = [n for n in nodes.values() if n["type"] == "stair"]
    assert len(stairs) == 1
    st = stairs[0]
    segs = [nodes[c] for c in st["children"]]
    assert [s["type"] for s in segs] == ["stair-segment"] * 2
    assert sum(s["stepCount"] for s in segs) == st["stepCount"] == 13
    assert sum(s["height"] for s in segs) == pytest.approx(st["totalRise"], abs=1e-4) == pytest.approx(2.7)
    assert [s["stepCount"] for s in segs] == [8, 5]
    # footprint box: starts at the front edge (y0, site-measured ≈ 2819) in the middle of the width, towards +y
    xs = [p[0] for p in next(f for f in plan.raw["fixtures"] if f["id"] == "F_stair")["polygon"]]
    ys = [p[1] for p in next(f for f in plan.raw["fixtures"] if f["id"] == "F_stair")["polygon"]]
    expected = [round((min(xs) + max(xs)) / 2000, 3), 0, -round(min(ys) / 1000, 3)]
    assert st["position"] == pytest.approx(expected, abs=0.002)
    assert st["rotation"] == pytest.approx(math.pi, abs=1e-5)
    assert segs[0]["length"] + segs[1]["length"] == pytest.approx((max(ys) - min(ys)) / 1000, abs=0.002)
    # plan-left turn: Pascal's winder exit lies on the living-room side (plan x below the stair's centre line)
    winder = segs[1]["winder"]
    sign = -1 if winder["turn"] == "left" else 1
    wx, _ = _rotate_xz(sign * segs[1]["width"] / 2, 0, st["rotation"])
    assert st["position"][0] + wx < st["position"][0]
    skipped = {
        s["id"]
        for s in nodes[next(i for i, n in nodes.items() if n["type"] == "site")]["metadata"]["tirol_export"]["skipped"]
    }
    assert "F_stair" not in skipped and "F_wc_ceiling_koof" in skipped
