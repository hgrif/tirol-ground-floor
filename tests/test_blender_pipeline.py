"""Regression tests for Blender pipeline, furniture/decor builders, catalog & wall-art scripts (bpy-free)."""

from __future__ import annotations

import importlib.util
import math
import sys
import types
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


# --------------------------------------------------------------------------- minimal fake bpy / mathutils harness
class _FakeSocket:
    def __init__(self, node, name: str, stype: str = "VALUE", default_value=0.0):
        self.node = node
        self.name = name
        self.type = stype
        self.default_value = default_value
        self.links: list[_FakeLink] = []

    @property
    def is_linked(self) -> bool:
        return bool(self.links)


class _FakeSockets(list):
    def __getitem__(self, key):
        if isinstance(key, int):
            return super().__getitem__(key)
        for s in self:
            if s.name == key:
                return s
        s = _FakeSocket(self._node, key)
        self.append(s)
        return s

    def get(self, key, default=None):
        for s in self:
            if s.name == key:
                return s
        return default

    def __contains__(self, key):
        return any(s.name == key for s in self)


class _FakeLink:
    def __init__(self, from_socket: _FakeSocket, to_socket: _FakeSocket):
        self.from_socket = from_socket
        self.to_socket = to_socket
        self.from_node = from_socket.node
        self.to_node = to_socket.node


class _FakeColorRampElement:
    def __init__(self, pos: float):
        self.position = pos
        self.color = (0.0, 0.0, 0.0, 1.0)


class _FakeColorRampElements(list):
    def new(self, pos: float):
        el = _FakeColorRampElement(pos)
        self.append(el)
        return el


class _FakeNode:
    def __init__(self, bl_idname: str, name: str):
        self.bl_idname = bl_idname
        self.name = name
        self.type = "BSDF_PRINCIPLED" if bl_idname == "ShaderNodeBsdfPrincipled" else bl_idname
        self.inputs = _FakeSockets()
        self.inputs._node = self
        self.outputs = _FakeSockets()
        self.outputs._node = self
        self.uv_map = ""
        self.data_type = ""
        self.operation = ""
        self.image = None
        self.extension = ""
        self.interpolation = ""
        self.wave_type = ""
        self.bands_direction = ""
        self.wave_profile = ""
        self.feature = ""
        self.offset = 0.0
        self.squash = 1.0
        self.clamp = False
        self.interpolation_type = ""
        self.color_ramp = types.SimpleNamespace(
            interpolation="LINEAR",
            elements=_FakeColorRampElements([_FakeColorRampElement(0.0), _FakeColorRampElement(1.0)]),
        )
        if bl_idname == "ShaderNodeBsdfPrincipled":
            for k, val in (
                ("Base Color", (0.8, 0.8, 0.8, 1.0)),
                ("Roughness", 0.5),
                ("Metallic", 0.0),
                ("Normal", (0.0, 0.0, 0.0)),
                ("Specular IOR Level", 0.5),
                ("Sheen Weight", 0.0),
                ("Sheen Roughness", 0.5),
                ("Sheen Tint", (1.0, 1.0, 1.0, 1.0)),
                ("Emission Color", (0.0, 0.0, 0.0, 1.0)),
                ("Emission Strength", 0.0),
                ("Transmission Weight", 0.0),
                ("IOR", 1.5),
            ):
                self.inputs.append(
                    _FakeSocket(self, k, "RGBA" if isinstance(val, tuple) and len(val) == 4 else "VALUE", val)
                )
            self.outputs.append(_FakeSocket(self, "BSDF"))
        elif bl_idname == "ShaderNodeMix":
            self.inputs.append(_FakeSocket(self, "Factor", "VALUE", 0.5))
            self.inputs.append(_FakeSocket(self, "A", "RGBA", (0.0, 0.0, 0.0, 1.0)))
            self.inputs.append(_FakeSocket(self, "B", "RGBA", (0.0, 0.0, 0.0, 1.0)))
            self.outputs.append(_FakeSocket(self, "Result", "RGBA", (0.0, 0.0, 0.0, 1.0)))
        elif bl_idname == "ShaderNodeOutputMaterial":
            self.inputs.append(_FakeSocket(self, "Surface"))
        elif bl_idname == "ShaderNodeMixShader":
            self.inputs.append(_FakeSocket(self, "Fac"))
            self.inputs.append(_FakeSocket(self, "Shader1"))
            self.inputs.append(_FakeSocket(self, "Shader2"))
            self.outputs.append(_FakeSocket(self, "Shader"))
        elif bl_idname == "ShaderNodeMath":
            self.inputs.append(_FakeSocket(self, "Value0"))
            self.inputs.append(_FakeSocket(self, "Value1"))
            self.outputs.append(_FakeSocket(self, "Value"))
        elif bl_idname == "ShaderNodeCombineXYZ":
            for axis in ("X", "Y", "Z"):
                self.inputs.append(_FakeSocket(self, axis))
            self.outputs.append(_FakeSocket(self, "Vector"))
        elif bl_idname == "ShaderNodeSeparateXYZ":
            self.inputs.append(_FakeSocket(self, "Vector"))
            for axis in ("X", "Y", "Z"):
                self.outputs.append(_FakeSocket(self, axis))
        elif bl_idname == "ShaderNodeNewGeometry":
            self.outputs.append(_FakeSocket(self, "Position"))
        elif bl_idname == "ShaderNodeTexCoord":
            self.outputs.append(_FakeSocket(self, "Object"))
            self.outputs.append(_FakeSocket(self, "Generated"))
        elif bl_idname == "ShaderNodeUVMap":
            self.outputs.append(_FakeSocket(self, "UV"))
        elif bl_idname == "ShaderNodeMapping":
            self.inputs.append(_FakeSocket(self, "Vector"))
            self.inputs.append(_FakeSocket(self, "Scale", default_value=(1.0, 1.0, 1.0)))
            self.inputs.append(_FakeSocket(self, "Rotation", default_value=(0.0, 0.0, 0.0)))
            self.outputs.append(_FakeSocket(self, "Vector"))
        elif bl_idname == "ShaderNodeTexImage":
            self.inputs.append(_FakeSocket(self, "Vector"))
            self.outputs.append(_FakeSocket(self, "Color", "RGBA"))
        elif bl_idname == "ShaderNodeBump":
            self.inputs.append(_FakeSocket(self, "Strength", default_value=1.0))
            self.inputs.append(_FakeSocket(self, "Distance", default_value=0.1))
            self.inputs.append(_FakeSocket(self, "Height"))
            self.outputs.append(_FakeSocket(self, "Normal"))
        else:
            for k in ("Vector", "Fac", "Value", "Scale", "Detail", "Roughness", "Distortion", "Color"):
                self.inputs.append(_FakeSocket(self, k))
            for k in ("Fac", "Color", "Distance", "Result", "BSDF", "Value", "Background"):
                self.outputs.append(_FakeSocket(self, k))


