"""Canonical pure-Python camera definitions and optics helpers shared across Blender, Pascal and visibility checks.

Coordinates are in plan millimetres (x, y, z up) and focal lengths are in millimetres for a 36 mm full-frame sensor
with Blender's default AUTO sensor fit (the sensor spans the longer side of the image). No ``bpy`` dependency.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

SENSOR_WIDTH_MM = 36.0
SENSOR_MM = SENSOR_WIDTH_MM  # alias for callers expecting SENSOR_MM

DEFAULT_RES: tuple[int, int] = (960, 640)
DEFAULT_BIRDSEYE_RES: tuple[int, int] = (960, 720)

DEFAULT_EYE_Z = 1600.0
DEFAULT_TARGET_Z = 1000.0
DEFAULT_NAMED_EYE_Z = 1550.0
DEFAULT_NAMED_TARGET_Z = 1050.0
DEFAULT_NAMED_LENS = 20.0

# Variant eye-level view: from the living room towards the kitchen/dining extension.
DEFAULT_EYE_LEVEL: dict[str, Any] = {
    "location": [3600.0, 5000.0, 1600.0],
    "target": [-300.0, 11500.0, 1050.0],
    "lens": 17.0,
}

# Eye-level cameras added to the current plan and to every variant that does not define one of the same name
# (a variant's own "cameras" entry wins). (-200, 10150) lies inside the kitchen/dining room of the base plan
# and of every variant.
DEFAULT_NAMED_CAMERAS: dict[str, dict[str, Any]] = {
    # owner sketch-pad note: "extra viewpoint for all sketches that shows the old shed"
    "dining_to_shed": {
        "location": [-200.0, 10150.0, 1550.0],
        "target": [6160.0, 9700.0, 1050.0],
        "lens": 34.0,
    },
}
EYE_CAMERAS = DEFAULT_NAMED_CAMERAS

# Base-plan (non-variant) perspective eye-level camera(s).
BASE_EYE_CAMERAS: dict[str, dict[str, Any]] = {
    "living_to_garden": {
        "location": [300.0, 300.0, 1600.0],
        "target": [3000.0, 9500.0, 1100.0],
        "lens": 18.0,
    },
}

# Bird's-eye framing offsets (mm) relative to footprint centre (cx, cy) and minimum y (miny).
BIRDSEYE_CAM: dict[str, float] = {
    "offset_x": -8000.0,
    "offset_y": -8000.0,
    "z": 14000.0,
    "target_dy": -300.0,
    "lens": 38.0,
}
BASE_BIRDSEYE_CAM: dict[str, float] = {
    "offset_x": -9000.0,
    "offset_y": -9000.0,
    "z": 13000.0,
    "target_dy": -500.0,
    "lens": 40.0,
}

ORBIT_NAMES: dict[int, list[str]] = {4: ["front_left", "front_right", "rear_right", "rear_left"]}


@dataclass
class CameraSpec:
    """Resolved eye-level camera in plan mm."""

    location: tuple[float, float]
    target: tuple[float, float]
    lens: float
    portrait: bool = False
    z: float = DEFAULT_EYE_Z
    target_z: float = DEFAULT_TARGET_Z

    @property
    def location_3d(self) -> tuple[float, float, float]:
        return (self.location[0], self.location[1], self.z)

    @property
    def target_3d(self) -> tuple[float, float, float]:
        return (self.target[0], self.target[1], self.target_z)


def _num3(value: Any, default_z: float) -> list[float] | None:
    if (
        isinstance(value, (list, tuple))
        and len(value) in (2, 3)
        and all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in value)
    ):
        return [float(c) for c in (*value, default_z)[:3]]
    return None


def footprint_bounds_mm(geo: dict) -> tuple[float, float, float, float]:
    """Axis-aligned (minx, miny, maxx, maxy) of walls + footprint in mm."""
    pts = [p for w in geo.get("walls", []) for p in w.get("polygon", [])] + geo.get("footprint", [])
    xs = [float(p[0]) for p in pts]
    ys = [float(p[1]) for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def birdseye_camera(bounds_mm: tuple[float, float, float, float], *, is_variant: bool = True) -> dict[str, Any]:
    """Bird's-eye camera dict ({location, target, lens} in mm) for a footprint bounding box."""
    minx, miny, maxx, maxy = bounds_mm
    cx, cy = (minx + maxx) / 2.0, (miny + maxy) / 2.0
    cfg = BIRDSEYE_CAM if is_variant else BASE_BIRDSEYE_CAM
    return {
        "location": [cx + cfg["offset_x"], miny + cfg["offset_y"], cfg["z"]],
        "target": [cx, cy + cfg["target_dy"], 0.0],
        "lens": cfg["lens"],
    }


