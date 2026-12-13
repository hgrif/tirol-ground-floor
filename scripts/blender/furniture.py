"""Enriched dimension-locked 3D furniture builders & optional GLB asset loader for Blender styled mode.

Shared primitives (``StyledItemFrame``, GLB loader, lamps, curtains) and domain dispatch facade delegating to:
- ``furniture_kitchen.py`` (runs, islands, through-wall counters, tall units, ovens, sinks, hobs)
- ``furniture_seating.py`` (sofas, armchairs incl. Luca/Evani/Mani/Plump/Fat Joe/Rose L, dining tables & Cubu chairs, benches)
- ``furniture_sanitary.py`` (toilets, hand basins, washbasins, WC wall cabinets, wall tiles, showers, bathtubs)
- ``furniture_storage.py`` (wardrobes, bookcases, shelving, sideboards, TVs, desks, bikes, beds, laundry, slats)
- ``furniture_people.py`` (MakeHuman CC0 scale figures + procedural fallback)

Every procedural piece and imported GLB asset is strictly constrained to the item's exact ``(w, d, h)`` dimensions
from ``geometry.json``. Runs inside Blender's bundled Python (bpy + mathutils + numpy + stdlib only).
"""

from __future__ import annotations

import hashlib
import math
import random
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _common  # noqa: E402
import bmesh  # noqa: E402
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from _common import MM, ROOT, SLAT_PITCH, SLAT_W, hex_to_linear  # noqa: E402, F401
from furniture_kitchen import (  # noqa: E402, F401
    WALL_CABINET_Z0,
    _add_built_in_ovens,
    _add_cabinet_seams,
    _add_kitchen_features,
    _add_oven_unit,
    _back_seams,
    _module_seams,
    _oven_columns,
    build_kitchen_item,
)
from furniture_people import (  # noqa: E402, F401
    _PERSON_MATS,
    PEOPLE_GLB,
    _build_person_procedural,
    _person_glb,
    _person_mat,
    build_person,
)
from furniture_sanitary import (  # noqa: E402, F401
    _wc_material,
    _wc_round_mirror,
    build_sanitary_item,
)
from furniture_seating import (  # noqa: E402, F401
    CUBU_COLOUR,
    CUBU_SIZE,
    EVANI_COLOUR,
    FAT_JOE_COLOUR,
    LUCA_COLOUR,
    MANI_COLOUR,
    MANI_FUR_BASE,
    MANI_FUR_TONES,
    MANI_PILE,
    MANI_SEED,
    MANI_TUFT_DENSITY,
    ORGANIC_TABLE_COLOUR,
    ORGANIC_TABLE_TOP,
    PLUMP_COLOUR,
    ROSE_GOLD_COLOUR,
    ROSE_VELVET_COLOUR,
    _desk_chair_styled,
    _dining_chair_sculpted,
    _dining_chair_styled,
    _fillet,
    _lean_front,
    _sofa_l_styled,
    _style_leather,
    _tube,
    build_cubu,
    build_evani,
    build_fat_joe,
    build_fat_joe_chaises,
    build_luca,
    build_mani,
    build_organic_table,
    build_plump,
    build_rose_l,
    build_seating_item,
    canvas_material,
    chair_frame,
    chenille_material,
    chrome_material,
    cubu_at,
    dining_chair_slots,
    has_own_chairs,
    lacquer_material,
    leather_material,
    mani_materials,
    mark_own_chairs,
    table_chair_slots,
    velvet_material,
)
from furniture_storage import build_storage_item  # noqa: E402
from mathutils import Euler, Matrix, Vector  # noqa: E402


