"""Build the Tirol 104 ground-floor 3D model in Blender from model/derived/geometry.json.

Run headless (idempotent: the scene is reset on every run):

    blender -b -P scripts/blender/build_model.py -- \
        --geometry model/derived/geometry.json --out model/derived [--no-render] [--samples 32] [--angles 4]

Outputs (in --out):
    ground_floor.blend, ground_floor.glb, renders/{top_ortho,living_to_garden,birdseye_cutaway}.png,
    renders/angles/{front_left,front_right,rear_right,rear_left}.png (cut-away views all around; --angles N, 0 = off)
    variant geometry (has a "variant" key): <blend-name>.blend/.glb, renders/{top_ortho,birdseye,eye_level}.png,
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
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Vector
from mathutils.bvhtree import BVHTree

MM = 0.001  # mm -> m

WALL_COLOURS = {  # by wall "type" in geometry.json; original house = cool greys, extension = warm
    "exterior_cavity": (0.62, 0.64, 0.68),
    "party_wall": (0.45, 0.47, 0.52),
    "former_exterior": (0.70, 0.66, 0.60),
    "partition": (0.88, 0.88, 0.86),
    "solid_block": (0.55, 0.55, 0.55),
    "exterior_extension": (0.78, 0.60, 0.46),
}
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
ADDED_WALL_COLOUR = (0.45, 0.78, 0.48)  # walls added by a variant
REMOVED_WALL_COLOUR = (0.90, 0.15, 0.12)  # ghost of walls removed by a variant
REMOVED_WALL_H = 0.30  # m, low ghost prism so it never hides the interior
CUTAWAY_Z = 2.0  # m, wall height in the bird's-eye cut-away render
PLAN_CUT_Z = 1.2  # m, horizontal section height for the top view (architectural plan convention)
LABEL_Z_TOP = 2.9  # m, labels are lifted above all geometry for the top view


# --------------------------------------------------------------------------- helpers
def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    root = Path(__file__).resolve().parents[2]
    p = argparse.ArgumentParser(prog="build_model.py")
    p.add_argument("--geometry", default=str(root / "model/derived/geometry.json"))
    p.add_argument("--out", default=str(root / "model/derived"))
    p.add_argument("--no-render", action="store_true", help="build + save .blend/.glb only")
    p.add_argument("--samples", type=int, default=32, help="EEVEE render samples")
    p.add_argument("--engine", choices=["eevee", "workbench"], default="eevee")
    p.add_argument("--blend-name", default="ground_floor", help="stem of the .blend/.glb files in --out")
    p.add_argument("--angles", type=int, default=4,
                   help="extra cut-away bird's-eye views around the floor -> renders/angles/ (0 = none)")  # fmt: skip
    return p.parse_args(argv)


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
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

    best, best_d = (sum(xs) / len(xs), sum(ys) / len(ys)), -1.0
    n = 40
    for i in range(n + 1):
        for j in range(n + 1):
            x = min(xs) + (max(xs) - min(xs)) * i / n
            y = min(ys) + (max(ys) - min(ys)) * j / n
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
    mod.solver = "EXACT"
    mod.object = cutter
    with bpy.context.temp_override(object=target, active_object=target, selected_objects=[target]):
        bpy.ops.object.modifier_apply(modifier=mod.name)


# --------------------------------------------------------------------------- build
def build(geo: dict) -> dict:
    assert geo.get("units", "mm") == "mm", "geometry.json is expected in mm"
    cols = {n: collection(n) for n in ["Walls", "Floors", "Openings", "Fixtures", "Labels", "Cameras", "Lights"]}
    cols["WallsCutaway"] = collection("WallsCutaway")
    cols["WallsPlanCut"] = collection("WallsPlanCut")
    cols["Ceilings"] = collection("Ceilings")
    report: dict = {"warnings": []}

    # walls
    wall_mats = {t: material(f"wall_{t}", rgb) for t, rgb in WALL_COLOURS.items()}
    walls = []
    for w in geo["walls"]:
        mat = wall_mats.get(w["type"]) or wall_mats.setdefault(w["type"], material(f"wall_{w['type']}", (0.7,) * 3))
        if w.get("status") == "added":  # variant: new wall
            mat = wall_mats.get("_added") or wall_mats.setdefault("_added", material("wall_added", ADDED_WALL_COLOUR))
        ob = prism(w["id"], w["polygon"], 0.0, w["height"] * MM, cols["Walls"], mat)
        ob["wall_type"] = w["type"]
        if "status" in w:
            ob["status"] = w["status"]
        walls.append(ob)

    if geo.get("removed_walls"):  # variant: ghosts of removed walls (low, translucent red)
        cols["RemovedWalls"] = collection("RemovedWalls")
        ghost = material("wall_removed_ghost", REMOVED_WALL_COLOUR, roughness=0.6, alpha=0.45)
        for w in geo["removed_walls"]:
            ob = prism(f"{w['id']}_removed", w["polygon"], 0.0, REMOVED_WALL_H, cols["RemovedWalls"], ghost)
            ob["wall_type"] = w.get("type", "")
            ob["status"] = "removed"

    # openings: cutter boxes (kept, as wireframes, in the Openings collection) + boolean difference
    glass = material("glass", (0.65, 0.82, 0.95), roughness=0.05, alpha=0.35)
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
        bpy.context.view_layer.update()
        hit = [w for w in walls if overlaps(bbox2d(w), bbox2d(cut)) and meshes_intersect(w, cut)]
        if not hit:
            report["warnings"].append(f"opening {o['id']} intersects no wall")
        for w in hit:
            apply_boolean(w, cut)
        cut.hide_set(True)  # keep the cutter in the .blend (Alt+H to show) but out of the .glb / renders
        if o["kind"] == "window":  # thin glass pane in the middle of the wall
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

    # sectioned copies of the walls: plan cut (top view) and cut-away (bird's-eye view)
    for w in walls:
        sectioned_copy(w, PLAN_CUT_Z, cols["WallsPlanCut"], "_plan")
        sectioned_copy(w, CUTAWAY_Z, cols["WallsCutaway"], "_cut")

    # floors + labels
    label_mat = material("label", (0.08, 0.08, 0.1), roughness=1.0)
    ceiling_mat = material("ceiling", (0.95, 0.95, 0.93), roughness=0.9)
    item_rings = [clean_ring(it["polygon"]) for it in geo.get("items", []) if it.get("z0", 0) < 1000]
    for i, r in enumerate(geo["rooms"]):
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
        cols["Labels"].objects.link(lab)
        ceil_z = r["ceiling_height"] * MM
        prism(f"{r['id']}_ceiling", r["polygon"], ceil_z, ceil_z + 0.02, cols["Ceilings"], ceiling_mat)

    # roof features (lichtstraat): a thin translucent slab just above the extension ceiling
    for rf in geo.get("roof_features", []):
        if rf["kind"] == "rooflight_strip":
            ob = prism(rf["id"], rf["polygon"], 2.60, 2.63, cols["Openings"], glass)
            ob["kind"] = "glass"

    # fixtures
    fix_mat = material("fixture_hatched", (0.62, 0.64, 0.68), roughness=0.9, hatch=True)
    stair_mat = material("stair", (0.70, 0.62, 0.52), roughness=0.7)
    for f in geo["fixtures"]:
        kind = f["kind"].lower()
        if "stair" in kind:
            build_stair(f, cols["Fixtures"], stair_mat)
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
        build_items(geo["items"], cols["Items"])

    report["bounds"] = footprint_bounds(geo)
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

    def box(self, lx, ly, z0, w, d, h, mat, cyl=False) -> bpy.types.Object:
        """Box (or vertical cylinder) centred at local (lx, ly), from z0 to z0 + h above the item's z0."""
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
            ob.location, ob.rotation_euler, ob.scale = loc, Euler((0, 0, self.a)), (w, d, h)
            self.coll.objects.link(ob)
            me.materials.append(mat)
        else:
            ob = box(name, loc, (w, d, h), self.a, self.coll, mat)
        ob["item_id"] = self.it["id"]
        ob["item_type"] = self.it.get("type", "")
        ob["category"] = self.it.get("category", "")
        return ob


