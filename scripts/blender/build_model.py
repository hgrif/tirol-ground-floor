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
import itertools
import json
import math
import sys
import time
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parents[1]
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(ROOT / "src") not in sys.path:  # pure-Python plan helpers (tirol.stair) shared with the 2D/Pascal side
    sys.path.append(str(ROOT / "src"))

import decor_props
import furniture as styled_furniture
import garden_photo
import light_fittings
import materials as styled_materials
import wall_art
from shots import LABEL_Z_TOP, build_shots, label_text

from tirol.stair import runner_strips

MM = 0.001  # mm -> m
SLAT_W, SLAT_PITCH = 30, 130  # slat_screen fins (mm): owner 2026-12-04 "open it up"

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
DEFAULT_EYE_RES = (960, 640)  # 3:2 default for fast Blender renders (override via --resolution WxH)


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


# --------------------------------------------------------------------------- helpers
def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    root = Path(__file__).resolve().parents[2]
    p = argparse.ArgumentParser(prog="build_model.py")
    p.add_argument("--geometry", default=str(root / "derived/current/geometry.json"))
    p.add_argument("--out", default=str(root / "derived/current"), help="plan output folder (src/tirol/paths.py)")
    p.add_argument("--no-render", action="store_true", help="build + save .blend/.glb only")
    p.add_argument("--samples", type=int, default=32, help="EEVEE/Cycles render samples")
    p.add_argument("--exposure", type=float, default=0.0, help="stops added to the pictures (Cycles interiors: 0.6)")
    p.add_argument("--engine", choices=["eevee", "cycles", "workbench"], default="eevee")
    p.add_argument(
        "--device",
        choices=["cpu", "auto", "gpu"],
        default="cpu",
        help="Cycles compute device (default: cpu; auto/gpu enables GPU backends where supported)",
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


def load_style_json(style_arg: str | None) -> dict | None:
    if not style_arg:
        return None
    p = Path(style_arg)
    if not p.exists():
        root = Path(__file__).resolve().parents[2]
        cand = root / "model/styles" / f"{p.stem}.json"
        if cand.exists():
            p = cand
    if not p.exists():
        raise SystemExit(f"style profile not found: {style_arg}")
    raw = json.loads(p.read_text())
    if raw.get("extends"):  # same merge as tirol.style.model.resolve_style_json
        parent = load_style_json(raw["extends"])
        merged = {**parent, **raw}
        for key in ("materials", "furniture_assets", "reference_boards"):
            merged[key] = {**parent.get(key, {}), **raw.get(key, {})}
        return merged
    return raw


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _ITEM_MATS.clear()
    styled_furniture._PERSON_MATS.clear()
    styled_furniture._GLB_CACHE.clear()
    s = bpy.context.scene
    s.unit_settings.system = "METRIC"
    s.unit_settings.length_unit = "METERS"
    s.unit_settings.scale_length = 1.0


def collection(name: str, parent: bpy.types.Collection | None = None) -> bpy.types.Collection:
    c = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(c)
    return c


def signed_area(pts: list[tuple[float, float]]) -> float:
    return 0.5 * sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]))


def clean_ring(poly_mm: list[list[float]]) -> list[tuple[float, float]]:
    """mm -> m, drop closing duplicate / consecutive duplicates, make counter-clockwise."""
    pts: list[tuple[float, float]] = []
    for x, y in poly_mm:
        p = (x * MM, y * MM)
        if not pts or math.dist(p, pts[-1]) > 1e-6:
            pts.append(p)
    if len(pts) > 1 and math.dist(pts[0], pts[-1]) < 1e-6:
        pts.pop()
    if signed_area(pts) < 0:
        pts.reverse()
    return pts


def prism(name: str, poly_mm, z0: float, z1: float, coll, material=None) -> bpy.types.Object:
    """Closed, outward-facing prism from a 2D polygon (any simple polygon, concave allowed)."""
    ring = clean_ring(poly_mm)
    bm = bmesh.new()
    bottom = [bm.verts.new((x, y, z0)) for x, y in ring]
    top = [bm.verts.new((x, y, z1)) for x, y in ring]
    bm.faces.new(list(reversed(bottom)))  # normal -z
    bm.faces.new(top)  # normal +z
    n = len(ring)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bottom[i], bottom[j], top[j], top[i]))
    bm.normal_update()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    if material:
        me.materials.append(material)
    return ob


def _seg_dist(p, a, b) -> float:
    ax, ay, bx, by = *a, *b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def paint_faces(ob: bpy.types.Object, paint: list[dict], mat_for) -> int:
    """Accent paint (geometry.json walls[].paint, variant `walls_paint`): give the prism's vertical faces that lie on
    a painted face line the accent material. ``mat_for(hex)`` -> material. Returns the number of faces painted."""
    me = ob.data
    n = 0
    for spec in paint:
        line = [(x * MM, y * MM) for x, y in spec["face"]]
        mat = mat_for(spec["color"])
        if mat.name not in me.materials:
            me.materials.append(mat)
        idx = list(me.materials).index(mat)
        for poly in me.polygons:
            if abs(poly.normal.z) > 0.5:
                continue
            c = poly.center
            if min(_seg_dist((c.x, c.y), a, b) for a, b in itertools.pairwise(line)) < 0.003:
                poly.material_index = idx
                n += 1
    return n


def box(name: str, center, size, angle: float, coll, material=None) -> bpy.types.Object:
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = center
    ob.rotation_euler = Euler((0, 0, angle))
    ob.scale = size
    coll.objects.link(ob)
    if material:
        me.materials.append(material)
    return ob


def material(name: str, rgb, roughness=0.8, alpha=1.0, hatch=False) -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.diffuse_color = (*rgb, alpha)  # used by Workbench + glTF fallback
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = "BLENDED"
    if hatch:  # diagonal stripes in object space -> "hatched" look in the renders
        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.wave_type = "BANDS"
        wave.bands_direction = "DIAGONAL"
        wave.inputs["Scale"].default_value = 6.0
        coord = nt.nodes.new("ShaderNodeTexCoord")
        nt.links.new(coord.outputs["Object"], wave.inputs["Vector"])
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        ramp.color_ramp.elements[0].color = (*[c * 0.55 for c in rgb], 1)
        ramp.color_ramp.elements[1].position = 0.35
        ramp.color_ramp.elements[1].color = (*rgb, 1)
        nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return m


