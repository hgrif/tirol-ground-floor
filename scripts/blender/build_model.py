"""Build the Tirol 104 ground-floor 3D model in Blender from derived/current/geometry.json.

Run headless (idempotent: the scene is reset on every run):

    blender -b -P scripts/blender/build_model.py -- \
        --geometry derived/current/geometry.json --out derived/current [--no-render] [--samples 32] [--angles 4]

Outputs (in --out):
    model/model.blend, model/model.glb, views/neutral/{top_ortho,living_to_garden,birdseye_cutaway}.png,
    views/neutral/angles/{front_left,front_right,rear_right,rear_left}.png (cut-away views; --angles N, 0 = off)
    variant geometry (has a "variant" key): model/model.blend/.glb, views/<style>/{top_ortho,birdseye,eye_level}.png,
    plus collections Items (furniture) and RemovedWalls (red ghosts); added walls green, floors by room zone.

Coordinate convention (same as plan.json): +x = right / towards the party wall, +y = towards the
rear garden, front facade at y = 0, z up. geometry.json is in mm; Blender units are metres.
Only stdlib + bpy are used, so the script runs with Blender's bundled Python.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parents[1]
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(ROOT / "src") not in sys.path:  # pure-Python plan helpers (tirol.stair, tirol.cameras, ...)
    sys.path.append(str(ROOT / "src"))

import bmesh  # noqa: E402
import bpy  # noqa: E402
import decor_props  # noqa: E402
import furniture as styled_furniture  # noqa: E402
import light_fittings  # noqa: E402
import materials as styled_materials  # noqa: E402
import wall_art  # noqa: E402
from _common import (  # noqa: E402, F401
    HALL_STAIR_ROOMS,
    MM,
    SLAT_PITCH,
    SLAT_W,
    adjacent_ceiling,
    apply_boolean,
    bbox2d,
    box,
    clean_ring,
    collection,
    footprint_bounds,
    hall_stair_partitions,
    hex_to_linear,
    interior_point,
    load_style_json,
    material,
    meshes_intersect,
    overlaps,
    paint_faces,
    poly_edges_with_inward,
    prism,
    sectioned_copy,
    signed_area,
)
from glb_export import (  # noqa: E402, F401
    GLB_GLASS,
    GLB_UV,
    GLB_UV_MAP,
    _flat_colours_for_export,
    _glb_clear_glass,
    _material_image_coord_links,
    _world_xy_uvs_for_export,
    export_glb,
    restore_export_uvs,
    restore_flat_colours,
)
from mathutils import Euler, Vector  # noqa: E402
from openings import (  # noqa: E402, F401
    _add_cabinet_door_leaf,
    _add_ceiling_steps,
    _add_door_frame,
    _add_door_leaf,
    _add_exterior_door,
    _add_fluted_oak_door,
    _add_glass_leaf,
    _add_glass_transom,
    _add_opening_frame,
    _add_rooflight_kerb,
    _door_materials,
    _opening_bar,
    _rounded_slab,
    build_openings,
    opening_frame_material,
)
from passes import render_conditioning_passes  # noqa: E402
from scene_lighting import (  # noqa: E402, F401
    BASE_BIRDSEYE_CAM,
    BASE_EYE_CAMERAS,
    BIRDSEYE_CAM,
    DEFAULT_BIRDSEYE_RES,
    DEFAULT_EYE_LEVEL,
    DEFAULT_NAMED_CAMERAS,
    DEFAULT_RES,
    EYE_CAMERAS,
    ORBIT_NAMES,
    SENSOR_WIDTH_MM,
    _add_photo_backdrop,
    _build_exterior_context,
    _build_neighbour_context,
    _configure_cycles_device,
    _resolve_repo_path,
    _setup_styled_lighting,
    add_camera,
    add_default_named_cameras,
    base_cameras,
    configure_engine,
    look_at,
    orbit_cameras,
    setup_scene,
    variant_eye_camera,
)
from shots import LABEL_Z_TOP, build_shots, label_text  # noqa: E402
from stair_mesh import (  # noqa: E402, F401
    FIRST_FLOOR_CEILING,
    STAIR_RUNNER_T,
    STAIR_TREAD_T,
    STAIR_WELL_T,
    build_stair,
    build_stairwell,
    lay_w,
)

WALL_BEIGE = "#E3D5BF"  # sRGB: neutral-mode wall faces (owner 2026-12-08: walls beige, = tirol_main materials.walls)
ROOM_COLOURS = [  # pale, distinct
    (0.98, 0.93, 0.80),
    (0.84, 0.92, 0.98),
    (0.90, 0.98, 0.86),
    (0.98, 0.86, 0.88),
    (0.92, 0.88, 0.98),
    (0.98, 0.95, 0.88),
    (0.86, 0.96, 0.94),
    (0.96, 0.90, 0.84),
]
ZONE_COLOURS = {  # variant rooms coloured by `zone` (pale, consistent across variants)
    "living": (0.98, 0.93, 0.80),
    "kitchen": (0.98, 0.86, 0.74),
    "dining": (0.96, 0.90, 0.80),
    "kitchen_dining": (0.98, 0.88, 0.76),
    "bathroom": (0.80, 0.92, 0.98),
    "wc": (0.84, 0.90, 0.98),
    "utility": (0.86, 0.96, 0.94),
    "storage": (0.90, 0.90, 0.86),
    "hall": (0.92, 0.88, 0.98),
    "circulation": (0.92, 0.88, 0.98),
    "stair": (0.90, 0.86, 0.94),
    "study": (0.90, 0.98, 0.86),
    "bedroom": (0.98, 0.86, 0.90),
    "technical": (0.94, 0.92, 0.84),
    "other": (0.93, 0.93, 0.93),
}
ITEM_COLOURS = {  # variant items by library `category`
    "kitchen": (0.36, 0.46, 0.56),
    "appliance": (0.86, 0.87, 0.89),
    "sanitary": (0.97, 0.97, 0.97),
    "living": (0.42, 0.54, 0.40),
    "dining": (0.62, 0.46, 0.30),
    "storage": (0.78, 0.68, 0.52),
    "technical": (0.88, 0.56, 0.20),
    "bedroom": (0.56, 0.50, 0.70),
    "study": (0.50, 0.62, 0.72),
}
REMOVED_WALL_COLOUR = (0.90, 0.15, 0.12)  # ghost of walls removed by a variant
REMOVED_WALL_H = 0.30  # m, low ghost prism so it never hides the interior
CUTAWAY_Z = 2.25  # m, wall height in the cut-away renders: above 2.2 m tall units, below the 2.35 m ceilings
PLAN_CUT_Z = 1.2  # m, horizontal section height for the top view (architectural plan convention)
CEILING_T = 0.08  # m, ceiling slab thickness drawn on top of each room (full-height walls run up through it)
DEFAULT_EYE_RES = DEFAULT_RES  # 3:2 default for fast Blender renders (override via --resolution WxH)


def parse_resolution(spec: str) -> tuple[int, int]:
    """Parse a 'WxH' resolution string (e.g. '960x640' or '1280x854') into (width, height)."""
    cleaned = spec.strip().lower().replace("×", "x")
    parts = cleaned.split("x")
    if len(parts) != 2:
        raise ValueError(f"invalid resolution {spec!r}: expected WxH (e.g. 960x640)")
    w, h = int(parts[0]), int(parts[1])
    if w <= 0 or h <= 0:
        raise ValueError(f"invalid resolution {spec!r}: width and height must be positive")
    return w, h


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(prog="build_model.py")
    p.add_argument("--geometry", default=str(ROOT / "derived/current/geometry.json"))
    p.add_argument("--out", default=str(ROOT / "derived/current"), help="plan output folder (src/tirol/paths.py)")
    p.add_argument("--no-render", action="store_true", help="build + save .blend/.glb only")
    p.add_argument("--samples", type=int, default=32, help="EEVEE/Cycles render samples")
    p.add_argument("--exposure", type=float, default=0.0, help="stops added to the pictures (Cycles interiors: 0.6)")
    p.add_argument("--engine", choices=["eevee", "cycles", "workbench"], default="eevee")
    p.add_argument(
        "--device",
        choices=["cpu", "auto", "gpu"],
        default="gpu",
        help="Cycles compute device (default: gpu = Metal/OptiX/CUDA/HIP/oneAPI, CPU when none is found; "
        "auto = same but without Metal; cpu = force CPU)",
    )
    p.add_argument("--threads", type=int, default=0, help="CPU render threads (0 = Blender auto)")
    p.add_argument("--blend-name", default="model", help="stem of the .blend/.glb files in --out/--model-subdir")
    p.add_argument("--model-subdir", default="model", help="subdirectory inside --out for .blend/.glb")
    p.add_argument("--angles", type=int, default=4,
                   help="extra cut-away bird's-eye views around the floor -> <views>/angles/ (0 = none)")  # fmt: skip
    p.add_argument("--style", default=None, help="style profile name or path (enables styled architectural mode)")
    p.add_argument("--lighting", choices=["morning", "afternoon", "overcast", "evening"], default=None,
                   help="override style profile lighting preset")  # fmt: skip
    p.add_argument("--passes", action="store_true",
                   help="export pixel-aligned clay, depth and Freestyle edge passes per eye-level camera")  # fmt: skip
    p.add_argument("--renders-subdir", default="views/neutral",
                   help="subdirectory inside --out for rendered PNGs (default: views/neutral)")  # fmt: skip
    p.add_argument("--passes-dir", default=None,
                   help="folder for --passes output (default: --out/_work/passes/<style or neutral>)")  # fmt: skip
    p.add_argument("--only", default=None,
                   help="comma-separated shot names to render (e.g. eye/living_front,birdseye); default: all")  # fmt: skip
    p.add_argument(
        "--resolution",
        default=f"{DEFAULT_EYE_RES[0]}x{DEFAULT_EYE_RES[1]}",
        help="eye-level render resolution WxH (default: 960x640; bird's-eye/orbit/top scale proportionally)",
    )
    glb_group = p.add_mutually_exclusive_group()
    glb_group.add_argument("--glb", dest="export_glb", action="store_true", default=None, help="force .glb export")
    glb_group.add_argument("--no-glb", dest="export_glb", action="store_false", help="skip .glb export")
    return p.parse_args(argv)


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _ITEM_MATS.clear()
    styled_furniture._PERSON_MATS.clear()
    styled_furniture._GLB_CACHE.clear()
    s = bpy.context.scene
    s.unit_settings.system = "METRIC"
    s.unit_settings.length_unit = "METERS"
    s.unit_settings.scale_length = 1.0


def accent_wall_material(style: dict, hexc: str) -> bpy.types.Material:
    """The style's wall finish (limewash, roughness) in an accent colour; one material per colour."""
    key = f"wall_accent_{hexc.lstrip('#').lower()}"
    if (m := bpy.data.materials.get(key)) is not None:
        return m
    spec = {**(style.get("materials", {}).get("walls") or {"pattern": "limewash", "roughness": 0.88})}
    spec.pop("secondary_color", None)
    spec["color"] = hexc
    return styled_materials.build_pbr_material(key, spec)


