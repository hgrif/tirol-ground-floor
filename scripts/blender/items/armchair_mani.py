"""Jotex 'Mani leunstoel' (library armchair_mani): a faux-fur tub chair on a polished steel tube sled frame.

Photos: data/inspiratie/tirol-meubels/mani_jotex_1..4.jpg (Jotex product page, article 2195625-01, colour
'natuurlijk wit'). Listed W 88 x D 74 x H 76, seat height 42, seat depth 60, seat width 80 (arm 25 above the seat).

Per side the frame is one closed tube loop (floor runner, front post, a level top rail at ~0.50 m, rear post), the
two loops tied by cross tubes hidden inside the shell. The upholstered tub hangs between them: a domed seat with a
round front bulge, a back wall, and thick arm rolls draped over the top rails that overhang outward past the tubes
and slope down from the back to the front, where the rail corner and the front post stay visible. The back carries
a wide roll that folds over the rear. Shapes and heights other than the listed ones are read from the side and front
photos (frame inset, rail height, shell bottom ~0.20 m). Every piece stays inside the item box, bottom on z = 0.

Fur: the upholstery base sits PILE (20 mm) inside the box in a darker cream; ~11.5k seeded tapered tufts (locks of
11-18 mm root, 24-42 mm long, leaning 55-75 deg off the surface and drooping along it) cover its exposed surface in
three near-identical matte creams, clamped into the box so the outline turns fuzzy. GLB ~3.7 MB.
"""

from __future__ import annotations

import math
import random

import bmesh
import bpy
from mathutils import Vector, noise
from mathutils.bvhtree import BVHTree

W, D, H = 880, 740, 760  # mm, as listed (W along the front)
FUR = "#C0A68C"  # pixel median of the seat/back fur in mani_jotex_2.jpg (front view, studio light)
# render tones: the median lifted to a matte creamy off-white (studio light shades the photo median), three
# near-identical creams for the tufts and a slightly darker, greyer one for the base surface between them (creases)
FUR_TONES = ("#D6C7B3", "#DED1BF", "#CDBDA8")
FUR_BASE = "#CDBDA8"
TUFT_DENSITY = 5800  # tufts per m2 of exposed upholstery surface
SEED = 104
PILE = 0.02  # m: the upholstery base stays this far inside the box; the tufts fill it up to the box
CHROME = "#DCDCDE"


def _bounds(ob):
    vs = [v.co for v in ob.data.vertices]
    return [(min(v[k] for v in vs), max(v[k] for v in vs)) for k in range(3)]


def _slope_top(ob, drop_front: float, y_from: float = 0.0) -> None:
    """Lower the upper half of a pillow towards its front (-y): by `drop_front` (m) at the front face, 0 at the
    rear; the share of the drop grows with height, so the bottom stays put and the top becomes a slope."""
    (_, _), (y0, y1), (z0, z1) = _bounds(ob)
    zm = (z0 + z1) / 2
    for v in ob.data.vertices:
        ty = max(0.0, min(1.0, (y1 - v.co.y) / (y1 - y0) - y_from) / (1 - y_from))
        tz = max(0.0, (v.co.z - zm) / (z1 - zm))
        v.co.z -= drop_front * ty**1.2 * tz
    ob.data.update()


def _fluff(ob, amp: float = 0.008, freq: float = 22.0) -> None:
    """Soft lumpy fur surface: push vertices INWARD along their normal by low-frequency noise (never outward, so the
    piece stays inside its box)."""
    me = ob.data
    me.update()
    for v in me.vertices:
        p = (ob.matrix_world @ v.co) * freq
        n = 0.5 + 0.5 * noise.noise(p) + 0.25 * noise.noise(p * 2.3)
        v.co -= v.normal * amp * max(0.0, min(1.25, n))
    me.update()


def _fur_mat(kit, name: str, hexcol: str):
    """Matte fur: rough, a soft cream sheen, almost no specular (no leather gloss)."""
    m = kit.mat(name, hexcol, 0.95, sheen=0.5, sheen_tint="#FFF3E2")
    bsdf = m.node_tree.nodes["Principled BSDF"]
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.08
    return m


