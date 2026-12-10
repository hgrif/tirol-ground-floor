"""wall_art items that name an artwork (`"art": "<set>/<piece>"`, assets/art/<set>/manifest.json).

The owner's colour-block group (scripts/make_wall_art.py) is frameless: monochrome fabric/leather-wrapped panels
(~30 mm deep, softly rounded edges) and discs, hung flush on the wall. Built here as a slab or a disc filling the item's
(w, d, h) box, back on the wall (local +y), front face at local -y UV-mapped to the piece's photo crop.
Styled renders texture the panel with the crop; the neutral model uses the piece's flat colour.
Runs inside Blender's bundled Python (bpy + mathutils + stdlib only); shared by furniture.py and build_model.py.
"""

from __future__ import annotations

import json
import math
from functools import cache
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix

ROOT = Path(__file__).resolve().parents[2]
EDGE_R = 0.004  # m: soft wrapped edge of a rectangular panel


@cache
def _manifest(set_name: str) -> dict:
    p = ROOT / "assets/art" / set_name / "manifest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def art_piece(it: dict) -> dict | None:
    """The manifest entry of the item's `art` ("<set>/<piece>"), or None (plain framed art)."""
    key = it.get("art")
    if not key or "/" not in key:
        return None
    set_name, pid = key.split("/", 1)
    return (_manifest(set_name).get("pieces") or {}).get(pid)


def _srgb_to_linear(hex_color: str) -> tuple[float, float, float]:
    hx = hex_color.lstrip("#")
    srgb = [int(hx[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb)


def piece_material(key: str, piece: dict, textured: bool) -> bpy.types.Material:
    """Matte wrapped-panel material: the photo crop on the UV map (textured) or the piece's flat colour."""
    name = f"art_{key.replace('/', '_')}_{'tex' if textured else 'flat'}"
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.82
    img_path = ROOT / piece.get("image", "")
    m.diffuse_color = (*_srgb_to_linear(piece.get("color", "#B0A090")), 1.0)
    if textured and img_path.is_file():
        uv = nt.nodes.new("ShaderNodeUVMap")
        uv.uv_map = "UVMap"
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(img_path), check_existing=True)
        tex.extension = "EXTEND"
        nt.links.new(uv.outputs["UV"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = m.diffuse_color
    return m


def _panel_mesh(name: str, w: float, d: float, h: float, round_: bool) -> bpy.types.Mesh:
    """Local mesh: x across (-w/2..w/2), y depth (-d/2..d/2), z up (0..h); UVs = front-view projection (x, z)."""
    bm = bmesh.new()
    if round_:
        bmesh.ops.create_cone(bm, cap_ends=True, segments=64, radius1=0.5, radius2=0.5, depth=1.0)
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"))
        bmesh.ops.scale(bm, vec=(w, d, h), verts=bm.verts)
    else:
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(w, d, h), verts=bm.verts)
        r = min(EDGE_R, 0.45 * min(w, d, h))
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=r, segments=2, affect="EDGES", clamp_overlap=True)
    bmesh.ops.translate(bm, vec=(0, 0, h / 2), verts=bm.verts)
    uv = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for loop in f.loops:
            co = loop.vert.co
            loop[uv].uv = (min(1.0, max(0.0, co.x / w + 0.5)), min(1.0, max(0.0, co.z / h)))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def build_art_item(it: dict, coll: bpy.types.Collection, textured: bool) -> bool:
    """Build a wall_art item that names a known artwork; False if it names none (caller builds a framed print)."""
    piece = art_piece(it)
    if piece is None:
        return False
    w, d, h = it["w"] / 1000, it["d"] / 1000, it["h"] / 1000
    name = f"{it['id']}_art"
    me = _panel_mesh(name, w, d, h, piece.get("shape") == "round")
    me.materials.append(piece_material(it["art"], piece, textured))
    ob = bpy.data.objects.new(name, me)
    ob.location = (it["center"][0] / 1000, it["center"][1] / 1000, it.get("z0", 0.0) / 1000)
    ob.rotation_euler = Euler((0.0, 0.0, math.radians(it.get("rotation_deg", 0.0))))
    coll.objects.link(ob)
    ob["item_id"] = it["id"]
    ob["item_type"] = it.get("type", "")
    ob["category"] = it.get("category", "")
    ob["art"] = it["art"]
    return True
