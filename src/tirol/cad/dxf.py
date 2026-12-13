"""Architectural R2010 DXF exporter for base plans and design variants.

Produces a layered, hatched, dimensioned CAD drawing framed on an A3 portrait
sheet at 1:50 scale (297 x 420 mm -> 14,850 x 21,000 mm model space) compatible
with LibreCAD, FreeCAD, QCAD, and AutoCAD.

Units: millimetres (INSUNITS = 4). Axes follow plan.json (+x party wall, +y garden).
"""

from __future__ import annotations

import math
import textwrap
from pathlib import Path
from typing import TYPE_CHECKING

import ezdxf
from ezdxf.enums import TextEntityAlignment
from shapely.geometry import Polygon
from shapely.ops import polylabel, unary_union

from tirol.design.checks_common import load_bearing_state
from tirol.design.seating import dining_chair_slots, has_own_chairs
from tirol.export import opening_boxes
from tirol.paths import outputs
from tirol.plan import Plan, footprint, room_polygon, wall_solid
from tirol.stair import stair_layout

if TYPE_CHECKING:
    from tirol.design.apply import AppliedVariant, PlacedItem

# A3 Portrait (297 x 420 mm) at 1:50 scale in model space (mm)
SHEET_SCALE = 50
PAPER_W_MM = 297.0
PAPER_H_MM = 420.0
SHEET_W = PAPER_W_MM * SHEET_SCALE  # 14,850 mm
SHEET_H = PAPER_H_MM * SHEET_SCALE  # 21,000 mm
SHEET_MARGIN = 10.0 * SHEET_SCALE  # 500 mm (10 mm paper border)
TITLE_BLOCK_H = 44.0 * SHEET_SCALE  # 2,200 mm (44 mm paper height)

PLAN_CUT_Z_MM = 1200.0  # standard architectural plan cut height

# (layer_name, ACI color, linetype, lineweight in 0.01 mm, plot_on)
LAYERS: list[tuple[str, int, str, int, bool]] = [
    ("A-WALL-LOAD", 7, "Continuous", 50, True),
    ("A-WALL-UNCERT", 8, "Continuous", 35, True),
    ("A-WALL-PART", 9, "Continuous", 25, True),
    ("A-WALL-NEW", 3, "Continuous", 35, True),
    ("A-WALL-DEMO", 1, "DASHED", 25, True),
    ("A-WALL-HATCH", 252, "Continuous", 13, True),
    ("A-DOOR", 32, "Continuous", 20, True),
    ("A-DOOR-SWING", 34, "DASHED", 13, True),
    ("A-GLAZ", 5, "Continuous", 25, True),
    ("A-OPEN", 8, "DASHED", 18, True),
    ("A-AREA", 253, "Continuous", 13, True),
    ("A-AREA-TEXT", 7, "Continuous", 18, True),
    ("A-FIXT", 8, "Continuous", 20, True),
    ("A-FURN", 142, "Continuous", 18, True),
    ("A-FURN-CLEAR", 252, "DASHED", 13, False),  # OFF by default; toggle in CAD to inspect clearances
    ("A-ROOF", 140, "DASHED", 18, True),
    ("A-UTIL", 6, "DASHED", 18, True),
    ("A-NEIGH", 9, "DASHED", 13, True),
    ("A-DIMS", 7, "Continuous", 15, True),
    ("A-ANNO-TB", 7, "Continuous", 25, True),
]


def _setup_doc() -> ezdxf.document.Drawing:
    doc = ezdxf.new("R2010", setup=True)
    doc.units = ezdxf.units.MM
    doc.header["$INSUNITS"] = 4
    doc.header["$MEASUREMENT"] = 1
    doc.header["$LTSCALE"] = 250.0
    doc.header["$LWDISPLAY"] = 1
    for name, color, ltype, lw, is_on in LAYERS:
        layer = doc.layers.add(name, color=color, linetype=ltype, lineweight=lw)
        if not is_on:
            layer.off()
    # Architectural dimension style (mm, whole integers, text above line)
    dim = doc.dimstyles.new("TIROL_ARCH")
    dim.dxf.dimtxt = 135.0
    dim.dxf.dimasz = 85.0
    dim.dxf.dimexe = 90.0
    dim.dxf.dimexo = 80.0
    dim.dxf.dimgap = 55.0
    dim.dxf.dimdec = 0
    dim.dxf.dimtad = 1
    dim.dxf.dimtih = 0
    dim.dxf.dimtoh = 0
    dim.dxf.dimclrd = 7
    dim.dxf.dimclre = 7
    dim.dxf.dimclrt = 7
    return doc


def _box_poly(b: dict) -> Polygon:
    ca, sa = math.cos(b["angle_rad"]), math.sin(b["angle_rad"])
    hl, hd = b["length"] / 2, b["depth"] / 2
    cx, cy = b["center"]
    return Polygon(
        [(cx + ca * u - sa * v, cy + sa * u + ca * v) for u, v in [(-hl, -hd), (hl, -hd), (hl, hd), (-hl, hd)]]
    )


def _iter_polygons(geom) -> list[Polygon]:
    if geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [geom]
    if hasattr(geom, "geoms"):
        out: list[Polygon] = []
        for g in geom.geoms:
            out.extend(_iter_polygons(g))
        return out
    return []