def interior_point(ring: list[tuple[float, float]], obstacles=()) -> tuple[float, float]:
    """Point well inside a (possibly concave) polygon: grid search for max distance to the edges.

    `obstacles` (rings in m, e.g. furniture footprints) count as extra edges, and points inside them are skipped,
    so a label lands in free floor space where possible.
    """

    def inside(x, y):
        c = False
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                c = not c
        return c

    def inside_ring(r, x, y):
        c = False
        for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                c = not c
        return c

    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    bb = (min(xs), min(ys), max(xs), max(ys))
    obstacles = [o for o in obstacles if overlaps(bb, (min(p[0] for p in o), min(p[1] for p in o),
                                                       max(p[0] for p in o), max(p[1] for p in o)))]  # fmt: skip
    edges = [e for r in [ring, *obstacles] for e in zip(r, r[1:] + r[:1])]

    def edge_dist(x, y):
        best = float("inf")
        for (x1, y1), (x2, y2) in edges:
            dx, dy = x2 - x1, y2 - y1
            t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy or 1)))
            best = min(best, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
        return best

    minx, maxx = min(xs), max(xs)
    miny, maxy = min(ys), max(ys)
    best, best_d = (sum(xs) / len(xs), sum(ys) / len(ys)), -1.0
    # 2-stage coarse-to-fine grid search: ~12x faster than a single 41x41 grid with equal or finer precision
    n_coarse = 14
    dx_c, dy_c = (maxx - minx) / n_coarse, (maxy - miny) / n_coarse
    for i in range(n_coarse + 1):
        x = minx + dx_c * i
        for j in range(n_coarse + 1):
            y = miny + dy_c * j
            if inside(x, y) and not any(inside_ring(o, x, y) for o in obstacles):
                d = edge_dist(x, y)
                if d > best_d:
                    best, best_d = (x, y), d
    if best_d >= 0.0:
        bx, by = best
        for i in range(-2, 3):
            x = bx + dx_c * i * 0.25
            for j in range(-2, 3):
                y = by + dy_c * j * 0.25
                if inside(x, y) and not any(inside_ring(o, x, y) for o in obstacles):
                    d = edge_dist(x, y)
                    if d > best_d:
                        best, best_d = (x, y), d
    return best


def bbox2d(ob) -> tuple[float, float, float, float]:
    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    return min(p.x for p in pts), min(p.y for p in pts), max(p.x for p in pts), max(p.y for p in pts)


def overlaps(a, b, eps=1e-4) -> bool:
    return a[0] < b[2] - eps and b[0] < a[2] - eps and a[1] < b[3] - eps and b[1] < a[3] - eps


def _bvh(ob) -> BVHTree:
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.transform(ob.matrix_world)
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    return tree


def meshes_intersect(a, b) -> bool:
    """True if the surfaces of a and b intersect (a cutter fully inside a wall cannot happen: depth > thickness)."""
    return bool(_bvh(a).overlap(_bvh(b)))


def apply_boolean(target, cutter) -> None:
    mod = target.modifiers.new(f"cut_{cutter.name}", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    solvers = {e.identifier for e in mod.bl_rna.properties["solver"].enum_items}
    mod.solver = "MANIFOLD" if "MANIFOLD" in solvers else "EXACT"
    mod.object = cutter
    with bpy.context.temp_override(object=target, active_object=target, selected_objects=[target]):
        bpy.ops.object.modifier_apply(modifier=mod.name)


# --------------------------------------------------------------------------- build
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
    """Closed solid door leaf (+ lever handle on both sides) in an interior door opening (opening.leaf == "closed")."""
    z0, z1 = o["z0"] * MM, o["z1"] * MM
    cx, cy = o["center"][0] * MM, o["center"][1] * MM
    length = o["length"] * MM
    ang = o["angle_rad"]
    ca, sa = math.cos(ang), math.sin(ang)
    lt = 0.04  # leaf thickness
    gap = 0.004
    hinge_end = (o.get("swing") or {}).get("hinge", "start")
    # local u runs along the wall path direction; "start" = lower x/y value of the opening range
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


def _opening_bar(o: dict, coll, name: str, u: float, v: float, zc: float, size, mat, kind: str):
    """Box in an opening's frame: u along the wall, v across it (towards the +v side), centred at height zc."""
    ang = o["angle_rad"]
    ca, sa = math.cos(ang), math.sin(ang)
    cx, cy = o["center"][0] * MM, o["center"][1] * MM
    ob = box(f"{o['id']}_{name}", (cx + u * ca - v * sa, cy + u * sa + v * ca, zc), size, ang, coll, mat)
    ob["kind"] = kind
    return ob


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
    """Interior door "fluted_oak" (owner reference photo 2026-12-10): oak lining over the full wall depth, flush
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
    """Flush full-height cabinet-style door panel (opening.leaf == "cabinet") matching adjacent wardrobe fronts."""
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


def _add_photo_backdrop(
    name: str,
    corners: list[tuple[float, float, float]],
    image_path: Path,
    coll,
    strength: float = 1.25,
    u_range: tuple[float, float] = (0.0, 1.0),
) -> bpy.types.Object:
    """Create a UV-mapped photo backdrop quad visible through glazing without blocking sun or diffuse bounce."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    verts = [bm.verts.new(c) for c in corners]
    face = bm.faces.new(verts)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    u0, u1 = u_range
    uvs = [(u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0)]
    for loop, uv in zip(face.loops, uvs):
        loop[uv_layer].uv = uv
    bm.to_mesh(me)
    bm.free()

    mat = bpy.data.materials.new(f"mat_{name}")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = strength
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(image_path), check_existing=True)
    tex.extension = "EXTEND"
    nt.links.new(tex.outputs["Color"], emit.inputs["Color"])
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    if hasattr(mat, "cycles") and hasattr(mat.cycles, "emission_sampling"):
        mat.cycles.emission_sampling = "NONE"  # visual backdrop only; keep out of Cycles light tree

    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    me.materials.append(mat)
    # Visible directly and through window glass / reflections, but never casts shadows or blocks sky diffuse light
    ob.visible_shadow = False
    ob.visible_diffuse = False
    ob.visible_camera = True
    ob.visible_glossy = True
    ob.visible_transmission = True
    return ob


def _resolve_repo_path(rel: str | None) -> Path | None:
    if not rel:
        return None
    p = Path(rel)
    if not p.is_absolute():
        p = ROOT / p
    return p if p.exists() else None


def _build_exterior_context(bounds, coll, mats: dict, style: dict | None = None) -> None:
    """Terrace, lawn, and either real site photo backdrops (if configured in style.exterior) or simple hedges."""
    minx, miny, maxx, maxy = bounds
    # Garden terrace right behind extension (+y) + lush lawn beyond
    terrace_poly = [
        [(minx - 3.0) / MM, (maxy - 5.5) / MM],
        [(maxx + 3.0) / MM, (maxy - 5.5) / MM],
        [(maxx + 3.0) / MM, garden_photo.TERRACE_EDGE_Y / MM],
        [(minx - 3.0) / MM, garden_photo.TERRACE_EDGE_Y / MM],
    ]
    prism("Ext_terrace", terrace_poly, -0.08, -0.03, coll, mats["garden_paving"])

    lawn_poly = [
        [(minx - 8.0) / MM, (miny - 8.0) / MM],
        [(maxx + 8.0) / MM, (miny - 8.0) / MM],
        [(maxx + 8.0) / MM, (maxy + 12.0) / MM],
        [(minx - 8.0) / MM, (maxy + 12.0) / MM],
    ]
    prism("Ext_lawn", lawn_poly, -0.14, -0.09, coll, mats["garden_lawn"])

    ext_cfg = (style or {}).get("exterior") or {}
    rear_img = _resolve_repo_path(ext_cfg.get("rear_view_backdrop"))
    front_img = _resolve_repo_path(ext_cfg.get("front_view_backdrop"))

    if rear_img is not None:
        # The greenery stands where the hedge really is, at true scale (garden_photo.py); the side wings continue it
        # mirrored from the corners, so oblique views through the bay glazing don't run off the edge.
        x0, x1, z0, z1 = garden_photo.backdrop_rect()
        y_rear, y_near = garden_photo.HEDGE_Y, maxy - 6.5
        u_wing = (y_rear - y_near) / (x1 - x0)
        for name, (ax, ay), (bx, by), u_range in (
            ("Ext_rear_garden_photo", (x0, y_rear), (x1, y_rear), (0.0, 1.0)),
            ("Ext_left_garden_photo", (x0, y_near), (x0, y_rear), (u_wing, 0.0)),
            ("Ext_right_garden_photo", (x1, y_rear), (x1, y_near), (1.0, 1.0 - u_wing)),
        ):
            corners = [(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)]
            _add_photo_backdrop(name, corners, rear_img, coll, strength=1.25, u_range=u_range)
    else:
        # Soft garden hedge/fence backdrop at rear & left so eye-level glazing sees natural greenery
        box(
            "Ext_rear_hedge",
            ((minx + maxx) / 2, maxy + 6.5, 1.15),
            (maxx - minx + 12.0, 0.6, 2.3),
            0.0,
            coll,
            mats["foliage"],
        )
        box(
            "Ext_left_hedge",
            (minx - 3.2, (miny + maxy) / 2 + 2.0, 1.1),
            (0.6, maxy - miny + 10.0, 2.2),
            0.0,
            coll,
            mats["foliage"],
        )

    if front_img is not None:
        # Front street view (-y, viewed from inside living room looking toward -y so +x is on the left)
        y_front = miny - 4.0
        _add_photo_backdrop(
            "Ext_front_street_photo",
            [
                (maxx + 0.5, y_front, -0.35),
                (minx + 1.5, y_front, -0.35),
                (minx + 1.5, y_front, 4.45),
                (maxx + 0.5, y_front, 4.45),
            ],
            front_img,
            coll,
            strength=1.35,
        )


def _build_neighbour_context(geo: dict, coll, mats: dict | None) -> None:
    """Neighbours' structures from geometry["neighbours"] (context only, outside 104's footprint).

    Tirol 106's garden shed (N106_shed): flat-roofed brick shed directly behind 104's old shed / rear cupboard.
    Footprint and roof-edge height come from plan.json (1995 extension drawing, blad 02); the roof build-up and
    the garden door are visual assumptions.
    """
    brick = mats["neighbour_brick"] if mats else material("neighbour_brick", (0.62, 0.36, 0.28), roughness=0.85)
    roof = mats["neighbour_roof"] if mats else material("neighbour_roof", (0.16, 0.16, 0.17), roughness=0.9)
    door_mat = mats["neighbour_door"] if mats else material("neighbour_door", (0.30, 0.22, 0.16), roughness=0.7)
    for n in geo.get("neighbours", []):
        if n.get("kind") != "garden_shed":
            continue
        ring = clean_ring(n["polygon"])
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        top = n.get("top_level", 2400) * MM
        prism(f"{n['id']}_walls", n["polygon"], 0.0, top, coll, brick)
        ov, rt = 0.12, 0.14  # roof overhang and build-up (bitumen/gravel, fascia): assumption, not measured
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)  # already metres (clean_ring)
        # no overhang on the side that abuts 104's rear cupboard (y0)
        roof_poly = [[x0 - ov, y0], [x1 + ov, y0], [x1 + ov, y1 + ov], [x0 - ov, y1 + ov]]
        prism(f"{n['id']}_roof", [[x / MM, y / MM] for x, y in roof_poly], top, top + rt, coll, roof)
        door = n.get("door") or {}
        if door.get("x_range"):
            a, b = door["x_range"]
            box(f"{n['id']}_door", ((a + b) / 2 * MM, y1 + 0.015, 1.0), ((b - a) * MM, 0.03, 2.0), 0.0, coll, door_mat)


def accent_wall_material(style: dict, hexc: str) -> bpy.types.Material:
    """The style's wall finish (limewash, roughness) in an accent colour; one material per colour."""
    key = f"wall_accent_{hexc.lstrip('#').lower()}"
    if (m := bpy.data.materials.get(key)) is not None:
        return m
    spec = {**(style.get("materials", {}).get("walls") or {"pattern": "limewash", "roughness": 0.88})}
    spec.pop("secondary_color", None)
    spec["color"] = hexc
    return styled_materials.build_pbr_material(key, spec)


def opening_frame_material(hexc: str) -> bpy.types.Material:
    """Powder-coated steel in one opening's own frame colour (geometry.json openings[].frame_color, decor trials)."""
    key = f"frame_{hexc.lstrip('#').lower()}"
    return bpy.data.materials.get(key) or styled_materials.build_pbr_material(key, {"color": hexc, "roughness": 0.42})