# --------------------------------------------------------------------------- scene build
def build(geo: dict, style: dict | None = None) -> dict:
    assert geo.get("units", "mm") == "mm", "geometry.json is expected in mm"
    cols = {n: collection(n) for n in ["Walls", "Floors", "Openings", "Fixtures", "Labels", "Cameras", "Lights"]}
    cols["WallsCutaway"] = collection("WallsCutaway")
    cols["WallsPlanCut"] = collection("WallsPlanCut")
    cols["Ceilings"] = collection("Ceilings")
    report: dict = {"warnings": []}

    styled = style is not None
    smats = styled_materials.build_style_palette(style) if styled else {}

    # walls: neutral uses uniform beige (owner 2026-12-08)
    wall_beige = material("wall_beige", hex_to_linear(WALL_BEIGE), roughness=0.88)
    walls = []
    for w in geo["walls"]:
        mat = smats["walls"] if styled else wall_beige
        top = w["height"] * MM + (CEILING_T if w["height"] >= 2000 else 0.0)
        ob = prism(w["id"], w["polygon"], 0.0, top, cols["Walls"], mat)
        if styled and w.get("paint"):
            paint_faces(ob, w["paint"], lambda hexc: accent_wall_material(style, hexc))
        ob["wall_type"] = w["type"]
        ob["height_m"] = w["height"] * MM
        if "status" in w:
            ob["status"] = w["status"]
        walls.append(ob)

    if geo.get("removed_walls") and not styled:  # diagnostic mode only: ghosts of removed walls
        cols["RemovedWalls"] = collection("RemovedWalls")
        ghost = material("wall_removed_ghost", REMOVED_WALL_COLOUR, roughness=0.6, alpha=0.45)
        for w in geo["removed_walls"]:
            ob = prism(f"{w['id']}_removed", w["polygon"], 0.0, REMOVED_WALL_H, cols["RemovedWalls"], ghost)
            ob["wall_type"] = w.get("type", "")
            ob["status"] = "removed"

    glass = build_openings(geo, walls, cols, smats, styled, CEILING_T, item_mat, report)

    # sectioned copies of the walls: plan cut (top view) and cut-away (bird's-eye view)
    full_cut = hall_stair_partitions(geo)
    for w in walls:
        sectioned_copy(w, PLAN_CUT_Z, cols["WallsPlanCut"], "_plan")
        sectioned_copy(w, 99.0 if w.name in full_cut else CUTAWAY_Z, cols["WallsCutaway"], "_cut")

    # floors + ceilings + labels
    label_mat = material("label", (0.08, 0.08, 0.1), roughness=1.0)
    ceiling_mat = smats["ceiling"] if styled else material("ceiling", (0.95, 0.95, 0.93), roughness=0.9)
    if styled and geo.get("footprint"):
        prism("Floor_threshold_slab", geo["footprint"], -0.024, -0.002, cols["Floors"], smats["floor"])
    item_rings = [clean_ring(it["polygon"]) for it in geo.get("items", [])]
    for f in geo.get("lighting") or []:
        if f.get("type") == "floor_lamp":
            item_rings += [
                [(x * MM + dx, y * MM + dy) for dx, dy in ((-0.2, -0.2), (0.2, -0.2), (0.2, 0.2), (-0.2, 0.2))]
                for x, y in f["points"]
            ]
    ceilings_objs = []
    for i, r in enumerate(geo["rooms"]):
        if styled:
            z = r.get("zone") or ""
            mat = smats["terrace"] if z in ("storage", "technical", "utility") else smats["floor"]
        else:
            rgb = ZONE_COLOURS.get(r.get("zone") or "", ROOM_COLOURS[i % len(ROOM_COLOURS)])
            mat = material(f"floor_{r['id']}", rgb, roughness=0.9)
        fl = prism(f"{r['id']}_floor", r["polygon"], -0.02, 0.0, cols["Floors"], mat)
        fl["room_name"] = r["name"]
        fl["ceiling_height_m"] = r["ceiling_height"] * MM
        if r.get("zone"):
            fl["zone"] = r["zone"]
        ring = clean_ring(r["polygon"])
        area = signed_area(ring)
        x, y = interior_point(ring, item_rings)
        cu = bpy.data.curves.new(f"{r['id']}_label", "FONT")
        cu.body = label_text(r["name"], area)
        cu.align_x, cu.align_y = "CENTER", "CENTER"
        cu.size = 0.28 if area > 5 else 0.13
        cu.materials.append(label_mat)
        lab = bpy.data.objects.new(f"{r['id']}_label", cu)
        lab.location = (x, y, 0.005)
        lab.visible_shadow = False
        cols["Labels"].objects.link(lab)
        ceil_z = r["ceiling_height"] * MM
        c_ob = prism(f"{r['id']}_ceiling", r["polygon"], ceil_z, ceil_z + CEILING_T, cols["Ceilings"], ceiling_mat)
        ceilings_objs.append(c_ob)

    ceilings_objs.extend(_add_ceiling_steps(geo["rooms"], cols["Ceilings"], ceiling_mat, ceiling_t=CEILING_T))

    # roof features (lichtstraat): cut opening in ceilings so daylight pours in
    for rf in geo.get("roof_features", []):
        if rf["kind"] == "rooflight_strip":
            if styled:
                rf_cut = prism(f"{rf['id']}_cut", rf["polygon"], 2.20, 2.75, cols["Openings"])
                rf_cut.hide_render = True
                bpy.context.view_layer.update()
                cut_tops = []
                for c_ob in ceilings_objs:
                    if overlaps(bbox2d(c_ob), bbox2d(rf_cut)) and meshes_intersect(c_ob, rf_cut):
                        cut_tops.append(max((c_ob.matrix_world @ Vector(v)).z for v in c_ob.bound_box))
                        apply_boolean(c_ob, rf_cut)
                rf_cut.hide_set(True)
                kerb_z0 = (
                    max(cut_tops) if cut_tops else adjacent_ceiling(rf["polygon"], geo["rooms"]) + CEILING_T
                ) + 0.001
                _add_rooflight_kerb(rf["id"], rf["polygon"], kerb_z0, 2.61, cols["Ceilings"], ceiling_mat)
                ob = prism(rf["id"], rf["polygon"], 2.58, 2.61, cols["Openings"], glass)
                ob["kind"] = "glass"
            else:
                ob = prism(rf["id"], rf["polygon"], 2.60, 2.63, cols["Openings"], glass)
                ob["kind"] = "glass"

    # fixtures (stairs, koven, chimneys, counters)
    fix_mat = (
        smats["storage_fronts"]
        if styled
        else material("fixture_hatched", (0.62, 0.64, 0.68), roughness=0.9, hatch=True)
    )
    stair_mat = smats["stair"] if styled else material("stair", (0.36, 0.16, 0.22), roughness=0.5)
    runner_mats = (
        (smats["stair_runner_border"], smats["stair_runner"])
        if styled
        else (
            material("stair_runner_border", (0.37, 0.40, 0.13), 0.92),
            material("stair_runner", (0.85, 0.80, 0.71), 0.9),
        )
    )
    for f in geo["fixtures"]:
        kind = f["kind"].lower()
        if "stair" in kind:
            levels = geo.get("levels") or {}
            f2f = (levels.get("first_floor_finish", 2700) - levels.get("ground_floor_finish", 0)) * MM
            panel_mat = smats["walls"] if styled else wall_beige
            build_stair(
                f,
                cols["Fixtures"],
                stair_mat,
                panel_mat=panel_mat,
                upper_coll=cols["Ceilings"],
                upper_z=CUTAWAY_Z,
                runner_mats=runner_mats,
            )
            build_stairwell(
                f,
                f2f,
                ceilings_objs,
                adjacent_ceiling(f["polygon"], geo["rooms"]),
                cols,
                panel_mat,
                ceiling_t=CEILING_T,
            )
            continue
        if "z0" in f or "ceiling" in kind or "koof" in kind:
            z0 = float(f.get("z0", 0.0)) * MM
            z1 = float(f["z1"]) * MM if "z1" in f else adjacent_ceiling(f["polygon"], geo["rooms"])
            overhead = z0 >= 1.5
            top = z1 + CEILING_T if overhead else z1
            # An overhead koof is boxing that hangs from the ceiling against full-height walls: it goes with the
            # full-height wall set (eye-level views + the share-view GLB, which leaves the ceilings out) and is
            # cut away with the walls in the plan / bird's-eye views (it sits above CUTAWAY_Z). Wall paint, not
            # ceiling white, so its drop face and underside read against the ceiling.
            target_coll = cols["Walls"] if overhead else cols["Fixtures"]
            koof_mat = (smats["walls"] if styled else wall_beige) if overhead else fix_mat
            ob = prism(f["id"], f["polygon"], z0, top, target_coll, koof_mat)
            ob["kind"] = f["kind"]
            continue
        if "fireplace" in kind or "chimney" in kind:
            h = adjacent_ceiling(f["polygon"], geo["rooms"])
        elif "counter" in kind:
            h = 0.9
        elif "fridge" in kind or "tall" in kind:
            h = 1.9
        else:
            h = 1.1
        ob = prism(f["id"], f["polygon"], 0.0, h, cols["Fixtures"], fix_mat)
        ob["kind"] = f["kind"]

    # items a lighting-plan pendant replaces (it picks a product for the variant's own pendant_light): skip them
    replaced = {f["replaces_item"] for f in geo.get("lighting") or [] if f.get("replaces_item")}
    if replaced:
        geo = {**geo, "items": [it for it in geo.get("items", []) if it.get("id") not in replaced]}
    if geo.get("items"):
        cols["Items"] = collection("Items")
        cols["ScaleFigures"] = collection("ScaleFigures")
        styled_furniture.mark_own_chairs(geo["items"])
        if styled:
            for it in geo["items"]:
                target_coll = cols["ScaleFigures"] if str(it.get("type", "")).startswith("person_") else cols["Items"]
                try:
                    styled_furniture.build_styled_item(it, target_coll, smats, style)
                except Exception as e:  # noqa: BLE001
                    print(f"[build_model] WARNING styled item {it.get('id')}: {e!r}; fallback block")
                    f = ItemFrame(it, target_coll)
                    f.box(0, 0, 0.0, f.w, f.d, f.h, smats["storage_fronts"])
        else:
            build_items(geo["items"], cols["Items"], scale_coll=cols["ScaleFigures"])

    if geo.get("lighting"):
        cols["Fittings"] = collection("Fittings")
        room_coll = cols.get("Items") or collection("Items")
        n_fit = light_fittings.build_fittings(geo["lighting"], cols["Fittings"], room_coll)
        print(f"[build_model] {n_fit} light fittings from the lighting plan")

    if styled and geo.get("props"):
        n_props = decor_props.build_props(geo["props"], cols.get("Items") or collection("Items"))
        print(f"[build_model] {n_props} decor-trial props")

    bounds = footprint_bounds(geo)
    if styled:
        cols["Exterior"] = collection("Exterior")
        _build_exterior_context(bounds, cols["Exterior"], smats, style=style)
    if geo.get("neighbours"):
        cols["Neighbours"] = collection("Neighbours")
        _build_neighbour_context(geo, cols["Neighbours"], smats if styled else None)

    report["bounds"] = bounds
    return report


