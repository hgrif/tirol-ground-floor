import math

import pytest
from pydantic import ValidationError

from tirol.design.apply import apply_variant, soil_stack_point, variant_geometry
from tirol.design.library import LIBRARY, get
from tirol.design.model import Variant
from tirol.plan import Plan

BASE_ITEMS = ["I_wc_toilet", "I_wc_fontein"]  # existing WC fittings in plan.json; dropped so tests start empty


def _v(**kw) -> Variant:
    return Variant.model_validate({"name": "t", "title": "test", "status": "draft", "items_remove": BASE_ITEMS, **kw})


def test_example_status_requires_label():
    with pytest.raises(ValidationError):
        Variant.model_validate({"name": "t", "title": "Kitchen", "status": "example"})
    Variant.model_validate({"name": "t", "title": "EXAMPLE kitchen", "status": "example", "$schema": "x.json"})


def test_opening_needs_one_position():
    with pytest.raises(ValidationError):
        _v(openings_add=[{"id": "o", "wall": "W_front", "kind": "door"}])


def test_library_sane():
    for it in LIBRARY.values():
        assert it.w > 0 and it.d > 0 and it.h > 0, it.key
        assert set(it.clearance) <= {"front", "back", "left", "right"}, it.key
        assert it.h <= 2350 or it.z0 > 0, f"{it.key} taller than the extension ceiling"
    assert get("kitchen_run").d == 620
    with pytest.raises(KeyError):
        get("nope")


def test_empty_variant_equals_base():
    base = Plan.load()
    av = apply_variant(_v(items_remove=[]), base)
    assert av.plan.raw == base.raw and [it.id for it in av.items] == [i["id"] for i in base.items]


def test_apply_changes_and_orphan_openings():
    av = apply_variant(
        _v(
            walls_remove=["W_stair"],
            walls_add=[{"id": "N", "path": [[0, 5000], [2000, 5000]], "grow": "left"}],
            openings_modify=[{"id": "O_rear_1", "x_range": [300, 2500]}],
            rooms_remove=["R_storage"],
            rooms_add=[{"id": "N_r", "name_en": "Utility", "zone": "utility",
                        "polygon": [[-1993, 2491], [-371, 2491], [-371, 7557], [-2835, 7557]]}],
        )
    )  # fmt: skip
    ids = {w["id"] for w in av.plan.walls}
    assert "W_stair" not in ids and "N" in ids
    assert "O_stair_kast" not in {o["id"] for o in av.plan.openings}  # orphaned with its wall
    assert next(o for o in av.plan.openings if o["id"] == "O_rear_1")["x_range"] == [300, 2500]
    storage_ceiling = next(r for r in Plan.load().rooms if r["id"] == "R_storage")["ceiling_height"]
    assert next(r for r in av.plan.rooms if r["id"] == "N_r")["ceiling_height"] == storage_ceiling  # inherited
    assert "W_stair" in {w["id"] for w in Plan.load().walls}  # base untouched


def test_item_rotation_and_clearance():
    av = apply_variant(_v(items=[{"id": "s", "type": "sofa_3", "x": 2000, "y": 4000, "rotation": 90}]))
    it = av.items[0]
    minx, miny, maxx, maxy = it.footprint.bounds
    assert math.isclose(maxx - minx, 950) and math.isclose(maxy - miny, 2300)
    assert it.clearances["front"].bounds[0] == pytest.approx(maxx)  # rot 90: front faces +x
    assert it.room == "R_living"


def test_features_and_resizable():
    av = apply_variant(_v(items=[{"id": "k", "type": "kitchen_run", "x": 1000, "y": 9000, "w": 3000,
                                  "features": [{"role": "sink", "offset": 500}]}]))  # fmt: skip
    assert av.items[0].feature_points()["sink"] == pytest.approx((0, 9000))
    with pytest.raises(ValueError):
        apply_variant(_v(items=[{"id": "s", "type": "sofa_3", "x": 0, "y": 0, "w": 1000}]))


def test_unknown_ids_rejected():
    with pytest.raises(KeyError):
        apply_variant(_v(walls_remove=["W_nope"]))


def test_variant_geometry_shape():
    av = apply_variant(_v(walls_remove=["W_entree"], items=[{"id": "t", "type": "tv_unit", "x": 2000, "y": 300}]))
    geo = variant_geometry(av)
    assert geo["removed_walls"][0]["id"] == "W_entree"
    assert geo["items"][0]["category"] == "living"
    assert soil_stack_point(av.base)[1] == pytest.approx(1080)


def test_rooms_modify_sets_zone():
    av = apply_variant(_v(rooms_modify=[{"id": "R_storage", "zone": "utility"}]))
    assert next(r for r in av.plan.rooms if r["id"] == "R_storage")["zone"] == "utility"
    with pytest.raises(KeyError):
        apply_variant(_v(rooms_modify=[{"id": "R_nope", "zone": "utility"}]))


def test_run_without_sink_has_no_drain():
    av = apply_variant(_v(items=[
        {"id": "a", "type": "kitchen_run", "x": 1000, "y": 9000, "w": 1200},
        {"id": "b", "type": "kitchen_run", "x": 1000, "y": 9700, "w": 1200, "features": [{"role": "sink", "offset": 400}]},
        {"id": "c", "type": "toilet_wall_hung", "x": 1000, "y": 6000},
    ]))  # fmt: skip
    assert [it.has_drain for it in av.items] == [False, True, True]