def _chairs(f: ItemFrame, n_side: int, ends: bool, mat) -> None:
    """n_side chairs along each long side (local ±y) and optionally one at each end (local ±x)."""
    cw, cd = 0.42, 0.42
    for k in range(n_side):
        lx = -f.w / 2 + f.w * (k + 0.5) / n_side
        for sgn in (-1, 1):
            ly = sgn * (f.d / 2 + 0.12)
            f.box(lx, ly, 0.0, cw, cd, 0.45, mat)  # seat
            f.box(lx, ly + sgn * (cd / 2 - 0.03), 0.45, cw, 0.05, 0.42, mat)  # back rest (away from table)
    if ends:
        for sgn in (-1, 1):
            lx = sgn * (f.w / 2 + 0.12)
            f.box(lx, 0.0, 0.0, cd, cw, 0.45, mat)
            f.box(lx + sgn * (cd / 2 - 0.03), 0.0, 0.45, 0.05, cw, 0.42, mat)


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
    glass = item_mat("_glass", (0.70, 0.86, 0.95), roughness=0.05, alpha=0.35)

    if t in ("kitchen_run", "kitchen_peninsula", "sink_unit", "hob_unit", "dishwasher") or (
        cat == "kitchen" and t not in ("kitchen_island",) and h <= 1.0 and f.z0 == 0
    ):
        top = 0.04
        f.box(0, 0.02, 0.0, w, d - 0.04, h - top, body)  # carcass, fronts set back slightly
        f.box(0, 0, h - top, w, d, top, worktop)  # worktop slab
    elif t == "kitchen_island":
        top = 0.04
        f.box(0, -0.12, 0.0, w - 0.1, d - 0.3, h - top, body)  # carcass, overhang on the back (seating) side
        f.box(0, 0, h - top, w, d, top, worktop)
    elif t == "wall_cabinets":
        f.box(0, 0, 0.0, w, d, h, body)
    elif t in ("bar_stool",):
        f.box(0, 0, 0.0, 0.06, 0.06, h - 0.05, dark)
        f.box(0, 0, h - 0.05, w, d, 0.05, wood, cyl=True)
    elif t.startswith("sofa") or t == "armchair":
        arm = min(0.18, w * 0.15)
        back = min(0.22, d * 0.25)
        f.box(0, -back / 2, 0.0, w, d - back, 0.42, fabric)  # seat
        f.box(0, -d / 2 + back / 2 + (d - back), 0.0, w, back, h, fabric)  # back rest (local +y)
        for sgn in (-1, 1):
            f.box(sgn * (w / 2 - arm / 2), 0.0, 0.0, arm, d, 0.62, fabric)  # arms
        if t == "sofa_corner":  # chaise towards local +x
            f.box(w / 2 - 0.45, -d / 2 + 0.45, 0.0, 0.9, 0.9, 0.42, fabric)
    elif t.startswith("dining_table") or t == "desk":
        legs = 0.06
        if t == "dining_table_round":
            f.box(0, 0, h - 0.04, w, d, 0.04, wood, cyl=True)
            f.box(0, 0, 0.0, 0.12, 0.12, h - 0.04, wood, cyl=True)
            for lx, ly in [(0, -1), (0, 1), (-1, 0), (1, 0)]:
                f.box(lx * (w / 2 + 0.12), ly * (d / 2 + 0.12), 0.0, 0.42, 0.42, 0.45, wood)
            return
        f.box(0, 0, h - 0.04, w, d, 0.04, wood)
        for sx in (-1, 1):
            for sy in (-1, 1):
                f.box(sx * (w / 2 - legs), sy * (d / 2 - legs), 0.0, legs, legs, h - 0.04, wood)
        if t == "desk":
            f.box(0, -d / 2 - 0.12, 0.0, 0.45, 0.45, 0.45, dark)
        else:
            n = 3 if t == "dining_table_6" else 2
            _chairs(f, n, t == "dining_table_6" and w >= 2.0, item_mat("_chair", (0.30, 0.30, 0.32), roughness=0.7))
    elif t == "dining_chair":
        f.box(0, 0, 0.0, w, d, 0.45, wood)
        f.box(0, d / 2 - 0.03, 0.45, w, 0.05, h - 0.45, wood)
    elif t == "bench":
        f.box(0, 0, 0.0, w, d, h, wood)
    elif t == "coffee_table":
        f.box(0, 0, h - 0.04, w, d, 0.04, wood)
        f.box(0, 0, 0.0, w - 0.1, d - 0.1, h - 0.04, item_mat("_wood_dark", (0.42, 0.30, 0.20)))
    elif t == "tv_unit":
        f.box(0, 0, 0.0, w, d, h, wood)
        tv_w = min(1.45, w * 0.8)
        f.box(0, d / 2 - 0.12, h, tv_w, 0.05, 0.82, dark)  # screen near the back, facing the front
    elif t == "rug":
        f.box(0, 0, 0.0, w, d, max(h, 0.008), item_mat("_rug", (0.78, 0.72, 0.62), roughness=1.0))
    elif t in ("toilet_wall_hung", "toilet_floor"):
        if t == "toilet_wall_hung":
            frame = 0.15
            f.box(0, d / 2 - frame / 2, 0.0, w, frame, 1.1, item_mat("_frame", (0.80, 0.80, 0.80)))  # built-in frame
            f.box(0, -frame / 2, 0.22, w * 0.9, d - frame, 0.18, white)  # bowl
        else:
            f.box(0, d / 2 - 0.09, 0.0, w, 0.18, h, white)  # cistern
            f.box(0, -0.09, 0.0, w * 0.6, d - 0.18, 0.40, white)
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


