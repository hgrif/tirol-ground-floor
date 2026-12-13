"""Wall opening cutouts, frames, glass panes, transoms, and door leaves for Blender builds."""

from __future__ import annotations

import math

import bmesh
import bpy
import materials as styled_materials
from _common import MM, apply_boolean, bbox2d, box, material, meshes_intersect, overlaps, poly_edges_with_inward
from mathutils import Euler


def opening_frame_material(hexc: str) -> bpy.types.Material:
    """Powder-coated steel in one opening's own frame colour (geometry.json openings[].frame_color, decor trials)."""
    key = f"frame_{hexc.lstrip('#').lower()}"
    return bpy.data.materials.get(key) or styled_materials.build_pbr_material(key, {"color": hexc, "roughness": 0.42})


def _opening_bar(o: dict, coll, name: str, u: float, v: float, zc: float, size, mat, kind: str):
    """Box in an opening's frame: u along the wall, v across it (towards the +v side), centred at height zc."""
    ang = o["angle_rad"]
    ca, sa = math.cos(ang), math.sin(ang)
    cx, cy = o["center"][0] * MM, o["center"][1] * MM
    ob = box(f"{o['id']}_{name}", (cx + u * ca - v * sa, cy + u * sa + v * ca, zc), size, ang, coll, mat)
    ob["kind"] = kind
    return ob


def _add_opening_frame(o: dict, coll, frame_mat, glass_mat) -> None:
    """Build architectural perimeter frame, mullions, and glass pane for windows and glazed garden doors."""
    z0, z1 = o["z0"] * MM, o["z1"] * MM
    cx, cy = o["center"][0] * MM, o["center"][1] * MM
    length = o["length"] * MM
    ang = o["angle_rad"]
    ca, sa = math.cos(ang), math.sin(ang)
    is_interior_partition = o.get("depth", 250.0) * MM < 0.16
    ft = 0.036 if is_interior_partition else 0.055  # slender steel profile for interior glass walls
    fd = min(0.08, max(0.055, o.get("depth", 100.0) * MM - 0.03)) if is_interior_partition else 0.095
    oid = o["id"]

    def _bar(suffix: str, u: float, zc: float, sx: float, sy: float, sz: float, mat):
        ob = box(f"{oid}_{suffix}", (cx + u * ca, cy + u * sa, zc), (sx, sy, sz), ang, coll, mat)
        ob["kind"] = "frame" if mat is frame_mat else "glass"
        return ob

    # Left & right jambs (between sill and head so corners never overlap in Cycles), head, sill/threshold
    jamb_h = max(z1 - z0 - 2 * ft, 0.02)
    _bar("jamb_l", -length / 2 + ft / 2, (z0 + z1) / 2, ft, fd, jamb_h, frame_mat)
    _bar("jamb_r", length / 2 - ft / 2, (z0 + z1) / 2, ft, fd, jamb_h, frame_mat)
    _bar("head", 0.0, z1 - ft / 2, length, fd, ft, frame_mat)
    _bar("sill", 0.0, z0 + ft / 2, length, fd + (0.04 if z0 > 0.1 else 0.0), ft, frame_mat)

    # Mullions on wide windows / double garden doors
    n_panes = 2 if o["kind"] in ("door_pair", "sliding_door") or length > 1.35 else 1
    if length > 2.2:
        n_panes = 3
    for k in range(1, n_panes):
        u = -length / 2 + length * k / n_panes
        _bar(f"mullion_{k}", u, (z0 + z1) / 2, ft * 0.85, fd * 0.85, z1 - z0 - 2 * ft, frame_mat)

    # Glass pane inside frame
    _bar("glass", 0.0, (z0 + z1) / 2, max(length - 2 * ft, 0.05), 0.018, max(z1 - z0 - 2 * ft, 0.05), glass_mat)


