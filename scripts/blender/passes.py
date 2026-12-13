"""Conditioning pass renderer (clay, depth, and Freestyle edges) for Layer-2 AI mood generation."""

from __future__ import annotations

import math
import time
from pathlib import Path

import bpy
import materials as styled_materials

from tirol.cameras import DEFAULT_RES


def render_conditioning_passes(
    passes_dir: Path,
    cams: dict,
    cols: dict,
    res: tuple[int, int] = DEFAULT_RES,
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
