"""Light fittings of a variant's lighting plan (geometry.json "lighting", from model/lighting/<variant>.json).

src/tirol/lighting/model.py:fixtures_geometry() resolves positions, spot points along tracks, pendant heights, the
ceiling height above each fitting and the facing of wall fittings; this module only draws them:

- track: a rail on the ceiling (or hung on two wires at `z` = rail underside) with `count` spots under it;
  rail colour = `color`, spot colour = `accent` (default warm white);
- pendant: a glossy glass dome (`color`, default amber) on a cord, underside at `z`;
- ceiling_light / surface_spot: a flat opal disc / a small can on the ceiling;
- downlight: a recessed ring with a softly glowing lens;
- wall_light: the owner's opal pebble (furniture.build_wall_light); picture_light: a brass wall-washer bar;
- floor_lamp: the owner's oxblood dome floor lamp (furniture.build_floor_lamp), sized from ``LIBRARY["floor_lamp"]``;
- desk_lamp: a compact table/desk dome lamp standing at desk height (default ``LIBRARY["desk"].h`` = 750 mm).

Ceiling-hung fittings go to `ceiling_coll` (shown only in views with ceilings: eye-level shots), wall and floor
fittings to `room_coll`. Lights are drawn switched on but dim (emissive lenses/bulbs that do not light the room), so
daylight renders keep their exposure; evening practicals are a separate step (docs/tools/lighting.md).
Runs inside Blender's bundled Python; shared by the neutral and styled builds.
"""

from __future__ import annotations

import itertools
import math
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _common  # noqa: E402
import bpy  # noqa: E402
import furniture as fu  # noqa: E402
from _common import MM  # noqa: E402
from materials import build_pbr_material, warm_emission  # noqa: E402

from tirol.design.library import LIBRARY  # noqa: E402

RAIL_W, RAIL_H = 0.060, 0.040  # m (model/products/track_lights_colour_rails.json, estimated)
SPOT_D, SPOT_L, ADAPTER_H = 0.065, 0.110, 0.030
WIRE_INSET = 0.15  # m: suspension wires from each end of a hung rail
_PENDANT_LIB = LIBRARY["pendant_light"]
PENDANT_D = _PENDANT_LIB.w * MM  # m: library pendant diameter (450 mm)
PENDANT_DOME = _PENDANT_LIB.h / _PENDANT_LIB.w  # height / Ø from LIBRARY
DESK_LAMP_SIZE_MM = (220.0, 220.0, 400.0)  # compact desk lamp (w, d, h in mm)
DEFAULT_RAIL, DEFAULT_SPOT, DEFAULT_PENDANT = "#ECE8E1", "#ECE8E1", "#B5651D"


def _mat(hex_color: str, roughness: float = 0.45, metallic: float = 0.0) -> bpy.types.Material:
    key = f"fitting_{hex_color.lstrip('#').lower()}_{roughness:g}_{metallic:g}"
    return bpy.data.materials.get(key) or build_pbr_material(
        key, {"color": hex_color, "roughness": roughness, "metallic": metallic}
    )


def _lens() -> bpy.types.Material:
    return bpy.data.materials.get("fitting_lens") or warm_emission("fitting_lens", 4.0)


def _glass_dome(hex_color: str) -> bpy.types.Material:
    """Glossy tinted glass shade, faintly lit from inside (emissive tint, no room light)."""
    key = f"fitting_glass_{hex_color.lstrip('#').lower()}"
    m = bpy.data.materials.get(key)
    if m:
        return m
    m = build_pbr_material(key, {"color": hex_color, "roughness": 0.12})
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.6
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = bsdf.inputs["Base Color"].default_value
        bsdf.inputs["Emission Strength"].default_value = 0.6
    if hasattr(m, "cycles") and hasattr(m.cycles, "emission_sampling"):
        m.cycles.emission_sampling = "NONE"
    return m


def _frame(e: dict, coll, cx: float, cy: float, rot_deg: float, w: float, d: float, h: float, z0: float, n: int = 0):
    """A furniture.StyledItemFrame for a fitting part (mm in, like an item): front = local -y."""
    it = {
        "id": e["id"] if not n else f"{e['id']}_{n}",
        "type": e["type"],
        "category": "lighting",
        "center": [cx, cy],
        "rotation_deg": rot_deg,
        "w": w,
        "d": d,
        "h": h,
        "z0": z0,
    }
    return fu.StyledItemFrame(it, coll)