# --------------------------------------------------------------------------- neutral variant items (furniture)
_ITEM_MATS: dict = {}


def item_mat(key: str, rgb=None, **kw) -> bpy.types.Material:
    """Shared item material by key (category colour unless rgb is given)."""
    if key not in _ITEM_MATS:
        _ITEM_MATS[key] = material(f"item_{key}", rgb or ITEM_COLOURS.get(key, (0.7, 0.7, 0.7)), **kw)
    return _ITEM_MATS[key]


class ItemFrame:
    """Local frame of a placed item: origin = footprint centre, width along local x, depth along local y,
    FRONT at local -y, rotated `rotation_deg` counter-clockwise. Parts are boxes given in local metres."""

    def __init__(self, it: dict, coll):
        self.it, self.coll = it, coll
        self.cx, self.cy = it["center"][0] * MM, it["center"][1] * MM
        self.a = math.radians(it.get("rotation_deg", 0.0))
        self.w, self.d, self.h = it["w"] * MM, it["d"] * MM, it["h"] * MM
        self.z0 = it.get("z0", 0.0) * MM
        self.n = 0

    def box(self, lx, ly, z0, w, d, h, mat, cyl=False, yaw_deg=0.0) -> bpy.types.Object:
        self.n += 1
        ca, sa = math.cos(self.a), math.sin(self.a)
        loc = (self.cx + lx * ca - ly * sa, self.cy + lx * sa + ly * ca, self.z0 + z0 + h / 2)
        name = f"{self.it['id']}_{self.n:02d}"
        if cyl:
            me = bpy.data.meshes.new(name)
            bm = bmesh.new()
            bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=0.5, radius2=0.5, depth=1.0)
            bm.to_mesh(me)
            bm.free()
            ob = bpy.data.objects.new(name, me)
            ob.location, ob.rotation_euler, ob.scale = loc, Euler((0, 0, self.a + math.radians(yaw_deg))), (w, d, h)
            self.coll.objects.link(ob)
            me.materials.append(mat)
        else:
            ob = box(name, loc, (w, d, h), self.a + math.radians(yaw_deg), self.coll, mat)
        ob["item_id"] = self.it["id"]
        ob["item_type"] = self.it.get("type", "")
        ob["category"] = self.it.get("category", "")
        return ob