class _FakeNodes(list):
    def __init__(self):
        super().__init__()
        self._seq = 0

    def new(self, bl_idname: str) -> _FakeNode:
        self._seq += 1
        n = _FakeNode(bl_idname, f"{bl_idname}_{self._seq}")
        self.append(n)
        return n

    def get(self, name: str):
        for n in self:
            if n.name == name or (name == "Principled BSDF" and n.bl_idname == "ShaderNodeBsdfPrincipled"):
                return n
        return None

    def __getitem__(self, key):
        if isinstance(key, str):
            res = self.get(key)
            if res is None:
                raise KeyError(key)
            return res
        return super().__getitem__(key)

    def remove(self, node) -> None:
        super().remove(node)

    def clear(self) -> None:
        super().clear()


class _FakeLinks(list):
    def new(self, from_socket: _FakeSocket, to_socket: _FakeSocket) -> _FakeLink:
        # Remove existing link into same input socket (Blender single-input semantics)
        for old in list(to_socket.links):
            self.remove(old)
        link = _FakeLink(from_socket, to_socket)
        self.append(link)
        from_socket.links.append(link)
        to_socket.links.append(link)
        return link

    def remove(self, link: _FakeLink) -> None:
        if link in self:
            super().remove(link)
        if link in link.from_socket.links:
            link.from_socket.links.remove(link)
        if link in link.to_socket.links:
            link.to_socket.links.remove(link)


class _FakeNodeTree:
    def __init__(self):
        self.nodes = _FakeNodes()
        self.links = _FakeLinks()
        bsdf = self.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.name = "Principled BSDF"
        out = self.nodes.new("ShaderNodeOutputMaterial")
        out.name = "Material Output"
        self.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])


class _FakeMaterial:
    def __init__(self, name: str):
        self.name = name
        self.use_nodes = True
        self.diffuse_color = (0.8, 0.8, 0.8, 1.0)
        self.node_tree = _FakeNodeTree()
        self.surface_render_method = "DITHERED"
        self.cycles = types.SimpleNamespace(emission_sampling="AUTO")


class _FakeCollection(list):
    def new(self, name: str):
        base = name
        idx = 0
        existing = {m.name for m in self}
        while name in existing:
            idx += 1
            name = f"{base}.{idx:03d}"
        m = _FakeMaterial(name)
        self.append(m)
        return m

    def get(self, name: str):
        for m in self:
            if m.name == name:
                return m
        return None


class _FakeVec:
    def __init__(self, x: float, y: float, z: float = 0.0):
        self.x, self.y, self.z = float(x), float(y), float(z)

    def __iter__(self):
        yield self.x
        yield self.y
        yield self.z


class _FakeMat4:
    def __init__(self, tx: float = 0.0, ty: float = 0.0, tz: float = 0.0):
        self.t = (tx, ty, tz)

    @classmethod
    def Identity(cls, _n: int):
        return cls(0.0, 0.0, 0.0)

    def __matmul__(self, v: _FakeVec) -> _FakeVec:
        return _FakeVec(v.x + self.t[0], v.y + self.t[1], v.z + self.t[2])


class _FakeUVLayer:
    def __init__(self, name: str, n_loops: int):
        self.name = name
        self.data = [types.SimpleNamespace(uv=(0.0, 0.0)) for _ in range(n_loops)]


class _FakeUVLayers(list):
    def __init__(self, mesh):
        super().__init__()
        self._mesh = mesh
        self.active = None

    def new(self, name: str):
        layer = _FakeUVLayer(name, len(self._mesh.loops))
        self.append(layer)
        self.active = layer
        return layer

    def __contains__(self, name: str):
        return any(layer.name == name for layer in self)

    def __getitem__(self, key):
        if isinstance(key, str):
            for layer in self:
                if layer.name == key:
                    return layer
            raise KeyError(key)
        return super().__getitem__(key)

    def remove(self, layer):
        super().remove(layer)
        if self.active is layer:
            self.active = self[0] if self else None


