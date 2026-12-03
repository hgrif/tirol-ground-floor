"""Tests for architectural R2010 DXF generation (base plan + design variants)."""

from __future__ import annotations

import ezdxf
from shapely.geometry import Polygon

from tirol.cad.dxf import export_plan_dxf, export_variant_dxf
from tirol.cad.librecad import render_dxf_ezdxf
from tirol.design.apply import apply_variant, load_variant
from tirol.plan import Plan, wall_solid


def test_base_plan_dxf_structure_and_opening_cuts(tmp_path):
    plan = Plan.load()
    out = export_plan_dxf(plan, out=tmp_path / "ground_floor.dxf")
    assert out.exists()

    doc = ezdxf.readfile(str(out))
    assert doc.dxfversion == "AC1024"  # R2010
    assert doc.header["$INSUNITS"] == 4  # mm

    expected_layers = {
        "A-WALL-LOAD",
        "A-WALL-PART",
        "A-WALL-HATCH",
        "A-DOOR",
        "A-DOOR-SWING",
        "A-GLAZ",
        "A-OPEN",
        "A-AREA",
        "A-AREA-TEXT",
        "A-FIXT",
        "A-ROOF",
        "A-UTIL",
        "A-DIMS",
        "A-ANNO-TB",
    }
    assert expected_layers.issubset({layer.dxf.name for layer in doc.layers})
    assert not doc.layers.get("A-FURN-CLEAR").is_on()

    msp = doc.modelspace()
    assert any(e.dxftype() == "HATCH" for e in msp)
    assert any(e.dxftype() == "DIMENSION" for e in msp)
    assert any(e.dxftype() == "MTEXT" for e in msp)

    # Opening cuts must strictly reduce total drawn wall polygon area vs uncut wall solids
    uncut_area = sum(wall_solid(w).area for w in plan.walls)
    wall_layers = {"A-WALL-LOAD", "A-WALL-UNCERT", "A-WALL-PART", "A-WALL-NEW"}
    drawn_wall_area = 0.0
    for e in msp.query("LWPOLYLINE"):
        if e.dxf.layer in wall_layers and e.closed:
            pts = [(p[0], p[1]) for p in e.get_points()]
            if len(pts) >= 3:
                drawn_wall_area += Polygon(pts).area
    assert 0 < drawn_wall_area < uncut_area


def test_variant_dxf_has_furniture_swings_and_change_layers(tmp_path):
    av = apply_variant(load_variant("optie_2"))
    out = export_variant_dxf(av, out=tmp_path / "optie_2.dxf")
    assert out.exists()

    doc = ezdxf.readfile(str(out))
    msp = doc.modelspace()
    furn_entities = [e for e in msp if e.dxf.layer == "A-FURN"]
    assert len(furn_entities) > 10
    clear_entities = [e for e in msp if e.dxf.layer == "A-FURN-CLEAR"]
    assert len(clear_entities) > 0
    assert any(e.dxftype() == "ARC" and e.dxf.layer == "A-DOOR-SWING" for e in msp)

    if av.removed_walls:
        assert any(e.dxf.layer == "A-WALL-DEMO" for e in msp)
    if av.added_walls:
        assert any(e.dxf.layer == "A-WALL-NEW" for e in msp)

    tb_texts = [e.dxf.text for e in msp.query("TEXT") if e.dxf.layer == "A-ANNO-TB"]
    assert any("optie_2" in t for t in tb_texts)


def test_ezdxf_fallback_renders_pdf_and_png(tmp_path):
    plan = Plan.load()
    dxf = export_plan_dxf(plan, out=tmp_path / "ground_floor.dxf")
    res = render_dxf_ezdxf(dxf, tmp_path / "cad", dpi=72)
    assert res.ok
    assert res.renderer == "ezdxf_fallback"
    assert res.pdf is not None and res.pdf.exists() and res.pdf.stat().st_size > 1000
    assert res.png is not None and res.png.exists() and res.png.stat().st_size > 1000
