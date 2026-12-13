"""Shared kitchen model: module layout, expansion into geometry.json, rule table."""

import pytest

from tirol.design.apply import apply_variant, items_geometry, load_variant
from tirol.design.kitchen import APPLIANCES, RULES, expand, layout_modules


def _seams(mods):
    return [m["x0"] for m in mods[1:]]


@pytest.mark.parametrize(
    ("width", "features", "seams"),
    [
        # optie_3 K_shed_tall: 350 larder + 600 stacked oven/combi + 600 fridge
        (1550, [("fridge", 1250), ("oven", 650), ("oven_compact", 650)], [350, 950]),
        # 600 freezer + 150 pull-out
        (750, [("freezer", 300)], [600]),
        # 1430 (2 equal doors) + 600 freezer
        (2030, [("freezer", 1730)], [715, 1430]),
        # 4 x 600
        (2400, [("freezer", 300), ("oven", 900), ("oven_compact", 900), ("fridge", 1500)], [600, 1200, 1800]),
        # no appliances: equal ~600 doors
        (1800, [], [600, 1200]),
    ],
)
def test_tall_layout(width, features, seams):
    mods = layout_modules(width, features, "tall")
    assert _seams(mods) == pytest.approx(seams)
    assert sum(m["w"] for m in mods) == pytest.approx(width)


def test_feature_width_override():
    mods = layout_modules(1900, [("fridge", 350, 700)], "tall")
    assert mods[0] == {"x0": 0, "w": 700, "roles": ["fridge"]}
    assert sum(m["w"] for m in mods) == pytest.approx(1900)


def test_every_kitchen_item_expands_and_tiles():
    for name in ("optie_1", "optie_2", "optie_3"):
        av = apply_variant(load_variant(name))
        geo = {g["id"]: g for g in items_geometry(av.items)}
        for it in av.items:
            k = expand(it)
            if k is None:
                assert "kitchen" not in geo[it.id]
                continue
            assert geo[it.id]["kitchen"] == k
            assert sum(m["w"] for m in k["modules"]) == pytest.approx(it.w, abs=0.5)
            placed = {r for m in k["modules"] for r in m["roles"]}
            wanted = {
                f.role for f in it.spec.features if f.role in APPLIANCES and k["tier"] in APPLIANCES[f.role].tiers
            }
            assert wanted <= placed, (name, it.id)
            for b in k["back"]:
                assert sum(m["w"] for m in b["modules"]) == pytest.approx(b["end"] - b["start"], abs=0.5)


def test_rules_have_sources():
    assert all(r.source and r.unit for r in RULES.values())


def test_kitchen_constants_derived_from_library_traits():
    from tirol.design.kitchen import FREESTANDING_RUNS, RUN_TIERS, SINGLE_UNITS
    from tirol.design.library import LIBRARY

    assert RUN_TIERS == {
        k: it.kitchen_tier for k, it in LIBRARY.items() if it.kitchen_tier is not None and it.role is None
    }
    assert SINGLE_UNITS == {
        k: (it.kitchen_tier, it.role)
        for k, it in LIBRARY.items()
        if it.kitchen_tier is not None and it.role is not None
    }
    assert FREESTANDING_RUNS == {k for k, it in LIBRARY.items() if it.freestanding}
    assert "fridge_american" not in SINGLE_UNITS and LIBRARY["fridge_american"].tall_unit is True
