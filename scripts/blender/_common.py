"""Shared pure-Python & bpy helpers for Blender build/render scripts (single source of truth).

Provides:
- repo / ``src/`` path setup so Blender's bundled Python can import pure-Python ``tirol.*`` modules;
- canonical constants (``MM``, ``SLAT_W``, ``SLAT_PITCH``);
- single sRGB -> linear colour conversion (``srgb_to_linear``, ``hex_to_linear``, ``hex_to_rgba``);
- unified surface-of-revolution builder ``lathe(...)`` with an explicit ``(r, z)`` profile convention;
- ``load_style_json(...)`` delegating to ``tirol.style.model.resolve_style_json`` (with a pure-stdlib fallback
  having identical circular-``extends`` protection when Blender's Python lacks pydantic/shapely);
- reusable Blender mesh/collection/geometry primitives shared by ``build_model.py``, ``openings.py``,
  ``stair_mesh.py``, and ``scene_lighting.py``.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parents[1]
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(ROOT / "src") not in sys.path:
    sys.path.append(str(ROOT / "src"))

import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Euler, Vector  # noqa: E402

MM = 0.001  # mm -> m
SLAT_W, SLAT_PITCH = 30, 130  # slat_screen fins (mm): owner 2026-12-04 "open it up"
MERGED_STYLE_KEYS = ("materials", "furniture_assets", "reference_boards")


# --------------------------------------------------------------------------- colour helpers
def srgb_to_linear(c: float) -> float:
    """Convert one sRGB channel (0..1) to linear light."""
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear(hex_color: str) -> tuple[float, float, float]:
    """Convert an sRGB ``#RRGGBB`` hex colour to linear RGB (0..1)."""
    h = hex_color.strip().lstrip("#")
    r, g, b = int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0
    return (srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b))


