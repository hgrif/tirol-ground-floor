"""Tests for architectural R2010 DXF generation (base plan + design variants)."""

from __future__ import annotations

from pathlib import Path

import ezdxf
from shapely.geometry import Polygon

from tirol.cad.dxf import export_plan_dxf, export_variant_dxf
from tirol.cad.librecad import render_dxf_ezdxf
from tirol.design.apply import apply_variant, load_variant
from tirol.plan import ROOT, Plan, wall_solid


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


def test_dxf_winder_stair_and_dynamic_house_dimensions(tmp_path):
    import copy

    plan = Plan.load()
    out = export_plan_dxf(plan, out=tmp_path / "base.dxf")
    doc = ezdxf.readfile(str(out))
    msp = doc.modelspace()

    # Winder stair must emit diagonal (non-axis-aligned) fan tread lines on A-FIXT
    fixt_lines = [e for e in msp.query("LINE") if e.dxf.layer == "A-FIXT"]
    diagonal = [e for e in fixt_lines if abs(e.dxf.start.x - e.dxf.end.x) > 5 and abs(e.dxf.start.y - e.dxf.end.y) > 5]
    assert len(diagonal) >= 4  # winder fan treads + arrow wings

    # Mutating W_party / W_rear_orig updates DXF dimension chains dynamically (no hardcoded 5200/8400)
    raw2 = copy.deepcopy(plan.raw)
    party = next(w for w in raw2["walls"] if w["id"] == "W_party")
    for pt in party["path"]:
        pt[0] = 5350
    rear = next(w for w in raw2["walls"] if w["id"] == "W_rear_orig")
    for pt in rear["path"]:
        pt[1] = 8550
    out2 = export_plan_dxf(Plan(raw2), out=tmp_path / "mutated.dxf")
    doc2 = ezdxf.readfile(str(out2))
    dim_vals = {round(e.get_measurement()) for e in doc2.modelspace().query("DIMENSION")}
    assert 5350 in dim_vals
    assert 8550 in dim_vals
    assert 5200 not in dim_vals and 8400 not in dim_vals


def test_dxf_opening_cuts_only_host_wall(tmp_path):
    from tirol.cad.dxf import _draw_walls, _setup_doc

    plan = Plan(
        {
            "walls": [
                {
                    "id": "W_a",
                    "path": [[0, 0], [2000, 0]],
                    "thickness": 200,
                    "grow": "right",
                    "height": 2400,
                    "type": "partition",
                },
                {
                    "id": "W_b",
                    "path": [[1000, 0], [1000, 1000]],
                    "thickness": 200,
                    "grow": "right",
                    "height": 2400,
                    "type": "partition",
                },
            ],
            "rooms": [],
            "openings": [],
        }
    )
    # An opening scoped to W_a whose depth overlaps W_b at y=0..20 must NOT nibble W_b
    boxes = [
        {
            "id": "O1",
            "wall": "W_a",
            "kind": "door",
            "center": [1000.0, -100.0],
            "length": 800.0,
            "depth": 300.0,
            "angle_rad": 0.0,
            "z0": 0,
            "z1": 2100,
        }
    ]
    doc = _setup_doc()
    msp = doc.modelspace()
    _draw_walls(msp, plan, boxes, added_ids=set())
    polys = [
        Polygon([(p[0], p[1]) for p in e.get_points()])
        for e in msp.query("LWPOLYLINE")
        if e.dxf.layer == "A-WALL-PART" and e.closed
    ]
    total_area = sum(p.area for p in polys)
    # W_a uncut = 2000*200 = 400k, cut by 800*200 = 240k; W_b uncut = 1000*200 = 200k -> total 440k
    assert abs(total_area - 440_000.0) < 500.0