def _add_door_frame(o: dict, coll, frame_mat) -> None:
    """Build slim off-white jambs + head around an open interior glass-wall doorway (keeps sightline clear)."""
    z0, z1 = o["z0"] * MM, o["z1"] * MM
    cx, cy = o["center"][0] * MM, o["center"][1] * MM
    length = o["length"] * MM
    ang = o["angle_rad"]
    ca, sa = math.cos(ang), math.sin(ang)
    ft = 0.036
    fd = min(0.08, max(0.055, o.get("depth", 100.0) * MM - 0.03))
    oid = o["id"]

    def _bar(suffix: str, u: float, zc: float, sx: float, sy: float, sz: float):
        ob = box(f"{oid}_{suffix}", (cx + u * ca, cy + u * sa, zc), (sx, sy, sz), ang, coll, frame_mat)
        ob["kind"] = "frame"
        return ob

    jamb_h = max(z1 - z0 - ft, 0.02)
    _bar("jamb_l", -length / 2 + ft / 2, z0 + jamb_h / 2, ft, fd, jamb_h)
    _bar("jamb_r", length / 2 - ft / 2, z0 + jamb_h / 2, ft, fd, jamb_h)
    _bar("head", 0.0, z1 - ft / 2, length, fd, ft)


def _add_door_leaf(o: dict, coll, leaf_mat, handle_mat) -> None:
    """Closed solid door leaf (+ lever handle on both sides) in an interior door opening (opening.leaf == 'closed')."""
    z0, z1 = o["z0"] * MM, o["z1"] * MM
    cx, cy = o["center"][0] * MM, o["center"][1] * MM
    length = o["length"] * MM
    ang = o["angle_rad"]
    ca, sa = math.cos(ang), math.sin(ang)
    lt = 0.04  # leaf thickness
    gap = 0.004
    hinge_end = (o.get("swing") or {}).get("hinge", "start")
    along_pos = abs(ca) >= abs(sa) and ca > 0 or abs(ca) < abs(sa) and sa > 0
    u_hinge = -length / 2 if (hinge_end == "start") == along_pos else length / 2
    u_handle = -u_hinge * 0.78
    ft = 0.036  # jamb/head width of _add_door_frame
    leaf = box(f"{o['id']}_leaf", (cx, cy, (z0 + z1 - ft) / 2 + gap / 2),
               (length - 2 * (ft + gap), lt, z1 - z0 - ft - 2 * gap), ang, coll, leaf_mat)  # fmt: skip
    leaf["kind"] = "door_leaf"
    nx, ny = -sa, ca
    for side in (1, -1):
        off = side * (lt / 2 + 0.03)
        h = box(f"{o['id']}_handle_{'a' if side > 0 else 'b'}",
                (cx + u_handle * ca + nx * off, cy + u_handle * sa + ny * off, z0 + 1.05),
                (0.13, 0.02, 0.02), ang, coll, handle_mat)  # fmt: skip
        h["kind"] = "door_handle"


def _door_materials(smats: dict | None) -> dict:
    """Frame / leaf / handle materials for doors (styled palette if given, else plain diagnostic colours)."""
    s = smats or {}
    return {
        "frame": s.get("window_frames") or material("door_frame", (0.91, 0.89, 0.83), roughness=0.55),
        "leaf": s.get("front_door") or material("door_leaf", (0.20, 0.22, 0.23), roughness=0.45),
        "panel": material("door_leaf_panel", (0.15, 0.16, 0.17), roughness=0.5),
        "handle": s.get("metal_hardware") or material("door_handle", (0.70, 0.70, 0.72), roughness=0.25),
    }


