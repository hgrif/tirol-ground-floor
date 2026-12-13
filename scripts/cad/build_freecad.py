"""Headless FreeCAD BIM/CAD builder (runs inside `freecadcmd`, stdlib + FreeCAD only).

Reads `geometry.json` (in mm — native FreeCAD units) and generates:
  - <out>/<name>.FCStd      parametric FreeCAD BIM document (Site/Building/GroundFloor)
  - <out>/<name>.step       ISO 10303-21 STEP solid exchange model
  - <out>/<name>.ifc        BIM IFC model (when ifcopenshell is bundled with FreeCAD)
  - <out>/freecad_plan.svg  headless 2D architectural plan cut at z = 1200 mm (HLR SVG)
  - <out>/freecad_iso.svg   headless 3D isometric cutaway hidden-line drawing (HLR SVG)

Invocation:
  TIROL_FC_GEOMETRY=derived/current/geometry.json \\
  TIROL_FC_OUT=derived/current/model \\
  TIROL_FC_NAME=ground_floor \\
  freecadcmd scripts/cad/build_freecad.py
"""

from __future__ import annotations

import html
import json
import math
import os
import re
import sys
from pathlib import Path

import FreeCAD
import Part

try:
    import Arch
except Exception:  # noqa: BLE001
    Arch = None

try:
    import TechDraw
except Exception:  # noqa: BLE001
    TechDraw = None

PLAN_CUT_Z = 1200.0
CUTAWAY_Z = 2000.0
SLAB_THICKNESS = 20.0


def _resolve_args() -> tuple[Path, Path, str]:
    geom = os.environ.get("TIROL_FC_GEOMETRY")
    out = os.environ.get("TIROL_FC_OUT")
    name = os.environ.get("TIROL_FC_NAME", "ground_floor")
    argv = sys.argv[1:]
    i = 0
    while i < len(argv):
        if argv[i] == "--geometry" and i + 1 < len(argv):
            geom = argv[i + 1]
            i += 2
        elif argv[i] == "--out" and i + 1 < len(argv):
            out = argv[i + 1]
            i += 2
        elif argv[i] == "--name" and i + 1 < len(argv):
            name = argv[i + 1]
            i += 2
        else:
            i += 1
    if not geom or not out:
        raise SystemExit("Set TIROL_FC_GEOMETRY and TIROL_FC_OUT (or pass --geometry and --out)")
    return Path(geom), Path(out), name


def _poly_solid(pts: list[list[float]], z0: float, height: float) -> Part.Shape | None:
    """Create a solid by extruding a closed 2D polygon (mm) from z0 by height."""
    if len(pts) < 3 or height <= 0:
        return None
    clean = [(float(p[0]), float(p[1])) for p in pts]
    if clean[0] == clean[-1]:
        clean = clean[:-1]
    # Remove consecutive duplicates
    dedup = [clean[0]]
    for pt in clean[1:]:
        if math.hypot(pt[0] - dedup[-1][0], pt[1] - dedup[-1][1]) > 1e-3:
            dedup.append(pt)
    if len(dedup) < 3:
        return None
    vecs = [FreeCAD.Vector(x, y, z0) for x, y in dedup]
    vecs.append(vecs[0])
    wire = Part.makePolygon(vecs)
    face = Part.Face(wire)
    if face.isNull():
        return None
    return face.extrude(FreeCAD.Vector(0, 0, height))


def _opening_box_shape(op: dict, depth_override: float | None = None) -> Part.Shape:
    """Create an oriented 3D box for an opening cutter or glazing/door panel."""
    length = float(op["length"])
    depth = float(depth_override if depth_override is not None else op["depth"])
    z0 = float(op.get("z0", 0.0))
    z1 = float(op.get("z1", 2100.0))
    height = max(z1 - z0, 10.0)
    cx, cy = float(op["center"][0]), float(op["center"][1])
    ang_deg = math.degrees(float(op.get("angle_rad", 0.0)))

    box = Part.makeBox(length, depth, height, FreeCAD.Vector(-length / 2.0, -depth / 2.0, z0))
    placement = FreeCAD.Placement(
        FreeCAD.Vector(cx, cy, 0.0),
        FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), ang_deg),
    )
    box.Placement = placement
    return box


