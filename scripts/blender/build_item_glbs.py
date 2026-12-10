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


def _fat_joe_chaises(f, fab, plinth_mat, left: bool, right: bool) -> None:
    """Fat Joe tufts (as furniture.build_fat_joe: plump ~0.35 'bubble' tufts pressed into creases, seat 0.42, back
    0.67, recessed dark plinth) in the plain sofa_l frame: the backed run along local x (back at +y, l_leg deep),
    a backless chaise (l_leg wide, full depth, open to -y) at the -x end if `left` and at the +x end if `right`; an
    end without a chaise gets the rounded arm. Kept here, not in furniture.py, so the variant render stamps stay put."""
    w, d, h = f.w, f.d, f.h
    leg = min(f.it["l_leg"] / 1000, w, d)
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


def build_sofa_fat_joe_right(coll) -> None:
    """Fat Joe mirrored: chaise on the right seen from the front, arm on the left (library sofa_fat_joe_right)."""
    fab = mat("velvet_ochre", "#8A5A1C", 0.8, sheen=1.0)
    f = frame("sofa_fat_joe_right", 3200, 1700, 670, coll, l_leg=1000)
    _fat_joe_chaises(f, fab, mat("plinth_dark", "#1E1A16", 0.6), left=False, right=True)


def build_sofa_fat_joe_u(coll) -> None:
    """Fat Joe with a chaise on both ends instead of the arm: a U (library sofa_fat_joe_u)."""
    fab = mat("velvet_ochre", "#8A5A1C", 0.8, sheen=1.0)
    f = frame("sofa_fat_joe_u", 3200, 1700, 670, coll, l_leg=1000)
    _fat_joe_chaises(f, fab, mat("plinth_dark", "#1E1A16", 0.6), left=True, right=True)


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


def build_dining_chair_cubu(coll) -> None:
    """Mondo Collection Cubu: polished-nickel tube frame, cognac leather seat and rolled back cushion."""
    chrome = mat("chrome", "#E4E4E6", 0.08)
    chrome.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0
    furniture.build_cubu(frame("dining_chair", 460, 610, 770, coll), mat("leather_cognac", "#B4703A", 0.45), chrome)


def build_dining_table_organic(coll) -> None:
    """Pebble top (tirol.design.shapes.organic_outline, 2400 x 1100) on two oval pedestals; no chairs."""
    wood = mat("oak_warm", "#A9784A", 0.55)
    w, d, h = 2400, 1100, 750
    f = frame("dining_table_organic", w, d, h, coll, polygon=organic_outline(w, d))
    fw, fh = f.w, f.h
    furniture._organic_table_top(f, fh - 0.04, fh, wood)
    for sx in (-1, 1):  # as furniture.build_styled_item's dining_table_organic branch
        f.cyl(sx * fw * 0.28, 0, 0.0, 0.20, 0.20, fh - 0.04, wood, segments=24)
        f.cyl(sx * fw * 0.28, 0, 0.0, 0.50, 0.34, 0.03, wood, segments=24)


BUILDERS = {
    "sofa_fat_joe": build_sofa_fat_joe,
    "sofa_fat_joe_right": build_sofa_fat_joe_right,
    "sofa_fat_joe_u": build_sofa_fat_joe_u,
    "armchair_luca": build_armchair_luca,
    "armchair_evani": build_armchair_evani,
    "armchair_plump": build_armchair_plump,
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
