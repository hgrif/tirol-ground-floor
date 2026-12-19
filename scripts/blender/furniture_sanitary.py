"""Sanitary & WC furniture builders for Blender styled mode: wall-hung/floor toilets, hand basins, washbasins,
WC wall cabinets, wall tiles, showers, and bathtubs."""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix


def _wc_material(key: str, spec: dict) -> bpy.types.Material:
    """A fixed WC fit-out material (reference photo 2026-12-10), built once per scene."""
    from materials import build_pbr_material

    return bpy.data.materials.get(key) or build_pbr_material(key, spec)


def _wc_round_mirror(f, ly: float, z0: float, dia: float, frame_mat) -> None:
    """Round wall mirror (disc in the local x-z plane, front at local -y) with a thin dark frame, bottom at z0."""

    def disc(r_scale: float, thick: float, dy: float, mat) -> None:
        f.n += 1
        name = f"{f.it['id']}_{f.n:02d}"
        me = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=0.5, radius2=0.5, depth=1.0)
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"))
        bm.to_mesh(me)
        bm.free()
        dd = dia * r_scale
        f._place(name, me, 0.0, ly + dy, z0 + (dia - dd) / 2, dd, thick, dd, mat)

    disc(1.0, 0.016, 0.0, frame_mat)
    disc(0.94, 0.004, -0.008, _wc_material("wc_mirror", {"color": "#DADFE0", "roughness": 0.03, "metallic": 1.0}))


def build_sanitary_item(f, it: dict, mats: dict, accent_mat) -> bool:
    """Build sanitary / WC items in styled mode. Returns True if handled."""
    t = it.get("type", "")
    w, d, h = f.w, f.d, f.h

    if t == "toilet_bowl_wall_hung":
        bowl = mats["ceramic_white"]
        if it.get("color"):  # coloured ceramic (decor trial bold_wc: orange bowl)
            hx = it["color"].strip().lstrip("#").lower()
            bowl = _wc_material(f"wc_ceramic_{hx}", {"color": f"#{hx}", "roughness": 0.16})
        f.cyl(0, 0, 0.22, w, d, 0.20, bowl, segments=24)
        f.box(0, d / 2 - 0.005, 0.95, 0.25, 0.010, 0.17, mats["ceramic_white"], bevel=0.002)
        f.box(-0.037, d / 2 - 0.011, 0.9775, 0.105, 0.004, 0.115, mats["ceramic_white"], bevel=0.001)
        f.box(0.0585, d / 2 - 0.011, 0.9775, 0.062, 0.004, 0.115, mats["ceramic_white"], bevel=0.001)
        return True

    if t == "toilet_wall_hung":
        f.box(0, d / 2 - 0.08, 0.0, w, 0.16, 1.10, mats["walls"])
        f.cyl(0, -0.06, 0.22, w * 0.85, d * 0.72, 0.20, mats["ceramic_white"], segments=24)
        return True

    if t == "toilet_floor":
        cistern_d = min(0.18, d * 0.30)
        bowl_d = max(0.25, d - cistern_d)
        bowl_ly = -d / 2 + bowl_d / 2
        f.box(0, d / 2 - cistern_d / 2, 0.0, w, cistern_d, h, mats["ceramic_white"], bevel=0.012)
        f.cyl(0, bowl_ly + 0.03, 0.0, w * 0.60, bowl_d * 0.70, 0.24, mats["ceramic_white"], segments=24)
        f.cyl(0, bowl_ly, 0.24, w * 0.92, bowl_d, 0.17, mats["ceramic_white"], segments=24)
        return True

    if t == "wall_tiles":
        tile_hex = (it.get("color") or "#EFE8DC").strip().lstrip("#").lower()
        f.box(0, 0, 0.0, w, d, h, _wc_material(f"wc_tiles_grid_50_{tile_hex}", {
            "color": f"#{tile_hex}", "pattern": "tile_grid", "tile_size_mm": 50, "grout_mm": 2.5,
            "grout_color": "#4A4038", "roughness": 0.22}))  # fmt: skip
        return True

    if t == "wc_wall_cabinet":
        front = accent_mat or mats["storage_fronts"]
        gap = _wc_material("wc_shadow_gap", {"color": "#2A2622", "roughness": 0.8})
        f.box(0, 0.002, 0.0, w, d - 0.004, h, front)
        f.box(0, -d / 2 - 0.0005, 0.0, w, 0.002, 0.003, gap)
        if w > 1.2:
            for sx in (-w / 6, w / 6):
                f.box(sx, -d / 2 - 0.0005, 0.0, 0.003, 0.002, h, gap)
        else:
            f.box(0, -d / 2 - 0.0005, 0.0, 0.003, 0.002, h, gap)
        return True

    if t == "hand_basin" and it.get("style_tag") == "walnut_vanity":
        walnut = _wc_material("wc_walnut", {"color": "#7A4E2D", "secondary_color": "#4E3019",
                                            "pattern": "oak_plank", "roughness": 0.5, "scale": 1.6})  # fmt: skip
        black = _wc_material("wc_matte_black", {"color": "#1B1A19", "roughness": 0.45, "metallic": 0.3})
        f.box(0, 0.0, 0.42, w - 0.01, d - 0.01, 0.38, walnut, bevel=0.004)
        f.box(0, -0.004, 0.80, w, d + 0.008, 0.06, mats["ceramic_white"], bevel=0.01)
        f.box(
            0,
            -0.01,
            0.835,
            w - 0.10,
            d - 0.09,
            0.026,
            _wc_material("wc_basin_bowl", {"color": "#E4E2DD", "roughness": 0.2}),
        )
        ty = d / 2 - 0.04
        f.cyl(w * 0.28, ty, 0.86, 0.026, 0.026, 0.17, black, segments=16)
        f.box(w * 0.28 - 0.035, ty, 1.005, 0.07, 0.020, 0.020, black)
        _wc_round_mirror(f, d / 2 - 0.008, 1.10, 0.42, black)
        return True

    if t in ("washbasin", "washbasin_double", "hand_basin"):
        f.box(0, 0, 0.55, w, d, 0.28, mats["dining_wood"], bevel=0.008)
        f.box(0, 0, 0.83, w, d, 0.05, mats["ceramic_white"], bevel=0.01)
        for tx in (-w / 4, w / 4) if t == "washbasin_double" else (0.0,):
            ty = d / 2 - 0.045
            f.cyl(tx, ty, 0.88, 0.028, 0.028, 0.16, mats["rvs_fittings"], segments=16)
            f.box(tx, ty - 0.055, 1.02, 0.022, 0.11, 0.022, mats["rvs_fittings"])
        return True

    if t == "shower":
        f.box(0, 0, 0.0, w, d, 0.04, mats["ceramic_white"], bevel=0.006)
        f.box(-w * 0.2, -d / 2 + 0.01, 0.04, w * 0.6, 0.012, h - 0.04, mats.get("glass", mats["ceramic_white"]))
        f.cyl(0, d / 2 - 0.04, 1.0, 0.025, 0.025, 0.95, mats.get("rvs_fittings", mats["metal_hardware"]), segments=14)
        return True

    if t == "bathtub":
        f.box(0, 0, 0.0, w, d, h, mats["ceramic_white"], bevel=0.025)
        f.box(0, 0, h - 0.02, w - 0.14, d - 0.14, 0.022, mats.get("glass", mats["ceramic_white"]))
        return True

    return False