def _world_tris(ob):
    me = ob.data
    me.calc_loop_triangles()
    mw = ob.matrix_world
    vs = [mw @ v.co for v in me.vertices]
    tris = [tuple(t.vertices) for t in me.loop_triangles]
    vol = sum(vs[a].dot(vs[b].cross(vs[c])) for a, b, c in tris)
    return vs, tris if vol > 0 else [(a, c, b) for a, b, c in tris]  # wound outward (the pillow grid is not)


def _tufts(f, pieces, mats, rnd: random.Random) -> bpy.types.Object:
    """Long-pile shag: many short tapered 3-sided tufts (root ring, drooping shoulder, tip) scattered over the exposed
    upholstery surface, leaning 55-75 deg off the normal in a random direction with a little droop. Points inside
    another piece are skipped (hidden). Every vertex is clamped into the item box, so the outline turns fuzzy but
    never leaves it."""
    w, d, h = f.w, f.d, f.h
    hx, hy = w / 2, d / 2
    geo = [_world_tris(ob) for ob in pieces]
    trees = [BVHTree.FromPolygons(vs, tris) for vs, tris in geo]

    ray = Vector((0.123, 0.311, 1.0)).normalized()

    def hidden(p: Vector, own: int) -> bool:
        """Inside another (closed) piece: an odd number of crossings along a fixed ray."""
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
        return (max(-hx, min(hx, v.x - f.cx)) + f.cx, max(-hy, min(hy, v.y - f.cy)) + f.cy,
                max(f.z0, min(f.z0 + h, v.z)))  # fmt: skip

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
            dens = TUFT_DENSITY * (0.35 if nrm.z < -0.6 else 1.0)  # undersides: sparse
            cnt = area * dens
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
                tilt = math.radians(rnd.uniform(55, 75))  # long pile lies down
                length = rnd.uniform(0.024, 0.042)
                g = Vector((0, 0, -0.5))
                droop = g - nrm * g.dot(nrm)  # gravity along the surface only: locks hang down, never into it
                dirv = (nrm * math.cos(tilt) + tang * math.sin(tilt) + droop).normalized()
                tip = p + dirv * length
                r = rnd.uniform(0.011, 0.018)  # a lock of fur, not a hair
                base = p - nrm * 0.004  # root sunk into the surface
                rot = rnd.uniform(0, 2 * math.pi)
                root, mid = [], []
                for i in range(3):
                    q = rot + i * 2 * math.pi / 3
                    off = t1 * math.cos(q) + t2 * math.sin(q)
                    root.append(bm.verts.new(clamp(base + off * r)))
                    q2 = q + math.pi / 3
                    off2 = t1 * math.cos(q2) + t2 * math.sin(q2)
                    mpt = base + (tip - base) * 0.55 + off2 * r * 0.8 - nrm * length * 0.15  # drooping shoulder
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
    print(f"armchair_mani: {n_tufts} fur tufts")
    return ob


