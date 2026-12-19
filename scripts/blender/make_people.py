"""Generate realistic scale figures (people) with MakeHuman / MPFB 2 and export them as .glb.

Runs inside Blender with the MPFB extension + the MakeHuman CC0 system-asset pack installed in the project-local
Blender profile `.tools/blender_user/` (git-ignored). Use the wrapper, which downloads/installs both if needed:

    uv run python scripts/make_people.py

Outputs `assets/people/<name>.glb` (CC0: MakeHuman base mesh, skins, clothes and hair are all CC0). Each figure stands
in a relaxed, asymmetric pose (`POSES`: weight on one leg, arms hanging with soft elbows, palms towards the thighs,
head turned a little), feet at z = 0, facing -y, at the height given below; `furniture.py` scales it to the variant
item's exact height. `TIROL_PEOPLE_OUT=<dir>` writes the .glb files elsewhere (for trying a pose).
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get("TIROL_PEOPLE_OUT", ROOT / "assets/people"))

ADULT = {"muscle": 0.5, "weight": 0.5, "proportions": 0.5, "height": 0.5, "cupsize": 0.5, "firmness": 0.5}

PEOPLE = {
    "man": {
        "height_m": 1.80,
        "phenotype": {**ADULT, "gender": 1.0, "age": 0.55, "race": {"caucasian": 0.9, "african": 0.05, "asian": 0.05}},
        "skin": "young_caucasian_male.mhmat",
        "hair": "short02.mhclo",
        "eyebrows": "eyebrow001.mhclo",
        "clothes": ["male_casualsuit03.mhclo", "shoes02.mhclo"],
        "pose": "weight_right",
    },
    "woman": {
        "height_m": 1.70,
        "phenotype": {
            **ADULT,
            "gender": 0.0,
            "age": 0.5,
            "race": {"caucasian": 0.3, "african": 0.6, "asian": 0.1},
        },
        "skin": "young_african_female.mhmat",
        "hair": "bob02.mhclo",
        "eyebrows": "eyebrow010.mhclo",
        "clothes": ["female_casualsuit01.mhclo", "shoes06.mhclo"],
        "pose": "weight_left",
        "arm_spread": 0.07,  # wider hips: hands clear of them
    },
    "child": {
        "height_m": 1.20,
        "phenotype": {
            **ADULT,
            "gender": 0.8,
            "age": 0.12,
            "race": {"caucasian": 0.6, "african": 0.1, "asian": 0.3},
        },
        "skin": "young_caucasian_male.mhmat",
        "hair": "short04.mhclo",
        "eyebrows": "eyebrow001.mhclo",
        "clothes": ["male_casualsuit01.mhclo", "shoes01.mhclo"],
        "pose": "weight_right",
    },
}

# Relaxed standing pose on the MPFB "default" rig, written as directions in armature space (figure faces -y, its
# left side is +x, z up) so it does not depend on bone rolls: each bone is turned the shortest way until it points
# along its direction, parents first. The legs use IK to keep both feet on the floor while the pelvis shifts over the
# standing leg (contrapposto): the other knee bends a little and its hip drops. Values were tuned by eye on renders.
POSES = {
    # Weight on the right leg, left knee relaxed, arms hanging with soft elbows, head turned a little.
    "weight_right": {
        "hip_shift": (-0.035, 0.0, -0.005),  # pelvis over the standing foot, a little lower (knees unlocked)
        "hip_tilt": -4.0,  # degrees about +y: positive lifts the right hip
        "chest_tilt": 3.0,  # counter-tilt of the shoulders
        "feet": {  # ankle (x, y) on the floor; the foot's yaw outwards in degrees
            "L": ((0.115, -0.045), 14.0),
            "R": ((-0.085, 0.0), 8.0),
        },
        "clavicle_drop": 6.0,
        "arms": {  # upper arm and forearm directions
            "L": ((0.17, -0.06, -1.0), (0.10, -0.42, -1.0)),
            "R": ((-0.12, 0.02, -1.0), (-0.07, -0.30, -1.0)),
        },
        "hand_curl": 14.0,  # degrees per finger joint
        "pronation": 20.0,  # degrees the backs of the hands turn forwards from palms-to-thighs
        "head": (6.0, 3.0, -4.0),  # yaw (+ = to its left), nod (+ = down), roll
    },
    # Mirror image for variety (the woman stands on her left leg).
    "weight_left": None,
}


def _mirror(pose: dict) -> dict:
    mx = lambda v: (-v[0], *v[1:])  # noqa: E731
    return {
        **pose,
        "hip_shift": mx(pose["hip_shift"]),
        "hip_tilt": -pose["hip_tilt"],
        "chest_tilt": -pose["chest_tilt"],
        "feet": {
            "L": (mx(pose["feet"]["R"][0]), pose["feet"]["R"][1]),
            "R": (mx(pose["feet"]["L"][0]), pose["feet"]["L"][1]),
        },
        "arms": {
            "L": tuple(mx(v) for v in pose["arms"]["R"]),
            "R": tuple(mx(v) for v in pose["arms"]["L"]),
        },
        "head": (-pose["head"][0], pose["head"][1], -pose["head"][2]),
    }


POSES["weight_left"] = _mirror(POSES["weight_right"])


def mpfb():
    import importlib

    pkg = next(m for m in sys.modules if m.endswith(".mpfb") or m == "mpfb")
    return (
        importlib.import_module(f"{pkg}.services.humanservice").HumanService,
        importlib.import_module(f"{pkg}.services.objectservice").ObjectService,
    )


def _turn(rig, name: str, q: Quaternion) -> None:
    """Turn a pose bone (and its children) by armature-space rotation q about its head."""
    pb = rig.pose.bones[name]
    m = pb.matrix.copy()
    h = m.to_translation()
    pb.matrix = Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h) @ m
    bpy.context.view_layer.update()


def _aim(rig, name: str, d) -> None:
    """Turn a bone the shortest way until it points along armature-space direction d."""
    pb = rig.pose.bones[name]
    cur = (pb.tail - pb.head).normalized()
    _turn(rig, name, cur.rotation_difference(Vector(d).normalized()))


def _axis(name: str, axis: str, deg: float) -> Quaternion:
    return Quaternion(Vector({"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}[axis]), math.radians(deg))


def _twist_to(rig, name: str, axis: Vector, cur: Vector, want: Vector) -> None:
    """Turn a bone about `axis` so the direction `cur` (perpendicular part) lines up with `want`."""
    a = axis.normalized()
    c = (cur - a * cur.dot(a)).normalized()
    w = (want - a * want.dot(a)).normalized()
    ang = math.atan2(a.dot(c.cross(w)), c.dot(w))
    _turn(rig, name, Quaternion(a, ang))


def pose_rig(rig, pose: dict, arm_spread: float = 0.0) -> None:
    """Apply a POSES entry (see there) to the MPFB default rig."""
    bones = rig.pose.bones
    # Relaxed hands first (local bend of the finger joints; the thumb stays)
    for side in ("L", "R"):
        for f in range(2, 6):
            for j in range(1, 4):
                pb = bones.get(f"finger{f}-{j}.{side}")
                if pb is not None:
                    pb.rotation_mode = "XYZ"
                    pb.rotation_euler.x += math.radians(pose["hand_curl"] * (0.6 if j == 1 else 1.0))
    bpy.context.view_layer.update()
    rest_foot = {s: (bones[f"foot.{s}"].tail - bones[f"foot.{s}"].head).copy() for s in ("L", "R")}
    ankle_z = {s: bones[f"lowerleg02.{s}"].tail.z for s in ("L", "R")}

    # Pelvis over the standing leg, hips and shoulders tilted against each other
    root = bones["root"]
    root.matrix = Matrix.Translation(Vector(pose["hip_shift"])) @ root.matrix
    bpy.context.view_layer.update()
    _turn(rig, "root", _axis("root", "y", pose["hip_tilt"]))
    _turn(rig, "spine03", _axis("spine03", "y", -0.5 * (pose["hip_tilt"] + pose["chest_tilt"])))
    _turn(rig, "spine01", _axis("spine01", "y", -0.5 * (pose["hip_tilt"] + pose["chest_tilt"])))

    # Shoulders down, arms hanging with soft elbows
    for s, sign in (("L", 1), ("R", -1)):
        _turn(rig, f"clavicle.{s}", _axis("", "y", sign * pose["clavicle_drop"]))
        up, fore = pose["arms"][s]
        up = (up[0] + sign * arm_spread, *up[1:])
        fore = (fore[0] + sign * arm_spread, *fore[1:])
        for b in ("upperarm01", "upperarm02"):
            _aim(rig, f"{b}.{s}", up)
        for b in ("lowerarm01", "lowerarm02"):
            _aim(rig, f"{b}.{s}", fore)
        # Hand: palm towards the thigh (index finger in front, little finger behind), turned a little forwards,
        # in line with the forearm and bent a touch towards the body (no claw-like bent-back wrist)
        fd = Vector(fore).normalized()
        index, pinky = bones[f"metacarpal1.{s}"].tail, bones[f"metacarpal4.{s}"].tail
        want = _axis("", "z", -sign * pose["pronation"]) @ Vector((0, 1, 0))
        _twist_to(rig, f"lowerarm02.{s}", fd, pinky - index, want)
        wrist = bones[f"wrist.{s}"]
        hand = bones[f"metacarpal2.{s}"].tail - wrist.head
        _turn(
            rig, f"wrist.{s}", hand.normalized().rotation_difference((fd + Vector((-sign * 0.12, 0, 0))).normalized())
        )

    # Head: level it again after the tilts, then a small turn / nod / roll
    yaw, nod, roll = pose["head"]
    head = bones["head"]
    cur = (head.tail - head.head).normalized()
    _turn(rig, "head", cur.rotation_difference(Vector((0, 0, 1))))
    for axis, deg in (("y", roll), ("x", nod), ("z", yaw)):
        _turn(rig, "neck02", _axis("", axis, deg * 0.4))
        _turn(rig, "head", _axis("", axis, deg * 0.6))

    # Legs: analytic two-bone solve from the hip to the ankle target, knee bending forward (-y)
    for s, sign in (("L", 1), ("R", -1)):
        (ax, ay), yaw_out = pose["feet"][s]
        hip = bones[f"upperleg01.{s}"].head.copy()
        l1 = bones[f"upperleg01.{s}"].length + bones[f"upperleg02.{s}"].length
        l2 = bones[f"lowerleg01.{s}"].length + bones[f"lowerleg02.{s}"].length
        target = Vector((ax, ay, ankle_z[s]))
        hd = target - hip
        dist = min(hd.length, (l1 + l2) * 0.999)
        u = hd.normalized()
        a = (l1 * l1 - l2 * l2 + dist * dist) / (2 * dist)
        h = math.sqrt(max(l1 * l1 - a * a, 0.0))
        pole = Vector((0, -1, 0))
        pole = (pole - u * pole.dot(u)).normalized()
        knee = hip + u * a + pole * h
        ankle = hip + u * dist
        for b in ("upperleg01", "upperleg02"):
            _aim(rig, f"{b}.{s}", knee - hip)
        for b in ("lowerleg01", "lowerleg02"):
            _aim(rig, f"{b}.{s}", ankle - knee)
        f = rest_foot[s]
        horiz = math.hypot(f.x, f.y)
        t = math.radians(yaw_out)
        _aim(rig, f"foot.{s}", (sign * math.sin(t) * horiz, -math.cos(t) * horiz, f.z))


def clear() -> None:
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.armatures, bpy.data.materials, bpy.data.images):
        for d in list(coll):
            if d.users == 0:
                coll.remove(d)


def build(name: str, spec: dict) -> Path:
    HumanService, _ = mpfb()
    clear()
    info = HumanService._create_default_human_info_dict()
    info.update(
        {
            "name": name,
            "phenotype": spec["phenotype"],
            "skin_mhmat": spec["skin"],
            "skin_material_type": "GAMEENGINE",
            "eyes": "low-poly.mhclo",
            "eyebrows": spec["eyebrows"],
            "eyelashes": "eyelashes01.mhclo",
            "hair": spec["hair"],
            "clothes": spec["clothes"],
            "clothes_material_type": "GAMEENGINE",
            "eyes_material_type": "GAMEENGINE",
            "rig": "default",
        }
    )
    settings = HumanService.get_default_deserialization_settings()
    settings.update({"subdiv_levels": 0, "material_instances": "NEVER", "override_rig": "default"})
    basemesh = HumanService.deserialize_from_dict(info, settings)

    rig = basemesh.parent if basemesh.parent and basemesh.parent.type == "ARMATURE" else None
    if rig is None:
        rig = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    if rig is not None:
        bpy.context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode="POSE")
        pose_rig(rig, POSES[spec["pose"]], spec.get("arm_spread", 0.0))
        bpy.ops.object.mode_set(mode="OBJECT")

    # Bake pose + helper masks into plain meshes, drop the rig
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    dg = bpy.context.evaluated_depsgraph_get()
    baked = []
    for ob in meshes:
        if not ob.visible_get():
            continue
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=False, depsgraph=dg)
        nob = bpy.data.objects.new(ob.name + "_baked", me)
        nob.matrix_world = ob.matrix_world.copy()
        bpy.context.scene.collection.objects.link(nob)
        baked.append(nob)
    for ob in list(bpy.data.objects):
        if ob not in baked:
            bpy.data.objects.remove(ob, do_unlink=True)

    # Scale to the target height, feet on the ground, centred; MakeHuman already faces -y (= item front)
    for ob in baked:
        ob.data.transform(ob.matrix_world)
        ob.matrix_world = Matrix.Identity(4)
    zs = [v.co.z for ob in baked for v in ob.data.vertices]
    xs = [v.co.x for ob in baked for v in ob.data.vertices]
    ys = [v.co.y for ob in baked for v in ob.data.vertices]
    s = spec["height_m"] / (max(zs) - min(zs))
    t = Matrix.Scale(s, 4) @ Matrix.Translation((-(min(xs) + max(xs)) / 2, -(min(ys) + max(ys)) / 2, -min(zs)))
    for ob in baked:
        ob.data.transform(t)
        ob.name = f"{name}_{ob.name.split('.')[0]}"

    # Scale figures stay small in frame: 1024 px textures; JPEG unless the image has real transparency
    # (hair, eyebrows, eyelashes need their alpha, or they render as opaque blocks).
    import numpy as np

    for img in bpy.data.images:
        if img.size[0] == 0:
            continue
        if img.size[0] > 1024 or img.size[1] > 1024:
            f = 1024 / max(img.size)
            img.scale(max(1, int(img.size[0] * f)), max(1, int(img.size[1] * f)))
        has_alpha = False
        if img.channels == 4:
            px = np.empty(len(img.pixels), dtype=np.float32)
            img.pixels.foreach_get(px)
            has_alpha = bool(px[3::4].min() < 0.98)
        img.file_format = "PNG" if has_alpha else "JPEG"

    # Transparency: only hair, eyebrows and eyelashes are cut-outs (glTF alphaMode MASK via "alpha > 0.5");
    # everything else is opaque. Left as exported by MPFB, every material is alpha-BLEND and the back of the figure
    # shows through its front.
    cutout = tuple(Path(a).stem for a in (spec["hair"], spec["eyebrows"], "eyelashes01.mhclo"))
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        alpha_in = bsdf.inputs["Alpha"]
        src = alpha_in.links[0].from_socket if alpha_in.is_linked else None
        for lk in list(alpha_in.links):
            nt.links.remove(lk)
        if src is not None and any(c in mat.name for c in cutout):
            clip = nt.nodes.new("ShaderNodeMath")
            clip.operation = "GREATER_THAN"
            clip.inputs[1].default_value = 0.5
            nt.links.new(src, clip.inputs[0])
            nt.links.new(clip.outputs["Value"], alpha_in)
        else:
            alpha_in.default_value = 1.0
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "DITHERED"
        mat.use_backface_culling = False

    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{name}.glb"
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=str(out),
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_image_format="AUTO",
        export_jpeg_quality=85,
    )
    w = (max(xs) - min(xs)) * s
    d = (max(ys) - min(ys)) * s
    print(f"[people] {out}: {w:.2f} x {d:.2f} x {spec['height_m']:.2f} m, {out.stat().st_size / 1e6:.1f} MB")
    return out


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    names = argv or list(PEOPLE)
    for n in names:
        build(n, PEOPLE[n])


if __name__ == "__main__":
    main()
