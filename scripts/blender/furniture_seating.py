"""Seating & dining furniture builders for Blender: sofas, armchairs (Luca, Evani, Mani, Plump, Fat Joe, Rose L),
dining tables & Cubu chairs, coffee tables, window benches, bar stools, desk chairs, and ottomans."""

from __future__ import annotations

import itertools
import math
import random

import bmesh
import bpy
import numpy as np
from _common import MM, hex_to_linear
from mathutils import Vector

from tirol.design.library import LIBRARY
from tirol.design.seating import dining_chair_slots, has_own_chairs

# --------------------------------------------------------------------------- material constants & helpers
FAT_JOE_COLOUR = "#8A5A1C"  # ochre / tobacco velvet (inspiration photo data/inspiratie/couch.jpg)
ROSE_VELVET_COLOUR = "#AB746B"  # dusty-rose velvet: pixel median of the sofa in the owner's photo
ROSE_GOLD_COLOUR = "#B89B6E"  # woven gold scatter cushions in the same photo
LUCA_COLOUR = "#E6B08C"  # peach chenille (the variants' finish colour; photo data/inspiratie/fauteuil-shed.webp)
EVANI_COLOUR = "#D8CBB6"  # Sklum 'Evani' chenille, Tapiocabeige
MANI_COLOUR = "#C0A68C"  # pixel median of the seat/back fur in mani_jotex_2.jpg
MANI_FUR_TONES = ("#D6C7B3", "#DED1BF", "#CDBDA8")
MANI_FUR_BASE = "#CDBDA8"
MANI_TUFT_DENSITY = 5800  # tufts per m2 of exposed upholstery surface
MANI_SEED = 104
MANI_PILE = 0.02  # m: upholstery base stays this far inside the box; tufts fill it up to the box
CUBU_COLOUR = "#B4703A"  # Mondo 'Cubu' cognac leather
_CUBU_LIB = LIBRARY["dining_chair"]
CUBU_SIZE = (_CUBU_LIB.w * MM, _CUBU_LIB.d * MM, _CUBU_LIB.h * MM)  # m, W x D x H from LIBRARY
PLUMP_COLOUR = "#7A532E"  # Nous Living 'Plump', colour Bronze
ORGANIC_TABLE_COLOUR = "#A1B2B1"  # pale grey-blue ("duck-egg") high-gloss lacquer
ORGANIC_TABLE_TOP = 0.06  # m: thick slab with a fully rounded (bullnose) edge


def velvet_material(hex_color: str | None = None) -> bpy.types.Material:
    """Shared velvet upholstery material for a finish colour (sRGB hex; default the Fat Joe's ochre/brown)."""
    from materials import build_pbr_material

    hex_color = hex_color or FAT_JOE_COLOUR
    key = f"velvet_{hex_color.lstrip('#').lower()}"
    return bpy.data.materials.get(key) or build_pbr_material(
        key, {"color": hex_color, "pattern": "velvet", "roughness": 0.78}
    )


def chenille_material(hex_color: str | None = None) -> bpy.types.Material:
    """Shared chenille upholstery material for a finish colour (sRGB hex; default the Luca's caramel-peach)."""
    from materials import build_pbr_material

    hex_color = hex_color or LUCA_COLOUR
    key = f"chenille_{hex_color.lstrip('#').lower()}"
    return bpy.data.materials.get(key) or build_pbr_material(
        key, {"color": hex_color, "pattern": "chenille", "roughness": 0.9}
    )


def chrome_material() -> bpy.types.Material:
    """Polished chrome for tubular-steel frames (Sklum Evani / Cubu / Mani)."""
    from materials import build_pbr_material

    return bpy.data.materials.get("chrome_polished") or build_pbr_material(
        "chrome_polished", {"color": "#E4E4E6", "roughness": 0.08, "metallic": 1.0}
    )


def canvas_material() -> bpy.types.Material:
    """Natural canvas / sling fabric."""
    from materials import build_pbr_material

    return bpy.data.materials.get("canvas_natural") or build_pbr_material(
        "canvas_natural", {"color": "#E3D8C4", "roughness": 0.9}
    )


def leather_material(hex_color: str | None = None) -> bpy.types.Material:
    """Shared smooth leather upholstery material (sRGB hex; default the Cubu's cognac)."""
    from materials import build_pbr_material

    hex_color = hex_color or CUBU_COLOUR
    key = f"leather_{hex_color.lstrip('#').lower()}"
    return bpy.data.materials.get(key) or build_pbr_material(key, {"color": hex_color, "roughness": 0.45})


def lacquer_material(hex_color: str | None = None) -> bpy.types.Material:
    """Smooth high-gloss lacquer (sRGB hex; default the owner's pebble table)."""
    from materials import build_pbr_material

    hex_color = hex_color or ORGANIC_TABLE_COLOUR
    key = f"lacquer_{hex_color.lstrip('#').lower()}"
    return bpy.data.materials.get(key) or build_pbr_material(key, {"color": hex_color, "roughness": 0.16})


def _mani_fur_mat(name: str, hexcol: str) -> bpy.types.Material:
    """Matte fur: rough, a soft cream sheen, almost no specular (no leather gloss)."""
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    rgb = hex_to_linear(hexcol)
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = 0.95
    b.inputs["Metallic"].default_value = 0.0
    b.inputs["Sheen Weight"].default_value = 0.5
    b.inputs["Sheen Tint"].default_value = (*hex_to_linear("#FFF3E2"), 1)
    b.inputs["Sheen Roughness"].default_value = 0.35
    if "Specular IOR Level" in b.inputs:
        b.inputs["Specular IOR Level"].default_value = 0.08
    m.diffuse_color = (*rgb, 1)
    return m


def mani_materials() -> tuple[bpy.types.Material, list[bpy.types.Material]]:
    """(upholstery base, [three tuft creams]) of the Mani's natural-white faux fur."""
    base = _mani_fur_mat("faux_fur_mani_base", MANI_FUR_BASE)
    return base, [_mani_fur_mat(f"faux_fur_mani_{i}", c) for i, c in enumerate(MANI_FUR_TONES)]


