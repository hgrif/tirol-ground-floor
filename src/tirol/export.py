"""Export plan.json to derived formats: geometry.json (for Blender, stdlib-readable) and DXF (CAD / Sweet Home 3D)."""

from __future__ import annotations

import itertools
import json
import math

import ezdxf
from shapely.geometry import Polygon

from tirol.plan import ROOT, Plan, footprint, room_polygon, wall_solid

DERIVED = ROOT / "model/derived"


def _coords(poly: Polygon) -> list[list[float]]:
    return [[round(x, 1), round(y, 1)] for x, y in list(poly.exterior.coords)[:-1]]


def opening_boxes(plan: Plan) -> list[dict]:
    """Resolve each opening to a cutter box: centre (x, y), length along wall, angle, z range."""
    boxes = []
    for o in plan.openings:
        w = plan.wall(o["wall"])
        pts = w["path"]
        if "segment" in o:
            (x1, y1), (x2, y2) = pts[o["segment"]], pts[o["segment"] + 1]
            seg_len = math.dist((x1, y1), (x2, y2))
            margin = min(150, seg_len * 0.1)
            length = seg_len - 2 * margin
            cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
            ang = math.atan2(y2 - y1, x2 - x1)
        else:
            key, axis = ("x_range", 0) if "x_range" in o else ("y_range", 1)
            a, b = o[key]
            mid = (a + b) / 2
            # pick the axis-aligned path segment that spans the opening range
            for p, q in itertools.pairwise(pts):
                if p[1 - axis] == q[1 - axis] and min(p[axis], q[axis]) <= mid <= max(p[axis], q[axis]):
                    break
            else:
                raise ValueError(f"opening {o['id']}: no axis-aligned segment of {w['id']} spans {key}={o[key]}")
            ang = math.atan2(q[1] - p[1], q[0] - p[0])
            length = b - a
            cx, cy = (mid, p[1]) if axis == 0 else (p[0], mid)
        # shift the centre into the wall body (half thickness to the grow side)
        sign = 1 if w["grow"] == "left" else -1
        nx, ny = -math.sin(ang) * sign, math.cos(ang) * sign
        t = w["thickness"]
        boxes.append(
            {
                "id": o["id"],
                "kind": o["kind"],
                "center": [round(cx + nx * t / 2, 1), round(cy + ny * t / 2, 1)],
                "length": round(length, 1),
                "depth": t + 40,
                "angle_rad": round(ang, 5),
                "z0": o.get("sill", 0),
                "z1": o.get("sill", 0) + o.get("height", 2100),
            }
        )
    return boxes


_DEFAULT = object()


def export_geometry(plan: Plan, out=_DEFAULT) -> dict:
    """Build geometry.json; write it to `out` (default model/derived/geometry.json, None = don't write)."""
    geo = {
        "units": "mm",
        "walls": [
            {"id": w["id"], "polygon": _coords(wall_solid(w)), "height": w["height"], "type": w["type"]}
            for w in plan.walls
        ],
        "rooms": [
            {
                "id": r["id"],
                "name": r["name_en"],
                "polygon": r["polygon"],
                "ceiling_height": r.get("ceiling_height", 2400),
            }
            for r in plan.rooms
        ],
        "openings": opening_boxes(plan),
        "fixtures": [{"id": f["id"], "kind": f["kind"], "polygon": f["polygon"]} for f in plan.fixtures],
        "roof_features": [
            {"id": f["id"], "kind": f["kind"], "polygon": f["polygon"]} for f in plan.roof_features if "polygon" in f
        ],
        "drainage": [{"id": d["id"], "point": d["point"]} for d in plan.drainage],
        "footprint": _coords(footprint(plan)),
    }
    if out is _DEFAULT:
        out = DERIVED / "geometry.json"
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(geo, indent=1))
    return geo


def export_dxf(plan: Plan) -> None:
    doc = ezdxf.new(setup=True)
    doc.units = ezdxf.units.MM
    msp = doc.modelspace()
    for layer, colour in [("WALLS", 7), ("ROOMS", 3), ("OPENINGS", 1), ("FIXTURES", 5), ("TEXT", 2)]:
        doc.layers.add(layer, color=colour)
    for w in plan.walls:
        msp.add_lwpolyline(_coords(wall_solid(w)), close=True, dxfattribs={"layer": "WALLS"})
    for r in plan.rooms:
        p = room_polygon(r)
        msp.add_lwpolyline(r["polygon"], close=True, dxfattribs={"layer": "ROOMS"})
        c = p.representative_point()
        msp.add_text(f"{r['name_en']} {p.area / 1e6:.1f} m2", height=150, dxfattribs={"layer": "TEXT"}).set_placement(
            (c.x, c.y), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER
        )
    for f in plan.fixtures:
        msp.add_lwpolyline(f["polygon"], close=True, dxfattribs={"layer": "FIXTURES"})
    for b in opening_boxes(plan):
        ca, sa = math.cos(b["angle_rad"]), math.sin(b["angle_rad"])
        hl, hd = b["length"] / 2, b["depth"] / 2
        cx, cy = b["center"]
        pts = [(cx + ca * u - sa * v, cy + sa * u + ca * v) for u, v in [(-hl, -hd), (hl, -hd), (hl, hd), (-hl, hd)]]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "OPENINGS"})
    doc.saveas(DERIVED / "ground_floor.dxf")
