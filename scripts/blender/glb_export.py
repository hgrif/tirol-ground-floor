"""GLB export helpers: temporary UV-map wiring for world/wall/object image tiles, flat procedural colour fallback,
and clear-glass glTF JSON post-processing."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import bpy
from mathutils import Matrix

GLB_UV = "WorldXY"
GLB_UV_MAP = {"world": "WorldXY", "wall": "WallUV", "object": "ObjectXY"}
GLB_GLASS = {"baseColorFactor": [0.86, 0.93, 0.97, 0.14], "metallicFactor": 0.0, "roughnessFactor": 0.05}


def _upstream_nodes(sock) -> list:
    """All nodes feeding an input socket (each once)."""
    seen, todo, out = set(), [link.from_node for link in sock.links], []
    while todo:
        n = todo.pop()
        if n.name in seen:
            continue
        seen.add(n.name)
        out.append(n)
        for i in n.inputs:
            todo.extend(link.from_node for link in i.links)
    return out


def _material_image_coord_links(nt) -> list[tuple]:
    """Return ``(link, mode)`` pairs feeding any ``ShaderNodeTexImage`` wired to a Principled BSDF Base Color.

    ``mode`` is ``"wall"`` (``CombineXYZ`` <- ``SeparateXYZ`` <- ``NewGeometry.Position``),
    ``"world"`` (``NewGeometry.Position``), or ``"object"`` (``TexCoord.Object``).
    Procedural materials without an image texture on Base Color return ``[]``.
    """
    tex_nodes = []
    seen_tex: set[str] = set()
    for bsdf in nt.nodes:
        if bsdf.bl_idname != "ShaderNodeBsdfPrincipled":
            continue
        sock = bsdf.inputs["Base Color"]
        if not sock.is_linked:
            continue
        for node in _upstream_nodes(sock):
            if node.bl_idname == "ShaderNodeTexImage" and node.name not in seen_tex:
                seen_tex.add(node.name)
                tex_nodes.append(node)
    if not tex_nodes:
        return []

    found: list[tuple] = []
    seen_links: set[tuple[str, str, str, str]] = set()
    for tex in tex_nodes:
        vec = tex.inputs.get("Vector")
        if vec is None or not vec.is_linked:
            continue
        todo = list(vec.links)
        visited_nodes: set[str] = set()
        while todo:
            link = todo.pop()
            fn = link.from_node
            mode: str | None = None
            if fn.bl_idname == "ShaderNodeCombineXYZ":
                up = [n for inp in fn.inputs if inp.is_linked for n in _upstream_nodes(inp)]
                has_sep = any(n.bl_idname == "ShaderNodeSeparateXYZ" for n in up)
                has_pos = any(n.bl_idname == "ShaderNodeNewGeometry" for n in up)
                if has_sep and has_pos:
                    mode = "wall"
            elif fn.bl_idname == "ShaderNodeNewGeometry" and link.from_socket.name == "Position":
                mode = "world"
            elif fn.bl_idname == "ShaderNodeTexCoord" and link.from_socket.name == "Object":
                mode = "object"
            if mode is not None:
                lkey = (fn.name, link.from_socket.name, link.to_node.name, link.to_socket.name)
                if lkey not in seen_links:
                    seen_links.add(lkey)
                    found.append((link, mode))
                continue
            if fn.name in visited_nodes:
                continue
            visited_nodes.add(fn.name)
            for inp in fn.inputs:
                todo.extend(inp.links)
    return found


def _world_xy_uvs_for_export() -> list[tuple]:
    """Image tiles (materials._image_tile) are mapped by world position, wall (x+y, z), or object XY, which glTF
    cannot express. For the export only: give each mesh using such an image-textured material a dedicated per-mode
    UV map (WorldXY, WallUV, ObjectXY) and wire it into the tile mapping instead. Returns what restore_export_uvs()
    undoes."""
    swaps, mats = [], {}  # material name -> set of modes ("world" | "wall" | "object")
    for m in bpy.data.materials:
        if not (m.use_nodes and m.node_tree):
            continue
        nt = m.node_tree
        for link, mode in _material_image_coord_links(nt):
            uvn = nt.nodes.new("ShaderNodeUVMap")
            uvn.uv_map = GLB_UV_MAP[mode]
            to_socket, from_socket = link.to_socket, link.from_socket
            nt.links.remove(link)
            nt.links.new(uvn.outputs["UV"], to_socket)
            swaps.append((nt, uvn, from_socket, to_socket))
            mats.setdefault(m.name, set()).add(mode)
    added = []
    for ob in bpy.data.objects:
        if ob.type != "MESH":
            continue
        modes: set[str] = set()
        for slot in ob.material_slots:
            if slot.material and slot.material.name in mats:
                modes.update(mats[slot.material.name])
        if not modes:
            continue
        me = ob.data
        for mode in sorted(modes):
            uv_name = GLB_UV_MAP[mode]
            if uv_name in me.uv_layers:
                continue
            prev_name = me.uv_layers.active.name if me.uv_layers.active is not None else None
            uv = me.uv_layers.new(name=uv_name)
            mw = Matrix.Identity(4) if mode == "object" else ob.matrix_world
            for loop in me.loops:
                co = mw @ me.vertices[loop.vertex_index].co
                uv.data[loop.index].uv = (co.x + co.y, co.z) if mode == "wall" else (co.x, co.y)
            added.append((me, uv_name, prev_name))
    return [swaps, added]


def restore_export_uvs(state: list) -> None:
    swaps, added = state
    for nt, uvn, from_socket, to_socket in swaps:
        nt.links.new(from_socket, to_socket)
        nt.nodes.remove(uvn)
    for me, uv_name, prev_name in reversed(added):
        if uv_name in me.uv_layers:
            me.uv_layers.remove(me.uv_layers[uv_name])
        if prev_name is not None and prev_name in me.uv_layers:
            me.uv_layers.active = me.uv_layers[prev_name]


def _flat_colours_for_export() -> list[tuple]:
    """Unlink procedural Base Color chains (without image textures) and assign their mean constant colour for glTF."""
    swaps = []
    for m in bpy.data.materials:
        if not (m.use_nodes and m.node_tree):
            continue
        for bsdf in [n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"]:
            sock = bsdf.inputs["Base Color"]
            if not sock.is_linked:
                continue
            nodes = _upstream_nodes(sock)
            if any(n.bl_idname == "ShaderNodeTexImage" for n in nodes):
                continue
            cols = []
            for n in nodes:
                if n.bl_idname == "ShaderNodeMix" and getattr(n, "data_type", "") == "RGBA":
                    cols += [tuple(i.default_value[:3]) for i in n.inputs if i.type == "RGBA" and not i.is_linked]
                elif n.bl_idname == "ShaderNodeValToRGB":
                    cols += [tuple(e.color[:3]) for e in n.color_ramp.elements]
            rgb = tuple(sum(c[k] for c in cols) / len(cols) for k in range(3)) if cols else tuple(m.diffuse_color[:3])
            from_sockets = [link.from_socket for link in sock.links]
            old = tuple(sock.default_value)
            for link in list(sock.links):
                m.node_tree.links.remove(link)
            sock.default_value = (*rgb, 1.0)
            swaps.append((m.node_tree, sock, from_sockets, old))
    print(f"[build_model] glb: {len(swaps)} procedural base colour(s) flattened")
    return swaps


def restore_flat_colours(swaps: list[tuple]) -> None:
    for nt, sock, from_sockets, old in swaps:
        sock.default_value = old
        for fs in from_sockets:
            nt.links.new(fs, sock)


def _glb_clear_glass(path: Path) -> None:
    """Make window / partition glass see-through in the exported .glb by patching the glTF JSON chunk."""
    data = path.read_bytes()
    jlen = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20 : 20 + jlen])
    hit = 0
    for m in gltf.get("materials", []):
        name = m.get("name", "").lower()
        if "glass" in name and "hob" not in name:
            m["pbrMetallicRoughness"] = dict(GLB_GLASS)
            m["alphaMode"] = "BLEND"
            m["doubleSided"] = True
            hit += 1
    if not hit:
        return
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    rest = data[20 + jlen :]
    out = data[:12] + struct.pack("<I", len(js)) + data[16:20] + js + rest
    out = out[:8] + struct.pack("<I", len(out)) + out[12:]
    path.write_bytes(out)
    print(f"[build_model] glb: {hit} glass material(s) made see-through")


def export_glb(path: Path) -> None:
    lc = {c.name: c for c in bpy.context.view_layer.layer_collection.children}
    for name in ["WallsPlanCut", "WallsCutaway", "Ceilings"]:
        lc[name].exclude = True
    for o in bpy.data.objects:
        o.select_set(False)
    state = _world_xy_uvs_for_export()
    flat = _flat_colours_for_export()
    try:
        bpy.ops.export_scene.gltf(
            filepath=str(path),
            export_format="GLB",
            use_visible=True,
            export_cameras=True,
            export_lights=False,
            export_apply=True,
            export_yup=True,
        )
    finally:
        restore_flat_colours(flat)
        restore_export_uvs(state)
    _glb_clear_glass(path)