def _chairs(f: ItemFrame, mat=None) -> None:
    del mat
    sf = styled_furniture.StyledItemFrame(f.it, f.coll)
    leather, chrome = styled_furniture.leather_material(), styled_furniture.chrome_material()
    for lx, ly, yaw, _accent in styled_furniture.table_chair_slots(f.it, f.w / MM, f.d / MM):
        styled_furniture.cubu_at(sf, lx, ly, yaw, leather, chrome)


def _sofa_l(f: ItemFrame, leg: float, fabric, chaise: bool = False, main_back: bool = True) -> None:
    w, d, h = f.w, f.d, f.h
    leg = min(leg, w, d)
    back, arm, seat_h = min(0.22, leg * 0.25), min(0.18, leg * 0.2), 0.42
    if chaise:
        back, seat_h = min(0.18, leg * 0.2), 0.40
    f.box(-leg / 2, d / 2 - leg / 2, 0.0, w - leg, leg, seat_h, fabric)
    f.box(w / 2 - leg / 2, 0.0, 0.0, leg, d, seat_h, fabric)
    if main_back:
        f.box(-back / 2, d / 2 - back / 2, seat_h, w - back, back, h - seat_h, fabric)
    else:
        f.box(w / 2 - leg / 2 - back / 2, d / 2 - back / 2, seat_h, leg - back, back, h - seat_h, fabric)
    f.box(w / 2 - back / 2, 0.0, seat_h, back, d, h - seat_h, fabric)
    arm_h = max(0.62 - seat_h, 0.05)
    if not chaise:
        f.box(-w / 2 + arm / 2, d / 2 - (leg + back) / 2, seat_h, arm, leg - back, arm_h, fabric)
    f.box(w / 2 - (leg + back) / 2, -d / 2 + arm / 2, seat_h, leg - back, arm, arm_h, fabric)