def build(geo: dict, style: dict | None = None) -> dict:
    assert geo.get("units", "mm") == "mm", "geometry.json is expected in mm"
    cols = {n: collection(n) for n in ["Walls", "Floors", "Openings", "Fixtures", "Labels", "Cameras", "Lights"]}
    cols["WallsCutaway"] = collection("WallsCutaway")
    cols["WallsPlanCut"] = collection("WallsPlanCut")
    cols["Ceilings"] = collection("Ceilings")
    report: dict = {"warnings": []}

    styled = style is not None
    smats = styled_materials.build_style_palette(style) if styled else {}

    # walls
    # neutral: every wall face beige (owner 2026-12-08), whatever its type or status (was grey per type, green added)
    wall_beige = material("wall_beige", styled_materials.hex_to_linear(WALL_BEIGE), roughness=0.88)
    wall_mats = {"partition": wall_beige}
    walls = []
    for w in geo["walls"]:
        mat = smats["walls"] if styled else wall_beige
        # full-height walls run up through the ceiling slab, so no light slot opens between two rooms' ceilings
        top = w["height"] * MM + (CEILING_T if w["height"] >= 2000 else 0.0)
        ob = prism(w["id"], w["polygon"], 0.0, top, cols["Walls"], mat)
        if styled and w.get("paint"):  # accent wall faces (variant walls_paint): same finish, own colour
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

    # openings: create all cutter boxes first so view_layer.update() runs once, then apply boolean differences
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
            z_hi = top + CEILING_T + 0.01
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
                oak = item_mat("_door_oak", (0.56, 0.33, 0.16), roughness=0.5)
                fglass = material("fluted_glass", (0.80, 0.86, 0.90), roughness=0.2, alpha=0.6)
                pull = item_mat("_dark", (0.12, 0.12, 0.13), roughness=0.4)
            _add_fluted_oak_door(o, cols["Openings"], oak, fglass, pull)
        elif leaf == "cabinet":
            if styled:
                front_mat, plinth_mat, seam_mat = smats["storage_fronts"], smats["baseboards"], smats["metal_hardware"]
            else:
                front_mat = item_mat("storage")
                plinth_mat = material("cabinet_door_plinth", (0.85, 0.83, 0.80), roughness=0.6)
                seam_mat = item_mat("_dark", (0.12, 0.12, 0.13), roughness=0.4)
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

    # sectioned copies of the walls: plan cut (top view) and cut-away (bird's-eye view); the partitions around the hall
    # and stair keep their full height in the cut-away (owner 2026-12-09: they run to the ceiling there)
    full_cut = hall_stair_partitions(geo)
    for w in walls:
        sectioned_copy(w, PLAN_CUT_Z, cols["WallsPlanCut"], "_plan")
        sectioned_copy(w, 99.0 if w.name in full_cut else CUTAWAY_Z, cols["WallsCutaway"], "_cut")

    # floors + ceilings + labels
    label_mat = material("label", (0.08, 0.08, 0.1), roughness=1.0)
    ceiling_mat = smats["ceiling"] if styled else material("ceiling", (0.95, 0.95, 0.93), roughness=0.9)
    if styled and geo.get("footprint"):  # seamless subfloor under wall doorway thresholds
        prism("Floor_threshold_slab", geo["footprint"], -0.024, -0.002, cols["Floors"], smats["floor"])
    # everything the plan view shows from above: furniture, hanging items and floor lamps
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
        lab.visible_shadow = False  # lifted above the furniture in the plan view: no ghost text on cabinets
        cols["Labels"].objects.link(lab)
        ceil_z = r["ceiling_height"] * MM
        c_ob = prism(f"{r['id']}_ceiling", r["polygon"], ceil_z, ceil_z + CEILING_T, cols["Ceilings"], ceiling_mat)
        ceilings_objs.append(c_ob)

    # Close vertical steps between adjacent rooms with different ceiling heights (e.g. 2350 extension <-> 2120 shed)
    # so open boundaries never leak sky between ceiling slabs in eye-level views.
    ceilings_objs.extend(_add_ceiling_steps(geo["rooms"], cols["Ceilings"], ceiling_mat))

    # roof features (lichtstraat): cut actual opening in ceilings so daylight pours in!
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
                # Vertical lightwell kerb connecting top of cut ceiling slab up to the skylight glass (in Ceilings so cutaways stay open)
                kerb_z0 = (
                    max(cut_tops) if cut_tops else adjacent_ceiling(rf["polygon"], geo["rooms"]) + CEILING_T
                ) + 0.001
                _add_rooflight_kerb(rf["id"], rf["polygon"], kerb_z0, 2.61, cols["Ceilings"], ceiling_mat)
                # Skylight glass
                ob = prism(rf["id"], rf["polygon"], 2.58, 2.61, cols["Openings"], glass)
                ob["kind"] = "glass"
            else:
                ob = prism(rf["id"], rf["polygon"], 2.60, 2.63, cols["Openings"], glass)
                ob["kind"] = "glass"

    # fixtures
    fix_mat = (
        smats["storage_fronts"]
        if styled
        else material("fixture_hatched", (0.62, 0.64, 0.68), roughness=0.9, hatch=True)
    )
    stair_mat = smats["stair"] if styled else material("stair", (0.36, 0.16, 0.22), roughness=0.5)  # aubergine
    runner_mats = (  # (border, chevron field): owner photo 2026-12-10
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
            panel_mat = smats["walls"] if styled else wall_mats.get("partition") or material("stair_panel", (0.88,) * 3)
            panels = build_stair(
                f, cols["Fixtures"], stair_mat, f2f, cols["Walls"], panel_mat, cols["Ceilings"], CUTAWAY_Z, runner_mats
            )
            for p in panels:  # the closed side runs up to the first floor: section it like a wall
                sectioned_copy(p, PLAN_CUT_Z, cols["WallsPlanCut"], "_plan")
                sectioned_copy(p, CUTAWAY_Z, cols["WallsCutaway"], "_cut")
            build_stairwell(f, f2f, ceilings_objs, adjacent_ceiling(f["polygon"], geo["rooms"]), cols, panel_mat)
            continue
        if "z0" in f or "ceiling" in kind or "koof" in kind:
            z0 = float(f.get("z0", 0.0)) * MM
            z1 = float(f["z1"]) * MM if "z1" in f else adjacent_ceiling(f["polygon"], geo["rooms"])
            overhead = z0 >= 1.5
            # Overhead ceiling koof / bulkhead: goes in Ceilings so top/bird's-eye cutaway views stay open,
            # and runs up through the ceiling slab so no light slot opens between the koof and ceiling.
            top = z1 + CEILING_T if overhead else z1
            target_coll = cols["Ceilings"] if overhead else cols["Fixtures"]
            koof_mat = ceiling_mat if overhead else fix_mat
            ob = prism(f["id"], f["polygon"], z0, top, target_coll, koof_mat)
            ob["kind"] = f["kind"]
            continue
        if "fireplace" in kind or "chimney" in kind:  # chimney breast runs to the ceiling
            h = adjacent_ceiling(f["polygon"], geo["rooms"])
        elif "counter" in kind:
            h = 0.9
        elif "fridge" in kind or "tall" in kind:
            h = 1.9
        else:
            h = 1.1
        ob = prism(f["id"], f["polygon"], 0.0, h, cols["Fixtures"], fix_mat)
        ob["kind"] = f["kind"]

    if geo.get("items"):
        cols["Items"] = collection("Items")
        cols["ScaleFigures"] = collection("ScaleFigures")
        styled_furniture.mark_own_chairs(geo["items"])  # tables seated by explicit dining_chair items: no auto chairs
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

    if geo.get("lighting"):  # the variant's light fittings (model/lighting/<variant>.json via geometry.json)
        cols["Fittings"] = collection("Fittings")  # ceiling-hung: shown only in views with ceilings
        room_coll = cols.get("Items") or collection("Items")
        n_fit = light_fittings.build_fittings(geo["lighting"], cols["Fittings"], room_coll)
        print(f"[build_model] {n_fit} light fittings from the lighting plan")

    if styled and geo.get("props"):  # styling props of a decor trial (model/trials/, scripts/blender/render_trial.py)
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


# --------------------------------------------------------------------------- variant items (furniture)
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
        """Box (or vertical cylinder) centred at local (lx, ly), from z0 to z0 + h above the item's z0.
        ``yaw_deg`` turns the part about its own centre, on top of the item's rotation."""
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
    """Chairs around a dining table from the shared layout (tirol.design.seating, same as the styled render and
    the Pascal export): the owner's Mondo 'Cubu' (same builder as the styled mode), back away from the table at the
    slot's yaw. None when the plan seats the table with its own dining_chair items (`own_chairs`)."""
    del mat
    sf = styled_furniture.StyledItemFrame(f.it, f.coll)
    leather, chrome = styled_furniture.leather_material(), styled_furniture.chrome_material()
    for lx, ly, yaw, _accent in styled_furniture.table_chair_slots(f.it, f.w / MM, f.d / MM):
        styled_furniture.cubu_at(sf, lx, ly, yaw, leather, chrome)


def _sofa_l(f: ItemFrame, leg: float, fabric, chaise: bool = False, main_back: bool = True) -> None:
    """One-piece L sofa in its bbox: main run along local x with its back at +y, return leg at local +x with its back
    on the +x side; both legs `leg` deep; arms at the two free ends; the inner (front-left) corner stays free.
    main_back=False: the main run is a backless chaise (back rest only behind the corner block)."""
    w, d, h = f.w, f.d, f.h
    leg = min(leg, w, d)
    back, arm, seat_h = min(0.22, leg * 0.25), min(0.18, leg * 0.2), 0.42
    if chaise:  # low, relaxed: thinner back, lower seat; the main run's free end is an open chaise (no arm)
        back, seat_h = min(0.18, leg * 0.2), 0.40
    # Disjoint seat, back, and arm boxes (no coplanar overlapping faces in Cycles)
    f.box(-leg / 2, d / 2 - leg / 2, 0.0, w - leg, leg, seat_h, fabric)  # main-run seat (up to the corner block)
    f.box(w / 2 - leg / 2, 0.0, 0.0, leg, d, seat_h, fabric)  # return-leg seat incl. the corner block
    if main_back:
        f.box(-back / 2, d / 2 - back / 2, seat_h, w - back, back, h - seat_h, fabric)  # back rest along +y
    else:  # only behind the corner block
        f.box(w / 2 - leg / 2 - back / 2, d / 2 - back / 2, seat_h, leg - back, back, h - seat_h, fabric)
    f.box(w / 2 - back / 2, 0.0, seat_h, back, d, h - seat_h, fabric)  # back rest along +x
    arm_h = max(0.62 - seat_h, 0.05)
    if not chaise:
        f.box(-w / 2 + arm / 2, d / 2 - (leg + back) / 2, seat_h, arm, leg - back, arm_h, fabric)  # arm, main end
    f.box(w / 2 - (leg + back) / 2, -d / 2 + arm / 2, seat_h, leg - back, arm, arm_h, fabric)  # arm at return free end


def _desk_chair(f: ItemFrame, seat_mat, metal) -> None:
    """Swivel desk chair: star base on castors, gas column, seat, backrest (local +y) and armrests."""
    r = min(f.w, f.d) / 2
    for lx, ly, sx, sy in ((0, 0, 2 * r, 0.05), (0, 0, 0.05, 2 * r)):  # base spokes (cross)
        f.box(lx, ly, 0.05, sx, sy, 0.035, metal)
    for lx, ly in ((r - 0.03, 0), (-r + 0.03, 0), (0, r - 0.03), (0, -r + 0.03)):  # castors
        f.box(lx, ly, 0.0, 0.05, 0.05, 0.05, seat_mat, cyl=True)
    f.box(0, 0, 0.085, 0.06, 0.06, 0.33, metal, cyl=True)  # gas column
    f.box(0, -0.02, 0.415, 0.50, 0.48, 0.075, seat_mat)  # seat
    f.box(0, 0.22, 0.52, 0.46, 0.05, 0.50, seat_mat)  # backrest
    f.box(0, 0.24, 0.42, 0.08, 0.03, 0.12, metal)  # backrest post
    for sgn in (-1, 1):  # armrests
        f.box(sgn * 0.26, 0.0, 0.49, 0.03, 0.03, 0.18, metal)
        f.box(sgn * 0.26, 0.0, 0.67, 0.06, 0.26, 0.03, seat_mat)


def _slats(f, it: dict, mat) -> None:
    """Vertical fins across the item's width (local x), full depth and height, evenly spaced, end fins flush."""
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
    if it.get("color"):  # variant finish colour (sRGB hex) overrides the schematic fabric/body colour
        hx = it["color"].lstrip("#")
        srgb = [int(hx[i : i + 2], 16) / 255 for i in (0, 2, 4)]
        lin = tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb)
        fabric = body = item_mat(f"_hex_{hx.lower()}", lin, roughness=1.0)
    glass = item_mat("_glass", (0.70, 0.86, 0.95), roughness=0.05, alpha=0.35)

    if t in ("kitchen_run", "kitchen_peninsula", "sink_unit", "hob_unit", "dishwasher") or (
        cat == "kitchen" and t not in ("kitchen_island",) and h <= 1.0 and f.z0 == 0
    ):
        top = 0.04
        f.box(0, 0.02, 0.0, w, d - 0.04, h - top, body)  # carcass, fronts set back slightly
        f.box(0, 0, h - top, w, d, top, worktop)  # worktop slab
    elif t == "kitchen_island" and it.get("back_cabinets"):  # cupboards on both long sides
        top = 0.04
        backs = it["back_cabinets"]
        front_d = max(0.30, d - max(float(b["depth"]) + float(b.get("offset", 0)) for b in backs) * MM)
        f.box(0, -d / 2 + front_d / 2 + 0.01, 0.0, w, front_d - 0.02, h - top, body)  # cook-side row
        for mod in (it.get("kitchen") or {}).get("modules", []):  # dark oven fronts under the worktop
            ovens = [r for r in mod["roles"] if r in ("oven", "oven_compact")]
            if ovens:
                ov_h = 0.595 if "oven" in ovens else 0.455
                lx = -w / 2 + (float(mod["x0"]) + float(mod["w"]) / 2) * MM
                f.box(lx, -d / 2 - 0.004, h - top - 0.02 - ov_h, 0.58, 0.01, ov_h, dark)
        for b in backs:  # back-side rows per stretch; the rest of the back is open overhang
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
        f.box(0, -0.12, 0.0, w - 0.1, d - 0.3, h - top, body)  # carcass, overhang on the back (seating) side
        f.box(0, 0, h - top, w, d, top, worktop)
    elif t == "wall_cabinets":
        f.box(0, 0, 0.0, w, d, h, body)
    elif t == "slat_screen":
        _slats(f, it, item_mat("_slats", (0.86, 0.83, 0.78), roughness=0.6))
    elif t in ("bar_stool",):
        f.box(0, 0, 0.0, 0.06, 0.06, h - 0.05, dark)
        f.box(0, 0, h - 0.05, w, d, 0.05, wood, cyl=True)
    elif t == "sofa_fat_joe":  # owner's product pick: tufted velvet corner sofa, same builder as the styled mode
        styled_furniture.build_fat_joe(
            styled_furniture.StyledItemFrame(it, coll),
            it.get("l_leg", 1000) * MM,
            styled_furniture.velvet_material(it.get("color")),
            dark,
        )
    elif t in ("sofa_fat_joe_right", "sofa_fat_joe_u"):  # catalog variants of the Fat Joe (chaise right / U)
        styled_furniture.build_fat_joe_chaises(
            styled_furniture.StyledItemFrame(it, coll),
            styled_furniture.velvet_material(it.get("color")),
            dark,
            left=t == "sofa_fat_joe_u",
            right=True,
        )
    elif t == "sofa_l_rose_velvet":  # owner photo pick: dusty-rose velvet L, same builder as the styled mode
        styled_furniture.build_rose_l(
            styled_furniture.StyledItemFrame(it, coll),
            styled_furniture.velvet_material(it.get("color") or styled_furniture.ROSE_VELVET_COLOUR),
            dark,
            wood,
            gold=styled_furniture.chenille_material(styled_furniture.ROSE_GOLD_COLOUR),
        )
    elif t in ("sofa_l", "sofa_chaise_l") or it.get("l_leg"):
        _sofa_l(f, it.get("l_leg", 950) * MM, fabric, chaise=t == "sofa_chaise_l")
    elif t == "armchair_luca":  # owner's product pick: 3-channel chenille lounge chair, same builder as styled mode
        styled_furniture.build_luca(
            styled_furniture.StyledItemFrame(it, coll), styled_furniture.chenille_material(it.get("color")), dark
        )
    elif t == "armchair_evani":  # Sklum Evani: chrome tube sled frame + beige chenille cushions, as styled mode
        styled_furniture.build_evani(
            styled_furniture.StyledItemFrame(it, coll),
            styled_furniture.chenille_material(it.get("color") or styled_furniture.EVANI_COLOUR),
            styled_furniture.chrome_material(),
            styled_furniture.canvas_material(),
        )
    elif t == "dining_table_organic":  # the owner's lacquered pebble table, as styled mode, + 3 + 3 + 1 + 1 chairs
        styled_furniture.build_organic_table(
            styled_furniture.StyledItemFrame(it, coll), styled_furniture.lacquer_material()
        )
        _chairs(f, item_mat("_chair", (0.30, 0.30, 0.32), roughness=0.7))
    elif t == "ottoman":
        f.box(0, 0, 0.0, w * 0.9, d * 0.9, 0.06, dark)  # recessed plinth on glides
        f.box(0, 0, 0.06, w, d, h - 0.06, fabric)
    elif t.startswith("sofa") or t == "armchair":
        arm = min(0.18, w * 0.15)
        back = min(0.22, d * 0.25)
        f.box(0, -back / 2, 0.0, w, d - back, 0.42, fabric)  # seat
        f.box(0, -d / 2 + back / 2 + (d - back), 0.0, w, back, h, fabric)  # back rest (local +y)
        for sgn in (1,) if t == "sofa_chaise_end" else (-1, 1):  # chaise end: outer arm only
            f.box(sgn * (w / 2 - arm / 2), 0.0, 0.0, arm, d, 0.62, fabric)  # arms
        if t == "sofa_corner":  # chaise towards local +x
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
        if t != "desk":  # a desk's chair is its own item (desk_chair)
            _chairs(f, item_mat("_chair", (0.30, 0.30, 0.32), roughness=0.7))
    elif t == "desk_chair":
        _desk_chair(f, dark, item_mat("_chrome", (0.75, 0.75, 0.78), roughness=0.15))
    elif t == "dining_chair":  # the owner's Mondo 'Cubu', same builder as the styled mode
        styled_furniture.build_cubu(
            styled_furniture.StyledItemFrame(it, coll),
            styled_furniture.leather_material(it.get("color")),
            styled_furniture.chrome_material(),
        )
    elif t == "armchair_mani":  # Jotex Mani: faux-fur tub chair on a steel sled frame, same builder as styled mode
        fur, tufts = styled_furniture.mani_materials()
        styled_furniture.build_mani(
            styled_furniture.StyledItemFrame(it, coll), fur, tufts, styled_furniture.chrome_material()
        )
    elif t == "armchair_plump":  # Nous Living Plump in bronze, same builder as the styled mode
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
    elif t == "plant_hanging":  # wall bracket at local +y (the wall), pot hanging from its tip, trailing strands
        green = item_mat("_foliage", (0.30, 0.48, 0.26), roughness=0.9)
        pot = min(w, d) * 0.6
        f.box(0, d / 4, h + 0.15, 0.03, d / 2, 0.03, dark)  # bracket arm from the wall to above the pot
        f.box(0, d / 2 - 0.01, h + 0.05, 0.06, 0.02, 0.16, dark)  # wall plate
        f.box(0, 0, h, 0.01, 0.01, 0.15, dark, cyl=True)  # hanger cord
        f.box(0, 0, h - 0.20, pot, pot, 0.20, white, cyl=True)
        f.box(0, 0, h - 0.30, w * 0.8, d * 0.8, 0.18, green, cyl=True)  # crown spilling over the rim
        for sx, sy, ln in ((1, 0, 1.0), (-1, 0.3, 0.75), (0.2, 1, 0.9), (-0.3, -1, 0.6), (0.7, -0.7, 0.8)):
            r = w * 0.36
            f.box(sx * r, sy * r, (h - 0.25) * (1 - ln), 0.05, 0.05, (h - 0.25) * ln, green)
    elif t == "tv_wall":  # flat panel on the wall: thin dark bezel + screen face
        f.box(0, 0.005, 0.0, w, d - 0.01, h, dark)
    elif t == "tv_unit":
        f.box(0, 0, 0.0, w, d, h, wood)
        tv_w = min(1.45, w * 0.8)
        f.box(0, d / 2 - 0.12, h, tv_w, 0.05, 0.82, dark)  # screen near the back, facing the front
    elif t in ("rug", "rug_round"):
        rug = body if it.get("color") else item_mat("_rug", (0.78, 0.72, 0.62), roughness=1.0)
        f.box(0, 0, 0.0, w, d, max(h, 0.008), rug, cyl=t == "rug_round")
    elif t == "wall_art" and wall_art.build_art_item(it, coll, textured=False):
        pass  # a named artwork: frameless panel/disc in the piece's flat colour (scripts/blender/wall_art.py)
    elif t == "wall_art":
        f.box(0, 0, 0.0, w, d, h, wood)  # frame
        f.box(0, -d * 0.3, 0.04, w - 0.08, d * 0.5, h - 0.08, body if it.get("color") else dark)  # picture
    elif t == "toilet_bowl_wall_hung":  # bowl only; the koof behind it is a wall (flush plate on its face)
        f.box(0, 0, 0.22, w, d, 0.18, white)
        f.box(0, d / 2 - 0.005, 0.95, 0.25, 0.010, 0.17, white)
    elif t in ("toilet_wall_hung", "toilet_floor"):
        if t == "toilet_wall_hung":
            frame = 0.15
            f.box(0, d / 2 - frame / 2, 0.0, w, frame, 1.1, item_mat("_frame", (0.80, 0.80, 0.80)))  # built-in frame
            f.box(0, -frame / 2, 0.22, w * 0.9, d - frame, 0.18, white)  # bowl
        else:
            f.box(0, d / 2 - 0.09, 0.0, w, 0.18, h, white)  # cistern
            f.box(0, -0.09, 0.0, w * 0.6, d - 0.18, 0.40, white)
    elif t == "wall_tiles":
        f.box(0, 0, 0.0, w, d, h, item_mat("_tiles", (0.86, 0.83, 0.78), roughness=0.3))
    elif t == "wc_wall_cabinet":
        f.box(0, 0, 0.0, w, d, h, body if it.get("color") else item_mat("storage"))
        f.box(0, -d / 2 - 0.001, 0.0, 0.004, 0.002, h, dark)  # door seam
    elif t in ("washbasin", "washbasin_double", "hand_basin"):
        f.box(0, 0, 0.0, 0.05 if t == "hand_basin" else w * 0.9, 0.05, 0.70, item_mat("_frame", (0.80, 0.80, 0.80)))
        f.box(0, 0, 0.70, w, d, h - 0.70, white)  # basin
        f.box(0, d / 2 - 0.01, h, w, 0.02, 0.60, item_mat("_mirror", (0.80, 0.88, 0.92), roughness=0.05))
    elif t == "shower":
        f.box(0, 0, 0.0, w, d, 0.04, item_mat("_tray", (0.86, 0.86, 0.84), roughness=0.4))
        f.box(-w * 0.2, -d / 2 + 0.01, 0.04, w * 0.6, 0.012, h - 0.04, glass)  # glass screen on the front side
        f.box(0, d / 2 - 0.03, 1.2, 0.05, 0.05, 0.8, item_mat("_chrome", (0.75, 0.75, 0.78), roughness=0.15))
    elif t == "bathtub":
        f.box(0, 0, 0.0, w, d, h, white)
        f.box(0, 0, h - 0.02, w - 0.14, d - 0.14, 0.025, item_mat("_tub_in", (0.78, 0.86, 0.90), roughness=0.2))
    elif t == "bed_double" or cat == "bedroom":
        f.box(0, 0, 0.0, w, d, 0.30, wood)
        f.box(0, -0.02, 0.30, w - 0.04, d - 0.08, max(h - 0.30, 0.15), white)  # mattress
        f.box(0, d / 2 - 0.04, 0.0, w, 0.08, 0.95, item_mat("bedroom"))  # headboard (head end = local +y)
        f.box(0, d / 2 - 0.35, h, w - 0.2, 0.40, 0.08, item_mat("_pillow", (0.88, 0.88, 0.92)))
    elif t == "curtain":  # linen panel on a ceiling rail, same builder as the styled mode
        styled_furniture.build_curtain(
            styled_furniture.StyledItemFrame(it, coll),
            styled_furniture.linen_material(it.get("color")),
            item_mat("_chrome", (0.75, 0.75, 0.78), roughness=0.15),
        )
    elif t == "styling":  # loose styling piece, same builder as the styled mode
        decor_props.build_item(it, coll)
    elif t == "wall_light":  # owner's pick: opal-glass pebble sconce, same builder as the styled mode
        styled_furniture.build_wall_light(
            styled_furniture.StyledItemFrame(it, coll), styled_furniture.opal_glass_material()
        )
    elif t == "floor_lamp":  # owner's pick: oxblood dome + twisted bobbin stem, same builder as the styled mode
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
            f.box(0, -d / 2, 0.25 + k * 0.85, 0.32, 0.02, 0.32, dark, cyl=False)  # door
    else:  # tall units, wardrobes, fridges, technical, anything else: a plain block in the category colour
        f.box(0, 0, 0.0, w, d, h, body)
        if h > 1.2 and cat in ("kitchen", "appliance", "storage"):  # front reveal line: hints at doors
            f.box(0, -d / 2, 0.0, 0.01, 0.006, h, dark)


