"""Tests for the static client-side web showcase generator (`tirol build-web`)."""

from __future__ import annotations

import json
from pathlib import Path

from tirol.web.build import build_web, parse_report_md, short_variant_label


def test_short_variant_label() -> None:
    assert short_variant_label("optie_1") == "Option I"
    assert short_variant_label("optie_4") == "Option IV"
    assert short_variant_label("custom_layout") == "Custom Layout"


def test_parse_report_md_extracts_counts_metrics_and_sections() -> None:
    sample = """# check-variant optie_1: OK

**0 errors, 2 warnings, 1 info**

## Clearance zones

- **warning**: K_island (kitchen_island): back clearance (1000 mm) 26% blocked by W_rear_orig `K_island, W_rear_orig`

## Structure

- **warning**: X_right (exterior_extension) removed: load-bearing - needs structural engineer `X_right`
- **info**: items against load-bearing walls `K_tall_col`

## Metrics

- Room area: 90.6 m2 (dining 13.2, hall 4.5, kitchen 32.4, living 27.8)
- Counter length: 3000 mm
- Work triangle: sink-hob 1450 mm, hob-fridge 3393 mm, fridge-sink 4835 mm, sum 9678 mm

| Route from front door | Narrowest width (mm) |
|---|---:|
| living | 1210 |
| kitchen work zone | 980 |

- Clear height after floor build-up: R_living 2450, R_kitchen 2350
"""
    parsed = parse_report_md(sample)
    assert parsed["ok"] is True
    assert parsed["errors"] == 0
    assert parsed["warnings"] == 2
    assert parsed["info"] == 1
    assert parsed["total_area_m2"] == 90.6
    assert parsed["zone_areas"]["living"] == 27.8
    assert parsed["counter_length_mm"] == 3000
    assert parsed["work_triangle"] == {"sink_hob": 1450, "hob_fridge": 3393, "fridge_sink": 4835, "sum": 9678}
    assert parsed["walkways"] == [
        {"route": "living", "width_mm": 1210},
        {"route": "kitchen work zone", "width_mm": 980},
    ]
    assert parsed["clear_heights"] == [
        {"room": "R_living", "height_mm": 2450},
        {"room": "R_kitchen", "height_mm": 2350},
    ]
    assert len(parsed["sections"]) == 2
    assert parsed["sections"][0]["title"] == "Clearance zones"
    assert parsed["sections"][0]["items"][0]["refs"] == "K_island, W_rear_orig"


def test_build_web_generates_complete_static_site(tmp_path: Path) -> None:
    out_dir = tmp_path / "site"
    manifest = build_web(out_dir, variants=["optie_1", "optie_4"], quality=70, max_width=800)

    # Static shell + offline manifest.js + GitHub Pages .nojekyll
    assert (out_dir / "index.html").is_file()
    assert (out_dir / "assets" / "styles.css").is_file()
    assert (out_dir / "assets" / "app.js").is_file()
    assert (out_dir / ".nojekyll").is_file()
    assert (out_dir / "data" / "manifest.json").is_file()
    assert (out_dir / "data" / "manifest.js").is_file()

    reloaded = json.loads((out_dir / "data" / "manifest.json").read_text(encoding="utf-8"))
    assert reloaded["schema_version"] == 1
    assert [v["name"] for v in reloaded["variants"]] == ["optie_1", "optie_4"]

    v1, v4 = reloaded["variants"]
    assert v1["short_label"] == "Option I"
    assert "living_to_kitchen" in v1["geometry"]["cameras"]
    assert v1["report"]["total_area_m2"] is not None

    # Styled renders + paired AI mood render for optie_1
    v1_views = v1["styles"]["warm_minimal_playful"]["views"]
    living_view = next(v for v in v1_views if v["id"] == "living_to_kitchen")
    assert (out_dir / living_view["src"]).is_file()
    assert "mood" in living_view
    assert (out_dir / living_view["mood"]["src"]).is_file()
    assert living_view["w"] <= 800

    # Multi-camera styled renders + paired AI mood render for optie_4
    assert {"living_to_kitchen", "kitchen_to_dining", "dining_to_living", "living_front"} <= set(
        v4["geometry"]["cameras"]
    )
    v4_views = v4["styles"]["warm_minimal_playful"]["views"]
    v4_living = next(v for v in v4_views if v["id"] == "living_to_kitchen")
    assert (out_dir / v4_living["src"]).is_file()
    assert "mood" in v4_living
    assert (out_dir / v4_living["mood"]["src"]).is_file()

    # 2D plans converted to WebP
    assert (out_dir / v1["plan_images"]["plan"]["src"]).is_file()
    assert (out_dir / v1["plan_images"]["compare"]["src"]).is_file()

    # Active style palette included
    assert "warm_minimal_playful" in manifest["styles"]
    assert len(manifest["styles"]["warm_minimal_playful"]["palette"]) >= 4