def _desk_chair(f: ItemFrame, seat_mat, metal) -> None:
    r = min(f.w, f.d) / 2
    for lx, ly, sx, sy in ((0, 0, 2 * r, 0.05), (0, 0, 0.05, 2 * r)):
        f.box(lx, ly, 0.05, sx, sy, 0.035, metal)
    for lx, ly in ((r - 0.03, 0), (-r + 0.03, 0), (0, r - 0.03), (0, -r + 0.03)):
        f.box(lx, ly, 0.0, 0.05, 0.05, 0.05, seat_mat, cyl=True)
    f.box(0, 0, 0.085, 0.06, 0.06, 0.33, metal, cyl=True)
    f.box(0, -0.02, 0.415, 0.50, 0.48, 0.075, seat_mat)
    f.box(0, 0.22, 0.52, 0.46, 0.05, 0.50, seat_mat)
    f.box(0, 0.24, 0.42, 0.08, 0.03, 0.12, metal)
    for sgn in (-1, 1):
        f.box(sgn * 0.26, 0.0, 0.49, 0.03, 0.03, 0.18, metal)
        f.box(sgn * 0.26, 0.0, 0.67, 0.06, 0.26, 0.03, seat_mat)


def _slats(f, it: dict, mat) -> None:
    del it
    sw = SLAT_W * MM
    pitch = SLAT_PITCH * MM
    n = max(2, round((f.w - sw) / pitch) + 1)
    step = (f.w - sw) / (n - 1)
    for k in range(n):
        f.box(-f.w / 2 + sw / 2 + k * step, 0, 0.0, sw, f.d, f.h, mat)