def build_items(items: list[dict], coll, scale_coll=None) -> None:
    for it in items:
        if str(it.get("type", "")).startswith("person_"):  # scale figure: same figure as the styled build
            styled_furniture.build_person(it, scale_coll or coll)
            continue
        try:
            build_item(it, coll)
        except Exception as e:  # noqa: BLE001 - one odd item must not break the build: draw a plain block
            print(f"[build_model] WARNING item {it.get('id')}: {e!r}; drawn as a plain block")
            f = ItemFrame(it, coll)
            f.box(0, 0, 0.0, f.w, f.d, f.h, item_mat(it.get("category", "")))


HALL_STAIR_ROOMS = ("R_hall", "R_stair", "R_meterkast", "R_toilet")


def hall_stair_partitions(geo: dict, reach_mm: float = 250.0) -> set[str]:
    """Ids of the interior partitions (and the soil-stack shaft) that bound the hall, stair, meter cupboard or WC (bounding boxes within
    `reach_mm`): they stay full height in the bird's-eye cut-away. Exterior / load-bearing walls are cut as usual."""
    boxes = []
    for r in geo["rooms"]:
        if r["id"] in HALL_STAIR_ROOMS:
            xs, ys = [p[0] for p in r["polygon"]], [p[1] for p in r["polygon"]]
            boxes.append((min(xs) - reach_mm, min(ys) - reach_mm, max(xs) + reach_mm, max(ys) + reach_mm))
    out = set()
    for w in geo["walls"]:
        if w.get("type") not in ("partition", "shaft"):
            continue
        xs, ys = [p[0] for p in w["polygon"]], [p[1] for p in w["polygon"]]
        if any(min(xs) < b[2] and max(xs) > b[0] and min(ys) < b[3] and max(ys) > b[1] for b in boxes):
            out.add(w["id"])
    return out


