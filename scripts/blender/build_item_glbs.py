"""Blender --background: build our own furniture models as GLBs for the Pascal export (not a render).

    blender -b --factory-startup --python scripts/blender/build_item_glbs.py -- <repo root> <key> [<key> ...]

Run it through `uv run python scripts/build_item_glbs.py [key ...]`. Each library key in BUILDERS is built with the
same styled builder as the Blender renders (furniture.py), at the library's default size, and written to
assets/furniture/<key>.glb as ONE joined mesh (one primitive per material).

Item frame (what src/tirol/pascal.py expects): origin = the item's footprint centre on the floor, rotation 0; Blender
front = local -y, exported glTF +Y up, so the front faces glTF +z = Pascal's item front. Loose decoration that would
stick out of the library box (scatter cushions) and the chairs that the Blender table builder adds are left out.
"""

import math
import sys
from pathlib import Path

import bpy
import mathutils

args = sys.argv[sys.argv.index("--") + 1 :]
ROOT, KEYS = Path(args[0]), args[1:]
sys.path.insert(0, str(ROOT / "scripts/blender"))
sys.path.insert(0, str(ROOT / "src"))
import furniture

from tirol.design.shapes import organic_outline

OUT_DIR = ROOT / "assets/furniture"
OUT_NAME = {"dining_chair": "dining_chair_cubu"}  # library key -> file name (= tirol.pascal.OWN_GLBS path)


def srgb(h: str) -> tuple[float, float, float]:
    c = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def mat(name: str, hexcol: str, rough: float, sheen: float = 0.0, sheen_tint: str = "#C9963F"):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*srgb(hexcol), 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = 0.0
    if sheen:
        b.inputs["Sheen Weight"].default_value = sheen
        b.inputs["Sheen Tint"].default_value = (*srgb(sheen_tint), 1)
        b.inputs["Sheen Roughness"].default_value = 0.35
    m.diffuse_color = (*srgb(hexcol), 1)
    return m


def frame(key: str, w: float, d: float, h: float, coll, **extra) -> furniture.StyledItemFrame:
    it = {"id": key, "type": key, "category": "", "center": [0.0, 0.0], "rotation_deg": 0.0,
          "w": w, "d": d, "h": h, "z0": 0, **extra}  # fmt: skip
    return furniture.StyledItemFrame(it, coll)


def build_sofa_fat_joe(coll) -> None:
    """Loods 5 Fat Joe: ochre / bronze tufted velvet (photo data/inspiratie/couch.jpg) on a dark plinth."""
    fab = mat("velvet_ochre", "#8A5A1C", 0.8, sheen=1.0)
    f = frame("sofa_fat_joe", 1700, 3200, 670, coll, l_leg=1000)
    # same tufted builder as the Blender renders; no scatter cushions (they would stick out above the 670 back)
    furniture.build_fat_joe(f, 1.0, fab, mat("plinth_dark", "#1E1A16", 0.6))


def build_sofa_fat_joe_right(coll) -> None:
    """Fat Joe mirrored: chaise on the right seen from the front, arm on the left (library sofa_fat_joe_right)."""
    fab = mat("velvet_ochre", "#8A5A1C", 0.8, sheen=1.0)
    f = frame("sofa_fat_joe_right", 3200, 1700, 670, coll, l_leg=1000)
    furniture.build_fat_joe_chaises(f, fab, mat("plinth_dark", "#1E1A16", 0.6), left=False, right=True)


def build_sofa_fat_joe_u(coll) -> None:
    """Fat Joe with a chaise on both ends instead of the arm: a U (library sofa_fat_joe_u)."""
    fab = mat("velvet_ochre", "#8A5A1C", 0.8, sheen=1.0)
    f = frame("sofa_fat_joe_u", 3200, 1700, 670, coll, l_leg=1000)
    furniture.build_fat_joe_chaises(f, fab, mat("plinth_dark", "#1E1A16", 0.6), left=True, right=True)


def build_sofa_l_rose_velvet(coll) -> None:
    """Dusty-rose velvet L sofa from the owner's photo (library sofa_l_rose_velvet): low rails, loose back pillows,
    oak tray, ottoman end, tiny dark feet; woven gold scatter cushions (inside the 880 box)."""
    fab = mat("velvet_rose", "#AB746B", 0.8, sheen=1.0, sheen_tint="#E8B8AE")
    f = frame("sofa_l_rose_velvet", 3000, 3150, 880, coll, l_leg=1050)
    furniture.build_rose_l(f, fab, mat("plinth_dark", "#1E1A16", 0.6), mat("oak_warm", "#A9784A", 0.55),
                           gold=mat("woven_gold", "#B89B6E", 0.95))  # fmt: skip


def build_armchair_luca(coll) -> None:
    """Bronx71 Luca: armless, 3 channels, peach chenille (photo data/inspiratie/fauteuil-shed.webp)."""
    fab = mat("chenille_peach", "#E6B08C", 0.92, sheen=0.55, sheen_tint="#F3D2C0")  # the variants' finish colour
    furniture.build_luca(frame("armchair_luca", 920, 1070, 740, coll), fab, mat("plinth_dark", "#1E1A16", 0.6))