def _add_exterior_door(o: dict, coll, mats: dict) -> None:
    """A normal (front/side) door in an exterior wall: frame (jambs + head) and a closed solid leaf with two raised
    panels, lever handles on both faces and a letter plate. Built for every exterior single door (all variants)."""
    z0, z1 = o["z0"] * MM, o["z1"] * MM
    length, depth = o["length"] * MM, o["depth"] * MM
    ft, fd = 0.068, min(0.114, depth * 0.45)  # frame profile (Dutch 'kozijn' ~67 x 114)
    lt = 0.054  # leaf thickness
    for name, u, zc, sx, sz in (
        ("jamb_l", -length / 2 + ft / 2, (z0 + z1) / 2, ft, z1 - z0),
        ("jamb_r", length / 2 - ft / 2, (z0 + z1) / 2, ft, z1 - z0),
        ("head", 0.0, z1 - ft / 2, length, ft),
        ("threshold", 0.0, z0 + 0.012, length, 0.024),
    ):
        _opening_bar(o, coll, name, u, 0.0, zc, (sx, fd + (0.04 if name == "threshold" else 0.0), sz),
                     mats["frame"], "frame")  # fmt: skip
    lw, lz0, lz1 = length - 2 * ft - 0.006, z0 + 0.027, z1 - ft - 0.003
    _opening_bar(o, coll, "leaf", 0.0, 0.0, (lz0 + lz1) / 2, (lw, lt, lz1 - lz0), mats["leaf"], "door_leaf")
    ph = (lz1 - lz0 - 0.45) / 2  # two raised panels per face
    for side in (-1, 1):
        for k, zc in enumerate((lz0 + 0.15 + ph / 2, lz1 - 0.15 - ph / 2)):
            _opening_bar(o, coll, f"panel_{'ab'[side > 0]}{k}", 0.0, side * (lt / 2 + 0.004), zc,
                         (lw - 0.24, 0.008, ph), mats["panel"], "door_leaf")  # fmt: skip
        hu = lw / 2 - 0.075  # lever on the lock side
        _opening_bar(o, coll, f"rose_{'ab'[side > 0]}", hu, side * (lt / 2 + 0.006), 1.05, (0.05, 0.012, 0.05),
                     mats["handle"], "door_handle")  # fmt: skip
        _opening_bar(o, coll, f"lever_{'ab'[side > 0]}", hu - 0.06, side * (lt / 2 + 0.05), 1.05,
                     (0.14, 0.022, 0.022), mats["handle"], "door_handle")  # fmt: skip
        _opening_bar(o, coll, f"lever_neck_{'ab'[side > 0]}", hu, side * (lt / 2 + 0.03), 1.05,
                     (0.022, 0.05, 0.022), mats["handle"], "door_handle")  # fmt: skip
        _opening_bar(o, coll, f"letterplate_{'ab'[side > 0]}", 0.0, side * (lt / 2 + 0.005), 0.98,
                     (0.32, 0.01, 0.06), mats["handle"], "door_handle")  # fmt: skip


def _add_glass_transom(o: dict, top: float, coll, frame_mat, glass_mat) -> None:
    """Glass above a door in a glass wall, from the door head up to the wall top (ceiling), so the glass wall closes
    above the door. Slim jambs + top rail when a frame material is given (styled)."""
    z1 = o["z1"] * MM
    if top - z1 < 0.01:
        return
    length = o["length"] * MM
    ft = 0.036
    fd = min(0.08, max(0.055, o.get("depth", 100.0) * MM - 0.03))
    if frame_mat is not None:
        for name, u, zc, sx, sz in (
            ("transom_jamb_l", -length / 2 + ft / 2, (z1 + top) / 2, ft, top - z1),
            ("transom_jamb_r", length / 2 - ft / 2, (z1 + top) / 2, ft, top - z1),
            ("transom_head", 0.0, top - ft / 2, length, ft),
        ):
            _opening_bar(o, coll, name, u, 0.0, zc, (sx, fd, sz), frame_mat, "frame")
    inset = ft if frame_mat is not None else 0.0
    zg0, zg1 = z1, top - inset
    if zg1 - zg0 > 0.005:
        _opening_bar(o, coll, "transom_glass", 0.0, 0.0, (zg0 + zg1) / 2, (length - 2 * inset, 0.018, zg1 - zg0),
                     glass_mat, "glass")  # fmt: skip


def _add_glass_leaf(o: dict, coll, frame_mat, glass_mat, handle_mat) -> None:
    """Closed glass door leaf in a glass wall: glass pane in a slim frame (styled) with a vertical pull handle."""
    z0, z1 = o["z0"] * MM, o["z1"] * MM
    length = o["length"] * MM
    ft = 0.036 if frame_mat is not None else 0.0  # door-frame jambs/head (see _add_door_frame)
    lw, lz0, lz1 = length - 2 * ft - 0.006, z0 + 0.01, z1 - ft - 0.004
    if frame_mat is not None:
        st = 0.03  # leaf stiles / rails
        rail_w = max(lw - 2 * st, 0.02)
        for name, u, zc, sx, sz in (
            ("leaf_stile_l", -lw / 2 + st / 2, (lz0 + lz1) / 2, st, lz1 - lz0),
            ("leaf_stile_r", lw / 2 - st / 2, (lz0 + lz1) / 2, st, lz1 - lz0),
            ("leaf_rail_t", 0.0, lz1 - st / 2, rail_w, st),
            ("leaf_rail_b", 0.0, lz0 + st / 2, rail_w, st),
        ):
            _opening_bar(o, coll, name, u, 0.0, zc, (sx, 0.04, sz), frame_mat, "frame")
        lw, lz0, lz1 = lw - 2 * st, lz0 + st, lz1 - st
    _opening_bar(o, coll, "leaf_glass", 0.0, 0.0, (lz0 + lz1) / 2, (lw, 0.010, lz1 - lz0), glass_mat, "glass")
    if handle_mat is not None:
        for side in (-1, 1):
            _opening_bar(o, coll, f"pull_{'ab'[side > 0]}", lw / 2 - 0.06, side * 0.04, 1.05, (0.02, 0.02, 0.6),
                         handle_mat, "door_handle")  # fmt: skip