def sectioned_copy(w, z: float, coll, suffix: str):
    """Copy of wall object w with everything above z removed and the section capped."""
    me = w.data.copy()
    me.name = f"{w.name}{suffix}"
    bm = bmesh.new()
    bm.from_mesh(me)
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    res = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, z), plane_no=(0, 0, 1), clear_outer=True)
    cut_edges = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
    if cut_edges:
        bmesh.ops.holes_fill(bm, edges=cut_edges, sides=0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(f"{w.name}{suffix}", me)
    coll.objects.link(ob)
    return ob


def _poly_edges_with_inward(
    poly_mm: list,
) -> list[tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float], float]]:
    """Return edges of a 2D polygon in metres as (p0, p1, unit_tangent, inward_normal, length)."""
    ring = clean_ring(poly_mm)
    if len(ring) < 3:
        return []
    ccw = signed_area(ring) >= 0.0
    out = []
    n_pts = len(ring)
    for i in range(n_pts):
        p0 = ring[i]
        p1 = ring[(i + 1) % n_pts]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        length = math.hypot(dx, dy)
        if length < 1e-4:
            continue
        tx, ty = dx / length, dy / length
        nx, ny = (-ty, tx) if ccw else (ty, -tx)
        out.append((p0, p1, (tx, ty), (nx, ny), length))
    return out


def _add_ceiling_steps(rooms: list[dict], coll, mat) -> list:
    """Close open vertical steps between adjacent rooms with different ceiling heights.

    Builds thin vertical fascia panels (40 mm thick, placed on the lower-ceiling side so the front face sits flush
    on the room boundary) from z_low up through the higher ceiling slab (z_high + CEILING_T). Extended slightly
    (160 mm) at each end so corners embed cleanly into adjacent walls/pillars/insulation linings.
    """
    step_t = 0.04
    end_ext = 0.16
    created = []
    room_edges = [(r, _poly_edges_with_inward(r["polygon"])) for r in rooms]
    idx = 0
    for i in range(len(room_edges)):
        r1, e1s = room_edges[i]
        for j in range(i + 1, len(room_edges)):
            r2, e2s = room_edges[j]
            h1, h2 = float(r1["ceiling_height"]), float(r2["ceiling_height"])
            if abs(h1 - h2) <= 1.0:
                continue
            r_lo, e_lo, r_hi, e_hi = (r1, e1s, r2, e2s) if h1 < h2 else (r2, e2s, r1, e1s)
            # Start 1 mm above the lower ceiling slab (and inset 1 mm from the shared edge) to prevent Cycles z-fighting.
            z_lo = float(r_lo["ceiling_height"]) * MM + CEILING_T + 0.001
            z_hi = float(r_hi["ceiling_height"]) * MM + CEILING_T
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
    for k, (p0, _p1, (tx, ty), (nx, ny), length) in enumerate(_poly_edges_with_inward(poly_mm)):
        # Shift outward (-n) so the clear skylight opening is never narrowed; extend by kerb_t at corners.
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


def adjacent_ceiling(poly_mm, rooms, tol_mm=50.0) -> float:
    """Lowest ceiling (m) of the rooms whose bbox touches the fixture's bbox (default 2.4 m)."""
    fx, fy = [p[0] for p in poly_mm], [p[1] for p in poly_mm]
    fb = (min(fx) - tol_mm, min(fy) - tol_mm, max(fx) + tol_mm, max(fy) + tol_mm)
    hs = []
    for r in rooms:
        rx, ry = [p[0] for p in r["polygon"]], [p[1] for p in r["polygon"]]
        if overlaps(fb, (min(rx), min(ry), max(rx), max(ry))):
            hs.append(r["ceiling_height"])
    return (min(hs) if hs else 2400) * MM


STAIR_TREAD_T = 0.040  # tread and riser plate thickness (m)
STAIR_WELL_T = 0.05  # lining of the stairwell above the ground-floor ceiling (eye-level views only)
FIRST_FLOOR_CEILING = 2.45  # m above the first floor: closes the stairwell at the top (1985 drawing: 2700 - slab)


STAIR_RUNNER_T = 0.006  # runner thickness (m); the chevron field sits 1 mm proud of the border so they never z-fight


def build_stair(
    f: dict,
    coll,
    mat,
    floor_to_floor: float = 2.70,
    panel_coll=None,
    panel_mat=None,
    upper_coll=None,
    upper_z=None,
    runner_mats=None,
) -> list:
    """Stair from the layout in geometry.json (`f["stair"]`, computed by `tirol.stair.stair_layout`, the same numbers
    the Pascal export uses): `risers` equal steps (13, M22) of `storey / risers`, rising towards the rear, with a
    quarter turn (winder) over the last `turn_steps` steps when the plan says so.

    Each step is a folded plate: a tread slab ({id}_stepNN, top at the step's elevation, 40 mm thick, over the step's
    plan polygon) and a riser/stootbord ({id}_riserNN, 40 mm, under the tread's front edge down to the previous step).
    The last tread is level with the first floor. Only the walking faces carry the stair paint `mat` (tread tops,
    nosings, riser fronts); the underside, the backs of the risers and the open side edges (towards the living
    room) get `panel_mat`, the wall finish (owner 2026-12-08: beige). `runner_mats` = (border, field) lays the stair
    runner of the owner's photo (2026-12-10: cream chevron, olive border) over every tread and down every riser front,
    following the winder (`tirol.stair.runner_strips`); the railing is not modelled. Steps whose tread top is above `upper_z` go
    into `upper_coll` (the Ceilings collection: eye-level views only), so the flight never pokes through the ground-floor
    ceiling in the cut-away / top views or the .glb, which have no ceiling (owner 2026-12-09). `panel_coll` and
    `floor_to_floor` are kept for call-site compatibility; returns `[]`.
    """
    del panel_coll, floor_to_floor
    lay = f["stair"]
    rise = lay["rise"] * MM
    strips = runner_strips(lay) if runner_mats is not None else []
    t_mm = STAIR_TREAD_T / MM
    for k, st in enumerate(lay["steps"], 1):
        z1 = st["elevation"] * MM
        sc = upper_coll if upper_coll is not None and upper_z is not None and z1 > upper_z else coll
        tread = prism(f"{f['id']}_step{k:02d}", st["polygon"], z1 - STAIR_TREAD_T, z1, sc, mat)
        tread["kind"] = f["kind"]
        (px, py), (qx, qy) = st["front"]
        poly = st["polygon"]
        cx = sum(p[0] for p in poly) / len(poly)
        cy = sum(p[1] for p in poly) / len(poly)
        nx, ny = -(qy - py), qx - px  # normal of the front edge, flipped to point into the tread
        if nx * (cx - px) + ny * (cy - py) < 0:
            nx, ny = -nx, -ny
        ln = math.hypot(nx, ny)
        nx, ny = nx / ln * t_mm, ny / ln * t_mm
        if panel_mat is not None:
            _paint_stair_back_faces(tread, (nx, ny), panel_mat)
        ob = prism(
            f"{f['id']}_riser{k:02d}",
            [[px, py], [qx, qy], [qx + nx, qy + ny], [px + nx, py + ny]],
            z1 - rise,
            z1 - STAIR_TREAD_T,
            sc,
            mat,
        )
        ob["kind"] = f["kind"]
        if panel_mat is not None:
            _paint_stair_back_faces(ob, (nx, ny), panel_mat)
        if runner_mats is not None:
            _build_runner_step(f["id"], k, strips[k - 1], z1, rise, (nx, ny), sc, runner_mats)
    return []


def _build_runner_step(fid: str, k: int, strip: dict, z1: float, rise: float, inward, coll, mats) -> None:
    """Runner of one step: border band + chevron field on the tread (from the nosing back), and a plate on the riser
    front from the tread below up over the nosing (the carpet wraps the nosing)."""
    border_mat, field_mat = mats
    t_mm = STAIR_RUNNER_T / MM
    ln = math.hypot(*inward) or 1.0
    ox, oy = -inward[0] / ln * t_mm, -inward[1] / ln * t_mm  # out of the riser front, towards the walker
    for tag, poly, front, m, dz in (
        ("border", strip["tread"], strip["front"], border_mat, 0.0),
        ("field", strip["field"], strip["field_front"], field_mat, 0.001),
    ):
        ob = prism(f"{fid}_runner_{tag}{k:02d}", poly, z1, z1 + STAIR_RUNNER_T + dz, coll, m)
        ob["kind"] = "stair_runner"
        (px, py), (qx, qy) = front
        f2 = 1.0 + dz / STAIR_RUNNER_T  # the field plate stands a hair further out than the border
        ob = prism(
            f"{fid}_runner_{tag}_riser{k:02d}",
            [[px, py], [qx, qy], [qx + ox * f2, qy + oy * f2], [px + ox * f2, py + oy * f2]],
            z1 - rise + STAIR_RUNNER_T if k > 1 else z1 - rise,
            z1 + STAIR_RUNNER_T + dz,
            coll,
            m,
        )
        ob["kind"] = "stair_runner"


def _paint_stair_back_faces(ob: bpy.types.Object, inward, back_mat) -> None:
    """Give every face of a tread / riser plate `back_mat` except its top and the face looking down the flight
    (towards the walker: the nosing / riser front), i.e. the underside, the rear and the open side edges."""
    me = ob.data
    if back_mat.name not in me.materials:
        me.materials.append(back_mat)
    idx = list(me.materials).index(back_mat)
    ln = math.hypot(*inward) or 1.0
    fx, fy = -inward[0] / ln, -inward[1] / ln  # down the flight (outward normal of the front face)
    centre = sum((v.co for v in me.vertices), Vector()) / max(1, len(me.vertices))
    for poly in me.polygons:
        n = poly.normal.copy()
        if n.dot(poly.center - centre) < 0:  # outward
            n = -n
        if n.z > 0.5 or n.x * fx + n.y * fy > 0.7:
            continue
        poly.material_index = idx


def lay_w(f: dict) -> float:
    """Stair width in m (the winder square beside a turned stair)."""
    return f["stair"]["width"] * MM


def build_stairwell(f: dict, floor_to_floor: float, ceilings: list, ceil_z: float, cols: dict, mat) -> None:
    """Open the ground-floor ceiling over the stair and line the well up to the first-floor ceiling.

    The flight reaches the first floor, so the ceilings over the stair bbox are cut away (stairwell; the 1985
    first-floor plan shows a ~2330 long well over the stair). The lining, a first-floor landing past the top step and
    a cap at first-floor ceiling height go into the Ceilings collection, so they show only in the eye-level views
    (cut-away / top views stay open from above). A dim light on the landing keeps the well from rendering black.
    """
    ring = clean_ring(f["polygon"])
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    cutter = prism(f"{f['id']}_well_cut", [[x0 / MM, y0 / MM], [x1 / MM, y0 / MM], [x1 / MM, y1 / MM],
                                           [x0 / MM, y1 / MM]], ceil_z - 0.3, floor_to_floor + 0.3, cols["Openings"])  # fmt: skip
    cutter.hide_render = True
    bpy.context.view_layer.update()
    cb = bbox2d(cutter)
    for c_ob in ceilings:
        if overlaps(bbox2d(c_ob), cb) and meshes_intersect(c_ob, cutter):
            apply_boolean(c_ob, cutter)
    cutter.hide_set(True)

    t = STAIR_WELL_T
    land = 1.0  # m of first-floor landing past the top step
    top = floor_to_floor + FIRST_FLOOR_CEILING
    coll = cols["Ceilings"]
    ex = (f.get("stair") or {}).get("exit_dir", [0.0, 1.0])[0]  # -1 / +1: the flight turns out through the x0 / x1 side
    ya, yb = y0, y1 + (0.0 if ex else land)
    la, lb = (
        (x0 - land if ex < 0 else x0),
        (x1 + land if ex > 0 else x1),
    )  # lining extent along x (landing beside a turn)

    def slab(name, xa, xb, y_a, y_b, za, zb):
        ob = prism(f"{f['id']}_{name}", [[xa / MM, y_a / MM], [xb / MM, y_a / MM], [xb / MM, y_b / MM],
                                         [xa / MM, y_b / MM]], za, zb, coll, mat)  # fmt: skip
        ob["kind"] = "stairwell"
        return ob

    z_well = ceil_z + CEILING_T + 0.001  # start just above ceiling slab so stairwell walls never z-fight in Cycles
    xr_off = 0.002  # keep well_R clear of W_party's inner face (x = x1)
    if ex >= 0:  # the turn side is left open: the stair walks out through it onto the landing
        slab("well_L", x0 - t, x0, ya - t, yb + t, z_well, top)
    if ex <= 0:
        slab("well_R", x1 + xr_off, x1 + t + xr_off, ya - t, yb + t, z_well, top)
    slab("well_front", la, lb + xr_off, ya - t, ya, z_well, top)
    slab("well_back", la, lb + xr_off, yb, yb + t, z_well, top)
    if ex:  # landing beside the turn (the last tread is level with it), closed at its far end
        slab("landing", la, lb, y1 - lay_w(f), y1, ceil_z + CEILING_T, floor_to_floor)
        slab("well_end", la - t if ex < 0 else lb, la if ex < 0 else lb + t, ya - t, yb + t, z_well, top)
    else:
        slab("landing", x0, x1, y1 + 0.10, yb, ceil_z + CEILING_T, floor_to_floor)
    slab("well_cap", la - t, lb + t + xr_off, ya - t, yb + t, top, top + CEILING_T)
    light = bpy.data.lights.new(f"{f['id']}_well_light", "POINT")
    light.energy = 40
    light.shadow_soft_size = 0.5
    lo = bpy.data.objects.new(f"{f['id']}_well_light", light)
    lo.location = (((la + lb) / 2 if ex else (x0 + x1) / 2), (y1 - lay_w(f) / 2 if ex else (y1 + yb) / 2), top - 0.4)
    cols["Lights"].objects.link(lo)