def _add_poly_with_hatch(
    msp,
    poly: Polygon,
    outline_layer: str,
    hatch_pattern: str,
    hatch_scale: float,
    hatch_color: int,
    hatch_angle: float = 0.0,
) -> None:
    ext = [(round(x, 1), round(y, 1)) for x, y in list(poly.exterior.coords)[:-1]]
    if len(ext) < 3:
        return
    msp.add_lwpolyline(ext, close=True, dxfattribs={"layer": outline_layer})
    holes = [
        [(round(x, 1), round(y, 1)) for x, y in list(ring.coords)[:-1]]
        for ring in poly.interiors
        if len(ring.coords) >= 4
    ]
    for h in holes:
        msp.add_lwpolyline(h, close=True, dxfattribs={"layer": outline_layer})
    hatch = msp.add_hatch(color=hatch_color, dxfattribs={"layer": "A-WALL-HATCH"})
    hatch.set_pattern_fill(hatch_pattern, scale=hatch_scale, angle=hatch_angle)
    hatch.paths.add_polyline_path(ext, is_closed=True)
    for h in holes:
        hatch.paths.add_polyline_path(h, is_closed=True)


def _wall_layer_and_hatch(wall: dict, added_ids: set[str]) -> tuple[str, str, float, int]:
    """Return (outline_layer, hatch_pattern, hatch_scale, hatch_color)."""
    if wall["id"] in added_ids or wall.get("added_by_variant"):
        return ("A-WALL-NEW", "ANSI32", 18.0, 3)
    lb = load_bearing_state(wall)
    if lb == "yes":
        return ("A-WALL-LOAD", "ANSI31", 14.0, 8)
    if lb == "unknown":
        return ("A-WALL-UNCERT", "ANSI37", 20.0, 9)
    return ("A-WALL-PART", "ANSI31", 28.0, 252)


def _draw_walls(msp, plan: Plan, boxes: list[dict], added_ids: set[str]) -> None:
    by_wall: dict[str, list[Polygon]] = {}
    unscoped: list[Polygon] = []
    for b in boxes:
        if b.get("z0", 0) <= PLAN_CUT_Z_MM and b.get("z1", 2100) >= PLAN_CUT_Z_MM:
            poly = _box_poly(b)
            wid = b.get("wall")
            if wid:
                by_wall.setdefault(wid, []).append(poly)
            else:
                unscoped.append(poly)
    global_cutter = unary_union(unscoped) if unscoped else None
    for w in plan.walls:
        solid = wall_solid(w)
        wall_cuts = list(by_wall.get(w["id"], ()))
        if global_cutter is not None:
            wall_cuts.append(global_cutter)
        cut = solid.difference(unary_union(wall_cuts)) if wall_cuts else solid
        layer, pat, scale, hcol = _wall_layer_and_hatch(w, added_ids)
        for piece in _iter_polygons(cut):
            if piece.area < 200.0:  # drop tiny slivers (< ~14 x 14 mm)
                continue
            _add_poly_with_hatch(msp, piece, layer, pat, scale, hcol)


def _draw_removed_walls(msp, removed_walls: list[dict]) -> None:
    for w in removed_walls:
        solid = wall_solid(w)
        for piece in _iter_polygons(solid):
            _add_poly_with_hatch(msp, piece, "A-WALL-DEMO", "ANSI31", 32.0, 1, hatch_angle=90.0)
        c = solid.representative_point()
        (x1, y1), (x2, y2) = w["path"][0], w["path"][-1]
        ang = math.degrees(math.atan2(y2 - y1, x2 - x1))
        ang = (ang + 180) % 360 - 180
        if ang > 90:
            ang -= 180
        elif ang <= -90:
            ang += 180
        msp.add_text(
            "DEMOLISH",
            height=110,
            dxfattribs={"layer": "A-WALL-DEMO", "rotation": ang},
        ).set_placement((c.x, c.y), align=TextEntityAlignment.MIDDLE_CENTER)


def _draw_door_swing(msp, b: dict, wall: dict, swing: dict) -> None:
    ang = b["angle_rad"]
    d = (math.cos(ang), math.sin(ang))
    n_left = (-math.sin(ang), math.cos(ang))
    n = n_left if swing.get("into") == "left" else (-n_left[0], -n_left[1])
    t = wall["thickness"]
    cx, cy = b["center"][0] + n[0] * t / 2, b["center"][1] + n[1] * t / 2
    L = b["length"]
    e1 = (cx - d[0] * L / 2, cy - d[1] * L / 2)
    e2 = (cx + d[0] * L / 2, cy + d[1] * L / 2)
    axis = 0 if abs(d[0]) >= abs(d[1]) else 1
    lo, hi = (e1, e2) if e1[axis] <= e2[axis] else (e2, e1)
    leaves = (
        [(lo, hi), (hi, lo)]
        if b["kind"] == "door_pair"
        else [(lo, hi) if swing.get("hinge", "start") == "start" else (hi, lo)]
    )
    radius = L / 2 if b["kind"] == "door_pair" else L
    a_open = math.degrees(math.atan2(n[1], n[0]))
    for hinge, other in leaves:
        a_closed = math.degrees(math.atan2(other[1] - hinge[1], other[0] - hinge[0]))
        if round((a_open - a_closed) % 360) == 90:
            t1, t2 = a_closed, a_open
        else:
            t1, t2 = a_open, a_closed
        # Open door leaf (thickened 40 mm double-line leaf or crisp single line)
        tip = (hinge[0] + n[0] * radius, hinge[1] + n[1] * radius)
        msp.add_line(hinge, tip, dxfattribs={"layer": "A-DOOR"})
        msp.add_arc(hinge, radius=radius, start_angle=t1, end_angle=t2, dxfattribs={"layer": "A-DOOR-SWING"})