def _fixture_height(kind: str) -> float:
    k = kind.lower()
    if "counter" in k:
        return 900.0
    if "fridge" in k or "tall" in k or "cabinet" in k:
        return 1900.0
    if "chimney" in k:
        return 2450.0
    return 1100.0


STAIR_TREAD_T = 40.0  # tread thickness (mm)
STAIR_NOSING = 20.0  # tread overhang past riser board (mm)
STAIR_RISER_T = 18.0  # thin riser board (mm)
STAIR_STRINGER_W = 40.0  # stringer thickness in x (mm)
STAIR_STRINGER_D = 280.0  # stringer depth perpendicular to pitch (mm)
STAIR_STRINGER_UP = 50.0  # stringer top edge above nosing line (mm)


def _stair_from_layout(lay: dict) -> Part.Shape | None:
    """Build stair treads and risers from exact geometry.json `stair` layout (incl. winder turns)."""
    steps = lay.get("steps") or []
    if not steps:
        return None
    rise = float(lay.get("rise") or 190.0)
    parts: list[Part.Shape] = []
    for st in steps:
        poly = st["polygon"]
        z1 = float(st["elevation"])
        tread = _poly_solid(poly, z1 - STAIR_TREAD_T, STAIR_TREAD_T)
        if tread is not None:
            parts.append(tread)
        front = st.get("front")
        if front and len(front) == 2:
            (px, py), (qx, qy) = (float(front[0][0]), float(front[0][1])), (float(front[1][0]), float(front[1][1]))
            cx = sum(float(p[0]) for p in poly) / len(poly)
            cy = sum(float(p[1]) for p in poly) / len(poly)
            nx, ny = -(qy - py), qx - px
            if nx * (cx - px) + ny * (cy - py) < 0:
                nx, ny = -nx, -ny
            ln = math.hypot(nx, ny)
            if ln > 1e-6:
                nx, ny = nx / ln * STAIR_RISER_T, ny / ln * STAIR_RISER_T
                rz0 = max(0.0, z1 - rise)
                rz1 = z1 - STAIR_TREAD_T
                if rz1 > rz0 + 1e-3:
                    riser_poly = [[px, py], [qx, qy], [qx + nx, qy + ny], [px + nx, py + ny]]
                    riser = _poly_solid(riser_poly, rz0, rz1 - rz0)
                    if riser is not None:
                        parts.append(riser)
    return Part.makeCompound(parts) if parts else None


def _stair_shape(pts: list[list[float]], stair: dict | None = None) -> Part.Shape | None:
    """Create stair solid from geometry.json `stair` layout when present, else straight-flight fallback."""
    if stair:
        shape = _stair_from_layout(stair)
        if shape is not None:
            return shape
    xs = [float(p[0]) for p in pts]
    ys = [float(p[1]) for p in pts]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    w = x1 - x0
    run = y1 - y0
    if w <= 10.0 or run <= 10.0:
        return None

    going, riser = 220.0, 190.0
    n = max(1, round(run / going))
    g = run / n
    sw = min(STAIR_STRINGER_W, w / 4.0)
    xi0, xi1 = x0 + sw, x1 - sw
    iw = xi1 - xi0

    parts: list[Part.Shape] = []
    for k in range(n):
        yf = y0 + k * g
        zt = (k + 1) * riser
        # Tread slab spanning between stringers
        ty0 = max(y0, yf - STAIR_NOSING)
        ty1 = yf + g
        parts.append(Part.makeBox(iw, ty1 - ty0, STAIR_TREAD_T, FreeCAD.Vector(xi0, ty0, zt - STAIR_TREAD_T)))
        # Thin riser board lapping cleanly behind the previous tread (starts at z = 0 for k = 0)
        rz0 = max(0.0, k * riser - STAIR_TREAD_T)
        rz1 = zt - STAIR_TREAD_T
        if rz1 > rz0 + 1e-3:
            parts.append(Part.makeBox(iw, STAIR_RISER_T, rz1 - rz0, FreeCAD.Vector(xi0, yf, rz0)))

    # Two sloping stringers along the left (x0..x0 + sw) and right (x1 - sw..x1) edges
    slope = riser / g
    dz = STAIR_STRINGER_D * math.hypot(1.0, slope)
    top_cap = n * riser + STAIR_STRINGER_UP

    def z_top(y: float) -> float:
        return (y - y0) * slope + riser + STAIR_STRINGER_UP

    y_floor = min(y1, y0 + max(0.0, dz - z_top(y0)) / slope)
    y_cap = min(y1, y0 + (top_cap - z_top(y0)) / slope)
    prof = [
        (y0, 0.0),
        (y_floor, 0.0),
        (y1, max(0.0, min(top_cap, z_top(y1) - dz))),
        (y1, top_cap),
        (y_cap, top_cap),
        (y0, z_top(y0)),
    ]
    clean: list[tuple[float, float]] = []
    for pt in prof:
        if not clean or math.hypot(pt[0] - clean[-1][0], pt[1] - clean[-1][1]) > 1e-3:
            clean.append(pt)
    if len(clean) > 2 and math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) <= 1e-3:
        clean.pop()

    if len(clean) >= 3:
        for xa in (x0, x1 - sw):
            vecs = [FreeCAD.Vector(xa, y, z) for y, z in clean]
            vecs.append(vecs[0])
            wire = Part.makePolygon(vecs)
            face = Part.Face(wire)
            if not face.isNull():
                parts.append(face.extrude(FreeCAD.Vector(sw, 0.0, 0.0)))

    return Part.makeCompound(parts) if parts else None