def _rounded_slab(o: dict, name: str, w: float, h: float, r: float, t: float, zc: float, coll, mat, kind: str,
                  segs: int = 10):  # fmt: skip
    """Rounded-rectangle slab in an opening's plane (w along the wall, h tall, t thick across it, corner radius r),
    centred on the opening at height zc. Built at real size (unscaled), so object-space textures keep their scale."""
    r = min(r, w / 2 - 1e-4, h / 2 - 1e-4)
    ring: list[tuple[float, float]] = []
    for cu, cz, a0 in ((w / 2 - r, h / 2 - r, 0.0), (-w / 2 + r, h / 2 - r, 90.0),
                       (-w / 2 + r, -h / 2 + r, 180.0), (w / 2 - r, -h / 2 + r, 270.0)):  # fmt: skip
        for k in range(segs + 1):
            a = math.radians(a0 + 90.0 * k / segs)
            ring.append((cu + r * math.cos(a), cz + r * math.sin(a)))
    bm = bmesh.new()
    front = [bm.verts.new((u, -t / 2, z)) for u, z in ring]
    back = [bm.verts.new((u, t / 2, z)) for u, z in ring]
    bm.faces.new(front)
    bm.faces.new(list(reversed(back)))
    n = len(ring)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((front[j], front[i], back[i], back[j]))
    bm.normal_update()
    me = bpy.data.meshes.new(f"{o['id']}_{name}")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(f"{o['id']}_{name}", me)
    ob.location = (o["center"][0] * MM, o["center"][1] * MM, zc)
    ob.rotation_euler = Euler((0, 0, o["angle_rad"]))
    coll.objects.link(ob)
    if mat:
        me.materials.append(mat)
    ob["kind"] = kind
    return ob


def _add_fluted_oak_door(o: dict, coll, oak_mat, glass_mat, pull_mat) -> None:
    """Interior door 'fluted_oak' (owner reference photo 2026-12-10): oak lining over the full wall depth, flush
    oak-veneer leaf with a tall rounded-rectangle reeded glass vision panel (~68 % of the leaf width, ~80 % of its
    height, centred), and a black square pull block on the lock edge, both faces."""
    z0, z1 = o["z0"] * MM, o["z1"] * MM
    length = o["length"] * MM
    ang = o["angle_rad"]
    ca, sa = math.cos(ang), math.sin(ang)
    ft = 0.045  # lining (jamb/head) face width
    fd = o.get("depth", 100.0) * MM + 0.012  # lining runs through the wall, a little proud of both faces
    for name, u, zc, sx, sz in (
        ("jamb_l", -length / 2 + ft / 2, (z0 + z1) / 2, ft, z1 - z0),
        ("jamb_r", length / 2 - ft / 2, (z0 + z1) / 2, ft, z1 - z0),
        ("head", 0.0, z1 - ft / 2, length, ft),
    ):
        _opening_bar(o, coll, name, u, 0.0, zc, (sx, fd, sz), oak_mat, "frame")
    lt, gap = 0.04, 0.004
    lw, lz0, lz1 = length - 2 * (ft + gap), z0 + 0.008, z1 - ft - gap
    lh = lz1 - lz0
    leaf = _opening_bar(o, coll, "leaf", 0.0, 0.0, (lz0 + lz1) / 2, (lw, lt, lh), oak_mat, "door_leaf")
    pw, top_m, bot_m = lw * 0.68, lh * 0.095, lh * 0.11
    ph = lh - top_m - bot_m
    pz = lz0 + bot_m + ph / 2
    rad = pw * 0.17
    cutter = _rounded_slab(o, "panel_cut", pw, ph, rad, lt + 0.02, pz, coll, None, "cutter")
    bpy.context.view_layer.update()
    apply_boolean(leaf, cutter)
    bpy.data.objects.remove(cutter, do_unlink=True)
    _rounded_slab(o, "leaf_glass", pw, ph, rad, 0.008, pz, coll, glass_mat, "glass")
    hinge_end = (o.get("swing") or {}).get("hinge", "start")
    along_pos = abs(ca) >= abs(sa) and ca > 0 or abs(ca) < abs(sa) and sa > 0
    lock_sign = 1.0 if (hinge_end == "start") == along_pos else -1.0  # lock edge = opposite the hinge
    hu = lock_sign * (lw / 2 - 0.03)
    for side in (-1, 1):
        _opening_bar(o, coll, f"pull_{'ab'[side > 0]}", hu, side * (lt / 2 + 0.018), lz0 + 1.02,
                     (0.05, 0.036, 0.065), pull_mat, "door_handle")  # fmt: skip


