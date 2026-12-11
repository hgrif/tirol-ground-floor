import pytest

from tirol.export import export_geometry, opening_boxes
from tirol.plan import Plan, footprint, room_table
from tirol.validate import validate


def test_plan_validates():
    assert validate(Plan.load()) == []


def test_original_house_matches_1985_drawing():
    rows = {r["id"]: r for r in room_table(Plan.load())}
    # site-measured (2026-12-10: 5201 x 8414) within 2 cm of the 1985 drawing's 5200 x 8400
    assert rows["R_living"]["bbox_w_m"] == pytest.approx(5.2, abs=0.02)
    assert rows["R_living"]["bbox_d_m"] == pytest.approx(8.4, abs=0.02)


def test_every_opening_resolves():
    plan = Plan.load()
    assert len(opening_boxes(plan)) == len(plan.openings)


def test_footprint_plausible():
    area = footprint(Plan.load()).area / 1e6
    assert 95 < area < 120


def test_geometry_export_roundtrip():
    geo = export_geometry(Plan.load())
    assert {"walls", "rooms", "openings", "footprint"} <= geo.keys()


def test_site_bearing_is_data_and_reaches_geometry():
    plan = Plan.load()
    assert 0 <= plan.garden_azimuth_deg < 360 and plan.site["source"]
    assert export_geometry(plan, out=None)["site"]["garden_azimuth_deg"] == plan.garden_azimuth_deg
    bad = Plan({**plan.raw, "site": {"garden_azimuth_deg": 400, "confidence": "guess"}})
    issues = " ".join(validate(bad))
    assert "garden_azimuth_deg" in issues and "site.confidence" in issues and "no source" in issues
