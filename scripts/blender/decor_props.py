"""Styling props of a decor trial (model/trials/<name>.json -> geometry.json "props"; docs/tools/decor_trials.md).

Small things that make a room look lived in (cushions, books, vases, striped curtains, wall panels, play furniture) and
that are not library items: they never enter a design variant. A prop uses the item frame (furniture.StyledItemFrame):
centre, rotation, w x d x h box in mm, z0, front at local -y, wall at local +y. `kind` picks the builder below.
Deterministic (seeded by the prop id); runs inside Blender's Python only.
"""

from __future__ import annotations

import hashlib
import math
import random
from pathlib import Path

import bpy
import furniture as fu
import wall_art
from materials import build_pbr_material

TEX = "assets/textures/trials"
BOOKS = ["#8C2F39", "#C8953D", "#E9DCC3", "#5B7FA8", "#4F5A33", "#D58E86", "#2F3B4A", "#C8553D", "#F2E8D5"]
BLOOMS = ["#C8553D", "#E6A09A", "#F2E3CB", "#D98A2B", "#9B4A6B"]


def _mat_key(color: str, rough: float = 0.6, pattern: str = "solid", **kw) -> str:
    extras = "_".join(f"{k}={kw[k]}" for k in sorted(kw))
    raw = f"prop_{pattern}_{color.strip().lstrip('#').lower()}_{rough}" + (f"_{extras}" if extras else "")
    if len(raw) > 60:
        digest = hashlib.sha256(raw.encode()).hexdigest()[:12]
        return f"{raw[:47]}_{digest}"
    return raw


def mat(color: str, rough: float = 0.6, pattern: str = "solid", **kw) -> bpy.types.Material:
    key = _mat_key(color, rough, pattern, **kw)
    return bpy.data.materials.get(key) or build_pbr_material(
        key, {"color": color, "roughness": rough, "pattern": pattern, **kw}
    )


def tiled(texture: str, w_mm: float, h_mm: float, rough: float, mapping: str, bump: float = 0.0):
    key = f"prop_tex_{texture}_{mapping}"
    return bpy.data.materials.get(key) or build_pbr_material(key, {
        "color": "#C9B79C", "roughness": rough, "pattern": "image_tile", "texture": f"{TEX}/{texture}.jpg",
        "tile_size_mm": w_mm, "tile_size_y_mm": h_mm, "mapping": mapping, "bump_strength": bump})  # fmt: skip


SURFACES = {  # wall_panel "surface": (file, repeat w, repeat h, roughness, bump)
    "patchwork": ("tiles_patchwork", 1200, 1200, 0.2, 0.1),
    "marbled": ("paper_marbled_ochre", 1200, 1200, 0.75, 0.0),
    "terracotta": ("tiles_terracotta", 900, 800, 0.4, 0.1),
}


def mesh_object(f, verts, faces, material, smooth=False, mats=None, face_mat=None):
    """Object from local coordinates (m), z from the prop's z0."""
    f.n += 1
    name = f"{f.it['id']}_{f.n:02d}"
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    ob = f._place(name, me, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, material)
    ob.location.z = f.z0
    ob.scale = (1.0, 1.0, 1.0)
    for m in mats or []:
        me.materials.append(m)
    for i, poly in enumerate(me.polygons):
        poly.use_smooth = smooth
        if face_mat:
            poly.material_index = face_mat[i]
    return ob


def extrude_xy(f, outline, z0, z1, material):
    """Horizontal slab with a free outline (local x, y in m)."""
    n = len(outline)
    v = [(x, y, z0) for x, y in outline] + [(x, y, z1) for x, y in outline]
    faces = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    return mesh_object(f, v, faces, material)


def extrude_xz(f, outline, y0, y1, material):
    """Upright slab on the wall with a free outline (local x, z in m); y0 = front."""
    n = len(outline)
    v = [(x, y0, z) for x, z in outline] + [(x, y1, z) for x, z in outline]
    faces = [tuple(range(n)), tuple(reversed(range(n, 2 * n)))]
    faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
    return mesh_object(f, v, faces, material)


