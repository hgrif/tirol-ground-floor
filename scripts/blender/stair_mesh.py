"""Winder stair mesh builder, stair runner strips, and stairwell lining for Blender builds."""

from __future__ import annotations

import math

import bpy
from _common import MM, apply_boolean, bbox2d, clean_ring, meshes_intersect, overlaps, prism
from mathutils import Vector

from tirol.stair import runner_strips

CEILING_T = 0.08  # m, ceiling slab thickness (matches build_model.CEILING_T)
STAIR_TREAD_T = 0.040  # tread and riser plate thickness (m)
STAIR_WELL_T = 0.05  # lining of the stairwell above the ground-floor ceiling (eye-level views only)
FIRST_FLOOR_CEILING = 2.45  # m above the first floor: closes the stairwell at the top (1985 drawing: 2700 - slab)
STAIR_RUNNER_T = 0.006  # runner thickness (m); the chevron field sits 1 mm proud of the border so they never z-fight


def build_stair(
    f: dict,
    coll,
    mat,
    panel_mat=None,
    upper_coll=None,
    upper_z=None,
    runner_mats=None,
) -> None:
    """Stair from the layout in geometry.json (``f["stair"]``, computed by ``tirol.stair.stair_layout``):
    ``risers`` equal steps (13, M22) of ``storey / risers``, rising towards the rear, with a quarter turn (winder)
    over the last ``turn_steps`` steps when the plan says so.

    Each step is a folded plate: a tread slab (``{id}_stepNN``) and a riser (``{id}_riserNN``). Only the walking
    faces carry the stair paint ``mat``; the underside, riser backs and open side edges get ``panel_mat``.
    ``runner_mats = (border, field)`` lays the stair runner over every tread and riser front. Steps whose tread top
    is above ``upper_z`` go into ``upper_coll`` (eye-level views only).
    """
    lay = f["stair"]
    rise = lay["rise"] * MM
    strips = runner_strips(lay) if runner_mats is not None else []
    t_mm = STAIR_TREAD_T / MM
    for k, st in enumerate(lay["steps"], 1):
        z1 = st["elevation"] * MM
        sc = upper_coll if upper_coll is not None and upper_z is not None and z1 > upper_z else coll
        tread = prism(f"{f['id']}_step{k:02d}", st["polygon"], z1 - STAIR_TREAD_T, z1, sc, mat)
        tread["kind"] = f["kind"]
        (px, py), (qx, qy) = st["front"]
        poly = st["polygon"]
        cx = sum(p[0] for p in poly) / len(poly)
        cy = sum(p[1] for p in poly) / len(poly)
        nx, ny = -(qy - py), qx - px  # normal of the front edge, flipped to point into the tread
        if nx * (cx - px) + ny * (cy - py) < 0:
            nx, ny = -nx, -ny
        ln = math.hypot(nx, ny)
        nx, ny = nx / ln * t_mm, ny / ln * t_mm
        if panel_mat is not None:
            _paint_stair_back_faces(tread, (nx, ny), panel_mat)
        ob = prism(
            f"{f['id']}_riser{k:02d}",
            [[px, py], [qx, qy], [qx + nx, qy + ny], [px + nx, py + ny]],
            z1 - rise,
            z1 - STAIR_TREAD_T,
            sc,
            mat,
        )
        ob["kind"] = f["kind"]
        if panel_mat is not None:
            _paint_stair_back_faces(ob, (nx, ny), panel_mat)
        if runner_mats is not None:
            _build_runner_step(f["id"], k, strips[k - 1], z1, rise, (nx, ny), sc, runner_mats)


def _build_runner_step(fid: str, k: int, strip: dict, z1: float, rise: float, inward, coll, mats) -> None:
    """Runner of one step: border band + chevron field on the tread (from the nosing back), and a plate on the riser
    front from the tread below up over the nosing (the carpet wraps the nosing)."""
    border_mat, field_mat = mats
    t_mm = STAIR_RUNNER_T / MM
    ln = math.hypot(*inward) or 1.0
    ox, oy = -inward[0] / ln * t_mm, -inward[1] / ln * t_mm  # out of the riser front, towards the walker
    for tag, poly, front, m, dz in (
        ("border", strip["tread"], strip["front"], border_mat, 0.0),
        ("field", strip["field"], strip["field_front"], field_mat, 0.001),
    ):
        ob = prism(f"{fid}_runner_{tag}{k:02d}", poly, z1, z1 + STAIR_RUNNER_T + dz, coll, m)
        ob["kind"] = "stair_runner"
        (px, py), (qx, qy) = front
        f2 = 1.0 + dz / STAIR_RUNNER_T  # the field plate stands a hair further out than the border
        ob = prism(
            f"{fid}_runner_{tag}_riser{k:02d}",
            [[px, py], [qx, qy], [qx + ox * f2, qy + oy * f2], [px + ox * f2, py + oy * f2]],
            z1 - rise + STAIR_RUNNER_T if k > 1 else z1 - rise,
            z1 + STAIR_RUNNER_T + dz,
            coll,
            m,
        )
        ob["kind"] = "stair_runner"