def build(coll, kit) -> None:
    fur = _fur_mat(kit, "faux_fur_mani_base", FUR_BASE)
    tuft_mats = [_fur_mat(kit, f"faux_fur_mani_{i}", c) for i, c in enumerate(FUR_TONES)]
    chrome = kit.mat("chrome_mani", CHROME, 0.08)
    chrome.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0
    f = kit.frame("armchair_mani", W, D, H, coll)
    fm = kit.furniture
    w, d, h = f.w, f.d, f.h
    yf, yr = -d / 2, d / 2

    # ---- frame: two closed side loops + hidden cross tubes
    r = 0.011
    xs = w / 2 - 0.075  # tube centre lines (photo: posts ~75 mm inside the arm rolls)
    y_fp, y_rp = yf + 0.10, yr - 0.105  # front / rear posts
    z_rail = 0.505
    for sx in (-1, 1):
        x = sx * xs
        fm._tube(f, [(x, y_fp, r), (x, y_rp, r), (x, y_rp, z_rail), (x, y_fp, z_rail)], r, chrome, closed=True,
                 bend=0.07)  # fmt: skip
        fm._tube(f, [(x, y_rp, z_rail - 0.05), (x, y_rp, 0.60)], r, chrome)  # rear post up into the back
    for yy, zz in ((-0.17, 0.26), (y_rp - 0.03, 0.58)):  # cross tubes, buried in the seat body and the back
        fm._tube(f, [(-xs, yy, zz), (xs, yy, zz)], r * 0.9, chrome)

    pieces = []
    # ---- tub body: seat block with a round bulging front, its underside ~0.20 above the floor
    xi = xs - r - 0.012  # shell flanks just inside the tubes
    pieces.append(
        f.pillow(-xi, xi, yf + PILE, y_rp + 0.02, 0.20, 0.37, fur, 0.08, (0.01, 0.01, 0.0, 0.07, 0.02, 0.03), n=14)
    )
    # domed seat cushion (seat height 0.42, depth ~0.60 to the back wall)
    pieces.append(f.pillow(-0.29, 0.29, yf + PILE, 0.20, 0.30, 0.425 - PILE / 2, fur, 0.06, (0.03, 0.03, 0.0, 0.05, 0.05, 0.0),
                           n=14))  # fmt: skip
    # back wall behind the seat, leaning back
    back = f.pillow(-xi + 0.02, xi - 0.02, 0.13, yr - PILE, 0.28, h - 0.03, fur, 0.11,
                    (0.01, 0.01, 0.0, 0.04, 0.02, 0.0), n=14)  # fmt: skip
    fm._lean_front(back, 0.09)
    pieces.append(back)
    # wide back roll folded over the rear, flaring out to the arm rolls
    pieces.append(f.pillow(-w / 2 + PILE, w / 2 - PILE, 0.14, yr - PILE, 0.55, h - PILE, fur, 0.095,
                           (0.03, 0.03, 0.02, 0.04, 0.04, 0.01), n=14))  # fmt: skip
    for sx in (-1, 1):
        # inner side wall of the tub (from under the seat up into the arm roll)
        x0, x1 = (0.20, xi) if sx > 0 else (-xi, -0.20)
        puff_in = (0.01, 0.035) if sx > 0 else (0.035, 0.01)  # (+x, -x): the inner face bulges into the seat
        wall = f.pillow(x0, x1, yf + 0.025, yr - 0.03, 0.21, 0.60, fur, 0.07, (*puff_in, 0.0, 0.03, 0.02, 0.0), n=12)
        _slope_top(wall, 0.06)
        pieces.append(wall)
        # arm roll draped over the top rail: overhangs outward to the full width, hangs below the rail outside,
        # top slopes from the back (~0.74) to the front (~0.62); ends ~30 mm behind the front post
        x0, x1 = (0.20, w / 2 - PILE) if sx > 0 else (-w / 2 + PILE, -0.20)
        roll = f.pillow(x0, x1, y_fp + 0.03, yr - 0.02, 0.43, h - PILE, fur, 0.11,
                        (0.03, 0.03, 0.0, 0.05, 0.04, 0.02), n=14)  # fmt: skip
        _slope_top(roll, 0.15)
        pieces.append(roll)
    bpy.context.view_layer.update()  # matrix_world of the new objects
    for ob in pieces:
        _fluff(ob, amp=0.012)  # deeper lumps: the base sits a little inside, the tufts carry the volume
    _tufts(f, pieces, tuft_mats, random.Random(SEED))
    # sanity: everything inside the box (the GLB build asserts the floor; this keeps the sides honest)
    for ob in coll.objects:
        for v in ob.data.vertices:
            p = ob.matrix_world @ v.co
            assert abs(p.x) <= w / 2 + 1e-4 and abs(p.y) <= d / 2 + 1e-4 and -1e-4 <= p.z <= h + 1e-4, (ob.name, p)
