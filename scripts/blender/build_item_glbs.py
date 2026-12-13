"""Blender --background: build our own furniture models as GLBs for the Pascal export (not a render).

    blender -b --factory-startup --python scripts/blender/build_item_glbs.py -- <repo root> <key> [<key> ...]

Run it through `uv run python scripts/build_item_glbs.py [key ...]`. Each library key in BUILDERS is built with the
same styled builder as the Blender renders (furniture.py), at the library's default size (`tirol.design.library.LIBRARY`),
and written to assets/furniture/<key>.glb as ONE joined mesh (one primitive per material).

Item frame (what src/tirol/pascal.py expects): origin = the item's footprint centre on the floor, rotation 0; Blender
front = local -y, exported glTF +Y up, so the front faces glTF +z = Pascal's item front. Loose decoration that would
stick out of the library box (scatter cushions) and the chairs that the Blender table builder adds are left out.
"""

from __future__ import annotations

import importlib.util
import math
import sys
import types
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parents[1]
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import bpy  # noqa: E402
import furniture  # noqa: E402
import mathutils  # noqa: E402
from _common import hex_to_linear  # noqa: E402

from tirol.design.library import LIBRARY  # noqa: E402
from tirol.design.shapes import organic_outline  # noqa: E402

OUT_DIR = ROOT / "assets/furniture"
OUT_NAME = {"dining_chair": "dining_chair_cubu"}  # library key -> file name (= tirol.pascal.OWN_GLBS path)


def mat(name: str, hexcol: str, rough: float, sheen: float = 0.0, sheen_tint: str = "#C9963F"):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    rgb = hex_to_linear(hexcol)
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = 0.0
    if sheen:
        b.inputs["Sheen Weight"].default_value = sheen
        b.inputs["Sheen Tint"].default_value = (*hex_to_linear(sheen_tint), 1)
        b.inputs["Sheen Roughness"].default_value = 0.35
    m.diffuse_color = (*rgb, 1)
    return m


def lib_dims(key: str) -> tuple[float, float, float]:
    """Return ``(w, d, h)`` in mm from ``tirol.design.library.LIBRARY[key]``."""
    lib = LIBRARY[key]
    return (lib.w, lib.d, lib.h)


def frame(
    key: str,
    w: float | None,
    d: float | None,
    h: float | None,
    coll,
    **extra,
) -> furniture.StyledItemFrame:
    lib = LIBRARY.get(key)
    if lib is not None:
        if w is None:
            w = lib.w
        if d is None:
            d = lib.d
        if h is None:
            h = lib.h
        if "l_leg" not in extra and lib.l_leg is not None:
            extra["l_leg"] = lib.l_leg
    it = {"id": key, "type": key, "category": "", "center": [0.0, 0.0], "rotation_deg": 0.0,
          "w": w, "d": d, "h": h, "z0": 0, **extra}  # fmt: skip
    return furniture.StyledItemFrame(it, coll)


def lib_frame(key: str, coll, **extra) -> furniture.StyledItemFrame:
    """Create a ``StyledItemFrame`` sized directly from ``LIBRARY[key]`` (incl. ``l_leg`` when set)."""
    return frame(key, None, None, None, coll, **extra)


def build_sofa_fat_joe(coll) -> None:
    """Loods 5 Fat Joe: ochre / bronze tufted velvet (photo data/inspiratie/couch.jpg) on a dark plinth."""
    fab = mat("velvet_ochre", "#8A5A1C", 0.8, sheen=1.0)
    f = lib_frame("sofa_fat_joe", coll)
    leg_m = (LIBRARY["sofa_fat_joe"].l_leg or 1000.0) / 1000.0
    furniture.build_fat_joe(f, leg_m, fab, mat("plinth_dark", "#1E1A16", 0.6))


def build_sofa_fat_joe_right(coll) -> None:
    """Fat Joe mirrored: chaise on the right seen from the front, arm on the left (library sofa_fat_joe_right)."""
    fab = mat("velvet_ochre", "#8A5A1C", 0.8, sheen=1.0)
    f = lib_frame("sofa_fat_joe_right", coll)
    furniture.build_fat_joe_chaises(f, fab, mat("plinth_dark", "#1E1A16", 0.6), left=False, right=True)


def build_sofa_fat_joe_u(coll) -> None:
    """Fat Joe with a chaise on both ends instead of the arm: a U (library sofa_fat_joe_u)."""
    fab = mat("velvet_ochre", "#8A5A1C", 0.8, sheen=1.0)
    f = lib_frame("sofa_fat_joe_u", coll)
    furniture.build_fat_joe_chaises(f, fab, mat("plinth_dark", "#1E1A16", 0.6), left=True, right=True)