def _bbox_overlaps(a: Part.Shape, b: Part.Shape, tol: float = 1.0) -> bool:
    ba, bb = a.BoundBox, b.BoundBox
    return (
        ba.XMin <= bb.XMax + tol
        and ba.XMax >= bb.XMin - tol
        and ba.YMin <= bb.YMax + tol
        and ba.YMax >= bb.YMin - tol
        and ba.ZMin <= bb.ZMax + tol
        and ba.ZMax >= bb.ZMin - tol
    )


def _set_ifc_type(obj, ifc_type: str | None) -> None:
    if not ifc_type or not hasattr(obj, "IfcType"):
        return
    try:
        enums = list(obj.getEnumerationsOfProperty("IfcType"))
        if ifc_type in enums:
            obj.IfcType = ifc_type
        else:
            spaced = re.sub(r"(?<!^)(?=[A-Z])", " ", ifc_type)
            if spaced in enums:
                obj.IfcType = spaced
    except Exception as exc:  # noqa: BLE001
        print(f"[freecad] NOTE IfcType {ifc_type} skipped: {exc}", flush=True)


def _add_part(doc, group, label: str, shape: Part.Shape, ifc_type: str | None = None, props: dict | None = None):
    """Create an Arch component (if Arch is available) or Part::Feature with clean BIM metadata."""
    safe_name = re.sub(r"[^A-Za-z0-9_]", "_", label)
    if Arch is not None and ifc_type in ("Wall", "Slab", "Window", "Door", "Furniture", "BuildingElementProxy"):
        base = doc.addObject("Part::Feature", f"{safe_name}_Shape")
        base.Shape = shape
        if ifc_type == "Wall":
            obj = Arch.makeWall(base, name=safe_name)
        elif ifc_type == "Slab":
            obj = Arch.makeStructure(base, name=safe_name)
            _set_ifc_type(obj, "Slab")
        else:
            obj = Arch.makeComponent(base, name=safe_name)
            _set_ifc_type(obj, ifc_type)
    else:
        obj = doc.addObject("Part::Feature", safe_name)
        obj.Shape = shape
    obj.Label = label
    if props:
        for k, v in props.items():
            try:
                if not hasattr(obj, k):
                    obj.addProperty("App::PropertyString", k, "Tirol", "")
                setattr(obj, k, str(v))
            except Exception as exc:  # noqa: BLE001
                print(f"[freecad] NOTE property {label}.{k} skipped: {exc}", flush=True)
    group.addObject(obj)
    return obj