def footprint_bounds(geo: dict) -> tuple[float, float, float, float]:
    pts = [p for w in geo["walls"] for p in w["polygon"]] + geo.get("footprint", [])
    xs, ys = [p[0] * MM for p in pts], [p[1] * MM for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


# --------------------------------------------------------------------------- cameras, lights, render
def look_at(ob, target) -> None:
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def add_camera(name, coll, location, target=None, ortho_scale=None, lens=24.0, rotation=None):
    cam = bpy.data.cameras.new(name)
    cam.clip_end = 200
    ob = bpy.data.objects.new(name, cam)
    ob.location = location
    coll.objects.link(ob)
    if ortho_scale:
        cam.type = "ORTHO"
        cam.ortho_scale = ortho_scale
    else:
        cam.lens = lens
    if rotation is not None:
        ob.rotation_euler = rotation
    elif target is not None:
        look_at(ob, target)
    return ob


DEFAULT_EYE_LEVEL = {  # variant eye-level view: from the living room towards the kitchen/dining extension
    "location": [3600.0, 5000.0, 1600.0],
    "target": [-300.0, 11500.0, 1050.0],
    "lens": 17.0,
}


def variant_eye_camera(variant: dict) -> dict:
    """geometry['variant']['camera'] = {location: [x,y,z] mm, target: [x,y,z] mm, lens: mm}; read defensively."""
    cam = dict(DEFAULT_EYE_LEVEL)
    over = variant.get("camera") if isinstance(variant, dict) else None
    if isinstance(over, dict):
        for k in ("location", "target"):
            v = over.get(k)
            if isinstance(v, (list, tuple)) and len(v) in (2, 3) and all(isinstance(c, (int, float)) for c in v):
                cam[k] = [*v, 1600.0 if k == "location" else 1000.0][:3]
        if isinstance(over.get("lens"), (int, float)) and over["lens"] > 0:
            cam["lens"] = float(over["lens"])
    return cam


def _setup_styled_lighting(cols, geo: dict, style: dict, lighting_override: str | None) -> None:
    """Utrecht daylight + warm interior architectural lights driven by StyleProfile."""
    s = bpy.context.scene
    lcfg = style.get("lighting") or {}
    preset = lighting_override or lcfg.get("preset", "afternoon")
    # compass bearing of +y (the garden): the plan's own (plan.json site -> geometry.json site), unless the style
    # overrides it; 90 (east) only for an old geometry.json without a site block
    garden_az = lcfg.get("garden_azimuth_deg")
    if garden_az is None:
        garden_az = (geo.get("site") or {}).get("garden_azimuth_deg", 90.0)
    garden_az = float(garden_az)
    boost = float(lcfg.get("interior_boost", 1.0))
    sun_energy = float(lcfg.get("sun_energy", 3.2))

    # Utrecht (~52 deg N): approximate sun compass bearing & elevation per preset
    sun_presets = {
        "morning": (115.0, 32.0, (1.0, 0.96, 0.90), 1.0, (0.76, 0.85, 0.96), 0.75),
        "afternoon": (215.0, 38.0, (1.0, 0.93, 0.84), 1.0, (0.78, 0.86, 0.95), 0.70),
        "overcast": (180.0, 50.0, (0.95, 0.97, 1.0), 0.45, (0.86, 0.88, 0.92), 0.95),
        "evening": (260.0, 12.0, (1.0, 0.72, 0.48), 0.25, (0.20, 0.26, 0.42), 0.22),
    }
    sun_bearing, elev_deg, sun_rgb, sun_mul, sky_rgb, sky_strength = sun_presets.get(preset, sun_presets["afternoon"])

    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (*sky_rgb, 1.0)
    bg.inputs["Strength"].default_value = sky_strength
    if hasattr(world, "cycles") and hasattr(world.cycles, "sampling_method"):
        # Diffuse lighting uses the flat sky colour + explicit Sun; 256 px MIS avoids rebuilding a 4096x2048 map per shot
        world.cycles.sampling_method = "MANUAL"
        world.cycles.sample_map_resolution = 256
    s.world = world

    # Convert compass bearing relative to +y (garden_az) into Blender Z rotation
    rel_az_rad = math.radians(garden_az - sun_bearing)

    # Optional HDRI sky: real sky gradient + clouds for daylight through the glazing and in reflections.
    hdri = lcfg.get("hdri")
    hdri_path = (ROOT / hdri) if hdri and not Path(hdri).is_absolute() else (Path(hdri) if hdri else None)
    if hdri_path is not None and hdri_path.exists():
        nt = world.node_tree
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(str(hdri_path), check_existing=True)
        mapping = nt.nodes.new("ShaderNodeMapping")
        texco = nt.nodes.new("ShaderNodeTexCoord")
        mapping.inputs["Rotation"].default_value[2] = rel_az_rad + math.radians(
            float(lcfg.get("hdri_rotation_deg", 0.0))
        )
        nt.links.new(texco.outputs["Generated"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], env.inputs["Vector"])
        # Camera + reflection rays see the HDRI (sky and clouds through the glazing, glints on glass and metal);
        # diffuse light keeps the preset's flat sky colour, so a blue sky does not cool the whole interior.
        lp = nt.nodes.new("ShaderNodeLightPath")
        see = nt.nodes.new("ShaderNodeMath")
        see.operation = "MAXIMUM"
        nt.links.new(lp.outputs["Is Camera Ray"], see.inputs[0])
        nt.links.new(lp.outputs["Is Glossy Ray"], see.inputs[1])
        hdri_bg = nt.nodes.new("ShaderNodeBackground")
        nt.links.new(env.outputs["Color"], hdri_bg.inputs["Color"])
        # presets were tuned for a flat sky colour at ~0.7: keep the same relative dimming (evening, overcast)
        hdri_bg.inputs["Strength"].default_value = float(lcfg.get("hdri_strength", 1.0)) * sky_strength / 0.70
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(see.outputs["Value"], mix.inputs["Fac"])
        nt.links.new(bg.outputs["Background"], mix.inputs[1])
        nt.links.new(hdri_bg.outputs["Background"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], nt.nodes["World Output"].inputs["Surface"])
    elif hdri:
        print(f"[lighting] WARNING HDRI not found: {hdri_path}; using flat sky colour (run scripts/fetch_assets.py)")
    sun = bpy.data.lights.new("Sun", "SUN")
    sun.energy = sun_energy * sun_mul
    sun.color = sun_rgb
    sun.angle = math.radians(14.0 if preset == "overcast" else 3.5)
    sun_ob = bpy.data.objects.new("Sun", sun)
    sun_ob.rotation_euler = Euler((math.radians(90.0 - elev_deg), 0.0, rel_az_rad))
    cols["Lights"].objects.link(sun_ob)

    # Soft architectural ceiling fill area lights (living, kitchen/dining, rear bay)
    warm_rgb = (1.0, 0.89, 0.76) if preset == "evening" else (1.0, 0.94, 0.86)
    fill_mul = 1.6 if preset == "evening" else 1.0
    area_specs = [
        ("Area_living_front", (2.1, 2.6, 2.38), 2.4, 2.2, 32.0),
        ("Area_living_rear", (2.6, 6.4, 2.38), 2.6, 2.2, 36.0),
        ("Area_kitchen_strip", (1.6, 9.7, 2.28), 3.4, 1.6, 40.0),
        ("Area_dining_bay", (-1.8, 12.2, 2.28), 2.4, 2.2, 30.0),
        ("Area_storage", (-1.2, 5.0, 2.25), 1.2, 2.0, 18.0),
        ("Area_hall", (4.55, 1.45, 2.38), 0.9, 1.8, 9.0),
        ("Area_toilet", (3.45, 0.47, 2.38), 0.55, 0.5, 5.0),
    ]
    for name, loc, sx, sy, energy in area_specs:
        la = bpy.data.lights.new(name, "AREA")
        la.shape = "RECTANGLE"
        la.size = sx
        la.size_y = sy
        la.energy = energy * fill_mul * boost
        la.color = warm_rgb
        ob = bpy.data.objects.new(name, la)
        ob.location = loc
        ob.rotation_euler = Euler((0.0, 0.0, 0.0))  # points straight down (-Z)
        ob["interior_fill"] = True
        cols["Lights"].objects.link(ob)

    # Warm accent point lights inside every pendant_light & floor_lamp
    for idx, it in enumerate(geo.get("items", [])):
        if it.get("type") in ("pendant_light", "floor_lamp", "wall_light"):
            pl = bpy.data.lights.new(f"Practical_{idx}", "POINT")
            pl.energy = (45.0 if preset == "evening" else 22.0) * boost
            pl.color = (1.0, 0.83, 0.62)
            pl.shadow_soft_size = 0.25
            ob = bpy.data.objects.new(f"Practical_{idx}", pl)
            z = (it.get("z0", 0.0) + it.get("h", 300.0) * 0.2) * MM
            if it.get("type") == "floor_lamp":  # inside the dome shade, just under the bulb
                z = (it.get("z0", 0.0) + styled_furniture.floor_lamp_light_z_mm(it.get("h", 1550.0))) * MM
            loc = (it["center"][0] * MM, it["center"][1] * MM, z)
            if it.get("type") == "wall_light":  # inside the glass (no shadow): washes the wall around it
                pl.energy = (1.6 if preset == "evening" else 1.0) * boost
                pl.shadow_soft_size = 0.10
                a = math.radians(it.get("rotation_deg", 0.0))
                out = it.get("d", 110.0) * MM / 2 + styled_furniture.WALL_LIGHT_LIGHT_OUT  # front = local -y
                loc = (
                    loc[0] + out * math.sin(a),
                    loc[1] - out * math.cos(a),
                    (it.get("z0", 0.0) + it.get("h", 190.0) / 2) * MM,
                )
            ob.location = loc
            cols["Lights"].objects.link(ob)


# Eye-level cameras added to the current plan and to every variant that does not define one of the same name
# (a variant's own "cameras" entry wins). mm. (-200, 10150) lies inside the kitchen/dining room of the base plan
# and of every variant (checked against derived/*/geometry.json).
DEFAULT_NAMED_CAMERAS = {
    # owner sketch-pad note: "extra viewpoint for all sketches that shows the old shed"
    "dining_to_shed": {"location": [-200.0, 10150.0, 1550.0], "target": [6160.0, 9700.0, 1050.0], "lens": 34.0},
}


def add_default_named_cameras(cols, cams: dict, existing: set[str]) -> None:
    for cname, cspec in DEFAULT_NAMED_CAMERAS.items():
        if cname in existing:
            continue
        cams[f"eye/{cname}"] = add_camera(
            f"Cam_eye_{cname}",
            cols["Cameras"],
            tuple(c * MM for c in cspec["location"]),
            target=tuple(c * MM for c in cspec["target"]),
            lens=cspec["lens"],
        )


def setup_scene(
    bounds,
    cols,
    engine: str,
    samples: int,
    variant: dict | None = None,
    angles: int = 0,
    geo: dict | None = None,
    style: dict | None = None,
    lighting_override: str | None = None,
    device: str = "cpu",
    threads: int = 0,
) -> dict:
    s = bpy.context.scene
    minx, miny, maxx, maxy = bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    w, d = maxx - minx, maxy - miny

    if style is not None:
        _setup_styled_lighting(cols, geo or {}, style, lighting_override)
    else:
        world = bpy.data.worlds.new("World")
        world.use_nodes = True
        world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.92, 0.93, 0.95, 1)
        world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.5
        s.world = world

        sun = bpy.data.lights.new("Sun", "SUN")
        sun.energy = 2.2
        sun.angle = math.radians(8)
        sun_ob = bpy.data.objects.new("Sun", sun)
        sun_ob.rotation_euler = Euler((math.radians(40), math.radians(15), math.radians(-35)))
        cols["Lights"].objects.link(sun_ob)
        # soft interior fill so rooms are not black in the perspective views
        for i, (lx, ly) in enumerate([(2.6, 2.5), (2.6, 6.5), (1.5, 11.0), (-1.2, 5.0), (4.55, 1.45), (3.35, 0.47)]):
            pl = bpy.data.lights.new(f"Fill{i}", "POINT")
            pl.energy = 60
            pl.shadow_soft_size = 1.0
            o = bpy.data.objects.new(f"Fill{i}", pl)
            o.location = (lx, ly, 2.1)
            cols["Lights"].objects.link(o)

    if variant is not None:  # variant: top view, bird's-eye with furniture, eye-level camera(s)
        eye = variant_eye_camera(variant)
        cams = {
            "top_ortho": add_camera(
                "Cam_top_ortho",
                cols["Cameras"],
                (cx, cy, 30.0),
                ortho_scale=max(w, d) * 1.06,
                rotation=Euler((0, 0, 0)),
            ),
            "birdseye": add_camera(
                "Cam_birdseye", cols["Cameras"], (cx - 8.0, miny - 8.0, 14.0), target=(cx, cy - 0.3, 0.0), lens=38.0
            ),
            "eye_level": add_camera(
                "Cam_eye_level",
                cols["Cameras"],
                tuple(c * MM for c in eye["location"]),
                target=tuple(c * MM for c in eye["target"]),
                lens=eye["lens"],
            ),
        }
        named_cams = variant.get("cameras") if isinstance(variant.get("cameras"), dict) else {}
        for cname, cspec in named_cams.items():
            if not isinstance(cspec, dict):
                continue
            loc = cspec.get("location")
            tgt = cspec.get("target")
            if isinstance(loc, (list, tuple)) and isinstance(tgt, (list, tuple)) and len(loc) >= 2 and len(tgt) >= 2:
                loc3 = (*loc, 1550.0)[:3]
                tgt3 = (*tgt, 1050.0)[:3]
                cam_ob = add_camera(
                    f"Cam_eye_{cname}",
                    cols["Cameras"],
                    tuple(c * MM for c in loc3),
                    target=tuple(c * MM for c in tgt3),
                    lens=float(cspec.get("lens", 20.0)),
                )
                if cspec.get("orientation") == "portrait":
                    cam_ob["orientation"] = "portrait"
                cams[f"eye/{cname}"] = cam_ob
        add_default_named_cameras(cols, cams, set(named_cams))
    else:
        cams = base_cameras(cols, cx, cy, w, d, miny)
        add_default_named_cameras(cols, cams, set())
    cams.update(orbit_cameras(cols, bounds, angles))
    configure_engine(s, engine, samples, device=device, threads=threads)
    return {"cams": cams, "aspect_top": w / d}