def _wpt(cx: float, cy: float, ca: float, sa: float, u: float, v: float) -> tuple[float, float]:
    return (round(cx + ca * u - sa * v, 1), round(cy + sa * u + ca * v, 1))


def _draw_openings(msp, plan: Plan, boxes: list[dict]) -> None:
    openings_by_id = {o["id"]: o for o in plan.openings}
    for b in boxes:
        o = openings_by_id[b["id"]]
        wall = plan.wall(o["wall"])
        ca, sa = math.cos(b["angle_rad"]), math.sin(b["angle_rad"])
        hl = b["length"] / 2
        ht = wall["thickness"] / 2
        cx, cy = b["center"]

        # Four corners aligned to exact wall thickness
        p_bl = _wpt(cx, cy, ca, sa, -hl, -ht)
        p_br = _wpt(cx, cy, ca, sa, hl, -ht)
        p_tr = _wpt(cx, cy, ca, sa, hl, ht)
        p_tl = _wpt(cx, cy, ca, sa, -hl, ht)
        kind = b["kind"]
        if kind == "window":
            # Outer sill lines, jambs, and double glazing panes
            msp.add_lwpolyline([p_bl, p_br, p_tr, p_tl], close=True, dxfattribs={"layer": "A-GLAZ"})
            msp.add_line(_wpt(cx, cy, ca, sa, -hl, -20), _wpt(cx, cy, ca, sa, hl, -20), dxfattribs={"layer": "A-GLAZ"})
            msp.add_line(_wpt(cx, cy, ca, sa, -hl, 20), _wpt(cx, cy, ca, sa, hl, 20), dxfattribs={"layer": "A-GLAZ"})
        elif kind == "sliding_door":
            # Jambs + two offset sliding leaves
            msp.add_line(p_bl, p_tl, dxfattribs={"layer": "A-DOOR"})
            msp.add_line(p_br, p_tr, dxfattribs={"layer": "A-DOOR"})
            msp.add_line(
                _wpt(cx, cy, ca, sa, -hl, -18), _wpt(cx, cy, ca, sa, hl * 0.1, -18), dxfattribs={"layer": "A-DOOR"}
            )
            msp.add_line(
                _wpt(cx, cy, ca, sa, -hl * 0.1, 18), _wpt(cx, cy, ca, sa, hl, 18), dxfattribs={"layer": "A-DOOR"}
            )
        elif kind in ("door", "door_pair"):
            # Door jambs + thin threshold line
            msp.add_line(p_bl, p_tl, dxfattribs={"layer": "A-DOOR"})
            msp.add_line(p_br, p_tr, dxfattribs={"layer": "A-DOOR"})
            msp.add_line(
                _wpt(cx, cy, ca, sa, -hl, 0), _wpt(cx, cy, ca, sa, hl, 0), dxfattribs={"layer": "A-DOOR-SWING"}
            )
            if o.get("swing"):
                _draw_door_swing(msp, b, wall, o["swing"])
        else:
            # Open wall passage: dashed lintel lines on both wall faces
            msp.add_line(p_bl, p_br, dxfattribs={"layer": "A-OPEN"})
            msp.add_line(p_tl, p_tr, dxfattribs={"layer": "A-OPEN"})


def _draw_rooms(msp, plan: Plan, avoid_geom=None) -> None:
    for r in plan.rooms:
        p = room_polygon(r)
        msp.add_lwpolyline(r["polygon"], close=True, dxfattribs={"layer": "A-AREA"})
        free = p.buffer(-150)
        if avoid_geom is not None and not free.is_empty:
            free = free.difference(avoid_geom)
        if free.is_empty or free.area < 0.35e6:
            free = p
        if free.geom_type != "Polygon":
            free = max(getattr(free, "geoms", [free]), key=lambda g: g.area)
        try:
            c = polylabel(free, tolerance=25)
        except Exception:  # noqa: BLE001
            c = free.representative_point()
        h = r.get("ceiling_height")
        small = p.area < 3.0e6
        char_h = 100.0 if small else 140.0
        name_lines = textwrap.wrap(r["name_en"], width=16 if small else 24)
        lines = [*name_lines, f"{p.area / 1e6:.1f} m2"]
        if h:
            lines.append(f"h={h / 1000:.2f} m")
        mt = msp.add_mtext("\\P".join(lines), dxfattribs={"layer": "A-AREA-TEXT", "char_height": char_h})
        mt.set_location((round(c.x, 1), round(c.y, 1)), attachment_point=5)  # MIDDLE_CENTER


