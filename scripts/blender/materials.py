"""Procedural PBR material library for Blender styled renders & conditioning passes (Blender 5.x, bpy/stdlib only).

All colours are converted from sRGB #RRGGBB hex to linear RGB so they render accurately under Blender's AgX transform.
"""

from __future__ import annotations

import math
from pathlib import Path

import bpy
import garden_photo

ROOT = Path(__file__).resolve().parents[2]


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.strip().lstrip("#")
    r, g, b = int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0
    return (srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b))


def _mix_rgba(nt, fac_sock, col_a, col_b):
    """Version-safe RGBA mix node for Blender 4.x / 5.x (`ShaderNodeMix` with data_type='RGBA')."""
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    a_sock = next(i for i in mix.inputs if i.name == "A" and i.type == "RGBA")
    b_sock = next(i for i in mix.inputs if i.name == "B" and i.type == "RGBA")
    out_sock = next(o for o in mix.outputs if o.name == "Result" and o.type == "RGBA")
    a_sock.default_value = (*col_a, 1.0)
    b_sock.default_value = (*col_b, 1.0)
    if fac_sock is not None:
        nt.links.new(fac_sock, mix.inputs["Factor"])
    return mix, out_sock


def _add_bump(nt, bsdf, height_sock, strength: float, distance: float = 0.015) -> None:
    if strength <= 0.05:  # imperceptible micro-bump triples Cycles procedural texture evals on every bounce
        return
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = distance
    nt.links.new(height_sock, bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])


