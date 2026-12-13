from __future__ import annotations

import pytest

from tirol.design.apply import apply_variant
from tirol.design.checks import Finding, Report
from tirol.design.model import Variant
from tirol.design.render_plan import render_variant_plan

KITCHEN = [[-2427, 5100], [-371, 5100], [-371, 8650], [5180, 8650], [5180, 10820], [650, 10820], [610, 11530],
           [30, 13320], [-1640, 14340], [-2600, 14450], [-3953, 14287]]  # fmt: skip

SAMPLE = {
    "name": "test_render_sample",
    "title": "Test variant: bathroom in the storage, open kitchen",
    "status": "draft",
    "walls_remove": ["X_berging_kitchen"],
    "walls_add": [
        {"id": "N_bath", "path": [[-371, 5000], [-2410, 5000]], "thickness": 100, "grow": "right"},
    ],
    "openings_add": [
        {"id": "N_bath_door", "wall": "N_bath", "kind": "door", "x_range": [-1350, -600],
         "swing": {"into": "left", "hinge": "start"}},
    ],
    "openings_modify": [{"id": "O_living_hall", "swing": {"into": "left", "hinge": "end"}}],
    "rooms_remove": ["R_storage", "R_kitchen_dining"],
    "rooms_add": [
        {"id": "N_bathroom", "name_en": "Bathroom", "zone": "bathroom",
         "polygon": [[-1993, 2491], [-371, 2491], [-371, 4900], [-2392, 4900]]},
        {"id": "N_kitchen", "name_en": "Kitchen + dining", "zone": "kitchen_dining", "polygon": KITCHEN},
    ],
    "items": [
        {"id": "kr", "type": "kitchen_run", "x": -681, "y": 6500, "rotation": 270, "w": 2400,
         "features": [{"role": "sink", "offset": 600}, {"role": "hob", "offset": 1800}]},
        {"id": "fr", "type": "fridge_tall", "x": -681, "y": 8000, "rotation": 270},
        {"id": "isl", "type": "kitchen_island", "x": -1700, "y": 10000, "rotation": 0, "w": 1800},
        {"id": "tbl", "type": "dining_table_6", "x": 2700, "y": 9700, "rotation": 0},
        {"id": "sofa", "type": "sofa_3", "x": 475, "y": 4500, "rotation": 90},
        {"id": "ct", "type": "coffee_table", "x": 1500, "y": 4500, "rotation": 90},
        {"id": "wc", "type": "toilet_wall_hung", "x": -1500, "y": 2761, "rotation": 180},
        {"id": "sh", "type": "shower", "x": -821, "y": 2941, "rotation": 180},
        {"id": "wb", "type": "washbasin", "x": -1700, "y": 4670, "rotation": 0},
    ],
}  # fmt: skip


def sample_variant(**overrides) -> Variant:
    return Variant.model_validate({**SAMPLE, **overrides})


def sample_report() -> Report:
    return Report(
        variant="test_render_sample",
        findings=[
            Finding("walkways", "error", "Island front clearance overlaps the dining table", ["isl", "tbl"],
                    (-1700, 9200)),
            Finding("soil_stack", "warning", "Kitchen sink is 5.2 m from the soil stack " + "x" * 200, ["kr"],
                    (-681, 5900)),
            Finding("sanitary", "info", "Bathroom area 4.4 m2", ["N_bathroom"], None),
        ],
    )  # fmt: skip


@pytest.mark.parametrize("with_report", [False, True])
def test_render_writes_png(tmp_path, with_report):
    av = apply_variant(sample_variant())
    out = render_variant_plan(av, sample_report() if with_report else None, out=tmp_path / "plan.png")
    assert out.exists() and out.stat().st_size > 10_000
    assert (tmp_path / "compare.png").stat().st_size > 10_000


def test_render_without_items_or_changes(tmp_path):
    v = Variant.model_validate({"name": "empty", "title": "EXAMPLE empty", "status": "example"})
    out = render_variant_plan(apply_variant(v), Report(variant="empty"), out=tmp_path / "plan.png")
    assert out.stat().st_size > 10_000


def test_wall_state_and_summary_banner_colour():
    from tirol.design.render_plan import _banner_colour
    from tirol.plan import Plan
    from tirol.render_common import wall_state

    plan = Plan.load()
    # W_front and W_rear_orig carry descriptive load_bearing strings -> load_bearing, matching checks & DXF
    assert wall_state(plan.wall("W_front")) == "load_bearing"
    assert wall_state(plan.wall("W_rear_orig")) == "load_bearing"
    assert wall_state({"id": "W_u", "load_bearing": "unknown"}) == "uncertain"
    assert wall_state({"id": "W_p", "load_bearing": False}) == "partition"
    assert wall_state({"id": "W_n", "load_bearing": False}, {"W_n"}) == "added"

    # Info-only report turns green (#dcfce7), warning turns yellow, error turns red
    info_only = Report(variant="v", findings=[Finding("floor", "info", "all good")])
    warn_rep = Report(variant="v", findings=[Finding("kitchen", "warning", "tight"), Finding("floor", "info", "ok")])
    err_rep = Report(variant="v", findings=[Finding("items", "error", "clash")])
    assert _banner_colour(info_only) == "#dcfce7"
    assert _banner_colour(warn_rep) == "#fef3c7"
    assert _banner_colour(err_rep) == "#fee2e2"


def test_no_private_cross_package_imports_in_render_and_lighting():
    import ast

    from tirol.plan import ROOT

    targets = [
        ROOT / "src/tirol/render.py",
        ROOT / "src/tirol/design/render_plan.py",
        ROOT / "src/tirol/lighting/render.py",
        ROOT / "src/tirol/lighting/dxf.py",
    ]
    for path in targets:
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("tirol."):
                priv = [a.name for a in node.names if a.name.startswith("_")]
                assert not priv, f"{path.name} has private cross-imports from {node.module}: {priv}"
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "cad":
                assert not node.attr.startswith("_"), f"{path.name} calls private cad.{node.attr}"