def _paint_stair_back_faces(ob: bpy.types.Object, inward, back_mat) -> None:
    """Give every face of a tread / riser plate ``back_mat`` except its top and the face looking down the flight
    (towards the walker: the nosing / riser front), i.e. the underside, the rear and the open side edges."""
    me = ob.data
    if back_mat.name not in me.materials:
        me.materials.append(back_mat)
    idx = list(me.materials).index(back_mat)
    ln = math.hypot(*inward) or 1.0
    fx, fy = -inward[0] / ln, -inward[1] / ln  # down the flight (outward normal of the front face)
    centre = sum((v.co for v in me.vertices), Vector()) / max(1, len(me.vertices))
    for poly in me.polygons:
        n = poly.normal.copy()
        if n.dot(poly.center - centre) < 0:  # outward
            n = -n
        if n.z > 0.5 or n.x * fx + n.y * fy > 0.7:
            continue
        poly.material_index = idx


def lay_w(f: dict) -> float:
    """Stair width in m (the winder square beside a turned stair)."""
    return f["stair"]["width"] * MM


def build_stairwell(
    f: dict,
    floor_to_floor: float,
    ceilings: list,
    ceil_z: float,
    cols: dict,
    mat,
    ceiling_t: float = CEILING_T,
) -> None:
    """Open the ground-floor ceiling over the stair and line the well up to the first-floor ceiling."""
    ring = clean_ring(f["polygon"])
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    cutter = prism(f"{f['id']}_well_cut", [[x0 / MM, y0 / MM], [x1 / MM, y0 / MM], [x1 / MM, y1 / MM],
                                           [x0 / MM, y1 / MM]], ceil_z - 0.3, floor_to_floor + 0.3, cols["Openings"])  # fmt: skip
    cutter.hide_render = True
    bpy.context.view_layer.update()
    cb = bbox2d(cutter)
    for c_ob in ceilings:
        if overlaps(bbox2d(c_ob), cb) and meshes_intersect(c_ob, cutter):
            apply_boolean(c_ob, cutter)
    cutter.hide_set(True)

    t = STAIR_WELL_T
    land = 1.0  # m of first-floor landing past the top step
    top = floor_to_floor + FIRST_FLOOR_CEILING
    coll = cols["Ceilings"]
    ex = (f.get("stair") or {}).get("exit_dir", [0.0, 1.0])[0]  # -1 / +1: the flight turns out through the x0 / x1 side
    ya, yb = y0, y1 + (0.0 if ex else land)
    la, lb = (
        (x0 - land if ex < 0 else x0),
        (x1 + land if ex > 0 else x1),
    )

    def slab(name, xa, xb, y_a, y_b, za, zb):
        ob = prism(f"{f['id']}_{name}", [[xa / MM, y_a / MM], [xb / MM, y_a / MM], [xb / MM, y_b / MM],
                                         [xa / MM, y_b / MM]], za, zb, coll, mat)  # fmt: skip
        ob["kind"] = "stairwell"
        return ob

    z_well = ceil_z + ceiling_t + 0.001  # start just above ceiling slab so stairwell walls never z-fight in Cycles
    xr_off = 0.002  # keep well_R clear of W_party's inner face (x = x1)
    if ex >= 0:  # the turn side is left open: the stair walks out through it onto the landing
        slab("well_L", x0 - t, x0, ya - t, yb + t, z_well, top)
    if ex <= 0:
        slab("well_R", x1 + xr_off, x1 + t + xr_off, ya - t, yb + t, z_well, top)
    slab("well_front", la, lb + xr_off, ya - t, ya, z_well, top)
    slab("well_back", la, lb + xr_off, yb, yb + t, z_well, top)
    if ex:  # landing beside the turn (the last tread is level with it), closed at its far end
        slab("landing", la, lb, y1 - lay_w(f), y1, ceil_z + ceiling_t, floor_to_floor)
        slab("well_end", la - t if ex < 0 else lb, la if ex < 0 else lb + t, ya - t, yb + t, z_well, top)
    else:
        slab("landing", x0, x1, y1 + 0.10, yb, ceil_z + ceiling_t, floor_to_floor)
    slab("well_cap", la - t, lb + t + xr_off, ya - t, yb + t, top, top + ceiling_t)
    light = bpy.data.lights.new(f"{f['id']}_well_light", "POINT")
    light.energy = 40
    light.shadow_soft_size = 0.5
    lo = bpy.data.objects.new(f"{f['id']}_well_light", light)
    lo.location = (((la + lb) / 2 if ex else (x0 + x1) / 2), (y1 - lay_w(f) / 2 if ex else (y1 + yb) / 2), top - 0.4)
    cols["Lights"].objects.link(lo)