def _track(e: dict, coll) -> None:
    rail = _mat(e.get("color", DEFAULT_RAIL), 0.4)
    spot = _mat(e.get("accent", DEFAULT_SPOT), 0.45)
    ceiling = float(e["ceiling"])
    hung = "z" in e
    rail_z0 = float(e["z"]) if hung else ceiling - RAIL_H / MM
    path = e.get("path") or e["points"]
    for k, (a, b) in enumerate(itertools.pairwise(path)):
        ln = math.dist(a, b)
        ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        f = _frame(e, coll, cx, cy, ang, ln, RAIL_W / MM, RAIL_H / MM, rail_z0, n=k + 1)
        f.box(0, 0, 0.0, ln * MM, RAIL_W, RAIL_H, rail, bevel=0.004)
        if hung:
            drop = (ceiling - rail_z0) * MM - RAIL_H
            for sx in (-1, 1):
                lx = sx * (ln * MM / 2 - WIRE_INSET)
                f.cyl(lx, 0, RAIL_H, 0.003, 0.003, drop, rail, segments=6)
                f.cyl(lx, 0, RAIL_H + drop - 0.012, 0.05, 0.05, 0.012, rail, segments=20)
    for k, (x, y) in enumerate(e["points"]):
        f = _frame(e, coll, x, y, 0.0, SPOT_D / MM, SPOT_D / MM, (ADAPTER_H + SPOT_L) / MM,
                   rail_z0 - (ADAPTER_H + SPOT_L) / MM, n=100 + k)  # fmt: skip
        f.box(0, 0, SPOT_L, 0.035, 0.035, ADAPTER_H, rail, bevel=0.003)
        f.cyl(0, 0, 0.0, SPOT_D, SPOT_D, SPOT_L, spot, segments=24)
        f.cyl(0, 0, -0.002, SPOT_D * 0.78, SPOT_D * 0.78, 0.004, _lens(), segments=24)


def _pendant(e: dict, coll) -> None:
    (x, y), ceiling = e["points"][0], float(e["ceiling"])
    z = float(e.get("z", 1600.0))
    d = PENDANT_D
    dome_h = PENDANT_DOME * d
    f = _frame(e, coll, x, y, 0.0, d / MM, d / MM, (ceiling - z), z)
    glass = _glass_dome(e.get("color", DEFAULT_PENDANT))
    # mushroom dome shell in unified (r, z) convention: outer up, inner back down (3 mm glass), 15 mm straight lip
    R, t, lip, na = d / 2, 0.003, 0.015, 18
    arc = [math.pi / 2 * i / na for i in range(1, na + 1)]
    outer = [(R, 0.0), (R, lip)] + [(R * math.cos(a), lip + (dome_h - lip) * math.sin(a)) for a in arc]
    inner = [((R - t) * math.cos(a), lip + (dome_h - lip - t) * math.sin(a)) for a in reversed(arc)]
    _common.lathe(f, outer + inner + [(R - t, lip), (R - t, 0.0), (R, 0.0)], glass, segments=48, weld=True)
    cord = _mat("#2B2622", 0.5)
    top = (ceiling - z) * MM
    f.cyl(0, 0, dome_h, 0.006, 0.006, top - dome_h - 0.02, cord, segments=8)
    f.cyl(0, 0, top - 0.02, 0.10, 0.10, 0.02, cord, segments=24)
    f.sphere(0, 0, dome_h * 0.35, 0.09, 0.09, 0.10, _lens())


def _ceiling_light(e: dict, coll) -> None:
    (x, y), ceiling = e["points"][0], float(e["ceiling"])
    if e["type"] == "surface_spot":
        f = _frame(e, coll, x, y, 0.0, 80, 80, 100, ceiling - 100)
        f.cyl(0, 0, 0.0, 0.08, 0.08, 0.10, _mat(e.get("color", DEFAULT_SPOT)), segments=24)
        f.cyl(0, 0, -0.002, 0.06, 0.06, 0.004, _lens(), segments=24)
        return
    f = _frame(e, coll, x, y, 0.0, 380, 380, 75, ceiling - 75)
    f.cyl(0, 0, 0.06, 0.38, 0.38, 0.015, _mat(e.get("color", "#E9E4DC")), segments=48)
    f.cyl(0, 0, 0.0, 0.36, 0.36, 0.062, fu.opal_glass_material(0.6), segments=48)


