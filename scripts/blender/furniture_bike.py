"""Procedural Dutch city bike (``bike_parking``) for Blender styled mode.

A scale reference in the berging, so it should read as a real bike: round tyres with rims, hubs and spokes, a tube
frame (diamond for bike 1, step-through for bike 2, ...), fork, swept-back handlebar with grips, sprung saddle, rear
rack, mudguards, chainring with cranks and pedals, chain guard, lamp and kickstand. It fills the item box: length
along local x (front wheel at +x), handlebar width along local y, saddle/handlebar height ~ ``h``.
"""

from __future__ import annotations

import hashlib
import math
import re

import bmesh
import bpy
from mathutils import Matrix, Vector

FRAME_COLOURS = ("#1E2A24", "#2C3B4F", "#16181B", "#5A2A2E")  # bottle green, navy, black, burgundy


def _mat(key: str, spec: dict) -> bpy.types.Material:
    from materials import build_pbr_material

    return bpy.data.materials.get(key) or build_pbr_material(key, spec)


class _Parts:
    """Collects bmesh geometry per material in the item's local frame (metres, z from the item's floor)."""

    def __init__(self):
        self.bms: dict[str, tuple[bmesh.types.BMesh, bpy.types.Material]] = {}

    def bm(self, mat) -> bmesh.types.BMesh:
        if mat.name not in self.bms:
            self.bms[mat.name] = (bmesh.new(), mat)
        return self.bms[mat.name][0]

    def tube(self, mat, p0, p1, r: float, seg: int = 10, cap: bool = True) -> None:
        p0, p1 = Vector(p0), Vector(p1)
        axis = p1 - p0
        if axis.length < 1e-5:
            return
        bm = self.bm(mat)
        rot = axis.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        mtx = Matrix.Translation((p0 + p1) / 2) @ rot
        bmesh.ops.create_cone(bm, cap_ends=cap, segments=seg, radius1=r, radius2=r, depth=axis.length, matrix=mtx)

    def poly(self, mat, pts, r: float, seg: int = 10) -> None:
        for a, b in zip(pts, pts[1:], strict=False):
            self.tube(mat, a, b, r, seg=seg)
            self.ball(mat, b, r, seg=seg)

    def ball(self, mat, c, r: float, seg: int = 10) -> None:
        bmesh.ops.create_uvsphere(
            self.bm(mat), u_segments=seg, v_segments=max(4, seg // 2), radius=r, matrix=Matrix.Translation(c)
        )

    def ring(self, mat, c, R: float, rr: float, rw: float | None = None, a0: float = 0.0, a1: float = 2 * math.pi,
             n: int = 48, m: int = 8, axis: str = "y") -> None:  # fmt: skip
        """Torus (or arc a0..a1) of major radius R in the plane normal to ``axis`` (y: bike's wheel plane xz).

        Cross-section is an ellipse: ``rr`` radial, ``rw`` across (along the axis); default round."""
        bm = self.bm(mat)
        rw = rr if rw is None else rw
        closed = abs(a1 - a0 - 2 * math.pi) < 1e-6
        steps = n if closed else max(2, n)
        cx, cy, cz = c
        rows = []
        for i in range(steps if closed else steps + 1):
            a = a0 + (a1 - a0) * i / steps
            ca, sa = math.cos(a), math.sin(a)
            row = []
            for j in range(m):
                b = 2 * math.pi * j / m
                rad = R + rr * math.cos(b)
                off = rw * math.sin(b)
                if axis == "y":
                    row.append(bm.verts.new((cx + rad * ca, cy + off, cz + rad * sa)))
                else:  # axis x: ring in the yz plane
                    row.append(bm.verts.new((cx + off, cy + rad * ca, cz + rad * sa)))
            rows.append(row)
        for i in range(len(rows) if closed else len(rows) - 1):
            r0, r1 = rows[i], rows[(i + 1) % len(rows)]
            for j in range(m):
                j2 = (j + 1) % m
                bm.faces.new((r0[j], r0[j2], r1[j2], r1[j]))
        if not closed:
            bm.faces.new(list(reversed(rows[0])))
            bm.faces.new(rows[-1])

    def box(self, mat, c, size) -> None:
        bmesh.ops.create_cube(self.bm(mat), size=1.0, matrix=Matrix.Translation(c) @ Matrix.Diagonal((*size, 1.0)))

    def emit(self, f) -> None:
        for key, (bm, mat) in self.bms.items():
            f.n += 1
            name = f"{f.it['id']}_{f.n:02d}"
            me = bpy.data.meshes.new(name)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            bm.to_mesh(me)
            bm.free()
            for poly in me.polygons:
                poly.use_smooth = True
            ob = f._place(name, me, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, mat)
            ob.location.z = f.z0
            ob.scale = (1.0, 1.0, 1.0)
            ob["bike_part"] = key


def build_bike(f, it: dict, mats: dict, accent_mat=None) -> None:
    """Dutch city bike filling the item box (see module docstring)."""
    w, d, h = f.w, f.d, f.h
    num = int(m.group(1)) if (m := re.search(r"(\d+)$", it["id"])) else int(hashlib.md5(it["id"].encode()).digest()[0])
    step_through = num % 2 == 0  # bike 1 diamond frame, bike 2 step-through, ...
    frame_hex = it.get("color") or FRAME_COLOURS[(num - 1) % len(FRAME_COLOURS)]
    frame = (
        accent_mat
        if (accent_mat is not None and it.get("color"))
        else _mat(
            f"bike_frame_{frame_hex.lstrip('#').lower()}", {"color": frame_hex, "roughness": 0.35, "metallic": 0.3}
        )
    )
    rubber = _mat("bike_rubber", {"color": "#1A1A1A", "roughness": 0.92})
    chrome = _mat("bike_chrome", {"color": "#C9C9C6", "roughness": 0.18, "metallic": 1.0})
    alu = _mat("bike_alu", {"color": "#9C9C98", "roughness": 0.35, "metallic": 0.9})
    leather = _mat("bike_leather", {"color": "#4A2F1E", "roughness": 0.55})
    black = _mat("bike_black", {"color": "#121212", "roughness": 0.5})
    p = _Parts()

    # Wheels: 28" (622 rim, ~700 outer) for a full bike, scaled down for a compact one so it fits the box.
    R = min(0.35, 0.195 * w, 0.33 * h)
    wb = w - 2 * R - 0.02  # wheelbase
    ra, fa = Vector((-wb / 2, 0.0, R)), Vector((wb / 2, 0.0, R))
    k = R / 0.35  # frame scale
    for ax in (ra, fa):
        p.ring(rubber, ax, R - 0.019, 0.019, n=64, m=10)  # tyre
        p.ring(alu, ax, R - 0.045, 0.008, 0.011, n=64, m=8)  # rim
        p.tube(alu, ax + Vector((0, -0.05, 0)), ax + Vector((0, 0.05, 0)), 0.018, seg=14)  # hub
        for s in range(36):  # spokes, alternating flange side
            a = 2 * math.pi * s / 36
            side = 0.032 if s % 2 else -0.032
            rim = ax + Vector(((R - 0.052) * math.cos(a), 0.0, (R - 0.052) * math.sin(a)))
            a_h = a + (0.35 if s % 4 < 2 else -0.35)
            hub = ax + Vector((0.026 * math.cos(a_h), side, 0.026 * math.sin(a_h)))
            p.tube(chrome, hub, rim, 0.0011, seg=4, cap=False)
        # mudguard over the top half
        mg0, mg1 = (math.radians(-15), math.radians(200)) if ax is ra else (math.radians(-20), math.radians(160))
        p.ring(frame, ax, R + 0.028, 0.006, 0.030, a0=mg0, a1=mg1, n=40, m=8)

    # Frame points (side view x/z, y = 0)
    bb = Vector((ra.x + 0.44 * k, 0.0, 0.29 * k))
    st_dir = Vector((-math.cos(math.radians(72)), 0.0, math.sin(math.radians(72))))
    st_top = bb + st_dir * 0.54 * k
    head = Vector((math.cos(math.radians(69)), 0.0, -math.sin(math.radians(69))))  # down along the steerer
    ht_bot = fa - head * 0.40 * k + Vector((-0.045 * k, 0, 0))
    ht_top = ht_bot - head * 0.19 * k
    tr = 0.016
    p.tube(frame, ht_bot + head * 0.02, ht_top - head * 0.03, 0.021, seg=14)  # head tube
    p.tube(frame, bb, st_top, tr, seg=12)  # seat tube
    if step_through:  # double low tubes (Dutch "omafiets"), curved down into the bottom bracket
        for top, mid_z in ((ht_top + head * 0.05, 0.50), (ht_bot + head * -0.03, 0.36)):
            mid = Vector((bb.x + 0.18 * k, 0.0, mid_z * k))
            pts = [top, top.lerp(mid, 0.5) + Vector((0, 0, 0.03 * k)), mid, bb + Vector((0.03, 0, 0.02))]
            p.poly(frame, pts, tr * 0.95, seg=12)
    else:
        p.tube(frame, st_top - st_dir * 0.04, ht_top + head * 0.04, tr, seg=12)  # top tube
        p.tube(frame, bb, ht_bot + head * -0.04, tr * 1.15, seg=12)  # down tube
    for sy in (-0.055, 0.055):
        p.tube(frame, bb + Vector((0, sy * 0.6, 0)), ra + Vector((0, sy, 0)), 0.009, seg=8)  # chain stays
        p.tube(frame, st_top - st_dir * 0.05 + Vector((0, sy * 0.4, 0)), ra + Vector((0, sy, 0)), 0.008, seg=8)
        p.tube(frame, ht_bot + head * 0.02 + Vector((0, sy * 0.6, 0)), fa + Vector((0.02, sy, 0)), 0.011, seg=10)
    p.ball(frame, bb, 0.024, seg=12)

    # Seat post + sprung leather saddle
    sp_top = st_top + st_dir * 0.13 * k
    p.tube(chrome, st_top, sp_top, 0.0135, seg=10)
    p.tube(chrome, sp_top + Vector((-0.02, 0, 0)), sp_top + Vector((0.07, 0, 0.035)), 0.006, seg=8)  # saddle rails
    for sy in (-0.045, 0.045):  # rear saddle springs
        p.tube(chrome, sp_top + Vector((-0.08, sy, 0.0)), sp_top + Vector((-0.08, sy, 0.045)), 0.011, seg=10)
        p.tube(chrome, sp_top + Vector((-0.08, sy, 0.0)), sp_top + Vector((-0.01, 0, 0.0)), 0.004, seg=6)
    sad_z = sp_top.z + 0.045
    sad_x = sp_top.x + 0.01
    sb = p.bm(leather)
    me_pts = []
    for i in range(9):
        t = i / 8
        hw = 0.028 + 0.075 * (1 - t) ** 1.6  # wide rear, narrow nose
        me_pts.append((sad_x - 0.12 + 0.27 * t, hw, sad_z + 0.012 * math.sin(math.pi * t)))
    top = [sb.verts.new((x, -hw, z + 0.03)) for x, hw, z in me_pts] + [
        sb.verts.new((x, hw, z + 0.03)) for x, hw, z in reversed(me_pts)
    ]
    bot = [sb.verts.new((v.co.x, v.co.y * 0.92, v.co.z - 0.045)) for v in top]
    nn = len(top)
    sb.faces.new(top)
    sb.faces.new(list(reversed(bot)))
    for i in range(nn):
        j = (i + 1) % nn
        sb.faces.new((top[i], bot[i], bot[j], top[j]))

    # Steerer, stem and swept-back handlebar with grips, bell, lamp
    stem_top = ht_top - head * 0.10 * k
    p.tube(chrome, ht_top, stem_top, 0.012, seg=10)
    bar_z = max(stem_top.z + 0.04, h - 0.03)
    bar_c = Vector((stem_top.x - 0.02, 0.0, bar_z))
    p.tube(chrome, stem_top, bar_c, 0.012, seg=10)
    half = min(0.29, d / 2 - 0.02)
    for sgn in (-1, 1):
        pts = [bar_c, bar_c + Vector((-0.03, sgn * 0.10, 0.01)), bar_c + Vector((-0.13, sgn * (half - 0.05), 0.0)),
               bar_c + Vector((-0.20, sgn * half, -0.02))]  # fmt: skip
        p.poly(chrome, pts, 0.011, seg=10)
        g0, g1 = pts[-1], pts[-1] + Vector((-0.11, sgn * 0.01, -0.01))
        p.tube(black, g0.lerp(g1, -0.05), g1, 0.017, seg=12)  # grip
        p.tube(chrome, bar_c + Vector((-0.06, sgn * 0.16, 0.01)), bar_c + Vector((-0.17, sgn * 0.21, -0.02)), 0.004,
               seg=6)  # brake lever  # fmt: skip
    p.tube(chrome, bar_c + Vector((-0.04, -0.12, 0.02)), bar_c + Vector((-0.04, -0.12, 0.045)), 0.022, seg=16)  # bell
    lamp = ht_bot - head * 0.02 + Vector((0.07, 0, 0.0))
    p.tube(black, lamp + Vector((-0.03, 0, 0)), lamp + Vector((0.04, 0, 0)), 0.03, seg=16)
    p.tube(chrome, lamp + Vector((0.04, 0, 0)), lamp + Vector((0.046, 0, 0)), 0.026, seg=16)

    # Rear rack (bagagedrager) above the rear wheel, with struts to the axle
    rack_z = ra.z + R + 0.07
    rx0, rx1 = ra.x - R * 0.85, st_top.x - 0.02
    for sy in (-0.07, 0.07):
        p.tube(frame, (rx0, sy, rack_z), (rx1, sy, rack_z), 0.006, seg=8)
        p.tube(frame, (rx0 + 0.04, sy, rack_z), ra + Vector((0, sy * 1.0, 0)), 0.006, seg=8)
        p.tube(frame, (rx0 + 0.20, sy, rack_z), ra + Vector((0.02, sy, 0)), 0.006, seg=8)
    for x in (rx0, rx0 + (rx1 - rx0) / 2, rx1):
        p.tube(frame, (x, -0.07, rack_z), (x, 0.07, rack_z), 0.006, seg=8)
    p.box(_mat("bike_reflector", {"color": "#B0161B", "roughness": 0.3}), (rx0 - 0.01, 0, rack_z - 0.03),
          (0.02, 0.07, 0.03))  # fmt: skip

    # Drivetrain: chainring, cranks, pedals, chain guard
    cy = 0.075
    p.ring(alu, bb + Vector((0, cy, 0)), 0.095 * k, 0.006, 0.003, n=40, m=6)
    p.tube(alu, bb + Vector((0, -0.08, 0)), bb + Vector((0, 0.08, 0)), 0.012, seg=10)  # spindle
    for sgn, ang in ((1, math.radians(-60)), (-1, math.radians(120))):
        tip = bb + Vector((0.165 * k * math.cos(ang), sgn * 0.085, 0.165 * k * math.sin(ang)))
        p.tube(alu, bb + Vector((0, sgn * 0.085, 0)), tip, 0.009, seg=8)
        p.box(black, tip + Vector((0, sgn * 0.06, 0)), (0.09, 0.09, 0.022))
    guard = p.bm(frame)
    gpts = []
    for i in range(17):  # closed-loop chain guard silhouette: ring around the chainring, taper to the rear axle
        a = math.pi / 2 + math.pi * i / 16
        gpts.append((bb.x + 0.11 * k * math.cos(-a), bb.z + 0.11 * k * math.sin(-a)))
    gpts = [(ra.x + 0.02, ra.z - 0.045)] + list(reversed(gpts)) + [(ra.x + 0.02, ra.z + 0.045)]
    gy0, gy1 = cy + 0.012, cy + 0.024
    va = [guard.verts.new((x, gy1, z)) for x, z in gpts]
    vb = [guard.verts.new((x, gy0, z)) for x, z in gpts]
    guard.faces.new(va)
    guard.faces.new(list(reversed(vb)))
    for i in range(len(gpts)):
        j = (i + 1) % len(gpts)
        guard.faces.new((va[i], vb[i], vb[j], va[j]))

    # Kickstand (standaard): bike leans on it, foot on the floor
    p.tube(alu, bb + Vector((-0.06, -0.045, -0.01)), Vector((bb.x - 0.20 * k, -0.16, 0.005)), 0.008, seg=8)

    p.emit(f)