def _draw_fixtures(msp, plan: Plan) -> None:
    levels = plan.raw.get("levels")
    for f in plan.fixtures:
        poly = Polygon(f["polygon"])
        attribs = {"layer": "A-FIXT", "linetype": "DASHED"} if f.get("z0", 0) >= 1500 else {"layer": "A-FIXT"}
        msp.add_lwpolyline(f["polygon"], close=True, dxfattribs=attribs)
        if "stair" in f.get("kind", ""):
            lay = stair_layout(f, levels)
            if lay is not None:
                for st in lay["steps"][1:]:
                    (p1, p2) = st["front"]
                    msp.add_line(
                        (round(p1[0], 1), round(p1[1], 1)),
                        (round(p2[0], 1), round(p2[1], 1)),
                        dxfattribs={"layer": "A-FIXT"},
                    )
                x0, y0, x1, y1 = lay["box"]
                midx = (x0 + x1) / 2.0
                if lay["turn"]:
                    y_turn = y0 + lay["straight_length"] + lay["width"] / 2.0
                    ex = x0 + 120.0 if lay["turn"] == "left" else x1 - 120.0
                    dx_s = -1.0 if lay["turn"] == "left" else 1.0
                    msp.add_line((midx, y0 + 150.0), (midx, y_turn), dxfattribs={"layer": "A-FIXT"})
                    msp.add_line((midx, y_turn), (ex, y_turn), dxfattribs={"layer": "A-FIXT"})
                    msp.add_line((ex - dx_s * 170.0, y_turn - 120.0), (ex, y_turn), dxfattribs={"layer": "A-FIXT"})
                    msp.add_line((ex - dx_s * 170.0, y_turn + 120.0), (ex, y_turn), dxfattribs={"layer": "A-FIXT"})
                else:
                    msp.add_line((midx, y0 + 150.0), (midx, y1 - 150.0), dxfattribs={"layer": "A-FIXT"})
                    msp.add_line((midx - 140.0, y1 - 320.0), (midx, y1 - 150.0), dxfattribs={"layer": "A-FIXT"})
                    msp.add_line((midx + 140.0, y1 - 320.0), (midx, y1 - 150.0), dxfattribs={"layer": "A-FIXT"})
            else:
                minx, miny, maxx, maxy = poly.bounds
                y = miny + 220.0
                while y < maxy - 60.0:
                    msp.add_line((minx, y), (maxx, y), dxfattribs={"layer": "A-FIXT"})
                    y += 220.0
                midx = (minx + maxx) / 2
                msp.add_line((midx, miny + 150), (midx, maxy - 150), dxfattribs={"layer": "A-FIXT"})
                msp.add_line((midx - 140, maxy - 320), (midx, maxy - 150), dxfattribs={"layer": "A-FIXT"})
                msp.add_line((midx + 140, maxy - 320), (midx, maxy - 150), dxfattribs={"layer": "A-FIXT"})


