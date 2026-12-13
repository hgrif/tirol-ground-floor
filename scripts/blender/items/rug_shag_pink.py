"""Pink shag / rya rug (inspiration photo data/inspiratie/rug_shag_pink_pinterest.jpg, no shop product).

Deep long-pile wool, all pink / purple (owner 2026-12-10: no orange-red parts). One bmesh: a thin felt base with a
soft, irregular edge plus ~9k tilted, tapered tuft spikes on a jittered grid (seeded, so every build is the same), in
three pink tones and a violet one. Footprint centre at the origin, bottom on z = 0, FRONT at -y.
"""

import math
import random
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[3] / "src"
if str(_SRC) not in sys.path:
    sys.path.append(str(_SRC))

import bmesh  # noqa: E402
import bpy  # noqa: E402

from tirol.design.library import LIBRARY  # noqa: E402

_LIB = LIBRARY["rug_shag_pink"]
W, D, H = _LIB.w, _LIB.d, _LIB.h  # mm, driven from tirol.design.library.LIBRARY
BASE_T = 0.008  # felt backing, m
PITCH = 0.034  # tuft grid pitch, m
SEED = 104

PINK = "#B96A8A"  # pixel median of the lit pile (model/products/rug_shag_pink.json)
PINK_LIT = "#D78AAD"  # median of the brightest (V > 0.75) pink pile = tuft tips in the light
VIOLET = "#9A6A9E"  # lilac-violet tufts mixed in (pink/purple only)


def _shade(hexcol: str, f: float) -> str:
    return "#" + "".join(f"{min(255, max(0, round(int(hexcol[i : i + 2], 16) * f))):02X}" for i in (1, 3, 5))


def build(coll, kit) -> None:
    f = kit.frame("rug_shag_pink", W, D, H, coll)
    w, d, h = f.w, f.d, f.h
    hx, hy = w / 2, d / 2
    rnd = random.Random(SEED)
    mats = [
        kit.mat("wool_pink", PINK, 0.95, sheen=0.6, sheen_tint="#F2C6DA"),
        kit.mat("wool_pink_light", PINK_LIT, 0.95, sheen=0.6, sheen_tint="#F2C6DA"),
        kit.mat("wool_pink_dark", _shade(PINK, 0.82), 0.95, sheen=0.6, sheen_tint="#F2C6DA"),
        kit.mat("wool_violet", VIOLET, 0.95, sheen=0.6, sheen_tint="#E2C6F2"),
    ]
    me = bpy.data.meshes.new("rug_shag_pink")
    for m in mats:
        me.materials.append(m)
    bm = bmesh.new()

    # --- felt base: rounded rectangle with a wavy edge (inset up to 12 mm; edge midpoints touch the box)
    edge = []
    n_side = 24
    corners = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    for k in range(4):
        (x0, y0), (x1, y1) = corners[k], corners[(k + 1) % 4]
        nx, ny = (y1 - y0), -(x1 - x0)  # outward normal (counter-clockwise outline)
        ln = math.hypot(nx, ny)
        nx, ny = nx / ln, ny / ln
        for i in range(n_side):
            t = i / n_side
            inset = 0.0 if i == n_side // 2 else rnd.uniform(0.002, 0.012)
            if i == 0:
                inset = 0.03  # soften the corner
            edge.append((x0 + (x1 - x0) * t - nx * inset, y0 + (y1 - y0) * t - ny * inset))
    bot = [bm.verts.new((x, y, 0.0)) for x, y in edge]
    top = [bm.verts.new((x, y, BASE_T)) for x, y in edge]
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    for i in range(len(edge)):
        j = (i + 1) % len(edge)
        bm.faces.new((bot[i], bot[j], top[j], top[i]))

    # --- tufts: tapered 4-sided spikes leaning in a random direction, tips kept inside the box
    nx_, ny_ = int(w / PITCH), int(d / PITCH)
    tallest = None
    for i in range(nx_):
        for j in range(ny_):
            x = -hx + (i + 0.5) * PITCH + rnd.uniform(-0.4, 0.4) * PITCH
            y = -hy + (j + 0.5) * PITCH + rnd.uniform(-0.4, 0.4) * PITCH
            edge_dist = min(hx - abs(x), hy - abs(y))
            if edge_dist < 0.02 and rnd.random() < 0.35:  # ragged, soft edge
                continue
            r = rnd.uniform(0.016, 0.024)  # half-width of the tuft root
            top_z = rnd.uniform(0.62, 1.0) * h
            lean = rnd.uniform(0.012, 0.045)
            a = rnd.uniform(0, 2 * math.pi)
            tx = max(-hx, min(hx, x + lean * math.cos(a)))
            ty = max(-hy, min(hy, y + lean * math.sin(a)))
            rot = rnd.uniform(0, math.pi / 2)
            root = []
            for k in range(4):
                ang = rot + k * math.pi / 2
                px = max(-hx, min(hx, x + r * math.cos(ang)))
                py = max(-hy, min(hy, y + r * math.sin(ang)))
                root.append(bm.verts.new((px, py, BASE_T * 0.5)))
            # a shoulder ring halfway (pile droops) and the tip
            mid = []
            for k in range(4):
                ang = rot + k * math.pi / 2 + math.pi / 4
                rr = r * 0.75
                px = max(-hx, min(hx, (x + tx) / 2 + 0.4 * (tx - x) + rr * math.cos(ang)))
                py = max(-hy, min(hy, (y + ty) / 2 + 0.4 * (ty - y) + rr * math.sin(ang)))
                mid.append(bm.verts.new((px, py, top_z * 0.6)))
            tip = bm.verts.new((tx, ty, top_z))
            if tallest is None or top_z > tallest.co.z:
                tallest = tip
            mi = rnd.choices((0, 1, 2, 3), weights=(6, 3, 2, 2))[0]
            faces = []
            for k in range(4):
                k1 = (k + 1) % 4
                faces.append(bm.faces.new((root[k], root[k1], mid[k])))
                faces.append(bm.faces.new((root[k1], mid[k1], mid[k])))
                faces.append(bm.faces.new((mid[k], mid[k1], tip)))
            for fc in faces:
                fc.material_index = mi
                fc.smooth = True
    tallest.co.z = h  # the pile reaches the stated height exactly
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("rug_shag_pink", me)
    coll.objects.link(ob)
