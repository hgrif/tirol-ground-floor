"""Tests for roadmap step 5: style profiles, Lab pixel palette extraction, mood compositors, and styled Blender CLI."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from tirol.design.apply import apply_variant, load_variant, variant_geometry
from tirol.style import STYLES_DIR, StyleProfile, hex_to_rgb01, list_styles, load_style, style_json_schema
from tirol.style.extract import extract_palette
from tirol.style.mood import (
    build_mood_prompt,
    camera_exterior_photos,
    compose_reference_collage,
    compose_variant_grid,
    styled_render_status,
)

ROOT = Path(__file__).resolve().parents[1]


def test_starter_styles_load_and_validate():
    names = list_styles()
    assert "warm_minimal_playful" in names
    assert "warm_oak_playful" in names
    assert "tirol_main" in names
    for name in names:
        s = load_style(name)
        assert isinstance(s, StyleProfile)
        assert s.name == name
        assert "floor" in s.materials and "walls" in s.materials
        assert len(s.palette) >= 5
    main_style = load_style("tirol_main")
    assert main_style.status == "owner_profile"
    assert main_style.exterior is not None
    assert main_style.exterior.front_view_photos and main_style.exterior.rear_view_photos
    schema = style_json_schema()
    assert "properties" in schema and "materials" in schema["properties"]
    assert "exterior" in schema["properties"]
    assert (STYLES_DIR / "style.schema.json").exists()


def test_hex_to_rgb01():
    assert hex_to_rgb01("#FFFFFF") == (1.0, 1.0, 1.0)
    assert hex_to_rgb01("#000000") == (0.0, 0.0, 0.0)
    r, g, b = hex_to_rgb01("#C86D51")
    assert 0.75 < r < 0.80 and 0.40 < g < 0.45 and 0.30 < b < 0.35


def test_extract_palette_from_synthetic_images(tmp_path):
    """Verify pixel-computed CIE Lab k-means recovers known dominant colours and recurrence counts."""
    img_dir = tmp_path / "insp"
    img_dir.mkdir()
    # Two synthetic swatch images sharing warm sand (#D8CEC0) + terracotta (#C86D51), plus one unique sage (#7D8B74)
    a = np.zeros((120, 120, 3), dtype=np.uint8)
    a[:80, :, :] = (216, 206, 192)  # #D8CEC0
    a[80:, :, :] = (200, 109, 81)  # #C86D51
    Image.fromarray(a).save(img_dir / "01_living.png")

    b = np.zeros((120, 120, 3), dtype=np.uint8)
    b[:70, :, :] = (216, 206, 192)  # #D8CEC0
    b[70:100, :, :] = (125, 139, 116)  # #7D8B74
    b[100:, :, :] = (200, 109, 81)  # #C86D51
    Image.fromarray(b).save(img_dir / "02_kitchen.jpg")

    conv = tmp_path / "conv"
    fig = tmp_path / "palette.png"
    summary = extract_palette(img_dir, name="test_set", k_global=3, k_per_image=3, out_converted=conv, out_figure=fig)
    assert summary["image_count"] == 2
    assert len(summary["global_palette"]) == 3
    assert fig.exists() and (conv / "palette_summary.json").exists()
    # Dominant swatch should be close to warm sand (~#D8CEC0) and present in both images
    top = summary["global_palette"][0]
    assert top["image_count"] == 2
    assert top["pixel_share"] > 0.50


def test_variant_multi_cameras_and_mood_prompt():
    av = apply_variant(load_variant("optie_1"))
    geo = variant_geometry(av)
    cams = geo["variant"].get("cameras") or {}
    assert {"living_to_kitchen", "kitchen_to_dining", "dining_to_living", "living_front"} <= set(cams)
    # Features offsets are exported for Blender sink/hob/oven placement
    island = next(it for it in geo["items"] if it["id"] == "K_counter")
    assert any(f["role"] == "sink" for f in island["feature_offsets"])
    assert any(f["role"] == "hob" for f in island["feature_offsets"])

    style = load_style("warm_minimal_playful")
    prompt = build_mood_prompt(geo, style, "living_to_kitchen")
    assert "STRICT GEOMETRY LOCK" in prompt
    assert style.title in prompt
    assert "#D8CEC0" in prompt


def test_variant_grid_compositor(tmp_path):
    a = tmp_path / "blender.png"
    b = tmp_path / "mood.png"
    Image.new("RGB", (600, 400), (220, 210, 195)).save(a)
    Image.new("RGB", (600, 400), (195, 150, 120)).save(b)
    grid = compose_variant_grid(
        [("optie_1", {"living_to_kitchen": a}), ("optie_2", {"living_to_kitchen": b})],
        ["living_to_kitchen"],
        tmp_path / "grid.png",
        title="Compare",
        cell_w=300,
    )
    assert grid is not None and grid.exists()


def test_blender_run_styled_args():
    spec = importlib.util.spec_from_file_location("blender_run_styled", ROOT / "scripts/blender/run.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)

    _, jobs, extra = mod.parse(["--variant", "optie_1", "--style", "warm_minimal_playful", "--passes", "--compare"])
    assert mod.extract_style_name(extra) == "warm_minimal_playful"
    assert mod.renders_subdir_for(extra) == "views/warm_minimal_playful"
    cmd = mod.blender_cmd("blender", jobs[0], extra)
    assert "--style" in cmd and "warm_minimal_playful" in cmd
    assert "--renders-subdir" in cmd and "views/warm_minimal_playful" in cmd
    assert cmd[cmd.index("--passes-dir") + 1].endswith("derived/optie_1/_work/passes/warm_minimal_playful")
    assert "--compare" not in cmd


def test_recursive_palette_and_exterior_mood_prompts(tmp_path):
    """Multi-board subdirectories extract cleanly and camera-aware prompts inject front/rear site views."""
    b1 = tmp_path / "insp" / "board-a"
    b2 = tmp_path / "insp" / "board-b"
    b1.mkdir(parents=True)
    b2.mkdir(parents=True)
    Image.new("RGB", (80, 80), (200, 160, 120)).save(b1 / "01.png")
    Image.new("RGB", (80, 80), (115, 126, 75)).save(b2 / "01.png")

    summary = extract_palette(
        tmp_path / "insp",
        name="multi",
        k_global=2,
        k_per_image=2,
        out_converted=tmp_path / "conv",
        out_figure=tmp_path / "fig.png",
    )
    assert summary["image_count"] == 2
    assert summary["images"] == ["board-a/01.png", "board-b/01.png"]

    collage = compose_reference_collage(
        [b1 / "01.png", b2 / "01.png"], tmp_path / "ref.png", cols=2, tile_w=100, tile_h=100
    )
    assert collage.exists()

    av = apply_variant(load_variant("optie_1"))
    geo = variant_geometry(av)
    style = load_style("tirol_main")

    rear_prompt = build_mood_prompt(geo, style, "living_to_kitchen")
    assert "ACTUAL SITE EXTERIOR THROUGH WINDOWS" in rear_prompt
    assert "back garden" in rear_prompt.lower()
    assert "front street" not in rear_prompt.lower()

    front_prompt = build_mood_prompt(geo, style, "living_front")
    assert "ACTUAL SITE EXTERIOR THROUGH WINDOWS" in front_prompt
    assert "front street" in front_prompt.lower()
    assert "pollarded" in front_prompt.lower()

    # Verify camera_exterior_photos resolves matching front/rear photos cleanly
    fake_tuin = tmp_path / "data" / "tuin"
    fake_tuin.mkdir(parents=True)
    (fake_tuin / "front.avif").write_bytes(b"")
    (fake_tuin / "back_2.avif").write_bytes(b"")
    assert [p.name for p in camera_exterior_photos(style, "living_front", root=tmp_path)] == ["front.avif"]
    assert [p.name for p in camera_exterior_photos(style, "living_to_kitchen", root=tmp_path)] == ["back_2.avif"]
    assert style.exterior is not None
    assert (ROOT / style.exterior.front_view_backdrop).exists()
    assert (ROOT / style.exterior.rear_view_backdrop).exists()


def test_styled_render_status_fresh_stale_and_missing(tmp_path):
    import os

    now = 1_800_000_000.0
    missing = styled_render_status("optie_1", "tirol_main", derived_dir=tmp_path, now=now)
    assert missing["status"] == "missing"
    assert missing["layer1_count"] == 0 and missing["mood_count"] == 0

    eye_dir = tmp_path / "optie_1" / "views" / "tirol_main" / "eye"
    mood_dir = tmp_path / "optie_1" / "views" / "tirol_main" / "mood"
    eye_dir.mkdir(parents=True)
    mood_dir.mkdir(parents=True)
    l1 = eye_dir / "living_to_kitchen.png"
    m1 = mood_dir / "living_to_kitchen_mood.png"
    l1.write_bytes(b"png")
    m1.write_bytes(b"png")

    # Fresh (2h old)
    os.utime(l1, (now - 2 * 3600, now - 2 * 3600))
    os.utime(m1, (now - 1 * 3600, now - 1 * 3600))
    fresh = styled_render_status("optie_1", "tirol_main", derived_dir=tmp_path, now=now)
    assert fresh["status"] == "fresh"
    assert not fresh["layer1_stale"] and not fresh["mood_stale"]
    assert fresh["layer1_oldest_age_h"] == 2.0

    # Stale mood (> 24h old)
    os.utime(m1, (now - 30 * 3600, now - 30 * 3600))
    stale = styled_render_status("optie_1", "tirol_main", derived_dir=tmp_path, now=now)
    assert stale["status"] == "stale"
    assert not stale["layer1_stale"] and stale["mood_stale"]
    assert stale["mood_oldest_age_h"] == 30.0
    assert "confirm" in stale["action"]


def test_image_tile_material_needs_existing_texture_and_size():
    import pytest
    from pydantic import ValidationError

    from tirol.style.model import MaterialSpec

    ok = MaterialSpec(
        color="#CCA77B", pattern="image_tile", texture="assets/textures/floor_versailles_oak_600.jpg", tile_size_mm=600
    )
    assert ok.tile_size_mm == 600
    with pytest.raises(ValidationError):
        MaterialSpec(color="#CCA77B", pattern="image_tile", texture="assets/textures/floor_versailles_oak_600.jpg")
    with pytest.raises(ValidationError):
        MaterialSpec(color="#CCA77B", pattern="image_tile", texture="assets/textures/missing.jpg", tile_size_mm=600)


def test_tirol_main_owner_material_choices():
    m = load_style("tirol_main").materials
    f = m["floor"]
    assert f.pattern == "image_tile" and "kubus" in f.texture
    # Blender maps one image repeat to tile_size_mm x tile_size_y_mm (scripts/blender/materials.py::_image_tile),
    # so the image aspect must match or the 60/120-degree rhombi would render sheared/stretched.
    w, h = Image.open(ROOT / f.texture).size
    assert abs((w / h) / (f.tile_size_mm / f.tile_size_y_mm) - 1) < 0.002
    assert m["kitchen_island_fronts"].metallic >= 0.8 and m["kitchen_island_worktop"].metallic >= 0.8
    assert (
        m["rvs_fittings"].pattern == "brushed_metal" and m["rvs_fittings"].metallic >= 0.8
    )  # brushed RVS faucets and kitchen sink (WC flush plate is white)


def test_rear_garden_photo_stands_at_the_hedge_at_true_scale():
    import pytest

    sys.path.insert(0, str(ROOT / "scripts/blender"))
    import garden_photo as gp

    size = Image.open(ROOT / "data/converted/tuin/rear_garden_backdrop.png").size
    assert size == (gp.CROP_W, gp.CROP_H)
    x0, x1, z0, z1 = gp.backdrop_rect()
    assert (x1 - x0) / (z1 - z0) == pytest.approx(size[0] / size[1])  # not stretched
    m_per_px = (z1 - z0) / size[1]
    assert z1 - (gp.HORIZON_PX - gp.CROP_Y) * m_per_px == pytest.approx(gp.EYE_Z)  # horizon at eye height
    assert z1 - (gp.HEDGE_FOOT_PX - gp.CROP_Y) * m_per_px == pytest.approx(0)  # hedge stands on the ground
    assert 14.7 < gp.TERRACE_EDGE_Y < gp.HEDGE_Y  # beyond the extension (y 14 702)


def test_shared_cameras_partial_override_and_fov():
    import pytest

    from tirol.cameras import (
        DEFAULT_EYE_LEVEL,
        birdseye_camera,
        camera_spec,
        vertical_fov,
    )
    from tirol.style import visibility

    # Partial variant.camera override (only lens) must merge onto DEFAULT_EYE_LEVEL instead of returning None
    geo = {"variant": {"camera": {"lens": 22.0}, "cameras": {}}}
    spec = camera_spec(geo, "eye_level")
    assert spec is not None
    assert spec.lens == 22.0
    assert spec.location == tuple(DEFAULT_EYE_LEVEL["location"][:2])
    assert spec.target == tuple(DEFAULT_EYE_LEVEL["target"][:2])
    assert visibility.camera_spec(geo, "eye_level") == spec

    # Base-plan camera resolves when no variant dict is present
    base_spec = camera_spec({}, "living_to_garden")
    assert base_spec is not None and base_spec.lens == 18.0
    assert camera_spec({}, "dining_to_shed") is not None
    assert camera_spec({}, "unknown_camera") is None

    # Bird's-eye and vertical FOV
    be = birdseye_camera((0.0, 0.0, 5000.0, 10000.0), is_variant=True)
    assert be["lens"] == 38.0 and be["location"][2] == 14000.0
    assert vertical_fov(18.0, 960, 640) == pytest.approx(67.3801, abs=1e-3)
    assert vertical_fov(18.0, 640, 960) == pytest.approx(90.0, abs=1e-3)