def build_items(items: list[dict], coll) -> None:
    for it in items:
        try:
            build_item(it, coll)
        except Exception as e:  # noqa: BLE001 - one odd item must not break the build: draw a plain block
            print(f"[build_model] WARNING item {it.get('id')}: {e!r}; drawn as a plain block")
            f = ItemFrame(it, coll)
            f.box(0, 0, 0.0, f.w, f.d, f.h, item_mat(it.get("category", "")))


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


def label_text(name: str, area: float) -> str:
    name = name.replace(" (", "\n(") if len(name) > 14 else name
    if len(name) > 18 and "\n" not in name:
        name = name.replace(" + ", " +\n", 1)
    return f"{name}\n{area:.1f} m²"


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


STAIR_TREAD_T = 0.040  # tread thickness (m)
STAIR_NOSING = 0.020  # tread overhang past the riser board
STAIR_RISER_T = 0.018  # thin riser board
STAIR_STRINGER_W = 0.040  # stringer thickness (x)
STAIR_STRINGER_D = 0.280  # stringer depth, measured perpendicular to the pitch
STAIR_STRINGER_UP = 0.050  # stringer top edge above the nosing line


def _extruded_x(bm, profile_yz, xa: float, xb: float) -> None:
    """Add a closed solid to bm: a convex (y, z) profile (metres) extruded along x from xa to xb."""
    if signed_area(profile_yz) < 0:  # counter-clockwise in (y, z) -> the +x cap faces +x
        profile_yz = list(reversed(profile_yz))
    a = [bm.verts.new((xa, y, z)) for y, z in profile_yz]
    b = [bm.verts.new((xb, y, z)) for y, z in profile_yz]
    bm.faces.new(list(reversed(a)))  # normal -x
    bm.faces.new(b)  # normal +x
    n = len(profile_yz)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))