def build_pbr_material(name: str, spec: dict) -> bpy.types.Material:
    """Create a procedural Principled BSDF material from a StyleProfile MaterialSpec dict."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")

    c1 = hex_to_linear(spec.get("color", "#D8CEC0"))
    c2 = (
        hex_to_linear(spec["secondary_color"]) if spec.get("secondary_color") else tuple(max(0.0, c * 0.88) for c in c1)
    )
    rough = float(spec.get("roughness", 0.65))
    metal = float(spec.get("metallic", 0.0))
    pattern = spec.get("pattern", "solid")
    scale = float(spec.get("scale", 1.0))
    default_bump = 0.0 if pattern == "solid" else 0.06
    bump_s = float(spec.get("bump_strength", default_bump))

    m.diffuse_color = (*c1, 1.0)
    bsdf.inputs["Base Color"].default_value = (*c1, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal

    if pattern == "solid":
        if bump_s > 0.02:
            coord = nt.nodes.new("ShaderNodeTexCoord")
            noise = nt.nodes.new("ShaderNodeTexNoise")
            noise.inputs["Scale"].default_value = 18.0 * scale
            noise.inputs["Detail"].default_value = 3.0
            nt.links.new(coord.outputs["Object"], noise.inputs["Vector"])
            _add_bump(nt, bsdf, noise.outputs["Fac"], bump_s * 0.4, 0.005)
        return m

    if pattern == "image_tile":
        _image_tile(nt, bsdf, spec, rough, bump_s)
        return m

    if pattern == "tile_grid":
        _tile_grid(nt, bsdf, spec, c1)
        return m

    coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    nt.links.new(coord.outputs["Object"], mapping.inputs["Vector"])

    if pattern in ("microcement", "limewash"):
        # Multi-scale trowel / plaster clouding + subtle roughness variation
        n_big = nt.nodes.new("ShaderNodeTexNoise")
        n_big.inputs["Scale"].default_value = (1.4 if pattern == "microcement" else 2.2) * scale
        n_big.inputs["Detail"].default_value = 4.0
        n_big.inputs["Roughness"].default_value = 0.65
        nt.links.new(mapping.outputs["Vector"], n_big.inputs["Vector"])

        _, col_out = _mix_rgba(nt, n_big.outputs["Fac"], c1, c2)
        nt.links.new(col_out, bsdf.inputs["Base Color"])

        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = max(0.05, rough - 0.08)
        mr.inputs["To Max"].default_value = min(0.98, rough + 0.08)
        nt.links.new(n_big.outputs["Fac"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
        _add_bump(nt, bsdf, n_big.outputs["Fac"], bump_s, 0.008)

    elif pattern in ("oak_plank", "oak_herringbone"):
        # Stretched wood grain along X + plank seam variation
        mapping.inputs["Scale"].default_value = (0.7 * scale, 5.5 * scale, 1.0 * scale)
        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.wave_type = "BANDS"
        wave.bands_direction = "Y"
        wave.inputs["Scale"].default_value = 2.6
        wave.inputs["Distortion"].default_value = 4.5
        wave.inputs["Detail"].default_value = 3.0
        nt.links.new(mapping.outputs["Vector"], wave.inputs["Vector"])

        brick = nt.nodes.new("ShaderNodeTexBrick")
        brick.offset = 0.5
        brick.inputs["Scale"].default_value = (3.5 if pattern == "oak_herringbone" else 2.2) * scale
        brick.inputs["Mortar Size"].default_value = 0.008
        brick.inputs["Mortar Smooth"].default_value = 0.2
        brick.inputs["Brick Width"].default_value = 0.65 if pattern == "oak_herringbone" else 1.4
        brick.inputs["Row Height"].default_value = 0.16
        # Rotate brick coords 45 deg for herringbone feel
        bmap = nt.nodes.new("ShaderNodeMapping")
        if pattern == "oak_herringbone":
            bmap.inputs["Rotation"].default_value = (0.0, 0.0, 0.7854)
        nt.links.new(coord.outputs["Object"], bmap.inputs["Vector"])
        nt.links.new(bmap.outputs["Vector"], brick.inputs["Vector"])

        _, grain_col = _mix_rgba(nt, wave.outputs["Fac"], c1, c2)
        dark_seam = tuple(c * 0.82 for c in c2)
        mix_seam = nt.nodes.new("ShaderNodeMix")
        mix_seam.data_type = "RGBA"
        a_s = next(i for i in mix_seam.inputs if i.name == "A" and i.type == "RGBA")
        b_s = next(i for i in mix_seam.inputs if i.name == "B" and i.type == "RGBA")
        out_s = next(o for o in mix_seam.outputs if o.name == "Result" and o.type == "RGBA")
        nt.links.new(brick.outputs["Fac"], mix_seam.inputs["Factor"])
        nt.links.new(grain_col, a_s)
        b_s.default_value = (*dark_seam, 1.0)
        nt.links.new(out_s, bsdf.inputs["Base Color"])
        _add_bump(nt, bsdf, wave.outputs["Fac"], bump_s, 0.01)

    elif pattern == "fluted_wood":
        # Vertical slatted / ribbed oak cladding
        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.wave_type = "BANDS"
        wave.bands_direction = "X"
        wave.wave_profile = "SIN"
        wave.inputs["Scale"].default_value = 12.0 * scale
        wave.inputs["Distortion"].default_value = 0.4
        nt.links.new(mapping.outputs["Vector"], wave.inputs["Vector"])
        _, col_out = _mix_rgba(nt, wave.outputs["Fac"], c2, c1)
        nt.links.new(col_out, bsdf.inputs["Base Color"])
        _add_bump(nt, bsdf, wave.outputs["Fac"], max(bump_s, 0.25), 0.018)

    elif pattern == "oak_veneer":
        # Seamless quarter-cut oak veneer (door leaves, linings): fine vertical grain, no plank seams
        mapping.inputs["Scale"].default_value = (2.0 * scale, 0.25 * scale, 0.25 * scale)
        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.wave_type = "BANDS"
        wave.bands_direction = "X"
        wave.inputs["Scale"].default_value = 1.6
        wave.inputs["Distortion"].default_value = 7.0
        wave.inputs["Detail"].default_value = 3.0
        wave.inputs["Detail Scale"].default_value = 1.5
        nt.links.new(mapping.outputs["Vector"], wave.inputs["Vector"])
        _, grain_col = _mix_rgba(nt, wave.outputs["Fac"], c1, c2)
        nt.links.new(grain_col, bsdf.inputs["Base Color"])
        _add_bump(nt, bsdf, wave.outputs["Fac"], bump_s, 0.004)

    elif pattern == "veined_stone":
        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.wave_type = "BANDS"
        wave.bands_direction = "DIAGONAL"
        wave.inputs["Scale"].default_value = 1.6 * scale
        wave.inputs["Distortion"].default_value = 7.5
        wave.inputs["Detail"].default_value = 3.5
        nt.links.new(mapping.outputs["Vector"], wave.inputs["Vector"])
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.72
        ramp.color_ramp.elements[0].color = (*c1, 1.0)
        ramp.color_ramp.elements[1].position = 0.96
        ramp.color_ramp.elements[1].color = (*c2, 1.0)
        nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        _add_bump(nt, bsdf, wave.outputs["Fac"], bump_s * 0.5, 0.004)

    elif pattern == "terrazzo":
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.feature = "F1"
        vor.inputs["Scale"].default_value = 28.0 * scale
        nt.links.new(mapping.outputs["Vector"], vor.inputs["Vector"])
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = (*c2, 1.0)
        ramp.color_ramp.elements[1].position = 0.24
        ramp.color_ramp.elements[1].color = (*c1, 1.0)
        nt.links.new(vor.outputs["Distance"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        _add_bump(nt, bsdf, vor.outputs["Distance"], bump_s * 0.4, 0.004)

    elif pattern == "boucle":
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 42.0 * scale
        noise.inputs["Detail"].default_value = 4.0
        noise.inputs["Roughness"].default_value = 0.75
        nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
        _, col_out = _mix_rgba(nt, noise.outputs["Fac"], c1, c2)
        nt.links.new(col_out, bsdf.inputs["Base Color"])
        _add_bump(nt, bsdf, noise.outputs["Fac"], max(bump_s, 0.14), 0.012)

    elif pattern == "velvet":
        # Cut-pile velvet: strong sheen (bright rims, darker faces), crushed-pile colour/roughness clouds, fine pile bump
        bsdf.inputs["Specular IOR Level"].default_value = 0.2
        bsdf.inputs["Sheen Weight"].default_value = 1.0
        bsdf.inputs["Sheen Roughness"].default_value = 0.35
        bsdf.inputs["Sheen Tint"].default_value = (*(min(1.0, c * 1.5 + 0.02) for c in c1), 1.0)
        crush = nt.nodes.new("ShaderNodeTexNoise")  # large, soft clouds where the pile is brushed the other way
        crush.inputs["Scale"].default_value = 4.0 * scale
        crush.inputs["Detail"].default_value = 3.0
        crush.inputs["Distortion"].default_value = 0.6
        nt.links.new(mapping.outputs["Vector"], crush.inputs["Vector"])
        facing = nt.nodes.new("ShaderNodeLayerWeight")  # face-on pile reads deeper than at grazing angles
        facing.inputs["Blend"].default_value = 0.5
        _, col_crush = _mix_rgba(nt, crush.outputs["Fac"], c2, tuple(min(1.0, c * 1.12) for c in c1))
        deep = tuple(c * 0.6 for c in c2)
        mix_f = nt.nodes.new("ShaderNodeMix")
        mix_f.data_type = "RGBA"
        a_f = next(i for i in mix_f.inputs if i.name == "A" and i.type == "RGBA")
        b_f = next(i for i in mix_f.inputs if i.name == "B" and i.type == "RGBA")
        nt.links.new(facing.outputs["Facing"], mix_f.inputs["Factor"])
        a_f.default_value = (*deep, 1.0)
        nt.links.new(col_crush, b_f)
        out_f = next(o for o in mix_f.outputs if o.name == "Result" and o.type == "RGBA")
        nt.links.new(out_f, bsdf.inputs["Base Color"])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = max(0.05, rough - 0.10)
        mr.inputs["To Max"].default_value = min(1.0, rough + 0.06)
        nt.links.new(crush.outputs["Fac"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
        pile = nt.nodes.new("ShaderNodeTexNoise")
        pile.inputs["Scale"].default_value = 220.0 * scale
        pile.inputs["Detail"].default_value = 2.0
        nt.links.new(mapping.outputs["Vector"], pile.inputs["Vector"])
        _add_bump(nt, bsdf, pile.outputs["Fac"], max(bump_s, 0.08), 0.002)

    elif pattern == "chenille":
        # Chenille: soft, matte, lightly sheened pile; mottled light/dark patches where the pile lies differently
        # (photo data/inspiratie/fauteuil-shed.webp) and a fine slubby weft running horizontally
        bsdf.inputs["Specular IOR Level"].default_value = 0.15
        bsdf.inputs["Sheen Weight"].default_value = 0.55
        bsdf.inputs["Sheen Roughness"].default_value = 0.5
        bsdf.inputs["Sheen Tint"].default_value = (*(min(1.0, c * 1.35 + 0.04) for c in c1), 1.0)
        mottle = nt.nodes.new("ShaderNodeTexNoise")
        mottle.inputs["Scale"].default_value = 9.0 * scale
        mottle.inputs["Detail"].default_value = 4.0
        mottle.inputs["Roughness"].default_value = 0.6
        mottle.inputs["Distortion"].default_value = 0.8
        nt.links.new(mapping.outputs["Vector"], mottle.inputs["Vector"])
        _, col_out = _mix_rgba(nt, mottle.outputs["Fac"], c2, tuple(min(1.0, c * 1.10) for c in c1))
        nt.links.new(col_out, bsdf.inputs["Base Color"])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = min(1.0, rough + 0.04)
        mr.inputs["To Max"].default_value = max(0.05, rough - 0.06)
        nt.links.new(mottle.outputs["Fac"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
        weft = nt.nodes.new("ShaderNodeTexWave")  # yarn rows ~4 mm apart, wobbly (slub) via distortion
        weft.wave_type = "BANDS"
        weft.bands_direction = "Z"
        weft.inputs["Scale"].default_value = 160.0 * scale
        weft.inputs["Distortion"].default_value = 6.0
        weft.inputs["Detail"].default_value = 2.0
        weft.inputs["Detail Scale"].default_value = 3.0
        nt.links.new(mapping.outputs["Vector"], weft.inputs["Vector"])
        _add_bump(nt, bsdf, weft.outputs["Fac"], max(bump_s, 0.12), 0.002)

    elif pattern == "chevron":
        # Flat-woven chevron / zigzag (stair runner, owner photo 2026-12-10): `secondary_color` lines on `color`, zigzag
        # across world x, rows stepping along y + z so the pattern runs on over the tread and down the riser
        period = 0.07 / scale  # one zigzag across (m)
        row = 0.035 / scale  # row spacing along the flight (m)

        def op(kind, a, b=None):
            n = nt.nodes.new("ShaderNodeMath")
            n.operation = kind
            for k, v in enumerate((a, b)):
                if v is None:
                    continue
                if isinstance(v, (int, float)):
                    n.inputs[k].default_value = float(v)
                else:
                    nt.links.new(v, n.inputs[k])
            return n.outputs[0]

        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(mapping.outputs["Vector"], sep.inputs["Vector"])
        tri = op("ABSOLUTE", op("SUBTRACT", op("FRACT", op("DIVIDE", sep.outputs["X"], period)), 0.5))
        along = op("ADD", op("ADD", sep.outputs["Y"], sep.outputs["Z"]), op("MULTIPLY", tri, period))
        line = op("LESS_THAN", op("FRACT", op("DIVIDE", along, row)), 0.32)
        _, col_out = _mix_rgba(nt, line, c1, c2)
        nt.links.new(col_out, bsdf.inputs["Base Color"])
        _add_bump(nt, bsdf, line, bump_s, 0.002)

    elif pattern == "brushed_metal":
        mapping.inputs["Scale"].default_value = (1.0, 25.0, 1.0)
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 14.0 * scale
        noise.inputs["Detail"].default_value = 3.0
        nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
        bsdf.inputs["Metallic"].default_value = max(metal, 0.85)
        _add_bump(nt, bsdf, noise.outputs["Fac"], 0.03, 0.003)

    elif pattern == "glass":
        return architectural_glass(name)

    return m


def _tile_grid(nt, bsdf, spec: dict, c1) -> None:
    """Square wall tiles at real size (`tile_size_mm`, default 50) with `grout_mm` joints in `grout_color`, mapped by
    world position as (x + y, z): right on any axis-aligned vertical face (walls run along x or y here), so a scaled
    slab still shows true-size tiles. Grout is recessed (bump) and rougher than the glazed tile."""
    tile = float(spec.get("tile_size_mm", 50)) / 1000.0
    grout = float(spec.get("grout_mm", 2.5)) / 1000.0
    gcol = hex_to_linear(spec.get("grout_color", "#4A4038"))
    pos = nt.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(pos, sep.inputs["Vector"])
    add = nt.nodes.new("ShaderNodeMath")
    add.operation = "ADD"
    nt.links.new(sep.outputs["X"], add.inputs[0])
    nt.links.new(sep.outputs["Y"], add.inputs[1])
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(add.outputs["Value"], comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.0
    brick.squash = 1.0
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Brick Width"].default_value = tile
    brick.inputs["Row Height"].default_value = tile
    brick.inputs["Mortar Size"].default_value = grout / 2
    brick.inputs["Mortar Smooth"].default_value = 0.1
    brick.inputs["Bias"].default_value = 0.0
    brick.inputs["Color1"].default_value = (*c1, 1.0)
    brick.inputs["Color2"].default_value = (*tuple(c * 0.97 for c in c1), 1.0)  # faint tile-to-tile variation
    brick.inputs["Mortar"].default_value = (*gcol, 1.0)
    nt.links.new(comb.outputs["Vector"], brick.inputs["Vector"])
    nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
    mr = nt.nodes.new("ShaderNodeMapRange")  # Fac = 1 in the grout
    mr.inputs["To Min"].default_value = float(spec.get("roughness", 0.25))
    mr.inputs["To Max"].default_value = 0.85
    nt.links.new(brick.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(brick.outputs["Fac"], inv.inputs[1])
    _add_bump(nt, bsdf, inv.outputs["Value"], 0.35, 0.0015)


def _image_tile(nt, bsdf, spec: dict, rough: float, bump_s: float) -> None:
    """Repeat a tile image at its real size in world XY (`tile_size_mm` wide, `tile_size_y_mm` high, default square),
    so tiles run on through all rooms; `rotation_deg` turns the tile grid about world Z. `mapping: object` tiles it in
    each object's local XY instead (from the object origin, turning with the object; the mesh must be real-size)."""
    path = Path(spec["texture"])
    path = path if path.is_absolute() else ROOT / path
    if not path.is_file():
        print(f"[materials] WARNING texture missing, falling back to solid colour: {path}")
        return
    if spec.get("mapping") == "object":  # tiled in the object's own frame (rugs: real-size meshes, scale 1)
        coord = nt.nodes.new("ShaderNodeTexCoord")
        src_sock = coord.outputs["Object"]
    elif spec.get("mapping") == "wall":  # vertical faces (backsplash): world (x + y, z), as _tile_grid does
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(nt.nodes.new("ShaderNodeNewGeometry").outputs["Position"], sep.inputs["Vector"])
        add = nt.nodes.new("ShaderNodeMath")
        add.operation = "ADD"
        nt.links.new(sep.outputs["X"], add.inputs[0])
        nt.links.new(sep.outputs["Y"], add.inputs[1])
        comb = nt.nodes.new("ShaderNodeCombineXYZ")
        nt.links.new(add.outputs["Value"], comb.inputs["X"])
        nt.links.new(sep.outputs["Z"], comb.inputs["Y"])
        src_sock = comb.outputs["Vector"]
    else:
        src_sock = nt.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    sx = 1000.0 / float(spec["tile_size_mm"])  # world metres -> tile repeats
    sy = 1000.0 / float(spec.get("tile_size_y_mm") or spec["tile_size_mm"])
    # POINT mapping scales before it rotates, so rotate first in its own node: a non-square tile then turns rigidly
    # (-angle turns the pattern by +angle). The first node keeps the Position / Object link (GLB export swaps it for a
    # UV map).
    rot = nt.nodes.new("ShaderNodeMapping")
    rot.inputs["Rotation"].default_value = (0.0, 0.0, -math.radians(float(spec.get("rotation_deg", 0.0))))
    nt.links.new(src_sock, rot.inputs["Vector"])
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (sx, sy, sx)
    nt.links.new(rot.outputs["Vector"], mapping.inputs["Vector"])
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(path), check_existing=True)
    tex.extension = "REPEAT"
    tex.interpolation = "Cubic"
    nt.links.new(mapping.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    mr = nt.nodes.new("ShaderNodeMapRange")  # darker grain / joints slightly rougher
    mr.inputs["To Min"].default_value = min(0.98, rough + 0.06)
    mr.inputs["To Max"].default_value = max(0.05, rough - 0.06)
    nt.links.new(tex.outputs["Color"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    _add_bump(nt, bsdf, tex.outputs["Color"], bump_s, 0.002)


GLASS_MAX_REFLECTION = 0.25  # share of glossy reflection at grazing angles (was 1.0: glass read white from above)


def architectural_glass(name: str = "styled_glass") -> bpy.types.Material:
    """Thin architectural glass: transparent to shadow rays (clean daylight, no caustics), subtle LayerWeight reflection."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.diffuse_color = (0.75, 0.86, 0.92, 0.22)
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    lp = nt.nodes.new("ShaderNodeLightPath")
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    trans.inputs["Color"].default_value = (0.94, 0.97, 0.99, 1.0)
    glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
    glossy.inputs["Color"].default_value = (0.88, 0.93, 0.97, 1.0)
    glossy.inputs["Roughness"].default_value = 0.03
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.10
    cap = nt.nodes.new(
        "ShaderNodeMath"
    )  # owner 2026-12-09: glass must read as clear, also at grazing angles (bird's-eye)
    cap.operation = "MULTIPLY"
    cap.inputs[1].default_value = GLASS_MAX_REFLECTION
    nt.links.new(lw.outputs["Facing"], cap.inputs[0])
    mix_g = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(cap.outputs["Value"], mix_g.inputs["Fac"])
    nt.links.new(trans.outputs["BSDF"], mix_g.inputs[1])
    nt.links.new(glossy.outputs["BSDF"], mix_g.inputs[2])
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mix_sh.inputs["Fac"])
    nt.links.new(mix_g.outputs["Shader"], mix_sh.inputs[1])
    nt.links.new(trans.outputs["BSDF"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "BLENDED"
    return m


def fluted_glass(name: str = "styled_fluted_glass", pitch_m: float = 0.014) -> bpy.types.Material:
    """Reeded / fluted (ribbed) clear glass: vertical half-round flutes of `pitch_m` (in object space, so build the
    pane mesh at real size, unscaled) on rough transmissive glass. Shadow rays pass (no dark caustic blobs)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.diffuse_color = (0.86, 0.89, 0.91, 0.55)  # Workbench / glTF fallback: milky glass
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.95, 0.97, 0.98, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.12
    bsdf.inputs["IOR"].default_value = 1.5
    trans_in = bsdf.inputs.get("Transmission Weight") or bsdf.inputs.get("Transmission")
    trans_in.default_value = 1.0
    coord = nt.nodes.new("ShaderNodeTexCoord")
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "X"
    wave.wave_profile = "SIN"
    wave.inputs["Scale"].default_value = 2 * math.pi / (20.0 * pitch_m)  # Blender bands: phase = 20 * scale * x
    nt.links.new(coord.outputs["Object"], wave.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 1.0
    bump.inputs["Distance"].default_value = 0.004
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    # light/dark flute shading in the base colour too, so the reeds read in EEVEE and at a distance
    _, col = _mix_rgba(nt, wave.outputs["Fac"], (0.62, 0.66, 0.70), (0.97, 0.98, 0.99))
    nt.links.new(col, bsdf.inputs["Base Color"])
    out = nt.nodes.get("Material Output")
    lp = nt.nodes.new("ShaderNodeLightPath")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr.inputs["Color"].default_value = (0.9, 0.92, 0.93, 1.0)
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mix.inputs["Fac"])
    nt.links.new(bsdf.outputs["BSDF"], mix.inputs[1])
    nt.links.new(tr.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return m


def warm_emission(name: str = "styled_bulb", strength: float = 12.0) -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (1.0, 0.92, 0.78, 1.0)
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (1.0, 0.84, 0.62, 1.0)
        bsdf.inputs["Emission Strength"].default_value = strength
    if hasattr(m, "cycles") and hasattr(m.cycles, "emission_sampling"):
        m.cycles.emission_sampling = "NONE"  # visible glow only; room illumination comes from Practical_* lights
    return m


def art_canvas(name: str, primary_hex: str, secondary_hex: str, bg_hex: str = "#F3EFE8") -> bpy.types.Material:
    """Playful modern geometric artwork material for wall_art items."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.85

    coord = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 3.2
    nt.links.new(coord.outputs["Generated"], vor.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    c_bg = hex_to_linear(bg_hex)
    c_p = hex_to_linear(primary_hex)
    c_s = hex_to_linear(secondary_hex)
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*c_p, 1.0)
    e1 = ramp.color_ramp.elements.new(0.35)
    e1.color = (*c_s, 1.0)
    ramp.color_ramp.elements[-1].position = 0.62
    ramp.color_ramp.elements[-1].color = (*c_bg, 1.0)
    nt.links.new(vor.outputs["Distance"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return m


def _noise(nt, vec, scale: float, detail: float = 3.0):
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    nt.links.new(vec, n.inputs["Vector"])
    return n.outputs["Fac"]


def _range(nt, sock, lo: float, hi: float, to_lo: float = 0.0, to_hi: float = 1.0):
    """Map lo..hi -> to_lo..to_hi, clamped with soft ends."""
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.interpolation_type = "SMOOTHSTEP"
    for key, v in (("From Min", lo), ("From Max", hi), ("To Min", to_lo), ("To Max", to_hi)):
        mr.inputs[key].default_value = v
    nt.links.new(sock, mr.inputs["Value"])
    return mr.outputs["Result"]


def _blend(nt, fac, col_a, hex_b: str):
    """Colour socket col_a -> hex_b by fac."""
    mix, out = _mix_rgba(nt, fac, (0, 0, 0), hex_to_linear(hex_b))
    nt.links.new(col_a, next(i for i in mix.inputs if i.name == "A" and i.type == "RGBA"))
    return out


def _ground_material(name: str, base_hex: str):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    c = hex_to_linear(base_hex)
    m.diffuse_color = (*c, 1.0)
    bsdf.inputs["Base Color"].default_value = (*c, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.95
    bsdf.inputs["Specular IOR Level"].default_value = 0.15
    return m, nt, bsdf, nt.nodes.new("ShaderNodeNewGeometry").outputs["Position"]  # world metres


def garden_lawn(name: str = "style_garden_lawn") -> bpy.types.Material:
    """Mown grass: blade-scale grain, clumps and dappled sun, darker in the hedge's shade so the photo plane stands on
    the ground. Colours = shade / mid / sunlit medians of the grass in data/converted/tuin/back_2.png."""
    m, nt, bsdf, pos = _ground_material(name, "#7C843F")
    blades = _noise(nt, pos, 45.0, 4.0)
    _, col = _mix_rgba(nt, _range(nt, blades, 0.35, 0.65), hex_to_linear("#52562E"), hex_to_linear("#7F873F"))
    clumps = _noise(nt, pos, 4.0)
    col = _blend(nt, _range(nt, clumps, 0.45, 0.75, 0.0, 0.6), col, "#99A14E")
    col = _blend(nt, _range(nt, _noise(nt, pos, 0.9), 0.5, 0.64, 0.0, 0.6), col, "#BEC46F")  # sun through the trees
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(pos, sep.inputs["Vector"])
    hedge = garden_photo.HEDGE_Y
    col = _blend(nt, _range(nt, sep.outputs["Y"], hedge - 1.8, hedge, 0.0, 0.8), col, "#2A3018")
    nt.links.new(col, bsdf.inputs["Base Color"])
    _add_bump(nt, bsdf, blades, 0.6, 0.03)
    return m


def garden_paving(name: str = "style_garden_paving") -> bpy.types.Material:
    """Weathered brown clinkers, courses parallel to the facade as in the photo, with moss in the joints and dappled
    sun. Colours from the paving in data/converted/tuin/back_2.png; the 200 x 65 mm brick is an assumption."""
    m, nt, bsdf, pos = _ground_material(name, "#6A5C4D")
    brick = nt.nodes.new("ShaderNodeTexBrick")
    for key, v in (("Scale", 1.0), ("Brick Width", 0.2), ("Row Height", 0.065), ("Mortar Size", 0.004),
                   ("Mortar Smooth", 0.3)):  # fmt: skip
        brick.inputs[key].default_value = v
    for key, hx in (("Color1", "#5A4F40"), ("Color2", "#7D6D5B"), ("Mortar", "#3A3424")):
        brick.inputs[key].default_value = (*hex_to_linear(hx), 1.0)
    nt.links.new(pos, brick.inputs["Vector"])
    col = _blend(nt, _range(nt, _noise(nt, pos, 2.2), 0.5, 0.75, 0.0, 0.5), brick.outputs["Color"], "#443824")
    col = _blend(nt, _range(nt, _noise(nt, pos, 0.8), 0.5, 0.64, 0.0, 0.5), col, "#A08B70")
    nt.links.new(col, bsdf.inputs["Base Color"])
    _add_bump(nt, bsdf, _range(nt, brick.outputs["Fac"], 0.0, 1.0, 1.0, 0.0), 0.4, 0.004)
    return m


def build_style_palette(style: dict) -> dict[str, bpy.types.Material]:
    """Build all named Blender materials from a loaded StyleProfile JSON dict."""
    mats_spec = style.get("materials", {})
    defaults = {
        "floor": {"color": "#D8CEC0", "pattern": "microcement", "roughness": 0.42},
        "walls": {"color": "#F3EFE8", "pattern": "limewash", "roughness": 0.88},
        "ceiling": {"color": "#FAF8F4", "pattern": "solid", "roughness": 0.92},
        "window_frames": {"color": "#E9E2D4", "pattern": "solid", "roughness": 0.55, "metallic": 0.0},
        "baseboards": {"color": "#EFEAE1", "pattern": "solid", "roughness": 0.55},
        "kitchen_fronts": {"color": "#7D8B74", "pattern": "solid", "roughness": 0.48},
        "kitchen_island_fronts": {"color": "#C29B6C", "pattern": "fluted_wood", "roughness": 0.52},
        "kitchen_worktop": {"color": "#F0ECE4", "pattern": "veined_stone", "roughness": 0.28},
        "kitchen_island_worktop": {},  # empty = same as kitchen_worktop (filled in below)
        "sofa_fabric": {"color": "#E2DBD0", "pattern": "boucle", "roughness": 0.94},
        "dining_wood": {"color": "#C29B6C", "pattern": "oak_plank", "roughness": 0.48},
        "dining_chairs": {"color": "#3C3A37", "pattern": "solid", "roughness": 0.60},
        "rug": {"color": "#EAE2D3", "pattern": "boucle", "roughness": 0.96},
        "stair": {"color": "#5C2838", "pattern": "solid", "roughness": 0.42},
        # Stair runner (owner photo 2026-12-10): cream flat-weave with taupe chevrons, olive-green border bands
        "stair_runner": {"color": "#D9CCB6", "secondary_color": "#9A8670", "pattern": "chevron", "roughness": 0.9},
        "stair_runner_border": {"color": "#5F6620", "pattern": "solid", "roughness": 0.92},
        "storage_fronts": {"color": "#E8E2D7", "pattern": "solid", "roughness": 0.55},
        "accent_primary": {"color": "#C86D51", "pattern": "boucle", "roughness": 0.85},
        "accent_secondary": {"color": "#D9A441", "pattern": "solid", "roughness": 0.78},
        "metal_hardware": {"color": "#383430", "pattern": "brushed_metal", "roughness": 0.30, "metallic": 0.85},
        # Owner choice 2026-12-04: faucets and kitchen sink in brushed stainless steel (RVS); WC flush plate is white
        "rvs_fittings": {
            "color": "#CEC8BF",
            "secondary_color": "#B3AEA7",
            "pattern": "brushed_metal",
            "roughness": 0.36,
            "metallic": 0.9,
        },
        "foliage": {"color": "#55714A", "pattern": "solid", "roughness": 0.65},
        # Interior door "fluted_oak" (owner reference photo 2026-12-10): warm oak veneer leaf + lining, black pull
        "door_oak": {"color": "#C58A52", "secondary_color": "#B67C47", "pattern": "oak_veneer", "roughness": 0.5},
        "door_pull": {"color": "#1C1C1D", "pattern": "solid", "roughness": 0.45},
    }
    out: dict[str, bpy.types.Material] = {}
    defaults["kitchen_island_worktop"] = {**defaults["kitchen_worktop"], **mats_spec.get("kitchen_worktop", {})}
    # Optional kitchen slots (style 2026-12-11): unset = same as the slot they split off from, so older styles render
    # as before. kitchen_wall_fronts = wall units, kitchen_plinth = recessed kitchen plinths, kitchen_tap = sink tap.
    for key, base in (("kitchen_wall_fronts", "kitchen_fronts"), ("kitchen_plinth", "metal_hardware"),
                      ("kitchen_tap", "rvs_fittings")):  # fmt: skip
        defaults[key] = {**defaults[base], **mats_spec.get(base, {})}
    if "kitchen_backsplash" in mats_spec:  # only styles that define it get a backsplash panel (furniture.py)
        defaults["kitchen_backsplash"] = {}
    for key, dspec in defaults.items():
        merged = {**dspec, **mats_spec.get(key, {})}
        out[key] = build_pbr_material(f"style_{key}", merged)
    # Extra built-ins
    out["glass"] = architectural_glass("style_glass")
    out["fluted_glass"] = fluted_glass("style_fluted_glass")
    out["ceramic_white"] = build_pbr_material("style_ceramic_white", {"color": "#F7F6F2", "roughness": 0.22})
    out["hob_glass"] = build_pbr_material("style_hob_glass", {"color": "#18181A", "roughness": 0.08, "metallic": 0.1})
    out["screen_dark"] = build_pbr_material("style_screen_dark", {"color": "#141517", "roughness": 0.14})
    out["bulb_glow"] = warm_emission("style_bulb_glow", strength=10.0)
    out["soil"] = build_pbr_material("style_soil", {"color": "#4A3A2B", "roughness": 0.95})
    out["terrace"] = build_pbr_material(
        "style_terrace", {"color": "#B8B0A2", "secondary_color": "#A39B8D", "pattern": "microcement", "roughness": 0.85}
    )
    out["garden_lawn"] = garden_lawn()
    out["garden_paving"] = garden_paving()
    out["neighbour_brick"] = build_pbr_material(
        "style_neighbour_brick",
        {"color": "#9C5A45", "secondary_color": "#84483A", "pattern": "boucle", "roughness": 0.88},
    )
    out["neighbour_roof"] = build_pbr_material("style_neighbour_roof", {"color": "#2B2B2D", "roughness": 0.92})
    out["neighbour_door"] = build_pbr_material("style_neighbour_door", {"color": "#4A3626", "roughness": 0.7})
    out["art"] = art_canvas(
        "style_art",
        mats_spec.get("accent_primary", defaults["accent_primary"])["color"],
        mats_spec.get("accent_secondary", defaults["accent_secondary"])["color"],
        mats_spec.get("walls", defaults["walls"])["color"],
    )
    return out


# --------------------------------------------------------------------------- conditioning pass override materials
def clay_override_material() -> bpy.types.Material:
    m = bpy.data.materials.new("_pass_clay")
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.78, 0.77, 0.75, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.82
    return m


def depth_override_material(near_m: float = 0.4, far_m: float = 13.0) -> bpy.types.Material:
    """Camera-space normalized depth shader (bright = close, dark = far) for Depth ControlNet / Flux Depth."""
    m = bpy.data.materials.new("_pass_depth")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    cam = nt.nodes.new("ShaderNodeCameraData")
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.inputs["From Min"].default_value = near_m
    mr.inputs["From Max"].default_value = far_m
    mr.inputs["To Min"].default_value = 1.0
    mr.inputs["To Max"].default_value = 0.0
    nt.links.new(cam.outputs["View Z Depth"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return m


def white_emission_material() -> bpy.types.Material:
    """Flat white background material for crisp black-on-white Freestyle edge/lineart passes."""
    m = bpy.data.materials.new("_pass_edges_bg")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return m
