"""Blender --background: one studio picture per decor piece for the furniture catalog (not a plan render).

    blender -b --factory-startup --python scripts/blender/render_catalog_decor.py -- <jobs.json>

Run it through `uv run python scripts/build_furniture_catalog.py`, which writes the jobs (one per catalog card that has
no artwork jpg): {"out": <jpg>, "stage": <name>, "glow": null | [exposure, studio light], "parts": [<geometry.json-style prop or item>, …]}.
The pieces are built by the same builders as the plan renders (decor_props.BUILDERS, furniture.py), on the studio floor
of render_catalog.py. `stage` adds what the piece needs: a wall behind it, a bench under a throw, a shelf under a
trailing plant. Lights and camera scale with the piece, so a candle and a 3 m library are lit alike. `glow` is for lit lamps: the exposure, and the studio light as a share of the normal level.
"""

import json
import math
import random
import sys
from pathlib import Path

import bpy
import mathutils

sys.path.insert(0, str(Path(__file__).resolve().parent))
import decor_props
import furniture as fu
import materials

ROOT = Path(__file__).resolve().parents[2]
RES_X, RES_Y, SAMPLES = 640, 480, 56
EXPOSURE = -1.6  # as render_catalog.py
LENS, SENSOR, FILL = 50.0, 36.0, 0.86  # FILL: share of the frame the piece may take
VIEW = {  # stage -> (azimuth, elevation) of the camera in degrees; azimuth 0 = from the front, negative = from the left
    "floor": (-35, 18), "table": (-30, 16), "rug": (-32, 40), "wall": (-26, 5), "wall_floor": (-30, 9),
    "bench": (-38, 22), "seat": (-35, 24), "shelf": (-28, 4), "hang": (-20, 2), "window": (-18, 4),
}  # fmt: skip
WALLED = {"wall", "wall_floor", "shelf", "hang", "window"}
PANE = 1.1  # m: window between the two stacks of a curtain picture


def dim(glow: list | None) -> float:
    """Studio light of a lit-lamp picture: its share of the normal level, at that picture's exposure."""
    return glow[1] * 2 ** (EXPOSURE - glow[0]) if glow else 1.0


def material(name: str, rgb, rough: float = 0.8):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    return m


def plane(name: str, loc, rot, mat) -> None:
    bpy.ops.mesh.primitive_plane_add(size=60, location=loc, rotation=rot)
    bpy.context.object.name = name
    bpy.context.object.data.materials.append(mat)


def block(x, y, z0, w, d, h, mat, soft: float = 0.006) -> None:
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z0 + h / 2), scale=(w, d, h))
    ob = bpy.context.object
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bev = ob.modifiers.new("bevel", "BEVEL")
    bev.width, bev.segments = soft, 8 if soft > 0.02 else 3
    ob.data.materials.append(mat)


def reset(glow: list | None) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    fu._GLB_CACHE.clear()  # its meshes went with the old scene
    fu._PERSON_MATS.clear()
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.view_settings.view_transform = "Standard"  # as render_catalog.py: true to the hex colours
    sc.view_settings.exposure = glow[0] if glow else EXPOSURE
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 90
    sc.render.resolution_x, sc.render.resolution_y = RES_X, RES_Y
    w = bpy.data.worlds.new("studio")
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.82, 0.80, 0.77, 1)
    bg.inputs["Strength"].default_value = 0.55 * dim(glow)
    sc.world = w


def build(part: dict, style: dict, mats: dict | None = None) -> dict | None:
    coll = bpy.context.scene.collection
    if part.get("kind"):
        decor_props.BUILDERS[part["kind"]](fu.StyledItemFrame(part, coll), part, random.Random(part["id"]))
        return mats
    f, t = fu.StyledItemFrame(part, coll), part["type"]
    if t == "floor_lamp":
        fu.build_floor_lamp(f, fu.lamp_lacquer_material(part.get("color")), materials.warm_emission("bulb", 10.0))
        point(part["id"], (0, 0, fu.floor_lamp_light_z_mm(part["h"]) / 1000), 9.0, 0.03)
    elif t == "wall_light":
        fu.build_wall_light(f, fu.opal_glass_material())
        point(part["id"], (0, 0, f.z0 + f.h / 2), 0.5, 0.05)
    else:
        if mats is None:
            mats = materials.build_style_palette(style)
        fu.build_styled_item(part, coll, mats, style)
    return mats


def point(name: str, loc, watt: float, size: float) -> None:
    li = bpy.data.lights.new(f"{name}_light", "POINT")
    li.energy, li.color, li.shadow_soft_size = watt, (1.0, 0.78, 0.52), size
    ob = bpy.data.objects.new(f"{name}_light", li)
    ob.location = loc
    bpy.context.scene.collection.objects.link(ob)


def bbox(objects):
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ mathutils.Vector(c) for o in objects if o.type == "MESH" for c in o.bound_box]
    return (mathutils.Vector([min(p[i] for p in pts) for i in range(3)]),
            mathutils.Vector([max(p[i] for p in pts) for i in range(3)]))  # fmt: skip