def _draw_item(msp, it: PlacedItem, chair_centres: list[tuple[float, float]] | None = None) -> None:
    """Draw a clean architectural 2D CAD symbol for a placed furniture/fixture item."""
    w, d = it.w, it.d
    hw, hd = w / 2, d / 2

    def wp(lx: float, ly: float) -> tuple[float, float]:
        x, y = it.local_to_world(lx, ly)
        return (round(x, 1), round(y, 1))

    def rect(x0: float, y0: float, x1: float, y1: float, layer: str = "A-FURN") -> None:
        msp.add_lwpolyline([wp(x0, y0), wp(x1, y0), wp(x1, y1), wp(x0, y1)], close=True, dxfattribs={"layer": layer})

    def draw_chair_slot(lx_m: float, ly_m: float, yaw_deg: float) -> None:
        cx, cy = lx_m * 1000.0, ly_m * 1000.0
        ang = math.radians(yaw_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        cw, cd = 190.0, 110.0  # 380 x 220 mm chair plan symbol
        pts = [wp(cx + ca * u - sa * v, cy + sa * u + ca * v) for u, v in ((-cw, -cd), (cw, -cd), (cw, cd), (-cw, cd))]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "A-FURN"})

    key = it.lib.key
    if key.startswith("dining_table_round") or key == "rug_round":
        msp.add_circle(wp(0, 0), radius=hw, dxfattribs={"layer": "A-FURN"})
    elif key == "dining_table_oval":
        pts = [wp(hw * math.cos(2 * math.pi * k / 32), hd * math.sin(2 * math.pi * k / 32)) for k in range(32)]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "A-FURN"})
    elif it.lib.shape == "organic":
        pts = [(round(x, 1), round(y, 1)) for x, y in list(it.footprint.exterior.coords)[:-1]]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "A-FURN"})
    elif it.lib.shape == "u" and it.lib.l_leg:
        # U-shaped sofa (e.g. sofa_fat_joe_u): true U outline + backrest along +y + chaise division lines
        pts = [(round(x, 1), round(y, 1)) for x, y in list(it.footprint.exterior.coords)[:-1]]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "A-FURN"})
        back = 220.0
        leg = min(it.lib.l_leg, w, d)
        msp.add_line(wp(-hw, hd - back), wp(hw, hd - back), dxfattribs={"layer": "A-FURN"})
        msp.add_line(wp(-hw + leg, hd - back), wp(-hw + leg, hd - leg), dxfattribs={"layer": "A-FURN"})
        msp.add_line(wp(hw - leg, hd - back), wp(hw - leg, hd - leg), dxfattribs={"layer": "A-FURN"})
    elif it.lib.l_leg:  # L-shaped item (sofa_l): true outline + back-rest lines along both outer edges
        pts = [(round(x, 1), round(y, 1)) for x, y in list(it.footprint.exterior.coords)[:-1]]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "A-FURN"})
        back = 220.0
        msp.add_line(wp(-hw, hd - back), wp(hw - back, hd - back), dxfattribs={"layer": "A-FURN"})
        msp.add_line(wp(hw - back, hd - back), wp(hw - back, -hd), dxfattribs={"layer": "A-FURN"})
    else:
        rect(-hw, -hd, hw, hd)

    # Category-specific architectural CAD detail
    if it.lib.counter or key in (
        "kitchen_run",
        "kitchen_island",
        "kitchen_peninsula",
        "kitchen_counter_through_wall",
        "sink_unit",
        "hob_unit",
        "dishwasher",
    ):
        # Worktop inner edge + feature symbols
        for feat in it.spec.features:
            fx, fy = feat.offset - hw, -feat.depth
            if feat.role == "sink":
                rect(fx - 260, fy - 210, fx + 260, fy + 210)
                msp.add_circle(wp(fx, fy), radius=35, dxfattribs={"layer": "A-FURN"})
            elif feat.role == "hob":
                rect(fx - 300, fy - 240, fx + 300, fy + 240)
                for bx, by in [(-130, -100), (130, -100), (-130, 100), (130, 100)]:
                    msp.add_circle(wp(fx + bx, fy + by), radius=70, dxfattribs={"layer": "A-FURN"})
            elif feat.role == "dishwasher":
                msp.add_line(wp(fx - 260, fy - 240), wp(fx + 260, fy + 240), dxfattribs={"layer": "A-FURN"})
                msp.add_line(wp(fx - 260, fy + 240), wp(fx + 260, fy - 240), dxfattribs={"layer": "A-FURN"})
        if key == "sink_unit" and not it.spec.features:
            rect(-260, -210, 260, 210)
            msp.add_circle(wp(0, 0), radius=35, dxfattribs={"layer": "A-FURN"})
        elif key == "hob_unit" and not it.spec.features:
            rect(-300, -240, 300, 240)
            for bx, by in [(-130, -100), (130, -100), (-130, 100), (130, 100)]:
                msp.add_circle(wp(bx, by), radius=70, dxfattribs={"layer": "A-FURN"})
    elif key.startswith("dining_table"):
        if not (chair_centres and has_own_chairs((it.spec.x, it.spec.y), w, d, chair_centres)):
            for lx_m, ly_m, yaw_deg, _accent in dining_chair_slots(key, w, d):
                draw_chair_slot(lx_m, ly_m, yaw_deg)
    elif key == "dining_chair":
        msp.add_line(wp(-hw, hd - 90), wp(hw, hd - 90), dxfattribs={"layer": "A-FURN"})
    elif key in ("sofa_2", "sofa_3", "sofa_1_5", "sofa_corner", "armchair") or key.startswith("armchair_"):
        # Backrest at +y (front is -y); armless lounge chairs omit side arms
        back = min(220.0, d * 0.25)
        if key in ("armchair_luca", "armchair_plump"):
            msp.add_line(wp(-hw, hd - back), wp(hw, hd - back), dxfattribs={"layer": "A-FURN"})
            msp.add_line(wp(-hw * 0.85, 0), wp(hw * 0.85, 0), dxfattribs={"layer": "A-FURN"})
        else:
            arm = min(180.0, w * 0.14)
            msp.add_line(wp(-hw + arm, hd - back), wp(hw - arm, hd - back), dxfattribs={"layer": "A-FURN"})
            msp.add_line(wp(-hw + arm, -hd), wp(-hw + arm, hd), dxfattribs={"layer": "A-FURN"})
            msp.add_line(wp(hw - arm, -hd), wp(hw - arm, hd), dxfattribs={"layer": "A-FURN"})
    elif key in ("toilet_wall_hung", "toilet_floor"):
        # Cistern at back (+y) + bowl towards front (-y)
        msp.add_line(wp(-hw, hd - 160), wp(hw, hd - 160), dxfattribs={"layer": "A-FURN"})
        msp.add_circle(wp(0, -hd * 0.25), radius=min(hw * 0.78, hd * 0.38), dxfattribs={"layer": "A-FURN"})
    elif key == "toilet_bowl_wall_hung":
        # Wall-hung bowl (koof behind at +y): wall-mount / flush plate line + ceramic bowl
        msp.add_line(wp(-hw * 0.7, hd - 40), wp(hw * 0.7, hd - 40), dxfattribs={"layer": "A-FURN"})
        msp.add_circle(wp(0, -hd * 0.15), radius=min(hw * 0.82, hd * 0.68), dxfattribs={"layer": "A-FURN"})
    elif key in ("washbasin", "hand_basin"):
        msp.add_circle(wp(0, -hd * 0.15), radius=min(hw * 0.65, hd * 0.62), dxfattribs={"layer": "A-FURN"})
        msp.add_line(wp(0, hd), wp(0, hd - min(60.0, hd * 0.45)), dxfattribs={"layer": "A-FURN"})
    elif key == "washbasin_double":
        r = min(hw * 0.36, hd * 0.62)
        for sx in (-hw / 2, hw / 2):
            msp.add_circle(wp(sx, -hd * 0.15), radius=r, dxfattribs={"layer": "A-FURN"})
            msp.add_line(wp(sx, hd), wp(sx, hd - min(60.0, hd * 0.45)), dxfattribs={"layer": "A-FURN"})
    elif key == "bed_double":
        msp.add_line(wp(-hw, hd - 120), wp(hw, hd - 120), dxfattribs={"layer": "A-FURN"})
        rect(-hw + 120, hd - 520, -80, hd - 160)
        rect(80, hd - 520, hw - 120, hd - 160)
        msp.add_line(wp(-hw, 120), wp(hw, 120), dxfattribs={"layer": "A-FURN"})
    elif "shower" in key:
        msp.add_line(wp(-hw, -hd), wp(hw, hd), dxfattribs={"layer": "A-FURN"})
        msp.add_line(wp(-hw, hd), wp(hw, -hd), dxfattribs={"layer": "A-FURN"})
        msp.add_circle(wp(0, 0), radius=50, dxfattribs={"layer": "A-FURN"})
    elif "bath" in key:
        rect(-hw + 90, -hd + 90, hw - 90, hd - 90)
        msp.add_circle(wp(0, -hd + 260), radius=45, dxfattribs={"layer": "A-FURN"})

    # Short item label
    label = it.spec.label or it.lib.name.split(" (")[0].split(",")[0]
    if len(label) > 16:
        label = label[:15] + "."
    if it.w >= 450 and it.d >= 350 and not it.lib.soft:
        ang = (it.spec.rotation + 180) % 360 - 180
        if ang > 90:
            ang -= 180
        elif ang <= -90:
            ang += 180
        msp.add_text(
            label,
            height=85,
            dxfattribs={"layer": "A-FURN", "rotation": ang},
        ).set_placement(wp(0, 0), align=TextEntityAlignment.MIDDLE_CENTER)

    # Clearance zones onto A-FURN-CLEAR (OFF by default)
    for cpoly in it.clearances.values():
        pts = [(round(x, 1), round(y, 1)) for x, y in list(cpoly.exterior.coords)[:-1]]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "A-FURN-CLEAR"})


