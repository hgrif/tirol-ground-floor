import copy

import pytest

from tirol.design.apply import apply_variant, list_variants, load_variant
from tirol.export import export_geometry, opening_boxes
from tirol.plan import Plan, footprint, room_table
from tirol.render import _default_title, _plan_dimensions, render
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
    boxes = opening_boxes(plan)
    assert len(boxes) == len(plan.openings)
    by_id = {o["id"]: o["wall"] for o in plan.openings}
    assert all(b["wall"] == by_id[b["id"]] for b in boxes)


def test_footprint_plausible():
    area = footprint(Plan.load()).area / 1e6
    assert 95 < area < 120


def test_geometry_export_roundtrip():
    geo = export_geometry(Plan.load(), out=None)
    assert {"walls", "rooms", "openings", "footprint"} <= geo.keys()
    assert all("wall" in o for o in geo["openings"])


def test_site_bearing_is_data_and_reaches_geometry():
    plan = Plan.load()
    assert 0 <= plan.garden_azimuth_deg < 360 and plan.site["source"]
    assert export_geometry(plan, out=None)["site"]["garden_azimuth_deg"] == plan.garden_azimuth_deg
    bad = Plan({**plan.raw, "site": {"garden_azimuth_deg": 400, "confidence": "guess"}})
    issues = " ".join(validate(bad))
    assert "garden_azimuth_deg" in issues and "site.confidence" in issues and "no source" in issues


def test_validate_opening_height_bounds():
    base = Plan.load().raw

    # Negative sill
    raw_neg_sill = copy.deepcopy(base)
    raw_neg_sill["openings"][0]["sill"] = -10
    assert any("sill -10 < 0" in i for i in validate(Plan(raw_neg_sill)))

    # Non-positive height
    raw_zero_h = copy.deepcopy(base)
    raw_zero_h["openings"][0]["height"] = 0
    assert any("height 0 <= 0" in i for i in validate(Plan(raw_zero_h)))

    # sill + height exceeds wall height
    raw_tall = copy.deepcopy(base)
    o = next(o for o in raw_tall["openings"] if o["id"] == "O_toilet")
    o["height"] = 2500  # W_toilet is 2471
    assert any("O_toilet" in i and "exceeds wall W_toilet height 2471" in i for i in validate(Plan(raw_tall)))

    # Exact fit (sill + height == wall height) is valid
    raw_exact = copy.deepcopy(base)
    o = next(o for o in raw_exact["openings"] if o["id"] == "O_toilet")
    o["sill"] = 0
    o["height"] = 2471
    assert validate(Plan(raw_exact)) == []


@pytest.mark.parametrize("name", list_variants())
def test_all_variants_pass_opening_height_validation(name):
    av = apply_variant(load_variant(name))
    assert validate(av.plan, check_1985=False) == []


def test_render_dynamic_dimensions_and_title(tmp_path):
    plan = Plan.load()
    title = _default_title(plan)
    assert "v0.2.0" in title
    assert "site readings" in title

    dims = {text for _, _, _, text, _ in _plan_dimensions(plan)}
    assert "5202 (site)" in dims
    assert "8410 (site)" in dims
    assert "2170 (site)" in dims
    assert "≈4530 (Funda)" in dims
    assert "≈1605 (Funda)" in dims

    # Mutating plan geometry dynamically changes rendered dimension labels
    raw2 = copy.deepcopy(plan.raw)
    party = next(w for w in raw2["walls"] if w["id"] == "W_party")
    party["path"][0][0] = 5250
    party["path"][1][0] = 5250
    dims2 = {text for _, _, _, text, _ in _plan_dimensions(Plan(raw2))}
    assert "5250 (site)" in dims2
    assert "5202 (site)" not in dims2

    out_png = tmp_path / "plan.png"
    render(plan, out=out_png)
    assert out_png.exists() and out_png.stat().st_size > 1000


def test_footprint_keeps_sharp_mitre_corners():
    fp = footprint(Plan.load())
    assert len(fp.exterior.coords) < 40


def test_validate_schema_duplicates_and_missing_walls():
    base = Plan.load().raw

    # Invalid grow side, thickness, path length
    raw_bad_wall = copy.deepcopy(base)
    raw_bad_wall["walls"][0]["grow"] = "up"
    raw_bad_wall["walls"][0]["thickness"] = -5
    raw_bad_wall["walls"][0]["path"] = [[0, 0]]
    issues = "\n".join(validate(Plan(raw_bad_wall)))
    assert "grow" in issues and "thickness" in issues and "path" in issues

    # Out-of-bounds segment index
    raw_bad_seg = copy.deepcopy(base)
    seg_op = next(o for o in raw_bad_seg["openings"] if "segment" in o)
    seg_op["segment"] = 99
    assert any("segment 99 out of range" in i for i in validate(Plan(raw_bad_seg)))

    # Duplicate ID across walls and fixtures
    raw_dupe = copy.deepcopy(base)
    raw_dupe["fixtures"].append({"id": raw_dupe["walls"][0]["id"], "polygon": [[0, 0], [10, 0], [10, 10]]})
    assert any("duplicate ids" in i for i in validate(Plan(raw_dupe)))

    # Missing W_party / W_rear_orig must not raise StopIteration
    raw_no_party = copy.deepcopy(base)
    raw_no_party["walls"] = [w for w in raw_no_party["walls"] if w["id"] not in ("W_party", "W_rear_orig")]
    raw_no_party["openings"] = [o for o in raw_no_party["openings"] if o["wall"] not in ("W_party", "W_rear_orig")]
    assert isinstance(validate(Plan(raw_no_party)), list)


def test_fields_readonly_and_strict_indices():
    from tirol.fields import FieldError, get, has_element, parse_ref, set_

    raw: dict = {"walls": [{"id": "W1", "path": [[0, 0], [100, 0]]}]}
    assert not has_element(raw, "levels")
    assert "levels" not in raw
    assert get(raw, "meta:missing", None) is None
    assert "meta" not in raw

    set_(raw, "levels:offset", -10)
    assert raw["levels"]["offset"] == -10

    assert parse_ref("W1:path.0.-1") == ("W1", ["path", 0, -1])
    assert parse_ref("W1:path.--1") == ("W1", ["path", "--1"])

    with pytest.raises(FieldError):
        set_(raw, "W1:path.99.0", 5)
    with pytest.raises(FieldError):
        set_(raw, "W1", 5)


def test_funda_missing_image_raises(monkeypatch, tmp_path):
    from tirol import funda

    monkeypatch.setattr(funda, "FUNDA_PNG", tmp_path / "missing.png")
    with pytest.raises(FileNotFoundError, match="could not read image"):
        funda.extract()
