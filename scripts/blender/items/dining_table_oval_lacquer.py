"""Oval lacquer dining table (inspiration: data/inspiratie/table_oval_lacquer_pinterest.jpg; no shop product).

Pale blue-grey high-gloss lacquer: a long soft-racetrack top (superellipse, exponent 2.4) with a thick, fully
rounded (bullnose) edge, on three chunky columns: one wide flattened-oval pedestal (long axis across the table) at
the -x end and two round columns, front and back, at the +x end, as in the photo. Sizes are estimates from the
photo (chairs and the 750 mm table height as scale). No chairs.
"""

from __future__ import annotations

import itertools
import math

import bmesh
import bpy

W, D, H = 2200, 1000, 750  # mm: footprint box (library size)
TOP_T = 0.065  # m: top thickness; the edge is a full half-round of TOP_T / 2
EXP = 2.4  # superellipse exponent: 2 = ellipse, higher = squarer racetrack
LACQUER = "#9BADAC"  # pixel median of the lacquer (top edge + columns) in the photo, warm pixels dropped
N = 96  # outline points


def _outline(a: float, b: float) -> list[tuple[float, float]]:
    """Superellipse |x/a|^EXP + |y/b|^EXP = 1, counter-clockwise, N points, touching +-a and +-b."""
    e = 2 / EXP
    pts = []
    for k in range(N):
        t = 2 * math.pi * k / N
        c, s = math.cos(t), math.sin(t)
        pts.append((a * math.copysign(abs(c) ** e, c), b * math.copysign(abs(s) ** e, s)))
    return pts


def _top(f, z_top: float, mat) -> None:
    """Top: stack of superellipse rings, inset along a half-circle profile, so the edge is a thick rounded nose."""
    r = TOP_T / 2
    zc = z_top - r
    prof = []  # (inset, z) from bottom to top
    steps = 12
    for i in range(steps + 1):
        ang = -math.pi / 2 + math.pi * i / steps
        prof.append((r * (1 - math.cos(ang)), zc + r * math.sin(ang)))
    bm = bmesh.new()
    rings = []
    for inset, z in prof:
        pts = _outline(f.w / 2 - inset, f.d / 2 - inset)
        rings.append([bm.verts.new((x, y, z)) for x, y in pts])
    bot = bm.faces.new(list(reversed(rings[0])))
    top = bm.faces.new(rings[-1])
    sides = []
    for lo, hi in itertools.pairwise(rings):
        for i in range(N):
            j = (i + 1) % N
            sides.append(bm.faces.new((lo[i], lo[j], hi[j], hi[i])))
    for fc in sides:
        fc.smooth = True
    bot.smooth = top.smooth = False
    bm.normal_update()
    f.n += 1
    name = f"{f.it['id']}_{f.n:02d}"
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    f.coll.objects.link(ob)
    ob["item_id"], ob["item_type"], ob["category"] = f.it["id"], f.it.get("type", ""), f.it.get("category", "")


def _smooth_sides(ob) -> None:
    for p in ob.data.polygons:
        p.use_smooth = abs(p.normal.z) < 0.5  # round column walls smooth, caps flat


def build(coll, kit) -> None:
    lacquer = kit.mat("lacquer_duck_egg", LACQUER, 0.12)
    f = kit.frame("dining_table_oval_lacquer", W, D, H, coll)
    z_under = f.h - TOP_T
    # wide flattened-oval pedestal at the -x end, long axis across the table (y)
    _smooth_sides(f.cyl(-0.70, 0.0, 0.0, 0.26, 0.54, z_under, lacquer, segments=48))
    # two round columns at the +x end, front and back
    for sy in (-1, 1):
        _smooth_sides(f.cyl(0.72, sy * 0.24, 0.0, 0.20, 0.20, z_under, lacquer, segments=40))
    _top(f, f.h, lacquer)
