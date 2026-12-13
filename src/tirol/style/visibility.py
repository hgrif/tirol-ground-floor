"""Which plan items a Blender eye-level camera sees, computed in plan view (mm) from geometry.json.

A plan-view approximation of the Blender camera: horizontal field of view from the lens (36 mm sensor, Blender's
default AUTO fit = the longer image side), line of sight blocked by walls except where an opening cuts them and
except glass walls (`G_*`), plus a vertical framing test (camera height and pitch from its target height, item z0..z0+h):
an item at the camera's feet or above the frame is not "visible" (2026-12-10: optie_4 dining_to_living announced the
round table under the camera, and the AI mood drew one). Furniture occluding furniture is ignored, so it still errs on
the side of "visible". Used to decide which product photos go with a mood render and which items its prompt lists.
"""

from __future__ import annotations

import math

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.prepared import prep

from tirol.cameras import (
    DEFAULT_EYE_LEVEL,
    DEFAULT_NAMED_CAMERAS,
    SENSOR_MM,
    CameraSpec,
    camera_spec,
    half_hfov_deg,
    half_vfov_deg,
)

__all__ = [
    "SENSOR_MM",
    "CameraSpec",
    "blockers",
    "camera_spec",
    "half_hfov_deg",
    "half_vfov_deg",
    "in_vertical_frame",
    "visible_items",
]

_CAMERA_CONSTANTS = {
    "DEFAULT_EYE_LEVEL": DEFAULT_EYE_LEVEL,
    "DEFAULT_NAMED_CAMERAS": DEFAULT_NAMED_CAMERAS,
}


def _blender_constant(name: str) -> dict:
    """Compatibility wrapper backed by ``tirol.cameras`` (no regex scraping)."""
    if name not in _CAMERA_CONSTANTS:
        raise RuntimeError(f"{name} not found in tirol.cameras")
    return _CAMERA_CONSTANTS[name]


def in_vertical_frame(cam: CameraSpec, dist: float, z_lo: float, z_hi: float, aspect: float) -> bool:
    """Does any part of a vertical segment z_lo..z_hi at horizontal distance `dist` fall inside the frame's height?
    (Pitch from the camera's target height; a plan-view approximation good to a few degrees.)"""
    hdist = math.hypot(cam.target[0] - cam.location[0], cam.target[1] - cam.location[1]) or 1.0
    pitch = math.atan2(cam.target_z - cam.z, hdist)  # negative = looking down
    half = math.radians(half_vfov_deg(cam.lens, aspect))
    lo = math.atan2(z_lo - cam.z, dist) - pitch
    hi = math.atan2(z_hi - cam.z, dist) - pitch
    return hi >= -half and lo <= half


def _opening_rect(o: dict) -> Polygon:
    cx, cy = o["center"][:2]
    length, depth = float(o["length"]), float(o.get("depth", 400)) + 200  # a little past both wall faces
    a = float(o.get("angle_rad", 0.0))
    ux, uy, vx, vy = math.cos(a), math.sin(a), -math.sin(a), math.cos(a)
    hl, hd = length / 2, depth / 2
    return Polygon(
        [
            (cx - ux * hl - vx * hd, cy - uy * hl - vy * hd),
            (cx + ux * hl - vx * hd, cy + uy * hl - vy * hd),
            (cx + ux * hl + vx * hd, cy + uy * hl + vy * hd),
            (cx - ux * hl + vx * hd, cy - uy * hl + vy * hd),
        ]
    )


def blockers(geo: dict):
    walls = [Polygon(w["polygon"]) for w in geo.get("walls", []) if not str(w.get("id", "")).startswith("G_")]
    solid = unary_union([w for w in walls if w.is_valid and not w.is_empty])
    holes = unary_union([_opening_rect(o) for o in geo.get("openings", []) if "center" in o and "length" in o])
    return solid.difference(holes) if not holes.is_empty else solid


def _samples(item: dict) -> list[tuple[float, float]]:
    poly = (
        Polygon(item["polygon"])
        if item.get("polygon")
        else box(*(item["center"][0] - 1, item["center"][1] - 1), *(item["center"][0] + 1, item["center"][1] + 1))
    )
    inner = poly.buffer(-60)  # keep sample points off the wall the item stands against
    ring = (inner if not inner.is_empty and inner.geom_type == "Polygon" else poly).exterior.coords
    pts = list(ring)[:-1]
    mids = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(pts, pts[1:] + pts[:1], strict=True)]
    c = poly.centroid
    return [(c.x, c.y), *pts, *mids]


def visible_items(geo: dict, camera: str, aspect: float = 1.5) -> list[tuple[dict, float]]:
    """(item, apparent size) for every item in the camera's view, largest first. Empty if the camera is unknown."""
    cam = camera_spec(geo, camera)
    if cam is None:
        return []
    cx, cy = cam.location
    dx, dy = cam.target[0] - cx, cam.target[1] - cy
    heading = math.atan2(dy, dx)
    half = math.radians(half_hfov_deg(cam.lens, aspect))
    blk = prep(blockers(geo))
    out: list[tuple[dict, float]] = []
    for it in geo.get("items", []):
        if str(it.get("type", "")).startswith("person_") or "center" not in it:
            continue
        seen = False
        for px, py in _samples(it):
            vx, vy = px - cx, py - cy
            dist = math.hypot(vx, vy)
            if dist < 150:
                continue
            off = (math.atan2(vy, vx) - heading + math.pi) % (2 * math.pi) - math.pi
            if abs(off) > half:
                continue
            z0 = float(it.get("z0", 0.0))
            if not in_vertical_frame(cam, dist * math.cos(off), z0, z0 + float(it.get("h", 750.0)), aspect):
                continue
            end = (px - vx / dist * 40, py - vy / dist * 40)  # stop just short of the sample point
            if blk.intersects(LineString([(cx, cy), end])):
                continue
            seen = True
            break
        if seen:
            ix, iy = it["center"][:2]
            d = max(Point(cx, cy).distance(Point(ix, iy)), 500.0)
            area = float(it.get("w", 500)) * float(it.get("d", 500))
            out.append((it, area / (d * d)))
    return sorted(out, key=lambda t: -t[1])