def test_dxf_active_furniture_symbols():
    from tirol.cad.dxf import _draw_item, _setup_doc
    from tirol.design.apply import place_items
    from tirol.design.model import Feature, ItemSpec

    plan = Plan.load()

    def _entities_for(spec: ItemSpec):
        doc = _setup_doc()
        msp = doc.modelspace()
        (it,) = place_items([spec], plan)
        _draw_item(msp, it)
        return [e for e in msp if e.dxf.layer == "A-FURN"]

    # Round D140 -> 1 table circle + 6 chair polylines
    e_round = _entities_for(ItemSpec(id="T_r", type="dining_table_round_d140", x=2000, y=5000))
    assert len([e for e in e_round if e.dxftype() == "CIRCLE"]) == 1
    assert len([e for e in e_round if e.dxftype() == "LWPOLYLINE"]) == 6

    # Organic table -> 1 organic outline (>4 verts) + 8 chair polylines
    e_org = _entities_for(ItemSpec(id="T_o", type="dining_table_organic", x=2000, y=5000))
    org_polys = [e for e in e_org if e.dxftype() == "LWPOLYLINE"]
    assert any(len(list(p.get_points())) > 10 for p in org_polys)
    assert len(org_polys) == 9  # 1 table + 8 chairs

    # Dining table 8 -> 1 rect + 8 chair polylines (3+3 sides + 2 heads)
    e_t8 = _entities_for(ItemSpec(id="T_8", type="dining_table_8", x=2000, y=5000))
    assert len([e for e in e_t8 if e.dxftype() == "LWPOLYLINE"]) == 9

    # kitchen_counter_through_wall draws sink, hob burners, and dishwasher X
    e_kc = _entities_for(
        ItemSpec(
            id="K_tw",
            type="kitchen_counter_through_wall",
            x=2000,
            y=8400,
            features=[
                Feature(role="sink", offset=1000, depth=300),
                Feature(role="hob", offset=2200, depth=300),
                Feature(role="dishwasher", offset=1600, depth=300),
            ],
        )
    )
    assert len([e for e in e_kc if e.dxftype() == "CIRCLE"]) == 5  # 1 sink drain + 4 hob burners
    assert len([e for e in e_kc if e.dxftype() == "LINE"]) == 2  # dishwasher X

    # sofa_fat_joe_u draws U backrest along +y, NOT an L-backrest down through the open right chaise
    e_u = _entities_for(ItemSpec(id="S_u", type="sofa_fat_joe_u", x=2000, y=3000))
    u_lines = [e for e in e_u if e.dxftype() == "LINE"]
    # None of the lines should reach near the chaise front (-hd = 3000 - 850 = 2150)
    assert all(min(ln.dxf.start.y, ln.dxf.end.y) > 2500 for ln in u_lines)
    assert len(u_lines) == 3  # back line + 2 chaise separation lines

    # toilet_bowl_wall_hung, hand_basin, armchairs draw recognizable detail lines/circles
    e_wc = _entities_for(ItemSpec(id="WC", type="toilet_bowl_wall_hung", x=4500, y=1500))
    assert any(e.dxftype() == "CIRCLE" for e in e_wc) and any(e.dxftype() == "LINE" for e in e_wc)
    e_hb = _entities_for(ItemSpec(id="HB", type="hand_basin", x=4500, y=1500))
    assert any(e.dxftype() == "CIRCLE" for e in e_hb) and any(e.dxftype() == "LINE" for e in e_hb)
    for arm_type in ("armchair_luca", "armchair_evani", "armchair_mani", "armchair_plump"):
        e_arm = _entities_for(ItemSpec(id=arm_type, type=arm_type, x=2000, y=3000))
        assert len([e for e in e_arm if e.dxftype() == "LINE"]) >= 2