def _add_cabinet_door_leaf(o: dict, coll, front_mat, plinth_mat, seam_mat) -> None:
    """Flush full-height cabinet-style door panel (opening.leaf == 'cabinet') matching adjacent wardrobe fronts."""
    z0, z1 = o["z0"] * MM, o["z1"] * MM
    length = o["length"] * MM
    lt = min(0.04, max(0.02, (o.get("depth", 60.0) - 40.0) * MM))
    plinth_h = min(0.08, max(0.0, z1 - z0))
    if plinth_h > 0.0:
        _opening_bar(o, coll, "cabinet_plinth", 0.0, 0.0, z0 + plinth_h / 2, (length, lt, plinth_h), plinth_mat,
                     "door_leaf")  # fmt: skip
    panel_h = z1 - (z0 + plinth_h)
    if panel_h > 0.005:
        zc = z0 + plinth_h + panel_h / 2
        _opening_bar(o, coll, "cabinet_panel", 0.0, 0.0, zc, (max(length - 0.006, 0.02), lt, panel_h), front_mat,
                     "door_leaf")  # fmt: skip
        for suffix, u in (("cabinet_seam_l", -length / 2 + 0.002), ("cabinet_seam_r", length / 2 - 0.002)):
            _opening_bar(o, coll, suffix, u, 0.0, zc, (0.004, lt + 0.004, panel_h), seam_mat, "door_leaf")