def base_cameras(cols, cx, cy, w, d, miny) -> dict:
    return {
        # (a) orthographic top view: camera looks straight down, image up = +y (garden), right = +x
        "top_ortho": add_camera(
            "Cam_top_ortho",
            cols["Cameras"],
            (cx, cy, 30.0),
            ortho_scale=max(w, d) * 1.06,
            rotation=Euler((0, 0, 0)),
        ),
        # (b1) eye height in the front-left corner of the living room, looking to the garden (+y)
        "living_to_garden": add_camera(
            "Cam_living_to_garden", cols["Cameras"], (0.3, 0.3, 1.6), target=(3.0, 9.5, 1.1), lens=18.0
        ),
        # (b2) bird's-eye cut-away of the whole floor from the front-left, above
        "birdseye_cutaway": add_camera(
            "Cam_birdseye_cutaway", cols["Cameras"], (cx - 9.0, miny - 9.0, 13.0), target=(cx, cy - 0.5, 0.0), lens=40.0
        ),
    }


ORBIT_NAMES = {4: ["front_left", "front_right", "rear_right", "rear_left"]}


def orbit_cameras(cols, bounds, n: int) -> dict:
    """n cut-away bird's-eye cameras evenly around the footprint centre, starting at the front-left corner.

    Same framing as the base bird's-eye (horizontal distance ~ 9 m + half the depth, 13 m up, 40 mm lens).
    """
    if n <= 0:
        return {}
    minx, miny, maxx, maxy = bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    r = math.hypot(9.0, 9.0 + (maxy - miny) / 2)
    names = ORBIT_NAMES.get(n) or [f"angle_{round(i * 360 / n):03d}" for i in range(n)]
    cams = {}
    for i, name in enumerate(names):
        a = math.radians(225.0 + i * 360.0 / n)  # 225 deg = front-left (-x, -y), then front-right, rear-right, ...
        cams[f"angles/{name}"] = add_camera(
            f"Cam_angle_{name}",
            cols["Cameras"],
            (cx + r * math.cos(a), cy + r * math.sin(a), 13.0),
            target=(cx, cy, 0.0),
            lens=40.0,
        )
    return cams


def _configure_cycles_device(s, device_pref: str = "cpu") -> str:
    """Select GPU (Metal / OptiX / CUDA / HIP / oneAPI) when requested and available, else use CPU."""
    if device_pref in ("auto", "gpu"):
        addon = bpy.context.preferences.addons.get("cycles")
        prefs = addon.preferences if addon is not None else None
        if prefs is not None:
            try:
                avail_types = {t[0] for t in prefs.get_device_types(bpy.context)}
            except Exception:  # noqa: BLE001
                avail_types = {e.identifier for e in prefs.bl_rna.properties["compute_device_type"].enum_items}
            # On macOS Blender 5.3.0 headless Cycles Metal can stall during kernel init, so only try METAL on explicit --device gpu
            backends = (
                ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI")
                if device_pref == "gpu"
                else ("OPTIX", "CUDA", "HIP", "ONEAPI")
            )
            for backend in backends:
                if backend not in avail_types:
                    continue
                try:
                    prefs.compute_device_type = backend
                    prefs.refresh_devices()
                    gpus = [d for d in prefs.devices if d.type != "CPU"]
                except Exception:  # noqa: BLE001
                    gpus = []
                if gpus:
                    for d in prefs.devices:
                        d.use = d.type != "CPU"
                    s.cycles.device = "GPU"
                    if hasattr(s.cycles, "denoising_use_gpu"):
                        s.cycles.denoising_use_gpu = True
                    names = ", ".join(d.name for d in gpus)
                    print(f"[cycles] device=GPU ({backend}: {names})")
                    return f"GPU:{backend}"
    s.cycles.device = "CPU"
    if hasattr(s.cycles, "denoising_use_gpu"):
        s.cycles.denoising_use_gpu = False
    reason = "forced" if device_pref == "cpu" else "no GPU backend available"
    print(f"[cycles] device=CPU ({reason})")
    return "CPU"