def _mesh_object(name: str, bm, coll, mat) -> bpy.types.Object:
    bm.normal_update()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    if mat:
        me.materials.append(mat)
    return ob


def build_stair(f: dict, coll, mat) -> None:
    """Open wooden straight flight over the fixture's bbox, rising towards +y (rear).

    Per step a 40 mm tread slab (own going + small nosing) and a thin riser board ({id}_stepNN), carried by two
    sloping stringers along the long sides of the bbox ({id}_stringer_L/R). The volume under the flight is open.
    """
    ring = clean_ring(f["polygon"])
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    going, riser = 0.22, 0.19
    n = max(1, round((y1 - y0) / going))
    g = (y1 - y0) / n
    sw = min(STAIR_STRINGER_W, (x1 - x0) / 4)
    xi0, xi1 = x0 + sw, x1 - sw  # treads and risers span between the stringers

    def rect(ya, yb, za, zb):  # (y, z) rectangle
        return [(ya, za), (yb, za), (yb, zb), (ya, zb)]

    for k in range(n):
        yf = y0 + k * g  # riser line of step k
        zt = (k + 1) * riser  # top of tread k
        bm = bmesh.new()
        _extruded_x(bm, rect(max(y0, yf - STAIR_NOSING), yf + g, zt - STAIR_TREAD_T, zt), xi0, xi1)  # tread
        _extruded_x(bm, rect(yf, yf + STAIR_RISER_T, k * riser, zt - STAIR_TREAD_T), xi0, xi1)  # riser board
        ob = _mesh_object(f"{f['id']}_step{k + 1:02d}", bm, coll, mat)
        ob["kind"] = f["kind"]

    # stringers: a band of depth STAIR_STRINGER_D below a top edge STAIR_STRINGER_UP above the nosing line,
    # clipped to the floor (z = 0), the bbox ends (y0, y1) and just above the top tread
    slope = riser / g
    dz = STAIR_STRINGER_D * math.hypot(1.0, slope)  # vertical depth of the band
    top_cap = n * riser + STAIR_STRINGER_UP

    def z_top(y):
        return (y - y0) * slope + riser + STAIR_STRINGER_UP

    y_floor = min(y1, y0 + max(0.0, dz - z_top(y0)) / slope)  # bottom edge meets z = 0
    y_cap = min(y1, y0 + (top_cap - z_top(y0)) / slope)  # top edge meets the cap
    prof = [(y0, 0.0), (y_floor, 0.0), (y1, max(0.0, min(top_cap, z_top(y1) - dz))), (y1, top_cap),
            (y_cap, top_cap), (y0, z_top(y0))]
    clean: list[tuple[float, float]] = []
    for p in prof:
        if not clean or math.dist(p, clean[-1]) > 1e-6:
            clean.append(p)
    if len(clean) > 2 and math.dist(clean[0], clean[-1]) < 1e-6:
        clean.pop()
    for side, (xa, xb) in (("L", (x0, x0 + sw)), ("R", (x1 - sw, x1))):
        bm = bmesh.new()
        _extruded_x(bm, clean, xa, xb)
        ob = _mesh_object(f"{f['id']}_stringer_{side}", bm, coll, mat)
        ob["kind"] = f["kind"]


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


