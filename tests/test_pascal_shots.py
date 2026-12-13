"""`tirol pascal <v> --shots` (src/tirol/pascal_shots.py): camera conversion and camera list always; one live capture
from the local editor only with TIROL_PASCAL_LIVE=1, Playwright + a browser and the editor running."""

from __future__ import annotations

import json
import math
import os
import struct

import pytest

from tirol import pascal_shots as ps
from tirol.paths import outputs


def test_to_pascal_swaps_axes_and_scales():
    assert ps.to_pascal([1400, 9800, 1550]) == [1.4, 1.55, -9.8]
    assert ps.to_pascal([-2100, 12100]) == [-2.1, 0.0, -12.1]  # 2D point: z = 0


def test_vertical_fov_matches_blender_sensor_fit():
    # lens 18 on a 36 mm sensor = 90 deg across the longer side
    assert ps.vertical_fov(18, 1440, 960) == pytest.approx(math.degrees(2 * math.atan(960 / 1440)))
    assert ps.vertical_fov(18, 960, 1440) == pytest.approx(90.0)  # portrait: the sensor spans the height
    assert ps.vertical_fov(38, 1440, 1080) == pytest.approx(math.degrees(2 * math.atan(18 / 38 * 0.75)))


def test_cameras_use_shared_tirol_cameras_definitions():
    from tirol import cameras

    assert ps.DEFAULT_EYE_LEVEL == cameras.DEFAULT_EYE_LEVEL
    assert ps.EYE_CAMERAS == cameras.EYE_CAMERAS
    assert ps.BIRDSEYE_CAM == cameras.BIRDSEYE_CAM
    assert ps.vertical_fov is cameras.vertical_fov
    assert ps.footprint_bounds_mm is cameras.footprint_bounds_mm
    assert "dining_to_shed" in ps.EYE_CAMERAS and ps.EYE_CAMERAS["dining_to_shed"]["lens"] == 34.0
    assert not hasattr(ps, "BUILD_MODEL") and not hasattr(ps, "_literal")


def test_cameras_for_optie_2():
    geo = ps.variant_geometry_for("optie_2")
    cams = {c.name: c for c in ps.cameras_for(geo)}
    named = geo["variant"]["cameras"]
    assert list(cams)[:2] == ["birdseye", "eye_level"]
    assert set(cams) == {"birdseye", "eye_level", "eye/dining_to_shed", *(f"eye/{n}" for n in named)}
    eye = geo["variant"]["camera"]
    assert cams["eye_level"].location == eye["location"] and cams["eye_level"].lens == eye["lens"]
    k2d = cams["eye/kitchen_to_dining"]
    assert (k2d.location, k2d.target, k2d.lens) == (named["kitchen_to_dining"]["location"],
                                                    named["kitchen_to_dining"]["target"], 21.0)  # fmt: skip
    assert cams["eye/hall_to_toilet"].resolution == (960, 1440)  # portrait
    assert cams["birdseye"].resolution == (1440, 1080) and cams["birdseye"].lens == 38.0
    assert cams["birdseye"].wall_mode == "cutaway" and cams["eye_level"].wall_mode == "up"
    minx, miny, maxx, _maxy = ps.footprint_bounds_mm(geo)
    assert cams["birdseye"].location == [(minx + maxx) / 2 - 8000, miny - 8000, 14000]


def test_cameras_for_base_plan():
    names = [c.name for c in ps.cameras_for(ps.variant_geometry_for("current"))]
    assert names == ["living_to_garden", "birdseye_cutaway", "eye/dining_to_shed"]


def test_select_only():
    cams = ps.cameras_for(ps.variant_geometry_for("optie_2"))
    assert [c.name for c in ps.select(cams, ["kitchen_to_dining", "birdseye"])] == ["birdseye", "eye/kitchen_to_dining"]
    assert [c.name for c in ps.select(cams, ["eye/dining_to_shed"])] == ["eye/dining_to_shed"]
    assert ps.select(cams, None) == cams
    with pytest.raises(ValueError, match="unknown camera"):
        ps.select(cams, ["nope"])


