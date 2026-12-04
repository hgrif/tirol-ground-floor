"""Generate realistic scale figures (people) with MakeHuman / MPFB 2 and export them as .glb.

Runs inside Blender with the MPFB extension + the MakeHuman CC0 system-asset pack installed in the project-local
Blender profile `.tools/blender_user/` (git-ignored). Use the wrapper, which downloads/installs both if needed:

    uv run python scripts/make_people.py

Outputs `assets/people/<name>.glb` (CC0: MakeHuman base mesh, skins, clothes and hair are all CC0). Each figure stands
in a relaxed pose (arms down), feet at z = 0, facing -y, at the height given below; `furniture.py` scales it to the
variant item's exact height.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets/people"

ADULT = {"muscle": 0.5, "weight": 0.5, "proportions": 0.5, "height": 0.5, "cupsize": 0.5, "firmness": 0.5}

PEOPLE = {
    "man": {
        "height_m": 1.80,
        "phenotype": {**ADULT, "gender": 1.0, "age": 0.55, "race": {"caucasian": 0.9, "african": 0.05, "asian": 0.05}},
        "skin": "young_caucasian_male.mhmat",
        "hair": "short02.mhclo",
        "eyebrows": "eyebrow001.mhclo",
        "clothes": ["male_casualsuit03.mhclo", "shoes02.mhclo"],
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
    },
}

# Relaxed standing pose on the MPFB "default" rig: upper arms from the A-pose straight down along the body.
# Euler XYZ in degrees, found by measuring the wrist position (wrist ends right under the shoulder, beside the hip).
ARMS_DOWN = {
    "upperarm01.L": (-30.0, 0.0, -40.0),
    "upperarm01.R": (-30.0, 0.0, 40.0),
}


def mpfb():
    import importlib

    pkg = next(m for m in sys.modules if m.endswith(".mpfb") or m == "mpfb")
    return (
        importlib.import_module(f"{pkg}.services.humanservice").HumanService,
        importlib.import_module(f"{pkg}.services.objectservice").ObjectService,
    )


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
        for bone, rot in ARMS_DOWN.items():
            pb = rig.pose.bones.get(bone)
            if pb is not None:
                pb.rotation_mode = "XYZ"
                pb.rotation_euler = tuple(math.radians(a) for a in rot)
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
    print(
        f"[people] {out.relative_to(ROOT)}: {w:.2f} x {d:.2f} x {spec['height_m']:.2f} m, {out.stat().st_size / 1e6:.1f} MB"
    )
    return out


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    names = argv or list(PEOPLE)
    for n in names:
        build(n, PEOPLE[n])


if __name__ == "__main__":
    main()
