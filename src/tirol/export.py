"""Export plan.json to derived formats: geometry.json (for Blender, stdlib-readable) and DXF (CAD)."""

from __future__ import annotations

import itertools
import json
import math

from shapely.geometry import Polygon

from tirol.paths import DERIVED, outputs
from tirol.plan import Plan, footprint, wall_face, wall_solid
from tirol.stair import stair_layout

__all__ = ["DERIVED", "export_dxf", "export_geometry", "opening_boxes"]


def _coords(poly: Polygon) -> list[list[float]]:
    return [[round(x, 1), round(y, 1)] for x, y in list(poly.exterior.coords)[:-1]]


def opening_boxes(plan: Plan) -> list[dict]:
    """Resolve each opening to a cutter box: centre (x, y), length along wall, angle, z range."""
    boxes = []
    for o in plan.openings:
        w = plan.wall(o["wall"])
        pts = w["path"]
        if "segment" in o and "x_range" not in o and "y_range" not in o:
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
            # pick the specified segment, or the first axis-aligned segment that spans the opening range
            if "segment" in o:
                p, q = pts[o["segment"]], pts[o["segment"] + 1]
                if p[1 - axis] != q[1 - axis] or not (min(p[axis], q[axis]) <= mid <= max(p[axis], q[axis])):
                    raise ValueError(
                        f"opening {o['id']}: segment {o['segment']} of {w['id']} does not span {key}={o[key]}"
                    )
            else:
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
                "wall": o["wall"],
                "kind": o["kind"],
                "center": [round(cx + nx * t / 2, 1), round(cy + ny * t / 2, 1)],
                "length": round(length, 1),
                "depth": t + 40,
                "angle_rad": round(ang, 5),
                "z0": o.get("sill", 0),
                "z1": o.get("sill", 0) + o.get("height", 2100),
                **({"swing": o["swing"]} if o.get("swing") else {}),
                **({"leaf": o["leaf"]} if o.get("leaf") else {}),
                **({"frame_color": o["frame_color"]} if o.get("frame_color") else {}),
            }
        )
    return boxes


_DEFAULT = object()


def export_geometry(plan: Plan, out=_DEFAULT) -> dict:
    """Build geometry.json; write it to `out` (default derived/current/geometry.json, None = don't write)."""
    geo = {
        "units": "mm",
        "walls": [
            {
                "id": w["id"],
                "polygon": _coords(wall_solid(w)),
                "height": w["height"],
                "type": w["type"],
                **(
                    {"paint": [{"side": s, "color": c, "face": wall_face(w, s)} for s, c in sorted(w["paint"].items())]}
                    if w.get("paint")
                    else {}
                ),
            }  # accent faces (variant walls_paint)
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
        "fixtures": [
            {
                "id": f["id"],
                "kind": f["kind"],
                "polygon": f["polygon"],
                **({"z0": f["z0"]} if "z0" in f else {}),
                **({"z1": f["z1"]} if "z1" in f else {}),
                **({"stair": lay} if (lay := stair_layout(f, plan.raw.get("levels"))) else {}),
            }
            for f in plan.fixtures
        ],
        "roof_features": [
            {"id": f["id"], "kind": f["kind"], "polygon": f["polygon"]} for f in plan.roof_features if "polygon" in f
        ],
        "drainage": [{"id": d["id"], "point": d["point"]} for d in plan.drainage],
        "footprint": _coords(footprint(plan)),
    }
    # neighbours' structures (context only; Blender draws them, they are not part of the 104 footprint)
    nb = [
        {
            "id": n["id"],
            "owner": n.get("owner", ""),
            "kind": n["kind"],
            "polygon": n["polygon"],
            "top_level": n.get("top_level", 2400),
            "wall_thickness": n.get("wall_thickness", 100),
            "confidence": n.get("confidence", "estimate"),
            **({"door": n["door"]} if n.get("door") else {}),
        }
        for n in plan.raw.get("neighbours", [])
        if "polygon" in n
    ]
    if nb:
        geo["neighbours"] = nb
    if plan.items:  # existing fittings (WC toilet, hand basin): same shape as variant items
        from tirol.design.apply import base_items, items_geometry

        geo["items"] = items_geometry(base_items(plan))
    levels = plan.raw.get("levels") or {}
    if "first_floor_finish" in levels:  # floor-to-floor height: the stair must reach the first floor
        geo["levels"] = {k: levels[k] for k in ("ground_floor_finish", "first_floor_finish") if k in levels}
    # compass bearing of +y (the garden) for daylight; Blender's sun uses it unless a style sets one
    geo["site"] = {"garden_azimuth_deg": plan.garden_azimuth_deg, "confidence": plan.site.get("confidence", "estimate")}
    if out is _DEFAULT:
        out = outputs().geometry
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(geo, indent=1))
    return geo


def export_dxf(plan: Plan, out=None):
    from tirol.cad.dxf import export_plan_dxf

    return export_plan_dxf(plan, out=out)
