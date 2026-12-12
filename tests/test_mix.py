"""Regression tests for `tirol.mix` flag parsing, `--save` validation, and `pascal_mix_args`."""

from __future__ import annotations

import json

import pytest

from tirol import mix, paths
from tirol.design import apply as design_apply


def test_parse_choices_consumes_value_flags():
    v, choices, rest = mix.parse_choices(["optie_1", "--shed", "tall_cabinets", "--save", "my_test"])
    assert v == "optie_1"
    assert choices == {"shed": "tall_cabinets"}
    assert rest == ["--save", "my_test"]

    v2, c2, r2 = mix.parse_choices(["optie_1", "--shed", "tall_cabinets", "--style", "tirol_main"])
    assert (v2, c2, r2) == ("optie_1", {"shed": "tall_cabinets"}, ["--style", "tirol_main"])

    v3, c3, r3 = mix.parse_choices(["optie_1", "--shed", "tall_cabinets", "--only", "living_front,dining_wide"])
    assert (v3, c3, r3) == ("optie_1", {"shed": "tall_cabinets"}, ["--only", "living_front,dining_wide"])

    # Boolean flag before variant must not swallow the variant name
    v4, c4, r4 = mix.parse_choices(["--open", "optie_1", "--shed", "tall_cabinets"])
    assert (v4, c4, r4) == ("optie_1", {"shed": "tall_cabinets"}, ["--open"])

    # Equals-form slot and value flags
    v5, c5, r5 = mix.parse_choices(["optie_1", "--shed=tall_cabinets", "--save=my_test"])
    assert (v5, c5, r5) == ("optie_1", {"shed": "tall_cabinets"}, ["--save=my_test"])


def test_parse_choices_missing_flag_values_fail():
    with pytest.raises(SystemExit):
        mix.parse_choices(["optie_1", "--shed", "tall_cabinets", "--save"])
    with pytest.raises(SystemExit):
        mix.parse_choices(["optie_1", "--shed"])


def test_cmd_mix_save_writes_recipe(tmp_path, monkeypatch):
    derived = tmp_path / "derived"
    variants = tmp_path / "variants"
    variants.mkdir()
    (variants / "optie_1.json").write_text((paths.ROOT / "model/variants/optie_1.json").read_text())
    monkeypatch.setattr(paths, "DERIVED", derived)
    monkeypatch.setattr(mix, "outputs", lambda n: paths.outputs(n, derived=derived))
    monkeypatch.setattr(design_apply, "outputs", lambda n: paths.outputs(n, derived=derived))
    monkeypatch.setattr(design_apply, "VARIANTS_DIR", variants)
    monkeypatch.setattr(mix, "ROOT", tmp_path)

    mix.cmd_mix(["optie_1", "--shed", "tall_cabinets", "--save", "my_test", "--no-plan"])

    saved = variants / "my_test.json"
    assert saved.exists()
    data = json.loads(saved.read_text())
    assert data["name"] == "my_test"
    assert data["status"] == "draft"
    assert data["parts"]["shed"] == "tall_cabinets"


@pytest.mark.parametrize("bad_name", ["current", "_foo", "../x", "a/b", "MyTest", ""])
def test_cmd_mix_rejects_invalid_or_reserved_save_names(bad_name, tmp_path, monkeypatch):
    derived = tmp_path / "derived"
    variants = tmp_path / "variants"
    variants.mkdir()
    monkeypatch.setattr(paths, "DERIVED", derived)
    monkeypatch.setattr(mix, "outputs", lambda n: paths.outputs(n, derived=derived))
    monkeypatch.setattr(design_apply, "VARIANTS_DIR", variants)

    args = ["optie_1", "--shed", "tall_cabinets", f"--save={bad_name}", "--no-plan"]
    with pytest.raises(SystemExit, match="invalid --save name"):
        mix.cmd_mix(args)
    assert list(variants.iterdir()) == []


def test_pascal_mix_args_handles_style_and_only(tmp_path, monkeypatch):
    derived = tmp_path / "derived"
    monkeypatch.setattr(paths, "DERIVED", derived)
    monkeypatch.setattr(mix, "outputs", lambda n: paths.outputs(n, derived=derived))

    out = mix.pascal_mix_args(["--mix", "optie_1", "--shed", "tall_cabinets", "--style", "tirol_main"])
    assert out == ["_mix_optie_1_shed-tall_cabinets", "--style=tirol_main"]
    assert (derived / "_mix" / "_mix_optie_1_shed-tall_cabinets" / "recipe.json").exists()

    out2 = mix.pascal_mix_args(["--mix", "optie_1", "--shed", "tall_cabinets", "--shots", "--only", "living_front"])
    assert out2 == ["_mix_optie_1_shed-tall_cabinets", "--shots", "--only", "living_front"]
