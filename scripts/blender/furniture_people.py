"""Scale figures (people) for Blender builds: MakeHuman CC0 GLB loader + procedural fallback."""

from __future__ import annotations

import zlib

import bpy
from _common import ROOT

_PERSON_MATS: dict[str, bpy.types.Material] = {}

# MakeHuman (CC0) figures from scripts/blender/make_people.py; adults alternate man/woman by a stable hash of the id
PEOPLE_GLB = {
    "person_standing": ["assets/people/man.glb", "assets/people/woman.glb"],
    "person_child": ["assets/people/child.glb"],
}


def _person_mat(key: str, rgb) -> bpy.types.Material:
    """Matte, untextured 'architectural model' material, so figures read as scale, not as decoration."""
    if key not in _PERSON_MATS:
        m = bpy.data.materials.new(f"person_{key}")
        m.use_nodes = True
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
            bsdf.inputs["Roughness"].default_value = 0.85
        m.diffuse_color = (*rgb, 1.0)
        _PERSON_MATS[key] = m
    return _PERSON_MATS[key]


def _person_glb(it: dict, coll: bpy.types.Collection) -> bool:
    import furniture as fu

    choices = [ROOT / c for c in PEOPLE_GLB.get(it.get("type", ""), [])]
    choices = [c for c in choices if c.exists()]
    if not choices:
        return False
    path = choices[zlib.crc32(it["id"].encode()) % len(choices)]
    f = fu.StyledItemFrame(it, coll)
    fu.place_glb(
        {"_path": str(path), "fit_mode": "fit_height", "front_axis": "-y"},
        coll,
        f"{it['id']}_person",
        (f.cx, f.cy),
        f.z0,
        f.a,
        (f.w, f.d, f.h),
        {"item_id": it["id"], "item_type": it.get("type", ""), "category": it.get("category", "")},
    )
    return True


def build_person(it: dict, coll: bpy.types.Collection) -> None:
    """Realistic MakeHuman figure (assets/people/*.glb) scaled to the item's exact height, facing local -y;
    falls back to the stylised procedural figure when the assets are missing."""
    if _person_glb(it, coll):
        return
    _build_person_procedural(it, coll)


def _build_person_procedural(it: dict, coll: bpy.types.Collection) -> None:
    """Stylised standing figure inside the item's exact w x d x h box, facing the item's front (local -y)."""
    import furniture as fu

    f = fu.StyledItemFrame(it, coll)
    w, d, H = f.w, f.d, f.h
    child = it.get("type") == "person_child"
    body = _person_mat("child" if child else "adult", (0.74, 0.62, 0.50) if child else (0.50, 0.55, 0.60))
    skin = _person_mat("head", (0.86, 0.83, 0.78))
    head_h = (0.17 if child else 0.13) * H
    leg_h = (0.45 if child else 0.47) * H
    neck_h = 0.03 * H
    torso_top = H - head_h - neck_h
    torso_h = torso_top - leg_h
    leg_w = 0.24 * w
    for sx in (-1, 1):
        f.cyl(sx * 0.13 * w, 0.0, 0.0, leg_w, 0.55 * d, leg_h + 0.02, body, segments=16)
    f.cyl(0, 0, leg_h - 0.04 * H, 0.62 * w, 0.70 * d, 0.06 * H, body, segments=20)
    f.cyl(0, 0, leg_h, 0.68 * w, 0.78 * d, torso_h - 0.04 * H, body, segments=24)
    f.sphere(0, 0, torso_top - 0.08 * H, 0.80 * w, 0.80 * d, 0.10 * H, body)
    arm_w = 0.17 * w
    for sx in (-1, 1):
        f.cyl(sx * (w / 2 - arm_w / 2), 0.0, torso_top - 0.36 * H, arm_w, 0.45 * d, 0.34 * H, body, segments=12)
    f.cyl(0, 0, torso_top - 0.01, 0.20 * w, 0.30 * d, neck_h + 0.02, skin, segments=12)
    f.sphere(0, -0.03 * d, H - head_h, min(0.40 * w, 0.70 * head_h), min(0.80 * d, 0.85 * head_h), head_h, skin)