# --------------------------------------------------------------------------- shared mesh primitives & item frame
def _box_mesh(name: str, bevel: float = 0.0, size=(1.0, 1.0, 1.0)) -> bpy.types.Mesh:
    """Box mesh of the real ``size`` (m), so ``bevel`` is a true radius in metres (rounded cushions stay round)."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    if bevel > 0.0:
        r = min(bevel, 0.45 * min(size))
        segs = 4 if r >= 0.02 else 2
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=r, segments=segs, affect="EDGES", clamp_overlap=True)
    bm.to_mesh(me)
    bm.free()
    for poly in me.polygons:
        poly.use_smooth = bevel >= 0.02
    return me


def _pillow_mesh(name: str, half, radius: float, puff, n: int = 10) -> bpy.types.Mesh:
    """Upholstered 'pillow' block: rounded box with face bulges spanning exactly ``half + puff``."""
    hx, hy, hz = half
    r = max(0.002, min(radius, 0.95 * min(half)))
    inner = (hx - r, hy - r, hz - r)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=n - 1, use_grid_fill=True)
    for v in bm.verts:
        t = [math.sin(max(-1.0, min(1.0, c)) * math.pi / 2) for c in v.co]
        p = [t[0] * hx, t[1] * hy, t[2] * hz]
        q = [max(-i, min(i, c)) for c, i in zip(p, inner, strict=True)]
        dv = Vector((p[0] - q[0], p[1] - q[1], p[2] - q[2]))
        if dv.length > 1e-9:
            dv = dv.normalized() * r
        pos = Vector(q) + dv
        hs = (hx, hy, hz)
        u = [max(-1.0, min(1.0, pos[k] / hs[k])) for k in range(3)]
        disp = Vector((0.0, 0.0, 0.0))
        for k in range(3):
            amt = puff[2 * k] if u[k] >= 0 else puff[2 * k + 1]
            if amt <= 0:
                continue
            wgt = abs(u[k]) ** 8
            for j in range(3):
                if j != k:
                    wgt *= max(0.0, 1.0 - u[j] * u[j])
            disp[k] += math.copysign(amt * wgt, u[k])
        v.co = pos + disp
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for poly in me.polygons:
        poly.use_smooth = True
    return me


class StyledItemFrame:
    """Local frame of a placed item: origin = footprint centre, width along local x, depth along local y,
    FRONT at local -y, rotated ``rotation_deg`` counter-clockwise. All helper inputs are in metres."""

    def __init__(self, it: dict, coll: bpy.types.Collection):
        self.it, self.coll = it, coll
        self.cx, self.cy = it["center"][0] * MM, it["center"][1] * MM
        self.a = math.radians(it.get("rotation_deg", 0.0))
        self.w, self.d, self.h = it["w"] * MM, it["d"] * MM, it["h"] * MM
        self.z0 = it.get("z0", 0.0) * MM
        self.n = 0

    def _place(
        self,
        name: str,
        me: bpy.types.Mesh,
        lx: float,
        ly: float,
        z0: float,
        sx: float,
        sy: float,
        sz: float,
        mat,
        extra_rot=(0.0, 0.0, 0.0),
    ):
        ca, sa = math.cos(self.a), math.sin(self.a)
        loc = (self.cx + lx * ca - ly * sa, self.cy + lx * sa + ly * ca, self.z0 + z0 + sz / 2)
        ob = bpy.data.objects.new(name, me)
        ob.location = loc
        ob.rotation_euler = Euler((extra_rot[0], extra_rot[1], self.a + extra_rot[2]))
        ob.scale = (max(sx, 0.002), max(sy, 0.002), max(sz, 0.002))
        self.coll.objects.link(ob)
        if mat is not None:
            me.materials.append(mat)
        ob["item_id"] = self.it["id"]
        ob["item_type"] = self.it.get("type", "")
        ob["category"] = self.it.get("category", "")
        return ob

    def box(self, lx, ly, z0, w, d, h, mat, bevel: float = 0.0, extra_rot=(0.0, 0.0, 0.0)) -> bpy.types.Object:
        self.n += 1
        size = (max(w, 0.002), max(d, 0.002), max(h, 0.002))
        me = _box_mesh(f"{self.it['id']}_{self.n:02d}", bevel=bevel, size=size)
        ob = self._place(f"{self.it['id']}_{self.n:02d}", me, lx, ly, z0, w, d, h, mat, extra_rot=extra_rot)
        ob.scale = (1.0, 1.0, 1.0)
        return ob

    def pillow(self, x0, x1, y0, y1, z0, z1, mat, radius: float, puff=(0.0,) * 6, n: int = 10) -> bpy.types.Object:
        """Upholstered block filling the local cell ``[x0, x1] x [y0, y1] x [z0, z1]`` (bulges included)."""
        self.n += 1
        name = f"{self.it['id']}_{self.n:02d}"
        half = ((x1 - x0 - puff[0] - puff[1]) / 2, (y1 - y0 - puff[2] - puff[3]) / 2, (z1 - z0 - puff[4] - puff[5]) / 2)
        half = tuple(max(0.003, c) for c in half)
        me = _pillow_mesh(name, half, radius, puff, n=n)
        cx = (x0 + puff[1] + x1 - puff[0]) / 2
        cy = (y0 + puff[3] + y1 - puff[2]) / 2
        hz = 2 * half[2]
        ob = self._place(name, me, cx, cy, z0 + puff[5], 1.0, 1.0, hz, mat)
        ob.scale = (1.0, 1.0, 1.0)
        return ob

    def cyl(self, lx, ly, z0, w, d, h, mat, segments: int = 28) -> bpy.types.Object:
        self.n += 1
        name = f"{self.it['id']}_{self.n:02d}"
        me = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=0.5, radius2=0.5, depth=1.0)
        bm.to_mesh(me)
        bm.free()
        return self._place(name, me, lx, ly, z0, w, d, h, mat)

    def sphere(self, lx, ly, z0, w, d, h, mat, segments: int = 18) -> bpy.types.Object:
        self.n += 1
        name = f"{self.it['id']}_{self.n:02d}"
        me = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=12, radius=0.5)
        bm.to_mesh(me)
        bm.free()
        return self._place(name, me, lx, ly, z0, w, d, h, mat)


# --------------------------------------------------------------------------- optional GLB asset loader
_GLB_CACHE: dict[tuple[str, str], tuple[bpy.types.Mesh, tuple[float, float, float]]] = {}
_ACTIVE_STYLE: dict = {}


def _binding(style: dict, key: str) -> dict | None:
    b = (style.get("furniture_assets") or {}).get(key)
    if not isinstance(b, dict) or not b.get("glb"):
        return None
    p = Path(b["glb"])
    p = p if p.is_absolute() else ROOT / p
    if not p.exists():
        print(f"[furniture] WARNING GLB asset missing for {key}: {p}; using procedural")
        return None
    return {**b, "_path": str(p)}


def _item_binding(style: dict, it: dict) -> dict | None:
    asset = it.get("asset")
    if asset:
        p = ROOT / "assets/furniture" / f"{asset}.glb"
        if p.exists():
            return {"glb": str(p), "fit_mode": "fit_aspect", "_path": str(p)}
        print(f"[furniture] WARNING item {it.get('id')}: asset {p} missing (run scripts/fetch_assets.py)")
    return _binding(style, it.get("type", ""))


def _load_glb_mesh(path: str, front_axis: str) -> tuple[bpy.types.Mesh, tuple[float, float, float]]:
    """Import a .glb once: join its meshes, turn its front to local -y, origin at bottom-centre. Cached."""
    key = (path, front_axis)
    if key in _GLB_CACHE:
        return _GLB_CACHE[key]
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    imported = [o for o in bpy.data.objects if o not in before]
    imported_names = [o.name for o in imported]
    meshes = [o for o in imported if o.type == "MESH"]
    if not meshes:
        for o in imported:
            bpy.data.objects.remove(o, do_unlink=True)
        raise RuntimeError(f"no meshes in {path}")
    scene_coll = bpy.context.scene.collection
    for o in meshes:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
        if o.name not in scene_coll.objects:
            scene_coll.objects.link(o)
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    rot = {"-y": 0.0, "+y": math.pi, "+x": -math.pi / 2, "-x": math.pi / 2}.get(front_axis, 0.0)
    me = ob.data
    if rot:
        me.transform(Matrix.Rotation(rot, 4, "Z"))
    n_verts = len(me.vertices)
    coords = np.empty(n_verts * 3, dtype=np.float32)
    me.vertices.foreach_get("co", coords)
    pts = coords.reshape((n_verts, 3))
    mins = pts.min(axis=0)
    maxs = pts.max(axis=0)
    cx, cy, z0 = float((mins[0] + maxs[0]) * 0.5), float((mins[1] + maxs[1]) * 0.5), float(mins[2])
    me.transform(Matrix.Translation((-cx, -cy, -z0)))
    me.update()
    dims = (
        max(float(maxs[0] - mins[0]), 1e-4),
        max(float(maxs[1] - mins[1]), 1e-4),
        max(float(maxs[2] - mins[2]), 1e-4),
    )
    for mat in me.materials:
        if mat is not None and hasattr(mat, "cycles") and hasattr(mat.cycles, "emission_sampling"):
            mat.cycles.emission_sampling = "NONE"
    me.name = f"glb_{Path(path).stem}"
    me.use_fake_user = True
    for nm in imported_names:
        if nm in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[nm], do_unlink=True)
    _GLB_CACHE[key] = (me, dims)
    return me, dims


def place_glb(
    binding: dict,
    coll: bpy.types.Collection,
    name: str,
    center_xy: tuple[float, float],
    z0: float,
    yaw: float,
    box: tuple[float, float, float],
    tags: dict | None = None,
) -> bpy.types.Object:
    """Place one copy of a bound .glb (metres, world frame) scaled into ``box`` (w, d, h) per its fit_mode."""
    me, (bw, bd, bh) = _load_glb_mesh(binding["_path"], binding.get("front_axis", "-y"))
    tw, td, th = box
    sx, sy, sz = tw / bw, td / bd, th / bh
    mode = binding.get("fit_mode", "exact_bbox")
    clamp = binding.get("clamp_top_mm")
    if mode == "fit_aspect":
        scale = (min(sx, sy, sz),) * 3
    elif mode == "fit_footprint":
        scale = (min(sx, sy),) * 3
    elif mode == "fit_height":
        scale = (sz,) * 3
    else:
        ratio = max(sx, sy, sz) / max(min(sx, sy, sz), 1e-4)
        if ratio > 1.15:
            print(f"[furniture] NOTE {name} GLB aspect stretch {ratio:.2f}x (consider fit_mode='fit_aspect')")
        scale = (sx, sy, sz)
    if clamp is not None and z0 + bh * scale[2] > clamp * MM:
        me = me.copy()
        me.use_fake_user = False
        top = (clamp * MM - z0) / scale[2]
        n_verts = len(me.vertices)
        coords = np.empty(n_verts * 3, dtype=np.float32)
        me.vertices.foreach_get("co", coords)
        coords[2::3] = np.minimum(coords[2::3], top)
        me.vertices.foreach_set("co", coords)
        me.update()
    ob = bpy.data.objects.new(name, me)
    ob.location = (center_xy[0], center_xy[1], z0)
    ob.rotation_euler = Euler((0.0, 0.0, yaw + math.radians(binding.get("yaw_deg", 0.0))))
    ob.scale = scale
    coll.objects.link(ob)
    for k, v in (tags or {}).items():
        ob[k] = v
    return ob


def try_import_glb(it: dict, coll: bpy.types.Collection, style: dict) -> bool:
    """If ``style['furniture_assets']`` binds this item's type to a local .glb, place it inside the item's exact mm box."""
    binding = _item_binding(style, it)
    if binding is None:
        return False
    f = StyledItemFrame(it, coll)
    n = 1
    if binding.get("repeat") == "auto" and f.w > 1.4 * f.d:
        n = max(2, round(f.w / f.d))
    tags = {"item_id": it["id"], "item_type": it.get("type", ""), "category": it.get("category", "")}
    ca, sa = math.cos(f.a), math.sin(f.a)
    for k in range(n):
        lx = -f.w / 2 + f.w * (k + 0.5) / n
        place_glb(
            binding,
            coll,
            f"{it['id']}_glb{k}",
            (f.cx + lx * ca, f.cy + lx * sa),
            f.z0,
            f.a,
            (f.w / n, f.d, f.h),
            tags,
        )
    return True


def _glb_pillow(f: StyledItemFrame, lx: float, ly: float, z0: float, yaw_deg: float = 0.0) -> bool:
    """Throw pillow (style ``sofa_pillows`` asset) on a sofa seat, if bound."""
    binding = _binding(_ACTIVE_STYLE, "sofa_pillows")
    if binding is None:
        return False
    ca, sa = math.cos(f.a), math.sin(f.a)
    place_glb(
        {**binding, "fit_mode": "fit_aspect"},
        f.coll,
        f"{f.it['id']}_pillow{f.n:02d}",
        (f.cx + lx * ca - ly * sa, f.cy + lx * sa + ly * ca),
        f.z0 + z0,
        f.a + math.radians(yaw_deg),
        (0.62, 0.40, 0.42),
        {"item_id": f.it["id"], "item_type": "sofa_pillows", "category": "living"},
    )
    f.n += 1
    return True


# --------------------------------------------------------------------------- lamps & curtains (also catalog-inspected)
FLOOR_LAMP_COLOUR = "#601B1D"
FLOOR_LAMP_DOME = 0.40  # dome height / shade diameter
FLOOR_LAMP_BULB = (0.005, 0.045, 0.085)  # m: gap under the dome top, lamp-holder height, bulb height
WALL_LIGHT_LIGHT_OUT = 0.0  # m in front of item centre
CURTAIN_COLOUR = "#E6DCCB"  # oatmeal linen
CURTAIN_PLEAT = 0.09  # m: width of one fold of a curtain stacked open
CURTAIN_RAIL_H = 0.025


def floor_lamp_light_z_mm(h_mm: float) -> float:
    """Height of the warm practical light of a floor_lamp: 10 mm under the bulb, inside the dome shade."""
    return h_mm - sum(FLOOR_LAMP_BULB) * 1000.0 - 10.0


def lamp_lacquer_material(hex_color: str | None = None) -> bpy.types.Material:
    """Glossy lacquered metal / wood (the floor lamp's oxblood finish)."""
    from materials import build_pbr_material

    hex_color = hex_color or FLOOR_LAMP_COLOUR
    key = f"lacquer_{hex_color.lstrip('#').lower()}"
    return bpy.data.materials.get(key) or build_pbr_material(key, {"color": hex_color, "roughness": 0.2})


def build_floor_lamp(f: StyledItemFrame, lacquer, bulb) -> None:
    """Owner's floor lamp: oxblood gloss lacquer dome shade + twisted bobbin stem + disc base."""
    w, h = f.w, f.h
    R = w / 2
    dome_h = FLOOR_LAMP_DOME * w
    z_shade = h - dome_h
    rb, tb = 0.31 * w, 0.028
    _common.lathe(f, [(0.0, 0.0), (rb, 0.0), (rb, tb - 0.008), (rb - 0.008, tb), (0.0, tb)], lacquer,
                  segments=48, weld=True)  # fmt: skip
    r_out = 0.06 * w
    r_core = 0.62 * r_out
    pitch = 2.2 * r_out
    z0s, z1s = tb, z_shade - 0.035
    ramp = 0.6 * pitch

    def stem_r(th: float, z: float) -> float:
        s = (z - z0s) / pitch - th / (2 * math.pi)
        u = 2 * (s - math.floor(s)) - 1
        bead = math.sqrt(max(0.0, 1 - u * u))
        fade = min(1.0, (z - z0s) / ramp, (z1s - z) / ramp)
        return r_core + (r_out - r_core) * bead * max(0.0, fade)

    n = max(8, int((z1s - z0s) / pitch * 20))
    _common.lathe(
        f,
        [(stem_r, z0s + (z1s - z0s) * i / n) for i in range(n + 1)],
        lacquer,
        segments=24,
        cap_bottom=True,
        cap_top=True,
        weld=True,
    )
    f.cyl(0, 0, z1s, 0.026, 0.026, z_shade - z1s, lacquer, segments=16)
    t, lip, na = 0.003, 0.012, 16
    outer = [(R, z_shade), (R, z_shade + lip)]
    outer += [
        (R * math.cos(a), z_shade + lip + (dome_h - lip) * math.sin(a))
        for a in (math.pi / 2 * i / na for i in range(1, na + 1))
    ]
    inner = [
        ((R - t) * math.cos(a), z_shade + lip + (dome_h - lip - t) * math.sin(a))
        for a in (math.pi / 2 * i / na for i in range(na, 0, -1))
    ]
    inner += [(R - t, z_shade + lip), (R - t, z_shade), (R, z_shade)]
    _common.lathe(f, outer + inner, lacquer, segments=48, weld=True)
    gap, holder_h, bulb_h = FLOOR_LAMP_BULB
    f.cyl(0, 0, h - gap - holder_h, 0.04, 0.04, holder_h, lacquer, segments=16)
    f.sphere(0, 0, h - gap - holder_h - bulb_h, 0.075, 0.075, bulb_h, bulb)


def wall_light_shape(item_id: str) -> tuple[float, float, float, float]:
    """Stable per-item pebble irregularity (a1, phi1, a2, phi2) from the item id: no two lights the same."""
    hb = hashlib.md5(item_id.encode()).digest()
    return (0.08 + 0.07 * hb[0] / 255, 2 * math.pi * hb[1] / 255, 0.04 + 0.05 * hb[2] / 255, math.pi * hb[3] / 255)


def opal_glass_material(strength: float = 1.6) -> bpy.types.Material:
    """Lit opal (milk) glass: warm-white emissive, matte-satin, emission_sampling off."""
    key = f"opal_glass_lit_{strength:g}"
    m = bpy.data.materials.get(key)
    if m:
        return m
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.92, 0.86, 0.78, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.22
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (1.0, 0.86, 0.68, 1.0)
        bsdf.inputs["Emission Strength"].default_value = strength
    if hasattr(m, "cycles") and hasattr(m.cycles, "emission_sampling"):
        m.cycles.emission_sampling = "NONE"
    m.diffuse_color = (1.0, 0.93, 0.82, 1.0)
    return m


def build_wall_light(f: StyledItemFrame, glass) -> None:
    """Pebble sconce: irregular rounded blob of opal glass, flat back on the wall (+y), domed front (-y)."""
    a1, p1, a2, p2 = wall_light_shape(str(f.it.get("id", "")))
    w, d, h = f.w, f.d, f.h
    me = bpy.data.meshes.new(f"{f.it['id']}_pebble")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=24, radius=1.0)
    for v in bm.verts:
        x, y, z = v.co
        px, pz, depth = x, y, z
        th = math.atan2(pz, px)
        r = 1 + a1 * math.cos(th - p1) + a2 * math.cos(2 * (th - p2))
        out = -depth if depth < 0 else -0.12 * depth
        v.co = (px * r, out, pz * r)
    bm.to_mesh(me)
    bm.free()
    xs = [v.co.x for v in me.vertices]
    zs = [v.co.z for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    sx, sz = w / (max(xs) - min(xs)), h / (max(zs) - min(zs))
    sy = d / (max(ys) - min(ys))
    cx, cz, y1 = (max(xs) + min(xs)) / 2, (max(zs) + min(zs)) / 2, max(ys)
    for v in me.vertices:
        v.co = ((v.co.x - cx) * sx, d / 2 + (v.co.y - y1) * sy, (v.co.z - cz) * sz + h / 2)
    for poly in me.polygons:
        poly.use_smooth = True
    ob = f._place(f"{f.it['id']}_pebble", me, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, glass)
    ob.location.z = f.z0
    ob.scale = (1.0, 1.0, 1.0)
    ob.visible_shadow = False


def linen_material(hex_color: str | None = None) -> bpy.types.Material:
    """Matte woven linen that glows a little when back-lit (Principled mixed with a translucent BSDF)."""
    hex_color = hex_color or CURTAIN_COLOUR
    key = f"linen_{hex_color.lstrip('#').lower()}"
    m = bpy.data.materials.get(key)
    if m:
        return m
    rgb = hex_to_linear(hex_color)
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    m.diffuse_color = (*rgb, 1.0)
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    out = nt.nodes.get("Material Output")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.92
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.4
    weave = nt.nodes.new("ShaderNodeTexWave")
    weave.inputs["Scale"].default_value = 180.0
    weave.wave_type = "BANDS"
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    nt.links.new(weave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    tr.inputs["Color"].default_value = (*[min(1.0, c * 1.1) for c in rgb], 1.0)
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs["Fac"].default_value = 0.3
    nt.links.new(bsdf.outputs["BSDF"], mix.inputs[1])
    nt.links.new(tr.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return m


def build_curtain(f: StyledItemFrame, fabric, rail_mat) -> None:
    """Curtain stacked open on a ceiling rail: rail along local +y and pleated fabric sheet down to the hem."""
    w, d, h = f.w, f.d, f.h
    rail_y = d / 2 - 0.02
    f.box(0, rail_y, h - CURTAIN_RAIL_H, w, 0.025, CURTAIN_RAIL_H, rail_mat, bevel=0.003)
    n_pleat = max(3, round(w / CURTAIN_PLEAT))
    amp = (d - 0.045) / 2
    yc = rail_y - 0.0125 - amp
    cols, rows = n_pleat * 10, 8
    top = h - CURTAIN_RAIL_H
    name = f"{f.it['id']}_fabric"
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    grid = []
    for r in range(rows + 1):
        z = top * r / rows
        a = amp * (1.0 - 0.25 * z / top)
        row = []
        for c in range(cols + 1):
            u = c / cols
            x = -w / 2 + w * u
            y = yc + a * math.sin(2 * math.pi * n_pleat * u)
            row.append(bm.verts.new((x, y, z)))
        grid.append(row)
    for r in range(rows):
        for c in range(cols):
            bm.faces.new((grid[r][c], grid[r][c + 1], grid[r + 1][c + 1], grid[r + 1][c]))
    bm.to_mesh(me)
    bm.free()
    for poly in me.polygons:
        poly.use_smooth = True
    ob = f._place(name, me, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, fabric)
    ob.location.z = f.z0
    ob.scale = (1.0, 1.0, 1.0)


# --------------------------------------------------------------------------- top-level styled item dispatch
def build_styled_item(it: dict, coll: bpy.types.Collection, mats: dict[str, bpy.types.Material], style: dict) -> None:
    """Build an enriched procedural (or GLB-backed) furniture item in Blender styled mode."""
    global _ACTIVE_STYLE
    _ACTIVE_STYLE = style
    if str(it.get("type", "")).startswith("person_"):
        build_person(it, coll)
        return
    if try_import_glb(it, coll, style):
        if it.get("type") == "tv_unit":  # the bound cabinet carries no TV: add the screen on top
            f = StyledItemFrame(it, coll)
            tv_w = min(1.45, f.w * 0.8)
            f.box(0, f.d / 2 - 0.10, f.h + 0.05, tv_w, 0.035, 0.82, mats["screen_dark"])
            f.box(0, f.d / 2 - 0.10, f.h, 0.30, 0.14, 0.05, mats["metal_hardware"])
        return

    f = StyledItemFrame(it, coll)
    t = it.get("type", "")
    w, d, h = f.w, f.d, f.h
    tag = it.get("style_tag")
    accent_mat = mats.get(tag) if tag and tag in mats else None
    if it.get("color"):
        from materials import build_pbr_material

        soft = t.startswith(("sofa", "rug")) or t == "ottoman"
        spec = {"color": it["color"], "roughness": 0.94 if soft else 0.6, "pattern": "boucle" if soft else "solid"}
        key = f"item_color_{it['color'].lstrip('#').lower()}_{spec['pattern']}"
        accent_mat = bpy.data.materials.get(key) or build_pbr_material(key, spec)

    if build_kitchen_item(f, it, mats, accent_mat):
        return
    if build_seating_item(f, it, mats, accent_mat, style, glb_pillow=_glb_pillow):
        return
    if build_sanitary_item(f, it, mats, accent_mat):
        return
    if build_storage_item(f, it, mats, accent_mat):
        return

    # Decor, textiles, lamps, plants, and art
    if t in ("rug", "rug_round"):
        textured = (style.get("materials", {}).get("rug") or {}).get("pattern") == "image_tile"
        mat_r = mats["rug"] if textured else (accent_mat or mats["rug"])
        if t == "rug_round" or (abs(w - d) < 0.05 and "round" in it.get("name", "").lower()):
            ob = f.cyl(0, 0, 0.0, w, d, max(h, 0.012), mat_r, segments=64)
            ob.data.transform(Matrix.Diagonal((*ob.scale, 1.0)))
            ob.scale = (1.0, 1.0, 1.0)
        else:
            f.box(0, 0, 0.0, w, d, max(h, 0.012), mat_r, bevel=0.01)

    elif t == "pendant_light":
        shade_mat = accent_mat or mats["metal_hardware"]
        if w > d * 1.4:
            for sx in (-w * 0.28, w * 0.28):
                f.cyl(sx, 0, h * 0.35, 0.014, 0.014, 0.65, mats["metal_hardware"], segments=10)
                f.cyl(sx, 0, 0.04, 0.28, 0.28, 0.18, shade_mat, segments=28)
                f.sphere(sx, 0, 0.0, 0.12, 0.12, 0.10, mats["bulb_glow"])
        else:
            f.cyl(0, 0, h * 0.4, 0.014, 0.014, 0.65, mats["metal_hardware"], segments=10)
            f.cyl(0, 0, 0.06, w * 0.92, d * 0.92, h * 0.55, shade_mat, segments=32)
            f.sphere(0, 0, 0.0, w * 0.32, d * 0.32, 0.12, mats["bulb_glow"])

    elif t == "curtain":
        build_curtain(f, linen_material(it.get("color")), mats["metal_hardware"])

    elif t == "styling":
        import decor_props

        decor_props.build_item(it, coll)

    elif t == "wall_light":
        build_wall_light(f, opal_glass_material())

    elif t == "floor_lamp":
        build_floor_lamp(f, lamp_lacquer_material(it.get("color")), mats["bulb_glow"])

    elif t in ("plant", "plant_floor"):
        pot_h = min(0.42, h * 0.30)
        pot_d = min(w, d) * 0.72
        f.cyl(0, 0, 0.0, pot_d, pot_d, pot_h, mats["walls"], segments=24)
        f.cyl(0, 0, pot_h - 0.03, pot_d * 0.92, pot_d * 0.92, 0.04, mats["soil"], segments=20)
        f.cyl(0, 0, pot_h, 0.045, 0.045, h * 0.42, mats["dining_wood"], segments=10)
        crown_z = pot_h + h * 0.30
        crown_r = min(w, d) * 0.48
        offsets = [
            (0.0, 0.0, 0.22, 1.0),
            (crown_r * 0.45, crown_r * 0.2, 0.08, 0.75),
            (-crown_r * 0.42, crown_r * 0.3, 0.12, 0.78),
            (crown_r * 0.2, -crown_r * 0.42, 0.04, 0.72),
            (-crown_r * 0.3, -crown_r * 0.35, 0.16, 0.70),
        ]
        for ox, oy, oz, sc in offsets:
            f.sphere(ox, oy, crown_z + oz, crown_r * 1.2 * sc, crown_r * 1.2 * sc, h * 0.30 * sc, mats["foliage"])

    elif t == "plant_hanging":
        pot = min(w, d) * 0.6
        f.box(0, d / 4, h + 0.15, 0.025, d / 2, 0.025, mats["metal_hardware"], bevel=0.005)
        f.box(0, d / 2 - 0.01, h + 0.05, 0.06, 0.02, 0.16, mats["metal_hardware"], bevel=0.004)
        f.cyl(0, 0, h, 0.012, 0.012, 0.15, mats["metal_hardware"], segments=8)
        f.cyl(0, 0, h - 0.20, pot, pot, 0.20, mats["walls"], segments=24)
        leaf, rim = random.Random(it["id"]), h - 0.02
        for k in range(46):
            a, rr = k * 2.4, pot * 0.62 * math.sqrt((k + 0.5) / 46)
            f.sphere(rr * math.cos(a), rr * math.sin(a), rim - 0.05 * rr / pot + 0.05 * leaf.random(), 0.085, 0.06, 0.05,
                     mats["foliage"], segments=10)  # fmt: skip
        for k in range(9):
            a = 2 * math.pi * k / 9 + leaf.uniform(-0.2, 0.2)
            x, y = pot * 0.58 * math.cos(a), pot * 0.58 * math.sin(a)
            for n in range(int(rim * leaf.uniform(0.35, 0.95) / 0.026)):
                side = 0.022 * (-1) ** n
                f.sphere(x - side * math.sin(a) + leaf.uniform(-0.008, 0.008), y + side * math.cos(a) + leaf.uniform(-0.008, 0.008),
                         rim - 0.026 * (n + 1), 0.044, 0.044, 0.026, mats["foliage"], segments=8)  # fmt: skip

    elif t == "wall_art":
        from wall_art import build_art_item

        if build_art_item(it, coll, textured=True):
            return
        f.box(0, 0, 0.0, w, d, h, mats["dining_wood"], bevel=0.005)
        f.box(0, -d * 0.35, 0.04, w - 0.08, d * 0.4, h - 0.08, accent_mat or mats["art"])

    else:
        mat_fb = accent_mat or mats["storage_fronts"]
        f.box(0, 0, 0.0, w, d, h, mat_fb, bevel=0.006)