def _draw_context_and_services(msp, plan: Plan, av: AppliedVariant | None) -> None:
    for f in plan.roof_features:
        if "polygon" in f:
            pts = f["polygon"]
            msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "A-ROOF"})
            if len(pts) >= 4:
                msp.add_line(pts[0], pts[2], dxfattribs={"layer": "A-ROOF"})
                msp.add_line(pts[1], pts[3], dxfattribs={"layer": "A-ROOF"})
            c = room_polygon(f).representative_point()
            msp.add_text(f.get("name_nl", f["id"]), height=95, dxfattribs={"layer": "A-ROOF"}).set_placement(
                (c.x, c.y), align=TextEntityAlignment.MIDDLE_CENTER
            )
    for n in plan.raw.get("neighbours", []):
        if "polygon" in n:
            msp.add_lwpolyline(n["polygon"], close=True, dxfattribs={"layer": "A-NEIGH"})
            c = room_polygon(n).representative_point()
            msp.add_text(
                f"{n.get('owner', '')} {n.get('kind', '')}".strip(), height=90, dxfattribs={"layer": "A-NEIGH"}
            ).set_placement((c.x, c.y), align=TextEntityAlignment.MIDDLE_CENTER)
    for d in plan.drainage:
        x, y = d["point"]
        msp.add_circle((x, y), radius=75, dxfattribs={"layer": "A-UTIL"})
        msp.add_text("HWA", height=85, dxfattribs={"layer": "A-UTIL"}).set_placement(
            (x + 110, y), align=TextEntityAlignment.MIDDLE_LEFT
        )
    # Soil stack marker + variant drain runs
    shaft = next((w for w in plan.walls if w["id"] == "W_shaft"), None)
    if shaft is not None:
        sc = wall_solid(shaft).centroid
        msp.add_circle((sc.x, sc.y), radius=90, dxfattribs={"layer": "A-UTIL"})
        if av is not None:
            for it in av.items:
                if it.has_drain:
                    fp = it.feature_points()
                    tx, ty = fp.get("sink") or fp.get("tap") or (it.spec.x, it.spec.y)
                    msp.add_line((sc.x, sc.y), (tx, ty), dxfattribs={"layer": "A-UTIL"})


def _house_inner_bounds(plan: Plan, base: Plan | None = None) -> tuple[float, float, float, float]:
    """Derive 1985 house inner (x0, y0, x1, y1) dynamically from plan walls (falling back to base/rooms/footprint)."""
    walls = {w["id"]: w for w in plan.walls}
    base_walls = {w["id"]: w for w in base.walls} if base is not None else {}

    def _wcoord(wid: str, axis: int) -> float | None:
        w = walls.get(wid) or base_walls.get(wid)
        return float(w["path"][0][axis]) if w else None

    x0 = _wcoord("W_left", 0)
    y0 = _wcoord("W_front", 1)
    x1 = _wcoord("W_party", 0)
    y1 = _wcoord("W_rear_orig", 1)
    if None in (x0, y0, x1, y1):
        living = next((r for r in plan.rooms if r["id"] == "R_living"), None)
        if living is not None:
            rminx, rminy, rmaxx, rmaxy = room_polygon(living).bounds
            x0 = rminx if x0 is None else x0
            y0 = rminy if y0 is None else y0
            x1 = rmaxx if x1 is None else x1
            y1 = rmaxy if y1 is None else y1
    fp_minx, fp_miny, fp_maxx, fp_maxy = footprint(plan).bounds
    return (
        fp_minx if x0 is None else x0,
        fp_miny if y0 is None else y0,
        fp_maxx if x1 is None else x1,
        fp_maxy if y1 is None else y1,
    )