def test_freecad_script_host_wall_cuts_and_winder_stair(monkeypatch, tmp_path):
    import importlib.util
    import json
    import sys
    import types

    from tirol.export import export_geometry

    # Lightweight fake FreeCAD + Part to verify build_freecad logic without freecadcmd
    class _Vec:
        def __init__(self, x, y, z):
            self.x, self.y, self.z = float(x), float(y), float(z)

    class _BBox:
        def __init__(self, x0, x1, y0, y1, z0, z1):
            self.XMin, self.XMax = x0, x1
            self.YMin, self.YMax = y0, y1
            self.ZMin, self.ZMax = z0, z1
            self.XLength, self.YLength = x1 - x0, y1 - y0

    class _Shape:
        def __init__(self, kind: str, bbox: _BBox, subshapes=None, tag: str = ""):
            self.ShapeType = kind
            self.BoundBox = bbox
            self.SubShapes = subshapes or []
            self.Placement = None
            self.tag = tag
            self.cuts: list = []

        def isNull(self):
            return False

        def extrude(self, v):
            b = self.BoundBox
            return _Shape("Solid", _BBox(b.XMin, b.XMax, b.YMin, b.YMax, b.ZMin, b.ZMax + v.z))

        def cut(self, other):
            self.cuts.append(other)
            return self

        def copy(self):
            return self

    def _make_polygon(vecs):
        xs, ys, zs = [v.x for v in vecs], [v.y for v in vecs], [v.z for v in vecs]
        return _Shape("Wire", _BBox(min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)))

    fc = types.ModuleType("FreeCAD")
    fc.Vector = _Vec
    fc.Rotation = lambda axis, deg: (axis, deg)
    fc.Placement = lambda vec, rot: (vec, rot)
    created_objs: dict[str, object] = {}

    class _Doc:
        def addObject(self, _typ, name):
            obj = types.SimpleNamespace(Name=name, Label=name, Shape=None, children=[], addObject=lambda c: None)
            created_objs[name] = obj
            return obj

        def recompute(self):
            pass

        def saveAs(self, p):
            Path(p).write_text("fcstd")

    fc.newDocument = lambda name: _Doc()
    part = types.ModuleType("Part")
    part.Shape = lambda: _Shape("Null", _BBox(0, 0, 0, 0, 0, 0))
    part.makePolygon = _make_polygon
    part.Face = lambda wire: wire
    part.makeBox = lambda length, d, h, pos: _Shape(
        "Solid", _BBox(pos.x, pos.x + length, pos.y, pos.y + d, pos.z, pos.z + h), tag=f"box:{length}"
    )
    part.makeCompound = lambda subs: _Shape("Compound", _BBox(0, 1, 0, 1, 0, 1), subshapes=list(subs))
    part.export = lambda objs, p: Path(p).write_text("step")

    monkeypatch.setitem(sys.modules, "FreeCAD", fc)
    monkeypatch.setitem(sys.modules, "Part", part)
    monkeypatch.setitem(sys.modules, "Arch", None)
    monkeypatch.setitem(sys.modules, "TechDraw", None)

    spec = importlib.util.spec_from_file_location("build_freecad_test", ROOT / "scripts/cad/build_freecad.py")
    bfc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bfc)

    # 1. Stair built from geometry.json's 13-riser winder layout (treads + risers)
    geo = export_geometry(Plan.load(), out=None)
    stair_fixt = next(f for f in geo["fixtures"] if "stair" in f["kind"])
    stair_shape = bfc._stair_shape(stair_fixt["polygon"], stair_fixt["stair"])
    assert stair_shape is not None
    assert len(stair_shape.SubShapes) == 2 * stair_fixt["stair"]["risers"]  # 13 treads + 13 risers

    # 2. Opening with "wall": "W_a" cuts ONLY W_a even if bbox overlaps W_b
    geo_path = tmp_path / "geo.json"
    geo_path.write_text(
        json.dumps(
            {
                "walls": [
                    {"id": "W_a", "polygon": [[0, 0], [2000, 0], [2000, 200], [0, 200]], "height": 2400},
                    {"id": "W_b", "polygon": [[900, 0], [1100, 0], [1100, 1000], [900, 1000]], "height": 2400},
                ],
                "openings": [
                    {
                        "id": "O1",
                        "wall": "W_a",
                        "kind": "door",
                        "center": [1000, 100],
                        "length": 800,
                        "depth": 300,
                        "angle_rad": 0.0,
                        "z0": 0,
                        "z1": 2100,
                    }
                ],
                "rooms": [],
                "fixtures": [],
                "roof_features": [],
            }
        )
    )
    bfc.build(geo_path, tmp_path / "out", "test_model")
    wa_opening_cuts = [c for c in created_objs["W_a"].Shape.cuts if c.tag == "box:800.0"]
    wb_opening_cuts = [c for c in created_objs["W_b"].Shape.cuts if c.tag == "box:800.0"]
    assert len(wa_opening_cuts) == 1
    assert len(wb_opening_cuts) == 0