def build_armchair_evani(coll) -> None:
    """Sklum Evani: chrome tubular sled frame, canvas slings, tapioca-beige chenille cushions."""
    fab = mat("chenille_tapioca", "#D8CBB6", 0.92, sheen=0.55, sheen_tint="#EFE6D6")
    chrome = mat("chrome", "#E4E4E6", 0.08)
    chrome.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0
    furniture.build_evani(frame("armchair_evani", 850, 940, 800, coll), fab, chrome, mat("canvas", "#E3D8C4", 0.9))


def build_armchair_plump(coll) -> None:
    """Nous Living Plump: legless, armless, ruched bronze velvet-look lounge chair."""
    fab = mat("velvet_bronze", "#634425", 0.85, sheen=1.0, sheen_tint="#C9A672")  # olive-bronze, light velvet rim
    furniture.build_plump(frame("armchair_plump", 900, 900, 800, coll), fab)


def build_armchair_mani(coll) -> None:
    """Jotex Mani: natural-white faux-fur tub chair on a polished steel tube sled frame."""
    chrome = mat("chrome_mani", "#DCDCDE", 0.08)
    chrome.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0
    fur, tufts = furniture.mani_materials()
    furniture.build_mani(frame("armchair_mani", 880, 740, 760, coll), fur, tufts, chrome)


def build_dining_chair_cubu(coll) -> None:
    """Mondo Collection Cubu: polished-nickel tube frame, cognac leather seat and rolled back cushion."""
    chrome = mat("chrome", "#E4E4E6", 0.08)
    chrome.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0
    furniture.build_cubu(frame("dining_chair", 460, 610, 770, coll), mat("leather_cognac", "#B4703A", 0.45), chrome)


def build_dining_table_organic(coll) -> None:
    """The owner's pebble table (model/products/dining_table_organic.json): rounded-edge top
    (tirol.design.shapes.organic_outline, 2400 x 1100) on one oval pedestal + two round legs, grey-blue gloss
    lacquer; no chairs. Same builder as the renders (furniture.build_organic_table)."""
    lacquer = mat("lacquer_duck_egg", furniture.ORGANIC_TABLE_COLOUR, 0.16)
    w, d, h = 2400, 1100, 750
    furniture.build_organic_table(frame("dining_table_organic", w, d, h, coll, polygon=organic_outline(w, d)), lacquer)


BUILDERS = {
    "sofa_fat_joe": build_sofa_fat_joe,
    "sofa_fat_joe_right": build_sofa_fat_joe_right,
    "sofa_fat_joe_u": build_sofa_fat_joe_u,
    "sofa_l_rose_velvet": build_sofa_l_rose_velvet,
    "armchair_luca": build_armchair_luca,
    "armchair_evani": build_armchair_evani,
    "armchair_plump": build_armchair_plump,
    "armchair_mani": build_armchair_mani,
    "dining_chair": build_dining_chair_cubu,
    "dining_table_organic": build_dining_table_organic,
}


def export(key: str) -> Path:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    coll = bpy.data.collections.new(key)
    bpy.context.scene.collection.children.link(coll)
    BUILDERS[key](coll)
    obs = list(coll.objects)
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = ob.data.name = key
    for m in list(bpy.data.materials):  # drop materials no longer used by the joined mesh
        if m.users == 0:
            bpy.data.materials.remove(m)
    bb = [ob.matrix_world @ mathutils.Vector(c) for c in ob.bound_box]
    lo = [round(min(v[i] for v in bb), 4) for i in range(3)]
    hi = [round(max(v[i] for v in bb), 4) for i in range(3)]
    assert math.isclose(lo[2], 0.0, abs_tol=1e-4), f"{key}: bottom at z {lo[2]}, expected the floor"
    out = OUT_DIR / f"{OUT_NAME.get(key, key)}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out), export_format="GLB", export_yup=True, export_apply=True, use_selection=True,
        export_extras=False, export_cameras=False, export_lights=False,
    )  # fmt: skip
    print(f"built {key}: bbox min {lo} max {hi} (Blender z up) -> {out}")
    return out


def _item_module_builders() -> dict:
    """Builders in scripts/blender/items/<key>.py: `build(coll, kit)` with kit.mat / kit.frame / kit.furniture. A
    sub-folder, so new items do not change the variant render stamps (render_queue hashes scripts/blender/*.py)."""
    import importlib.util
    import types

    kit = types.SimpleNamespace(mat=mat, frame=frame, furniture=furniture, organic_outline=organic_outline)
    out = {}
    for p in sorted((ROOT / "scripts/blender/items").glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"items_{p.stem}", p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        out[p.stem] = lambda coll, m=mod: m.build(coll, kit)
    return out


BUILDERS.update({k: v for k, v in _item_module_builders().items() if k not in BUILDERS})

unknown = sorted(set(KEYS) - set(BUILDERS))
if unknown:
    raise SystemExit(f"no builder for {unknown}; known: {sorted(BUILDERS)}")
for k in KEYS or BUILDERS:
    export(k)