class _FakeMesh:
    def __init__(self, verts: list[tuple[float, float, float]]):
        self.vertices = [types.SimpleNamespace(co=_FakeVec(*v)) for v in verts]
        self.loops = [types.SimpleNamespace(index=i, vertex_index=i) for i in range(len(verts))]
        self.uv_layers = _FakeUVLayers(self)
        self.materials: list = []


class _FakeObj:
    def __init__(self, name: str, mesh: _FakeMesh | None = None, mats: list | None = None, props: dict | None = None):
        self.name = name
        self.type = "MESH" if mesh is not None else "LIGHT"
        self.data = mesh
        self.material_slots = [types.SimpleNamespace(material=m) for m in (mats or [])]
        self.matrix_world = _FakeMat4()
        self.hide_render = False
        self.location = _FakeVec(0.0, 0.0, 0.0)
        self._props = dict(props or {})

    def get(self, key: str, default=None):
        return self._props.get(key, default)


def _install_fake_blender(monkeypatch):
    bpy = types.ModuleType("bpy")
    bpy.types = types.SimpleNamespace(
        Material=_FakeMaterial,
        Collection=object,
        Object=_FakeObj,
        Mesh=_FakeMesh,
        RenderSettings=types.SimpleNamespace(
            bl_rna=types.SimpleNamespace(
                properties={
                    "engine": types.SimpleNamespace(enum_items=[types.SimpleNamespace(identifier="BLENDER_EEVEE")])
                }
            )
        ),
    )
    bpy.data = types.SimpleNamespace(
        materials=_FakeCollection(),
        objects=[],
        images=types.SimpleNamespace(load=lambda p, check_existing=True: types.SimpleNamespace(name=Path(p).name)),
        linestyles=types.SimpleNamespace(new=lambda n: types.SimpleNamespace(color=(0, 0, 0), thickness=1.0)),
    )
    bpy.ops = types.SimpleNamespace(
        wm=types.SimpleNamespace(read_factory_settings=lambda use_empty=True: None),
        render=types.SimpleNamespace(render=lambda write_still=True: None),
    )
    bpy.context = types.SimpleNamespace(
        scene=types.SimpleNamespace(
            unit_settings=types.SimpleNamespace(system="", length_unit="", scale_length=1.0),
            render=types.SimpleNamespace(
                engine="BLENDER_WORKBENCH",
                resolution_x=960,
                resolution_y=640,
                resolution_percentage=100,
                use_freestyle=False,
                line_thickness=1.0,
                filepath="",
            ),
            view_settings=types.SimpleNamespace(view_transform="AgX"),
            display=types.SimpleNamespace(shading=types.SimpleNamespace(show_shadows=True)),
            cycles=types.SimpleNamespace(samples=32),
            eevee=types.SimpleNamespace(taa_render_samples=16),
            camera=None,
            world=None,
            objects=[],
            collection=types.SimpleNamespace(objects=types.SimpleNamespace(link=lambda o: None)),
        ),
        view_layer=types.SimpleNamespace(
            layer_collection=types.SimpleNamespace(children=[]),
            material_override=None,
            freestyle_settings=types.SimpleNamespace(use_culling=False, linesets=[], crease_angle=0.0),
        ),
    )
    bmesh = types.ModuleType("bmesh")
    mathutils = types.ModuleType("mathutils")
    mathutils.Euler = object
    mathutils.Matrix = _FakeMat4
    mathutils.Vector = _FakeVec
    bvhtree = types.ModuleType("mathutils.bvhtree")
    bvhtree.BVHTree = object

    monkeypatch.setitem(sys.modules, "bpy", bpy)
    monkeypatch.setitem(sys.modules, "bmesh", bmesh)
    monkeypatch.setitem(sys.modules, "mathutils", mathutils)
    monkeypatch.setitem(sys.modules, "mathutils.bvhtree", bvhtree)
    monkeypatch.syspath_prepend(str(ROOT / "scripts/blender"))
    # Ensure fresh imports of blender modules using our fake bpy
    for mod_name in (
        "_common",
        "materials",
        "furniture_kitchen",
        "furniture_seating",
        "furniture_sanitary",
        "furniture_storage",
        "furniture_people",
        "furniture",
        "decor_props",
        "openings",
        "stair_mesh",
        "scene_lighting",
        "glb_export",
        "passes",
        "build_model",
        "build_item_glbs",
        "items_rug_shag_pink",
        "render_catalog_decor",
        "garden_photo",
        "light_fittings",
        "wall_art",
        "shots",
    ):
        monkeypatch.delitem(sys.modules, mod_name, raising=False)
    return bpy