def configure_engine(s, engine: str, samples: int, device: str = "cpu", threads: int = 0) -> None:
    if threads > 0:
        s.render.threads_mode = "FIXED"
        s.render.threads = threads
    if engine == "cycles":
        s.render.engine = "CYCLES"
        _configure_cycles_device(s, device)
        s.render.use_persistent_data = True
        s.cycles.samples = samples
        if hasattr(s.cycles, "use_adaptive_sampling"):
            s.cycles.use_adaptive_sampling = True
            s.cycles.adaptive_threshold = 0.08
            # Blender's automatic min samples defaults to 64, which disables adaptive sampling when samples <= 64
            s.cycles.adaptive_min_samples = max(4, min(12, samples // 3))
        if hasattr(s.cycles, "use_denoising"):
            s.cycles.use_denoising = True
            if hasattr(s.cycles, "denoising_prefilter"):
                s.cycles.denoising_prefilter = "FAST"
            if hasattr(s.cycles, "denoising_quality"):
                s.cycles.denoising_quality = "BALANCED"
        if hasattr(s.cycles, "caustics_reflective"):
            s.cycles.caustics_reflective = False
            s.cycles.caustics_refractive = False
        if hasattr(s.cycles, "sample_clamp_indirect"):
            s.cycles.sample_clamp_indirect = 8.0
        if hasattr(s.cycles, "max_bounces"):
            s.cycles.max_bounces = 4
            s.cycles.diffuse_bounces = 2
            s.cycles.glossy_bounces = 2
            s.cycles.transmission_bounces = 2
            s.cycles.transparent_max_bounces = 8  # allows looking through double-sided interior + exterior glazing
            s.cycles.volume_bounces = 0
    elif engine == "eevee":
        ids = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
        s.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in ids else "BLENDER_EEVEE_NEXT"
        s.eevee.taa_render_samples = samples
        if hasattr(s.eevee, "use_shadows"):
            s.eevee.use_shadows = True
    else:
        s.render.engine = "BLENDER_WORKBENCH"
        s.display.shading.light = "STUDIO"
        s.display.shading.color_type = "MATERIAL"
        s.display.shading.show_shadows = True
        s.display.shading.show_cavity = True
    vts = [i.identifier for i in s.view_settings.bl_rna.properties["view_transform"].enum_items]
    s.view_settings.view_transform = "AgX" if "AgX" in vts else "Filmic" if "Filmic" in vts else "Standard"
    s.render.image_settings.file_format = "PNG"
    s.render.film_transparent = False


def render_conditioning_passes(
    passes_dir: Path,
    cams: dict,
    cols: dict,
    res: tuple[int, int] = DEFAULT_EYE_RES,
    only: set[str] | None = None,
) -> list[Path]:
    """Render pixel-aligned clay.png, depth.png, and Freestyle edges.png for each eye-level camera."""
    s = bpy.context.scene
    vl = bpy.context.view_layer
    lc = {c.name: c for c in vl.layer_collection.children}

    eye_keys = sorted(k for k in cams if k.startswith("eye/"))
    if not eye_keys and "eye_level" in cams:
        eye_keys = ["eye_level"]
    if only:
        eye_keys = [k for k in eye_keys if k in only or k.split("/")[-1] in only]
    if not eye_keys:
        return []

    # Save current engine / world / view / visibility settings so we restore them cleanly even on error
    orig_engine = s.render.engine
    orig_vt = s.view_settings.view_transform
    orig_cam = s.camera
    orig_res = (s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage)
    orig_freestyle = s.render.use_freestyle
    orig_line_thickness = s.render.line_thickness
    orig_mat_override = vl.material_override
    orig_lc = {name: c.exclude for name, c in lc.items()}
    wnt = s.world.node_tree
    bg_node = wnt.nodes["Background"]
    wout_surf = wnt.nodes["World Output"].inputs["Surface"]
    orig_world_from = wout_surf.links[0].from_socket if wout_surf.links else None
    orig_bg_col = tuple(bg_node.inputs["Color"].default_value)
    orig_bg_str = bg_node.inputs["Strength"].default_value

    # Use EEVEE for fast passes unless Cycles was requested (e.g. headless CPU without GPU/Metal)
    use_cycles = orig_engine == "CYCLES"
    orig_cycles_state = (
        {
            "samples": s.cycles.samples,
            "use_denoising": getattr(s.cycles, "use_denoising", True),
            "adaptive_min_samples": getattr(s.cycles, "adaptive_min_samples", 0),
            "adaptive_threshold": getattr(s.cycles, "adaptive_threshold", 0.05),
            "max_bounces": getattr(s.cycles, "max_bounces", 4),
            "diffuse_bounces": getattr(s.cycles, "diffuse_bounces", 2),
            "glossy_bounces": getattr(s.cycles, "glossy_bounces", 2),
        }
        if use_cycles
        else {}
    )
    orig_eevee_samples = getattr(s.eevee, "taa_render_samples", None) if not use_cycles else None

    glass_obs = [ob for ob in cols["Openings"].objects if ob.get("kind") == "glass"]
    # High-poly organic foliage (e.g. 70k-poly potted plants) stalls single-threaded Freestyle edge extraction
    foliage_obs = (
        [ob for ob in cols.get("Items", ()).objects if ob.get("item_type") in ("plant", "plant_floor")]
        if "Items" in cols
        else []
    )
    orig_hide = {ob: ob.hide_render for ob in [*glass_obs, *foliage_obs]}

    def _set_pass_samples(
        n_eevee: int,
        n_cycles: int,
        denoise: bool = False,
        max_bounces: int = 2,
        diffuse_bounces: int = 2,
        glossy_bounces: int = 0,
    ) -> None:
        if use_cycles:
            s.cycles.samples = n_cycles
            if hasattr(s.cycles, "use_adaptive_sampling"):
                s.cycles.adaptive_min_samples = max(1, min(4, n_cycles))
                s.cycles.adaptive_threshold = 0.06
            if hasattr(s.cycles, "use_denoising"):
                s.cycles.use_denoising = denoise
            if hasattr(s.cycles, "max_bounces"):
                s.cycles.max_bounces = max_bounces
                s.cycles.diffuse_bounces = diffuse_bounces
                s.cycles.glossy_bounces = glossy_bounces
        else:
            s.eevee.taa_render_samples = n_eevee

    out_files: list[Path] = []
    try:
        # Connect flat Background directly to World Output during passes so HDRI sky does not bleed into depth/edges
        if orig_world_from is not None and orig_world_from != bg_node.outputs["Background"]:
            wnt.links.new(bg_node.outputs["Background"], wout_surf)

        if not use_cycles:
            ids = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
            eevee_id = "BLENDER_EEVEE" if "BLENDER_EEVEE" in ids else "BLENDER_EEVEE_NEXT"
            s.render.engine = eevee_id
        s.render.resolution_x, s.render.resolution_y = res
        s.render.resolution_percentage = 100

        for name in ["Walls", "WallsPlanCut", "WallsCutaway"]:
            lc[name].exclude = name != "Walls"
        lc["Ceilings"].exclude = False
        lc["Labels"].exclude = True
        if "ScaleFigures" in lc:
            lc["ScaleFigures"].exclude = True  # keep conditioning passes free of low-poly mannequins
        if "Exterior" in lc:
            lc["Exterior"].exclude = True  # keep conditioning passes strictly on interior + openings
        if "Neighbours" in lc:
            lc["Neighbours"].exclude = True

        # Hide glass panes during clay/depth/edges so windows don't occlude depth or edges
        for ob in glass_obs:
            ob.hide_render = True

        clay_mat = styled_materials.clay_override_material()
        depth_mat = styled_materials.depth_override_material(near_m=0.4, far_m=13.0)
        white_mat = styled_materials.white_emission_material()

        # Configure Freestyle lineset once (enable frustum culling so off-screen meshes are skipped)
        s.render.line_thickness = 1.4
        if hasattr(vl.freestyle_settings, "use_culling"):
            vl.freestyle_settings.use_culling = True
        if vl.freestyle_settings.linesets:
            ls = vl.freestyle_settings.linesets[0]
        else:
            ls = vl.freestyle_settings.linesets.new("ArchEdges")
        ls.select_silhouette = True
        ls.select_border = True
        ls.select_crease = True
        ls.select_edge_mark = False
        ls.select_material_boundary = False
        vl.freestyle_settings.crease_angle = math.radians(135.0)
        if ls.linestyle is None:
            ls.linestyle = bpy.data.linestyles.new("ArchLineStyle")
        ls.linestyle.color = (0.0, 0.0, 0.0)
        ls.linestyle.thickness = 1.4

        for key in eye_keys:
            cam_name = key.split("/", 1)[1] if "/" in key else key
            pdir = passes_dir / cam_name
            pdir.mkdir(parents=True, exist_ok=True)
            s.camera = cams[key]
            prx, pry = (res[1], res[0]) if cams[key].get("orientation") == "portrait" else res
            s.render.resolution_x, s.render.resolution_y = prx, pry
            tp = time.monotonic()

            # 1. Clay pass
            lc["Lights"].exclude = False
            _set_pass_samples(16, 12, denoise=True, max_bounces=2, diffuse_bounces=2, glossy_bounces=0)
            s.render.use_freestyle = False
            s.view_settings.view_transform = orig_vt
            bg_node.inputs["Color"].default_value = (0.95, 0.96, 0.98, 1.0)
            bg_node.inputs["Strength"].default_value = 0.85
            vl.material_override = clay_mat
            f_clay = pdir / "clay.png"
            s.render.filepath = str(f_clay)
            bpy.ops.render.render(write_still=True)
            out_files.append(f_clay)

            # 2. Depth pass (pure emission camera depth: 0 bounces, no lights needed)
            lc["Lights"].exclude = True
            _set_pass_samples(8, 2, denoise=False, max_bounces=0, diffuse_bounces=0, glossy_bounces=0)
            s.view_settings.view_transform = "Standard"
            bg_node.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
            bg_node.inputs["Strength"].default_value = 1.0
            vl.material_override = depth_mat
            f_depth = pdir / "depth.png"
            s.render.filepath = str(f_depth)
            bpy.ops.render.render(write_still=True)
            out_files.append(f_depth)

            # 3. Freestyle edges pass (flat white emission + Freestyle: 0 bounces, 1 sample, no lights)
            for ob in foliage_obs:
                ob.hide_render = True
            _set_pass_samples(4, 1, denoise=False, max_bounces=0, diffuse_bounces=0, glossy_bounces=0)
            s.view_settings.view_transform = "Standard"
            bg_node.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
            bg_node.inputs["Strength"].default_value = 1.0
            vl.material_override = white_mat
            s.render.use_freestyle = True
            f_edges = pdir / "edges.png"
            s.render.filepath = str(f_edges)
            bpy.ops.render.render(write_still=True)
            for ob in foliage_obs:
                ob.hide_render = orig_hide[ob]
            out_files.append(f_edges)
            print(f"[build_model] rendered passes -> {pdir}/{{clay,depth,edges}}.png ({time.monotonic() - tp:.1f}s)")
    finally:
        for name, excl in orig_lc.items():
            lc[name].exclude = excl
        for ob, hidden in orig_hide.items():
            ob.hide_render = hidden
        vl.material_override = orig_mat_override
        s.render.use_freestyle = orig_freestyle
        s.render.line_thickness = orig_line_thickness
        s.render.engine = orig_engine
        s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = orig_res
        s.camera = orig_cam
        for attr, val in orig_cycles_state.items():
            if hasattr(s.cycles, attr):
                setattr(s.cycles, attr, val)
        if orig_eevee_samples is not None and hasattr(s.eevee, "taa_render_samples"):
            s.eevee.taa_render_samples = orig_eevee_samples
        s.view_settings.view_transform = orig_vt
        bg_node.inputs["Color"].default_value = orig_bg_col
        bg_node.inputs["Strength"].default_value = orig_bg_str
        if orig_world_from is not None:
            wnt.links.new(orig_world_from, wout_surf)
    return out_files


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
        if angles_dir.is_dir() and not only:  # drop views of an earlier run with a different --angles
            for old in angles_dir.glob("*.png"):
                old.unlink()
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
            if "Fittings" in lc:  # ceiling-hung light fittings float in the air in open-top views
                lc["Fittings"].exclude = not ceilings
            lc["Labels"].exclude = label_z is None  # variant perspective views: no labels inside furniture
            if "Exterior" in lc:
                lc["Exterior"].exclude = not show_ext
            if "Neighbours" in lc:  # neighbour context in every perspective view, never in the flat plan view
                lc["Neighbours"].exclude = key == "top_ortho"
            if "ScaleFigures" in lc:
                # Show scale figures in bird's-eye overviews, hide in styled eye-level & named eye/* shots so mannequins don't block lenses
                lc["ScaleFigures"].exclude = ceilings and (styled or key.startswith("eye/"))
            for lab in cols["Labels"].objects:
                lab.location.z = label_z if label_z is not None else 0.005
            if s.render.engine == "BLENDER_WORKBENCH":  # workbench shadows would print the lifted labels on the floor
                s.display.shading.show_shadows = label_z != LABEL_Z_TOP
            for ob in cols["Openings"].objects:  # glass/frames stick out above a cut-away wall
                if ob.get("kind") in ("glass", "frame", "door_leaf", "door_handle"):
                    ob.hide_render = wall_set in ("WallsCutaway", "WallsPlanCut")
            for ob in cols["Lights"].objects:  # hide interior ceiling fill lights during open-top cut-away views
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


GLB_UV = "WorldXY"
GLB_UV_MAP = {"world": "WorldXY", "wall": "WallUV", "object": "ObjectXY"}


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
    cannot express (the exporter writes texCoord -1 and viewers sample one texel). For the export only: give each mesh
    using such an image-textured material a dedicated per-mode UV map (WorldXY, WallUV, ObjectXY) and wire it into the
    tile mapping instead. Procedural materials without a Base Color image texture are left untouched. Returns what
    restore_export_uvs() undoes."""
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


def _flat_colours_for_export() -> list[tuple]:
    """Procedural base colours (materials.build_pbr_material: noise / wave / brick / Voronoi patterns mixed between
    the style's colours) have no glTF equivalent, so the exporter writes no base colour and viewers draw the material
    white (owner 2026-12-09: the share view lost the tirol_main walls, worktop, dining wood, velvet, accent wall).
    For the export only: unlink such a Base Color and set it to the mean of the constant colours in its node chain
    (Mix A/B, colour-ramp stops), falling back to the material's viewport colour. Image-texture chains are left as
    they are. Returns what restore_flat_colours() undoes."""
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


GLB_GLASS = {"baseColorFactor": [0.86, 0.93, 0.97, 0.14], "metallicFactor": 0.0, "roughnessFactor": 0.05}


def _glb_clear_glass(path: Path) -> None:
    """Make the window / partition glass see-through in the .glb (owner 2026-12-09: the share view drew it white).
    The Cycles glass (Transparent + Glossy via Light Path) has no glTF equivalent, so the exporter writes the material
    without any PBR values and viewers fall back to opaque white. Rewrites the JSON chunk: every material named
    *glass* (not the black hob glass) gets a faint tint, alphaMode BLEND and no metal."""
    import struct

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

    # Cycles interiors come out a little dark next to the EEVEE views: --exposure, or a decor trial's own value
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
    # Diagnostic/base builds export .glb by default; styled runs skip the 12s GLB re-export unless --glb is passed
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