def build_sofa_l_rose_velvet(coll) -> None:
    """Dusty-rose velvet L sofa from the owner's photo (library sofa_l_rose_velvet)."""
    fab = mat("velvet_rose", "#AB746B", 0.8, sheen=1.0, sheen_tint="#E8B8AE")
    f = lib_frame("sofa_l_rose_velvet", coll)
    furniture.build_rose_l(f, fab, mat("plinth_dark", "#1E1A16", 0.6), mat("oak_warm", "#A9784A", 0.55),
                           gold=mat("woven_gold", "#B89B6E", 0.95))  # fmt: skip


def build_armchair_luca(coll) -> None:
    """Bronx71 Luca: armless, 3 channels, peach chenille (photo data/inspiratie/fauteuil-shed.webp)."""
    fab = mat("chenille_peach", "#E6B08C", 0.92, sheen=0.55, sheen_tint="#F3D2C0")
    furniture.build_luca(lib_frame("armchair_luca", coll), fab, mat("plinth_dark", "#1E1A16", 0.6))


def build_armchair_evani(coll) -> None:
    """Sklum Evani: chrome tubular sled frame, canvas slings, tapioca-beige chenille cushions."""
    fab = mat("chenille_tapioca", "#D8CBB6", 0.92, sheen=0.55, sheen_tint="#EFE6D6")
    chrome = mat("chrome", "#E4E4E6", 0.08)
    chrome.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0
    furniture.build_evani(lib_frame("armchair_evani", coll), fab, chrome, mat("canvas", "#E3D8C4", 0.9))


def build_armchair_plump(coll) -> None:
    """Nous Living Plump: legless, armless, ruched bronze velvet-look lounge chair."""
    fab = mat("velvet_bronze", "#634425", 0.85, sheen=1.0, sheen_tint="#C9A672")
    furniture.build_plump(lib_frame("armchair_plump", coll), fab)


def build_armchair_mani(coll) -> None:
    """Jotex Mani: natural-white faux-fur tub chair on a polished steel tube sled frame."""
    chrome = mat("chrome_mani", "#DCDCDE", 0.08)
    chrome.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0
    fur, tufts = furniture.mani_materials()
    furniture.build_mani(lib_frame("armchair_mani", coll), fur, tufts, chrome)


def build_dining_chair_cubu(coll) -> None:
    """Mondo Collection Cubu: polished-nickel tube frame, cognac leather seat and rolled back cushion."""
    chrome = mat("chrome", "#E4E4E6", 0.08)
    chrome.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0
    furniture.build_cubu(lib_frame("dining_chair", coll), mat("leather_cognac", "#B4703A", 0.45), chrome)


def build_dining_table_organic(coll) -> None:
    """The owner's pebble table (model/products/dining_table_organic.json)."""
    lacquer = mat("lacquer_duck_egg", furniture.ORGANIC_TABLE_COLOUR, 0.16)
    w, d, h = lib_dims("dining_table_organic")
    furniture.build_organic_table(
        frame("dining_table_organic", w, d, h, coll, polygon=organic_outline(w, d)),
        lacquer,
    )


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


def export(key: str, out_dir: Path | None = None) -> Path:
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
    target_dir = out_dir or OUT_DIR
    out = target_dir / f"{OUT_NAME.get(key, key)}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out), export_format="GLB", export_yup=True, export_apply=True, use_selection=True,
        export_extras=False, export_cameras=False, export_lights=False,
    )  # fmt: skip
    print(f"built {key}: bbox min {lo} max {hi} (Blender z up) -> {out}")
    return out


def _item_module_builders(root: Path = ROOT) -> dict:
    """Builders in scripts/blender/items/<key>.py: ``build(coll, kit)`` with kit.mat / kit.frame / kit.furniture."""
    kit = types.SimpleNamespace(
        mat=mat,
        frame=frame,
        lib_frame=lib_frame,
        lib_dims=lib_dims,
        furniture=furniture,
        organic_outline=organic_outline,
    )
    out = {}
    for p in sorted((root / "scripts/blender/items").glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"items_{p.stem}", p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        out[p.stem] = lambda coll, m=mod: m.build(coll, kit)
    return out


BUILDERS.update({k: v for k, v in _item_module_builders().items() if k not in BUILDERS})


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    root = Path(args[0]) if args else ROOT
    keys = args[1:] if len(args) > 1 else []
    out_dir = root / "assets/furniture"
    unknown = sorted(set(keys) - set(BUILDERS))
    if unknown:
        raise SystemExit(f"no builder for {unknown}; known: {sorted(BUILDERS)}")
    for k in keys or list(BUILDERS):
        export(k, out_dir=out_dir)


if __name__ == "__main__":
    main()
