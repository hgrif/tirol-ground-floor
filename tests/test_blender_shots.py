"""scripts/blender/shots.py: which views a render run makes (pure Python, no Blender needed)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CAMS = {
    "top_ortho": {}, "birdseye": {}, "eye_level": {}, "eye/b": {"orientation": "portrait"}, "eye/a": {},
    "angles/front_left": {},
}  # fmt: skip


@pytest.fixture(scope="module")
def shots():
    spec = importlib.util.spec_from_file_location("blender_shots", ROOT / "scripts/blender/shots.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def build(shots):
    return shots.build_shots


def keys(shots):
    return [s[0] for s in shots]


@pytest.mark.parametrize("styled", [True, False])
def test_variant_has_plan_view_and_birdseye_in_every_style(build, styled):
    assert keys(build(CAMS, 0.7, variant=True, styled=styled, only={"top_ortho", "birdseye"})) == [
        "top_ortho",
        "birdseye",
    ]


def test_full_runs(build):
    assert keys(build(CAMS, 0.7, variant=True, styled=True)) == ["top_ortho", "birdseye", "eye/a", "eye/b"]
    assert keys(build(CAMS, 0.7, variant=True)) == ["top_ortho", "birdseye", "eye_level", "angles/front_left"]
    assert keys(build(CAMS, 0.7)) == ["top_ortho", "living_to_garden", "birdseye_cutaway", "angles/front_left"]


def test_portrait_camera_by_short_name(build):
    ((key, res, *_),) = build(CAMS, 0.7, variant=True, styled=True, only={"b"})
    assert key == "eye/b" and res == (640, 960)


def test_only_unknown_view_is_never_silent(build, capsys):
    with pytest.raises(SystemExit, match="nope"):
        build(CAMS, 0.7, variant=True, styled=True, only={"nope"})
    assert keys(build(CAMS, 0.7, variant=True, styled=True, only={"nope", "eye/a"})) == ["eye/a"]
    assert "nope" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("name", "label"),
    [
        ("Living room", "Living room\n5.2 m²"),
        ("Kitchen (extension: bay + strip behind the 1985 rear wall)", "Kitchen\n5.2 m²"),
        ("Front room: study / flex (TV) room (use open)", "Front room\n5.2 m²"),
        ("Stair + under-stair cupboard", "Stair +\nunder-stair\ncupboard\n5.2 m²"),
    ],
)
def test_labels_show_the_short_room_name(shots, name, label):
    assert shots.label_text(name, 5.2) == label
