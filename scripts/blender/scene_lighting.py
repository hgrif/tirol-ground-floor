"""World sky/HDRI, sun azimuth, interior fill & practical lights, camera builders, and render engine setup."""

from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy
import furniture as styled_furniture
import garden_photo
from _common import MM, ROOT, box, clean_ring, material, prism
from mathutils import Euler, Vector

from tirol.cameras import (
    BASE_BIRDSEYE_CAM,
    BASE_EYE_CAMERAS,
    BIRDSEYE_CAM,
    DEFAULT_BIRDSEYE_RES,
    DEFAULT_EYE_LEVEL,
    DEFAULT_NAMED_CAMERAS,
    DEFAULT_NAMED_EYE_Z,
    DEFAULT_NAMED_LENS,
    DEFAULT_NAMED_TARGET_Z,
    DEFAULT_RES,
    EYE_CAMERAS,
    ORBIT_NAMES,
    SENSOR_WIDTH_MM,
    birdseye_camera,
    variant_eye_camera,
)

__all__ = [
    "BASE_BIRDSEYE_CAM",
    "BASE_EYE_CAMERAS",
    "BIRDSEYE_CAM",
    "DEFAULT_BIRDSEYE_RES",
    "DEFAULT_EYE_LEVEL",
    "DEFAULT_NAMED_CAMERAS",
    "DEFAULT_RES",
    "EYE_CAMERAS",
    "ORBIT_NAMES",
    "SENSOR_WIDTH_MM",
    "_add_photo_backdrop",
    "_build_exterior_context",
    "_build_neighbour_context",
    "_configure_cycles_device",
    "_resolve_repo_path",
    "_setup_styled_lighting",
    "add_camera",
    "add_default_named_cameras",
    "base_cameras",
    "configure_engine",
    "look_at",
    "orbit_cameras",
    "setup_scene",
    "variant_eye_camera",
]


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
        lp = nt.nodes.new("ShaderNodeLightPath")
        see = nt.nodes.new("ShaderNodeMath")
        see.operation = "MAXIMUM"
        nt.links.new(lp.outputs["Is Camera Ray"], see.inputs[0])
        nt.links.new(lp.outputs["Is Glossy Ray"], see.inputs[1])
        hdri_bg = nt.nodes.new("ShaderNodeBackground")
        nt.links.new(env.outputs["Color"], hdri_bg.inputs["Color"])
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

    # Warm accent point lights inside every pendant_light, floor_lamp & wall_light (not in an item a lighting-plan
    # pendant replaces: that item is not built, see build_model.py `replaced`)
    replaced = {f["replaces_item"] for f in geo.get("lighting") or [] if f.get("replaces_item")}
    for idx, it in enumerate(geo.get("items", [])):
        if it.get("type") in ("pendant_light", "floor_lamp", "wall_light") and it.get("id") not in replaced:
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


def _setup_neutral_lighting(cols) -> None:
    """Neutral diagnostic daylight world + sun + soft point fill lights."""
    s = bpy.context.scene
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
    for i, (lx, ly) in enumerate([(2.6, 2.5), (2.6, 6.5), (1.5, 11.0), (-1.2, 5.0), (4.55, 1.45), (3.35, 0.47)]):
        pl = bpy.data.lights.new(f"Fill{i}", "POINT")
        pl.energy = 60
        pl.shadow_soft_size = 1.0
        o = bpy.data.objects.new(f"Fill{i}", pl)
        o.location = (lx, ly, 2.1)
        cols["Lights"].objects.link(o)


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


def base_cameras(cols, cx, cy, w, d, miny) -> dict:
    bounds_mm = ((cx - w / 2) / MM, miny / MM, (cx + w / 2) / MM, (miny + d) / MM)
    be = birdseye_camera(bounds_mm, is_variant=False)
    l2g = BASE_EYE_CAMERAS["living_to_garden"]
    return {
        "top_ortho": add_camera(
            "Cam_top_ortho",
            cols["Cameras"],
            (cx, cy, 30.0),
            ortho_scale=max(w, d) * 1.06,
            rotation=Euler((0, 0, 0)),
        ),
        "living_to_garden": add_camera(
            "Cam_living_to_garden",
            cols["Cameras"],
            tuple(c * MM for c in l2g["location"]),
            target=tuple(c * MM for c in l2g["target"]),
            lens=l2g["lens"],
        ),
        "birdseye_cutaway": add_camera(
            "Cam_birdseye_cutaway",
            cols["Cameras"],
            tuple(c * MM for c in be["location"]),
            target=tuple(c * MM for c in be["target"]),
            lens=be["lens"],
        ),
    }