def _load_script(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------- A.1: materials.py
def test_materials_bump_threshold_and_no_leaked_glass(monkeypatch):
    bpy = _install_fake_blender(monkeypatch)
    materials = _load_script("materials", "scripts/blender/materials.py")

    for pat in ("brushed_metal", "veined_stone", "terrazzo"):
        m = materials.build_pbr_material(f"m_{pat}", {"color": "#888888", "pattern": pat})
        bumps = [n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeBump"]
        assert len(bumps) == 1, f"{pat} should attach a Bump node"

    # solid with bump_strength=0.05 -> 0.02 > 0.005 gets bump; bump_strength=0.01 -> 0.004 creates NO orphan noise
    m_solid_bump = materials.build_pbr_material(
        "m_solid_b", {"color": "#CCCCCC", "pattern": "solid", "bump_strength": 0.05}
    )
    assert any(n.bl_idname == "ShaderNodeBump" for n in m_solid_bump.node_tree.nodes)
    m_solid_flat = materials.build_pbr_material(
        "m_solid_f", {"color": "#CCCCCC", "pattern": "solid", "bump_strength": 0.01}
    )
    assert not any(n.bl_idname == "ShaderNodeTexNoise" for n in m_solid_flat.node_tree.nodes)
    assert not any(n.bl_idname == "ShaderNodeBump" for n in m_solid_flat.node_tree.nodes)

    # Glass pattern must not leak a throwaway material before calling architectural_glass
    before = len(bpy.data.materials)
    glass = materials.build_pbr_material("exact_glass", {"pattern": "glass"})
    assert len(bpy.data.materials) == before + 1
    assert glass.name == "exact_glass"


# --------------------------------------------------------------------------- A.2: build_model.py
def test_world_xy_uvs_wall_mapping_and_multi_material_restore(monkeypatch, tmp_path):
    bpy = _install_fake_blender(monkeypatch)
    materials = _load_script("materials", "scripts/blender/materials.py")
    build_model = _load_script("build_model", "scripts/blender/build_model.py")

    tex = tmp_path / "tile.png"
    Image.new("RGB", (8, 8), "#cccccc").save(tex)

    m_wall = materials.build_pbr_material(
        "style_kitchen_backsplash",
        {"color": "#FFFFFF", "pattern": "image_tile", "texture": str(tex), "tile_size_mm": 100, "mapping": "wall"},
    )
    m_world = materials.build_pbr_material(
        "style_floor",
        {"color": "#FFFFFF", "pattern": "image_tile", "texture": str(tex), "tile_size_mm": 600, "mapping": "world"},
    )
    m_obj = materials.build_pbr_material(
        "style_rug",
        {"color": "#FFFFFF", "pattern": "image_tile", "texture": str(tex), "tile_size_mm": 600, "mapping": "object"},
    )
    m_proc = materials.build_pbr_material("style_walls", {"color": "#F3EFE8", "pattern": "limewash"})

    mesh = _FakeMesh([(1.0, 2.0, 0.5), (1.0, 2.0, 1.5), (3.0, 2.0, 1.5)])
    ob = _FakeObj("multi_wall", mesh=mesh, mats=[m_wall, m_world, m_obj, m_proc])
    ob.matrix_world = _FakeMat4(10.0, 20.0, 0.0)
    bpy.data.objects.append(ob)

    # Procedural material link count before export
    proc_nodes_before = len(m_proc.node_tree.nodes)

    state = build_model._world_xy_uvs_for_export()
    try:
        # Procedural material must NOT be touched
        assert len(m_proc.node_tree.nodes) == proc_nodes_before
        assert not any(n.bl_idname == "ShaderNodeUVMap" for n in m_proc.node_tree.nodes)

        # Wall-mapped image tile gets WallUV = (world_x + world_y, world_z), bypassing CombineXYZ
        wall_uv_nodes = [n for n in m_wall.node_tree.nodes if n.bl_idname == "ShaderNodeUVMap"]
        assert len(wall_uv_nodes) == 1 and wall_uv_nodes[0].uv_map == "WallUV"
        assert "WallUV" in mesh.uv_layers
        assert "WorldXY" in mesh.uv_layers
        assert "ObjectXY" in mesh.uv_layers
        # Vertex 0 local (1,2,0.5) -> world (11,22,0.5) -> WallUV=(33.0, 0.5), WorldXY=(11.0, 22.0), ObjectXY=(1.0, 2.0)
        assert mesh.uv_layers["WallUV"].data[0].uv == pytest.approx((33.0, 0.5))
        assert mesh.uv_layers["WallUV"].data[1].uv == pytest.approx((33.0, 1.5))
        assert mesh.uv_layers["WorldXY"].data[0].uv == pytest.approx((11.0, 22.0))
        assert mesh.uv_layers["ObjectXY"].data[0].uv == pytest.approx((1.0, 2.0))
    finally:
        build_model.restore_export_uvs(state)

    # Restoration removes temporary UVMap nodes & UV layers cleanly
    for m in (m_wall, m_world, m_obj):
        assert not any(n.bl_idname == "ShaderNodeUVMap" for n in m.node_tree.nodes)
    assert len(mesh.uv_layers) == 0


def test_render_all_and_reset_scene_restore_state_on_error(monkeypatch, tmp_path):
    bpy = _install_fake_blender(monkeypatch)
    build_model = _load_script("build_model", "scripts/blender/build_model.py")

    # Populate module-level caches and verify reset_scene clears all three
    build_model._ITEM_MATS["k"] = object()
    build_model.styled_furniture._PERSON_MATS["p"] = object()
    build_model.styled_furniture._GLB_CACHE[("a", "b")] = object()
    build_model.reset_scene()
    assert build_model._ITEM_MATS == {}
    assert build_model.styled_furniture._PERSON_MATS == {}
    assert build_model.styled_furniture._GLB_CACHE == {}

    # Set up collections & layer collections with initial visibility flags
    lc_names = [
        "Walls",
        "WallsPlanCut",
        "WallsCutaway",
        "Ceilings",
        "Labels",
        "ScaleFigures",
        "Exterior",
        "Neighbours",
        "Fittings",
    ]
    lcs = [types.SimpleNamespace(name=n, exclude=n in ("WallsPlanCut", "WallsCutaway", "Ceilings")) for n in lc_names]
    bpy.context.view_layer.layer_collection.children = lcs
    lc_by_name = {c.name: c for c in lcs}

    glass = _FakeObj("glass_1", props={"kind": "glass"})
    fill = _FakeObj("fill_1", props={"interior_fill": True})
    label = _FakeObj("lab_1")
    label.location.z = 0.005
    cols = {
        "Openings": types.SimpleNamespace(objects=[glass]),
        "Lights": types.SimpleNamespace(objects=[fill]),
        "Labels": types.SimpleNamespace(objects=[label]),
    }
    cams = {"top_ortho": object(), "birdseye": object()}

    def _boom(write_still=True):
        raise RuntimeError("simulated render failure")

    bpy.ops.render.render = _boom
    with pytest.raises(RuntimeError, match="simulated render failure"):
        build_model.render_all(tmp_path, cams, cols, aspect_top=1.0, variant=True, only={"top_ortho"})

    # Every mutated flag must be restored by the finally block
    assert glass.hide_render is False
    assert fill.hide_render is False
    assert label.location.z == pytest.approx(0.005)
    assert bpy.context.scene.display.shading.show_shadows is True
    assert lc_by_name["Walls"].exclude is False
    assert lc_by_name["WallsPlanCut"].exclude is True
    assert lc_by_name["ScaleFigures"].exclude is False
    assert lc_by_name["Neighbours"].exclude is False
    assert lc_by_name["Fittings"].exclude is False


# --------------------------------------------------------------------------- A.3: furniture.py
def test_furniture_active_item_fixes(monkeypatch):
    _install_fake_blender(monkeypatch)
    _load_script("materials", "scripts/blender/materials.py")
    furniture = _load_script("furniture", "scripts/blender/furniture.py")

    recorded: list[tuple[str, tuple, object]] = []

    class _RecordingFrame:
        def __init__(self, it, _coll):
            self.it = it
            self.w = it["w"] / 1000.0
            self.d = it["d"] / 1000.0
            self.h = it["h"] / 1000.0
            self.z0 = it.get("z0", 0) / 1000.0
            self.coll = _coll

        def box(self, lx, ly, lz, sx, sy, sz, mat, **kw):
            recorded.append(("box", (lx, ly, lz, sx, sy, sz), mat))
            return _FakeObj("b")

        def cyl(self, lx, ly, lz, sx, sy, sz, mat, **kw):
            recorded.append(("cyl", (lx, ly, lz, sx, sy, sz), mat))
            return _FakeObj("c")

        def sphere(self, lx, ly, lz, sx, sy, sz, mat, **kw):
            recorded.append(("sphere", (lx, ly, lz, sx, sy, sz), mat))
            return _FakeObj("s")

    monkeypatch.setattr(furniture, "StyledItemFrame", _RecordingFrame)
    monkeypatch.setattr(furniture, "try_import_glb", lambda *a, **kw: False)
    monkeypatch.setattr(furniture, "_glb_pillow", lambda *a, **kw: False)
    mats = {
        k: _FakeMaterial(k)
        for k in (
            "walls",
            "ceramic_white",
            "storage_fronts",
            "sofa_fabric",
            "dining_wood",
            "accent_primary",
            "accent_secondary",
            "metal_hardware",
            "kitchen_fronts",
            "kitchen_worktop",
            "kitchen_island_fronts",
            "kitchen_island_worktop",
            "kitchen_plinth",
        )
    }

    # 1. wall_tiles with different hex colours must not share one material
    recorded.clear()
    furniture.build_styled_item(
        {"id": "t1", "type": "wall_tiles", "w": 1000, "d": 8, "h": 2000, "color": "#EFE8DC"}, None, mats, {}
    )
    furniture.build_styled_item(
        {"id": "t2", "type": "wall_tiles", "w": 1000, "d": 8, "h": 2000, "color": "#3A5C4B"}, None, mats, {}
    )
    assert recorded[0][2].name != recorded[1][2].name
    assert "efe8dc" in recorded[0][2].name and "3a5c4b" in recorded[1][2].name

    # 2. wc_wall_cabinet: w > 1.2 draws 2 vertical door seams (3 doors), not 3 seams (4 uneven doors)
    recorded.clear()
    furniture.build_styled_item(
        {"id": "wc_wide", "type": "wc_wall_cabinet", "w": 1500, "d": 150, "h": 950}, None, mats, {}
    )
    vert_seams = [dims[0] for kind, dims, mat in recorded if kind == "box" and dims[3] < 0.01 and dims[5] > 0.5]
    assert vert_seams == pytest.approx([-0.25, 0.25])

    recorded.clear()
    furniture.build_styled_item(
        {"id": "wc_narrow", "type": "wc_wall_cabinet", "w": 940, "d": 150, "h": 950}, None, mats, {}
    )
    vert_seams_narrow = [dims[0] for kind, dims, mat in recorded if kind == "box" and dims[3] < 0.01 and dims[5] > 0.5]
    assert vert_seams_narrow == pytest.approx([0.0])

    # 3. toilet_floor has pedestal + cistern grounded at z=0 (not floating wall-hung bowl)
    recorded.clear()
    furniture.build_styled_item({"id": "tf", "type": "toilet_floor", "w": 380, "d": 680, "h": 780}, None, mats, {})
    grounded_ceramic = [
        dims for _, dims, mat in recorded if mat is mats["ceramic_white"] and dims[2] == pytest.approx(0.0)
    ]
    assert len(grounded_ceramic) >= 2  # cistern + pedestal both rest on z=0

    # 4. sofa_corner boxes have zero volumetric overlap (no coplanar z-fighting between base/back/arms)
    recorded.clear()
    furniture.build_styled_item({"id": "sc", "type": "sofa_corner", "w": 2800, "d": 1700, "h": 800}, None, mats, {})
    fabric_boxes = [dims for kind, dims, mat in recorded if kind == "box" and mat is mats["sofa_fabric"]]
    assert len(fabric_boxes) >= 7
    for i, a in enumerate(fabric_boxes):
        ax0, ax1 = a[0] - a[3] / 2, a[0] + a[3] / 2
        ay0, ay1 = a[1] - a[4] / 2, a[1] + a[4] / 2
        az0, az1 = a[2], a[2] + a[5]
        for b in fabric_boxes[i + 1 :]:
            bx0, bx1 = b[0] - b[3] / 2, b[0] + b[3] / 2
            by0, by1 = b[1] - b[4] / 2, b[1] + b[4] / 2
            bz0, bz1 = b[2], b[2] + b[5]
            ox = min(ax1, bx1) - max(ax0, bx0)
            oy = min(ay1, by1) - max(ay0, by0)
            oz = min(az1, bz1) - max(az0, bz0)
            assert ox <= 1e-6 or oy <= 1e-6 or oz <= 1e-6, f"overlapping sofa_corner boxes: {a} vs {b}"

    # 5. kitchen_run worktop stays strictly within w x d (no +0.01 oversize)
    recorded.clear()
    furniture.build_styled_item({"id": "kr", "type": "kitchen_run", "w": 2400, "d": 620, "h": 900}, None, mats, {})
    worktops = [dims for kind, dims, mat in recorded if kind == "box" and mat is mats["kitchen_worktop"]]
    assert len(worktops) == 1
    assert worktops[0][3] == pytest.approx(2.4)
    assert worktops[0][4] == pytest.approx(0.62)


# --------------------------------------------------------------------------- A.4: decor_props.py
def test_decor_props_mat_key_and_shag_rug_reuse(monkeypatch):
    bpy = _install_fake_blender(monkeypatch)
    _load_script("materials", "scripts/blender/materials.py")
    _load_script("furniture", "scripts/blender/furniture.py")
    decor_props = _load_script("decor_props", "scripts/blender/decor_props.py")

    m1 = decor_props.mat("#FFFFFF", 0.5, metallic=0.5)
    m2 = decor_props.mat("#FFFFFF", 0.5, bump_strength=0.5)
    assert m1.name != m2.name

    # Long kwargs must hash instead of colliding via [:60] truncation
    k_long_a = decor_props._mat_key(
        "#ABCDEF", 0.5, "microcement", secondary_color="#123456", extra_alpha="one_long_value"
    )
    k_long_b = decor_props._mat_key(
        "#ABCDEF", 0.5, "microcement", secondary_color="#123456", extra_alpha="two_long_value"
    )
    assert k_long_a != k_long_b
    assert len(k_long_a) <= 60 and len(k_long_b) <= 60

    # shag_rug called twice must not append duplicate ShaderNodeTexImage nodes
    monkeypatch.setattr(decor_props, "tufted", lambda *a, **kw: None)
    f = types.SimpleNamespace(w=0.6, d=1.2, h=0.03)
    import random

    decor_props.shag_rug(f, {}, random.Random(1))
    decor_props.shag_rug(f, {}, random.Random(2))
    m_shag = bpy.data.materials.get("prop_shag_multi")
    tex_nodes = [n for n in m_shag.node_tree.nodes if n.bl_idname == "ShaderNodeTexImage"]
    assert len(tex_nodes) == 1


# --------------------------------------------------------------------------- A.5: render_catalog_decor & make_wall_art
def test_render_catalog_decor_builds_palette_once_per_scene(monkeypatch, tmp_path):
    _install_fake_blender(monkeypatch)
    materials = _load_script("materials", "scripts/blender/materials.py")
    rcd = _load_script("render_catalog_decor", "scripts/blender/render_catalog_decor.py")

    calls = 0

    def _spy_palette(style):
        nonlocal calls
        calls += 1
        return {"walls": _FakeMaterial("w")}

    monkeypatch.setattr(materials, "build_style_palette", _spy_palette)
    monkeypatch.setattr(rcd.fu, "build_styled_item", lambda *a, **kw: None)
    monkeypatch.setattr(rcd, "reset", lambda glow: None)
    monkeypatch.setattr(rcd, "bbox", lambda obs: (_FakeVec(0, 0, 0), _FakeVec(1, 1, 1)))
    monkeypatch.setattr(rcd, "studio", lambda *a, **kw: None)
    monkeypatch.setattr(rcd, "lights", lambda *a, **kw: None)
    monkeypatch.setattr(rcd, "camera", lambda *a, **kw: None)
    # Give _FakeVec subtraction and .length for run() print line
    monkeypatch.setattr(
        _FakeVec,
        "__sub__",
        lambda self, other: _FakeVec(self.x - other.x, self.y - other.y, self.z - other.z),
        raising=False,
    )
    monkeypatch.setattr(
        _FakeVec,
        "__add__",
        lambda self, other: _FakeVec(self.x + other.x, self.y + other.y, self.z + other.z),
        raising=False,
    )
    monkeypatch.setattr(
        _FakeVec, "__truediv__", lambda self, k: _FakeVec(self.x / k, self.y / k, self.z / k), raising=False
    )
    monkeypatch.setattr(
        _FakeVec, "length", property(lambda self: math.sqrt(self.x**2 + self.y**2 + self.z**2)), raising=False
    )

    job = {
        "out": str(tmp_path / "out.jpg"),
        "stage": "floor",
        "glow": None,
        "parts": [
            {"id": "p1", "type": "rug", "w": 1000, "d": 1000, "h": 12, "z0": 0, "center": [0, 0], "rotation_deg": 0},
            {"id": "p2", "type": "rug", "w": 1000, "d": 1000, "h": 12, "z0": 0, "center": [1000, 0], "rotation_deg": 0},
            {"id": "p3", "type": "rug", "w": 1000, "d": 1000, "h": 12, "z0": 0, "center": [2000, 0], "rotation_deg": 0},
        ],
    }
    rcd.run(job, {})
    assert calls == 1


def test_make_wall_art_applies_exif_transpose(monkeypatch):
    mwa = _load_script("make_wall_art", "scripts/make_wall_art.py")
    # Build a synthetic 200x100 landscape image with EXIF Orientation=6 (90 deg CW -> 100x200 portrait)
    raw = Image.new("RGB", (200, 100), (100, 120, 80))
    # Paint a bright rectangle at raw coords that land at (20..80, 40..160) after 90 deg CW transpose
    for y in range(20, 80):
        for x in range(40, 160):
            raw.putpixel((x, y), (240, 180, 190))
    exif = raw.getexif()
    exif[274] = 6  # Orientation = Rotate 90 CW
    raw.info["exif"] = exif.tobytes()
    monkeypatch.setattr(mwa, "SEEDS", {"panel": ("Panel", "rect", (22, 42, 78, 158))})
    _wall, found = mwa.measure(raw)
    x0, y0, x1, y1 = found["panel"]["box"]
    assert 15 <= x0 <= 25 and 75 <= x1 <= 85
    assert 35 <= y0 <= 45 and 155 <= y1 <= 165


# --------------------------------------------------------------------------- Wave 4B-2: monolith split & LIBRARY dims
def test_common_colour_slats_and_style_circular_extends(monkeypatch, tmp_path):
    _install_fake_blender(monkeypatch)
    common = _load_script("_common", "scripts/blender/_common.py")
    materials = _load_script("materials", "scripts/blender/materials.py")

    assert common.SLAT_W == 30 and common.SLAT_PITCH == 130
    assert materials.srgb_to_linear is common.srgb_to_linear
    assert materials.hex_to_linear is common.hex_to_linear
    assert common.hex_to_rgba("#FFFFFF", 0.5) == pytest.approx((1.0, 1.0, 1.0, 0.5))
    assert common.hex_to_linear("#000000") == pytest.approx((0.0, 0.0, 0.0))

    # Circular extends rejected in both resolve_style_json and stdlib fallback
    import json

    from tirol.style import model as style_model

    monkeypatch.setattr(style_model, "STYLES_DIR", tmp_path)
    a = tmp_path / "style_a.json"
    b = tmp_path / "style_b.json"
    a.write_text(json.dumps({"name": "style_a", "title": "A", "extends": "style_b"}))
    b.write_text(json.dumps({"name": "style_b", "title": "B", "extends": "style_a"}))
    with pytest.raises(ValueError, match="circular extends"):
        common.load_style_json(a)
    with pytest.raises(ValueError, match="circular extends"):
        common._resolve_style_json_stdlib(a)


def test_build_model_uses_canonical_cameras_and_reexports(monkeypatch, tmp_path):
    from tirol import cameras as tc

    bpy = _install_fake_blender(monkeypatch)
    build_model = _load_script("build_model", "scripts/blender/build_model.py")

    assert build_model.DEFAULT_EYE_LEVEL is tc.DEFAULT_EYE_LEVEL
    assert build_model.DEFAULT_NAMED_CAMERAS is tc.DEFAULT_NAMED_CAMERAS
    assert build_model.EYE_CAMERAS is tc.EYE_CAMERAS
    assert build_model.BIRDSEYE_CAM is tc.BIRDSEYE_CAM
    assert build_model.BASE_EYE_CAMERAS is tc.BASE_EYE_CAMERAS
    assert build_model.SENSOR_WIDTH_MM == tc.SENSOR_WIDTH_MM
    assert build_model.DEFAULT_RES == tc.DEFAULT_RES
    assert build_model.DEFAULT_BIRDSEYE_RES == tc.DEFAULT_BIRDSEYE_RES

    # Re-exports from split modules
    for attr in (
        "build_openings",
        "build_stair",
        "build_stairwell",
        "setup_scene",
        "export_glb",
        "_world_xy_uvs_for_export",
        "restore_export_uvs",
        "render_conditioning_passes",
        "load_style_json",
    ):
        assert hasattr(build_model, attr), f"build_model missing re-export {attr}"

    # render_all does not create an empty angles/ directory when no angle shots are scheduled
    lc_names = ["Walls", "WallsPlanCut", "WallsCutaway", "Ceilings", "Labels", "ScaleFigures", "Exterior", "Neighbours"]
    bpy.context.view_layer.layer_collection.children = [types.SimpleNamespace(name=n, exclude=False) for n in lc_names]
    cols = {
        "Openings": types.SimpleNamespace(objects=[]),
        "Lights": types.SimpleNamespace(objects=[]),
        "Labels": types.SimpleNamespace(objects=[]),
    }
    build_model.render_all(tmp_path, {"top_ortho": object()}, cols, aspect_top=1.0, variant=True, only={"top_ortho"})
    assert not (tmp_path / "views/neutral/angles").exists()


def test_furniture_facade_reexports_and_domain_modules(monkeypatch):
    _install_fake_blender(monkeypatch)
    furniture = _load_script("furniture", "scripts/blender/furniture.py")
    people = sys.modules["furniture_people"]

    # Shared mutable dict identity so clearing furniture._PERSON_MATS clears furniture_people._PERSON_MATS
    assert furniture._PERSON_MATS is people._PERSON_MATS
    for attr in (
        "StyledItemFrame",
        "try_import_glb",
        "build_styled_item",
        "build_person",
        "build_curtain",
        "build_floor_lamp",
        "build_wall_light",
        "build_fat_joe",
        "build_fat_joe_chaises",
        "build_rose_l",
        "build_luca",
        "build_evani",
        "build_mani",
        "build_plump",
        "build_cubu",
        "build_organic_table",
        "_module_seams",
        "_oven_columns",
        "mark_own_chairs",
        "table_chair_slots",
    ):
        assert hasattr(furniture, attr), f"furniture facade missing {attr}"


def test_light_fittings_desk_lamp_and_library_dims(monkeypatch):
    from tirol.design.library import LIBRARY

    _install_fake_blender(monkeypatch)
    _load_script("materials", "scripts/blender/materials.py")
    furniture = _load_script("furniture", "scripts/blender/furniture.py")
    common = sys.modules["_common"]
    lf = _load_script("light_fittings", "scripts/blender/light_fittings.py")

    frames: list[dict] = []

    class _SpyFrame:
        def __init__(self, it, coll):
            self.it = it
            self.coll = coll
            self.w = it["w"] / 1000.0
            self.d = it["d"] / 1000.0
            self.h = it["h"] / 1000.0
            self.z0 = it.get("z0", 0.0) / 1000.0
            self.n = 0
            frames.append(dict(it))

        def box(self, *a, **kw):
            return _FakeObj("b")

        def cyl(self, *a, **kw):
            return _FakeObj("c")

        def sphere(self, *a, **kw):
            return _FakeObj("s")

    monkeypatch.setattr(furniture, "StyledItemFrame", _SpyFrame)
    monkeypatch.setattr(furniture, "build_floor_lamp", lambda *a, **kw: None)
    monkeypatch.setattr(furniture, "build_wall_light", lambda *a, **kw: None)
    monkeypatch.setattr(common, "lathe", lambda *a, **kw: _FakeObj("l"))

    entries = [
        {"id": "L_desk", "type": "desk_lamp", "mount": "plug", "points": [[1000.0, 2000.0]]},
        {"id": "L_floor", "type": "floor_lamp", "mount": "plug", "points": [[1500.0, 2000.0]]},
        {"id": "L_wall", "type": "wall_light", "mount": "wall", "points": [[2000.0, 2000.0]], "z": 1800.0},
    ]
    assert lf.build_fittings(entries, None, None) == 3

    by_id = {f["id"]: f for f in frames}
    # desk_lamp stands at desk height (750 mm) with compact desk-lamp proportions, NOT 1550 mm at z=0
    assert by_id["L_desk"]["z0"] == pytest.approx(LIBRARY["desk"].h)
    assert by_id["L_desk"]["h"] == pytest.approx(400.0)
    assert by_id["L_desk"]["w"] == pytest.approx(220.0)
    # floor_lamp and wall_light match LIBRARY dimensions
    assert (by_id["L_floor"]["w"], by_id["L_floor"]["d"], by_id["L_floor"]["h"]) == (
        LIBRARY["floor_lamp"].w,
        LIBRARY["floor_lamp"].d,
        LIBRARY["floor_lamp"].h,
    )
    assert (by_id["L_wall"]["w"], by_id["L_wall"]["d"], by_id["L_wall"]["h"]) == (
        LIBRARY["wall_light"].w,
        LIBRARY["wall_light"].d,
        LIBRARY["wall_light"].h,
    )


def test_build_item_glbs_and_rug_shag_pink_use_library_dims(monkeypatch):
    from tirol.design.library import LIBRARY

    _install_fake_blender(monkeypatch)
    _load_script("materials", "scripts/blender/materials.py")
    _load_script("furniture", "scripts/blender/furniture.py")
    big = _load_script("build_item_glbs", "scripts/blender/build_item_glbs.py")
    rug = _load_script("items_rug_shag_pink", "scripts/blender/items/rug_shag_pink.py")

    for key in (
        "sofa_fat_joe",
        "sofa_fat_joe_right",
        "sofa_fat_joe_u",
        "sofa_l_rose_velvet",
        "armchair_luca",
        "armchair_evani",
        "armchair_plump",
        "armchair_mani",
        "dining_chair",
        "dining_table_organic",
    ):
        lib = LIBRARY[key]
        assert big.lib_dims(key) == (lib.w, lib.d, lib.h)
        f = big.lib_frame(key, None)
        assert (f.it["w"], f.it["d"], f.it["h"]) == (lib.w, lib.d, lib.h)
        if lib.l_leg is not None:
            assert f.it["l_leg"] == lib.l_leg

    lib_rug = LIBRARY["rug_shag_pink"]
    assert (rug.W, rug.D, rug.H) == (lib_rug.w, lib_rug.d, lib_rug.h)
