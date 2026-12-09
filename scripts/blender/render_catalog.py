"""Blender --background: studio renders of our own furniture GLBs for the furniture catalog (not a plan render).

    blender -b --factory-startup --python scripts/blender/render_catalog.py -- <out dir> <px_per_m> <res> <glb> ...

Run it through `uv run python scripts/build_furniture_catalog.py`. Per GLB (assets/furniture/<key>.glb, item frame:
origin = footprint centre on the floor, front = glTF +z = Blender -y) it writes
  <key>_three_quarter.png  perspective, front-left, 20 deg down, framed on the item
  <key>_front.png          orthographic front view at one shared scale (<px_per_m>), floor at the bottom edge,
                           image width = item width, so the catalog can show every item at the same scale
"""

import math
import sys
from pathlib import Path

import bpy
import mathutils

args = sys.argv[sys.argv.index("--") + 1 :]
OUT, PX_PER_M, RES = Path(args[0]), float(args[1]), int(args[2])
GLBS = [(Path(a.split("@")[0]), float(a.split("@")[1]) if "@" in a else 0.0) for a in args[3:]]  # <glb>[@yaw deg]
SAMPLES = 64
EXPOSURE = float(__import__("os").environ.get("CATALOG_EXPOSURE", "-1.6"))  # Standard view transform: lights are bright


def reset() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.view_settings.view_transform = "Standard"  # true to the product hex colours (AgX washes them out)
    sc.render.film_transparent = False
    sc.view_settings.exposure = EXPOSURE
    sc.render.image_settings.file_format = "PNG"
    w = bpy.data.worlds.new("studio")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.82, 0.80, 0.77, 1)
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.55
    sc.world = w


def floor() -> None:
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
    m = bpy.data.materials.new("floor")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.74, 0.72, 0.69, 1)
    b.inputs["Roughness"].default_value = 0.8
    bpy.context.object.data.materials.append(m)


def light(name: str, loc, energy: float, size: float) -> None:
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy, ld.size = energy, size
    ob = bpy.data.objects.new(name, ld)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    d = mathutils.Vector((0, 0, 0.4)) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def bbox() -> tuple[mathutils.Vector, mathutils.Vector]:
    pts = [o.matrix_world @ mathutils.Vector(c) for o in bpy.context.scene.objects if o.type == "MESH" and o.name != "Plane"
           for c in o.bound_box]  # fmt: skip
    lo = mathutils.Vector([min(p[i] for p in pts) for i in range(3)])
    hi = mathutils.Vector([max(p[i] for p in pts) for i in range(3)])
    return lo, hi


def camera(loc, target, ortho: float | None = None, lens: float = 50) -> None:
    cd = bpy.data.cameras.new("cam")
    if ortho:
        cd.type, cd.ortho_scale = "ORTHO", ortho
    else:
        cd.lens = lens
    ob = bpy.data.objects.new("cam", cd)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (mathutils.Vector(target) - mathutils.Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = ob


def render(path: Path, rx: int, ry: int) -> None:
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = rx, ry
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    print(f"wrote {path}")


def scene_for(glb: Path, yaw: float = 0.0) -> tuple[mathutils.Vector, mathutils.Vector]:
    reset()
    bpy.ops.import_scene.gltf(filepath=str(glb))
    if yaw:  # turn the item about its footprint centre (Fat Joe is modelled with its seat facing -x)
        for o in [o for o in bpy.context.scene.objects if o.parent is None]:
            o.matrix_world = mathutils.Matrix.Rotation(math.radians(yaw), 4, "Z") @ o.matrix_world
        bpy.context.view_layer.update()
    floor()
    lo, hi = bbox()
    s = max(hi - lo)
    light("key", (-2.2 * s - 1, -2.6 * s - 1, 2.4 * s + 1.5), 900 * max(1.0, s), 2.5 * max(1.0, s))
    light("fill", (2.5 * s + 1, -1.5 * s - 1, 1.2 * s + 1), 300 * max(1.0, s), 3.0 * max(1.0, s))
    light("rim", (0.5 * s, 2.5 * s + 1, 2.0 * s + 1), 350 * max(1.0, s), 2.0 * max(1.0, s))
    return lo, hi


def three_quarter(key: str, lo, hi) -> None:
    c = (lo + hi) / 2
    size = (hi - lo).length
    az, el = math.radians(-35), math.radians(20)  # from the front (-y), turned towards the left (-x)
    dist = size * 1.25 / (2 * math.tan(math.radians(36) / 2)) + 0.3
    d = mathutils.Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    target = (c.x, c.y, (hi.z - lo.z) * 0.42)
    camera(mathutils.Vector(target) + d * dist, target, lens=50)
    render(OUT / f"{key}_three_quarter.png", RES, round(RES * 0.75))


def front(key: str, lo, hi) -> None:
    w, h = hi.x - lo.x, hi.z
    pad = 0.04  # m of floor / air around the item, the same for all
    rx, ry = round((w + 2 * pad) * PX_PER_M), round((h + 2 * pad) * PX_PER_M)
    ortho = max(rx, ry) / PX_PER_M
    cx, cz = (lo.x + hi.x) / 2, h / 2
    bpy.context.scene.render.film_transparent = True
    camera((cx, lo.y - 10, cz), (cx, lo.y, cz), ortho=ortho)
    render(OUT / f"{key}_front.png", rx, ry)


OUT.mkdir(parents=True, exist_ok=True)
for g, yaw in GLBS:
    key = g.stem
    lo, hi = scene_for(g, yaw)
    print(f"{key}: bbox {tuple(round(v, 3) for v in lo)} .. {tuple(round(v, 3) for v in hi)}")
    three_quarter(key, lo, hi)
    front(key, lo, hi)