def lathe(f, profile, material, lx=0.0, ly=0.0, seg=36, sx=1.0, sy=1.0, material2=None, stripe=0):
    """Surface of revolution around (lx, ly): profile = [(radius, z), ...] in m; sx / sy squash it to an oval."""
    v, faces, fm = [], [], []
    for r, z in profile:
        for k in range(seg):
            a = 2 * math.pi * k / seg
            v.append((lx + r * sx * math.cos(a), ly + r * sy * math.sin(a), z))
    for i in range(len(profile) - 1):
        for k in range(seg):
            k2 = (k + 1) % seg
            faces.append((i * seg + k, i * seg + k2, (i + 1) * seg + k2, (i + 1) * seg + k))
            fm.append((i // stripe) % 2 if stripe else 0)
    return mesh_object(f, v, faces, material, smooth=True, mats=[material2] if material2 else None,
                       face_mat=fm if material2 else None)  # fmt: skip


def pebble(a: float, b: float, n: int = 64, wob: float = 0.10, ph: float = 0.6):
    return [
        (
            a * (1 + wob * math.sin(2 * t + ph)) * math.cos(t) / (1 + wob),
            b * (1 + wob * math.cos(3 * t + ph)) * math.sin(t) / (1 + wob),
        )
        for t in (2 * math.pi * k / n for k in range(n))
    ]


# ------------------------------------------------------------------ textiles
def curtain(f, p, rng):
    """furniture.build_curtain, with vertical stripes of `color2` when given (one stripe per fold)."""
    fabric = fu.linen_material(p.get("color"))
    fu.build_curtain(f, fabric, mat("#B08D57", 0.35, metallic=0.9))
    if p.get("color2"):
        me = bpy.data.objects[f"{p['id']}_fabric"].data
        me.materials.append(fu.linen_material(p["color2"]))
        period = p.get("stripe", 45) / 1000
        for poly in me.polygons:
            if int((poly.center.x + f.w / 2) / period) % 2:
                poly.material_index = 1


def cushion(f, p, rng):
    """Plump scatter cushion, leaning `lean` degrees back (top towards local +y). Stripe / check in `color2`."""
    w, d, h = f.w, f.d, f.h
    n = 22
    v, faces, fm = [], [], []
    lean = math.radians(p.get("lean", 14))
    pat = p.get("pattern", "plain")
    for side in (-1, 1):
        for i in range(n + 1):
            for j in range(n + 1):
                a, b = 2 * i / n - 1, 2 * j / n - 1
                t = (max(0.0, (1 - a**4) * (1 - b**4))) ** 0.5
                pinch = 1 - 0.07 * (1 - b * b) * (abs(a) ** 3)
                x, y, z = a * w / 2 * pinch, side * d / 2 * t, (b * (1 - 0.07 * (1 - a * a) * abs(b) ** 3) + 1) * h / 2
                v.append((x, y * math.cos(lean) + z * math.sin(lean), z * math.cos(lean) - y * math.sin(lean)))
        o = 0 if side < 0 else (n + 1) ** 2
        for i in range(n):
            for j in range(n):
                q = (
                    o + i * (n + 1) + j,
                    o + (i + 1) * (n + 1) + j,
                    o + (i + 1) * (n + 1) + j + 1,
                    o + i * (n + 1) + j + 1,
                )
                faces.append(q if side < 0 else tuple(reversed(q)))
                s = {"stripe": i // 2, "check": i // 4 + j // 4, "band": j // 3}.get(pat, 0)
                fm.append(s % 2)
    m1, m2 = mat(p["color"], 0.95, "boucle"), mat(p.get("color2") or p["color"], 0.95, "boucle")
    mesh_object(f, v, faces, m1, smooth=True, mats=[m2], face_mat=fm)


def mattress(f, p, rng):
    """Seat pad with piping and shallow tufting seams."""
    m = mat(p["color"], 0.95, "boucle")
    n = max(1, round(f.w / 0.65))
    for k in range(n):
        x0 = -f.w / 2 + f.w * k / n
        f.pillow(x0 + 0.002, x0 + f.w / n - 0.002, -f.d / 2, f.d / 2, 0, f.h, m, 0.028, (0, 0, 0, 0, 0.012, 0))


def throw(f, p, rng):
    """Blanket over a seat edge: lies on top (z = h) along local y and hangs down over the front (-y) edge by `drop`."""
    drop, n, m = p.get("drop", 300) / 1000, 46, 30
    r = 0.06
    length = f.d + drop
    v, faces, fm = [], [], []
    for i in range(n + 1):
        s = length * i / n
        for j in range(m + 1):
            u = j / m - 0.5
            wave = 0.010 * math.sin(u * 21 + 1.3) + 0.006 * math.sin(u * 43 + s * 5)
            if s < f.d:
                y, z = f.d / 2 - s, 0.012 + abs(wave) * 0.6 - r * max(0.0, 1 - (f.d - s) / r) ** 2 * 0.4
            else:
                y, z = -f.d / 2 - 0.02 - wave, -(s - f.d) - r * 0.4
            v.append((u * f.w * (1 + 0.04 * math.sin(s * 7)), y, z))
    for i in range(n):
        for j in range(m):
            q = (i * (m + 1) + j, (i + 1) * (m + 1) + j, (i + 1) * (m + 1) + j + 1, i * (m + 1) + j + 1)
            faces.append(q)
            fm.append((i // 3) % 2)
    mesh_object(f, v, faces, mat(p["color"], 0.95, "boucle"), smooth=True,
                mats=[mat(p.get("color2", p["color"]), 0.95, "boucle")], face_mat=fm)  # fmt: skip


def rug(f, p, rng):
    ob = f.box(0, 0, 0, f.w, f.d, max(f.h, 0.012), tiled("rug_stripes", 600, 600, 0.96, "object", 0.1), bevel=0.004)
    ob["kind"] = "rug"


def tufted(f, pts_uv, faces, pile, rng, material):
    """Deep-pile surface: the (x, y, u, v, edge) points get a random height; edge 0..1 lowers the rim."""
    v = [(x, y, 0.006 + pile * e * (0.35 + 0.65 * rng.random())) for x, y, _, _, e in pts_uv]
    ob = mesh_object(f, v, faces, material, smooth=True)
    uv = ob.data.uv_layers.new(name="UVMap")
    for loop in ob.data.loops:
        uv.data[loop.index].uv = pts_uv[loop.vertex_index][2:4]
    ob["kind"] = "rug"


def shag_rug(f, p, rng):
    """Multicoloured deep-pile runner (texture rug_shag_multi: one rug, stretched to w x d; long side = d)."""
    nx, ny = round(f.w / 0.011), round(f.d / 0.011)
    pts = []
    for i in range(nx + 1):
        for j in range(ny + 1):
            u, w = i / nx, j / ny
            edge = min(1.0, min(i, nx - i, j, ny - j) / 3)
            jit = 0.006 if edge else 0.014
            pts.append(((u - 0.5) * f.w + rng.uniform(-jit, jit), (w - 0.5) * f.d + rng.uniform(-jit, jit), u, w, edge))
    q = ny + 1
    faces = [(i * q + j, (i + 1) * q + j, (i + 1) * q + j + 1, i * q + j + 1) for i in range(nx) for j in range(ny)]
    m = bpy.data.materials.get("prop_shag_multi")
    if m is None:
        m = bpy.data.materials.new("prop_shag_multi")
        m.use_nodes = True
        nt = m.node_tree
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Roughness"].default_value = 1.0
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(fu_root() / TEX / "rug_shag_multi.jpg"), check_existing=True)
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    tufted(f, pts, faces, max(f.h, 0.03), rng, m)


def rug_round(f, p, rng):
    """Round plain rug with a short tufted pile."""
    n = max(24, round(f.w / 0.014))  # square grid bent onto the disc: even tufts, no pinch in the centre
    pts = []
    for j in range(n + 1):
        for i in range(n + 1):
            a, b = 2 * i / n - 1, 2 * j / n - 1
            if abs(a) >= abs(b):
                r, t = a, (math.pi / 4) * (b / a if a else 0.0)
            else:
                r, t = b, math.pi / 2 - (math.pi / 4) * (a / b)
            edge = min(1.0, (1 - abs(r)) * n / 4)
            pts.append((r * math.cos(t) * f.w / 2, r * math.sin(t) * f.d / 2, 0.5, 0.5, edge))
    faces = [(o, o + 1, o + n + 2, o + n + 1) for o in (j * (n + 1) + i for j in range(n) for i in range(n))]
    tufted(f, pts, faces, max(f.h, 0.012), rng, mat(p["color"], 1.0, "boucle"))


def fu_root():
    return Path(__file__).resolve().parents[2]


# ------------------------------------------------------------------ wall finishes
def wall_panel(f, p, rng):
    """Thin layer on a wall face: a tiled `surface` or a plain `color`."""
    if p.get("surface"):
        tex, tw, th, rough, bump = SURFACES[p["surface"]]
        m = tiled(tex, tw, th, rough, "wall", bump)
    else:
        m = mat(p["color"], 0.88, "limewash")
    f.box(0, 0, 0, f.w, f.d, f.h, m)


def mountains(f, p, rng):
    """Painted hills along the bottom of a wall: a wavy-topped layer, h = the highest top."""
    n = 60
    ph = p.get("phase", 0.0)
    top = [
        (-f.w / 2 + f.w * k / n,
         f.h * (0.72 + 0.20 * math.sin(2.6 * f.w * k / n + ph) + 0.08 * math.sin(6.1 * f.w * k / n + 2 * ph)))
        for k in range(n + 1)
    ]  # fmt: skip
    extrude_xz(
        f, [(-f.w / 2, 0.0), (f.w / 2, 0.0), *reversed(top)], -f.d / 2, f.d / 2, mat(p["color"], 0.88, "limewash")
    )


def pinboard(f, p, rng):
    """Pebble-shaped cork board with a few cards."""
    out = [(x, z + f.h / 2) for x, z in pebble(f.w / 2, f.h / 2, wob=0.12, ph=0.9)]
    extrude_xz(f, out, -f.d / 2, f.d / 2, mat("#B98B5A", 0.95, "boucle"))
    for k, (u, z, c) in enumerate([(-0.24, 0.52, "#F2E3CB"), (-0.05, 0.30, "#5B7FA8"), (0.10, 0.58, "#D58E86"),
                                   (0.26, 0.36, "#E8C66A"), (-0.30, 0.28, "#C8553D")]):  # fmt: skip
        f.box(u * f.w, -f.d / 2 - 0.002, z * f.h, 0.10, 0.003, 0.13, mat(c, 0.9), extra_rot=(0, 0.12 * (-1) ** k, 0))


def mirror(f, p, rng):
    """Organic (pebble) mirror with a coloured rim."""
    for scale, y0, m in ((1.0, 0.0, mat(p["color"], 0.4)), (0.88, -0.004, mat("#DDE3E4", 0.03, metallic=1.0))):
        out = [(x * scale, z * scale + f.h / 2) for x, z in pebble(f.w / 2, f.h / 2, wob=0.07, ph=0.4)]
        extrude_xz(f, out, -f.d / 2 + y0, f.d / 2 + y0, m)


def framed(f, p, rng):
    """Framed print: frame in `color`, off-white mount, the artwork `art` (assets/art) inside."""
    fr = 0.022
    m = mat(p.get("color", "#6B4A30"), 0.45)
    for sx in (-1, 1):
        f.box(sx * (f.w / 2 - fr / 2), 0, 0, fr, f.d, f.h, m, bevel=0.002)
    for z in (0.0, f.h - fr):
        f.box(0, 0, z, f.w - 2 * fr, f.d, fr, m, bevel=0.002)
    f.box(0, f.d * 0.25, fr, f.w - 2 * fr, f.d * 0.4, f.h - 2 * fr, mat("#EFE8DA", 0.9))
    mount = min(f.w, f.h) * 0.11 + fr
    art = {"id": f"{p['id']}_print", "art": p["art"], "center": p["center"], "rotation_deg": p.get("rotation_deg", 0),
           "w": (f.w - 2 * mount) * 1000, "d": f.d * 0.6 * 1000, "h": (f.h - 2 * mount) * 1000,
           "z0": (f.z0 + mount) * 1000}  # fmt: skip
    if not wall_art.build_art_item(art, f.coll, textured=True):
        raise ValueError(f"{p['id']}: unknown artwork {p['art']}")


# ------------------------------------------------------------------ things on tables and shelves
def vase(f, p, rng):
    """Ceramic vase (h_vase) with loose blossoms filling the rest of the box."""
    hv = p.get("h_vase", 220) / 1000
    r = min(0.085, hv * 0.36)
    lathe(f, [(0.0, 0.0), (r * 0.7, 0.0), (r, hv * 0.35), (r * 0.85, hv * 0.65), (r * 0.42, hv * 0.88), (r * 0.5, hv),
              (r * 0.36, hv), (r * 0.3, hv * 0.8)], mat(p["color"], 0.35))  # fmt: skip
    stem, leafm = mat("#55663A", 0.7), mat("#667A45", 0.7)
    for k in range(p.get("stems", 13)):
        a = 2 * math.pi * (k * 0.382 + rng.random() * 0.1)
        rad = min(f.w, f.d) / 2 * math.sqrt((k + 0.6) / p.get("stems", 13)) * 0.88
        x, y = rad * math.cos(a), rad * math.sin(a)
        z = hv + (f.h - hv) * (0.95 - 0.45 * (rad / (min(f.w, f.d) / 2)) - 0.12 * rng.random())
        pts = [(0.25 * x * t + 0.75 * x * t * t, 0.25 * y * t + 0.75 * y * t * t, hv * 0.8 + (z - hv * 0.8) * t)
               for t in (i / 6 for i in range(7))]  # fmt: skip
        tube(f, pts, 0.0022, stem)
        c = mat(BLOOMS[k % len(BLOOMS)], 0.8)
        s = 0.038 + 0.020 * rng.random()
        for q in range(6):
            b = 2 * math.pi * q / 6 + k
            f.sphere(x + s * 0.62 * math.cos(b), y + s * 0.62 * math.sin(b), z - s * 0.2, s, s, s * 0.6, c, segments=10)
        f.sphere(x, y, z, s * 0.7, s * 0.7, s * 0.5, mat("#E3B04B", 0.8), segments=10)
        if k % 2:
            lx, ly, lz = pts[4]
            f.sphere(lx, ly, lz, 0.055, 0.018, 0.028, leafm, segments=10)


def branches(f, p, rng):
    """Tall vase with loose blossom branches (flowering quince / magnolia idea); the box = vase + branches."""
    hv = p.get("h_vase", 280) / 1000
    r = min(0.08, hv * 0.3)
    lathe(f, [(0, 0), (r * 0.75, 0), (r, hv * 0.4), (r * 0.9, hv * 0.75), (r * 0.5, hv * 0.93), (r * 0.55, hv), (r * 0.4, hv),
              (r * 0.35, hv * 0.8)], mat(p["color"], 0.35))  # fmt: skip
    wood, rad = mat("#5B4433", 0.8), min(f.w, f.d) / 2
    bloom = [mat(p.get("color2") or "#F1D9D2", 0.8), mat("#F6EBDD", 0.8)]
    for k in range(p.get("stems", 7)):
        a, tilt = k * 2.4, rad * rng.uniform(0.45, 0.95)
        top = f.h - hv * 0.7 - rng.uniform(0, 0.25) * (f.h - hv)
        pts = []
        for i in range(13):
            t = i / 12
            wob = 0.018 * math.sin(5 * t + k)
            pts.append((tilt * t**1.5 * math.cos(a) + wob, tilt * t**1.5 * math.sin(a) - wob, hv * 0.7 + top * t))
        tube(f, pts, 0.0035, wood)
        for i in range(4, 13):
            for _ in range(2):
                x, y, z = pts[i]
                b, o = rng.uniform(0, 6.3), rng.uniform(0.01, 0.045)
                s = rng.uniform(0.016, 0.032)
                f.sphere(
                    x + o * math.cos(b),
                    y + o * math.sin(b),
                    z + rng.uniform(-0.01, 0.02),
                    s,
                    s,
                    s * 0.8,
                    bloom[i % 2],
                    segments=8,
                )


def fig_tree(f, p, rng):
    """Fiddle-leaf fig: thin trunk, a few branches, big upright leaves; basket pot in `color`."""
    hp = min(0.34, f.h * 0.2)
    rp = min(f.w, f.d) * 0.24
    lathe(f, [(0, 0), (rp * 0.85, 0), (rp, hp * 0.5), (rp * 0.95, hp), (rp * 0.86, hp), (rp * 0.84, hp - 0.03), (0, hp - 0.03)],
          mat(p.get("color", "#7A4E35"), 0.85))  # fmt: skip
    wood = mat("#7A6248", 0.85)
    greens = [mat("#3F5E33", 0.45), mat("#4F7040", 0.45), mat("#5F8048", 0.45)]
    reach = min(f.w, f.d) / 2
    for s in range(4):
        a = s * 1.75 + rng.uniform(-0.3, 0.3)
        out = reach * (0.18 if s == 0 else 0.55)
        z1 = f.h * (0.93 if s == 0 else rng.uniform(0.66, 0.86))
        split = 0.0 if s == 0 else 0.42
        pts = []
        for i in range(15):
            t = i / 14
            k = max(0.0, (t - split) / (1 - split))
            pts.append(
                (
                    out * k**1.2 * math.cos(a) + 0.02 * math.sin(4 * t),
                    out * k**1.2 * math.sin(a),
                    hp - 0.04 + (z1 - hp) * t,
                )
            )
        tube(f, pts, 0.011 if s == 0 else 0.007, wood)
        for i in range(6 if s else 5, 15):
            for q in range(2):
                b = i * 2.4 + q * math.pi + s
                x, y, z = pts[i]
                big_leaf(
                    f, x, y, z, b, rng.uniform(0.35, 1.05), rng.uniform(0.17, 0.26), reach, greens[(i + q + s) % 3]
                )


def big_leaf(f, x, y, z, az, lift, ln, reach, material):
    """Fiddle-shaped leaf, slightly folded along the midrib, kept inside the tree's box."""
    ln = min(ln, max(0.08, reach - math.hypot(x, y)) / max(0.3, math.cos(lift)))
    v, faces = [], []
    for i in range(9):
        t = i / 8
        half = ln * 0.36 * (math.sin(math.pi * min(1, t * 0.95 + 0.05)) ** 0.7) * (0.72 + 0.42 * t)
        run, rise = ln * t * math.cos(lift), ln * t * math.sin(lift) - 0.35 * ln * t * t * 0.6
        for s in (-1, 0, 1):
            side = s * half
            v.append((x + run * math.cos(az) - side * math.sin(az), y + run * math.sin(az) + side * math.cos(az),
                      z + rise + abs(s) * half * 0.28))  # fmt: skip
    for i in range(8):
        for s in range(2):
            q = i * 3 + s
            faces.append((q, q + 3, q + 4, q + 1))
    mesh_object(f, v, faces, material, smooth=True)


def lanterns(f, p, rng):
    """Column of four ribbed paper lanterns hanging from the ceiling (box = the column; the cord runs 1 m up at most)."""
    paper = bpy.data.materials.get("prop_paper_lantern")
    if paper is None:
        paper = bpy.data.materials.new("prop_paper_lantern")
        paper.use_nodes = True
        b = next(n for n in paper.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Base Color"].default_value = (0.86, 0.52, 0.22, 1)
        b.inputs["Roughness"].default_value = 0.9
        b.inputs["Emission Color"].default_value = (1.0, 0.50, 0.16, 1)
        b.inputs["Emission Strength"].default_value = 0.28
    z = 0.0
    for share, rr in ((0.20, 1.0), (0.29, 0.97), (0.32, 0.74), (0.19, 0.84)):  # bottom to top
        h = f.h * share
        prof = []
        for i in range(49):
            t = i / 48
            bulge = 0.36 + 0.64 * math.sin(math.pi * t) ** 0.6
            prof.append((f.w / 2 * rr * bulge * (1 - 0.035 * (i % 3 == 0)), z + h * t))
        lathe(f, prof, paper, seg=40)
        z += h
    cord = p.get("drop", 100) / 1000  # mm from the top lantern to the ceiling
    f.cyl(0, 0, f.h, 0.006, 0.006, cord, mat("#3A2E28", 0.6), segments=8)
    li = bpy.data.lights.new(f"{p['id']}_light", "POINT")
    li.energy, li.color, li.shadow_soft_size = p.get("watt", 12.0), (1.0, 0.72, 0.42), 0.25
    ob = bpy.data.objects.new(f"{p['id']}_light", li)
    ob.location = (f.cx, f.cy, f.z0 + f.h * 0.5)
    ob.visible_shadow = False
    li.use_shadow = False
    f.coll.objects.link(ob)


def tube(f, pts, r, material, seg=8):
    v, faces = [], []
    for x, y, z in pts:
        v += [(x + r * math.cos(2 * math.pi * k / seg), y + r * math.sin(2 * math.pi * k / seg), z) for k in range(seg)]
    for i in range(len(pts) - 1):
        faces += [
            (i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for k in range(seg)
        ]
    mesh_object(f, v, faces, material, smooth=True)


def candles(f, p, rng):
    """Row of taper candles in low holders."""
    cols = p.get("colors") or ["#8C2F39", "#E6A09A", "#D98A2B"]
    n = len(cols)
    for k, c in enumerate(cols):
        x = (k - (n - 1) / 2) * (f.w / n)
        hh = f.h * (0.82 + 0.18 * ((k * 2) % 3) / 2)
        lathe(
            f,
            [(0, 0), (0.034, 0), (0.034, 0.010), (0.014, 0.016), (0.014, 0.045), (0.0, 0.045)],
            mat("#B08D57", 0.3, metallic=0.9),
            x,
        )
        f.cyl(x, 0, 0.03, 0.022, 0.022, hh - 0.04, mat(c, 0.5), segments=16)
        f.sphere(x, 0, hh - 0.012, 0.010, 0.010, 0.026, mat("#FFD9A0", 0.4), segments=8)


def bowl(f, p, rng):
    r, h = f.w / 2, f.h * 0.7
    lathe(
        f,
        [(0, 0), (r * 0.45, 0), (r * 0.85, h * 0.5), (r, h), (r * 0.94, h), (r * 0.78, h * 0.5), (0, h * 0.18)],
        mat(p["color"], 0.35),
    )
    for k in range(5 if p.get("fruit") else 0):
        a = 2 * math.pi * k / 4
        rr = 0.0 if k == 4 else r * 0.42
        f.sphere(
            rr * math.cos(a),
            rr * math.sin(a),
            h * (0.5 if k < 4 else 0.95),
            0.075,
            0.075,
            0.07,
            mat(["#D98A2B", "#C8553D", "#E3B04B"][k % 3], 0.5),
        )


def books_flat(f, p, rng):
    z = 0.0
    while z < f.h - 0.012:
        t = min(0.020 + 0.018 * rng.random(), f.h - z)
        f.box(0, 0, z, f.w * rng.uniform(0.86, 1), f.d * rng.uniform(0.86, 1), t - 0.001, mat(rng.choice(BOOKS), 0.7),
              bevel=0.002, extra_rot=(0, 0, rng.uniform(-0.14, 0.14)))  # fmt: skip
        z += t


def book_row(f, x0, x1, y, z, h, d, rng, mats=BOOKS):
    x = x0
    while x < x1 - 0.014:
        t = min(rng.uniform(0.016, 0.042), x1 - x)
        hh = h * rng.uniform(0.74, 1.0)
        f.box(x + t / 2, y, z, t - 0.0015, d * rng.uniform(0.8, 1), hh, mat(rng.choice(mats), 0.72), bevel=0.002)
        x += t


def mushroom_lamp(f, p, rng):
    """Small table lamp: domed cap on a stem, lit from under the cap."""
    r, h = f.w / 2, f.h
    c = mat(p["color"], 0.28)
    lathe(f, [(0, 0), (r * 0.55, 0), (r * 0.5, h * 0.05), (r * 0.17, h * 0.14), (r * 0.15, h * 0.62)], c, seg=72)
    lathe(
        f,
        [(r * 0.15, h * 0.58), (r * 0.96, h * 0.60)]
        + [(r * math.cos(t * math.pi / 32), h * (0.63 + 0.37 * math.sin(t * math.pi / 32))) for t in range(17)],
        c,
        seg=72,
    )
    ca, sa = math.cos(f.a), math.sin(f.a)
    li = bpy.data.lights.new(f"{p['id']}_light", "POINT")
    li.energy, li.color, li.shadow_soft_size = p.get("watt", 3.0), (1.0, 0.78, 0.52), 0.05
    ob = bpy.data.objects.new(f"{p['id']}_light", li)
    ob.location = (f.cx + r * 0.6 * sa, f.cy - r * 0.6 * ca, f.z0 + h * 0.50)
    f.coll.objects.link(ob)


def trailing_plant(f, p, rng):
    """Pot on a shelf with strands hanging over the front."""
    r = min(f.w, f.d) * 0.30
    hp = min(0.15, f.h * 0.5)
    top = f.h - 0.06
    lathe(
        f,
        [(0, top - hp), (r * 0.8, top - hp), (r, top), (r * 0.9, top), (r * 0.85, top - 0.02), (0, top - 0.02)],
        mat(p.get("color", "#B8694A"), 0.6),
    )
    g = [mat("#4F6B3A", 0.7), mat("#6B8550", 0.7)]
    for k in range(11):
        a = -math.pi * (k + 0.5) / 11
        x1, y1 = r * 1.25 * math.cos(a) * 1.3, max(-f.d / 2, r * 1.3 * math.sin(a) - 0.03)
        ln = top * rng.uniform(0.45, 1.0)
        for i in range(int(ln / 0.034)):
            f.sphere(
                x1 + rng.uniform(-0.015, 0.015),
                y1 + rng.uniform(-0.012, 0.012),
                top - i * 0.034,
                0.042,
                0.016,
                0.040,
                g[(i + k) % 2],
                segments=8,
            )
    for k in range(16):
        a = k * 2.4
        f.sphere(
            r * 0.8 * math.cos(a),
            r * 0.8 * math.sin(a),
            top + 0.02 * rng.random(),
            0.07,
            0.045,
            0.04,
            g[k % 2],
            segments=8,
        )


# ------------------------------------------------------------------ furniture pieces that only exist in a trial
def kidney_table(f, p, rng):
    m = mat(p["color"], 0.42)
    out = []
    for k in range(72):
        t = 2 * math.pi * k / 72
        y = math.sin(t) * f.d / 2
        if math.sin(t) < 0:
            y *= 1 - 0.45 * math.exp(-((math.cos(t) / 0.45) ** 2))
        out.append((math.cos(t) * f.w / 2, y))
    extrude_xy(f, out, f.h - 0.035, f.h, m)
    for x, y in ((-0.33, 0.02), (0.33, 0.02), (0.0, 0.24)):
        f.cyl(x * f.w, y * f.d, 0, 0.11, 0.11, f.h - 0.035, m, segments=28)


def stool(f, p, rng):
    """Round kids' stool: dowel legs (color2) under a thick seat."""
    f.cyl(0, 0, f.h - 0.045, f.w, f.d, 0.045, mat(p["color"], 0.5), segments=36)
    leg = mat(p.get("color2", "#C9A06A"), 0.55)
    for sx in (-1, 1):
        for sy in (-1, 1):
            f.cyl(sx * f.w * 0.30, sy * f.d * 0.30, 0, 0.032, 0.032, f.h - 0.045, leg, segments=14)


def blocks(f, p, rng):
    """A few wooden toy blocks and an arch, loosely on the surface."""
    cols = ["#C8553D", "#E3B04B", "#5B7FA8", "#737E4B", "#D58E86"]
    for k in range(p.get("n", 7)):
        s = rng.uniform(0.04, 0.065)
        f.box(rng.uniform(-0.45, 0.45) * f.w, rng.uniform(-0.45, 0.45) * f.d, 0, s, s, s * rng.choice([1, 1, 1.6]), mat(cols[k % 5], 0.6),
              bevel=0.004, extra_rot=(0, 0, rng.uniform(0, 1.5)))  # fmt: skip


def slat_bench(f, p, rng):
    """Bench of bent slats: the seat slats run on down both ends to the floor."""
    m = mat(p["color"], 0.4)
    n = max(4, round(f.d / 0.062))
    for k in range(n):
        y = -f.d / 2 + f.d * (k + 0.5) / n
        f.box(0, y, f.h - 0.03, f.w, f.d / n * 0.62, 0.03, m, bevel=0.008)
        for s in (-1, 1):
            f.box(s * (f.w / 2 - 0.015), y, 0, 0.03, f.d / n * 0.62, f.h - 0.01, m, bevel=0.008)


def toilet_bowl(f, p, rng):
    """Wall-hung bowl (wall = local +y): egg-shaped body narrowing downwards, closed seat, coloured flush plate."""
    w, d = f.w, f.d
    c = mat(p["color"], 0.16)

    def ring(scale, z, back):
        out = []
        for k in range(48):
            t = 2 * math.pi * k / 48
            y = -math.cos(t) * d / 2 * scale
            x = math.sin(t) * w / 2 * scale
            if y > 0:  # squarer towards the wall
                x = (
                    math.copysign(w / 2 * scale * abs(math.sin(t)) ** 0.45, math.sin(t))
                    if abs(math.sin(t)) > 1e-6
                    else 0.0
                )
            out.append((x, min(d / 2, y + back), z))
        return out

    rings = [ring(0.42, 0.07, 0.16), ring(0.62, 0.10, 0.11), ring(0.80, 0.20, 0.06), ring(0.94, 0.32, 0.015), ring(0.97, 0.385, 0.0),
             ring(1.0, 0.39, 0.0), ring(1.0, 0.415, 0.0), ring(0.95, 0.43, 0.0)]  # fmt: skip
    v = [q for r in rings for q in r]
    n = 48
    faces = [
        (i * n + k, (i + 1) * n + k, (i + 1) * n + (k + 1) % n, i * n + (k + 1) % n)
        for i in range(len(rings) - 1)
        for k in range(n)
    ]
    faces += [tuple(range(n)), tuple(reversed(range((len(rings) - 1) * n, len(rings) * n)))]
    mesh_object(f, v, faces, c, smooth=True)
    f.box(0, d / 2 - 0.016, 0.95, 0.25, 0.012, 0.17, mat(p.get("color2", "#B87B4B"), 0.3, metallic=0.9), bevel=0.003)


def library(f, p, rng):
    """Built-in shelf wall: closed cupboards below, open shelves above filled with books, ceramics and framed prints."""
    w, d, h = f.w, f.d, f.h
    m = mat(p["color"], 0.5)
    inner = mat(p.get("color2", p["color"]), 0.6)
    base, t = 0.70, 0.028
    n = max(2, round(w / 0.80))
    bay = w / n
    f.box(0, 0.02, 0, w, d - 0.04, 0.07, inner)
    f.box(0, 0, 0.07, w, d, base - 0.07, m)
    f.box(0, d / 2 - 0.008, base + t, w - 2 * t, 0.016, h - base - 0.06 - t, inner)  # back panel
    f.box(0, 0, h - 0.06, w, d, 0.06, m)
    seam = mat("#23261A", 0.8)
    for k in range(2 * n + 1):
        f.box(-w / 2 + k * bay / 2, -d / 2 - 0.0008, 0.07, 0.004, 0.002, base - 0.07, seam)
    f.box(0, -0.004, base, w, d + 0.008, t, m)  # ledge; panels stand on it (overlapping flush faces render black)
    for k in range(n + 1):
        x = min(w / 2 - t / 2, max(-w / 2 + t / 2, -w / 2 + k * bay))
        f.box(x, 0, base + t, t, d - 0.01, h - base - 0.06 - t, m)
    rows = 4
    step = (h - 0.06 - base) / rows
    glaze = ["#E9DCC3", "#C8553D", "#D58E86", "#C8953D", "#5B7FA8", "#F2E8D5"]
    for k in range(n):
        x0 = -w / 2 + k * bay + t / 2 + 0.01
        x1 = x0 + bay - t - 0.02
        for r in range(rows):
            z = base + r * step + (t if r == 0 else 0)
            if r:
                f.box((x0 + x1) / 2, 0.01, z - t, bay - t, d - 0.03, t, m)
            free = step - t - 0.02
            style = (k * 3 + r * 2 + (k * r) % 2) % 5
            mid = x0 + (x1 - x0) * rng.uniform(0.5, 0.64)
            if style in (0, 3):  # a run of books + a vase
                book_row(f, x0, mid, 0.02, z, min(0.29, free), 0.20, rng)
                pot(f, (mid + x1) / 2, -0.01, z, 0.065, min(0.24, free), glaze[(k + r) % 6])
            elif style == 1:  # books all along
                book_row(f, x0, x1 - rng.uniform(0.02, 0.2), 0.02, z, min(0.30, free), 0.21, rng)
            elif style == 2:  # framed print + bowl
                art = [("#D98A2B", "#F2E3CB"), ("#5B7FA8", "#E9DCC3"), ("#C8553D", "#F2E3CB")][(k + r) % 3]
                f.box(x0 + 0.15, 0.07, z, 0.22, 0.016, min(0.28, free), mat("#7A4E2D", 0.5), extra_rot=(-0.10, 0, 0))
                f.box(
                    x0 + 0.15,
                    0.060,
                    z + 0.018,
                    0.185,
                    0.014,
                    min(0.28, free) - 0.036,
                    mat(art[1], 0.8),
                    extra_rot=(-0.10, 0, 0),
                )
                f.sphere(x0 + 0.15, 0.052, z + 0.08, 0.11, 0.012, 0.11, mat(art[0], 0.8))
                pot(f, x1 - 0.14, -0.01, z, 0.10, 0.09, glaze[(k + r + 3) % 6])
            else:  # lying books with a pebble, and a pot
                zz = z
                for _ in range(4):
                    th = rng.uniform(0.02, 0.036)
                    f.box(
                        x0 + 0.16,
                        0.0,
                        zz,
                        0.27 * rng.uniform(0.85, 1),
                        0.20,
                        th - 0.001,
                        mat(rng.choice(BOOKS), 0.7),
                        bevel=0.002,
                    )
                    zz += th
                f.sphere(x0 + 0.16, 0, zz, 0.09, 0.07, 0.06, mat("#EDE4D3", 0.5))
                pot(f, x1 - 0.12, 0.0, z, 0.075, min(0.20, free), glaze[(k * 2 + r) % 6])


def pot(f, x, y, z, r, h, color):
    lathe(f, [(0, z), (r * 0.6, z), (r, z + h * 0.45), (r * 0.8, z + h * 0.75), (r * 0.45, z + h * 0.92), (r * 0.5, z + h), (r * 0.36, z + h),
              (r * 0.3, z + h * 0.8)], mat(color, 0.4), x, y, seg=28)  # fmt: skip


BUILDERS = {
    fn.__name__: fn
    for fn in (curtain, cushion, mattress, throw, rug, wall_panel, mountains, pinboard, mirror, vase, candles, bowl, books_flat,
               mushroom_lamp, trailing_plant, kidney_table, stool, blocks, slat_bench, toilet_bowl, library, shag_rug, rug_round, framed, branches, fig_tree, lanterns)
}  # fmt: skip


def build_item(it: dict, coll) -> None:
    """A `styling` item of a design variant (geometry.json items[].prop)."""
    p = {**it, **it["prop"]}
    BUILDERS[p["kind"]](fu.StyledItemFrame(it, coll), p, random.Random(p["id"]))


def build_props(props: list[dict], coll) -> int:
    for p in props:
        BUILDERS[p["kind"]](fu.StyledItemFrame(p, coll), p, random.Random(p["id"]))
    return len(props)