def orbit_cameras(cols, bounds, n: int) -> dict:
    """n cut-away bird's-eye cameras evenly around the footprint centre, starting at the front-left corner."""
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


def _configure_cycles_device(s, device_pref: str = "gpu") -> str:
    """Select GPU (Metal / OptiX / CUDA / HIP / oneAPI) when requested and available, else use CPU."""
    if device_pref in ("auto", "gpu"):
        addon = bpy.context.preferences.addons.get("cycles")
        prefs = addon.preferences if addon is not None else None
        if prefs is not None:
            try:
                avail_types = {t[0] for t in prefs.get_device_types(bpy.context)}
            except Exception:  # noqa: BLE001
                avail_types = {e.identifier for e in prefs.bl_rna.properties["compute_device_type"].enum_items}
            # Metal is tried on gpu (the default) only: headless Blender 5.3.0 Cycles Metal once stalled during kernel init,
            # but ran 32 eye-level renders cleanly on 2026-12-19 (M2 Max, ~4-7 s each); --device auto skips it, cpu forces CPU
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


def configure_engine(s, engine: str, samples: int, device: str = "gpu", threads: int = 0) -> None:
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
    device: str = "gpu",
    threads: int = 0,
) -> dict:
    s = bpy.context.scene
    minx, miny, maxx, maxy = bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    w, d = maxx - minx, maxy - miny

    if style is not None:
        _setup_styled_lighting(cols, geo or {}, style, lighting_override)
    else:
        _setup_neutral_lighting(cols)

    if variant is not None:  # variant: top view, bird's-eye with furniture, eye-level camera(s)
        eye = variant_eye_camera(variant)
        be = birdseye_camera((minx / MM, miny / MM, maxx / MM, maxy / MM), is_variant=True)
        cams = {
            "top_ortho": add_camera(
                "Cam_top_ortho",
                cols["Cameras"],
                (cx, cy, 30.0),
                ortho_scale=max(w, d) * 1.06,
                rotation=Euler((0, 0, 0)),
            ),
            "birdseye": add_camera(
                "Cam_birdseye",
                cols["Cameras"],
                tuple(c * MM for c in be["location"]),
                target=tuple(c * MM for c in be["target"]),
                lens=be["lens"],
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
                loc3 = (*loc, DEFAULT_NAMED_EYE_Z)[:3]
                tgt3 = (*tgt, DEFAULT_NAMED_TARGET_Z)[:3]
                cam_ob = add_camera(
                    f"Cam_eye_{cname}",
                    cols["Cameras"],
                    tuple(c * MM for c in loc3),
                    target=tuple(c * MM for c in tgt3),
                    lens=float(cspec.get("lens", DEFAULT_NAMED_LENS)),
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


# --------------------------------------------------------------------------- exterior & neighbour context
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
    for loop, uv in zip(face.loops, uvs, strict=True):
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
        mat.cycles.emission_sampling = "NONE"

    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    me.materials.append(mat)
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
    """Neighbours' structures from geometry['neighbours'] (context only, outside 104's footprint)."""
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
        ov, rt = 0.12, 0.14
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        roof_poly = [[x0 - ov, y0], [x1 + ov, y0], [x1 + ov, y1 + ov], [x0 - ov, y1 + ov]]
        prism(f"{n['id']}_roof", [[x / MM, y / MM] for x, y in roof_poly], top, top + rt, coll, roof)
        door = n.get("door") or {}
        if door.get("x_range"):
            a, b = door["x_range"]
            box(f"{n['id']}_door", ((a + b) / 2 * MM, y1 + 0.015, 1.0), ((b - a) * MM, 0.03, 2.0), 0.0, coll, door_mat)
