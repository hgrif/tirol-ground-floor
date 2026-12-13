"""Storage, study, bedroom, TV, bike, and utility furniture builders for Blender styled mode."""

from __future__ import annotations

from _common import MM, SLAT_PITCH, SLAT_W
from furniture_kitchen import _add_cabinet_seams


def build_storage_item(f, it: dict, mats: dict, accent_mat) -> bool:
    """Build storage, study, bedroom, TV, bike, slat_screen, and utility items in styled mode. Returns True if handled."""
    t, cat = it.get("type", ""), it.get("category", "")
    w, d, h = f.w, f.d, f.h

    if t in ("desk", "desk_160x80"):
        wood = accent_mat or mats["dining_wood"]
        f.box(0, 0, h - 0.035, w, d, 0.035, wood, bevel=0.008)
        for sx in (-w / 2 + 0.06, w / 2 - 0.06):
            for sy in (-d / 2 + 0.06, d / 2 - 0.06):
                f.cyl(sx, sy, 0.0, 0.035, 0.035, h - 0.035, mats["metal_hardware"], segments=12)
        f.box(0.0, d * 0.22, h, 0.52, 0.025, 0.34, mats["screen_dark"])
        f.cyl(w * 0.34, d * 0.22, h, 0.14, 0.14, 0.02, mats["accent_secondary"], segments=18)
        return True

    if t == "tv_wall":
        f.box(0, d / 2 - 0.015, h * 0.3, 0.30, 0.03, h * 0.4, mats["metal_hardware"])
        f.box(0, -0.01, 0.0, w, d - 0.03, h, mats["screen_dark"], bevel=0.004)
        return True

    if t == "tv_unit":
        f.box(0, 0, 0.12, w, d, h - 0.12, mats["dining_wood"], bevel=0.008)
        for sx in (-w / 2 + 0.10, w / 2 - 0.10):
            for sy in (-d / 2 + 0.08, d / 2 - 0.08):
                f.cyl(sx, sy, 0.0, 0.03, 0.03, 0.12, mats["metal_hardware"], segments=12)
        tv_w = min(1.45, w * 0.8)
        f.box(0, d / 2 - 0.10, h + 0.05, tv_w, 0.035, 0.82, mats["screen_dark"])
        f.box(0, d / 2 - 0.10, h, 0.30, 0.14, 0.05, mats["metal_hardware"])
        return True

    if t == "slat_screen":
        sw, pitch = SLAT_W * MM, SLAT_PITCH * MM
        n = max(2, round((w - sw) / pitch) + 1)
        step = (w - sw) / (n - 1)
        for k in range(n):
            f.box(-w / 2 + sw / 2 + k * step, 0, 0.0, sw, d, h, accent_mat or mats["walls"], bevel=0.003)
        return True

    if t in ("shelving", "bookcase"):
        wood = accent_mat or mats["dining_wood"]
        f.box(-w / 2 + 0.018, 0, 0, 0.032, d, h, wood)
        f.box(w / 2 - 0.018, 0, 0, 0.032, d, h, wood)
        n_sh = 5
        for k in range(n_sh):
            sz = 0.08 + (h - 0.12) * k / (n_sh - 1)
            f.box(0, 0, sz, w - 0.04, d - 0.01, 0.025, wood)
        return True

    if t in ("wardrobe", "coat_cabinet"):
        front_mat = accent_mat or mats["storage_fronts"]
        f.box(0, 0.02, 0.0, w - 0.02, d - 0.06, 0.08, mats["baseboards"])
        f.box(0, 0, 0.08, w, d, h - 0.08, front_mat, bevel=0.006)
        _add_cabinet_seams(f, -d / 2 - 0.001, 0.08, h - 0.08, mats)
        return True

    if t == "sideboard":
        front_mat = accent_mat or mats["dining_wood"]
        leg_h = min(0.14, h * 0.2)
        for sx in (-w / 2 + 0.08, w / 2 - 0.08):
            for sy in (-d / 2 + 0.06, d / 2 - 0.06):
                f.cyl(sx, sy, 0.0, 0.03, 0.03, leg_h, mats["metal_hardware"], segments=12)
        f.box(0, 0, leg_h, w, d, h - leg_h, front_mat, bevel=0.008)
        _add_cabinet_seams(f, -d / 2 - 0.001, leg_h, h - leg_h, mats)
        return True

    if t == "bike_parking":
        wheel_d = 0.66
        wx = w * 0.31
        for sx in (-wx, wx):
            f.box(sx, 0.0, 0.0, wheel_d, 0.05, wheel_d, mats["metal_hardware"], bevel=0.02)
        f.box(0.0, 0.0, wheel_d * 0.48, wx * 1.9, 0.04, 0.045, mats["accent_secondary"])
        f.box(wx * 0.72, 0.0, wheel_d * 0.5, 0.04, 0.04, h - wheel_d * 0.52, mats["metal_hardware"])
        f.box(wx * 0.72, 0.0, h - 0.06, 0.045, min(0.54, d * 0.9), 0.04, mats["metal_hardware"])
        f.box(-wx * 0.25, 0.0, wheel_d * 0.5, 0.04, 0.04, 0.42, mats["metal_hardware"])
        f.box(-wx * 0.25, 0.0, wheel_d * 0.5 + 0.42, 0.24, 0.14, 0.05, mats["dining_wood"], bevel=0.01)
        return True

    if t == "bed_double" or cat == "bedroom":
        f.box(0, 0, 0.0, w, d, 0.28, mats["dining_wood"], bevel=0.008)
        f.box(0, -0.02, 0.28, w - 0.04, d - 0.08, max(h - 0.28, 0.18), mats["sofa_fabric"], bevel=0.03)
        f.box(0, d / 2 - 0.04, 0.0, w, 0.08, 0.95, accent_mat or mats["accent_primary"], bevel=0.02)
        f.box(0, d / 2 - 0.35, h, w - 0.2, 0.38, 0.10, mats["ceramic_white"], bevel=0.03)
        return True

    if t in ("washing_machine", "dryer", "washer_dryer_stack"):
        f.box(0, 0, 0.0, w, d, h, mats["ceramic_white"], bevel=0.008)
        for k in range(2 if t == "washer_dryer_stack" else 1):
            f.cyl(0, -d / 2 - 0.004, 0.24 + k * 0.85, 0.34, 0.02, 0.34, mats["metal_hardware"], segments=24)
        return True

    return False