def test_version_and_project_guards():
    assert ps.running_version("Pascal 1.1.6 is running at http://pascal.localhost:50154") == "1.1.6"
    assert ps.running_version("Pascal is not running") is None
    assert ps.on_project("http://pascal.localhost:5/project/tirol-optie-2", "tirol-optie-2")
    assert ps.on_project("http://pascal.localhost:5/scene/tirol-optie-2?x=1", "tirol-optie-2")
    assert ps.on_project("http://pascal.localhost:5/project/tirol-optie-2#camera", "tirol-optie-2")
    assert ps.on_project("http://pascal.localhost:5/scene/tirol-optie-2/?x=1#view", "tirol-optie-2")
    assert not ps.on_project("http://pascal.localhost:5/project/tirol-optie-22", "tirol-optie-2")
    assert not ps.on_project("http://pascal.localhost:5/project/tirol-sofa-test", "tirol-optie-2")
    assert not ps.on_project("http://pascal.localhost:5/project/tirol-other#tirol-optie-2", "tirol-optie-2")


def test_canvas_size_guard_rejects_null_and_non_positive():
    from tirol.pascal_live import PascalError

    assert ps._canvas_size([1440, 960], "eye_level") == (1440, 960)
    assert ps._canvas_size((1440.0, 1080.0), "birdseye") == (1440, 1080)
    for bad in (None, [], [1440], [0, 960], [1440, 0], [-10, 960], [1440, -1], [True, 960], ["1440", "960"]):
        with pytest.raises(PascalError, match="invalid canvas size"):
            ps._canvas_size(bad, "eye_level")


def test_prefs_script_pins_viewer_preferences():
    js = ps._prefs_script({**ps.VIEWER_PREFS, "wallMode": "cutaway"})
    assert '"wallMode": "cutaway"' in js and "pascal-follow-pascal" in js and "on: false" in js


def test_pop_only():
    from tirol.pascal import _pop_only

    assert _pop_only(["optie_2", "--shots", "--only", "a,b"]) == (["optie_2", "--shots"], ["a", "b"])
    assert _pop_only(["optie_2", "--only=eye_level"]) == (["optie_2"], ["eye_level"])
    assert _pop_only(["optie_2"]) == (["optie_2"], None)


def _live_ready() -> str | None:
    if os.environ.get("TIROL_PASCAL_LIVE") != "1":
        return "set TIROL_PASCAL_LIVE=1 to capture from the local Pascal editor"
    try:
        import playwright  # noqa: F401
    except ImportError:
        return "playwright not installed (uv run --group shots pytest …)"
    from tirol.pascal_live import _status, get_scene, parse_status

    found = parse_status(_status())
    if not found:
        return "local Pascal editor not running"
    if get_scene(found[1], "tirol-optie-2") is None:
        return "no tirol-optie-2 project in the editor (tirol pascal optie_2 --open)"
    return None


_LIVE_SKIP = _live_ready()


@pytest.mark.skipif(_LIVE_SKIP is not None, reason=_LIVE_SKIP or "")
def test_live_capture_one_view(tmp_path, monkeypatch):
    """Smoke test of the fragile part (Pascal internals): one eye view of optie_2, into a tmp derived/."""
    monkeypatch.setattr(ps, "outputs", lambda name: outputs(name, derived=tmp_path))
    meta_path = ps.shoot("optie_2", only=["dining_to_shed"])
    meta = json.loads(meta_path.read_text())
    shot = meta["shots"]["eye/dining_to_shed"]
    png = (meta_path.parent / shot["file"]).read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", png[16:24])
    assert w > h > 0 and shot["canvas_px"][0] > shot["canvas_px"][1]  # landscape (PNG may be at devicePixelRatio)
    assert meta["pascal_cli_version"] == "1.1.6" and len(png) > 50_000  # not a blank canvas