# --------------------------------------------------------------------------- shared geometry helpers
def _lean_front(ob: bpy.types.Object, lean: float) -> None:
    """Lean the front (-y) face of a pillow back by up to ``lean`` (m) at its top; its rear face and foot stay put."""
    me = ob.data
    zs = [v.co.z for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    z0, z1, y0, y1 = min(zs), max(zs), min(ys), max(ys)
    for v in me.vertices:
        tz = (v.co.z - z0) / (z1 - z0)
        ty = (y1 - v.co.y) / (y1 - y0)  # 1 at the front face, 0 at the rear face
        v.co.y += lean * tz**1.3 * ty
    me.update()


def _fillet(pts, radius: float, closed: bool, seg: int = 8):
    """Round every corner of a polyline (3D points) with an arc of ``radius`` (clamped to half the shorter leg)."""
    v = [Vector(p) for p in pts]
    n = len(v)
    out = []
    for i in range(n):
        if not closed and i in (0, n - 1):
            out.append(v[i])
            continue
        a, b, c = v[i - 1], v[i], v[(i + 1) % n]
        d1, d2 = (a - b), (c - b)
        r = min(radius, d1.length / 2, d2.length / 2)
        p1, p2 = b + d1.normalized() * r, b + d2.normalized() * r
        for k in range(seg + 1):  # quadratic Bezier through the corner: smooth, close to an arc
            t = k / seg
            out.append((1 - t) ** 2 * p1 + 2 * (1 - t) * t * b + t**2 * p2)
    return out


def _tube(f, pts, r: float, mat, closed: bool = False, bend: float = 0.06) -> bpy.types.Object:
    """Round tube of radius ``r`` along a local polyline (x, y, z in the item frame, m), corners bent at ``bend``."""
    f.n += 1
    name = f"{f.it['id']}_{f.n:02d}"
    ca, sa = math.cos(f.a), math.sin(f.a)
    path = _fillet(pts, bend, closed)
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = r, 4, True
    sp = cu.splines.new("POLY")
    sp.points.add(len(path) - 1)
    for p, q in zip(sp.points, path, strict=True):
        p.co = (f.cx + q.x * ca - q.y * sa, f.cy + q.x * sa + q.y * ca, f.z0 + q.z, 1.0)
    sp.use_cyclic_u = closed
    tmp = bpy.data.objects.new(name + "_crv", cu)
    f.coll.objects.link(tmp)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    f.coll.objects.unlink(tmp)
    bpy.data.objects.remove(tmp)
    bpy.data.curves.remove(cu)
    me.materials.append(mat)
    for poly in me.polygons:
        poly.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    f.coll.objects.link(ob)
    ob["item_id"], ob["item_type"], ob["category"] = f.it["id"], f.it.get("type", ""), f.it.get("category", "")
    return ob


# --------------------------------------------------------------------------- dining chairs & desk chairs
def _style_leather(style: dict | None = None) -> bpy.types.Material:
    """Cubu leather in the active style's ``dining_chairs`` colour (default the Cubu's cognac)."""
    if style is None:
        import furniture as fu

        style = fu._ACTIVE_STYLE
    spec = ((style or {}).get("materials") or {}).get("dining_chairs") or {}
    return leather_material(spec.get("color"))


def _dining_chair_styled(f, lx: float, ly: float, yaw_deg: float, mat_seat, mat_leg, style: dict | None = None) -> None:
    """Dining chair at the table's local (lx, ly): always the owner's Mondo 'Cubu'."""
    del mat_seat, mat_leg
    cubu_at(f, lx, ly, yaw_deg, _style_leather(style), chrome_material())


def _dining_chair_sculpted(f, lx: float, ly: float, yaw_deg: float, mat_seat, mat_leg) -> None:
    """Generic sculpted dining chair (kept for reference / other chair types)."""
    rad = math.radians(yaw_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def _pt(dx: float, dy: float):
        return lx + dx * ca - dy * sa, ly + dx * sa + dy * ca

    cw, cd = 0.44, 0.44
    for sx in (-0.18, 0.18):
        for sy in (-0.18, 0.18):
            px, py = _pt(sx, sy)
            f.cyl(px, py, 0.0, 0.032, 0.032, 0.44, mat_leg, segments=12)
    f.box(lx, ly, 0.43, cw, cd, 0.045, mat_seat, bevel=0.08, extra_rot=(0.0, 0.0, rad))
    bx, by = _pt(0.0, 0.19)
    f.box(bx, by, 0.47, cw, 0.045, 0.36, mat_seat, bevel=0.08, extra_rot=(0.0, 0.0, rad))


def _desk_chair_styled(f, upholstery, metal) -> None:
    """Swivel desk chair facing local -y (the desk): 5-star base on castors, gas column, seat, backrest, armrests."""
    r = min(f.w, f.d) / 2 - 0.03
    for k in range(5):
        phi = math.radians(90 + 72 * k)
        f.box(0.5 * r * math.cos(phi), 0.5 * r * math.sin(phi), 0.055, r, 0.045, 0.03, metal, bevel=0.01,
              extra_rot=(0.0, 0.0, phi))  # fmt: skip
        f.sphere((r - 0.01) * math.cos(phi), (r - 0.01) * math.sin(phi), 0.0, 0.055, 0.055, 0.055, upholstery)
    f.cyl(0, 0, 0.08, 0.075, 0.075, 0.06, metal, segments=16)
    f.cyl(0, 0, 0.14, 0.05, 0.05, 0.27, metal, segments=16)
    f.box(0, -0.01, 0.41, 0.36, 0.30, 0.02, metal)
    f.box(0, -0.02, 0.43, 0.50, 0.48, 0.075, upholstery, bevel=0.035)
    f.box(0, 0.235, 0.40, 0.07, 0.025, 0.22, metal, bevel=0.005)
    f.box(0, 0.25, 0.56, 0.46, 0.06, 0.48, upholstery, bevel=0.035, extra_rot=(-0.12, 0.0, 0.0))
    for sgn in (-1, 1):
        f.box(sgn * 0.255, 0.02, 0.43, 0.025, 0.025, 0.21, metal)
        f.box(sgn * 0.255, 0.0, 0.64, 0.06, 0.25, 0.03, upholstery, bevel=0.012)


def build_cubu(f, leather, metal) -> None:
    """Mondo Collection 'Cubu' dining chair (library dining_chair)."""
    w, d, h = f.w, f.d, f.h
    r = 0.0125
    xs = w / 2 - r - 0.004
    yf, yr = -d / 2 + 0.035, d / 2 - r - 0.002
    z_rail, z_seat = 0.40, min(0.48, h - 0.25)
    y_post, y_top, z_top = 0.10, 0.17, h - 0.085
    loop = [(-xs, yf, 0.0), (-xs, yf, z_rail), (-xs, y_post, z_rail), (-xs, y_top, z_top),
            (xs, y_top, z_top), (xs, y_post, z_rail), (xs, yf, z_rail), (xs, yf, 0.0)]  # fmt: skip
    _tube(f, loop, r, metal, bend=0.06)
    for sx in (-1, 1):
        _tube(f, [(sx * xs, y_post - 0.02, z_rail), (sx * xs, yr, 0.06), (sx * xs, yr, 0.0)], r, metal, bend=0.04)
    _tube(f, [(-xs, yf + 0.04, z_rail - 0.03), (xs, yf + 0.04, z_rail - 0.03)], r * 0.8, metal)
    f.pillow(-w / 2 + 0.02, w / 2 - 0.02, -d / 2, y_post + 0.04, z_rail + r, z_seat, leather, 0.035,
             (0.004, 0.004, 0.0, 0.012, 0.018, 0.0))  # fmt: skip
    f.pillow(-w / 2 + 0.008, w / 2 - 0.008, y_top - 0.065, y_top + 0.065, h - 0.20, h, leather, 0.06,
             (0.006, 0.006, 0.01, 0.015, 0.01, 0.0))  # fmt: skip


def chair_frame(f, lx: float, ly: float, yaw_deg: float):
    """Frame of a Cubu chair at the table's local (lx, ly) turned by yaw_deg."""
    import furniture as fu

    ca, sa = math.cos(f.a), math.sin(f.a)
    w, d, h = CUBU_SIZE
    it = {"id": f.it["id"], "type": "dining_chair", "category": "dining",
          "center": [(f.cx + lx * ca - ly * sa) / MM, (f.cy + lx * sa + ly * ca) / MM],
          "rotation_deg": math.degrees(f.a) + yaw_deg, "w": w / MM, "d": d / MM, "h": h / MM, "z0": f.z0 / MM}  # fmt: skip
    sub = fu.StyledItemFrame(it, f.coll)
    sub.n = f.n
    return sub


def cubu_at(f, lx: float, ly: float, yaw_deg: float, leather, metal) -> None:
    """A Cubu chair around a table (seating slot of tirol.design.seating)."""
    sub = chair_frame(f, lx, ly, yaw_deg)
    build_cubu(sub, leather, metal)
    f.n = sub.n


def table_chair_slots(it: dict, w_mm: float, d_mm: float) -> list:
    """Automatic chairs of a dining table, or none when the plan has explicit dining_chair items at this table."""
    return [] if it.get("own_chairs") else dining_chair_slots(it.get("type", ""), w_mm, d_mm)


def mark_own_chairs(items: list[dict]) -> None:
    """Set ``own_chairs`` on every dining table that has explicit dining_chair items within its chair ring."""
    chairs = [it["center"] for it in items if it.get("type") == "dining_chair"]
    for it in items:
        if str(it.get("type", "")).startswith("dining_table"):
            it["own_chairs"] = has_own_chairs(it["center"], it["w"], it["d"], chairs)


# --------------------------------------------------------------------------- sofas
def _sofa_l_styled(f, leg: float, fab, mats: dict, chaise: bool = False, glb_pillow=None) -> None:
    """One-piece L sofa: main run along local x (back at +y), return leg at local +x (back on the +x side)."""
    w, d, h = f.w, f.d, f.h
    leg = min(leg, w, d)
    leg_h, seat_h = 0.11, 0.43
    back, arm = min(0.24, leg * 0.26), min(0.18, leg * 0.2)
    if chaise:
        leg_h, seat_h, back = 0.12, 0.40, min(0.20, leg * 0.22)
    for lx, ly in ((-w / 2 + 0.1, d / 2 - 0.1), (-w / 2 + 0.1, d / 2 - leg + 0.1), (w / 2 - 0.1, d / 2 - 0.1),
                   (w / 2 - 0.1, -d / 2 + 0.1), (w / 2 - leg + 0.1, -d / 2 + 0.1),
                   (w / 2 - leg + 0.1, d / 2 - leg + 0.1)):  # fmt: skip
        f.cyl(lx, ly, 0.0, 0.04, 0.04, leg_h, mats["dining_wood"], segments=12)
    f.box(-leg / 2, d / 2 - leg / 2, leg_h, w - leg, leg, 0.14, fab, bevel=0.03)
    f.box(w / 2 - leg / 2, 0.0, leg_h, leg, d, 0.14, fab, bevel=0.03)
    z_c, h_c = leg_h + 0.14, seat_h - leg_h - 0.14
    sd = leg - back
    main_len = w - (0.0 if chaise else arm) - back
    n_main = 1 if chaise else max(1, round(main_len / 0.75))
    for k in range(n_main):
        cx = -w / 2 + (0.0 if chaise else arm) + main_len * (k + 0.5) / n_main
        f.box(cx, d / 2 - back - sd / 2, z_c, main_len / n_main - 0.02, sd - 0.02, h_c, fab, bevel=0.05)
    ret_len = d - leg - arm
    n_ret = max(1, round(ret_len / 0.75))
    for k in range(n_ret):
        cy = -d / 2 + arm + ret_len * (k + 0.5) / n_ret
        f.box(w / 2 - back - sd / 2, cy, z_c, sd - 0.02, ret_len / n_ret - 0.02, h_c, fab, bevel=0.05)
    f.box(-back / 2, d / 2 - back / 2, leg_h, w - back, back, h - leg_h, fab, bevel=0.06)
    f.box(w / 2 - back / 2, 0.0, leg_h, back, d, h - leg_h, fab, bevel=0.06)
    if not chaise:
        f.box(-w / 2 + arm / 2, d / 2 - leg / 2, leg_h, arm, leg, 0.62 - leg_h, fab, bevel=0.05)
    f.box(w / 2 - leg / 2, -d / 2 + arm / 2, leg_h, leg, arm, 0.62 - leg_h, fab, bevel=0.05)
    if not (glb_pillow and glb_pillow(f, w / 2 - back - 0.30, d / 2 - back - 0.20, seat_h, yaw_deg=-45.0)):
        f.box(w / 2 - back - 0.25, d / 2 - back - 0.25, seat_h, 0.42, 0.14, 0.36, mats["accent_primary"],
              bevel=0.06, extra_rot=(0.15, 0.0, -0.785))  # fmt: skip
    f.box(-w / 2 + arm + 0.25, d / 2 - back - 0.08, seat_h, 0.38, 0.14, 0.34, mats["accent_secondary"], bevel=0.06,
          extra_rot=(0.15, 0.0, 0.1))  # fmt: skip


def build_fat_joe(f, leg: float, fab, plinth_mat, throws=None) -> None:
    """Loods 5 'Fat Joe' corner sofa (library sofa_fat_joe) in the sofa_l frame."""
    w, d, h = f.w, f.d, f.h
    leg = min(leg, w, d)
    plinth, seat_h, back, arm = 0.025, 0.42, 0.27, 0.25
    arm_h = min(0.685, h)
    x0, x1, y0, y1 = -w / 2, w / 2, -d / 2, d / 2
    xb, xs = x1 - leg, x1 - back
    yc = y1 - leg
    ins = 0.10
    f.box((x0 + x1) / 2, (yc + y1) / 2, 0.0, w - 2 * ins, leg - 2 * ins, plinth, plinth_mat)
    f.box((xb + x1) / 2, (y0 + yc) / 2 + ins, 0.0, leg - 2 * ins, yc - y0, plinth, plinth_mat)

    def splits(a: float, b: float, size: float) -> list[tuple[float, float]]:
        n = max(1, round((b - a) / size))
        return [(a + (b - a) * k / n, a + (b - a) * (k + 1) / n) for k in range(n)]

    def tuft(cx0, cx1, cy0, cy1, z0, z1, r, puff, o):
        ax0 = x0 if cy0 >= yc - 1e-6 else xb
        ay0 = y0 if cx0 >= xb - 1e-6 else yc
        f.pillow(max(ax0, cx0 - o), min(x1, cx1 + o), max(ay0, cy0 - o), min(y1, cy1 + o), z0, z1, fab, r, puff)

    cols_chaise, cols_run = splits(x0, xb, 0.35), splits(xb, xs, 0.37)
    rows_corner, rows_run = splits(yc, y1, 0.34), splits(y0 + arm, yc, 0.34)
    seat = {"z0": plinth, "z1": seat_h, "r": 0.07, "puff": (0.014, 0.014, 0.014, 0.014, 0.03, 0.0), "o": 0.027}
    for cx0, cx1 in cols_chaise:
        for cy0, cy1 in rows_corner:
            tuft(cx0, cx1, cy0, cy1, **seat)
    for cx0, cx1 in cols_run:
        for cy0, cy1 in rows_run + rows_corner:
            tuft(cx0, cx1, cy0, cy1, **seat)
    for cy0, cy1 in rows_run + rows_corner:
        tuft(xs, x1, cy0, cy1, plinth, h, 0.095, (0.01, 0.03, 0.012, 0.012, 0.022, 0.0), 0.025)
    for cx0, cx1 in cols_run:
        tuft(cx0, cx1, y1 - back, y1, seat_h - 0.10, h, 0.095, (0.012, 0.012, 0.01, 0.03, 0.022, 0.0), 0.025)
    for cx0, cx1 in [*cols_run, (xs, x1)]:
        tuft(cx0, cx1, y0, y0 + arm, plinth, arm_h, 0.10, (0.012, 0.012, 0.03, 0.01, 0.022, 0.0), 0.025)
    if throws:
        f.box(xs - 0.20, y1 - back - 0.22, seat_h, 0.46, 0.15, 0.40, throws[0], bevel=0.06,
              extra_rot=(0.15, 0.0, -0.785))  # fmt: skip
        f.box(xs - 0.10, yc - 0.45, seat_h, 0.15, 0.44, 0.38, throws[1], bevel=0.06, extra_rot=(0.0, -0.15, 0.0))


def build_fat_joe_chaises(f, fab, plinth_mat, left: bool, right: bool) -> None:
    """Fat Joe tufts in the plain sofa_l frame (library sofa_fat_joe_right / sofa_fat_joe_u)."""
    w, d, h = f.w, f.d, f.h
    leg = min(f.it.get("l_leg", 1000) / 1000, w, d)
    plinth, seat_h, back, arm, ins = 0.025, 0.42, 0.27, 0.25, 0.10
    arm_h = min(0.685, h)
    x0, x1, y0, y1 = -w / 2, w / 2, -d / 2, d / 2
    yr, ys = y1 - leg, y1 - back
    chaises = [(x0, x0 + leg)] * left + [(x1 - leg, x1)] * right
    f.box(0.0, (yr + y1) / 2, 0.0, w - 2 * ins, leg - 2 * ins, plinth, plinth_mat)
    for a, b in chaises:
        f.box((a + b) / 2, (y0 + yr) / 2 + ins, 0.0, leg - 2 * ins, yr - y0, plinth, plinth_mat)

    def splits(a: float, b: float, size: float) -> list[tuple[float, float]]:
        n = max(1, round((b - a) / size))
        return [(a + (b - a) * k / n, a + (b - a) * (k + 1) / n) for k in range(n)]

    def tuft(cx0, cx1, cy0, cy1, z0, z1, r, puff, o):
        if cy0 >= yr - 1e-6:
            ax0, ax1 = x0, x1
        else:
            ax0, ax1 = next((a, b) for a, b in chaises if cx0 >= a - 1e-6 and cx1 <= b + 1e-6)
        ay0 = y0 if any(cx0 >= a - 1e-6 and cx1 <= b + 1e-6 for a, b in chaises) else yr
        f.pillow(max(ax0, cx0 - o), min(ax1, cx1 + o), max(ay0, cy0 - o), min(y1, cy1 + o), z0, z1, fab, r, puff)

    sx0, sx1 = x0 + (0 if left else arm), x1 - (0 if right else arm)
    run_cols, run_rows = splits(sx0, sx1, 0.37), splits(yr, ys, 0.34)
    seat = {"z0": plinth, "z1": seat_h, "r": 0.07, "puff": (0.014, 0.014, 0.014, 0.014, 0.03, 0.0), "o": 0.027}
    for cx0, cx1 in run_cols:
        for cy0, cy1 in run_rows:
            tuft(cx0, cx1, cy0, cy1, **seat)
    for a, b in chaises:
        for cx0, cx1 in splits(a, b, 0.35):
            for cy0, cy1 in splits(y0, yr, 0.34):
                tuft(cx0, cx1, cy0, cy1, **seat)
    for cx0, cx1 in run_cols:
        tuft(cx0, cx1, ys, y1, plinth, h, 0.095, (0.012, 0.012, 0.01, 0.03, 0.022, 0.0), 0.025)
    for (a, b), outer in zip(chaises, ([-1] * left + [1] * right), strict=True):
        bx0, bx1 = (a, a + back) if outer < 0 else (b - back, b)
        puff = (0.03, 0.01, 0.012, 0.012, 0.022, 0.0) if outer < 0 else (0.01, 0.03, 0.012, 0.012, 0.022, 0.0)
        for cy0, cy1 in run_rows:
            tuft(bx0, bx1, cy0, cy1, seat_h - 0.10, h, 0.095, puff, 0.025)
    for side in ([] if left else [-1]) + ([] if right else [1]):
        ax0, ax1 = (x0, x0 + arm) if side < 0 else (x1 - arm, x1)
        puff = (0.03, 0.01, 0.012, 0.012, 0.022, 0.0) if side < 0 else (0.01, 0.03, 0.012, 0.012, 0.022, 0.0)
        for cy0, cy1 in [*run_rows, (ys, y1)]:
            tuft(ax0, ax1, cy0, cy1, plinth, arm_h, 0.10, puff, 0.025)


def build_rose_l(f, fab, feet_mat, oak, gold=None) -> None:
    """Dusty-rose velvet L sofa (library sofa_l_rose_velvet)."""
    w, d, h = f.w, f.d, f.h
    leg = min(f.it.get("l_leg", 1050) / 1000, w, d)
    x0, x1, y0, y1 = -w / 2, w / 2, -d / 2, d / 2
    feet, base_t, seat_t = 0.03, 0.15, 0.44
    rail_t = min(0.64, h - 0.20)
    rt, tray, gap = 0.24, 0.24, 0.008
    xc, yc = x1 - leg, y1 - leg
    xr, yr = x1 - rt, y1 - rt
    ott = min(1.0, max(0.6, (xc - x0) * 0.5))
    seat_puff = (0.008, 0.008, 0.008, 0.012, 0.022, 0.0)

    ins = 0.07
    for fx, fy in ((x0 + ins, y1 - ins), (x0 + ins, yc + ins), (x1 - ins, y1 - ins), (x1 - ins, y0 + ins),
                   (xc + ins, y0 + ins), (xc + ins, yc + ins), (xc - ins, yc + ins)):  # fmt: skip
        f.cyl(fx, fy, 0.0, 0.05, 0.05, feet, feet_mat, segments=12)
    bi = 0.015
    f.pillow(x0 + bi, x1 - bi, yc + bi, y1 - bi, feet, base_t, fab, 0.03, (0.004,) * 4 + (0.0, 0.0))
    f.pillow(xc + bi, x1 - bi, y0 + bi, yc + 0.02, feet, base_t, fab, 0.03, (0.004,) * 4 + (0.0, 0.0))

    f.pillow(x0, x0 + ott - gap, yc, y1, base_t, seat_t, fab, 0.06, (0.01, 0.012, 0.01, 0.014, 0.025, 0.0))
    f.pillow(x0 + ott, xc - gap, yc, yr - gap, base_t, seat_t, fab, 0.06, seat_puff)
    f.pillow(xc, xr - gap, yc, yr - gap, base_t, seat_t, fab, 0.06, seat_puff)
    f.box((xc + xr) / 2, yc - tray / 2, base_t - 0.005, xr - xc - 0.03, tray - 0.03, 0.03, oak, bevel=0.004)
    s0, s1 = y0 + rt, yc - tray
    n = max(1, round((s1 - s0) / 0.85))
    for k in range(n):
        a, b = s0 + (s1 - s0) * k / n, s0 + (s1 - s0) * (k + 1) / n
        f.pillow(xc, xr - gap, a + gap / 2, b - gap / 2, base_t, seat_t, fab, 0.06, seat_puff)

    rail_puff = (0.008, 0.008, 0.008, 0.008, 0.012, 0.0)
    f.pillow(x0 + ott, xc - gap / 2, yr, y1, base_t, rail_t, fab, 0.07, rail_puff)
    f.pillow(xc + gap / 2, x1, yr, y1, base_t, rail_t, fab, 0.07, rail_puff)
    cuts = [y0, *[s0 + (s1 - s0) * k / n for k in range(1, n)], yr - gap]
    for a, b in itertools.pairwise(cuts):
        f.pillow(xr, x1, a + gap / 2, b - gap / 2, base_t, rail_t, fab, 0.07, rail_puff)
    f.pillow(xc, xr - gap, y0, y0 + rt, base_t, rail_t, fab, 0.07, rail_puff)

    def lean_pillow(ya: float, yb: float) -> None:
        ob = f.pillow(xr - 0.25, xr - 0.03, ya, yb, seat_t - 0.03, h - 0.005, fab, 0.10,
                      (0.03, 0.04, 0.012, 0.012, 0.02, 0.0), n=12)  # fmt: skip
        ob.rotation_euler = (ob.rotation_euler[0], 0.20, ob.rotation_euler[2])

    lean_pillow(yc + 0.07, yr - 0.05)
    lean_pillow(y0 + rt + 0.05, y0 + rt + 0.05 + min(0.74, (s1 - s0) / n - 0.08))
    if gold is None:
        return

    def cushion(cx: float, cy: float, tilt_x: float, yaw: float) -> None:
        ob = f.pillow(cx - 0.22, cx + 0.22, cy - 0.07, cy + 0.07, seat_t - 0.03, seat_t + 0.40, gold, 0.06,
                      (0.01, 0.01, 0.03, 0.03, 0.0, 0.0), n=8)  # fmt: skip
        ob.rotation_euler = (tilt_x, 0.0, ob.rotation_euler[2] + yaw)

    cushion((x0 + ott + xc) / 2 + 0.12, yr - 0.13, -0.30, 0.12)
    cushion(xr - 0.47, y0 + rt + 0.13, 0.30, -0.35)


# --------------------------------------------------------------------------- armchairs (Luca, Evani, Mani, Plump)
def build_luca(f, fab, plinth_mat) -> None:
    """Bronx71 'Luca' armless lounge chair (library armchair_luca)."""
    w, d, h = f.w, f.d, f.h
    plinth, seat_h, seat_d = 0.03, 0.42, min(0.65, d - 0.25)
    y_front, y_rear = -d / 2, d / 2
    y_back = y_front + seat_d
    lean = min(0.16, (y_rear - y_back) * 0.4)
    ins = 0.14
    f.box(0, 0, 0.0, w - 2 * ins, d - 2 * ins, plinth, plinth_mat)
    o = 0.03
    for k in range(3):
        cx0, cx1 = -w / 2 + k * w / 3, -w / 2 + (k + 1) * w / 3
        x0, x1 = max(-w / 2, cx0 - o), min(w / 2, cx1 + o)
        f.pillow(x0, x1, y_front, y_back + 0.10, plinth / 2, seat_h, fab, 0.075,
                 (0.012, 0.012, 0.0, 0.035, 0.025, 0.0), n=12)  # fmt: skip
        back = f.pillow(x0, x1, y_back - 0.02, y_rear, plinth / 2, h, fab, 0.12,
                        (0.012, 0.012, 0.0, 0.03, 0.035, 0.0), n=12)  # fmt: skip
        _lean_front(back, lean)


def build_evani(f, fab, metal, sling) -> None:
    """Sklum 'Evani' lounge chair (library armchair_evani)."""
    w, d, h = f.w, f.d, f.h
    r = 0.0125
    xs = w / 2 - 0.05
    yf, yb = -d / 2 + 0.08, d / 2 - r - 0.002
    z_arm, z_back, z_seat = 0.56, 0.70, 0.36
    for sx in (-1, 1):
        x = sx * xs
        _tube(f, [(x, yf, r), (x, yb, r), (x, yb - 0.04, z_back), (x, yf + 0.02, z_arm), (x, yf, z_seat)],
              r, metal, closed=True, bend=0.07)  # fmt: skip
    _tube(f, [(-xs, yf + 0.03, z_seat), (xs, yf + 0.03, z_seat)], r, metal)
    _tube(f, [(-xs, yb - 0.035, z_back - 0.02), (xs, yb - 0.035, z_back - 0.02)], r, metal)
    f.box(0, (yf + yb) / 2 - 0.02, 0.30, 2 * xs - 0.03, yb - yf - 0.10, 0.012, sling, extra_rot=(-0.10, 0, 0))
    f.box(0, yb - 0.06, 0.32, 2 * xs - 0.03, 0.012, z_back - 0.34, sling, extra_rot=(-0.06, 0, 0))
    ai = w / 2 - 0.20
    f.pillow(-ai + 0.01, ai - 0.01, -d / 2 + 0.06, yb - 0.10, 0.31, 0.50, fab, 0.07, (0.01, 0.01, 0, 0.03, 0.03, 0.0))
    back = f.pillow(-ai + 0.02, ai - 0.02, yb - 0.36, yb - 0.07, 0.45, h, fab, 0.09, (0.01, 0.01, 0.01, 0.04, 0.03, 0))
    _lean_front(back, 0.10)
    for sx in (-1, 1):
        x0, x1 = (ai, w / 2) if sx > 0 else (-w / 2, -ai)
        f.pillow(x0, x1, -d / 2, yb - 0.12, 0.47, 0.73, fab, 0.10, (0.02, 0.02, 0.0, 0.04, 0.03, 0.0))


def _mani_bounds(ob):
    vs = [v.co for v in ob.data.vertices]
    return [(min(v[k] for v in vs), max(v[k] for v in vs)) for k in range(3)]


def _mani_slope_top(ob, drop_front: float) -> None:
    (_, _), (y0, y1), (z0, z1) = _mani_bounds(ob)
    zm = (z0 + z1) / 2
    for v in ob.data.vertices:
        ty = max(0.0, min(1.0, (y1 - v.co.y) / (y1 - y0)))
        tz = max(0.0, (v.co.z - zm) / (z1 - zm))
        v.co.z -= drop_front * ty**1.2 * tz
    ob.data.update()


def _mani_fluff(ob, amp: float = 0.008, freq: float = 22.0) -> None:
    from mathutils import noise

    me = ob.data
    me.update()
    for v in me.vertices:
        p = (ob.matrix_world @ v.co) * freq
        n = 0.5 + 0.5 * noise.noise(p) + 0.25 * noise.noise(p * 2.3)
        v.co -= v.normal * amp * max(0.0, min(1.25, n))
    me.update()


def _mani_world_tris(ob):
    me = ob.data
    me.calc_loop_triangles()
    mw = ob.matrix_world
    vs = [mw @ v.co for v in me.vertices]
    tris = [tuple(t.vertices) for t in me.loop_triangles]
    vol = sum(vs[a].dot(vs[b].cross(vs[c])) for a, b, c in tris)
    return vs, tris if vol > 0 else [(a, c, b) for a, b, c in tris]


def _mani_tufts(f, pieces, mats, rnd) -> bpy.types.Object:
    from mathutils.bvhtree import BVHTree

    hx, hy = f.w / 2, f.d / 2
    ca, sa = math.cos(f.a), math.sin(f.a)
    geo = [_mani_world_tris(ob) for ob in pieces]
    trees = [BVHTree.FromPolygons(vs, tris) for vs, tris in geo]
    ray = Vector((0.123, 0.311, 1.0)).normalized()

    def hidden(p: Vector, own: int) -> bool:
        for k, t in enumerate(trees):
            if k == own:
                continue
            o, hits = p.copy(), 0
            while hits < 16:
                loc = t.ray_cast(o, ray)[0]
                if loc is None:
                    break
                hits += 1
                o = loc + ray * 1e-5
            if hits % 2:
                return True
        return False

    def clamp(v: Vector) -> tuple[float, float, float]:
        dx, dy = v.x - f.cx, v.y - f.cy
        lx = max(-hx, min(hx, dx * ca + dy * sa))
        ly = max(-hy, min(hy, -dx * sa + dy * ca))
        return (f.cx + lx * ca - ly * sa, f.cy + lx * sa + ly * ca, max(f.z0, min(f.z0 + f.h, v.z)))

    me = bpy.data.meshes.new(f.it["id"] + "_fur")
    for m in mats:
        me.materials.append(m)
    bm = bmesh.new()
    n_tufts = 0
    for k, (vs, tris) in enumerate(geo):
        for a, b, c in tris:
            pa, pb, pc = vs[a], vs[b], vs[c]
            nrm = (pb - pa).cross(pc - pa)
            area = nrm.length / 2
            if area < 1e-9:
                continue
            nrm.normalize()
            cnt = area * MANI_TUFT_DENSITY * (0.35 if nrm.z < -0.6 else 1.0)
            n = int(cnt) + (1 if rnd.random() < cnt - int(cnt) else 0)
            for _ in range(n):
                u, v = rnd.random(), rnd.random()
                if u + v > 1:
                    u, v = 1 - u, 1 - v
                p = pa + (pb - pa) * u + (pc - pa) * v
                if hidden(p, k):
                    continue
                t1 = nrm.orthogonal().normalized()
                t2 = nrm.cross(t1)
                ang = rnd.uniform(0, 2 * math.pi)
                tang = t1 * math.cos(ang) + t2 * math.sin(ang)
                tilt = math.radians(rnd.uniform(55, 75))
                length = rnd.uniform(0.024, 0.042)
                g = Vector((0, 0, -0.5))
                droop = g - nrm * g.dot(nrm)
                dirv = (nrm * math.cos(tilt) + tang * math.sin(tilt) + droop).normalized()
                tip = p + dirv * length
                r = rnd.uniform(0.011, 0.018)
                base = p - nrm * 0.004
                rot = rnd.uniform(0, 2 * math.pi)
                root, mid = [], []
                for i in range(3):
                    q = rot + i * 2 * math.pi / 3
                    off = t1 * math.cos(q) + t2 * math.sin(q)
                    root.append(bm.verts.new(clamp(base + off * r)))
                    q2 = q + math.pi / 3
                    off2 = t1 * math.cos(q2) + t2 * math.sin(q2)
                    mpt = base + (tip - base) * 0.55 + off2 * r * 0.8 - nrm * length * 0.15
                    mid.append(bm.verts.new(clamp(mpt)))
                tv = bm.verts.new(clamp(tip))
                mi = rnd.choices((0, 1, 2), weights=(5, 3, 2))[0]
                for i in range(3):
                    i1 = (i + 1) % 3
                    for fv in ((root[i], root[i1], mid[i]), (root[i1], mid[i1], mid[i]), (mid[i], mid[i1], tv)):
                        fc = bm.faces.new(fv)
                        fc.material_index = mi
                        fc.smooth = True
                n_tufts += 1
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(f.it["id"] + "_fur", me)
    f.coll.objects.link(ob)
    ob["item_id"], ob["item_type"], ob["category"] = f.it["id"], f.it.get("type", ""), f.it.get("category", "")
    print(f"armchair_mani {f.it['id']}: {n_tufts} fur tufts")
    return ob


def build_mani(f, fur, tuft_mats, metal, *, verify: bool = False) -> None:
    """Jotex 'Mani leunstoel' (library armchair_mani): faux-fur tub chair on a polished steel tube sled frame.

    Pass ``verify=True`` to assert every generated vertex lies inside the item's rotated bounding box.
    """
    w, d, h = f.w, f.d, f.h
    pile = MANI_PILE
    yf, yr = -d / 2, d / 2

    r = 0.011
    xs = w / 2 - 0.075
    y_fp, y_rp = yf + 0.10, yr - 0.105
    z_rail = 0.505
    for sx in (-1, 1):
        x = sx * xs
        _tube(f, [(x, y_fp, r), (x, y_rp, r), (x, y_rp, z_rail), (x, y_fp, z_rail)], r, metal, closed=True, bend=0.07)
        _tube(f, [(x, y_rp, z_rail - 0.05), (x, y_rp, 0.60)], r, metal)
    for yy, zz in ((-0.17, 0.26), (y_rp - 0.03, 0.58)):
        _tube(f, [(-xs, yy, zz), (xs, yy, zz)], r * 0.9, metal)

    pieces = []
    xi = xs - r - 0.012
    pieces.append(f.pillow(-xi, xi, yf + pile, y_rp + 0.02, 0.20, 0.37, fur, 0.08,
                           (0.01, 0.01, 0.0, 0.07, 0.02, 0.03), n=14))  # fmt: skip
    pieces.append(f.pillow(-0.29, 0.29, yf + pile, 0.20, 0.30, 0.425 - pile / 2, fur, 0.06,
                           (0.03, 0.03, 0.0, 0.05, 0.05, 0.0), n=14))  # fmt: skip
    back = f.pillow(-xi + 0.02, xi - 0.02, 0.13, yr - pile, 0.28, h - 0.03, fur, 0.11,
                    (0.01, 0.01, 0.0, 0.04, 0.02, 0.0), n=14)  # fmt: skip
    _lean_front(back, 0.09)
    pieces.append(back)
    pieces.append(f.pillow(-w / 2 + pile, w / 2 - pile, 0.14, yr - pile, 0.55, h - pile, fur, 0.095,
                           (0.03, 0.03, 0.02, 0.04, 0.04, 0.01), n=14))  # fmt: skip
    for sx in (-1, 1):
        x0, x1 = (0.20, xi) if sx > 0 else (-xi, -0.20)
        puff_in = (0.01, 0.035) if sx > 0 else (0.035, 0.01)
        wall = f.pillow(x0, x1, yf + 0.025, yr - 0.03, 0.21, 0.60, fur, 0.07, (*puff_in, 0.0, 0.03, 0.02, 0.0), n=12)
        _mani_slope_top(wall, 0.06)
        pieces.append(wall)
        x0, x1 = (0.20, w / 2 - pile) if sx > 0 else (-w / 2 + pile, -0.20)
        roll = f.pillow(x0, x1, y_fp + 0.03, yr - 0.02, 0.43, h - pile, fur, 0.11,
                        (0.03, 0.03, 0.0, 0.05, 0.04, 0.02), n=14)  # fmt: skip
        _mani_slope_top(roll, 0.15)
        pieces.append(roll)
    bpy.context.view_layer.update()
    for ob in pieces:
        _mani_fluff(ob, amp=0.012)
    _mani_tufts(f, pieces, tuft_mats, random.Random(MANI_SEED))
    if verify:
        ca, sa = math.cos(f.a), math.sin(f.a)
        for ob in f.coll.objects:
            if ob.get("item_id") != f.it["id"] or ob.type != "MESH":
                continue
            mw = ob.matrix_world
            for v in ob.data.vertices:
                p = mw @ v.co
                dx, dy = p.x - f.cx, p.y - f.cy
                lx, ly, lz = dx * ca + dy * sa, -dx * sa + dy * ca, p.z - f.z0
                assert abs(lx) <= w / 2 + 1e-4 and abs(ly) <= d / 2 + 1e-4 and -1e-4 <= lz <= h + 1e-4, (ob.name, p)


def _plump_axis(lo: float, hi: float, step: float, dense=None) -> np.ndarray:
    xs = np.linspace(lo, hi, 2001)
    dens = np.ones_like(xs)
    if dense:
        c, hw, k = dense
        dens = np.where(np.abs(xs - c) < hw, k, 1.0)
    cum = np.concatenate([[0.0], np.cumsum((dens[1:] + dens[:-1]) / 2 * np.diff(xs))]) / step
    n = max(2, int(np.rint(cum[-1])))
    return np.interp(np.linspace(0.0, cum[-1], n + 1), cum, xs)


def _plump_box(xs, ys, zs, r: float):
    axes, key, pts, faces = (xs, ys, zs), {}, [], []

    def vid(p) -> int:
        k = (round(p[0], 7), round(p[1], 7), round(p[2], 7))
        if k not in key:
            key[k] = len(pts)
            pts.append(k)
        return key[k]

    for a in range(3):
        b, c = (a + 1) % 3, (a + 2) % 3
        for side in (-1, 0):
            ids = []
            for u in axes[b]:
                row = []
                for v in axes[c]:
                    p = [0.0, 0.0, 0.0]
                    p[a], p[b], p[c] = axes[a][side], u, v
                    row.append(vid(p))
                ids.append(row)
            for i in range(len(axes[b]) - 1):
                for j in range(len(axes[c]) - 1):
                    q = (ids[i][j], ids[i + 1][j], ids[i + 1][j + 1], ids[i][j + 1])
                    faces.append(q if side == -1 else q[::-1])
    p = np.array(pts)
    lo, hi = p.min(axis=0), p.max(axis=0)
    inner = np.clip(p, lo + r, hi - r)
    dv = p - inner
    n = dv / np.maximum(np.linalg.norm(dv, axis=1, keepdims=True), 1e-9)
    return inner + r * n, n, faces, p


def _plump_fold(s, lam: float, seed: float):
    ph = np.pi * s / lam + 0.55 * np.sin(s * 11.3 + seed) + 0.3 * np.sin(s * 29.7 + 2.0 * seed)
    return np.abs(np.sin(ph)) ** 0.6 - 1.0


def _plump_bump(s, a: float, b: float):
    t = np.clip((s - a) / (b - a), 0.0, 1.0)
    return np.sin(np.pi * t)


def _plump_pads(x, sw: float, hw: float):
    side = _plump_bump(np.abs(x), sw, hw)
    strip = 0.55 * np.clip(np.cos(np.pi * x / (2 * sw)), 0.0, 1.0) ** 0.7
    return np.where(np.abs(x) < sw, strip, side)


def _plump_seat():
    hw, yf, yb, top = 0.45, -0.45, 0.27, 0.35
    q, n, faces, _ = _plump_box(_plump_axis(-hw, hw, 0.009), _plump_axis(yf, yb, 0.014), _plump_axis(0.0, top, 0.012),
                             0.11)  # fmt: skip
    x, y, z = q[:, 0], q[:, 1], q[:, 2]
    wf, wx, wt = np.clip(-n[:, 1], 0, 1) ** 2, n[:, 0] ** 2, np.clip(n[:, 2], 0, 1) ** 2
    zc = np.clip(z / top, 0, 1)
    disp = wf * (0.035 * (1 - (x / hw) ** 2).clip(0) ** 0.7 * np.sin(np.pi * zc) ** 0.6
                 + 0.022 * (0.55 + 0.45 * np.abs(2 * zc - 1) ** 2) * np.clip(0.5 + 0.5 * np.sin(x * 37 + 1.5 * np.sin(x * 11)) + 0.4 * np.cos(z * 14 + x * 29), 0.15, 1.0)
                 * _plump_fold(x + 0.012 * np.sin(z * 17 + x * 6), 0.05, 0.3))  # fmt: skip
    disp += wx * (0.025 * _plump_bump(y, yf, yb) ** 0.6 * np.sin(np.pi * zc) ** 0.6 + 0.009 * _plump_fold(y, 0.06, 1.7))
    yc, ye = -0.17, 0.12
    rows = np.maximum(_plump_bump(y, yf, yc), _plump_bump(y, yc, ye)) ** 0.6
    pads = _plump_pads(x, 0.13, hw) ** 0.6
    disp += wt * (0.055 * rows * pads + 0.012 * rows * (np.abs(x) < 0.13) * _plump_fold(x, 0.03, 2.9))
    q[:, 2] *= 1 - 0.10 * np.clip((y - yf) / (ye - yf), 0, 1)
    out = q + disp[:, None] * n
    out[:, 1] -= 0.035 * zc**1.5 * np.clip((0.0 - y) / 0.45, 0, 1)
    return out, faces


def _plump_back():
    hw, top, th = 0.45, 0.80, 0.20
    q, n, faces, p = _plump_box(_plump_axis(-hw, hw, 0.013, dense=(0.0, 0.16, 2.6)), _plump_axis(-th, th, 0.016),
                             _plump_axis(0.0, top, 0.012), 0.10)  # fmt: skip
    k = 0.9 * np.clip((np.abs(q[:, 0]) - 0.30) / 0.15, 0, 1) ** 2 * np.clip((q[:, 2] - 0.60) / 0.20, 0, 1) ** 2
    q[:, 0] += k * (p[:, 0] - q[:, 0])
    q[:, 2] += k * (p[:, 2] - q[:, 2])
    q[:, 1] *= 1 - 0.45 * k
    x, y, z = q[:, 0].copy(), q[:, 1].copy(), q[:, 2].copy()
    wf, wr = np.clip(-n[:, 1], 0, 1) ** 2, np.clip(n[:, 1], 0, 1) ** 2
    wx, wt = n[:, 0] ** 2, np.clip(n[:, 2], 0, 1) ** 2
    seat, zc = 0.34, 0.60
    rows = np.maximum(_plump_bump(z, seat, zc), _plump_bump(z, zc, top + 0.02)) ** 0.6
    disp = wf * (0.055 * rows * _plump_pads(x, 0.14, hw) ** 0.6
                 + 0.017 * rows ** 0.5 * (np.abs(x) < 0.14) * _plump_fold(x + 0.008 * np.sin(z * 21), 0.032, 4.1))  # fmt: skip
    disp += wr * (0.03 * (1 - (x / hw) ** 2).clip(0) ** 0.7 * np.sin(np.pi * np.clip(z / top, 0, 1)) ** 0.6
                  - 0.014 * np.exp(-(((z - 0.40) / 0.022) ** 2)))  # fmt: skip
    disp += wx * 0.03 * np.sin(np.pi * np.clip(z / top, 0, 1)) ** 0.7 * _plump_bump(y, -th, th) ** 0.6
    disp += wt * 0.012 * _plump_bump(y, -th, th)
    out = q + disp[:, None] * n
    t = np.clip(z / top, 0, 1)
    out[:, 0] *= 1 - 0.18 * np.clip((z - 0.10) / 0.28, 0, 1) ** 2 - 0.07 * t**1.5
    out[:, 2] += (-0.06 * (1 - (x / hw) ** 2).clip(0) ** 1.5 + 0.02 * (np.abs(x) / hw) ** 6) * t**4
    v = (out[:, 1] + th) / (2 * th)
    y_front, y_rear = 0.08 + (z - 0.34) * 0.38, 0.45 - 0.01 * t
    out[:, 1] = y_front + v * (y_rear - y_front)
    return out, faces


def build_plump(f, fab) -> None:
    """Nous Living 'fauteuil Plump' (library armchair_plump)."""
    parts = [_plump_seat(), _plump_back()]
    allv = np.concatenate([v for v, _ in parts])
    lo, hi = allv.min(axis=0), allv.max(axis=0)
    tgt_lo, tgt_hi = np.array([-f.w / 2, -f.d / 2, 0.0]), np.array([f.w / 2, f.d / 2, f.h])
    for verts, faces in parts:
        v = tgt_lo + (verts - lo) / (hi - lo) * (tgt_hi - tgt_lo)
        f.n += 1
        name = f"{f.it['id']}_{f.n:02d}"
        me = bpy.data.meshes.new(name)
        me.from_pydata(v.tolist(), [], faces)
        me.update()
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        ob = f._place(name, me, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, fab)
        ob.scale = (1.0, 1.0, 1.0)


# --------------------------------------------------------------------------- organic pebble table
def _organic_table_top(f, z0: float, z1: float, mat, round_edge: bool = True) -> None:
    """Pebble table top: prism of the item's world footprint between z0 and z1 (m)."""
    f.n += 1
    name = f"{f.it['id']}_{f.n:02d}"
    pts = [(x * MM, y * MM) for x, y in f.it["polygon"]]
    if sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1], strict=True)) < 0:
        pts.reverse()
    bm = bmesh.new()
    bot = [bm.verts.new((x, y, f.z0 + z0)) for x, y in pts]
    top = [bm.verts.new((x, y, f.z0 + z1)) for x, y in pts]
    caps = [bm.faces.new(list(reversed(bot))), bm.faces.new(top)]
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    if round_edge:
        rim = list({e for c in caps for e in c.edges})
        bmesh.ops.bevel(bm, geom=rim, offset=0.45 * (z1 - z0), segments=5, profile=0.5, affect="EDGES",
                        clamp_overlap=True)  # fmt: skip
    bm.normal_update()
    for fc in bm.faces:
        fc.smooth = round_edge and abs(fc.normal.z) < 0.999
    for e in bm.edges:
        e.smooth = not any(abs(fc.normal.z) >= 0.999 for fc in e.link_faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    f.coll.objects.link(ob)
    ob["item_id"], ob["item_type"], ob["category"] = f.it["id"], f.it.get("type", ""), f.it.get("category", "")


def _smooth_sides(ob: bpy.types.Object) -> None:
    for p in ob.data.polygons:
        p.use_smooth = abs(p.normal.z) < 0.5


def build_organic_table(f, mat) -> None:
    """Owner's pebble dining table (library dining_table_organic) without chairs."""
    w, d, h = f.w, f.d, f.h
    t = ORGANIC_TABLE_TOP
    _organic_table_top(f, h - t, h, mat)
    _smooth_sides(f.cyl(w * 0.30, 0.0, 0.0, 0.26, min(0.44, 0.42 * d), h - t, mat, segments=48))
    for sy in (-1, 1):
        _smooth_sides(f.cyl(-w * 0.30, sy * 0.22 * d, 0.0, 0.14, 0.14, h - t, mat, segments=32))


# --------------------------------------------------------------------------- domain dispatcher
def build_seating_item(f, it: dict, mats: dict, accent_mat, style: dict, *, glb_pillow=None) -> bool:
    """Build seating/dining/table/bench items in styled mode. Returns True if handled."""
    t = it.get("type", "")
    tag = it.get("style_tag")
    w, d, h = f.w, f.d, f.h

    if t == "bar_stool":
        leg_r = min(w, d) * 0.38
        for sx in (-1, 1):
            for sy in (-1, 1):
                f.cyl(sx * leg_r, sy * leg_r, 0.0, 0.024, 0.024, h - 0.05, mats["metal_hardware"], segments=12)
        f.box(0, 0, 0.24, leg_r * 2.0, leg_r * 2.0, 0.018, mats["metal_hardware"])
        f.cyl(0, 0, h - 0.05, w * 0.92, d * 0.92, 0.05, accent_mat or mats["dining_wood"], segments=28)
        return True

    if t == "desk_chair":
        _desk_chair_styled(f, accent_mat or mats["dining_chairs"], mats["metal_hardware"])
        return True

    if t == "sofa_fat_joe":
        fab = mats[tag] if tag and tag in mats else velvet_material(it.get("color"))
        build_fat_joe(f, it.get("l_leg", 1000) * MM, fab, mats["metal_hardware"],
                      throws=(mats["accent_primary"], mats["accent_secondary"]))  # fmt: skip
        return True

    if t in ("sofa_fat_joe_right", "sofa_fat_joe_u"):
        fab = mats[tag] if tag and tag in mats else velvet_material(it.get("color"))
        build_fat_joe_chaises(f, fab, mats["metal_hardware"], left=t == "sofa_fat_joe_u", right=True)
        return True

    if t == "sofa_l_rose_velvet":
        fab = mats[tag] if tag and tag in mats else velvet_material(it.get("color") or ROSE_VELVET_COLOUR)
        build_rose_l(f, fab, mats["metal_hardware"], mats["dining_wood"], gold=chenille_material(ROSE_GOLD_COLOUR))
        return True

    if t == "armchair_luca":
        fab = mats[tag] if tag and tag in mats else chenille_material(it.get("color"))
        build_luca(f, fab, mats["metal_hardware"])
        return True

    if t == "armchair_evani":
        fab = mats[tag] if tag and tag in mats else chenille_material(it.get("color") or EVANI_COLOUR)
        build_evani(f, fab, chrome_material(), canvas_material())
        return True

    if t == "armchair_plump":
        fab = mats[tag] if tag and tag in mats else velvet_material(it.get("color") or PLUMP_COLOUR)
        build_plump(f, fab)
        return True

    if t == "armchair_mani":
        fur, tufts = mani_materials()
        build_mani(f, fur, tufts, chrome_material())
        return True

    if t == "dining_table_organic":
        lacquer = accent_mat or lacquer_material()
        build_organic_table(f, lacquer)
        for lx, ly, yaw, accent in table_chair_slots(it, w * 1000, d * 1000):
            _dining_chair_styled(
                f, lx, ly, yaw, mats["accent_primary"] if accent else mats["dining_chairs"], lacquer, style=style
            )
        return True

    if t in ("sofa_l", "sofa_chaise_l") or it.get("l_leg"):
        _sofa_l_styled(
            f,
            it.get("l_leg", 950) * MM,
            accent_mat or mats["sofa_fabric"],
            mats,
            chaise=t == "sofa_chaise_l",
            glb_pillow=glb_pillow,
        )
        return True

    if t == "ottoman":
        f.box(0, 0, 0.0, w * 0.9, d * 0.9, 0.05, mats["metal_hardware"], bevel=0.01)
        f.box(0, 0, 0.05, w, d, h - 0.05, accent_mat or mats["sofa_fabric"], bevel=0.06)
        return True

    if t.startswith("sofa") or t == "armchair":
        fab = accent_mat or mats["sofa_fabric"]
        leg_h = 0.11
        seat_h = 0.43
        arm = min(0.18, w * 0.16)
        back = min(0.24, d * 0.26)
        if t == "sofa_corner":
            main_d = min(0.96, d * 0.56)
            main_ly = d / 2 - main_d / 2
            chaise_w = min(0.98, w * 0.36)
            chaise_lx = w / 2 - chaise_w / 2
            for sx, sy in [
                (-w / 2 + 0.10, d / 2 - 0.10),
                (-w / 2 + 0.10, d / 2 - main_d + 0.10),
                (w / 2 - 0.10, d / 2 - 0.10),
                (w / 2 - 0.10, -d / 2 + 0.10),
                (w / 2 - chaise_w + 0.10, -d / 2 + 0.10),
            ]:
                f.cyl(sx, sy, 0.0, 0.04, 0.04, leg_h, mats["dining_wood"], segments=12)
            base_top = leg_h + 0.14
            f.box(-chaise_w / 2, main_ly, leg_h, w - chaise_w, main_d, 0.14, fab, bevel=0.03)
            f.box(chaise_lx, 0, leg_h, chaise_w, d, 0.14, fab, bevel=0.03)
            n_cush = 3
            cw = (w - 2 * arm) / n_cush
            seat_ly = d / 2 - (main_d + back) / 2
            for k in range(n_cush):
                cx = -w / 2 + arm + cw * (k + 0.5)
                f.box(
                    cx,
                    seat_ly,
                    base_top,
                    cw - 0.02,
                    main_d - back - 0.02,
                    seat_h - base_top,
                    fab,
                    bevel=0.05,
                )
            f.box(
                chaise_lx - arm / 2,
                -d / 2 + (d - main_d) / 2,
                base_top,
                chaise_w - arm,
                d - main_d - 0.02,
                seat_h - base_top,
                fab,
                bevel=0.05,
            )
            f.box(0, d / 2 - back / 2, base_top, w, back, h - base_top, fab, bevel=0.06)
            f.box(-w / 2 + arm / 2, seat_ly, base_top, arm, main_d - back, 0.62 - base_top, fab, bevel=0.05)
            f.box(w / 2 - arm / 2, seat_ly, base_top, arm, main_d - back, 0.62 - base_top, fab, bevel=0.05)
            if glb_pillow and glb_pillow(f, -w / 2 + arm + 0.36, d / 2 - back - 0.20, seat_h):
                return True
            f.box(
                -w / 2 + arm + 0.28,
                d / 2 - back - 0.09,
                seat_h,
                0.42,
                0.14,
                0.36,
                mats["accent_primary"],
                bevel=0.06,
                extra_rot=(0.15, 0.0, 0.12),
            )
            f.box(
                w / 2 - arm - 0.32,
                d / 2 - back - 0.09,
                seat_h,
                0.38,
                0.14,
                0.34,
                mats["accent_secondary"],
                bevel=0.06,
                extra_rot=(0.15, 0.0, -0.14),
            )
        else:
            for sx in (-w / 2 + 0.10, w / 2 - 0.10):
                for sy in (-d / 2 + 0.10, d / 2 - 0.10):
                    f.cyl(sx, sy, 0.0, 0.04, 0.04, leg_h, mats["dining_wood"], segments=12)
            f.box(0, 0, leg_h, w, d, 0.14, fab, bevel=0.03)
            n_cush = 1 if t in ("armchair", "sofa_chaise_end") else (2 if t == "sofa_2" else 3)
            cw = (w - 2 * arm) / n_cush
            for k in range(n_cush):
                cx = -w / 2 + arm + cw * (k + 0.5)
                f.box(cx, -back * 0.4, leg_h + 0.14, cw - 0.02, d - back, seat_h - leg_h - 0.14, fab, bevel=0.05)
            f.box(0, d / 2 - back / 2, leg_h, w, back, h - leg_h, fab, bevel=0.06)
            for sgn in (1,) if t == "sofa_chaise_end" else (-1, 1):
                f.box(sgn * (w / 2 - arm / 2), 0.0, leg_h, arm, d, 0.62 - leg_h, fab, bevel=0.05)
            if t != "armchair" and glb_pillow and glb_pillow(f, -w / 2 + arm + 0.36, d / 2 - back - 0.20, seat_h):
                pass
            elif t != "armchair":
                f.box(
                    -w / 2 + arm + 0.25,
                    d / 2 - back - 0.08,
                    seat_h,
                    0.38,
                    0.14,
                    0.34,
                    mats["accent_primary"],
                    bevel=0.06,
                )
            else:
                f.box(0, d / 2 - back - 0.07, seat_h, 0.34, 0.12, 0.30, mats["accent_secondary"], bevel=0.06)
        return True

    if t.startswith("dining_table"):
        wood = accent_mat or mats["dining_wood"]
        chair_mat = mats["dining_chairs"]
        is_oval = t == "dining_table_oval" or "oval" in it.get("name", "").lower()
        if t.startswith("dining_table_round"):
            f.cyl(0, 0, h - 0.04, w, d, 0.04, wood, segments=40)
            f.cyl(0, 0, 0.0, 0.22 if w >= 1.35 else 0.18, 0.22 if d >= 1.35 else 0.18, h - 0.04, wood, segments=28)
            for lx, ly, yaw, accent in table_chair_slots(it, w * 1000, d * 1000):
                _dining_chair_styled(f, lx, ly, yaw, mats["accent_primary"] if accent else chair_mat, wood, style=style)
            return True
        if is_oval:
            f.cyl(0, 0, h - 0.038, w, d, 0.038, wood, segments=44)
        else:
            f.box(0, 0, h - 0.038, w, d, 0.038, wood, bevel=0.012)
        for sx in (-1, 1):
            for sy in (-1, 1):
                f.cyl(sx * (w * 0.36), sy * (d * 0.34), 0.0, 0.055, 0.055, h - 0.038, wood, segments=14)
        for lx, ly, yaw, accent in table_chair_slots(it, w * 1000, d * 1000):
            _dining_chair_styled(f, lx, ly, yaw, mats["accent_primary"] if accent else chair_mat, wood, style=style)
        return True

    if t == "dining_chair":
        build_cubu(f, leather_material(it["color"]) if it.get("color") else _style_leather(style), chrome_material())
        return True

    if t == "coffee_table":
        wood = accent_mat or mats["dining_wood"]
        f.cyl(0, 0, h - 0.035, w, d, 0.035, wood, segments=36)
        for sx in (-w * 0.28, w * 0.28):
            for sy in (-d * 0.25, d * 0.25):
                f.cyl(sx, sy, 0.0, 0.04, 0.04, h - 0.035, wood, segments=12)
        f.cyl(w * 0.15, 0.0, h, 0.22, 0.22, 0.08, mats["accent_primary"], segments=22)
        return True

    if t == "side_table_pilastro":
        # Kartell Pilastro (model/products/side_table_pilastro.json): three rounded rings on a ~0.70 dia core, glossy
        # pink; same proportions as the neutral builder in build_model.py (was a plain box in styled renders).
        from materials import build_pbr_material

        col = it.get("color") or "#C8A4B4"
        key = f"pilastro_gloss_{col.lstrip('#').lower()}"
        pink = bpy.data.materials.get(key) or build_pbr_material(key, {"color": col, "roughness": 0.15})
        z = 0.0
        for part, frac in (("ring", 0.21), ("core", 0.22), ("ring", 0.17), ("core", 0.23), ("ring", 0.17)):
            ph = h * frac
            if part == "core":
                f.cyl(0, 0, z, w * 0.70, d * 0.70, ph, pink, segments=36)
            else:
                f.cyl(0, 0, z, w * 0.86, d * 0.86, ph * 0.2, pink, segments=36)
                f.cyl(0, 0, z + ph * 0.2, w, d, ph * 0.6, pink, segments=36)
                f.cyl(0, 0, z + ph * 0.8, w * 0.86, d * 0.86, ph * 0.2, pink, segments=36)
            z += ph
        return True

    if t == "side_table":
        wood = accent_mat or mats["dining_wood"]
        f.cyl(0, 0, h - 0.03, w, d, 0.03, wood, segments=36)
        f.cyl(0, 0, 0.0, w * 0.55, d * 0.55, 0.02, mats["metal_hardware"], segments=28)
        f.cyl(0, 0, 0.02, 0.05, 0.05, h - 0.05, mats["metal_hardware"], segments=12)
        return True

    if t == "bench":
        wood = accent_mat or mats["dining_wood"]
        f.box(0, 0, h - 0.045, w, d, 0.045, wood, bevel=0.01)
        for sx in (-w / 2 + 0.08, w / 2 - 0.08):
            f.box(sx, 0, 0.0, 0.045, d - 0.06, h - 0.045, wood)
        return True

    if t == "bench_cabinet":
        front_mat = accent_mat or mats["storage_fronts"]
        plinth, top_t, cush_t = 0.06, 0.035, 0.035
        body_h = max(0.18, h - plinth - top_t - cush_t)
        f.box(0, 0.02, 0.0, w - 0.02, d - 0.06, plinth, mats["baseboards"])
        f.box(0, 0.012, plinth, w, d - 0.024, body_h, front_mat, bevel=0.004)
        n_bays = max(2, round(w / 0.65))
        bay_w = w / n_bays
        for k in range(n_bays):
            cx = -w / 2 + (k + 0.5) * bay_w
            f.box(cx, -d / 2 + 0.011, plinth + 0.005, bay_w - 0.008, 0.020, body_h - 0.010, front_mat, bevel=0.004)
            handle_w = min(0.18, bay_w * 0.34)
            f.box(
                cx,
                -d / 2 - 0.008,
                plinth + body_h - 0.048,
                handle_w,
                0.018,
                0.012,
                mats["metal_hardware"],
                bevel=0.002,
            )
            if k > 0:
                sx = -w / 2 + k * bay_w
                f.box(sx, -d / 2 + 0.008, plinth + 0.002, 0.005, 0.016, body_h - 0.004, mats["metal_hardware"])
        seat_z = plinth + body_h
        f.box(0, -0.006, seat_z, w + 0.008, d + 0.012, top_t, mats["dining_wood"], bevel=0.008)
        f.box(0, 0.0, seat_z + top_t, w - 0.04, d - 0.04, cush_t, mats["sofa_fabric"], bevel=0.012)
        return True

    return False