def studio(stage: str, part: dict, lo, hi) -> None:
    """Floor, wall and supports around the piece (its box: part w x d x h at part z0, wall side = +y)."""
    w, d, h, z0 = (part[k] / 1000 for k in ("w", "d", "h", "z0"))
    plane("studio_floor", (0, 0, 0), (0, 0, 0), material("floor", (0.74, 0.72, 0.69)))
    if stage in WALLED:
        back = max(hi.y, d / 2) + 0.001
        plane("studio_wall", (0, back, 0), (math.pi / 2, 0, 0), material("wall", (0.76, 0.73, 0.68), 0.9))
    oak = material("support", (0.50, 0.36, 0.22), 0.55)
    if stage == "bench":  # throw: hangs over the front edge of a seat whose top is the item's z0
        block(0, 0, 0, w + 0.25, d, z0, material("seat", (0.46, 0.42, 0.37), 0.95), soft=0.045)
    elif stage == "window":  # a plain window between the two stacks
        sill, head = max(0.85, z0 + 0.05), z0 + h - 0.12
        white, pane = material("window_frame", (0.80, 0.78, 0.74), 0.4), material("pane", (0.55, 0.66, 0.74), 0.1)
        block(0, back, sill - 0.05, PANE + 0.1, 0.04, head - sill + 0.1, white)
        for sx in (-1, 1):
            block(sx * PANE / 4, back - 0.02, sill, PANE / 2 - 0.05, 0.006, head - sill, pane)
        block(0, back - 0.05, sill - 0.075, PANE + 0.16, 0.12, 0.025, white)
    elif stage == "seat":
        block(0, 0, 0, w + 0.02, d + 0.02, z0, oak)
    elif stage == "shelf":  # the pot's underside (decor_props.trailing_plant)
        shelf = z0 + h - 0.06 - min(0.15, h * 0.5)
        block(0, d / 4 - 0.02, shelf - 0.026, w + 0.25, d / 2 + 0.04, 0.026, oak)


def lights(c, s: float, walled: bool, glow: list | None) -> None:
    k = dim(glow) * (0.8 if walled else 1.0)
    spots = [((-3.2, -3.6, 3.4), 900, 2.5), ((3.5, -2.5, 1.8), 300, 3.0)]
    if not walled:
        spots.append(((0.5, 3.5, 2.6), 350, 2.0))
    for n, (loc, energy, size) in enumerate(spots):
        ld = bpy.data.lights.new(f"studio_{n}", "AREA")
        ld.energy, ld.size = energy * s * s * k, size * s
        ob = bpy.data.objects.new(f"studio_{n}", ld)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = mathutils.Vector(c) + mathutils.Vector(loc) * s
        ob.location.z = max(ob.location.z, 0.5 * s)
        ob.rotation_euler = (mathutils.Vector(c) - ob.location).to_track_quat("-Z", "Y").to_euler()


def camera(lo, hi, az: float, el: float) -> None:
    """Looks at the box from (az, el); distance and aim so that its eight corners fill FILL of the frame."""
    a, e = math.radians(az), math.radians(el)
    back = mathutils.Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    rot = back.to_track_quat("Z", "Y")
    right, up = rot @ mathutils.Vector((1, 0, 0)), rot @ mathutils.Vector((0, 1, 0))
    tx = SENSOR / 2 / LENS
    ty = tx * RES_Y / RES_X
    pts = [mathutils.Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
    aim, dist = (lo + hi) / 2, (hi - lo).length * 2
    for _ in range(30):
        pos = aim + back * dist
        u = [(p - pos).dot(right) / ((pos - p).dot(back) * tx) for p in pts]
        v = [(p - pos).dot(up) / ((pos - p).dot(back) * ty) for p in pts]
        aim = aim + right * (max(u) + min(u)) / 2 * tx * dist + up * (max(v) + min(v)) / 2 * ty * dist
        dist *= max(max(u) - min(u), max(v) - min(v)) / 2 / FILL
    cd = bpy.data.cameras.new("cam")
    cd.lens, cd.sensor_width = LENS, SENSOR
    cd.clip_start = 0.01
    ob = bpy.data.objects.new("cam", cd)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = aim + back * dist
    ob.rotation_euler = rot.to_euler()
    bpy.context.scene.camera = ob


def run(job: dict, style: dict) -> None:
    reset(job["glow"])
    if job["stage"] == "window":  # a pair: the same stack left and right of the window
        one = job["parts"][0]
        at = one["w"] / 2 + PANE * 500
        job["parts"] = [{**one, "id": f"{one['id']}_{n}", "center": [sx * at, 0]} for n, sx in ((1, -1), (2, 1))]
    mats: dict | None = None
    for part in job["parts"]:
        mats = build(part, style, mats)
    lo, hi = bbox(list(bpy.context.scene.objects))
    stage, rep = job["stage"], job["parts"][0]
    if stage == "hang":  # frame the piece, not its cord
        hi.z = min(hi.z, (rep["z0"] + rep["h"]) / 1000)
    studio(stage, rep, lo, hi)
    lights((lo + hi) / 2, max(0.12, (hi - lo).length / 1.5), stage in WALLED, job["glow"])
    camera(lo, hi, *VIEW[stage])
    bpy.context.scene.render.filepath = job["out"]
    bpy.ops.render.render(write_still=True)
    size = " x ".join(f"{v:.2f}" for v in hi - lo)
    print(f"decor picture {Path(job['out']).name}: {stage}, {size} m")


if __name__ == "__main__":
    spec = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
    style_profile = json.loads((ROOT / "model/styles/tirol_main.json").read_text())
    for j in spec:
        run(j, style_profile)