def _draw_dimensions(msp, plan: Plan, base: Plan | None = None) -> None:
    """Emit true CAD linear dimension chains derived directly from plan geometry."""
    fp = footprint(plan)
    minx, miny, maxx, maxy = fp.bounds
    hx0, hy0, hx1, hy1 = _house_inner_bounds(plan, base)

    def hdim(x1: float, x2: float, y_base: float, y_dim: float) -> None:
        if abs(x2 - x1) < 100:
            return
        d = msp.add_linear_dim(
            base=(0, y_dim),
            p1=(round(x1, 1), round(y_base, 1)),
            p2=(round(x2, 1), round(y_base, 1)),
            angle=0,
            dimstyle="TIROL_ARCH",
            dxfattribs={"layer": "A-DIMS"},
        )
        d.render()

    def vdim(y1: float, y2: float, x_base: float, x_dim: float) -> None:
        if abs(y2 - y1) < 100:
            return
        d = msp.add_linear_dim(
            base=(x_dim, 0),
            p1=(round(x_base, 1), round(y1, 1)),
            p2=(round(x_base, 1), round(y2, 1)),
            angle=90,
            dimstyle="TIROL_ARCH",
            dxfattribs={"layer": "A-DIMS"},
        )
        d.render()

    # Bottom horizontal chains: 1985 house inner width + extension + overall width
    hdim(hx0, hx1, miny, miny - 750.0)
    if minx < hx0 - 300.0:
        hdim(minx, hx0, miny, miny - 750.0)
    hdim(minx, maxx, miny, miny - 1400.0)

    # Top horizontal chain: overall rear width
    hdim(minx, maxx, maxy, maxy + 750.0)

    # Right vertical chains: 1985 house depth, extension depth, overall depth
    vdim(hy0, hy1, maxx, maxx + 750.0)
    if maxy > hy1 + 300.0:
        vdim(hy1, maxy, maxx, maxx + 750.0)
    vdim(miny, maxy, maxx, maxx + 1450.0)

    # Left vertical chain: overall left extent
    vdim(miny, maxy, minx, minx - 750.0)


def _draw_sheet_and_title_block(
    msp,
    plan: Plan,
    title: str,
    subtitle: str,
    is_variant: bool,
) -> tuple[tuple[float, float], tuple[float, float]]:
    """Frame the drawing in A3 Portrait 1:50 with a bottom title block, legend, and scale bar."""
    minx, miny, maxx, maxy = footprint(plan).bounds
    cx = (minx + maxx) / 2.0
    # Place sheet horizontally centered on footprint; bottom sits below dim chains + title block
    x0 = round(cx - SHEET_W / 2.0, 1)
    x1 = round(x0 + SHEET_W, 1)
    # Position vertically so footprint + bottom dims sit cleanly above the title block
    usable_y0 = TITLE_BLOCK_H + SHEET_MARGIN
    usable_h = SHEET_H - SHEET_MARGIN - usable_y0
    cy_fp = (miny + maxy) / 2.0
    y0 = round(cy_fp - (usable_y0 + usable_h / 2.0) - 420.0, 1)
    y1 = round(y0 + SHEET_H, 1)

    # Outer paper boundary (A3 portrait at 1:50) and inner border
    msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": "A-ANNO-TB"})
    ix0, iy0, ix1, iy1 = x0 + SHEET_MARGIN, y0 + SHEET_MARGIN, x1 - SHEET_MARGIN, y1 - SHEET_MARGIN
    msp.add_lwpolyline([(ix0, iy0), (ix1, iy0), (ix1, iy1), (ix0, iy1)], close=True, dxfattribs={"layer": "A-ANNO-TB"})

    # Title block band at bottom of inner frame
    tb_top = iy0 + TITLE_BLOCK_H
    msp.add_line((ix0, tb_top), (ix1, tb_top), dxfattribs={"layer": "A-ANNO-TB"})

    # Divide title block into 3 columns: Project/Title (left), Legend (middle), Meta/Scale (right)
    c1 = ix0 + 6700.0
    c2 = ix0 + 10450.0
    msp.add_line((c1, iy0), (c1, tb_top), dxfattribs={"layer": "A-ANNO-TB"})
    msp.add_line((c2, iy0), (c2, tb_top), dxfattribs={"layer": "A-ANNO-TB"})

    # Left column: Project + Drawing Title + wrapped subtitle
    msp.add_text("TIROL 104, UTRECHT — GROUND FLOOR", height=180, dxfattribs={"layer": "A-ANNO-TB"}).set_placement(
        (ix0 + 200, tb_top - 340), align=TextEntityAlignment.MIDDLE_LEFT
    )
    msp.add_text(title, height=155, dxfattribs={"layer": "A-ANNO-TB"}).set_placement(
        (ix0 + 200, tb_top - 740), align=TextEntityAlignment.MIDDLE_LEFT
    )
    sub_lines = textwrap.wrap(subtitle, width=54)[:2]
    for idx, sl in enumerate(sub_lines):
        msp.add_text(sl, height=115, dxfattribs={"layer": "A-ANNO-TB"}).set_placement(
            (ix0 + 200, tb_top - 1080 - idx * 210), align=TextEntityAlignment.MIDDLE_LEFT
        )

    # Graphic scale bar 0 .. 5 m in left column bottom
    sb_x, sb_y = ix0 + 220, iy0 + 280
    for m in range(5):
        sx0, sx1 = sb_x + m * 1000.0, sb_x + (m + 1) * 1000.0
        msp.add_lwpolyline(
            [(sx0, sb_y), (sx1, sb_y), (sx1, sb_y + 120), (sx0, sb_y + 120)],
            close=True,
            dxfattribs={"layer": "A-ANNO-TB"},
        )
        if m % 2 == 0:
            h = msp.add_hatch(color=7, dxfattribs={"layer": "A-ANNO-TB"})
            h.set_solid_fill()
            h.paths.add_polyline_path([(sx0, sb_y), (sx1, sb_y), (sx1, sb_y + 120), (sx0, sb_y + 120)], is_closed=True)
    for m in (0, 1, 2, 5):
        msp.add_text(f"{m} m", height=105, dxfattribs={"layer": "A-ANNO-TB"}).set_placement(
            (sb_x + m * 1000.0, sb_y + 240), align=TextEntityAlignment.BOTTOM_CENTER
        )

    # Middle column: Layer legend
    legend_rows = [
        ("A-WALL-LOAD", "Load-bearing wall"),
        ("A-WALL-PART", "Partition wall"),
        ("A-WALL-UNCERT", "Uncertain structure"),
        ("A-GLAZ", "Window glazing"),
        ("A-DOOR", "Door + swing"),
    ]
    if is_variant:
        legend_rows.extend([("A-WALL-NEW", "New wall (variant)"), ("A-WALL-DEMO", "Demolish wall")])
    ly = tb_top - 260
    step = min(280.0, (TITLE_BLOCK_H - 360.0) / max(len(legend_rows), 1))
    for layer_name, desc in legend_rows:
        msp.add_line((c1 + 200, ly), (c1 + 700, ly), dxfattribs={"layer": layer_name})
        msp.add_text(desc, height=110, dxfattribs={"layer": "A-ANNO-TB"}).set_placement(
            (c1 + 850, ly), align=TextEntityAlignment.MIDDLE_LEFT
        )
        ly -= step

    # Right column: Scale, Sheet, Date, Version, Orientation
    meta = plan.raw.get("meta", {})
    meta_lines = [
        f"SCALE:  1:{SHEET_SCALE} (A3 Portrait)",
        "UNITS:  mm (metric)",
        f"PLAN:   v{meta.get('version', '0.2')} ({meta.get('updated', '')})",
        "AXES:   +X party wall | +Y garden",
        "SOURCE: model/plan.json (single source)",
    ]
    my = tb_top - 320
    for line in meta_lines:
        msp.add_text(line, height=115, dxfattribs={"layer": "A-ANNO-TB"}).set_placement(
            (c2 + 200, my), align=TextEntityAlignment.MIDDLE_LEFT
        )
        my -= 360

    return (x0, y0), (x1, y1)


