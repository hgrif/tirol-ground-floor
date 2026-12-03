"""Build the Tirol 104 ground-floor 3D model in Blender from model/derived/geometry.json.

Run headless (idempotent: the scene is reset on every run):

    blender -b -P scripts/blender/build_model.py -- \
        --geometry model/derived/geometry.json --out model/derived [--no-render] [--samples 32]

Outputs (in --out):
    ground_floor.blend, ground_floor.glb, renders/{top_ortho,living_to_garden,birdseye_cutaway}.png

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


def interior_point(ring: list[tuple[float, float]]) -> tuple[float, float]:
    """Point well inside a (possibly concave) polygon: grid search for max distance to the edges."""

    def inside(x, y):
        c = False
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                c = not c
        return c

    def edge_dist(x, y):
        best = float("inf")
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
            dx, dy = x2 - x1, y2 - y1
            t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy or 1)))
            best = min(best, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
        return best

    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    best, best_d = (sum(xs) / len(xs), sum(ys) / len(ys)), -1.0
    n = 40
    for i in range(n + 1):
        for j in range(n + 1):
            x = min(xs) + (max(xs) - min(xs)) * i / n
            y = min(ys) + (max(ys) - min(ys)) * j / n
            if inside(x, y):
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
        ob = prism(w["id"], w["polygon"], 0.0, w["height"] * MM, cols["Walls"], mat)
        ob["wall_type"] = w["type"]
        walls.append(ob)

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
    for i, r in enumerate(geo["rooms"]):
        mat = material(f"floor_{r['id']}", ROOM_COLOURS[i % len(ROOM_COLOURS)], roughness=0.9)
        fl = prism(f"{r['id']}_floor", r["polygon"], -0.02, 0.0, cols["Floors"], mat)
        fl["room_name"] = r["name"]
        fl["ceiling_height_m"] = r["ceiling_height"] * MM
        ring = clean_ring(r["polygon"])
        area = signed_area(ring)
        x, y = interior_point(ring)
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

    report["bounds"] = footprint_bounds(geo)
    return report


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


def build_stair(f: dict, coll, mat) -> None:
    """Straight flight of steps over the fixture's bbox, rising towards +y (rear)."""
    ring = clean_ring(f["polygon"])
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    going, riser = 0.22, 0.19
    n = max(1, round((y1 - y0) / going))
    g = (y1 - y0) / n
    for k in range(n):
        poly = [[x0 / MM, (y0 + k * g) / MM], [x1 / MM, (y0 + k * g) / MM], [x1 / MM, y1 / MM], [x0 / MM, y1 / MM]]
        ob = prism(f"{f['id']}_step{k + 1:02d}", poly, k * riser, (k + 1) * riser, coll, mat)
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


def setup_scene(bounds, cols, engine: str, samples: int) -> dict:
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

    cams = {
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
    return {"cams": cams, "aspect_top": w / d}


def render_all(out: Path, cams: dict, cols: dict, aspect_top: float) -> list[Path]:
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
    files = []
    wall_sets = ["Walls", "WallsPlanCut", "WallsCutaway"]
    for key, (rx, ry), wall_set, ceilings, label_z in shots:
        for name in wall_sets:
            lc[name].exclude = name != wall_set
        lc["Ceilings"].exclude = not ceilings
        for lab in cols["Labels"].objects:
            lab.location.z = label_z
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
    s.camera = cams["birdseye_cutaway"]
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
    scene_info = setup_scene(report["bounds"], cols, args.engine, args.samples)

    for w in report["warnings"]:
        print(f"[build_model] WARNING {w}")
    for oid, hit in report.get("cuts", {}).items():
        print(f"[build_model] opening {oid} cut into {hit}")

    export_glb(out / "ground_floor.glb")
    print(f"[build_model] exported {out / 'ground_floor.glb'}")
    if not args.no_render:
        render_all(out, scene_info["cams"], cols, scene_info["aspect_top"])
    bpy.context.preferences.filepaths.save_version = 0  # no .blend1 backups
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "ground_floor.blend"), compress=True)
    print(f"[build_model] saved {out / 'ground_floor.blend'}")


if __name__ == "__main__":
    main()