def build_item(it: dict, coll) -> None:
    f = ItemFrame(it, coll)
    t, cat = it.get("type", ""), it.get("category", "")
    w, d, h = f.w, f.d, f.h
    body = item_mat(cat)
    white = item_mat("_white", (0.96, 0.96, 0.96), roughness=0.3)
    dark = item_mat("_dark", (0.12, 0.12, 0.13), roughness=0.4)
    worktop = item_mat("_worktop", (0.22, 0.22, 0.23), roughness=0.4)
    wood = item_mat("_wood", (0.62, 0.46, 0.30), roughness=0.6)
    fabric = item_mat("_fabric", (0.42, 0.54, 0.40), roughness=1.0)
    if it.get("color"):
        hx = it["color"].lstrip("#")
        fabric = body = item_mat(f"_hex_{hx.lower()}", hex_to_linear(it["color"]), roughness=1.0)
    glass = item_mat("_glass", (0.70, 0.86, 0.95), roughness=0.05, alpha=0.35)

    if t in ("kitchen_run", "kitchen_peninsula", "sink_unit", "hob_unit", "dishwasher") or (
        cat == "kitchen" and t not in ("kitchen_island",) and h <= 1.0 and f.z0 == 0
    ):
        top = 0.04
        f.box(0, 0.02, 0.0, w, d - 0.04, h - top, body)
        f.box(0, 0, h - top, w, d, top, worktop)
    elif t == "kitchen_island" and it.get("back_cabinets"):
        top = 0.04
        backs = it["back_cabinets"]
        front_d = max(0.30, d - max(float(b["depth"]) + float(b.get("offset", 0)) for b in backs) * MM)
        f.box(0, -d / 2 + front_d / 2 + 0.01, 0.0, w, front_d - 0.02, h - top, body)
        for mod in (it.get("kitchen") or {}).get("modules", []):
            ovens = [r for r in mod["roles"] if r in ("oven", "oven_compact")]
            if ovens:
                ov_h = 0.595 if "oven" in ovens else 0.455
                lx = -w / 2 + (float(mod["x0"]) + float(mod["w"]) / 2) * MM
                f.box(lx, -d / 2 - 0.004, h - top - 0.02 - ov_h, 0.58, 0.01, ov_h, dark)
        for b in backs:
            x0, x1, bd = float(b["start"]) * MM, float(b["end"]) * MM, float(b["depth"]) * MM
            bo = float(b.get("offset", 0)) * MM
            if x1 - x0 > 0.05 and bd > 0.05:
                f.box(
                    -w / 2 + (x0 + x1) / 2,
                    -d / 2 + front_d + bo + bd / 2 - 0.01,
                    0.0,
                    x1 - x0,
                    bd - 0.02,
                    h - top,
                    body,
                )
        f.box(0, 0, h - top, w, d, top, worktop)
    elif t == "kitchen_island":
        top = 0.04
        f.box(0, -0.12, 0.0, w - 0.1, d - 0.3, h - top, body)
        f.box(0, 0, h - top, w, d, top, worktop)
    elif t == "wall_cabinets":
        f.box(0, 0, 0.0, w, d, h, body)
    elif t == "slat_screen":
        _slats(f, it, item_mat("_slats", (0.86, 0.83, 0.78), roughness=0.6))
    elif t in ("bar_stool",):
        f.box(0, 0, 0.0, 0.06, 0.06, h - 0.05, dark)
        f.box(0, 0, h - 0.05, w, d, 0.05, wood, cyl=True)
    elif t == "sofa_fat_joe":
        styled_furniture.build_fat_joe(
            styled_furniture.StyledItemFrame(it, coll),
            it.get("l_leg", 1000) * MM,
            styled_furniture.velvet_material(it.get("color")),
            dark,
        )
    elif t in ("sofa_fat_joe_right", "sofa_fat_joe_u"):
        styled_furniture.build_fat_joe_chaises(
            styled_furniture.StyledItemFrame(it, coll),
            styled_furniture.velvet_material(it.get("color")),
            dark,
            left=t == "sofa_fat_joe_u",
            right=True,
        )
    elif t == "sofa_l_rose_velvet":
        styled_furniture.build_rose_l(
            styled_furniture.StyledItemFrame(it, coll),
            styled_furniture.velvet_material(it.get("color") or styled_furniture.ROSE_VELVET_COLOUR),
            dark,
            wood,
            gold=styled_furniture.chenille_material(styled_furniture.ROSE_GOLD_COLOUR),
        )
    elif t in ("sofa_l", "sofa_chaise_l") or it.get("l_leg"):
        _sofa_l(f, it.get("l_leg", 950) * MM, fabric, chaise=t == "sofa_chaise_l")
    elif t == "armchair_luca":
        styled_furniture.build_luca(
            styled_furniture.StyledItemFrame(it, coll), styled_furniture.chenille_material(it.get("color")), dark
        )
    elif t == "armchair_evani":
        styled_furniture.build_evani(
            styled_furniture.StyledItemFrame(it, coll),
            styled_furniture.chenille_material(it.get("color") or styled_furniture.EVANI_COLOUR),
            styled_furniture.chrome_material(),
            styled_furniture.canvas_material(),
        )
    elif t == "dining_table_organic":
        styled_furniture.build_organic_table(
            styled_furniture.StyledItemFrame(it, coll), styled_furniture.lacquer_material()
        )
        _chairs(f, item_mat("_chair", (0.30, 0.30, 0.32), roughness=0.7))
    elif t == "ottoman":
        f.box(0, 0, 0.0, w * 0.9, d * 0.9, 0.06, dark)
        f.box(0, 0, 0.06, w, d, h - 0.06, fabric)
    elif t.startswith("sofa") or t == "armchair":
        arm = min(0.18, w * 0.15)
        back = min(0.22, d * 0.25)
        f.box(0, -back / 2, 0.0, w, d - back, 0.42, fabric)
        f.box(0, -d / 2 + back / 2 + (d - back), 0.0, w, back, h, fabric)
        for sgn in (1,) if t == "sofa_chaise_end" else (-1, 1):
            f.box(sgn * (w / 2 - arm / 2), 0.0, 0.0, arm, d, 0.62, fabric)
        if t == "sofa_corner":
            f.box(w / 2 - 0.45, -d / 2 + 0.45, 0.0, 0.9, 0.9, 0.42, fabric)
    elif t.startswith("dining_table") or t == "desk":
        legs = 0.06
        if t.startswith("dining_table_round"):
            f.box(0, 0, h - 0.04, w, d, 0.04, wood, cyl=True)
            f.box(0, 0, 0.0, 0.12, 0.12, h - 0.04, wood, cyl=True)
            _chairs(f, item_mat("_chair", (0.30, 0.30, 0.32), roughness=0.7))
            return
        f.box(0, 0, h - 0.04, w, d, 0.04, wood)
        for sx in (-1, 1):
            for sy in (-1, 1):
                f.box(sx * (w / 2 - legs), sy * (d / 2 - legs), 0.0, legs, legs, h - 0.04, wood)
        if t != "desk":
            _chairs(f, item_mat("_chair", (0.30, 0.30, 0.32), roughness=0.7))
    elif t == "desk_chair":
        _desk_chair(f, dark, item_mat("_chrome", (0.75, 0.75, 0.78), roughness=0.15))
    elif t == "dining_chair":
        styled_furniture.build_cubu(
            styled_furniture.StyledItemFrame(it, coll),
            styled_furniture.leather_material(it.get("color")),
            styled_furniture.chrome_material(),
        )
    elif t == "armchair_mani":
        fur, tufts = styled_furniture.mani_materials()
        styled_furniture.build_mani(
            styled_furniture.StyledItemFrame(it, coll), fur, tufts, styled_furniture.chrome_material()
        )
    elif t == "armchair_plump":
        styled_furniture.build_plump(
            styled_furniture.StyledItemFrame(it, coll),
            styled_furniture.velvet_material(it.get("color") or styled_furniture.PLUMP_COLOUR),
        )
    elif t == "bench":
        f.box(0, 0, 0.0, w, d, h, wood)
    elif t == "bench_cabinet":
        plinth, top_t = 0.06, 0.04
        body_h = max(0.15, h - plinth - top_t)
        f.box(0, 0.02, 0.0, w - 0.02, d - 0.06, plinth, dark)
        f.box(0, 0.0, plinth, w, d, body_h, body)
        n_bays = max(2, round(w / 0.65))
        bay_w = w / n_bays
        for k in range(n_bays):
            cx = -w / 2 + (k + 0.5) * bay_w
            f.box(cx, -d / 2 - 0.008, plinth + body_h - 0.045, min(0.18, bay_w * 0.34), 0.016, 0.012, dark)
            if k > 0:
                f.box(-w / 2 + k * bay_w, -d / 2 - 0.002, plinth, 0.006, 0.006, body_h, dark)
        f.box(0, 0, plinth + body_h, w, d, top_t, wood)
    elif t == "coffee_table":
        f.box(0, 0, h - 0.04, w, d, 0.04, wood)
        f.box(0, 0, 0.0, w - 0.1, d - 0.1, h - 0.04, item_mat("_wood_dark", (0.42, 0.30, 0.20)))
    elif t == "side_table":
        f.box(0, 0, h - 0.03, w, d, 0.03, wood, cyl=True)
        f.box(0, 0, 0.0, w * 0.55, d * 0.55, 0.02, dark, cyl=True)
        f.box(0, 0, 0.02, 0.05, 0.05, h - 0.05, dark, cyl=True)
    elif t == "side_table_pilastro":
        # Kartell Pilastro: three rounded rings on a ~0.70 dia core; ring/core heights as fractions of H, measured on
        # the loods5.nl cutout photo (model/products/side_table_pilastro.json). Rings: 3 stacked discs read as round.
        pink = body if it.get("color") else item_mat("_pilastro_pink", hex_to_linear("#C8A4B4"), roughness=0.15)
        z = 0.0
        for part, frac in (("ring", 0.21), ("core", 0.22), ("ring", 0.17), ("core", 0.23), ("ring", 0.17)):
            ph = h * frac
            if part == "core":
                f.box(0, 0, z, w * 0.70, d * 0.70, ph, pink, cyl=True)
            else:
                f.box(0, 0, z, w * 0.86, d * 0.86, ph * 0.2, pink, cyl=True)
                f.box(0, 0, z + ph * 0.2, w, d, ph * 0.6, pink, cyl=True)
                f.box(0, 0, z + ph * 0.8, w * 0.86, d * 0.86, ph * 0.2, pink, cyl=True)
            z += ph
    elif t == "plant_hanging":
        green = item_mat("_foliage", (0.30, 0.48, 0.26), roughness=0.9)
        pot = min(w, d) * 0.6
        f.box(0, d / 4, h + 0.15, 0.03, d / 2, 0.03, dark)
        f.box(0, d / 2 - 0.01, h + 0.05, 0.06, 0.02, 0.16, dark)
        f.box(0, 0, h, 0.01, 0.01, 0.15, dark, cyl=True)
        f.box(0, 0, h - 0.20, pot, pot, 0.20, white, cyl=True)
        f.box(0, 0, h - 0.30, w * 0.8, d * 0.8, 0.18, green, cyl=True)
        for sx, sy, ln in ((1, 0, 1.0), (-1, 0.3, 0.75), (0.2, 1, 0.9), (-0.3, -1, 0.6), (0.7, -0.7, 0.8)):
            r = w * 0.36
            f.box(sx * r, sy * r, (h - 0.25) * (1 - ln), 0.05, 0.05, (h - 0.25) * ln, green)
    elif t == "tv_wall":
        f.box(0, 0.005, 0.0, w, d - 0.01, h, dark)
    elif t == "tv_unit":
        f.box(0, 0, 0.0, w, d, h, wood)
        tv_w = min(1.45, w * 0.8)
        f.box(0, d / 2 - 0.12, h, tv_w, 0.05, 0.82, dark)
    elif t in ("rug", "rug_round"):
        rug = body if it.get("color") else item_mat("_rug", (0.78, 0.72, 0.62), roughness=1.0)
        f.box(0, 0, 0.0, w, d, max(h, 0.008), rug, cyl=t == "rug_round")
    elif t == "wall_art" and wall_art.build_art_item(it, coll, textured=False):
        pass
    elif t == "wall_art":
        f.box(0, 0, 0.0, w, d, h, wood)
        f.box(0, -d * 0.3, 0.04, w - 0.08, d * 0.5, h - 0.08, body if it.get("color") else dark)
    elif t == "toilet_bowl_wall_hung":
        f.box(0, 0, 0.22, w, d, 0.18, white)
        f.box(0, d / 2 - 0.005, 0.95, 0.25, 0.010, 0.17, white)
    elif t in ("toilet_wall_hung", "toilet_floor"):
        if t == "toilet_wall_hung":
            frame = 0.15
            f.box(0, d / 2 - frame / 2, 0.0, w, frame, 1.1, item_mat("_frame", (0.80, 0.80, 0.80)))
            f.box(0, -frame / 2, 0.22, w * 0.9, d - frame, 0.18, white)
        else:
            f.box(0, d / 2 - 0.09, 0.0, w, 0.18, h, white)
            f.box(0, -0.09, 0.0, w * 0.6, d - 0.18, 0.40, white)
    elif t == "wall_tiles":
        f.box(0, 0, 0.0, w, d, h, item_mat("_tiles", (0.86, 0.83, 0.78), roughness=0.3))
    elif t == "wc_wall_cabinet":
        f.box(0, 0, 0.0, w, d, h, body if it.get("color") else item_mat("storage"))
        f.box(0, -d / 2 - 0.001, 0.0, 0.004, 0.002, h, dark)
    elif t in ("washbasin", "washbasin_double", "hand_basin"):
        f.box(0, 0, 0.0, 0.05 if t == "hand_basin" else w * 0.9, 0.05, 0.70, item_mat("_frame", (0.80, 0.80, 0.80)))
        f.box(0, 0, 0.70, w, d, h - 0.70, white)
        f.box(0, d / 2 - 0.01, h, w, 0.02, 0.60, item_mat("_mirror", (0.80, 0.88, 0.92), roughness=0.05))
    elif t == "shower":
        f.box(0, 0, 0.0, w, d, 0.04, item_mat("_tray", (0.86, 0.86, 0.84), roughness=0.4))
        f.box(-w * 0.2, -d / 2 + 0.01, 0.04, w * 0.6, 0.012, h - 0.04, glass)
        f.box(0, d / 2 - 0.03, 1.2, 0.05, 0.05, 0.8, item_mat("_chrome", (0.75, 0.75, 0.78), roughness=0.15))
    elif t == "bathtub":
        f.box(0, 0, 0.0, w, d, h, white)
        f.box(0, 0, h - 0.02, w - 0.14, d - 0.14, 0.025, item_mat("_tub_in", (0.78, 0.86, 0.90), roughness=0.2))
    elif t == "bed_double" or cat == "bedroom":
        f.box(0, 0, 0.0, w, d, 0.30, wood)
        f.box(0, -0.02, 0.30, w - 0.04, d - 0.08, max(h - 0.30, 0.15), white)
        f.box(0, d / 2 - 0.04, 0.0, w, 0.08, 0.95, item_mat("bedroom"))
        f.box(0, d / 2 - 0.35, h, w - 0.2, 0.40, 0.08, item_mat("_pillow", (0.88, 0.88, 0.92)))
    elif t == "curtain":
        styled_furniture.build_curtain(
            styled_furniture.StyledItemFrame(it, coll),
            styled_furniture.linen_material(it.get("color")),
            item_mat("_chrome", (0.75, 0.75, 0.78), roughness=0.15),
        )
    elif t == "styling":
        decor_props.build_item(it, coll)
    elif t == "wall_light":
        styled_furniture.build_wall_light(
            styled_furniture.StyledItemFrame(it, coll), styled_furniture.opal_glass_material()
        )
    elif t == "floor_lamp":
        bulb = bpy.data.materials.get("floor_lamp_bulb") or styled_materials.warm_emission("floor_lamp_bulb", 10.0)
        styled_furniture.build_floor_lamp(
            styled_furniture.StyledItemFrame(it, coll), styled_furniture.lamp_lacquer_material(it.get("color")), bulb
        )
    elif t == "stove":
        f.box(0, 0, 0.0, w, d, h, dark)
        f.box(0, 0, h, 0.15, 0.15, 2.35 - h - f.z0, dark, cyl=True)
    elif t in ("washing_machine", "dryer", "washer_dryer_stack"):
        f.box(0, 0, 0.0, w, d, h, item_mat("appliance"))
        for k in range(2 if t == "washer_dryer_stack" else 1):
            f.box(0, -d / 2, 0.25 + k * 0.85, 0.32, 0.02, 0.32, dark, cyl=False)
    else:
        f.box(0, 0, 0.0, w, d, h, body)
        if h > 1.2 and cat in ("kitchen", "appliance", "storage"):
            f.box(0, -d / 2, 0.0, 0.01, 0.006, h, dark)


