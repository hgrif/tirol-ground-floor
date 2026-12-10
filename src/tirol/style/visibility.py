"""Which plan items a Blender eye-level camera sees, computed in plan view (mm) from geometry.json.

A plan-view approximation of the Blender camera: horizontal field of view from the lens (36 mm sensor, Blender's
default AUTO fit = the longer image side), line of sight blocked by walls except where an opening cuts them and
except glass walls (`G_*`), plus a vertical framing test (camera height and pitch from its target height, item z0..z0+h):
an item at the camera's feet or above the frame is not "visible" (2026-12-10: optie_4 dining_to_living announced the
round table under the camera, and the AI mood drew one). Furniture occluding furniture is ignored, so it still errs on
the side of "visible". Used to decide which product photos go with a mood render and which items its prompt lists.
"""

from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.prepared import prep

from tirol.plan import ROOT

SENSOR_MM = 36.0


def _blender_constant(name: str) -> dict:
    """A literal dict from scripts/blender/build_model.py (bpy can't be imported here; one source of truth)."""
    src = (ROOT / "scripts" / "blender" / "build_model.py").read_text()
    m = re.search(rf"^{name}\s*=\s*(\{{.*?^\}})", src, re.MULTILINE | re.DOTALL)
    if not m:
        raise RuntimeError(f"{name} not found in scripts/blender/build_model.py")
    return ast.literal_eval(re.sub(r"#[^\n]*", "", m.group(1)))


@dataclass
class CameraSpec:
    location: tuple[float, float]
    target: tuple[float, float]
    lens: float
    portrait: bool = False
    z: float = 1600.0  # camera height (mm), build_model.py default
    target_z: float = 1000.0


def camera_spec(geo: dict, camera: str) -> CameraSpec | None:
    """The plan-view camera Blender builds for `camera` in this variant (same precedence as build_model.py)."""
    v = geo.get("variant") or {}
    named = v.get("cameras") if isinstance(v.get("cameras"), dict) else {}
    spec = named.get(camera)
    if spec is None and camera == "eye_level":
        spec = v.get("camera") or _blender_constant("DEFAULT_EYE_LEVEL")
    if spec is None:
        spec = _blender_constant("DEFAULT_NAMED_CAMERAS").get(camera)
    if not isinstance(spec, dict) or "location" not in spec or "target" not in spec:
        return None
    return CameraSpec(
        location=(float(spec["location"][0]), float(spec["location"][1])),
        target=(float(spec["target"][0]), float(spec["target"][1])),
        lens=float(spec.get("lens", 20.0)),
        portrait=spec.get("orientation") == "portrait",
        z=float(spec["location"][2]) if len(spec["location"]) > 2 else 1600.0,
        target_z=float(spec["target"][2]) if len(spec["target"]) > 2 else 1000.0,
    )


def half_hfov_deg(lens: float, aspect: float) -> float:
    """Half the horizontal field of view; aspect = image width / height."""
    half_w = SENSOR_MM / 2 if aspect >= 1 else SENSOR_MM / 2 * aspect
    return math.degrees(math.atan(half_w / lens))


def half_vfov_deg(lens: float, aspect: float) -> float:
    """Half the vertical field of view (sensor fits the longer side)."""
    half_h = SENSOR_MM / 2 / aspect if aspect >= 1 else SENSOR_MM / 2
    return math.degrees(math.atan(half_h / lens))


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