def _downlight(e: dict, coll) -> None:
    (x, y), ceiling = e["points"][0], float(e["ceiling"])
    f = _frame(e, coll, x, y, 0.0, 90, 90, 6, ceiling - 6)
    f.cyl(0, 0, 0.0, 0.09, 0.09, 0.006, _mat(e.get("color", "#EFEDE8"), 0.3), segments=32)
    f.cyl(0, 0, -0.001, 0.058, 0.058, 0.003, _lens(), segments=32)


def _wall(e: dict, coll) -> None:
    (x, y), rot = e["points"][0], float(e.get("rotation_deg", 0.0))
    z = float(e.get("z", 1800.0))
    if e["type"] == "picture_light":
        brass = _mat(e.get("color", "#A8864F"), 0.3, 0.8)
        f = _frame(e, coll, x, y, rot, 450, 160, 60, z - 30)
        f.box(0, 0.06, 0.02, 0.02, 0.04, 0.02, brass)
        f.box(0, -0.0, 0.025, 0.012, 0.12, 0.012, brass)
        f.box(0, -0.06, 0.0, 0.45, 0.04, 0.035, brass, bevel=0.008)
        f.box(0, -0.06, -0.002, 0.42, 0.02, 0.003, _lens())
        return
    if e["type"] in ("wall_light", "outdoor_wall"):
        lib = LIBRARY["wall_light"]
        f = _frame(e, coll, x, y, rot, lib.w, lib.d, lib.h, z - lib.h / 2)
        fu.build_wall_light(f, fu.opal_glass_material())


def _floor_lamp(e: dict, coll) -> None:
    (x, y) = e["points"][0]
    lib = LIBRARY["floor_lamp"]
    f = _frame(e, coll, x, y, 0.0, lib.w, lib.d, lib.h, float(e.get("z", lib.z0)))
    bulb = bpy.data.materials.get("floor_lamp_bulb") or warm_emission("floor_lamp_bulb", 10.0)
    fu.build_floor_lamp(f, fu.lamp_lacquer_material(e.get("color")), bulb)


def _desk_lamp(e: dict, coll) -> None:
    """Compact table/desk lamp standing at desk height (default ``LIBRARY['desk'].h`` = 750 mm)."""
    (x, y) = e["points"][0]
    w_mm, d_mm, h_mm = DESK_LAMP_SIZE_MM
    z0_mm = float(e.get("z", LIBRARY["desk"].h))
    f = _frame(e, coll, x, y, float(e.get("rotation_deg", 0.0)), w_mm, d_mm, h_mm, z0_mm)
    body = fu.lamp_lacquer_material(e.get("color"))
    bulb = bpy.data.materials.get("desk_lamp_bulb") or warm_emission("desk_lamp_bulb", 6.0)
    w, h = f.w, f.h
    r_base = w * 0.34
    r_shade = w / 2
    shade_z = h * 0.62
    shade_h = h - shade_z
    f.cyl(0, 0, 0.0, r_base * 2, r_base * 2, 0.018, body, segments=28)
    f.cyl(0, 0, 0.018, 0.016, 0.016, shade_z + shade_h * 0.35 - 0.018, body, segments=16)
    na = 12
    profile = [(r_shade * 0.96, shade_z)] + [
        (r_shade * math.cos(math.pi / 2 * i / na), shade_z + shade_h * math.sin(math.pi / 2 * i / na))
        for i in range(na + 1)
    ]
    _common.lathe(f, profile, body, segments=36, weld=True)
    f.sphere(0, 0, shade_z + shade_h * 0.15, 0.055, 0.055, 0.055, bulb)


def build_fittings(entries: list[dict], ceiling_coll, room_coll) -> int:
    """Draw every fitting; returns how many were drawn. A fitting that fails is skipped with a warning."""
    n = 0
    for e in entries:
        mount, t = e.get("mount"), e.get("type")
        try:
            if mount == "track":
                _track(e, ceiling_coll)
            elif mount == "pendant":
                _pendant(e, ceiling_coll)
            elif t == "downlight":
                _downlight(e, ceiling_coll)
            elif t in ("ceiling_light", "surface_spot"):
                _ceiling_light(e, ceiling_coll)
            elif mount == "wall":
                _wall(e, room_coll)
            elif t == "floor_lamp":
                _floor_lamp(e, room_coll)
            elif t == "desk_lamp":
                _desk_lamp(e, room_coll)
            else:  # led_strip etc.: not drawn yet
                continue
            n += 1
        except Exception as ex:  # noqa: BLE001 - one odd fitting must not break the build
            print(f"[light_fittings] WARNING {e.get('id')}: {ex!r}; skipped")
    return n