def setup_scene(bounds, cols, engine: str, samples: int, variant: dict | None = None, angles: int = 0) -> dict:
    s = bpy.context.scene
    minx, miny, maxx, maxy = bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    w, d = maxx - minx, maxy - miny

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
    for i, (lx, ly) in enumerate([(2.6, 2.5), (2.6, 6.5), (1.5, 11.0), (-1.2, 5.0)]):
        pl = bpy.data.lights.new(f"Fill{i}", "POINT")
        pl.energy = 60
        pl.shadow_soft_size = 1.0
        o = bpy.data.objects.new(f"Fill{i}", pl)
        o.location = (lx, ly, 2.1)
        cols["Lights"].objects.link(o)

    if variant is not None:  # variant: top view, bird's-eye with furniture, one eye-level view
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
    else:
        cams = base_cameras(cols, cx, cy, w, d, miny)
    cams.update(orbit_cameras(cols, bounds, angles))
    configure_engine(s, engine, samples)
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


def configure_engine(s, engine: str, samples: int) -> None:
    if engine == "eevee":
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


def render_all(out: Path, cams: dict, cols: dict, aspect_top: float, variant: bool = False) -> list[Path]:
    s = bpy.context.scene
    rdir = out / "renders"
    rdir.mkdir(parents=True, exist_ok=True)
    lc = {c.name: c for c in bpy.context.view_layer.layer_collection.children}
    # shot: (resolution, visible wall collection, ceilings?, label z)
    shots = [
        ("top_ortho", (round(2000 * aspect_top), 2000), "WallsPlanCut", False, LABEL_Z_TOP),
        ("living_to_garden", (1920, 1280), "Walls", True, 0.005),
        ("birdseye_cutaway", (1920, 1440), "WallsCutaway", False, 0.005),
    ]
    if variant:  # labels would float inside furniture in the perspective views: show them only on top
        shots = [
            ("top_ortho", (round(2000 * aspect_top), 2000), "WallsPlanCut", False, LABEL_Z_TOP),
            ("birdseye", (1920, 1440), "WallsCutaway", False, None),
            ("eye_level", (1920, 1280), "Walls", True, None),
        ]
    orbit_label_z = None if variant else 0.005
    shots += [(k, (1440, 1080), "WallsCutaway", False, orbit_label_z) for k in cams if k.startswith("angles/")]
    angles_dir = rdir / "angles"
    if angles_dir.is_dir():  # drop views of an earlier run with a different --angles
        for old in angles_dir.glob("*.png"):
            old.unlink()
    angles_dir.mkdir(exist_ok=True)
    files = []
    wall_sets = ["Walls", "WallsPlanCut", "WallsCutaway"]
    for key, (rx, ry), wall_set, ceilings, label_z in shots:
        for name in wall_sets:
            lc[name].exclude = name != wall_set
        lc["Ceilings"].exclude = not ceilings
        lc["Labels"].exclude = label_z is None  # variant perspective views: no labels inside furniture
        for lab in cols["Labels"].objects:
            lab.location.z = label_z if label_z is not None else 0.005
        if s.render.engine == "BLENDER_WORKBENCH":  # workbench shadows would print the lifted labels on the floor
            s.display.shading.show_shadows = label_z != LABEL_Z_TOP
        for ob in cols["Openings"].objects:  # glass panes stick out above a cut-away wall
            if ob.get("kind") == "glass":
                ob.hide_render = wall_set == "WallsCutaway"
        s.camera = cams[key]
        s.render.resolution_x, s.render.resolution_y = rx, ry
        s.render.resolution_percentage = 100
        f = rdir / f"{key}.png"
        s.render.filepath = str(f)
        bpy.ops.render.render(write_still=True)
        files.append(f)
        print(f"[build_model] rendered {f}")
    lc["Walls"].exclude = False
    for name in ["WallsPlanCut", "WallsCutaway", "Ceilings"]:
        lc[name].exclude = True
    for lab in cols["Labels"].objects:
        lab.location.z = 0.005
    lc["Labels"].exclude = False
    s.camera = cams["birdseye" if variant else "birdseye_cutaway"]
    return files