def _finalize_extents(doc: ezdxf.document.Drawing, pmin: tuple[float, float], pmax: tuple[float, float]) -> None:
    doc.header["$EXTMIN"] = (pmin[0], pmin[1], 0.0)
    doc.header["$EXTMAX"] = (pmax[0], pmax[1], 0.0)
    doc.header["$LIMMIN"] = (pmin[0], pmin[1])
    doc.header["$LIMMAX"] = (pmax[0], pmax[1])


def export_plan_dxf(plan: Plan, out: Path | None = None) -> Path:
    """Export the base ground-floor Plan as an architectural R2010 DXF."""
    doc = _setup_doc()
    msp = doc.modelspace()
    boxes = opening_boxes(plan)

    _draw_rooms(msp, plan)
    _draw_fixtures(msp, plan)
    _draw_walls(msp, plan, boxes, added_ids=set())
    _draw_openings(msp, plan, boxes)
    _draw_context_and_services(msp, plan, av=None)
    _draw_dimensions(msp, plan)
    pmin, pmax = _draw_sheet_and_title_block(
        msp,
        plan,
        title="Current Situation (Base Model)",
        subtitle="Architectural plan — cut at z = 1200 mm",
        is_variant=False,
    )
    _finalize_extents(doc, pmin, pmax)

    out_path = Path(out) if out is not None else outputs().dxf
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(out_path)
    return out_path


def export_variant_dxf(av: AppliedVariant, out: Path | None = None) -> Path:
    """Export an AppliedVariant as an architectural R2010 DXF with demolition/new walls & furniture."""
    doc = _setup_doc()
    msp = doc.modelspace()
    boxes = opening_boxes(av.plan)
    added_wall_ids = {w["id"] for w in av.added_walls}
    avoid = unary_union([it.footprint for it in av.items if not it.lib.soft]) if av.items else None

    _draw_rooms(msp, av.plan, avoid_geom=avoid)
    _draw_fixtures(msp, av.plan)
    _draw_removed_walls(msp, av.removed_walls)
    _draw_walls(msp, av.plan, boxes, added_ids=added_wall_ids)
    _draw_openings(msp, av.plan, boxes)
    chair_centres = [(it.spec.x, it.spec.y) for it in av.items if it.lib.key == "dining_chair"]
    for it in av.items:
        if not it.lib.key.startswith("person_"):  # scale figures are for the renders, not the CAD hand-off
            _draw_item(msp, it, chair_centres=chair_centres)
    _draw_context_and_services(msp, av.plan, av=av)
    _draw_dimensions(msp, av.plan, base=av.base)
    pmin, pmax = _draw_sheet_and_title_block(
        msp,
        av.plan,
        title=f"Variant: {av.name} [{av.variant.status}]",
        subtitle=av.variant.title,
        is_variant=True,
    )
    _finalize_extents(doc, pmin, pmax)

    out_path = Path(out) if out is not None else outputs(av.name).dxf
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(out_path)
    return out_path
