from __future__ import annotations

from pathlib import Path

from tirol.paths import DERIVED, ROOT, compare_sheet, is_reserved, outputs, plan_glb, trials_dir


def test_layout_of_base_and_variant():
    assert DERIVED == ROOT / "derived"
    base = outputs()
    assert base.name == "current" and base.is_base
    assert base.geometry == ROOT / "derived/current/geometry.json"
    assert base.plan_png == ROOT / "derived/current/plan/plan.png"
    assert base.dxf == ROOT / "derived/current/plan/plan.dxf"
    assert base.glb() == ROOT / "derived/current/model/model.glb"
    assert base.glb("tirol_main") == ROOT / "derived/current/model/model_tirol_main.glb"
    v = outputs("optie_1")
    assert not v.is_base
    assert v.report == ROOT / "derived/optie_1/report.md"
    assert v.compare_png == ROOT / "derived/optie_1/plan/compare.png"
    assert v.model_dir == ROOT / "derived/optie_1/model"
    assert v.view_dir() == ROOT / "derived/optie_1/views/neutral"
    assert v.view_dir("tirol_main") == ROOT / "derived/optie_1/views/tirol_main"
    assert v.passes_dir("tirol_main") == ROOT / "derived/optie_1/_work/passes/tirol_main"
    assert compare_sheet("tirol_main", mood=True) == ROOT / "derived/_compare/tirol_main_mood.png"
    assert trials_dir() == ROOT / "derived/_trials"
    assert trials_dir("play_corner") == ROOT / "derived/_trials/play_corner"
    assert plan_glb("optie_1", "tirol_main") == ROOT / "derived/optie_1/model/model_tirol_main.glb"


def test_custom_root(tmp_path: Path):
    assert outputs("x", derived=tmp_path).geometry == tmp_path / "x/geometry.json"


def test_reserved_names():
    assert is_reserved("current") and is_reserved("_compare") and is_reserved("_anything")
    assert not is_reserved("optie_1")
