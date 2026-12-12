"""Decor trials (model/trials/): they apply, fit, use existing inspiration photos and leave the variants alone."""

import re

import pytest

from tirol.design.apply import apply_variant, load_variant, variant_geometry
from tirol.plan import ROOT
from tirol.trials import FLOOR_PROPS, WALL_PROPS, Prop, check_trial, list_trials, load_trial, trial_geometry

NAMES = [n for n in list_trials() if not load_trial(n).adopted]


@pytest.mark.parametrize("name", NAMES)
def test_trial_fits(name):
    problems = [p for p in check_trial(load_trial(name)) if not p.startswith(("note:", "warning:"))]
    assert problems == []


@pytest.mark.parametrize("name", NAMES)
def test_trial_sources_cameras_and_kinds(name):
    t = load_trial(name)
    assert t.inspiration and all((ROOT / p).is_file() for p in t.inspiration)
    assert set(t.render) <= set(trial_geometry(t)["variant"]["cameras"])
    src = (ROOT / "scripts/blender/decor_props.py").read_text(encoding="utf-8")
    kinds = set(re.findall(r"^def (\w+)\(f, p, rng\)", src, re.MULTILINE))
    assert FLOOR_PROPS | WALL_PROPS | {p.kind for p in t.props} <= kinds


def test_trial_leaves_its_variant_unchanged():
    t = load_trial("play_corner")
    before = variant_geometry(apply_variant(load_variant(t.variant)))
    assert "props" in trial_geometry(t)
    assert variant_geometry(apply_variant(load_variant(t.variant))) == before
    assert "props" not in before


def test_prop_inside_a_wall_is_reported():
    t = load_trial("play_corner")
    bad = Prop(id="X_bad", kind="stool", x=5300, y=6000, w=300, d=300, h=300)
    assert any("X_bad" in p and "inside wall" in p for p in check_trial(t.model_copy(update={"props": [bad]})))


def test_art_over_a_door_and_overlapping_rugs_are_reported():
    """Owner 2026-12-12: prints hung partly over the hall door, two rugs on top of each other."""
    t = load_trial("olive_library")
    geo = trial_geometry(t)
    door = next(o for o in geo["openings"] if o["id"] == "O_living_hall")
    x, y = door["center"]
    art = {"kind": "framed", "rotation": 270, "w": 500, "d": 30, "h": 600, "art": "trial_prints/vintage_vase"}
    rug = {"kind": "rug_round", "w": 1200, "d": 1200, "h": 14, "color": "#B5402F"}
    bad = [
        Prop(id="X_print", x=x - 60, y=y, z0=1100, **art),
        Prop(id="X_rug_1", x=2000, y=3500, **rug),
        Prop(id="X_rug_2", x=2600, y=3500, **rug),
    ]
    found = "\n".join(check_trial(t.model_copy(update={"props": bad})))
    assert "X_print has solid wall behind only" in found
    assert "rugs X_rug_1 and X_rug_2 overlap" in found


def test_round_rug_has_a_round_footprint():
    """Its bounding square's corners must not count as rug (they reached into the slanted wall of optie_4's bay)."""
    rug = Prop(id="X_rug", kind="rug_round", x=1000, y=2000, w=2000, d=2000, h=14)
    assert rug.footprint.area == pytest.approx(3.1416e6, rel=0.01)
    assert rug.footprint.bounds == pytest.approx((0, 1000, 2000, 3000))