def _wrap_hlr_svg(svg_fragment: str, title: str, stroke_ratio: float = 0.0018) -> str:
    """Wrap TechDraw.projectToSVG output in a standalone viewBox-fitted SVG document."""
    num_re = r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"
    xs: list[float] = []
    ys: list[float] = []
    for d_attr in re.findall(r'\bd="([^"]+)"', svg_fragment):
        for m in re.finditer(rf"[ML]\s*({num_re})[,\s]+({num_re})", d_attr):
            xs.append(float(m.group(1)))
            ys.append(float(m.group(2)))
    for m in re.finditer(rf'<circle[^>]*\bcx="({num_re})"[^>]*\bcy="({num_re})"', svg_fragment):
        xs.append(float(m.group(1)))
        ys.append(float(m.group(2)))
    if not xs or not ys:
        xs, ys = [0.0, 1000.0], [0.0, 1000.0]

    # TechDraw.projectToSVG uses transform="scale(1, -1)", flipping Y into [-max(ys), -min(ys)]
    y_flipped = "scale(1, -1)" in svg_fragment or "scale(1,-1)" in svg_fragment
    minx, maxx = min(xs), max(xs)
    miny, maxy = (-max(ys), -min(ys)) if y_flipped else (min(ys), max(ys))
    w = max(maxx - minx, 100.0)
    h = max(maxy - miny, 100.0)
    pad = max(w, h) * 0.06
    vx, vy, vw, vh = minx - pad, miny - pad, w + 2 * pad, h + 2 * pad

    stroke_w = max(w, h) * stroke_ratio
    styled = re.sub(r'stroke-width="[^"]*"', f'stroke-width="{stroke_w:.1f}"', svg_fragment)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vx:.1f} {vy:.1f} {vw:.1f} {vh:.1f}" '
        f'width="1600" height="{round(1600 * vh / vw)}">\n'
        f"  <title>{html.escape(title)}</title>\n"
        f'  <rect x="{vx:.1f}" y="{vy:.1f}" width="{vw:.1f}" height="{vh:.1f}" fill="#ffffff"/>\n'
        f'  <g fill="none" stroke="#111827" stroke-width="{stroke_w:.1f}" '
        'stroke-linecap="round" stroke-linejoin="round">\n'
        f"{styled}\n"
        "  </g>\n"
        "</svg>\n"
    )


def _cap_shape_at_z(shape: Part.Shape, z_max: float) -> Part.Shape:
    """Slice a solid (or compound of solids) cleanly at z = z_max for plan cut (1200 mm) or cutaway (2000 mm)."""
    if shape.isNull():
        return shape
    if shape.ShapeType == "Compound":
        kept = []
        for sub in shape.SubShapes:
            capped = _cap_shape_at_z(sub, z_max)
            if not capped.isNull():
                kept.append(capped)
        return Part.makeCompound(kept) if kept else Part.Shape()
    bb = shape.BoundBox
    if bb.ZMax <= z_max + 1.0:
        return shape
    if bb.ZMin >= z_max - 1.0:
        return Part.Shape()
    pad = 1000.0
    cutter = Part.makeBox(
        max(bb.XLength + 2 * pad, 100.0),
        max(bb.YLength + 2 * pad, 100.0),
        max(bb.ZMax - z_max + pad, 100.0),
        FreeCAD.Vector(bb.XMin - pad, bb.YMin - pad, z_max),
    )
    return shape.cut(cutter)