def export_glb(path: Path) -> None:
    lc = {c.name: c for c in bpy.context.view_layer.layer_collection.children}
    for name in ["WallsPlanCut", "WallsCutaway", "Ceilings"]:
        lc[name].exclude = True
    for o in bpy.data.objects:
        o.select_set(False)
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_visible=True,
        export_cameras=True,
        export_lights=False,
        export_apply=True,
        export_yup=True,
    )


def main() -> None:
    args = parse_args()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    geo = json.loads(Path(args.geometry).read_text())

    reset_scene()
    report = build(geo)
    cols = {c.name: c for c in bpy.data.collections}
    lc = {c.name: c for c in bpy.context.view_layer.layer_collection.children}
    for name in ["WallsPlanCut", "WallsCutaway", "Ceilings"]:
        lc[name].exclude = True
    variant = geo.get("variant") if isinstance(geo.get("variant"), dict) else None
    scene_info = setup_scene(report["bounds"], cols, args.engine, args.samples, variant, angles=args.angles)

    for w in report["warnings"]:
        print(f"[build_model] WARNING {w}")
    for oid, hit in report.get("cuts", {}).items():
        print(f"[build_model] opening {oid} cut into {hit}")

    if variant is not None:
        print(f"[build_model] variant {variant.get('name')}: {len(geo.get('items', []))} items, "
              f"{len(geo.get('removed_walls', []))} removed walls")  # fmt: skip
    glb, blend = out / f"{args.blend_name}.glb", out / f"{args.blend_name}.blend"
    export_glb(glb)
    print(f"[build_model] exported {glb}")
    if not args.no_render:
        render_all(out, scene_info["cams"], cols, scene_info["aspect_top"], variant=variant is not None)
    bpy.context.preferences.filepaths.save_version = 0  # no .blend1 backups
    bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True)
    print(f"[build_model] saved {blend}")


if __name__ == "__main__":
    main()