def build_items(items: list[dict], coll, scale_coll=None) -> None:
    for it in items:
        if str(it.get("type", "")).startswith("person_"):
            styled_furniture.build_person(it, scale_coll or coll)
            continue
        try:
            build_item(it, coll)
        except Exception as e:  # noqa: BLE001 - one odd item must not break the build: draw a plain block
            print(f"[build_model] WARNING item {it.get('id')}: {e!r}; drawn as a plain block")
            f = ItemFrame(it, coll)
            f.box(0, 0, 0.0, f.w, f.d, f.h, item_mat(it.get("category", "")))


# --------------------------------------------------------------------------- render & CLI
def render_all(
    out: Path,
    cams: dict,
    cols: dict,
    aspect_top: float,
    variant: bool = False,
    styled: bool = False,
    renders_subdir: str = "views/neutral",
    passes_dir: Path | None = None,
    only: set[str] | None = None,
    eye_res: tuple[int, int] = DEFAULT_EYE_RES,
) -> list[Path]:
    s = bpy.context.scene
    rdir = out / renders_subdir
    rdir.mkdir(parents=True, exist_ok=True)
    lc = {c.name: c for c in bpy.context.view_layer.layer_collection.children}
    shots = build_shots(cams, aspect_top, variant=variant, styled=styled, only=only, eye_res=eye_res)
    if not styled:
        angles_dir = rdir / "angles"
        has_angles = any(k.startswith("angles/") for k, *_ in shots)
        if angles_dir.is_dir() and not only:  # drop views of an earlier run with a different --angles
            for old in angles_dir.glob("*.png"):
                old.unlink()
        if has_angles:
            angles_dir.mkdir(exist_ok=True)
    orig_lc = {name: c.exclude for name, c in lc.items()}
    orig_hide = {ob: ob.hide_render for ob in [*cols["Openings"].objects, *cols["Lights"].objects]}
    orig_label_z = {lab: lab.location.z for lab in cols["Labels"].objects}
    has_shadows = hasattr(s, "display") and hasattr(s.display, "shading")
    orig_show_shadows = s.display.shading.show_shadows if has_shadows else None
    files = []
    wall_sets = ["Walls", "WallsPlanCut", "WallsCutaway"]
    try:
        for key, (rx, ry), wall_set, ceilings, label_z, show_ext in shots:
            for name in wall_sets:
                lc[name].exclude = name != wall_set
            lc["Ceilings"].exclude = not ceilings
            if "Fittings" in lc:
                lc["Fittings"].exclude = not ceilings
            lc["Labels"].exclude = label_z is None
            if "Exterior" in lc:
                lc["Exterior"].exclude = not show_ext
            if "Neighbours" in lc:
                lc["Neighbours"].exclude = key == "top_ortho"
            if "ScaleFigures" in lc:
                lc["ScaleFigures"].exclude = ceilings and (styled or key.startswith("eye/"))
            for lab in cols["Labels"].objects:
                lab.location.z = label_z if label_z is not None else 0.005
            if s.render.engine == "BLENDER_WORKBENCH":
                s.display.shading.show_shadows = label_z != LABEL_Z_TOP
            for ob in cols["Openings"].objects:
                if ob.get("kind") in ("glass", "frame", "door_leaf", "door_handle"):
                    ob.hide_render = wall_set in ("WallsCutaway", "WallsPlanCut")
            for ob in cols["Lights"].objects:
                if ob.get("interior_fill"):
                    ob.hide_render = not ceilings
            s.camera = cams[key]
            s.render.resolution_x, s.render.resolution_y = rx, ry
            s.render.resolution_percentage = 100
            f = rdir / f"{key}.png"
            f.parent.mkdir(parents=True, exist_ok=True)
            s.render.filepath = str(f)
            t_shot = time.monotonic()
            bpy.ops.render.render(write_still=True)
            files.append(f)
            print(f"[build_model] rendered {f} ({time.monotonic() - t_shot:.1f}s)")
        if passes_dir is not None:
            files += render_conditioning_passes(passes_dir, cams, cols, res=eye_res, only=only)
    finally:
        for name, excl in orig_lc.items():
            lc[name].exclude = excl
        for ob, hidden in orig_hide.items():
            ob.hide_render = hidden
        for lab, z in orig_label_z.items():
            lab.location.z = z
        if has_shadows:
            s.display.shading.show_shadows = orig_show_shadows
    lc["Walls"].exclude = False
    for name in ["WallsPlanCut", "WallsCutaway", "Ceilings"]:
        lc[name].exclude = True
    for lab in cols["Labels"].objects:
        lab.location.z = 0.005
    lc["Labels"].exclude = False
    default_cam = "birdseye" if variant else "birdseye_cutaway"
    if default_cam in cams:
        s.camera = cams[default_cam]
    return files