def test_camera_orientation_exported():
    av = apply_variant(
        _v(
            cameras={
                "wide": {"location": [1000, 1000, 1550], "target": [2000, 5000, 1050], "lens": 20},
                "tall": {
                    "location": [4950, 520, 1450],
                    "target": [2793, 470, 1120],
                    "lens": 18,
                    "orientation": "portrait",
                },
            }
        )
    )
    cams = variant_geometry(av)["variant"]["cameras"]
    assert "orientation" not in cams["wide"]
    assert cams["tall"]["orientation"] == "portrait"


@pytest.mark.parametrize("leaf", ["closed", "glass", "cabinet", "fluted_oak"])
def test_opening_leaf_options_exported(leaf):
    av = apply_variant(
        _v(
            walls_add=[{"id": "W_cab", "path": [[0, 5000], [2000, 5000]], "thickness": 20, "grow": "left"}],
            openings_add=[
                {"id": "O_new_leaf", "wall": "W_cab", "kind": "door", "x_range": [200, 1000], "leaf": leaf},
            ],
            openings_modify=[{"id": "O_living_hall", "leaf": leaf}],
        )
    )
    boxes = {b["id"]: b for b in variant_geometry(av)["openings"]}
    assert boxes["O_new_leaf"]["leaf"] == leaf
    assert boxes["O_living_hall"]["leaf"] == leaf


def test_opening_leaf_rejects_unknown():
    with pytest.raises(ValidationError):
        _v(openings_add=[{"id": "o", "wall": "W_front", "kind": "door", "x_range": [100, 900], "leaf": "folding"}])
    with pytest.raises(ValidationError):
        _v(openings_modify=[{"id": "O_living_hall", "leaf": "folding"}])


def test_library_traits_and_duplicate_key_enforcement():
    from tirol.design.library import LibraryItem, build_registry

    dup = LibraryItem("dup_k", "Dup", "living", 500, 500, 500)
    with pytest.raises(ValueError, match="duplicate library key"):
        build_registry([dup, dup])
    bad_cat = LibraryItem("bad_c", "Bad", "nonexistent", 500, 500, 500)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="unknown category"):
        build_registry([bad_cat])

    for k in ("dining_table_round", "dining_table_round_d140", "rug_round"):
        assert get(k).shape == "circle"
    assert get("dining_table_oval").shape == "oval"
    for k in ("kitchen_island", "kitchen_peninsula", "kitchen_counter_through_wall"):
        assert get(k).freestanding is True
    for k in ("kitchen_run_tall", "fridge_tall", "fridge_american", "oven_column"):
        assert get(k).tall_unit is True
    assert get("toilet_wall_hung").sanitary_kind == "toilet"
    assert get("shower").sanitary_kind == "bathing"
    assert get("washbasin").sanitary_kind == "basin"


def test_circular_oval_footprints_and_lu_edge_guards():
    from shapely.geometry import Point

    from tirol.design.apply import item_geometry
    from tirol.design.library import LibraryItem
    from tirol.design.model import ItemSpec

    # Round D140 table -> circular polygon (area ~ pi * 700^2, corner of 1400x1400 bbox is outside)
    _, _, _, round_fp, _ = item_geometry(
        ItemSpec(id="T_r", type="dining_table_round_d140", x=2000, y=5000), get("dining_table_round_d140")
    )
    assert round_fp.area == pytest.approx(math.pi * 700**2, rel=0.01)
    assert len(round_fp.exterior.coords) > 32
    assert not round_fp.contains(Point(2000 + 680, 5000 + 680))

    # Oval table -> elliptical polygon (area ~ pi * 1000 * 500)
    _, _, _, oval_fp, _ = item_geometry(
        ItemSpec(id="T_o", type="dining_table_oval", x=2000, y=5000), get("dining_table_oval")
    )
    assert oval_fp.area == pytest.approx(math.pi * 1000 * 500, rel=0.01)

    # Non-square resized round rug -> scaled ellipse
    _, _, _, rug_fp, _ = item_geometry(ItemSpec(id="R_1", type="rug_round", x=0, y=0, w=2400, d=1600), get("rug_round"))
    assert rug_fp.area == pytest.approx(math.pi * 1200 * 800, rel=0.01)

    # Degenerate U-shape (w <= 2*l_leg) and L-shape (w <= l_leg) fall back cleanly without invalid geometry
    u_lib = LibraryItem("u_test", "U", "living", 1800, 1200, 700, clearance={"front": 400}, l_leg=1000, shape="u")
    _, _, _, u_fp, u_clr = item_geometry(ItemSpec(id="U1", type="u_test", x=0, y=0), u_lib)
    assert u_fp.is_valid and u_fp.area == pytest.approx(1800 * 1200)
    assert u_clr["front"].is_valid and u_clr["front"].area == pytest.approx(1800 * 400)

    l_lib = LibraryItem("l_test", "L", "living", 900, 1200, 700, clearance={"front": 400}, l_leg=1000, shape="l")
    _, _, _, l_fp, l_clr = item_geometry(ItemSpec(id="L1", type="l_test", x=0, y=0), l_lib)
    assert l_fp.is_valid and l_fp.area == pytest.approx(900 * 1200)
    assert l_clr["front"].is_valid and l_clr["front"].area == pytest.approx(900 * 400)
