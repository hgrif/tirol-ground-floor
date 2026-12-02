from tirol.export import export_geometry, opening_boxes
from tirol.plan import Plan, footprint, room_table
from tirol.validate import validate


def test_plan_validates():
    assert validate(Plan.load()) == []


def test_original_house_matches_1985_drawing():
    rows = {r["id"]: r for r in room_table(Plan.load())}
    assert rows["R_living"]["bbox_w_m"] == 5.2
    assert rows["R_living"]["bbox_d_m"] == 8.4


def test_every_opening_resolves():
    plan = Plan.load()
    assert len(opening_boxes(plan)) == len(plan.openings)


def test_footprint_plausible():
    area = footprint(Plan.load()).area / 1e6
    assert 95 < area < 120


def test_geometry_export_roundtrip():
    geo = export_geometry(Plan.load())
    assert {"walls", "rooms", "openings", "footprint"} <= geo.keys()
