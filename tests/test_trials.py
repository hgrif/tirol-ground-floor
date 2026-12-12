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
    t = load_trial("striped_living")
    before = variant_geometry(apply_variant(load_variant(t.variant)))
    assert "props" in trial_geometry(t)
    assert variant_geometry(apply_variant(load_variant(t.variant))) == before
    assert "props" not in before


def test_prop_inside_a_wall_is_reported():
    t = load_trial("play_corner")
    bad = Prop(id="X_bad", kind="stool", x=5300, y=6000, w=300, d=300, h=300)
    assert any("X_bad" in p and "inside wall" in p for p in check_trial(t.model_copy(update={"props": [bad]})))