def hex_to_rgba(hex_color: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    """Convert an sRGB ``#RRGGBB`` hex colour to linear RGBA (0..1)."""
    r, g, b = hex_to_linear(hex_color)
    return (r, g, b, alpha)


# --------------------------------------------------------------------------- style JSON loader
def _find_style_path(style_arg: str | Path) -> Path | None:
    p = Path(style_arg)
    if p.exists():
        return p
    cand = ROOT / "model/styles" / f"{p.stem}.json"
    if cand.exists():
        return cand
    return None


def _resolve_style_json_stdlib(path: Path, _seen: tuple[str, ...] = ()) -> dict:
    """Stdlib-only fallback mirroring ``tirol.style.model.resolve_style_json`` (with circular-extends check)."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    parent_name = raw.get("extends")
    if not parent_name:
        return raw
    parent_stem = Path(parent_name).stem
    if parent_stem in _seen or parent_stem == path.stem:
        raise ValueError(f"style {path.stem!r}: circular extends via {parent_name!r}")
    parent_path = _find_style_path(parent_name)
    if parent_path is None:
        sibling = path.parent / f"{Path(parent_name).stem}.json"
        if sibling.exists():
            parent_path = sibling
    if parent_path is None or not parent_path.exists():
        raise FileNotFoundError(f"style {path.stem!r} extends missing style {parent_name!r}")
    parent = _resolve_style_json_stdlib(parent_path, (*_seen, path.stem))
    merged = {**parent, **raw}
    for key in MERGED_STYLE_KEYS:
        merged[key] = {**parent.get(key, {}), **raw.get(key, {})}
    return merged


def load_style_json(style_arg: str | Path | None) -> dict | None:
    """Load and resolve a style JSON file (name or path), delegating to ``tirol.style.model.resolve_style_json``."""
    if not style_arg:
        return None
    p = _find_style_path(style_arg)
    if p is None:
        raise SystemExit(f"style profile not found: {style_arg}")
    try:
        from tirol.style.model import resolve_style_json
    except ImportError:
        return _resolve_style_json_stdlib(p)
    return resolve_style_json(p)


# --------------------------------------------------------------------------- shared lathe helper
def lathe(
    f,
    profile,
    mat,
    *,
    lx: float = 0.0,
    ly: float = 0.0,
    segments: int = 36,
    sx: float = 1.0,
    sy: float = 1.0,
    cap_bottom: bool = False,
    cap_top: bool = False,
    material2=None,
    stripe: int = 0,
    weld: bool = False,
) -> bpy.types.Object:
    """Surface of revolution around vertical axis at local ``(lx, ly)``.

    ``profile`` is a sequence of ``(r, z)`` pairs in metres (``z`` relative to ``f.z0``). ``r`` may be a float or a
    callable ``r(theta, z)`` for twisted shapes. ``sx`` / ``sy`` squash X/Y into an oval.
    """
    f.n += 1
    name = f"{f.it['id']}_{f.n:02d}"
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    loops = []
    for r, z in profile:
        loop = []
        for k in range(segments):
            th = 2.0 * math.pi * k / segments
            rr = r(th, z) if callable(r) else r
            loop.append(bm.verts.new((lx + rr * sx * math.cos(th), ly + rr * sy * math.sin(th), z)))
        loops.append(loop)
    for i in range(len(loops) - 1):
        a, b = loops[i], loops[i + 1]
        mi = (i // stripe) % 2 if (material2 is not None and stripe) else 0
        for k in range(segments):
            k2 = (k + 1) % segments
            fc = bm.faces.new((a[k], a[k2], b[k2], b[k]))
            fc.smooth = True
            if material2 is not None:
                fc.material_index = mi
    if cap_bottom and loops:
        fc = bm.faces.new(list(reversed(loops[0])))
        fc.smooth = True
    if cap_top and loops:
        fc = bm.faces.new(loops[-1])
        fc.smooth = True
    if weld:
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    for poly in me.polygons:
        poly.use_smooth = True
    ob = f._place(name, me, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, mat)
    if material2 is not None:
        me.materials.append(material2)
    ob.location.z = f.z0
    ob.scale = (1.0, 1.0, 1.0)
    return ob


# --------------------------------------------------------------------------- Blender scene & geometry primitives
def collection(name: str, parent: bpy.types.Collection | None = None) -> bpy.types.Collection:
    c = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(c)
    return c


def signed_area(pts: list[tuple[float, float]]) -> float:
    return 0.5 * sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1], strict=True))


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


def bbox2d(ob) -> tuple[float, float, float, float]:
    pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    return min(p.x for p in pts), min(p.y for p in pts), max(p.x for p in pts), max(p.y for p in pts)


def overlaps(a, b, eps=1e-4) -> bool:
    return a[0] < b[2] - eps and b[0] < a[2] - eps and a[1] < b[3] - eps and b[1] < a[3] - eps


def _bvh(ob):
    from mathutils.bvhtree import BVHTree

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


def interior_point(ring: list[tuple[float, float]], obstacles=()) -> tuple[float, float]:
    """Point well inside a (possibly concave) polygon: grid search for max distance to the edges.

    ``obstacles`` (rings in m, e.g. furniture footprints) count as extra edges, and points inside them are skipped,
    so a label lands in free floor space where possible.
    """

    def inside_ring(r, x, y):
        c = False
        for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1], strict=True):
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                c = not c
        return c

    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    bb = (min(xs), min(ys), max(xs), max(ys))
    obstacles = [o for o in obstacles if overlaps(bb, (min(p[0] for p in o), min(p[1] for p in o),
                                                       max(p[0] for p in o), max(p[1] for p in o)))]  # fmt: skip
    edges = [e for r in [ring, *obstacles] for e in zip(r, r[1:] + r[:1], strict=True)]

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
    n_coarse = 14
    dx_c, dy_c = (maxx - minx) / n_coarse, (maxy - miny) / n_coarse
    for i in range(n_coarse + 1):
        x = minx + dx_c * i
        for j in range(n_coarse + 1):
            y = miny + dy_c * j
            if inside_ring(ring, x, y) and not any(inside_ring(o, x, y) for o in obstacles):
                d = edge_dist(x, y)
                if d > best_d:
                    best, best_d = (x, y), d
    if best_d >= 0.0:
        bx, by = best
        for i in range(-2, 3):
            x = bx + dx_c * i * 0.25
            for j in range(-2, 3):
                y = by + dy_c * j * 0.25
                if inside_ring(ring, x, y) and not any(inside_ring(o, x, y) for o in obstacles):
                    d = edge_dist(x, y)
                    if d > best_d:
                        best, best_d = (x, y), d
    return best


def poly_edges_with_inward(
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


def footprint_bounds(geo: dict) -> tuple[float, float, float, float]:
    """Axis-aligned (minx, miny, maxx, maxy) of walls + footprint in metres."""
    from tirol.cameras import footprint_bounds_mm

    minx, miny, maxx, maxy = footprint_bounds_mm(geo)
    return minx * MM, miny * MM, maxx * MM, maxy * MM


HALL_STAIR_ROOMS = ("R_hall", "R_stair", "R_meterkast", "R_toilet")


def _seg_dist(p, a, b) -> float:
    ax, ay, bx, by = *a, *b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def paint_faces(ob: bpy.types.Object, paint: list[dict], mat_for) -> int:
    """Accent paint (geometry.json walls[].paint, variant ``walls_paint``): give the prism's vertical faces that lie
    on a painted face line the accent material. ``mat_for(hex)`` -> material. Returns the number of faces painted."""
    import itertools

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


def hall_stair_partitions(geo: dict, reach_mm: float = 250.0) -> set[str]:
    """Ids of the interior partitions (and soil-stack shaft) that bound the hall, stair, meter cupboard or WC:
    they stay full height in the bird's-eye cut-away. Exterior / load-bearing walls are cut as usual."""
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