def build(geometry_path: Path, out_dir: Path, name: str) -> None:
    geo = json.loads(geometry_path.read_text())
    out_dir.mkdir(parents=True, exist_ok=True)

    doc_name = re.sub(r"[^A-Za-z0-9_]", "_", name)
    doc = FreeCAD.newDocument(doc_name)

    # BIM hierarchy
    if Arch is not None:
        site = Arch.makeSite(name="Tirol104_Site")
        building = Arch.makeBuilding(name="Tirol104_House")
        floor = Arch.makeFloor(name="GroundFloor")
        site.addObject(building)
        building.addObject(floor)
        root_container = floor
    else:
        root_container = doc.addObject("App::DocumentObjectGroup", "GroundFloor")

    def _group(gname: str):
        g = doc.addObject("App::DocumentObjectGroup", gname)
        root_container.addObject(g)
        return g

    g_walls = _group("Walls")
    g_openings = _group("Openings")
    g_floors = _group("Floors")
    g_fixtures = _group("Fixtures")
    g_roof = _group("RoofFeatures")
    g_items = _group("Items") if geo.get("items") else None
    g_removed = _group("RemovedWalls") if geo.get("removed_walls") else None

    # Pre-build opening cutter shapes keyed by host wall id (when present in geometry.json)
    openings = geo.get("openings", [])
    cutter_entries = [(op.get("wall"), _opening_box_shape(op)) for op in openings]

    plan_cut_shapes: list[Part.Shape] = []
    iso_cutaway_shapes: list[Part.Shape] = []
    step_objects = []

    # 1. Walls (boolean cut by host-wall openings, falling back to bbox overlap when "wall" is absent)
    for w in geo.get("walls", []):
        solid = _poly_solid(w["polygon"], 0.0, float(w.get("height", 2450.0)))
        if solid is None:
            continue
        wid = w["id"]
        for op_wall, cshape in cutter_entries:
            if (op_wall is not None and op_wall == wid) or (op_wall is None and _bbox_overlaps(solid, cshape)):
                try:
                    solid = solid.cut(cshape)
                except Exception as exc:  # noqa: BLE001
                    print(f"[freecad] NOTE wall {wid} boolean cut skipped: {exc}", flush=True)
        obj = _add_part(
            doc,
            g_walls,
            w["id"],
            solid,
            ifc_type="Wall",
            props={"WallType": w.get("type", ""), "WallStatus": w.get("status", "existing")},
        )
        step_objects.append(obj)
        c_plan = _cap_shape_at_z(solid, PLAN_CUT_Z)
        if not c_plan.isNull():
            plan_cut_shapes.append(c_plan)
        c_iso = _cap_shape_at_z(solid, CUTAWAY_Z)
        if not c_iso.isNull():
            iso_cutaway_shapes.append(c_iso)

    # 2. Openings (glazing panes & door leaves)
    for op in openings:
        kind = op.get("kind", "opening")
        if kind == "window":
            pane = _opening_box_shape(op, depth_override=24.0)
            obj = _add_part(doc, g_openings, op["id"], pane, ifc_type="Window", props={"OpeningKind": kind})
            step_objects.append(obj)
            c_plan = _cap_shape_at_z(pane, PLAN_CUT_Z)
            if not c_plan.isNull():
                plan_cut_shapes.append(c_plan)
        elif kind in ("door", "door_pair", "sliding_door"):
            leaf = _opening_box_shape(op, depth_override=40.0)
            obj = _add_part(doc, g_openings, op["id"], leaf, ifc_type="Door", props={"OpeningKind": kind})
            step_objects.append(obj)

    # 3. Room floor slabs
    for r in geo.get("rooms", []):
        slab = _poly_solid(r["polygon"], -SLAB_THICKNESS, SLAB_THICKNESS)
        if slab is None:
            continue
        obj = _add_part(
            doc,
            g_floors,
            f"{r['id']}_floor",
            slab,
            ifc_type="Slab",
            props={"RoomName": r.get("name", r["id"]), "CeilingHeightMm": r.get("ceiling_height", 2400)},
        )
        step_objects.append(obj)
        iso_cutaway_shapes.append(slab)

    # 4. Base fixtures
    for f in geo.get("fixtures", []):
        kind = f.get("kind", "")
        z0 = float(f.get("z0", 0.0))
        fh = float(f["z1"]) - z0 if "z1" in f else _fixture_height(kind)
        solid = (
            _stair_shape(f["polygon"], f.get("stair")) if "stair" in kind.lower() else _poly_solid(f["polygon"], z0, fh)
        )
        if solid is None:
            continue
        obj = _add_part(doc, g_fixtures, f["id"], solid, ifc_type="BuildingElementProxy", props={"FixtureKind": kind})
        step_objects.append(obj)
        c_plan = _cap_shape_at_z(solid, PLAN_CUT_Z)
        if not c_plan.isNull():
            plan_cut_shapes.append(c_plan)
        iso_cutaway_shapes.append(_cap_shape_at_z(solid, CUTAWAY_Z))

    # 5. Roof features (skylight outline elevated to 2350 mm)
    for rf in geo.get("roof_features", []):
        if "polygon" in rf:
            solid = _poly_solid(rf["polygon"], 2350.0, 120.0)
            if solid is not None:
                _add_part(doc, g_roof, rf["id"], solid, ifc_type="Window", props={"RoofKind": rf.get("kind", "")})

    # 6. Variant furniture items
    if g_items is not None:
        for it in geo.get("items", []):
            if str(it.get("type", "")).startswith("person_"):  # scale figures: renders only, not the BIM model
                continue
            z0 = float(it.get("z0", 0.0))
            h = max(float(it.get("h", 800.0)), 10.0)
            solid = _poly_solid(it["polygon"], z0, h)
            if solid is None:
                continue
            obj = _add_part(
                doc,
                g_items,
                it["id"],
                solid,
                ifc_type="Furniture",
                props={"ItemType": it.get("type", ""), "Category": it.get("category", "")},
            )
            step_objects.append(obj)
            if z0 <= PLAN_CUT_Z:
                c_plan = _cap_shape_at_z(solid, PLAN_CUT_Z)
                if not c_plan.isNull():
                    plan_cut_shapes.append(c_plan)
            iso_cutaway_shapes.append(_cap_shape_at_z(solid, CUTAWAY_Z))

    # 7. Variant removed walls (low 300 mm demolition markers)
    if g_removed is not None:
        for rw in geo.get("removed_walls", []):
            solid = _poly_solid(rw["polygon"], 0.0, 300.0)
            if solid is not None:
                _add_part(doc, g_removed, f"DEMO_{rw['id']}", solid, ifc_type=None, props={"Status": "demolish"})

    doc.recompute()

    # Save native .FCStd (remove prior copy first so FreeCAD does not leave .FCBak clutter)
    fcstd_path = out_dir / f"{name}.FCStd"
    if fcstd_path.exists():
        fcstd_path.unlink()
    doc.saveAs(str(fcstd_path))
    print(f"[freecad] saved {fcstd_path}", flush=True)

    # Export .step
    step_path = out_dir / f"{name}.step"
    if step_objects:
        try:
            Part.export(step_objects, str(step_path))
            print(f"[freecad] exported {step_path}", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"[freecad] WARN STEP export failed: {exc}", flush=True)

    # Export .ifc (if FreeCAD has ifcopenshell bundled)
    ifc_path = out_dir / f"{name}.ifc"
    try:
        import ifcopenshell  # noqa: F401
        import importIFC

        export_roots = [root_container] if Arch is not None else step_objects
        importIFC.export(export_roots, str(ifc_path))
        print(f"[freecad] exported {ifc_path}", flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"[freecad] NOTE IFC export skipped: {exc}", flush=True)

    # Headless vector CAD SVGs via TechDraw.projectToSVG (pure C++ HLR, no Qt GUI)
    if TechDraw is not None:
        title_base = geo.get("variant", {}).get("title") or f"Tirol 104 — {name}"
        if plan_cut_shapes:
            try:
                comp_plan = Part.makeCompound(plan_cut_shapes)
                # Project top-down onto XY plane; flip Y in SVG via direction (0, 0, 1)
                frag = TechDraw.projectToSVG(comp_plan, FreeCAD.Vector(0, 0, 1))
                svg_plan = out_dir / "freecad_plan.svg"
                svg_plan.write_text(
                    _wrap_hlr_svg(frag, f"{title_base} — FreeCAD Plan Cut (z=1200 mm)", stroke_ratio=0.0020)
                )
                print(f"[freecad] exported {svg_plan}", flush=True)
            except Exception as exc:  # noqa: BLE001
                print(f"[freecad] WARN plan SVG failed: {exc}", flush=True)

        if iso_cutaway_shapes:
            try:
                comp_iso = Part.makeCompound([s for s in iso_cutaway_shapes if not s.isNull()]).copy()
                # Rotate into true front-left isometric space so world +Z projects straight UP along (0, 0, 1)
                rot_z = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), -35.0)
                rot_x = FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), -55.0)
                comp_iso.Placement = FreeCAD.Placement(FreeCAD.Vector(0, 0, 0), rot_x.multiply(rot_z))
                frag = TechDraw.projectToSVG(comp_iso, FreeCAD.Vector(0, 0, 1))
                svg_iso = out_dir / "freecad_iso.svg"
                svg_iso.write_text(
                    _wrap_hlr_svg(frag, f"{title_base} — FreeCAD Isometric Cutaway", stroke_ratio=0.0015)
                )
                print(f"[freecad] exported {svg_iso}", flush=True)
            except Exception as exc:  # noqa: BLE001
                print(f"[freecad] WARN iso SVG failed: {exc}", flush=True)


if __name__ in ("__main__", "build_freecad") or os.environ.get("TIROL_FC_GEOMETRY"):
    g_path, o_dir, model_name = _resolve_args()
    build(g_path, o_dir, model_name)