def variant_eye_camera(variant: dict | None) -> dict[str, Any]:
    """Merge a variant's optional partial ``camera`` dict onto ``DEFAULT_EYE_LEVEL``."""
    cam: dict[str, Any] = {
        "location": list(DEFAULT_EYE_LEVEL["location"]),
        "target": list(DEFAULT_EYE_LEVEL["target"]),
        "lens": float(DEFAULT_EYE_LEVEL["lens"]),
    }
    over = variant.get("camera") if isinstance(variant, dict) else None
    if isinstance(over, dict):
        for key, default_z in (("location", DEFAULT_EYE_Z), ("target", DEFAULT_TARGET_Z)):
            parsed = _num3(over.get(key), default_z)
            if parsed is not None:
                cam[key] = parsed
        lens = over.get("lens")
        if isinstance(lens, (int, float)) and not isinstance(lens, bool) and lens > 0:
            cam["lens"] = float(lens)
        if over.get("orientation") == "portrait":
            cam["orientation"] = "portrait"
    return cam


def camera_spec(geo: dict, name: str) -> CameraSpec | None:
    """Resolve `name` (with or without ``eye/`` prefix) to a ``CameraSpec`` with the same precedence as Blender."""
    key = name.removeprefix("eye/")
    v = geo.get("variant") if isinstance(geo.get("variant"), dict) else {}
    named = v.get("cameras") if isinstance(v.get("cameras"), dict) else {}

    spec: dict[str, Any] | None = None
    default_z, default_tz = DEFAULT_NAMED_EYE_Z, DEFAULT_NAMED_TARGET_Z
    if key in named and isinstance(named[key], dict):
        spec = named[key]
    elif key == "eye_level":
        spec = variant_eye_camera(v)
        default_z, default_tz = DEFAULT_EYE_Z, DEFAULT_TARGET_Z
    elif key in DEFAULT_NAMED_CAMERAS:
        spec = DEFAULT_NAMED_CAMERAS[key]
    elif not v and key in BASE_EYE_CAMERAS:
        spec = BASE_EYE_CAMERAS[key]
        default_z, default_tz = DEFAULT_EYE_Z, DEFAULT_TARGET_Z

    if not isinstance(spec, dict):
        return None
    loc = _num3(spec.get("location"), default_z)
    tgt = _num3(spec.get("target"), default_tz)
    if loc is None or tgt is None:
        return None
    lens_raw = spec.get("lens", DEFAULT_NAMED_LENS)
    lens = (
        float(lens_raw)
        if isinstance(lens_raw, (int, float)) and not isinstance(lens_raw, bool) and lens_raw > 0
        else DEFAULT_NAMED_LENS
    )
    return CameraSpec(
        location=(loc[0], loc[1]),
        target=(tgt[0], tgt[1]),
        lens=lens,
        portrait=spec.get("orientation") == "portrait",
        z=loc[2],
        target_z=tgt[2],
    )


def vertical_fov(lens_mm: float, width: float, height: float, sensor_mm: float = SENSOR_WIDTH_MM) -> float:
    """Blender lens (AUTO sensor fit = longer image side) -> vertical field of view in degrees for width x height."""
    longer = 2.0 * math.atan(sensor_mm / 2.0 / lens_mm)
    if width >= height:
        return math.degrees(2.0 * math.atan(math.tan(longer / 2.0) * height / width))
    return math.degrees(longer)


def half_hfov_deg(lens: float, aspect: float, sensor_mm: float = SENSOR_WIDTH_MM) -> float:
    """Half the horizontal field of view in degrees; ``aspect = width / height``."""
    half_w = sensor_mm / 2.0 if aspect >= 1.0 else sensor_mm / 2.0 * aspect
    return math.degrees(math.atan(half_w / lens))


def half_vfov_deg(lens: float, aspect: float, sensor_mm: float = SENSOR_WIDTH_MM) -> float:
    """Half the vertical field of view in degrees (sensor spans the longer side)."""
    half_h = sensor_mm / 2.0 / aspect if aspect >= 1.0 else sensor_mm / 2.0
    return math.degrees(math.atan(half_h / lens))