def build_openings(
    geo: dict,
    walls: list,
    cols: dict,
    smats: dict,
    styled: bool,
    ceiling_t: float,
    item_mat_fn,
    report: dict,
) -> bpy.types.Material:
    """Cut all openings into intersecting walls and populate frames, glass panes, transoms, and door leaves.

    Returns the glass material used (reused by rooflights).
    """
    glass = smats["glass"] if styled else material("glass", (0.65, 0.82, 0.95), roughness=0.05, alpha=0.35)
    cutters = []
    for o in geo["openings"]:
        z0, z1 = o["z0"] * MM, o["z1"] * MM
        z0c = z0 - 0.05 if o["z0"] <= 0 else z0  # avoid coplanar faces with the wall bottom
        cx, cy = o["center"][0] * MM, o["center"][1] * MM
        cut = box(
            o["id"],
            (cx, cy, (z0c + z1) / 2),
            (o["length"] * MM, o["depth"] * MM, z1 - z0c),
            o["angle_rad"],
            cols["Openings"],
        )
        cut["kind"] = o["kind"]
        cut.display_type = "WIRE"
        cut.hide_render = True
        cutters.append((o, cut, cx, cy, z0, z1))
    bpy.context.view_layer.update()
    wall_bboxes = {w: bbox2d(w) for w in walls}
    hits = {}
    for o, cut, *_ in cutters:
        cb = bbox2d(cut)
        hits[o["id"]] = [w for w in walls if overlaps(wall_bboxes[w], cb) and meshes_intersect(w, cut)]
    # glass walls: interior partitions with floor-to-ceiling glazing (a window opening with z0 = 0). Every opening in
    # such a wall runs up to the wall top, so the glass (or a glass transom over a door) closes up to the ceiling.
    glass_walls = {
        w.name
        for o, *_ in cutters
        if o["kind"] == "window" and o["z0"] <= 0 and o.get("depth", 250.0) < 160
        for w in hits[o["id"]]
        if w.get("wall_type") == "partition"
    }
    door_mats = _door_materials(smats if styled else None)
    for o, cut, cx, cy, z0, z1 in cutters:
        hit = hits[o["id"]]
        frame = smats["window_frames"] if styled else None
        if styled and o.get("frame_color"):  # decor trial: coloured steel frames on single openings
            frame = opening_frame_material(o["frame_color"])
        if not hit:
            report["warnings"].append(f"opening {o['id']} intersects no wall")
        in_glass_wall = bool(hit) and all(w.name in glass_walls for w in hit)
        top = z1
        if in_glass_wall:  # stretch the cutter through the wall top (incl. the ceiling-slab extension)
            top = max(z1, min(w["height_m"] for w in hit))
            z0c = z0 - 0.05 if o["z0"] <= 0 else z0
            z_hi = top + ceiling_t + 0.01
            cut.location.z, cut.scale.z = (z0c + z_hi) / 2, z_hi - z0c
            bpy.context.view_layer.update()
        for w in hit:
            apply_boolean(w, cut)
        cut.hide_set(True)  # keep the cutter in the .blend (Alt+H to show) but out of the .glb / renders
        if in_glass_wall and o["kind"] != "window":  # door/opening in a glass wall: glass transom up to the top
            _add_glass_transom(o, top, cols["Openings"], frame, glass)
        if in_glass_wall and o["kind"] == "window":
            o = {**o, "z1": top / MM}
            z1 = top
        leaf = o.get("leaf") if o["kind"] == "door" else None
        if leaf == "closed":
            _add_door_frame(o, cols["Openings"], door_mats["frame"])
            _add_door_leaf(o, cols["Openings"], door_mats["frame"], door_mats["handle"])
        elif leaf == "glass":
            if styled:
                _add_door_frame(o, cols["Openings"], frame)
                _add_glass_leaf(o, cols["Openings"], frame, glass, door_mats["handle"])
            else:
                _add_door_frame(o, cols["Openings"], door_mats["frame"])
                _add_glass_leaf(o, cols["Openings"], None, glass, None)
        elif leaf == "fluted_oak":
            if styled:
                oak, fglass, pull = smats["door_oak"], smats["fluted_glass"], smats["door_pull"]
            else:
                oak = item_mat_fn("_door_oak", (0.56, 0.33, 0.16), roughness=0.5)
                fglass = material("fluted_glass", (0.80, 0.86, 0.90), roughness=0.2, alpha=0.6)
                pull = item_mat_fn("_dark", (0.12, 0.12, 0.13), roughness=0.4)
            _add_fluted_oak_door(o, cols["Openings"], oak, fglass, pull)
        elif leaf == "cabinet":
            if styled:
                front_mat, plinth_mat, seam_mat = smats["storage_fronts"], smats["baseboards"], smats["metal_hardware"]
            else:
                front_mat = item_mat_fn("storage")
                plinth_mat = material("cabinet_door_plinth", (0.85, 0.83, 0.80), roughness=0.6)
                seam_mat = item_mat_fn("_dark", (0.12, 0.12, 0.13), roughness=0.4)
            _add_cabinet_door_leaf(o, cols["Openings"], front_mat, plinth_mat, seam_mat)
        elif o["kind"] == "door" and o.get("depth", 250.0) >= 200:  # exterior door: frame + closed solid leaf
            _add_exterior_door(o, cols["Openings"], door_mats)
        elif styled and o["kind"] in ("window", "door_pair", "sliding_door"):
            _add_opening_frame(o, cols["Openings"], frame, glass)
        elif styled and o["kind"] == "door" and in_glass_wall:  # fallback; glass-wall doors carry leaf "glass"
            _add_door_frame(o, cols["Openings"], frame)
            _add_glass_leaf(o, cols["Openings"], frame, glass, door_mats["handle"])
        elif o["kind"] == "door" and in_glass_wall:  # diagnostic: glass leaf pane
            _add_glass_leaf(o, cols["Openings"], None, glass, None)
        elif o["kind"] == "window" or (o["kind"] in ("door_pair", "sliding_door") and o.get("leaf") == "glass"):
            # diagnostic thin glass pane in the middle of the wall (windows and glazed garden doors)
            pane = box(
                f"{o['id']}_glass",
                (cx, cy, (z0 + z1) / 2),
                (o["length"] * MM, 0.02, z1 - z0),
                o["angle_rad"],
                cols["Openings"],
                glass,
            )
            pane["kind"] = "glass"
        report.setdefault("cuts", {})[o["id"]] = [w.name for w in hit]
    return glass


