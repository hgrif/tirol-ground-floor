"""Enriched dimension-locked 3D furniture builders & optional GLB asset loader for Blender styled mode.

Every procedural piece and every imported GLB asset is strictly constrained to the item's exact `(w, d, h)`
dimensions from `geometry.json` (derived from `model/variants/<name>.json` + `src/tirol/design/library.py`).
Runs inside Blender's bundled Python (bpy + mathutils + stdlib only).
"""

from __future__ import annotations

import importlib.util
import itertools
import math
import random
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector


def _load_seating():
    """tirol/design/seating.py (stdlib only) by path: Blender's Python has no tirol / shapely."""
    path = Path(__file__).resolve().parents[2] / "src/tirol/design/seating.py"
    spec = importlib.util.spec_from_file_location("tirol_seating", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.dining_chair_slots, mod.has_own_chairs


# shared with the Pascal export and the neutral build_model.py path
dining_chair_slots, has_own_chairs = _load_seating()

MM = 0.001
SLAT_W, SLAT_PITCH = 30, 130  # slat_screen fins (mm): owner 2026-12-04 "open it up"
ROOT = Path(__file__).resolve().parents[2]


def _box_mesh(name: str, bevel: float = 0.0, size=(1.0, 1.0, 1.0)) -> bpy.types.Mesh:
    """Box mesh of the real `size` (m), so `bevel` is a true radius in metres (rounded cushions stay round)."""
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
    """Upholstered 'pillow' block: a rounded box (true edge radius `radius`, m) with half extents `half` whose faces
    bulge outward. `puff` = outward bulge (m) at the centre of the (+x, -x, +y, -y, +z, -z) faces; the bulged
    pillow spans exactly half + puff. Built as a cube-sphere grid (n x n quads per face, clustered towards the
    edges so the rounding stays smooth)."""
    hx, hy, hz = half
    r = max(0.002, min(radius, 0.95 * min(half)))
    inner = (hx - r, hy - r, hz - r)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=n - 1, use_grid_fill=True)
    for v in bm.verts:
        t = [math.sin(max(-1.0, min(1.0, c)) * math.pi / 2) for c in v.co]  # cluster grid lines near the edges
        p = [t[0] * hx, t[1] * hy, t[2] * hz]
        q = [max(-i, min(i, c)) for c, i in zip(p, inner, strict=True)]
        dv = Vector((p[0] - q[0], p[1] - q[1], p[2] - q[2]))
        if dv.length > 1e-9:
            dv = dv.normalized() * r
        pos = Vector(q) + dv
        hs = (hx, hy, hz)
        u = [max(-1.0, min(1.0, pos[k] / hs[k])) for k in range(3)]
        disp = Vector((0.0, 0.0, 0.0))
        for k in range(3):  # bulge of face k: strongest at the face centre, zero on its rounded rim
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
    FRONT at local -y, rotated `rotation_deg` counter-clockwise. All helper inputs are in metres."""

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
        """Upholstered block filling the local cell [x0, x1] x [y0, y1] x [z0, z1] (bulges included, so it never
        leaves the cell). `puff` = bulge per face (+x, -x, +y, -y, +z, -z), m."""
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
    """The item's own `asset` (assets/furniture/<asset>.glb, fitted by aspect) if it names one, else the style's
    binding for its type."""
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
    imported_names = [o.name for o in imported]  # objects get freed by join(): keep names, not references
    meshes = [o for o in imported if o.type == "MESH"]
    if not meshes:
        for o in imported:
            bpy.data.objects.remove(o, do_unlink=True)
        raise RuntimeError(f"no meshes in {path}")
    scene_coll = bpy.context.scene.collection
    for o in meshes:  # bake parent transforms, then detach from helper empties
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
    # Prevent high-poly emissive GLB parts (e.g. pendant lamp globes) from flooding the Cycles light tree;
    # they remain visibly glowing while room lighting is provided cleanly by Practical_* point lights.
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
    """Place one copy of a bound .glb (metres, world frame) scaled into `box` (w, d, h) per its fit_mode."""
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
        # e.g. a pendant cord through the ceiling: squash everything above the ceiling onto it (own mesh copy)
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
    """If `style['furniture_assets']` binds this item's type to a local .glb, place it inside the item's exact mm box.

    `repeat: "auto"` turns a long item (w > 1.4 d, e.g. a twin pendant over an island) into round(w/d) copies.
    """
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
    """Throw pillow (style `sofa_pillows` asset) on a sofa seat, if bound."""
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


# --------------------------------------------------------------------------- enriched procedural builders
def _add_kitchen_features(f: StyledItemFrame, mats: dict, y_top: float, ly_center: float = 0.0) -> None:
    """Place sink + Quooker tap and induction hob at exact local offsets from `feature_offsets`."""
    for feat in f.it.get("feature_offsets", []):
        role = feat.get("role")
        lx = -f.w / 2 + float(feat.get("offset", 0.0)) * MM
        ly_center_feat = ly_center - float(feat.get("depth", 0.0)) * MM  # front of the item is -y
        if role == "sink":
            # Brushed RVS sink rim + recessed dark basin + brushed RVS Quooker gooseneck tap
            f.box(lx, ly_center_feat, y_top - 0.008, 0.54, 0.40, 0.016, mats["rvs_fittings"])
            f.box(lx, ly_center_feat, y_top - 0.002, 0.48, 0.34, 0.012, mats["hob_glass"])
            # Tap stem + curved spout on back edge of sink
            ty = ly_center_feat + 0.22
            tap = mats.get("kitchen_tap", mats["rvs_fittings"])
            f.cyl(lx, ty, y_top, 0.032, 0.032, 0.28, tap, segments=16)
            f.box(lx, ty - 0.075, y_top + 0.265, 0.026, 0.16, 0.026, tap)
            f.cyl(lx, ty - 0.14, y_top + 0.21, 0.024, 0.024, 0.07, tap, segments=16)
        elif role == "hob":
            # Flush black glass induction hob (760 x 520 mm)
            hw = min(0.76, f.w * 0.45)
            hd = min(0.50, f.d * 0.65)
            f.box(lx, ly_center_feat, y_top, hw, hd, 0.008, mats["hob_glass"], bevel=0.02)
            for dx in (-hw * 0.24, hw * 0.24):
                for dy in (-hd * 0.22, hd * 0.22):
                    f.cyl(
                        lx + dx,
                        ly_center_feat + dy,
                        y_top + 0.007,
                        0.15,
                        0.15,
                        0.003,
                        mats["metal_hardware"],
                        segments=20,
                    )


def _module_seams(it: dict) -> list[float] | None:
    """Door seams (m from the item's local left edge) between the cabinet modules that ``tirol.design.kitchen``
    laid out for this item (geometry.json ``kitchen.modules``). ``None`` for items without a kitchen layout."""
    mods = (it.get("kitchen") or {}).get("modules")
    if not mods:
        return None
    return [float(m["x0"]) * MM for m in mods[1:]]


WALL_CABINET_Z0 = 1.45  # m: underside of the wall units (library wall_cabinets z0 = 1450), top of the backsplash


def _add_cabinet_seams(
    f: StyledItemFrame,
    ly_face: float,
    z0: float,
    h: float,
    mats: dict,
    w_span: float | None = None,
) -> None:
    seams = _module_seams(f.it)
    if seams is not None:
        x_left = -f.w / 2
    else:  # no kitchen layout (e.g. a wardrobe-like box): equal ~600 mm doors over the span
        span = w_span or f.w
        n = max(1, round(span / 0.60))
        seams, x_left = [span * k / n for k in range(1, n)], -span / 2
    for s in seams:
        f.box(x_left + s, ly_face, z0, 0.005, 0.008, h, mats["metal_hardware"])


def _add_oven_unit(f: StyledItemFrame, lx: float, z0: float, ov_h: float, mats: dict) -> None:
    """Built-in 60 cm oven (ov_h ~ 0.595) or 45 cm compact combi (ov_h ~ 0.455) flush in a 600 mm column."""
    ov_w = min(0.586, f.w - 0.014)
    y_front = -f.d / 2
    trim_mat = mats.get("rvs_fittings", mats["metal_hardware"])
    # Dark brushed-metal outer bezel + glossy dark-glass fascia
    f.box(lx, y_front - 0.005, z0, ov_w, 0.012, ov_h, mats["metal_hardware"], bevel=0.003)
    f.box(lx, y_front - 0.009, z0 + 0.006, ov_w - 0.012, 0.010, ov_h - 0.012, mats["hob_glass"], bevel=0.003)
    # Horizontal stainless trim separating top control panel (~90 mm) from the oven door
    ctrl_z = z0 + ov_h - 0.092
    f.box(lx, y_front - 0.014, ctrl_z, ov_w - 0.008, 0.004, 0.005, trim_mat)
    # Subtle central control display readout
    f.box(lx, y_front - 0.0145, ctrl_z + 0.036, 0.11, 0.003, 0.022, mats["metal_hardware"])
    # Brushed-steel bar handle + two standoffs at the top of the door
    hz = ctrl_z - 0.044
    bar_w = ov_w - 0.08
    f.box(lx, y_front - 0.036, hz, bar_w, 0.012, 0.014, trim_mat, bevel=0.003)
    for sx in (-1, 1):
        f.box(lx + sx * (bar_w / 2 - 0.035), y_front - 0.022, hz + 0.002, 0.012, 0.020, 0.010, trim_mat)


def _back_seams(it: dict, b: dict, bw: float) -> list[float]:
    """Seams (m from the stretch's ``end``: the back row faces the other way) of a back row, from ``kitchen.back``."""
    for kb in (it.get("kitchen") or {}).get("back", []):
        if abs(float(kb["start"]) - float(b["start"])) < 1 and abs(float(kb["end"]) - float(b["end"])) < 1:
            return [float(m["x0"]) * MM for m in kb["modules"][1:]]
    n = max(1, round(bw / 0.60))
    return [bw * k / n for k in range(1, n)]


def _oven_columns(it: dict) -> list[tuple[float, set[str]]]:
    """(centre m from the local left edge, oven roles) per cabinet module that holds an oven."""
    cols: list[tuple[float, set[str]]] = []
    for m in (it.get("kitchen") or {}).get("modules", []):
        roles = {r for r in m["roles"] if r in ("oven", "oven_compact")}
        if roles:
            cols.append(((float(m["x0"]) + float(m["w"]) / 2) * MM, roles))
    return cols


def _add_built_in_ovens(f: StyledItemFrame, mats: dict, plinth: float, under_counter: float | None = None) -> None:
    """Place built-in oven and/or stacked compact combi-microwave per column, with horizontal niche seams.

    ``under_counter`` = worktop underside (m): base-unit ovens (island/run) sit just under it, side by side."""
    cols = _oven_columns(f.it)
    for off, roles in cols:
        lx = -f.w / 2 + off
        has_main = "oven" in roles
        has_compact = "oven_compact" in roles
        units: list[tuple[float, float]] = []
        if under_counter is not None:
            ov_h = 0.595 if has_main else 0.455
            units = [(max(plinth + 0.02, under_counter - 0.02 - ov_h), ov_h)]
        elif has_main and has_compact:
            oven_h, compact_h, gap = 0.595, 0.455, 0.008
            z_base = min(0.76, max(plinth + 0.30, f.h - (oven_h + gap + compact_h) - 0.16))
            units = [(z_base, oven_h), (z_base + oven_h + gap, compact_h)]
        elif has_main:
            oven_h = 0.595
            z_base = min(0.88, max(plinth + 0.30, f.h - oven_h - 0.18))
            units = [(z_base, oven_h)]
        elif has_compact:
            compact_h = 0.455
            z_base = min(0.95, max(plinth + 0.30, f.h - compact_h - 0.18))
            units = [(z_base, compact_h)]
        for z0, ov_h in units:
            _add_oven_unit(f, lx, z0, ov_h, mats)
        if units and under_counter is None:
            col_w = min(0.60, f.w)
            z_lo = units[0][0]
            z_hi = units[-1][0] + units[-1][1]
            f.box(lx, -f.d / 2 - 0.001, z_lo - 0.004, col_w, 0.008, 0.005, mats["metal_hardware"])
            if z_hi < f.h - 0.04:
                f.box(lx, -f.d / 2 - 0.001, z_hi + 0.002, col_w, 0.008, 0.005, mats["metal_hardware"])


def _dining_chair_styled(f: StyledItemFrame, lx: float, ly: float, yaw_deg: float, mat_seat, mat_leg) -> None:
    """Dining chair at the table's local (lx, ly), facing local -y rotated by yaw_deg: always the owner's Mondo
    'Cubu' (2026-12-08), leather in the style's `dining_chairs` colour. `mat_seat` / `mat_leg` are ignored (kept for
    the call sites; the Cubu is one leather and nickel, no accent chairs)."""
    del mat_seat, mat_leg
    cubu_at(f, lx, ly, yaw_deg, _style_leather(), chrome_material())


def _style_leather() -> bpy.types.Material:
    """Cubu leather in the active style's `dining_chairs` colour (default the Cubu's cognac)."""
    spec = (_ACTIVE_STYLE.get("materials") or {}).get("dining_chairs") or {}
    return leather_material(spec.get("color"))


def _dining_chair_sculpted(f: StyledItemFrame, lx: float, ly: float, yaw_deg: float, mat_seat, mat_leg) -> None:
    """The generic sculpted dining chair used before the Cubu (unused; kept for reference / other chair types)."""
    rad = math.radians(yaw_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def _pt(dx: float, dy: float):
        return lx + dx * ca - dy * sa, ly + dx * sa + dy * ca

    cw, cd = 0.44, 0.44
    # 4 tapered wooden/dark legs
    for sx in (-0.18, 0.18):
        for sy in (-0.18, 0.18):
            px, py = _pt(sx, sy)
            f.cyl(px, py, 0.0, 0.032, 0.032, 0.44, mat_leg, segments=12)
    # Seat cushion
    f.box(lx, ly, 0.43, cw, cd, 0.045, mat_seat, bevel=0.08, extra_rot=(0.0, 0.0, rad))
    # Backrest posts + curved-feel horizontal back panel
    bx, by = _pt(0.0, 0.19)
    f.box(bx, by, 0.47, cw, 0.045, 0.36, mat_seat, bevel=0.08, extra_rot=(0.0, 0.0, rad))


def _desk_chair_styled(f: StyledItemFrame, upholstery, metal) -> None:
    """Swivel desk chair facing local -y (the desk): 5-star base on castors, gas column, upholstered seat and
    backrest (local +y), slim armrests. Fits the item's footprint (base diameter = min(w, d))."""
    r = min(f.w, f.d) / 2 - 0.03
    for k in range(5):  # star base
        phi = math.radians(90 + 72 * k)
        f.box(0.5 * r * math.cos(phi), 0.5 * r * math.sin(phi), 0.055, r, 0.045, 0.03, metal, bevel=0.01,
              extra_rot=(0.0, 0.0, phi))  # fmt: skip
        f.sphere((r - 0.01) * math.cos(phi), (r - 0.01) * math.sin(phi), 0.0, 0.055, 0.055, 0.055, upholstery)
    f.cyl(0, 0, 0.08, 0.075, 0.075, 0.06, metal, segments=16)  # hub
    f.cyl(0, 0, 0.14, 0.05, 0.05, 0.27, metal, segments=16)  # gas column
    f.box(0, -0.01, 0.41, 0.36, 0.30, 0.02, metal)  # seat plate
    f.box(0, -0.02, 0.43, 0.50, 0.48, 0.075, upholstery, bevel=0.035)  # seat cushion
    f.box(0, 0.235, 0.40, 0.07, 0.025, 0.22, metal, bevel=0.005)  # backrest spine
    f.box(0, 0.25, 0.56, 0.46, 0.06, 0.48, upholstery, bevel=0.035, extra_rot=(-0.12, 0.0, 0.0))  # backrest
    for sgn in (-1, 1):  # armrests
        f.box(sgn * 0.255, 0.02, 0.43, 0.025, 0.025, 0.21, metal)
        f.box(sgn * 0.255, 0.0, 0.64, 0.06, 0.25, 0.03, upholstery, bevel=0.012)


def _sofa_l_styled(f: StyledItemFrame, leg: float, fab, mats: dict, chaise: bool = False) -> None:
    """One-piece L sofa: main run along local x (back at +y), return leg at local +x (back on the +x side), both
    `leg` deep; arms at the two free ends; the inner corner (front-left of the bbox) stays free floor."""
    w, d, h = f.w, f.d, f.h
    leg = min(leg, w, d)
    leg_h, seat_h = 0.11, 0.43
    back, arm = min(0.24, leg * 0.26), min(0.18, leg * 0.2)
    if chaise:  # low, relaxed; the main run is an open-ended chaise longue (no arm, one long lounge cushion)
        leg_h, seat_h, back = 0.12, 0.40, min(0.20, leg * 0.22)
    # legs under the L only
    for lx, ly in ((-w / 2 + 0.1, d / 2 - 0.1), (-w / 2 + 0.1, d / 2 - leg + 0.1), (w / 2 - 0.1, d / 2 - 0.1),
                   (w / 2 - 0.1, -d / 2 + 0.1), (w / 2 - leg + 0.1, -d / 2 + 0.1),
                   (w / 2 - leg + 0.1, d / 2 - leg + 0.1)):  # fmt: skip
        f.cyl(lx, ly, 0.0, 0.04, 0.04, leg_h, mats["dining_wood"], segments=12)
    # base frames: main run up to the corner block, return leg incl. the corner block
    f.box(-leg / 2, d / 2 - leg / 2, leg_h, w - leg, leg, 0.14, fab, bevel=0.03)
    f.box(w / 2 - leg / 2, 0.0, leg_h, leg, d, 0.14, fab, bevel=0.03)
    # seat cushions (seat zone = leg minus the back rest)
    z_c, h_c = leg_h + 0.14, seat_h - leg_h - 0.14
    sd = leg - back
    main_len = w - (0.0 if chaise else arm) - back  # from the arm (or open chaise end) to the return's back rest
    n_main = 1 if chaise else max(1, round(main_len / 0.75))
    for k in range(n_main):
        cx = -w / 2 + (0.0 if chaise else arm) + main_len * (k + 0.5) / n_main
        f.box(cx, d / 2 - back - sd / 2, z_c, main_len / n_main - 0.02, sd - 0.02, h_c, fab, bevel=0.05)
    ret_len = d - leg - arm  # from the inner corner line to the arm
    n_ret = max(1, round(ret_len / 0.75))
    for k in range(n_ret):
        cy = -d / 2 + arm + ret_len * (k + 0.5) / n_ret
        f.box(w / 2 - back - sd / 2, cy, z_c, sd - 0.02, ret_len / n_ret - 0.02, h_c, fab, bevel=0.05)
    # back rests along +y (main) and +x (return), arms at the free ends
    f.box(-back / 2, d / 2 - back / 2, leg_h, w - back, back, h - leg_h, fab, bevel=0.06)
    f.box(w / 2 - back / 2, 0.0, leg_h, back, d, h - leg_h, fab, bevel=0.06)
    if not chaise:
        f.box(-w / 2 + arm / 2, d / 2 - leg / 2, leg_h, arm, leg, 0.62 - leg_h, fab, bevel=0.05)
    f.box(w / 2 - leg / 2, -d / 2 + arm / 2, leg_h, leg, arm, 0.62 - leg_h, fab, bevel=0.05)
    # throw pillows in the corner and at the main run's end
    if not _glb_pillow(f, w / 2 - back - 0.30, d / 2 - back - 0.20, seat_h, yaw_deg=-45.0):
        f.box(w / 2 - back - 0.25, d / 2 - back - 0.25, seat_h, 0.42, 0.14, 0.36, mats["accent_primary"],
              bevel=0.06, extra_rot=(0.15, 0.0, -0.785))  # fmt: skip
    f.box(-w / 2 + arm + 0.25, d / 2 - back - 0.08, seat_h, 0.38, 0.14, 0.34, mats["accent_secondary"], bevel=0.06,
          extra_rot=(0.15, 0.0, 0.1))  # fmt: skip


FAT_JOE_COLOUR = "#8A5A1C"  # ochre / tobacco velvet (inspiration photo data/inspiratie/couch.jpg)


def velvet_material(hex_color: str | None = None) -> bpy.types.Material:
    """Shared velvet upholstery material for a finish colour (sRGB hex; default the Fat Joe's ochre/brown)."""
    from materials import build_pbr_material

    hex_color = hex_color or FAT_JOE_COLOUR
    key = f"velvet_{hex_color.lstrip('#').lower()}"
    return bpy.data.materials.get(key) or build_pbr_material(
        key, {"color": hex_color, "pattern": "velvet", "roughness": 0.78}
    )


def build_fat_joe(f: StyledItemFrame, leg: float, fab, plinth_mat, throws=None) -> None:
    """Loods 5 'Fat Joe' corner sofa (library sofa_fat_joe) in the sofa_l frame: main run along local x (back side
    +y) = backless chaise, return leg at local +x = backed run (back on the +x side) with one arm at its free (-y)
    end. Shared by the neutral and the styled build. As in the photo: no visible legs, a dark plinth recessed under
    a body made entirely of plump square 'bubble' tufts (~0.35 m) pressed together into deep creases; seat 0.42,
    back 0.67, rounded arm. Every piece stays inside the item's L footprint and height. `throws` = optional
    (mat_a, mat_b) for two scatter cushions in the corner."""
    w, d, h = f.w, f.d, f.h
    leg = min(leg, w, d)
    plinth, seat_h, back, arm = 0.025, 0.42, 0.27, 0.25
    arm_h = min(0.685, h)  # listed arm height 68.5 > overall height 67: capped at the item height
    x0, x1, y0, y1 = -w / 2, w / 2, -d / 2, d / 2
    xb, xs = x1 - leg, x1 - back  # inner edge of the backed run / front face of its back rest
    yc = y1 - leg  # inner edge of the chaise (and of the corner block)
    ins = 0.10  # plinth set back under the body (photo: the body seems to sit on the floor)
    f.box((x0 + x1) / 2, (yc + y1) / 2, 0.0, w - 2 * ins, leg - 2 * ins, plinth, plinth_mat)  # chaise + corner
    f.box((xb + x1) / 2, (y0 + yc) / 2 + ins, 0.0, leg - 2 * ins, yc - y0, plinth, plinth_mat)  # backed run

    def splits(a: float, b: float, size: float) -> list[tuple[float, float]]:
        n = max(1, round((b - a) / size))
        return [(a + (b - a) * k / n, a + (b - a) * (k + 1) / n) for k in range(n)]

    def tuft(cx0, cx1, cy0, cy1, z0, z1, r, puff, o):  # cell grown by o into its neighbours, kept inside the L
        ax0 = x0 if cy0 >= yc - 1e-6 else xb
        ay0 = y0 if cx0 >= xb - 1e-6 else yc
        f.pillow(max(ax0, cx0 - o), min(x1, cx1 + o), max(ay0, cy0 - o), min(y1, cy1 + o), z0, z1, fab, r, puff)

    cols_chaise, cols_run = splits(x0, xb, 0.35), splits(xb, xs, 0.37)
    rows_corner, rows_run = splits(yc, y1, 0.34), splits(y0 + arm, yc, 0.34)
    # neighbouring tufts overlap by ~2 x o, so only the top of each rounded edge shows: a pinched crease
    seat = {"z0": plinth, "z1": seat_h, "r": 0.07, "puff": (0.014, 0.014, 0.014, 0.014, 0.03, 0.0), "o": 0.027}
    for cx0, cx1 in cols_chaise:  # chaise seat
        for cy0, cy1 in rows_corner:
            tuft(cx0, cx1, cy0, cy1, **seat)
    for cx0, cx1 in cols_run:  # backed-run seat incl. the corner block
        for cy0, cy1 in rows_run + rows_corner:
            tuft(cx0, cx1, cy0, cy1, **seat)
    for cy0, cy1 in rows_run + rows_corner:  # back rest along +x, one tuft per seat row
        tuft(xs, x1, cy0, cy1, plinth, h, 0.095, (0.01, 0.03, 0.012, 0.012, 0.022, 0.0), 0.025)
    for cx0, cx1 in cols_run:  # back wrapping round the corner seat (photo), resting on the seat
        tuft(cx0, cx1, y1 - back, y1, seat_h - 0.10, h, 0.095, (0.012, 0.012, 0.01, 0.03, 0.022, 0.0), 0.025)
    for cx0, cx1 in [*cols_run, (xs, x1)]:  # rounded arm at the run's free end, one tuft per seat column + back
        tuft(cx0, cx1, y0, y0 + arm, plinth, arm_h, 0.10, (0.012, 0.012, 0.03, 0.01, 0.022, 0.0), 0.025)
    if throws:  # scatter cushions in the corner (photo: stripes / chevron in rust, cream, olive)
        f.box(xs - 0.20, y1 - back - 0.22, seat_h, 0.46, 0.15, 0.40, throws[0], bevel=0.06,
              extra_rot=(0.15, 0.0, -0.785))  # fmt: skip
        f.box(xs - 0.10, yc - 0.45, seat_h, 0.15, 0.44, 0.38, throws[1], bevel=0.06, extra_rot=(0.0, -0.15, 0.0))


def build_fat_joe_chaises(f, fab, plinth_mat, left: bool, right: bool) -> None:
    """Fat Joe tufts (as furniture.build_fat_joe: plump ~0.35 'bubble' tufts pressed into creases, seat 0.42, back
    0.67, recessed dark plinth) in the plain sofa_l frame: the backed run along local x (back at +y, l_leg deep),
    a backless chaise (l_leg wide, full depth, open to -y) at the -x end if `left` and at the +x end if `right`; an
    end without a chaise gets the rounded arm. Shared by the GLB, neutral and styled builds
    (library sofa_fat_joe_right / sofa_fat_joe_u)."""
    w, d, h = f.w, f.d, f.h
    leg = min(f.it.get("l_leg", 1000) / 1000, w, d)
    plinth, seat_h, back, arm, ins = 0.025, 0.42, 0.27, 0.25, 0.10
    arm_h = min(0.685, h)
    x0, x1, y0, y1 = -w / 2, w / 2, -d / 2, d / 2
    yr, ys = y1 - leg, y1 - back  # front edge of the backed run / front face of its back rest
    chaises = [(x0, x0 + leg)] * left + [(x1 - leg, x1)] * right
    f.box(0.0, (yr + y1) / 2, 0.0, w - 2 * ins, leg - 2 * ins, plinth, plinth_mat)  # backed run + corner blocks
    for a, b in chaises:
        f.box((a + b) / 2, (y0 + yr) / 2 + ins, 0.0, leg - 2 * ins, yr - y0, plinth, plinth_mat)  # set back ins

    def splits(a: float, b: float, size: float) -> list[tuple[float, float]]:
        n = max(1, round((b - a) / size))
        return [(a + (b - a) * k / n, a + (b - a) * (k + 1) / n) for k in range(n)]

    def tuft(cx0, cx1, cy0, cy1, z0, z1, r, puff, o):  # cell grown by o into its neighbours, kept inside the L / U
        if cy0 >= yr - 1e-6:
            ax0, ax1 = x0, x1
        else:
            ax0, ax1 = next((a, b) for a, b in chaises if cx0 >= a - 1e-6 and cx1 <= b + 1e-6)
        ay0 = y0 if any(cx0 >= a - 1e-6 and cx1 <= b + 1e-6 for a, b in chaises) else yr
        f.pillow(max(ax0, cx0 - o), min(ax1, cx1 + o), max(ay0, cy0 - o), min(y1, cy1 + o), z0, z1, fab, r, puff)

    sx0, sx1 = x0 + (0 if left else arm), x1 - (0 if right else arm)  # seat span of the run (arms excluded)
    run_cols, run_rows = splits(sx0, sx1, 0.37), splits(yr, ys, 0.34)
    seat = {"z0": plinth, "z1": seat_h, "r": 0.07, "puff": (0.014, 0.014, 0.014, 0.014, 0.03, 0.0), "o": 0.027}
    for cx0, cx1 in run_cols:  # run seat incl. the corner blocks
        for cy0, cy1 in run_rows:
            tuft(cx0, cx1, cy0, cy1, **seat)
    for a, b in chaises:  # chaise seats, from the corner block to the open front
        for cx0, cx1 in splits(a, b, 0.35):
            for cy0, cy1 in splits(y0, yr, 0.34):
                tuft(cx0, cx1, cy0, cy1, **seat)
    for cx0, cx1 in run_cols:  # back rest along +y, one tuft per seat column
        tuft(cx0, cx1, ys, y1, plinth, h, 0.095, (0.012, 0.012, 0.01, 0.03, 0.022, 0.0), 0.025)
    for (a, b), outer in zip(chaises, ([-1] * left + [1] * right), strict=True):  # back wrapping round each corner
        bx0, bx1 = (a, a + back) if outer < 0 else (b - back, b)
        puff = (0.03, 0.01, 0.012, 0.012, 0.022, 0.0) if outer < 0 else (0.01, 0.03, 0.012, 0.012, 0.022, 0.0)
        for cy0, cy1 in run_rows:
            tuft(bx0, bx1, cy0, cy1, seat_h - 0.10, h, 0.095, puff, 0.025)
    for side in ([] if left else [-1]) + ([] if right else [1]):  # rounded arm at an end without a chaise
        ax0, ax1 = (x0, x0 + arm) if side < 0 else (x1 - arm, x1)
        puff = (0.03, 0.01, 0.012, 0.012, 0.022, 0.0) if side < 0 else (0.01, 0.03, 0.012, 0.012, 0.022, 0.0)
        for cy0, cy1 in [*run_rows, (ys, y1)]:
            tuft(ax0, ax1, cy0, cy1, plinth, arm_h, 0.10, puff, 0.025)


ROSE_VELVET_COLOUR = "#AB746B"  # dusty-rose velvet: pixel median of the sofa in the owner's photo (see build_rose_l)
ROSE_GOLD_COLOUR = "#B89B6E"  # woven gold scatter cushions in the same photo (median of both cushions)


def build_rose_l(f: StyledItemFrame, fab, feet_mat, oak, gold=None) -> None:
    """Dusty-rose velvet L sofa from the owner's photo data/inspiratie/tirol-woonkamer/27_504121752061968349.jpg
    (library sofa_l_rose_velvet), in the sofa_l frame: main run along local x (back at +y), return leg at local +x
    (back on the +x side), both `l_leg` deep. Shared by the neutral, styled and GLB builds.

    As in the photo: modules on a velvet-wrapped base raised on tiny dark feet; thick square seat cushions; low
    separate rail blocks (~0.22 above the seat) as the backs, split per module; a backless ottoman at the main run's
    free (-x) end, full leg depth; an end rail across the return's free (-y) end; an oak tray board between the
    corner seat and the return's seats; big loose back pillows leaning on the rails (corner + return end); `gold`
    = optional material for two woven scatter cushions. Every piece stays inside the item's L and height."""
    w, d, h = f.w, f.d, f.h
    leg = min(f.it.get("l_leg", 1050) / 1000, w, d)
    x0, x1, y0, y1 = -w / 2, w / 2, -d / 2, d / 2
    feet, base_t, seat_t = 0.03, 0.15, 0.44  # top of the feet / of the velvet base / of the seat cushions
    rail_t = min(0.64, h - 0.20)  # rail top (pillows rise ~0.2 above it)
    rt, tray, gap = 0.24, 0.24, 0.008  # rail thickness, oak tray width, seam gap between modules
    xc, yc = x1 - leg, y1 - leg  # inner edges of the return / of the main run
    xr, yr = x1 - rt, y1 - rt  # front faces of the return's / main run's rails
    ott = min(1.0, max(0.6, (xc - x0) * 0.5))  # backless ottoman width at the main run's free end
    seat_puff = (0.008, 0.008, 0.008, 0.012, 0.022, 0.0)

    # tiny dark feet, set in from the corners of each leg
    ins = 0.07
    for fx, fy in ((x0 + ins, y1 - ins), (x0 + ins, yc + ins), (x1 - ins, y1 - ins), (x1 - ins, y0 + ins),
                   (xc + ins, y0 + ins), (xc + ins, yc + ins), (xc - ins, yc + ins)):  # fmt: skip
        f.cyl(fx, fy, 0.0, 0.05, 0.05, feet, feet_mat, segments=12)
    # velvet base (slightly recessed under the cushions): main run incl. the corner, return without the corner
    bi = 0.015
    f.pillow(x0 + bi, x1 - bi, yc + bi, y1 - bi, feet, base_t, fab, 0.03, (0.004,) * 4 + (0.0, 0.0))
    f.pillow(xc + bi, x1 - bi, y0 + bi, yc + 0.02, feet, base_t, fab, 0.03, (0.004,) * 4 + (0.0, 0.0))

    # main run: ottoman (full depth, no back), backed seat, corner seat
    f.pillow(x0, x0 + ott - gap, yc, y1, base_t, seat_t, fab, 0.06, (0.01, 0.012, 0.01, 0.014, 0.025, 0.0))
    f.pillow(x0 + ott, xc - gap, yc, yr - gap, base_t, seat_t, fab, 0.06, seat_puff)
    f.pillow(xc, xr - gap, yc, yr - gap, base_t, seat_t, fab, 0.06, seat_puff)
    # return: oak tray board next to the corner, then the seats up to the end rail
    f.box((xc + xr) / 2, yc - tray / 2, base_t - 0.005, xr - xc - 0.03, tray - 0.03, 0.03, oak, bevel=0.004)
    s0, s1 = y0 + rt, yc - tray
    n = max(1, round((s1 - s0) / 0.85))
    for k in range(n):
        a, b = s0 + (s1 - s0) * k / n, s0 + (s1 - s0) * (k + 1) / n
        f.pillow(xc, xr - gap, a + gap / 2, b - gap / 2, base_t, seat_t, fab, 0.06, seat_puff)

    # rail blocks: main back (backed seat + corner), return back (per module), end rail across the return's end
    rail_puff = (0.008, 0.008, 0.008, 0.008, 0.012, 0.0)
    f.pillow(x0 + ott, xc - gap / 2, yr, y1, base_t, rail_t, fab, 0.07, rail_puff)
    f.pillow(xc + gap / 2, x1, yr, y1, base_t, rail_t, fab, 0.07, rail_puff)
    cuts = [y0, *[s0 + (s1 - s0) * k / n for k in range(1, n)], yr - gap]
    for a, b in itertools.pairwise(cuts):
        f.pillow(xr, x1, a + gap / 2, b - gap / 2, base_t, rail_t, fab, 0.07, rail_puff)
    f.pillow(xc, xr - gap, y0, y0 + rt, base_t, rail_t, fab, 0.07, rail_puff)

    # loose back pillows leaning on the return's rail: on the corner seat and on the end seat (photo: big, puffy,
    # rising well above the rails)
    def lean_pillow(ya: float, yb: float) -> None:
        ob = f.pillow(xr - 0.25, xr - 0.03, ya, yb, seat_t - 0.03, h - 0.005, fab, 0.10,
                      (0.03, 0.04, 0.012, 0.012, 0.02, 0.0), n=12)  # fmt: skip
        ob.rotation_euler = (ob.rotation_euler[0], 0.20, ob.rotation_euler[2])  # top leans onto the rail (+x)

    lean_pillow(yc + 0.07, yr - 0.05)
    lean_pillow(y0 + rt + 0.05, y0 + rt + 0.05 + min(0.74, (s1 - s0) / n - 0.08))
    if gold is None:
        return

    def cushion(cx: float, cy: float, tilt_x: float, yaw: float) -> None:  # square woven scatter cushion
        ob = f.pillow(cx - 0.22, cx + 0.22, cy - 0.07, cy + 0.07, seat_t - 0.03, seat_t + 0.40, gold, 0.06,
                      (0.01, 0.01, 0.03, 0.03, 0.0, 0.0), n=8)  # fmt: skip
        ob.rotation_euler = (tilt_x, 0.0, ob.rotation_euler[2] + yaw)

    cushion((x0 + ott + xc) / 2 + 0.12, yr - 0.13, -0.30, 0.12)  # on the main run's backed seat, against its rail
    cushion(xr - 0.47, y0 + rt + 0.13, 0.30, -0.35)  # return end, in the corner of the end rail


LUCA_COLOUR = "#E6B08C"  # peach chenille (the variants' finish colour; photo data/inspiratie/fauteuil-shed.webp)


def chenille_material(hex_color: str | None = None) -> bpy.types.Material:
    """Shared chenille upholstery material for a finish colour (sRGB hex; default the Luca's caramel-peach)."""
    from materials import build_pbr_material

    hex_color = hex_color or LUCA_COLOUR
    key = f"chenille_{hex_color.lstrip('#').lower()}"
    return bpy.data.materials.get(key) or build_pbr_material(
        key, {"color": hex_color, "pattern": "chenille", "roughness": 0.9}
    )


def _lean_front(ob: bpy.types.Object, lean: float) -> None:
    """Lean the front (-y) face of a pillow back by up to `lean` (m) at its top; its rear face and foot stay put."""
    me = ob.data
    zs = [v.co.z for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    z0, z1, y0, y1 = min(zs), max(zs), min(ys), max(ys)
    for v in me.vertices:
        tz = (v.co.z - z0) / (z1 - z0)
        ty = (y1 - v.co.y) / (y1 - y0)  # 1 at the front face, 0 at the rear face
        v.co.y += lean * tz**1.3 * ty
    me.update()


def build_luca(f: StyledItemFrame, fab, plinth_mat) -> None:
    """Bronx71 'Luca' armless lounge chair (library armchair_luca), shared by the neutral, styled and GLB builds.

    As in the photo (data/inspiratie/fauteuil-shed.webp): no legs, a dark plinth recessed under a body of three
    plump vertical channels that run as rolls up the back and as rounded tubes along the seat to a bulging front,
    pressed together into deep creases. Seat 0.42 high and 0.65 deep (listed); the back rises to the item height
    (0.74; the listing's 'back 38 above the seat' would make 0.80, the overall height wins), its front face leaning
    back. Two side by side read as one 6-channel couch. Every piece stays inside the item box."""
    w, d, h = f.w, f.d, f.h
    plinth, seat_h, seat_d = 0.03, 0.42, min(0.65, d - 0.25)
    y_front, y_rear = -d / 2, d / 2
    y_back = y_front + seat_d  # where the seat meets the back rest
    lean = min(0.16, (y_rear - y_back) * 0.4)
    ins = 0.14  # dark base recessed well under the body: only a shadow line shows (photo)
    f.box(0, 0, 0.0, w - 2 * ins, d - 2 * ins, plinth, plinth_mat)
    o = 0.03  # neighbouring channels overlap by ~2 x o: only their rounded tops show, as a pinched crease
    for k in range(3):
        cx0, cx1 = -w / 2 + k * w / 3, -w / 2 + (k + 1) * w / 3
        x0, x1 = max(-w / 2, cx0 - o), min(w / 2, cx1 + o)
        # seat channel: tucked 0.10 under the back, bulging front, crowned top; the body sits just off the floor
        f.pillow(x0, x1, y_front, y_back + 0.10, plinth / 2, seat_h, fab, 0.075,
                 (0.012, 0.012, 0.0, 0.035, 0.025, 0.0), n=12)  # fmt: skip
        # back channel: a full-height roll behind the seat, its front leaning back towards the top
        back = f.pillow(x0, x1, y_back - 0.02, y_rear, plinth / 2, h, fab, 0.12,
                        (0.012, 0.012, 0.0, 0.03, 0.035, 0.0), n=12)  # fmt: skip
        _lean_front(back, lean)


EVANI_COLOUR = "#D8CBB6"  # Sklum 'Evani' chenille, Tapiocabeige


def chrome_material() -> bpy.types.Material:
    """Polished chrome for tubular-steel frames (Sklum Evani)."""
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


def _fillet(pts, radius: float, closed: bool, seg: int = 8):
    """Round every corner of a polyline (3D points) with an arc of `radius` (clamped to half the shorter leg)."""
    from mathutils import Vector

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


def _tube(f: StyledItemFrame, pts, r: float, mat, closed: bool = False, bend: float = 0.06) -> bpy.types.Object:
    """Round tube of radius `r` along a local polyline (x, y, z in the item frame, m), corners bent at `bend`."""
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


def build_evani(f: StyledItemFrame, fab, metal, sling) -> None:
    """Sklum 'Evani' lounge chair (library armchair_evani): chrome tubular-steel sled frame, canvas seat and back
    slings, loose plump chenille cushions on the seat, back and both arms (photo: Sklum product page).

    Listed W 85 x D 94 x H 80, seat 50, arm 73. Each side is one closed tube loop: a floor runner, a rear post up
    to the back, the arm rail sloping forward and a front post down to the runner; cross rails at the front of
    the seat and the top of the back carry the slings. Every piece stays inside the item box."""
    w, d, h = f.w, f.d, f.h
    r = 0.0125
    xs = w / 2 - 0.05  # tube centre lines, inside the overhanging arm cushions
    yf, yb = -d / 2 + 0.08, d / 2 - r - 0.002  # front / rear of the frame (rear tubes = deepest point)
    z_arm, z_back, z_seat = 0.56, 0.70, 0.36
    for sx in (-1, 1):
        x = sx * xs
        _tube(f, [(x, yf, r), (x, yb, r), (x, yb - 0.04, z_back), (x, yf + 0.02, z_arm), (x, yf, z_seat)],
              r, metal, closed=True, bend=0.07)  # fmt: skip
    _tube(f, [(-xs, yf + 0.03, z_seat), (xs, yf + 0.03, z_seat)], r, metal)  # front seat rail
    _tube(f, [(-xs, yb - 0.035, z_back - 0.02), (xs, yb - 0.035, z_back - 0.02)], r, metal)  # top back rail
    # canvas slings: seat (front rail -> rear posts, sagging) and back (behind the back cushion)
    f.box(0, (yf + yb) / 2 - 0.02, 0.30, 2 * xs - 0.03, yb - yf - 0.10, 0.012, sling, extra_rot=(-0.10, 0, 0))
    f.box(0, yb - 0.06, 0.32, 2 * xs - 0.03, 0.012, z_back - 0.34, sling, extra_rot=(-0.06, 0, 0))
    # loose cushions
    ai = w / 2 - 0.20  # inner edge of the arm cushions
    f.pillow(-ai + 0.01, ai - 0.01, -d / 2 + 0.06, yb - 0.10, 0.31, 0.50, fab, 0.07, (0.01, 0.01, 0, 0.03, 0.03, 0.0))
    back = f.pillow(-ai + 0.02, ai - 0.02, yb - 0.36, yb - 0.07, 0.45, h, fab, 0.09, (0.01, 0.01, 0.01, 0.04, 0.03, 0))
    _lean_front(back, 0.10)
    for sx in (-1, 1):  # big rolled arm pillows lying over the arm rails, overhanging at the front
        x0, x1 = (ai, w / 2) if sx > 0 else (-w / 2, -ai)
        f.pillow(x0, x1, -d / 2, yb - 0.12, 0.47, 0.73, fab, 0.10, (0.02, 0.02, 0.0, 0.04, 0.03, 0.0))


# --------------------------------------------------------------------------- Jotex 'Mani' faux-fur tub chair
MANI_COLOUR = "#C0A68C"  # pixel median of the seat/back fur in mani_jotex_2.jpg (front view, studio light)
# render tones: the median lifted to a matte creamy off-white (studio light shades the photo median), three
# near-identical creams for the tufts and a slightly darker, greyer one for the base surface between them (creases)
MANI_FUR_TONES = ("#D6C7B3", "#DED1BF", "#CDBDA8")
MANI_FUR_BASE = "#CDBDA8"
MANI_TUFT_DENSITY = 5800  # tufts per m2 of exposed upholstery surface
MANI_SEED = 104
MANI_PILE = 0.02  # m: the upholstery base stays this far inside the box; the tufts fill it up to the box


def _srgb_lin(h: str) -> tuple[float, float, float]:
    c = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def _mani_fur_mat(name: str, hexcol: str) -> bpy.types.Material:
    """Matte fur: rough, a soft cream sheen, almost no specular (no leather gloss)."""
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*_srgb_lin(hexcol), 1)
    b.inputs["Roughness"].default_value = 0.95
    b.inputs["Metallic"].default_value = 0.0
    b.inputs["Sheen Weight"].default_value = 0.5
    b.inputs["Sheen Tint"].default_value = (*_srgb_lin("#FFF3E2"), 1)
    b.inputs["Sheen Roughness"].default_value = 0.35
    if "Specular IOR Level" in b.inputs:
        b.inputs["Specular IOR Level"].default_value = 0.08
    m.diffuse_color = (*_srgb_lin(hexcol), 1)
    return m


def mani_materials() -> tuple[bpy.types.Material, list[bpy.types.Material]]:
    """(upholstery base, [three tuft creams]) of the Mani's natural-white faux fur."""
    base = _mani_fur_mat("faux_fur_mani_base", MANI_FUR_BASE)
    return base, [_mani_fur_mat(f"faux_fur_mani_{i}", c) for i, c in enumerate(MANI_FUR_TONES)]


def _mani_bounds(ob):
    vs = [v.co for v in ob.data.vertices]
    return [(min(v[k] for v in vs), max(v[k] for v in vs)) for k in range(3)]


def _mani_slope_top(ob, drop_front: float) -> None:
    """Lower the upper half of a pillow towards its front (-y, mesh = item axes): by `drop_front` (m) at the front
    face, 0 at the rear; the share of the drop grows with height, so the bottom stays put and the top slopes."""
    (_, _), (y0, y1), (z0, z1) = _mani_bounds(ob)
    zm = (z0 + z1) / 2
    for v in ob.data.vertices:
        ty = max(0.0, min(1.0, (y1 - v.co.y) / (y1 - y0)))
        tz = max(0.0, (v.co.z - zm) / (z1 - zm))
        v.co.z -= drop_front * ty**1.2 * tz
    ob.data.update()


def _mani_fluff(ob, amp: float = 0.008, freq: float = 22.0) -> None:
    """Soft lumpy fur surface: push vertices INWARD along their normal by low-frequency noise (never outward, so the
    piece stays inside its box)."""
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
    return vs, tris if vol > 0 else [(a, c, b) for a, b, c in tris]  # wound outward (the pillow grid is not)


def _mani_tufts(f: StyledItemFrame, pieces, mats, rnd) -> bpy.types.Object:
    """Long-pile shag: many short tapered 3-sided tufts (root ring, drooping shoulder, tip) scattered over the exposed
    upholstery surface, leaning 55-75 deg off the normal in a random direction with a little droop. Points inside
    another piece are skipped (hidden). Every vertex is clamped into the (rotated) item box, so the outline turns
    fuzzy but never leaves it."""
    from mathutils.bvhtree import BVHTree

    hx, hy = f.w / 2, f.d / 2
    ca, sa = math.cos(f.a), math.sin(f.a)
    geo = [_mani_world_tris(ob) for ob in pieces]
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
            cnt = area * MANI_TUFT_DENSITY * (0.35 if nrm.z < -0.6 else 1.0)  # undersides: sparse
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
    print(f"armchair_mani {f.it['id']}: {n_tufts} fur tufts")
    return ob


def build_mani(f: StyledItemFrame, fur, tuft_mats, metal) -> None:
    """Jotex 'Mani leunstoel' (library armchair_mani): a faux-fur tub chair on a polished steel tube sled frame,
    shared by the neutral, styled and GLB builds (photos data/inspiratie/tirol-meubels/mani_jotex_1..4.jpg,
    article 2195625-01, colour 'natuurlijk wit').

    Listed W 88 x D 74 x H 76, seat height 42, seat depth 60, seat width 80 (arm 25 above the seat). Per side the
    frame is one closed tube loop (floor runner, front post, a level top rail at ~0.50 m, rear post), the two loops
    tied by cross tubes hidden inside the shell. The upholstered tub hangs between them: a domed seat with a round
    front bulge, a back wall, and thick arm rolls draped over the top rails that overhang outward past the tubes and
    slope down from the back to the front, where the rail corner and the front post stay visible. The back carries
    a wide roll that folds over the rear. Shapes and heights other than the listed ones are read from the side and
    front photos (frame inset, rail height, shell bottom ~0.20 m).

    Fur: the upholstery base sits MANI_PILE (20 mm) inside the box in a darker cream (`fur`); ~11.5k seeded tapered
    tufts in three near-identical matte creams (`tuft_mats`) cover its exposed surface, clamped into the box so the
    outline turns fuzzy. Every piece stays inside the item box, bottom on the floor."""
    import random

    w, d, h = f.w, f.d, f.h
    pile = MANI_PILE
    yf, yr = -d / 2, d / 2

    # ---- frame: two closed side loops + hidden cross tubes
    r = 0.011
    xs = w / 2 - 0.075  # tube centre lines (photo: posts ~75 mm inside the arm rolls)
    y_fp, y_rp = yf + 0.10, yr - 0.105  # front / rear posts
    z_rail = 0.505
    for sx in (-1, 1):
        x = sx * xs
        _tube(f, [(x, y_fp, r), (x, y_rp, r), (x, y_rp, z_rail), (x, y_fp, z_rail)], r, metal, closed=True, bend=0.07)
        _tube(f, [(x, y_rp, z_rail - 0.05), (x, y_rp, 0.60)], r, metal)  # rear post up into the back
    for yy, zz in ((-0.17, 0.26), (y_rp - 0.03, 0.58)):  # cross tubes, buried in the seat body and the back
        _tube(f, [(-xs, yy, zz), (xs, yy, zz)], r * 0.9, metal)

    pieces = []
    # ---- tub body: seat block with a round bulging front, its underside ~0.20 above the floor
    xi = xs - r - 0.012  # shell flanks just inside the tubes
    pieces.append(f.pillow(-xi, xi, yf + pile, y_rp + 0.02, 0.20, 0.37, fur, 0.08,
                           (0.01, 0.01, 0.0, 0.07, 0.02, 0.03), n=14))  # fmt: skip
    # domed seat cushion (seat height 0.42, depth ~0.60 to the back wall)
    pieces.append(f.pillow(-0.29, 0.29, yf + pile, 0.20, 0.30, 0.425 - pile / 2, fur, 0.06,
                           (0.03, 0.03, 0.0, 0.05, 0.05, 0.0), n=14))  # fmt: skip
    # back wall behind the seat, leaning back
    back = f.pillow(-xi + 0.02, xi - 0.02, 0.13, yr - pile, 0.28, h - 0.03, fur, 0.11,
                    (0.01, 0.01, 0.0, 0.04, 0.02, 0.0), n=14)  # fmt: skip
    _lean_front(back, 0.09)
    pieces.append(back)
    # wide back roll folded over the rear, flaring out to the arm rolls
    pieces.append(f.pillow(-w / 2 + pile, w / 2 - pile, 0.14, yr - pile, 0.55, h - pile, fur, 0.095,
                           (0.03, 0.03, 0.02, 0.04, 0.04, 0.01), n=14))  # fmt: skip
    for sx in (-1, 1):
        # inner side wall of the tub (from under the seat up into the arm roll)
        x0, x1 = (0.20, xi) if sx > 0 else (-xi, -0.20)
        puff_in = (0.01, 0.035) if sx > 0 else (0.035, 0.01)  # (+x, -x): the inner face bulges into the seat
        wall = f.pillow(x0, x1, yf + 0.025, yr - 0.03, 0.21, 0.60, fur, 0.07, (*puff_in, 0.0, 0.03, 0.02, 0.0), n=12)
        _mani_slope_top(wall, 0.06)
        pieces.append(wall)
        # arm roll draped over the top rail: overhangs outward to the full width, hangs below the rail outside,
        # top slopes from the back (~0.74) to the front (~0.62); ends ~30 mm behind the front post
        x0, x1 = (0.20, w / 2 - pile) if sx > 0 else (-w / 2 + pile, -0.20)
        roll = f.pillow(x0, x1, y_fp + 0.03, yr - 0.02, 0.43, h - pile, fur, 0.11,
                        (0.03, 0.03, 0.0, 0.05, 0.04, 0.02), n=14)  # fmt: skip
        _mani_slope_top(roll, 0.15)
        pieces.append(roll)
    bpy.context.view_layer.update()  # matrix_world of the new objects
    for ob in pieces:
        _mani_fluff(ob, amp=0.012)  # deeper lumps: the base sits a little inside, the tufts carry the volume
    _mani_tufts(f, pieces, tuft_mats, random.Random(MANI_SEED))
    # sanity: every piece of this item inside its (rotated) box, bottom on the floor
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


# Mondo 'Cubu' cognac leather (pixel median, data/inspiratie/tirol-meubels/cubu_chair_mondo.jpg)
CUBU_COLOUR = "#B4703A"
CUBU_SIZE = (0.460, 0.610, 0.770)  # m, W x D x H as listed (18.1 x 24 x 30.3 in); = library dining_chair


def leather_material(hex_color: str | None = None) -> bpy.types.Material:
    """Shared smooth leather upholstery material (sRGB hex; default the Cubu's cognac)."""
    from materials import build_pbr_material

    hex_color = hex_color or CUBU_COLOUR
    key = f"leather_{hex_color.lstrip('#').lower()}"
    return bpy.data.materials.get(key) or build_pbr_material(key, {"color": hex_color, "roughness": 0.45})


def build_cubu(f: StyledItemFrame, leather, metal) -> None:
    """Mondo Collection 'Cubu' dining chair (library dining_chair; every chair at a dining table too): one continuous
    polished-nickel tube frame with a loose leather seat cushion and a rolled leather back cushion wrapped over the
    top rail (photo data/inspiratie/tirol-meubels/cubu_chair_mondo.jpg).

    Listed W 18.1 x D 24 x H 30.3 in (460 x 610 x 770), seat 18.9 in (480). Per side: front leg up to under the seat,
    a seat rail back to the back post, which rises leaning back to the top rail (across, inside the back roll) and
    comes down the other side; splayed rear legs run from the back of the seat rail to the floor at the rear. Front =
    local -y; every piece stays inside the item box."""
    w, d, h = f.w, f.d, f.h
    r = 0.0125
    xs = w / 2 - r - 0.004
    yf, yr = -d / 2 + 0.035, d / 2 - r - 0.002  # front legs / rear feet (deepest point)
    z_rail, z_seat = 0.40, min(0.48, h - 0.25)
    y_post, y_top, z_top = 0.10, 0.17, h - 0.085  # back post foot / top rail
    loop = [(-xs, yf, 0.0), (-xs, yf, z_rail), (-xs, y_post, z_rail), (-xs, y_top, z_top),
            (xs, y_top, z_top), (xs, y_post, z_rail), (xs, yf, z_rail), (xs, yf, 0.0)]  # fmt: skip
    _tube(f, loop, r, metal, bend=0.06)  # leg ends are flat caps standing on the floor
    for sx in (-1, 1):  # splayed rear legs, ending in a short upright foot
        _tube(f, [(sx * xs, y_post - 0.02, z_rail), (sx * xs, yr, 0.06), (sx * xs, yr, 0.0)], r, metal, bend=0.04)
    _tube(f, [(-xs, yf + 0.04, z_rail - 0.03), (xs, yf + 0.04, z_rail - 0.03)], r * 0.8, metal)  # seat cross rail
    # seat cushion on the rails (front edge just past the front legs), back roll around the top rail
    f.pillow(-w / 2 + 0.02, w / 2 - 0.02, -d / 2, y_post + 0.04, z_rail + r, z_seat, leather, 0.035,
             (0.004, 0.004, 0.0, 0.012, 0.018, 0.0))  # fmt: skip
    f.pillow(-w / 2 + 0.008, w / 2 - 0.008, y_top - 0.065, y_top + 0.065, h - 0.20, h, leather, 0.06,
             (0.006, 0.006, 0.01, 0.015, 0.01, 0.0))  # fmt: skip


def chair_frame(f: StyledItemFrame, lx: float, ly: float, yaw_deg: float) -> StyledItemFrame:
    """Frame of a chair at the table's local (lx, ly) turned by yaw_deg (front = the chair's local -y), sized as the
    Cubu; its pieces stay tagged as the table's (item_id), item_type dining_chair."""
    ca, sa = math.cos(f.a), math.sin(f.a)
    w, d, h = CUBU_SIZE
    it = {"id": f.it["id"], "type": "dining_chair", "category": "dining",
          "center": [(f.cx + lx * ca - ly * sa) / MM, (f.cy + lx * sa + ly * ca) / MM],
          "rotation_deg": math.degrees(f.a) + yaw_deg, "w": w / MM, "d": d / MM, "h": h / MM, "z0": f.z0 / MM}  # fmt: skip
    sub = StyledItemFrame(it, f.coll)
    sub.n = f.n
    return sub


def cubu_at(f: StyledItemFrame, lx: float, ly: float, yaw_deg: float, leather, metal) -> None:
    """A Cubu chair around a table (seating slot of tirol.design.seating)."""
    sub = chair_frame(f, lx, ly, yaw_deg)
    build_cubu(sub, leather, metal)
    f.n = sub.n


def table_chair_slots(it: dict, w_mm: float, d_mm: float) -> list:
    """The automatic chairs of a dining table, or none when the plan has its own dining_chair items at this table
    (`own_chairs`, set by mark_own_chairs with the Pascal export's rule)."""
    return [] if it.get("own_chairs") else dining_chair_slots(it.get("type", ""), w_mm, d_mm)


def mark_own_chairs(items: list[dict]) -> None:
    """Set `own_chairs` on every dining table that has explicit dining_chair items within its chair ring
    (tirol.design.seating.has_own_chairs, the rule the Pascal export uses): no automatic chairs for it."""
    chairs = [it["center"] for it in items if it.get("type") == "dining_chair"]
    for it in items:
        if str(it.get("type", "")).startswith("dining_table"):
            it["own_chairs"] = has_own_chairs(it["center"], it["w"], it["d"], chairs)


PLUMP_COLOUR = "#7A532E"  # Nous Living 'Plump', colour Bronze (pixel median, plump_fauteuil_bronze_wehkamp_eb01.jpg)


def _plump_axis(lo: float, hi: float, step: float, dense=None) -> np.ndarray:
    """Sample positions on [lo, hi] (m) about `step` apart; `dense` = (centre, half_width, factor) refines one band
    (the ruched centre strip) by `factor`."""
    xs = np.linspace(lo, hi, 2001)
    dens = np.ones_like(xs)
    if dense:
        c, hw, k = dense
        dens = np.where(np.abs(xs - c) < hw, k, 1.0)
    cum = np.concatenate([[0.0], np.cumsum((dens[1:] + dens[:-1]) / 2 * np.diff(xs))]) / step
    n = max(2, int(np.rint(cum[-1])))
    return np.interp(np.linspace(0.0, cum[-1], n + 1), cum, xs)


def _plump_box(xs, ys, zs, r: float):
    """Rounded box (edge radius r) sampled on the axis grids xs/ys/zs (box = their ranges): returns surface points
    (N, 3), their outward normals (N, 3), quad faces (welded, outward winding) and the unrounded box points."""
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
    """Gathered fabric across coordinate s: broad soft ridges with narrow creases, slightly irregular; in [-1, 0]."""
    ph = np.pi * s / lam + 0.55 * np.sin(s * 11.3 + seed) + 0.3 * np.sin(s * 29.7 + 2.0 * seed)
    return np.abs(np.sin(ph)) ** 0.6 - 1.0


def _plump_bump(s, a: float, b: float):
    """0 outside [a, b], a sine pad hump inside (1 at the middle)."""
    t = np.clip((s - a) / (b - a), 0.0, 1.0)
    return np.sin(np.pi * t)


def _plump_pads(x, sw: float, hw: float):
    """Across the width: two full pads |x| in [sw, hw] and a lower gathered centre strip |x| < sw, creased between."""
    side = _plump_bump(np.abs(x), sw, hw)
    strip = 0.55 * np.clip(np.cos(np.pi * x / (2 * sw)), 0.0, 1.0) ** 0.7
    return np.where(np.abs(x) < sw, strip, side)


def _plump_seat():
    """Seat base: one full-width, full-depth ruched block (front face gathered top to bottom, two rows of pads on top
    with a gathered centre strip), tucked under at the floor; runs on under the back."""
    hw, yf, yb, top = 0.45, -0.45, 0.27, 0.35
    q, n, faces, _ = _plump_box(_plump_axis(-hw, hw, 0.009), _plump_axis(yf, yb, 0.014), _plump_axis(0.0, top, 0.012),
                             0.11)  # fmt: skip
    x, y, z = q[:, 0], q[:, 1], q[:, 2]
    wf, wx, wt = np.clip(-n[:, 1], 0, 1) ** 2, n[:, 0] ** 2, np.clip(n[:, 2], 0, 1) ** 2
    # front: bulge + vertical gathers, strongest at the top and bottom seams
    zc = np.clip(z / top, 0, 1)
    disp = wf * (0.035 * (1 - (x / hw) ** 2).clip(0) ** 0.7 * np.sin(np.pi * zc) ** 0.6
                 + 0.022 * (0.55 + 0.45 * np.abs(2 * zc - 1) ** 2) * np.clip(0.5 + 0.5 * np.sin(x * 37 + 1.5 * np.sin(x * 11)) + 0.4 * np.cos(z * 14 + x * 29), 0.15, 1.0)
                 * _plump_fold(x + 0.012 * np.sin(z * 17 + x * 6), 0.05, 0.3))  # fmt: skip
    # sides: soft bulge + finer gathers along the depth
    disp += wx * (0.025 * _plump_bump(y, yf, yb) ** 0.6 * np.sin(np.pi * zc) ** 0.6 + 0.009 * _plump_fold(y, 0.06, 1.7))
    # top: front and rear row of pads (crease at y = -0.17) either side of a gathered centre strip
    yc, ye = -0.17, 0.12
    rows = np.maximum(_plump_bump(y, yf, yc), _plump_bump(y, yc, ye)) ** 0.6
    pads = _plump_pads(x, 0.13, hw) ** 0.6
    disp += wt * (0.055 * rows * pads + 0.012 * rows * (np.abs(x) < 0.13) * _plump_fold(x, 0.03, 2.9))
    # the seat top sinks a little towards the back
    q[:, 2] *= 1 - 0.10 * np.clip((y - yf) / (ye - yf), 0, 1)
    out = q + disp[:, None] * n
    # front face rolls forward over a tucked-in bottom
    out[:, 1] -= 0.035 * zc**1.5 * np.clip((0.0 - y) / 0.45, 0, 1)
    return out, faces


def _plump_back():
    """Back: one wedge cushion from the floor, full width at the bottom, narrower and leaning back towards the top,
    the top edge dipped between two pinched 'ears'; front = two rows of pads round a ruched centre strip, rear =
    plain panel with a horizontal seam."""
    hw, top, th = 0.45, 0.80, 0.20
    q, n, faces, p = _plump_box(_plump_axis(-hw, hw, 0.013, dense=(0.0, 0.16, 2.6)), _plump_axis(-th, th, 0.016),
                             _plump_axis(0.0, top, 0.012), 0.10)  # fmt: skip
    # pinched top corners ('ears'): sharpen the rounding in x/z there and flatten the corner in depth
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
    # deform: narrower towards the top, dipped top edge with pinched corner ears, front leaning back
    t = np.clip(z / top, 0, 1)
    # full width at the floor (merging into the seat block), ~0.82 of it from the seat up, ~0.76 at the top
    out[:, 0] *= 1 - 0.18 * np.clip((z - 0.10) / 0.28, 0, 1) ** 2 - 0.07 * t**1.5
    out[:, 2] += (-0.06 * (1 - (x / hw) ** 2).clip(0) ** 1.5 + 0.02 * (np.abs(x) / hw) ** 6) * t**4
    v = (out[:, 1] + th) / (2 * th)
    y_front, y_rear = 0.08 + (z - 0.34) * 0.38, 0.45 - 0.01 * t
    out[:, 1] = y_front + v * (y_rear - y_front)
    return out, faces


def build_plump(f: StyledItemFrame, fab) -> None:
    """Nous Living 'fauteuil Plump' (library armchair_plump): legless, armless lounge chair of soft ruched velvet
    (photos data/inspiratie/tirol-meubels/plump_fauteuil_bronze_wehkamp*.jpg).

    Listed W 90 x D 90 x H 80, seat 38, seat depth 55. Two meshes, as the product: a full-width seat block tucked
    under at the floor (front face gathered top to bottom, two rows of pads either side of a ruched centre strip),
    and a wedge-shaped back cushion from the floor up (full width at the bottom, narrower and leaning back at the
    top, dipped top edge between pinched ears, same pads + ruched strip, a plain rear panel with one seam). The
    vertices are mapped affinely into the item box, so the chair fills it exactly, bottom on z = 0."""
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


# Owner's pebble table (model/products/dining_table_organic.json): pale grey-blue ("duck-egg") high-gloss lacquer,
# pixel median of data/products/dining_table_organic/01_three_quarter.jpg (pedestal rows 720-960 x cols 340-445 +
# top edge rows 668-690 x cols 250-500; the top face itself mirrors the room and is left out).
ORGANIC_TABLE_COLOUR = "#A1B2B1"
ORGANIC_TABLE_TOP = 0.06  # m: thick slab with a fully rounded (bullnose) edge, estimated from the photo


def lacquer_material(hex_color: str | None = None) -> bpy.types.Material:
    """Smooth high-gloss lacquer (sRGB hex; default the owner's pebble table)."""
    from materials import build_pbr_material

    hex_color = hex_color or ORGANIC_TABLE_COLOUR
    key = f"lacquer_{hex_color.lstrip('#').lower()}"
    return bpy.data.materials.get(key) or build_pbr_material(key, {"color": hex_color, "roughness": 0.16})


def _organic_table_top(f: StyledItemFrame, z0: float, z1: float, mat, round_edge: bool = True) -> None:
    """Pebble table top: prism of the item's world footprint (geometry.json polygon, mm) between z0 and z1 (m).
    `round_edge`: the rim is rounded top and bottom into an almost half-round bullnose, as on the owner's table."""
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
    for fc in bm.faces:  # rounded rim smooth; flat top and underside stay flat, with a sharp seam to the rim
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


def build_organic_table(f: StyledItemFrame, mat) -> None:
    """The owner's pebble dining table (library dining_table_organic, model/products/dining_table_organic.json),
    without chairs: a 60 mm top with a rounded edge on an asymmetric base, all in one glossy lacquer: one broad oval
    pedestal under the fuller end (local +x, where tirol.design.shapes.organic_outline swells) and two slim round
    legs side by side under the other end. Base sizes are estimates from the photo (pedestal ~260 x 440, legs
    ~140 diameter, both ~0.30 w from the centre)."""
    w, d, h = f.w, f.d, f.h
    t = ORGANIC_TABLE_TOP
    _organic_table_top(f, h - t, h, mat)
    _smooth_sides(f.cyl(w * 0.30, 0.0, 0.0, 0.26, min(0.44, 0.42 * d), h - t, mat, segments=48))
    for sy in (-1, 1):
        _smooth_sides(f.cyl(-w * 0.30, sy * 0.22 * d, 0.0, 0.14, 0.14, h - t, mat, segments=32))


# --------------------------------------------------------------------------- scale figures (people)
_PERSON_MATS: dict[str, bpy.types.Material] = {}


def _person_mat(key: str, rgb) -> bpy.types.Material:
    """Matte, untextured 'architectural model' material, so figures read as scale, not as decoration."""
    if key not in _PERSON_MATS:
        m = bpy.data.materials.new(f"person_{key}")
        m.use_nodes = True
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
            bsdf.inputs["Roughness"].default_value = 0.85
        m.diffuse_color = (*rgb, 1.0)
        _PERSON_MATS[key] = m
    return _PERSON_MATS[key]


# MakeHuman (CC0) figures from scripts/blender/make_people.py; adults alternate man/woman by a stable hash of the id
PEOPLE_GLB = {
    "person_standing": ["assets/people/man.glb", "assets/people/woman.glb"],
    "person_child": ["assets/people/child.glb"],
}


def _person_glb(it: dict, coll: bpy.types.Collection) -> bool:
    import zlib

    choices = [ROOT / c for c in PEOPLE_GLB.get(it.get("type", ""), [])]
    choices = [c for c in choices if c.exists()]
    if not choices:
        return False
    path = choices[zlib.crc32(it["id"].encode()) % len(choices)]
    f = StyledItemFrame(it, coll)
    place_glb(
        {"_path": str(path), "fit_mode": "fit_height", "front_axis": "-y"},
        coll,
        f"{it['id']}_person",
        (f.cx, f.cy),
        f.z0,
        f.a,
        (f.w, f.d, f.h),
        {"item_id": it["id"], "item_type": it.get("type", ""), "category": it.get("category", "")},
    )
    return True


def build_person(it: dict, coll: bpy.types.Collection) -> None:
    """Realistic MakeHuman figure (assets/people/*.glb) scaled to the item's exact height, facing the item's front
    (local -y); falls back to the stylised procedural figure when the assets are missing."""
    if _person_glb(it, coll):
        return
    _build_person_procedural(it, coll)


def _build_person_procedural(it: dict, coll: bpy.types.Collection) -> None:
    """Stylised standing figure inside the item's exact w x d x h box, facing the item's front (local -y).

    Proportions as fractions of the height H (adult ~7.5 heads; a child gets a relatively bigger head).
    Used by both the plain and the styled Blender build, so every render shows the same people.
    """
    f = StyledItemFrame(it, coll)
    w, d, H = f.w, f.d, f.h
    child = it.get("type") == "person_child"
    body = _person_mat("child" if child else "adult", (0.74, 0.62, 0.50) if child else (0.50, 0.55, 0.60))
    skin = _person_mat("head", (0.86, 0.83, 0.78))
    head_h = (0.17 if child else 0.13) * H
    leg_h = (0.45 if child else 0.47) * H
    neck_h = 0.03 * H
    torso_top = H - head_h - neck_h
    torso_h = torso_top - leg_h
    leg_w = 0.24 * w
    for sx in (-1, 1):  # legs, slightly apart
        f.cyl(sx * 0.13 * w, 0.0, 0.0, leg_w, 0.55 * d, leg_h + 0.02, body, segments=16)
    f.cyl(0, 0, leg_h - 0.04 * H, 0.62 * w, 0.70 * d, 0.06 * H, body, segments=20)  # hips
    f.cyl(0, 0, leg_h, 0.68 * w, 0.78 * d, torso_h - 0.04 * H, body, segments=24)  # torso
    f.sphere(0, 0, torso_top - 0.08 * H, 0.80 * w, 0.80 * d, 0.10 * H, body)  # shoulders
    arm_w = 0.17 * w
    for sx in (-1, 1):  # arms hanging along the body
        f.cyl(sx * (w / 2 - arm_w / 2), 0.0, torso_top - 0.36 * H, arm_w, 0.45 * d, 0.34 * H, body, segments=12)
    f.cyl(0, 0, torso_top - 0.01, 0.20 * w, 0.30 * d, neck_h + 0.02, skin, segments=12)  # neck
    f.sphere(0, -0.03 * d, H - head_h, min(0.40 * w, 0.70 * head_h), min(0.80 * d, 0.85 * head_h), head_h, skin)


def _wc_material(key: str, spec: dict) -> bpy.types.Material:
    """A fixed WC fit-out material (reference photo 2026-12-10), built once per scene."""
    from materials import build_pbr_material

    return bpy.data.materials.get(key) or build_pbr_material(key, spec)


def _wc_round_mirror(f: StyledItemFrame, ly: float, z0: float, dia: float, frame_mat) -> None:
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


# --------------------------------------------------------------------------- owner's floor lamp (library floor_lamp)
# Owner pick 2026-12-10 (model/products/floor_lamp_bobbin_dome_oxblood.json): photo
# data/inspiratie/tirol-woonkamer/26_504121752061980051.jpg. Pixel medians of the red mask (r-g > 45, r-b > 30):
# shade x 140..290 / y 560..615 = #611819, stem x 195..230 / y 640..990 = #5F1D21 -> one oxblood lacquer.
FLOOR_LAMP_COLOUR = "#601B1D"
FLOOR_LAMP_DOME = 0.40  # dome height / shade diameter (photo: 70 px over 173 px)


FLOOR_LAMP_BULB = (0.005, 0.045, 0.085)  # m: gap under the dome top, lamp-holder height, bulb height


def floor_lamp_light_z_mm(h_mm: float) -> float:
    """Height of the warm practical light of a floor_lamp: 10 mm under the bulb, inside the dome shade."""
    return h_mm - sum(FLOOR_LAMP_BULB) * 1000.0 - 10.0


def lamp_lacquer_material(hex_color: str | None = None) -> bpy.types.Material:
    """Glossy lacquered metal / wood (the floor lamp's oxblood finish)."""
    from materials import build_pbr_material

    hex_color = hex_color or FLOOR_LAMP_COLOUR
    key = f"lacquer_{hex_color.lstrip('#').lower()}"
    return bpy.data.materials.get(key) or build_pbr_material(key, {"color": hex_color, "roughness": 0.2})


def _lathe(f: StyledItemFrame, rings, mat, segments: int = 32, cap_bottom: bool = False, cap_top: bool = False):
    """Surface of revolution about the item's local z axis. `rings` = [(z, r)] (m, from the item's z0) where r is a
    float or a function r(theta, z) (twisted shapes). Consecutive rings are joined; rings at r = 0 collapse."""
    f.n += 1
    name = f"{f.it['id']}_{f.n:02d}"
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    loops = []
    for z, r in rings:
        loop = []
        for k in range(segments):
            th = 2 * math.pi * k / segments
            rr = r(th, z) if callable(r) else r
            loop.append(bm.verts.new((rr * math.cos(th), rr * math.sin(th), z)))
        loops.append(loop)
    for i in range(len(loops) - 1):
        a, b = loops[i], loops[i + 1]
        for k in range(segments):
            k2 = (k + 1) % segments
            bm.faces.new((a[k], a[k2], b[k2], b[k]))
    if cap_bottom:
        bm.faces.new(list(reversed(loops[0])))
    if cap_top:
        bm.faces.new(loops[-1])
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    for poly in me.polygons:
        poly.use_smooth = True
    ob = f._place(name, me, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, mat)
    ob.location.z = f.z0
    ob.scale = (1.0, 1.0, 1.0)
    return ob


def build_floor_lamp(f: StyledItemFrame, lacquer, bulb) -> None:
    """Owner's floor lamp: one oxblood gloss lacquer throughout - a hemispherical dome shade (Ø = item width, height
    0.40 x Ø, thin straight lip), a short neck and a twisted 'bobbin' stem of round beads spiralling up (bead Ø
    ~0.12 x width, pitch ~1.1 x bead Ø, photo: ~17 beads over the visible stem), on a round disc base (hidden behind
    the sofa in the photo: assumed Ø ~0.62 x width). Every part stays inside the item box."""
    w, h = f.w, f.h
    R = w / 2
    dome_h = FLOOR_LAMP_DOME * w
    z_shade = h - dome_h  # rim of the shade
    # base: round disc with a softened top edge
    rb, tb = 0.31 * w, 0.028
    _lathe(f, [(0.0, 0.0), (0.0, rb), (tb - 0.008, rb), (tb, rb - 0.008), (tb, 0.0)], lacquer, segments=48)
    # twisted bobbin stem: bead radius along a one-start helix (groove spirals up the stem)
    r_out = 0.06 * w
    r_core = 0.62 * r_out
    pitch = 2.2 * r_out
    z0s, z1s = tb, z_shade - 0.035
    ramp = 0.6 * pitch

    def stem_r(th: float, z: float) -> float:
        s = (z - z0s) / pitch - th / (2 * math.pi)
        u = 2 * (s - math.floor(s)) - 1  # -1..1 across one bead
        bead = math.sqrt(max(0.0, 1 - u * u))
        fade = min(1.0, (z - z0s) / ramp, (z1s - z) / ramp)  # beads swell in / out at both ends
        return r_core + (r_out - r_core) * bead * max(0.0, fade)

    n = max(8, int((z1s - z0s) / pitch * 20))
    _lathe(f, [(z0s + (z1s - z0s) * i / n, stem_r) for i in range(n + 1)], lacquer, segments=24,
           cap_bottom=True, cap_top=True)  # fmt: skip
    # short neck from the stem to the shade rim (open below the bulb: the practical light sits there)
    f.cyl(0, 0, z1s, 0.026, 0.026, z_shade - z1s, lacquer, segments=16)
    # dome shade: ellipsoidal shell (outer surface up, inner surface back down), straight 12 mm lip, 3 mm wall
    t, lip, na = 0.003, 0.012, 16
    outer = [(z_shade, R), (z_shade + lip, R)]
    outer += [(z_shade + lip + (dome_h - lip) * math.sin(a), R * math.cos(a))
              for a in (math.pi / 2 * i / na for i in range(1, na + 1))]  # fmt: skip
    inner = [(z_shade + lip + (dome_h - lip - t) * math.sin(a), (R - t) * math.cos(a))
             for a in (math.pi / 2 * i / na for i in range(na, 0, -1))]  # fmt: skip
    inner += [(z_shade + lip, R - t), (z_shade, R - t), (z_shade, R)]
    _lathe(f, outer + inner, lacquer, segments=48)
    # lamp holder hanging from the dome top, bulb under it (the practical light: floor_lamp_light_z_mm)
    gap, holder_h, bulb_h = FLOOR_LAMP_BULB
    f.cyl(0, 0, h - gap - holder_h, 0.04, 0.04, holder_h, lacquer, segments=16)
    f.sphere(0, 0, h - gap - holder_h - bulb_h, 0.075, 0.075, bulb_h, bulb)


# --------------------------------------------------------------------------- owner's wall light (library wall_light)
# Owner pick 2026-12-11 (model/products/wall_light_pebble_opal.json): photo
# data/inspiratie/tirol-woonkamer/03_504121752062912311.jpg - three irregular opal-glass pebbles stacked on a plastered
# pier above a stone base. Each pebble is a slightly different rounded blob (the photo's three are each turned).
WALL_LIGHT_LIGHT_OUT = 0.0  # m in front of the item centre: the practical light sits inside the glass (which casts no
# shadow), so it washes the pier around the pebble without blowing out the glass the camera sees


def wall_light_shape(item_id: str) -> tuple[float, float, float, float]:
    """Stable per-item pebble irregularity (a1, phi1, a2, phi2) from the item id: no two lights the same."""
    import hashlib

    hb = hashlib.md5(item_id.encode()).digest()
    return (0.08 + 0.07 * hb[0] / 255, 2 * math.pi * hb[1] / 255, 0.04 + 0.05 * hb[2] / 255, math.pi * hb[3] / 255)


def opal_glass_material(strength: float = 1.6) -> bpy.types.Material:
    """Lit opal (milk) glass: warm-white emissive, matte-satin, emission_sampling off (the practical light lights)."""
    key = f"opal_glass_lit_{strength:g}"
    m = bpy.data.materials.get(key)
    if m:
        return m
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.92, 0.86, 0.78, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.22  # satin sheen shows the pebble's dome
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (1.0, 0.86, 0.68, 1.0)
        bsdf.inputs["Emission Strength"].default_value = strength
    if hasattr(m, "cycles") and hasattr(m.cycles, "emission_sampling"):
        m.cycles.emission_sampling = "NONE"
    m.diffuse_color = (1.0, 0.93, 0.82, 1.0)
    return m


def build_wall_light(f: StyledItemFrame, glass) -> None:
    """Pebble sconce: an irregular rounded blob of opal glass, flat back on the wall (local +y), domed front (local
    -y), outline wobbling with two low harmonics from the item id. Fills the item box (w x h in the wall plane,
    d proud of the wall)."""
    a1, p1, a2, p2 = wall_light_shape(str(f.it.get("id", "")))
    w, d, h = f.w, f.d, f.h
    me = bpy.data.meshes.new(f"{f.it['id']}_pebble")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=24, radius=1.0)
    for v in bm.verts:
        x, y, z = v.co  # unit sphere; pole axis = z -> turn it so the pole points out of the wall (-y)
        px, pz, depth = x, y, z  # wall-plane (px, pz), depth along the pole
        th = math.atan2(pz, px)
        r = 1 + a1 * math.cos(th - p1) + a2 * math.cos(2 * (th - p2))
        # flatten the back half onto the wall, soft-dome the front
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
    ob.visible_shadow = False  # the practical light inside lights the wall through it


# --------------------------------------------------------------------------- curtain (library curtain)
CURTAIN_COLOUR = "#E6DCCB"  # oatmeal linen
CURTAIN_PLEAT = 0.09  # m: width of one fold of a curtain stacked open
CURTAIN_RAIL_H = 0.025


def linen_material(hex_color: str | None = None) -> bpy.types.Material:
    """Matte woven linen that glows a little when back-lit (Principled mixed with a translucent BSDF)."""
    from materials import hex_to_linear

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
    weave = nt.nodes.new("ShaderNodeTexWave")  # fine vertical weave read as a bump, not as colour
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
    """Curtain stacked open on a ceiling rail: a thin rail along the top at the wall side (local +y), and a pleated
    fabric sheet hanging from it to the hem (item z0). Folds are vertical sine waves (one per CURTAIN_PLEAT), a bit
    deeper towards the hem; every vertex stays inside the item's w x d x h box."""
    w, d, h = f.w, f.d, f.h
    rail_y = d / 2 - 0.02
    f.box(0, rail_y, h - CURTAIN_RAIL_H, w, 0.025, CURTAIN_RAIL_H, rail_mat, bevel=0.003)
    n_pleat = max(3, round(w / CURTAIN_PLEAT))
    amp = (d - 0.045) / 2  # fold half-depth at the hem
    yc = rail_y - 0.0125 - amp  # sheet centre line, so the deepest fold stops at the rail's front face
    cols, rows = n_pleat * 10, 8
    top = h - CURTAIN_RAIL_H
    name = f"{f.it['id']}_fabric"
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    grid = []
    for r in range(rows + 1):
        z = top * r / rows
        a = amp * (1.0 - 0.25 * z / top)  # folds relax a little towards the rail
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
    t, cat = it.get("type", ""), it.get("category", "")
    w, d, h = f.w, f.d, f.h
    tag = it.get("style_tag")
    accent_mat = mats.get(tag) if tag and tag in mats else None
    if it.get("color"):  # variant finish colour wins over the style's accent/category material
        from materials import build_pbr_material

        soft = t.startswith(("sofa", "rug")) or t == "ottoman"
        spec = {"color": it["color"], "roughness": 0.94 if soft else 0.6, "pattern": "boucle" if soft else "solid"}
        key = f"item_color_{it['color'].lstrip('#').lower()}_{spec['pattern']}"
        accent_mat = bpy.data.materials.get(key) or build_pbr_material(key, spec)

    if t == "kitchen_counter_through_wall" and not it.get("back_cabinets"):
        plinth, top = 0.10, 0.04
        front_mat = accent_mat or mats["kitchen_island_fronts"]
        # Working side on local -y (600 mm garden side), wall band in middle, 400 mm stool overhang on local +y
        body_d = max(0.60, d - 0.26)
        body_ly = -d / 2 + body_d / 2
        f.box(0, body_ly, 0.0, w - 0.08, body_d - 0.08, plinth, mats["metal_hardware"])
        f.box(0, body_ly, plinth, w - 0.02, body_d, h - plinth - top, front_mat, bevel=0.008)
        _add_cabinet_seams(f, -d / 2 + 0.004, plinth, h - plinth - top, mats, w_span=w - 0.02)
        f.box(0, 0, h - top, w, d, top, mats["kitchen_island_worktop"], bevel=0.008)
        _add_kitchen_features(f, mats, h, ly_center=-d / 2 + 0.30)

    elif t in ("kitchen_run", "kitchen_peninsula", "sink_unit", "hob_unit", "dishwasher") or (
        cat == "kitchen"
        and t not in ("kitchen_island", "kitchen_run_tall", "wall_cabinets", "oven_column")
        and h <= 1.0
        and f.z0 == 0
    ):
        plinth, top = 0.10, 0.04
        front_mat = accent_mat or (
            mats["kitchen_island_fronts"] if t == "kitchen_peninsula" else mats["kitchen_fronts"]
        )
        f.box(0, 0.03, 0.0, w - 0.02, d - 0.08, plinth, mats.get("kitchen_plinth", mats["metal_hardware"]))  # recessed
        f.box(0, 0.01, plinth, w, d - 0.02, h - plinth - top, front_mat, bevel=0.008)  # carcass/fronts
        _add_cabinet_seams(f, -d / 2 + 0.004, plinth, h - plinth - top, mats)
        top_mat = mats["kitchen_island_worktop"] if t == "kitchen_peninsula" else mats["kitchen_worktop"]
        f.box(0, 0, h - top, w, d, top, top_mat, bevel=0.008)
        if t == "kitchen_run" and "kitchen_backsplash" in mats:  # tiled band from worktop to wall-unit height
            z_wall = WALL_CABINET_Z0 - f.z0
            if z_wall > h + 0.1:
                f.box(0, d / 2 - 0.006, h, w, 0.012, z_wall - h, mats["kitchen_backsplash"])
        _add_kitchen_features(f, mats, h)

    elif t in ("kitchen_island", "kitchen_counter_through_wall") and it.get("back_cabinets"):
        # Cupboards on both long sides: front (cook-side, local -y) row full length, back rows per stretch
        plinth, top = 0.10, 0.04
        front_mat = accent_mat or mats["kitchen_island_fronts"]
        backs = it["back_cabinets"]
        back_d = max(float(b["depth"]) + float(b.get("offset", 0)) for b in backs) * MM
        front_d = max(0.30, d - back_d)
        carc_h = h - plinth - top
        fy = -d / 2 + front_d / 2
        f.box(0, fy + 0.04, 0.0, w - 0.08, front_d - 0.08, plinth, mats["metal_hardware"])
        f.box(0, fy, plinth, w - 0.02, front_d, carc_h, front_mat, bevel=0.008)
        _add_cabinet_seams(f, -d / 2 - 0.001, plinth, carc_h, mats, w_span=w - 0.02)
        _add_built_in_ovens(f, mats, plinth, under_counter=h - top)
        y_back0 = -d / 2 + front_d  # back face of the front row
        for b in backs:
            x0, x1 = float(b["start"]) * MM, float(b["end"]) * MM
            bd = float(b["depth"]) * MM
            bo = float(b.get("offset", 0)) * MM
            bw = x1 - x0
            if bw <= 0.05 or bd <= 0.05:
                continue
            lx = -w / 2 + (x0 + x1) / 2
            by = y_back0 + bo + bd / 2
            f.box(lx, by - 0.04, 0.0, bw - 0.02, bd - 0.08, plinth, mats["metal_hardware"])
            f.box(lx, by, plinth, bw - 0.004, bd, carc_h, front_mat, bevel=0.006)
            for sx in _back_seams(it, b, bw):  # door seams on the back face
                f.box(lx + bw / 2 - sx, y_back0 + bo + bd + 0.001, plinth, 0.005, 0.008, carc_h,
                      mats["metal_hardware"])  # fmt: skip
        f.box(0, 0, h - top, w, d, top, mats["kitchen_island_worktop"], bevel=0.008)
        _add_kitchen_features(f, mats, h)

    elif t == "kitchen_island":
        plinth, top = 0.10, 0.04
        front_mat = accent_mat or mats["kitchen_island_fronts"]
        # Base carcass recessed on seating side (+y) for knee overhang
        body_d = max(0.56, d - 0.26)
        body_ly = -d / 2 + body_d / 2
        f.box(0, body_ly, 0.0, w - 0.08, body_d - 0.08, plinth, mats["metal_hardware"])
        f.box(0, body_ly, plinth, w - 0.02, body_d, h - plinth - top, front_mat, bevel=0.008)
        _add_cabinet_seams(f, -d / 2 + 0.004, plinth, h - plinth - top, mats, w_span=w - 0.02)
        f.box(0, 0, h - top, w, d, top, mats["kitchen_island_worktop"], bevel=0.008)
        _add_kitchen_features(f, mats, h, ly_center=body_ly * 0.5)

    elif t in ("kitchen_run_tall", "oven_column", "fridge_tall", "fridge_american"):
        plinth = 0.10
        front_mat = accent_mat or mats["kitchen_fronts"]
        f.box(0, 0.03, 0.0, w - 0.02, d - 0.08, plinth, mats.get("kitchen_plinth", mats["metal_hardware"]))
        f.box(0, 0, plinth, w, d, h - plinth, front_mat, bevel=0.006)
        _add_cabinet_seams(f, -d / 2 - 0.001, plinth, h - plinth, mats)
        _add_built_in_ovens(f, mats, plinth)

    elif t == "wall_cabinets":
        front_mat = accent_mat or mats.get("kitchen_wall_fronts", mats["kitchen_fronts"])
        f.box(0, 0, 0.0, w, d, h, front_mat, bevel=0.006)
        _add_cabinet_seams(f, -d / 2 - 0.001, 0.0, h, mats)

    elif t == "bar_stool":
        # 4 slender bronze/black legs + footrest ring + warm oak round seat
        leg_r = min(w, d) * 0.38
        for sx in (-1, 1):
            for sy in (-1, 1):
                f.cyl(sx * leg_r, sy * leg_r, 0.0, 0.024, 0.024, h - 0.05, mats["metal_hardware"], segments=12)
        f.box(0, 0, 0.24, leg_r * 2.0, leg_r * 2.0, 0.018, mats["metal_hardware"])
        f.cyl(0, 0, h - 0.05, w * 0.92, d * 0.92, 0.05, accent_mat or mats["dining_wood"], segments=28)

    elif t == "desk_chair":
        _desk_chair_styled(f, accent_mat or mats["dining_chairs"], mats["metal_hardware"])

    elif t == "sofa_fat_joe":
        fab = mats[tag] if tag and tag in mats else velvet_material(it.get("color"))
        build_fat_joe(f, it.get("l_leg", 1000) * MM, fab, mats["metal_hardware"],
                      throws=(mats["accent_primary"], mats["accent_secondary"]))  # fmt: skip

    elif t in ("sofa_fat_joe_right", "sofa_fat_joe_u"):
        fab = mats[tag] if tag and tag in mats else velvet_material(it.get("color"))
        build_fat_joe_chaises(f, fab, mats["metal_hardware"], left=t == "sofa_fat_joe_u", right=True)

    elif t == "sofa_l_rose_velvet":  # owner photo pick: dusty-rose velvet L with low rails (build_rose_l)
        fab = mats[tag] if tag and tag in mats else velvet_material(it.get("color") or ROSE_VELVET_COLOUR)
        build_rose_l(f, fab, mats["metal_hardware"], mats["dining_wood"], gold=chenille_material(ROSE_GOLD_COLOUR))

    elif t == "armchair_luca":
        fab = mats[tag] if tag and tag in mats else chenille_material(it.get("color"))
        build_luca(f, fab, mats["metal_hardware"])

    elif t == "armchair_evani":
        fab = mats[tag] if tag and tag in mats else chenille_material(it.get("color") or EVANI_COLOUR)
        build_evani(f, fab, chrome_material(), canvas_material())

    elif t == "armchair_plump":
        fab = mats[tag] if tag and tag in mats else velvet_material(it.get("color") or PLUMP_COLOUR)
        build_plump(f, fab)

    elif t == "armchair_mani":  # product colour (natural-white faux fur) wins over the style's upholstery tag
        fur, tufts = mani_materials()
        build_mani(f, fur, tufts, chrome_material())

    elif t == "dining_table_organic":  # owner's lacquered pebble table (build_organic_table) + 3 + 3 + 1 + 1 chairs
        lacquer = accent_mat or lacquer_material()
        build_organic_table(f, lacquer)
        for lx, ly, yaw, accent in table_chair_slots(it, w * 1000, d * 1000):
            _dining_chair_styled(f, lx, ly, yaw, mats["accent_primary"] if accent else mats["dining_chairs"], lacquer)

    elif t in ("sofa_l", "sofa_chaise_l") or it.get("l_leg"):
        _sofa_l_styled(
            f, it.get("l_leg", 950) * MM, accent_mat or mats["sofa_fabric"], mats, chaise=t == "sofa_chaise_l"
        )

    elif t == "ottoman":
        f.box(0, 0, 0.0, w * 0.9, d * 0.9, 0.05, mats["metal_hardware"], bevel=0.01)
        f.box(0, 0, 0.05, w, d, h - 0.05, accent_mat or mats["sofa_fabric"], bevel=0.06)

    elif t.startswith("sofa") or t == "armchair":
        fab = accent_mat or mats["sofa_fabric"]
        leg_h = 0.11
        seat_h = 0.43
        arm = min(0.18, w * 0.16)
        back = min(0.24, d * 0.26)
        if t == "sofa_corner":
            # Build genuine L-shape inside bounding box: main run along +y back, chaise on +x side!
            main_d = min(0.96, d * 0.56)
            main_ly = d / 2 - main_d / 2
            chaise_w = min(0.98, w * 0.36)
            chaise_lx = w / 2 - chaise_w / 2
            # Legs strictly under the L-shaped body (none in the empty front-left corner)
            for sx, sy in [
                (-w / 2 + 0.10, d / 2 - 0.10),
                (-w / 2 + 0.10, d / 2 - main_d + 0.10),
                (w / 2 - 0.10, d / 2 - 0.10),
                (w / 2 - 0.10, -d / 2 + 0.10),
                (w / 2 - chaise_w + 0.10, -d / 2 + 0.10),
            ]:
                f.cyl(sx, sy, 0.0, 0.04, 0.04, leg_h, mats["dining_wood"], segments=12)
            # Base frames (disjoint at the corner to avoid coplanar z-fighting)
            base_top = leg_h + 0.14
            f.box(-chaise_w / 2, main_ly, leg_h, w - chaise_w, main_d, 0.14, fab, bevel=0.03)
            f.box(chaise_lx, 0, leg_h, chaise_w, d, 0.14, fab, bevel=0.03)
            # Seat cushions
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
            # Chaise forward cushion (stops cleanly at the main-run front edge)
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
            # Backrest + arms (rest on top of the base frame; arms stop before the backrest)
            f.box(0, d / 2 - back / 2, base_top, w, back, h - base_top, fab, bevel=0.06)
            f.box(-w / 2 + arm / 2, seat_ly, base_top, arm, main_d - back, 0.62 - base_top, fab, bevel=0.05)
            f.box(w / 2 - arm / 2, seat_ly, base_top, arm, main_d - back, 0.62 - base_top, fab, bevel=0.05)
            # Playful throw pillows (GLB pair if the style binds `sofa_pillows`)
            if _glb_pillow(f, -w / 2 + arm + 0.36, d / 2 - back - 0.20, seat_h):
                return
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
            for sgn in (1,) if t == "sofa_chaise_end" else (-1, 1):  # chaise end: outer arm only
                f.box(sgn * (w / 2 - arm / 2), 0.0, leg_h, arm, d, 0.62 - leg_h, fab, bevel=0.05)
            if t != "armchair" and _glb_pillow(f, -w / 2 + arm + 0.36, d / 2 - back - 0.20, seat_h):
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

    elif t.startswith("dining_table"):
        wood = accent_mat or mats["dining_wood"]
        chair_mat = mats["dining_chairs"]
        is_oval = t == "dining_table_oval" or "oval" in it.get("name", "").lower()
        if t.startswith("dining_table_round"):
            f.cyl(0, 0, h - 0.04, w, d, 0.04, wood, segments=40)
            f.cyl(0, 0, 0.0, 0.22 if w >= 1.35 else 0.18, 0.22 if d >= 1.35 else 0.18, h - 0.04, wood, segments=28)
            for lx, ly, yaw, accent in table_chair_slots(it, w * 1000, d * 1000):
                _dining_chair_styled(f, lx, ly, yaw, mats["accent_primary"] if accent else chair_mat, wood)
            return
        if is_oval:
            f.cyl(0, 0, h - 0.038, w, d, 0.038, wood, segments=44)
        else:
            f.box(0, 0, h - 0.038, w, d, 0.038, wood, bevel=0.012)
        for sx in (-1, 1):
            for sy in (-1, 1):
                f.cyl(sx * (w * 0.36), sy * (d * 0.34), 0.0, 0.055, 0.055, h - 0.038, wood, segments=14)
        for lx, ly, yaw, accent in table_chair_slots(it, w * 1000, d * 1000):
            _dining_chair_styled(f, lx, ly, yaw, mats["accent_primary"] if accent else chair_mat, wood)

    elif t == "dining_chair":  # the owner's Mondo 'Cubu'; a variant colour recolours its leather
        build_cubu(f, leather_material(it["color"]) if it.get("color") else _style_leather(), chrome_material())

    elif t in ("desk", "desk_160x80"):
        wood = accent_mat or mats["dining_wood"]
        f.box(0, 0, h - 0.035, w, d, 0.035, wood, bevel=0.008)
        for sx in (-w / 2 + 0.06, w / 2 - 0.06):
            for sy in (-d / 2 + 0.06, d / 2 - 0.06):
                f.cyl(sx, sy, 0.0, 0.035, 0.035, h - 0.035, mats["metal_hardware"], segments=12)
        # (the desk's chair is its own item: desk_chair)
        # Minimal monitor / lamp touch
        f.box(0.0, d * 0.22, h, 0.52, 0.025, 0.34, mats["screen_dark"])
        f.cyl(w * 0.34, d * 0.22, h, 0.14, 0.14, 0.02, mats["accent_secondary"], segments=18)

    elif t == "coffee_table":
        wood = accent_mat or mats["dining_wood"]
        f.cyl(0, 0, h - 0.035, w, d, 0.035, wood, segments=36)
        for sx in (-w * 0.28, w * 0.28):
            for sy in (-d * 0.25, d * 0.25):
                f.cyl(sx, sy, 0.0, 0.04, 0.04, h - 0.035, wood, segments=12)
        # Playful ceramic bowl accent
        f.cyl(w * 0.15, 0.0, h, 0.22, 0.22, 0.08, mats["accent_primary"], segments=22)

    elif t == "tv_wall":  # flat panel on the wall, slim bracket behind it
        f.box(0, d / 2 - 0.015, h * 0.3, 0.30, 0.03, h * 0.4, mats["metal_hardware"])
        f.box(0, -0.01, 0.0, w, d - 0.03, h, mats["screen_dark"], bevel=0.004)

    elif t == "tv_unit":
        f.box(0, 0, 0.12, w, d, h - 0.12, mats["dining_wood"], bevel=0.008)
        for sx in (-w / 2 + 0.10, w / 2 - 0.10):
            for sy in (-d / 2 + 0.08, d / 2 - 0.08):
                f.cyl(sx, sy, 0.0, 0.03, 0.03, 0.12, mats["metal_hardware"], segments=12)
        tv_w = min(1.45, w * 0.8)
        f.box(0, d / 2 - 0.10, h + 0.05, tv_w, 0.035, 0.82, mats["screen_dark"])
        f.box(0, d / 2 - 0.10, h, 0.30, 0.14, 0.05, mats["metal_hardware"])

    elif t in ("rug", "rug_round"):
        # a textured style rug (tirol_main: the owner's shag photo, 2026-12-08) is every rug's finish; else the
        # variant colour / accent wins as for other items
        textured = (style.get("materials", {}).get("rug") or {}).get("pattern") == "image_tile"
        mat_r = mats["rug"] if textured else (accent_mat or mats["rug"])
        if t == "rug_round" or (abs(w - d) < 0.05 and "round" in it.get("name", "").lower()):
            ob = f.cyl(0, 0, 0.0, w, d, max(h, 0.012), mat_r, segments=64)
            ob.data.transform(Matrix.Diagonal((*ob.scale, 1.0)))  # real-size disc: object-mapped tiles stay true size
            ob.scale = (1.0, 1.0, 1.0)
        else:
            f.box(0, 0, 0.0, w, d, max(h, 0.012), mat_r, bevel=0.01)

    elif t == "pendant_light":
        shade_mat = accent_mat or mats["metal_hardware"]
        if w > d * 1.4:
            # Linear or twin pendant over an island
            for sx in (-w * 0.28, w * 0.28):
                f.cyl(sx, 0, h * 0.35, 0.014, 0.014, 0.65, mats["metal_hardware"], segments=10)
                f.cyl(sx, 0, 0.04, 0.28, 0.28, 0.18, shade_mat, segments=28)
                f.sphere(sx, 0, 0.0, 0.12, 0.12, 0.10, mats["bulb_glow"])
        else:
            # Sculptural dome pendant over a dining table
            f.cyl(0, 0, h * 0.4, 0.014, 0.014, 0.65, mats["metal_hardware"], segments=10)
            f.cyl(0, 0, 0.06, w * 0.92, d * 0.92, h * 0.55, shade_mat, segments=32)
            f.sphere(0, 0, 0.0, w * 0.32, d * 0.32, 0.12, mats["bulb_glow"])

    elif t == "curtain":  # linen panel stacked open on a ceiling rail (the item colour is the fabric's)
        build_curtain(f, linen_material(it.get("color")), mats["metal_hardware"])
    elif t == "styling":  # cushions, vases, books …: scripts/blender/decor_props.py
        import decor_props  # (imports this module)

        decor_props.build_item(it, coll)
    elif t == "wall_light":  # owner's pick: opal-glass pebble sconce
        build_wall_light(f, opal_glass_material())
    elif t == "floor_lamp":  # owner's pick: oxblood dome + twisted bobbin stem (a variant colour wins)
        build_floor_lamp(f, lamp_lacquer_material(it.get("color")), mats["bulb_glow"])

    elif t in ("plant", "plant_floor"):
        # Ceramic planter pot + organic clustered foliage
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
        # Wall bracket (local +y = wall), ceramic pot hanging from its tip, foliage spilling over and trailing down
        pot = min(w, d) * 0.6
        f.box(0, d / 4, h + 0.15, 0.025, d / 2, 0.025, mats["metal_hardware"], bevel=0.005)
        f.box(0, d / 2 - 0.01, h + 0.05, 0.06, 0.02, 0.16, mats["metal_hardware"], bevel=0.004)
        f.cyl(0, 0, h, 0.012, 0.012, 0.15, mats["metal_hardware"], segments=8)
        f.cyl(0, 0, h - 0.20, pot, pot, 0.20, mats["walls"], segments=24)
        leaf, rim = random.Random(it["id"]), h - 0.02
        for k in range(46):  # crown: overlapping leaves on and over the rim
            a, rr = k * 2.4, pot * 0.62 * math.sqrt((k + 0.5) / 46)
            f.sphere(rr * math.cos(a), rr * math.sin(a), rim - 0.05 * rr / pot + 0.05 * leaf.random(), 0.085, 0.06, 0.05,
                     mats["foliage"], segments=10)  # fmt: skip
        for k in range(9):  # strands from the rim down past the pot: small leaves turned left and right of the stem
            a = 2 * math.pi * k / 9 + leaf.uniform(-0.2, 0.2)
            x, y = pot * 0.58 * math.cos(a), pot * 0.58 * math.sin(a)
            for n in range(int(rim * leaf.uniform(0.35, 0.95) / 0.026)):
                side = 0.022 * (-1) ** n
                f.sphere(x - side * math.sin(a) + leaf.uniform(-0.008, 0.008), y + side * math.cos(a) + leaf.uniform(-0.008, 0.008),
                         rim - 0.026 * (n + 1), 0.044, 0.044, 0.026, mats["foliage"], segments=8)  # fmt: skip

    elif t == "slat_screen":
        sw, pitch = SLAT_W * MM, SLAT_PITCH * MM
        n = max(2, round((w - sw) / pitch) + 1)
        step = (w - sw) / (n - 1)
        for k in range(n):
            f.box(-w / 2 + sw / 2 + k * step, 0, 0.0, sw, d, h, accent_mat or mats["walls"], bevel=0.003)

    elif t == "wall_art":
        from wall_art import build_art_item

        if build_art_item(it, coll, textured=True):  # a named artwork (owner's photo crop), frameless panel
            return
        f.box(0, 0, 0.0, w, d, h, mats["dining_wood"], bevel=0.005)
        f.box(0, -d * 0.35, 0.04, w - 0.08, d * 0.4, h - 0.08, accent_mat or mats["art"])

    elif t in ("shelving", "bookcase"):
        wood = accent_mat or mats["dining_wood"]
        # Open uprights + 5 shelves + playful decor/book blocks
        f.box(-w / 2 + 0.018, 0, 0, 0.032, d, h, wood)
        f.box(w / 2 - 0.018, 0, 0, 0.032, d, h, wood)
        n_sh = 5
        for k in range(n_sh):
            sz = 0.08 + (h - 0.12) * k / (n_sh - 1)
            f.box(0, 0, sz, w - 0.04, d - 0.01, 0.025, wood)

    elif t in ("wardrobe", "coat_cabinet"):
        front_mat = accent_mat or mats["storage_fronts"]
        f.box(0, 0.02, 0.0, w - 0.02, d - 0.06, 0.08, mats["baseboards"])
        f.box(0, 0, 0.08, w, d, h - 0.08, front_mat, bevel=0.006)
        _add_cabinet_seams(f, -d / 2 - 0.001, 0.08, h - 0.08, mats)

    elif t == "bench":
        wood = accent_mat or mats["dining_wood"]
        f.box(0, 0, h - 0.045, w, d, 0.045, wood, bevel=0.01)
        for sx in (-w / 2 + 0.08, w / 2 - 0.08):
            f.box(sx, 0, 0.0, 0.045, d - 0.06, h - 0.045, wood)

    elif t == "bench_cabinet":
        # Low built-in window-seat cabinet with drawers you can sit on:
        # recessed plinth + carcass + proud drawer fronts with shadow gaps & pulls + warm oak seat top + slim cushion.
        front_mat = accent_mat or mats["storage_fronts"]
        plinth = 0.06
        top_t = 0.035
        cush_t = 0.035
        body_h = max(0.18, h - plinth - top_t - cush_t)
        f.box(0, 0.02, 0.0, w - 0.02, d - 0.06, plinth, mats["baseboards"])
        f.box(0, 0.012, plinth, w, d - 0.024, body_h, front_mat, bevel=0.004)
        # Drawer bays across w (~60-65 cm each) with recessed dark gap + proud drawer faces + horizontal handles
        n_bays = max(2, round(w / 0.65))
        bay_w = w / n_bays
        for k in range(n_bays):
            cx = -w / 2 + (k + 0.5) * bay_w
            f.box(cx, -d / 2 + 0.011, plinth + 0.005, bay_w - 0.008, 0.020, body_h - 0.010, front_mat, bevel=0.004)
            # Sleek horizontal drawer pull near the top edge of each drawer front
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
        # Warm oak seat top + slim upholstered cushion so it clearly reads as a sit-on window seat
        seat_z = plinth + body_h
        f.box(0, -0.006, seat_z, w + 0.008, d + 0.012, top_t, mats["dining_wood"], bevel=0.008)
        f.box(0, 0.0, seat_z + top_t, w - 0.04, d - 0.04, cush_t, mats["sofa_fabric"], bevel=0.012)

    elif t == "toilet_bowl_wall_hung":  # bowl only; the koof behind it is a wall (flush plate on its face)
        f.cyl(0, 0, 0.22, w, d, 0.20, mats["ceramic_white"], segments=24)
        # Owner choice 2026-12-04: white flush plate (achterplaat / bedieningsplaat), proud of the koof face
        f.box(0, d / 2 - 0.005, 0.95, 0.25, 0.010, 0.17, mats["ceramic_white"], bevel=0.002)
        f.box(-0.037, d / 2 - 0.011, 0.9775, 0.105, 0.004, 0.115, mats["ceramic_white"], bevel=0.001)
        f.box(0.0585, d / 2 - 0.011, 0.9775, 0.062, 0.004, 0.115, mats["ceramic_white"], bevel=0.001)

    elif t == "toilet_wall_hung":
        f.box(0, d / 2 - 0.08, 0.0, w, 0.16, 1.10, mats["walls"])
        f.cyl(0, -0.06, 0.22, w * 0.85, d * 0.72, 0.20, mats["ceramic_white"], segments=24)

    elif t == "toilet_floor":
        cistern_d = min(0.18, d * 0.30)
        bowl_d = max(0.25, d - cistern_d)
        bowl_ly = -d / 2 + bowl_d / 2
        f.box(0, d / 2 - cistern_d / 2, 0.0, w, cistern_d, h, mats["ceramic_white"], bevel=0.012)
        f.cyl(0, bowl_ly + 0.03, 0.0, w * 0.60, bowl_d * 0.70, 0.24, mats["ceramic_white"], segments=24)
        f.cyl(0, bowl_ly, 0.24, w * 0.92, bowl_d, 0.17, mats["ceramic_white"], segments=24)

    elif t == "wall_tiles":  # tile layer on a wall face (style_tag picks the tile; default 50 mm grid, dark grout)
        tile_hex = (it.get("color") or "#EFE8DC").strip().lstrip("#").lower()
        f.box(0, 0, 0.0, w, d, h, _wc_material(f"wc_tiles_grid_50_{tile_hex}", {
            "color": f"#{tile_hex}", "pattern": "tile_grid", "tile_size_mm": 50, "grout_mm": 2.5,
            "grout_color": "#4A4038", "roughness": 0.22}))  # fmt: skip

    elif t == "wc_wall_cabinet":  # flush handleless doors on the koof, push-to-open; seams = shadow gaps
        front = accent_mat or mats["storage_fronts"]
        gap = _wc_material("wc_shadow_gap", {"color": "#2A2622", "roughness": 0.8})
        f.box(0, 0.002, 0.0, w, d - 0.004, h, front)
        f.box(0, -d / 2 - 0.0005, 0.0, w, 0.002, 0.003, gap)  # joint with the clad koof below
        if w > 1.2:  # three even doors on a wide wall
            for sx in (-w / 6, w / 6):
                f.box(sx, -d / 2 - 0.0005, 0.0, 0.003, 0.002, h, gap)
        else:  # two even doors
            f.box(0, -d / 2 - 0.0005, 0.0, 0.003, 0.002, h, gap)

    elif t == "hand_basin" and it.get("style_tag") == "walnut_vanity":
        # Reference photo 2026-12-10: small walnut cabinet under a white ceramic basin top, matte-black tap,
        # round matte-black-framed mirror above. Wall = local +y.
        walnut = _wc_material("wc_walnut", {"color": "#7A4E2D", "secondary_color": "#4E3019",
                                             "pattern": "oak_plank", "roughness": 0.5, "scale": 1.6})  # fmt: skip
        black = _wc_material("wc_matte_black", {"color": "#1B1A19", "roughness": 0.45, "metallic": 0.3})
        f.box(0, 0.0, 0.42, w - 0.01, d - 0.01, 0.38, walnut, bevel=0.004)  # floating cabinet, floor free
        f.box(0, -0.004, 0.80, w, d + 0.008, 0.06, mats["ceramic_white"], bevel=0.01)  # basin top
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
        f.cyl(w * 0.28, ty, 0.86, 0.026, 0.026, 0.17, black, segments=16)  # tap at the side, as in the photo
        f.box(w * 0.28 - 0.035, ty, 1.005, 0.07, 0.020, 0.020, black)
        _wc_round_mirror(f, d / 2 - 0.008, 1.10, 0.42, black)  # round mirror on the wall above

    elif t in ("washbasin", "washbasin_double", "hand_basin"):
        f.box(0, 0, 0.55, w, d, 0.28, mats["dining_wood"], bevel=0.008)
        f.box(0, 0, 0.83, w, d, 0.05, mats["ceramic_white"], bevel=0.01)
        # Brushed stainless steel (RVS) tap(s) on the back edge (wall side = local +y), spout towards the front
        for tx in (-w / 4, w / 4) if t == "washbasin_double" else (0.0,):
            ty = d / 2 - 0.045
            f.cyl(tx, ty, 0.88, 0.028, 0.028, 0.16, mats["rvs_fittings"], segments=16)
            f.box(tx, ty - 0.055, 1.02, 0.022, 0.11, 0.022, mats["rvs_fittings"])

    elif t == "bike_parking":
        # Minimalist bicycle silhouette (two wheels + slim frame + handlebar + saddle)
        wheel_d = 0.66
        wx = w * 0.31
        for sx in (-wx, wx):
            f.box(sx, 0.0, 0.0, wheel_d, 0.05, wheel_d, mats["metal_hardware"], bevel=0.02)
        f.box(0.0, 0.0, wheel_d * 0.48, wx * 1.9, 0.04, 0.045, mats["accent_secondary"])
        f.box(wx * 0.72, 0.0, wheel_d * 0.5, 0.04, 0.04, h - wheel_d * 0.52, mats["metal_hardware"])
        f.box(wx * 0.72, 0.0, h - 0.06, 0.045, min(0.54, d * 0.9), 0.04, mats["metal_hardware"])
        f.box(-wx * 0.25, 0.0, wheel_d * 0.5, 0.04, 0.04, 0.42, mats["metal_hardware"])
        f.box(-wx * 0.25, 0.0, wheel_d * 0.5 + 0.42, 0.24, 0.14, 0.05, mats["dining_wood"], bevel=0.01)

    else:
        # Clean styled fallback block
        mat_fb = accent_mat or mats["storage_fronts"]
        f.box(0, 0, 0.0, w, d, h, mat_fb, bevel=0.006)