def main() -> None:
    t_start = time.monotonic()
    args = parse_args()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    geo = json.loads(Path(args.geometry).read_text())
    style = load_style_json(args.style)

    reset_scene()
    t_build = time.monotonic()
    report = build(geo, style=style)
    build_s = time.monotonic() - t_build
    cols = {c.name: c for c in bpy.data.collections}
    lc = {c.name: c for c in bpy.context.view_layer.layer_collection.children}
    for name in ["WallsPlanCut", "WallsCutaway", "Ceilings"]:
        lc[name].exclude = True
    variant = geo.get("variant") if isinstance(geo.get("variant"), dict) else None
    scene_info = setup_scene(
        report["bounds"],
        cols,
        args.engine,
        args.samples,
        variant,
        angles=args.angles,
        geo=geo,
        style=style,
        lighting_override=args.lighting,
        device=args.device,
        threads=args.threads,
    )

    bpy.context.scene.view_settings.exposure += args.exposure + float(geo.get("trial", {}).get("exposure", 0.0))

    for w in report["warnings"]:
        print(f"[build_model] WARNING {w}")
    for oid, hit in report.get("cuts", {}).items():
        print(f"[build_model] opening {oid} cut into {hit}")

    if variant is not None:
        print(f"[build_model] variant {variant.get('name')}: {len(geo.get('items', []))} items, "
              f"{len(geo.get('removed_walls', []))} removed walls"
              + (f", style={style.get('name')}" if style else ""))  # fmt: skip
    stem = f"{args.blend_name}_{style['name']}" if style else args.blend_name
    model_dir = out / args.model_subdir
    model_dir.mkdir(parents=True, exist_ok=True)
    glb, blend = model_dir / f"{stem}.glb", model_dir / f"{stem}.blend"
    do_glb = args.export_glb if args.export_glb is not None else (style is None)
    if do_glb:
        t_glb = time.monotonic()
        export_glb(glb)
        print(f"[build_model] exported {glb} ({time.monotonic() - t_glb:.1f}s)")
    passes_dir = None
    if args.passes:
        passes_dir = (
            Path(args.passes_dir) if args.passes_dir else out / "_work/passes" / (style["name"] if style else "neutral")
        )
    if not args.no_render:
        render_all(
            out,
            scene_info["cams"],
            cols,
            scene_info["aspect_top"],
            variant=variant is not None,
            styled=style is not None,
            renders_subdir=args.renders_subdir,
            passes_dir=passes_dir,
            only={x.strip() for x in args.only.split(",") if x.strip()} if args.only else None,
            eye_res=parse_resolution(args.resolution),
        )
    bpy.context.preferences.filepaths.save_version = 0  # no .blend1 backups
    bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True)
    print(f"[build_model] saved {blend} (build {build_s:.1f}s, total {time.monotonic() - t_start:.1f}s)")


if __name__ == "__main__":
    main()