def _add_ceiling_steps(rooms: list[dict], coll, mat, ceiling_t: float = 0.08) -> list:
    """Close open vertical steps between adjacent rooms with different ceiling heights."""
    step_t = 0.04
    end_ext = 0.16
    created = []
    room_edges = [(r, poly_edges_with_inward(r["polygon"])) for r in rooms]
    idx = 0
    for i in range(len(room_edges)):
        r1, e1s = room_edges[i]
        for j in range(i + 1, len(room_edges)):
            r2, e2s = room_edges[j]
            h1, h2 = float(r1["ceiling_height"]), float(r2["ceiling_height"])
            if abs(h1 - h2) <= 1.0:
                continue
            r_lo, e_lo, r_hi, e_hi = (r1, e1s, r2, e2s) if h1 < h2 else (r2, e2s, r1, e1s)
            z_lo = float(r_lo["ceiling_height"]) * MM + ceiling_t + 0.001
            z_hi = float(r_hi["ceiling_height"]) * MM + ceiling_t
            if z_hi <= z_lo:
                continue
            for a0, _a1, (tx, ty), (nx, ny), len_lo in e_lo:
                for b0, b1, (ux, uy), _bn, _len_hi in e_hi:
                    if abs(tx * uy - ty * ux) > 1e-2:
                        continue
                    perp = abs((b0[0] - a0[0]) * (-ty) + (b0[1] - a0[1]) * tx)
                    if perp > 0.03:
                        continue
                    s0 = (b0[0] - a0[0]) * tx + (b0[1] - a0[1]) * ty
                    s1 = (b1[0] - a0[0]) * tx + (b1[1] - a0[1]) * ty
                    ov0 = max(0.0, min(s0, s1))
                    ov1 = min(len_lo, max(s0, s1))
                    if ov1 - ov0 <= 0.05:
                        continue
                    p_lo = ov0 - end_ext
                    p_hi = ov1 + end_ext
                    mid_s = 0.5 * (p_lo + p_hi)
                    mx = a0[0] + mid_s * tx + (step_t / 2.0 + 0.001) * nx
                    my = a0[1] + mid_s * ty + (step_t / 2.0 + 0.001) * ny
                    idx += 1
                    ob = box(
                        f"CeilingStep_{r_lo['id']}_{r_hi['id']}_{idx}",
                        (mx, my, 0.5 * (z_lo + z_hi)),
                        (p_hi - p_lo, step_t, z_hi - z_lo),
                        math.atan2(ty, tx),
                        coll,
                        mat,
                    )
                    created.append(ob)
    return created


def _add_rooflight_kerb(rf_id: str, poly_mm: list, z_lo: float, z_hi: float, coll, mat) -> list:
    """Build vertical lightwell/kerb walls around a roof opening from ceiling soffit (z_lo) to skylight glass (z_hi)."""
    if z_hi <= z_lo + 0.01:
        return []
    kerb_t = 0.04
    created = []
    for k, (p0, _p1, (tx, ty), (nx, ny), length) in enumerate(poly_edges_with_inward(poly_mm)):
        mx = p0[0] + 0.5 * length * tx - (kerb_t / 2.0) * nx
        my = p0[1] + 0.5 * length * ty - (kerb_t / 2.0) * ny
        ob = box(
            f"{rf_id}_kerb_{k}",
            (mx, my, 0.5 * (z_lo + z_hi)),
            (length + 2.0 * kerb_t, kerb_t, z_hi - z_lo),
            math.atan2(ty, tx),
            coll,
            mat,
        )
        created.append(ob)
    return created
