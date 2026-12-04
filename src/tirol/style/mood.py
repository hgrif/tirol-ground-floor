"""Layer-2 AI mood-render prompt builder and side-by-side comparison sheet compositors.

Remember the project rule: AI mood renders explore atmosphere, materials, and lighting ONLY.
Dimensions, clearances, wall positions, and furniture sizes always come from model/plan.json + Blender.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont, ImageOps

from tirol.paths import DERIVED, outputs
from tirol.plan import ROOT
from tirol.style.model import StyleProfile

DISCLAIMER = (
    "AI mood render = atmosphere & material inspiration only. "
    "All dimensions, clearances & structure come from model/plan.json and Blender."
)

REAR_FACING_CAMERAS = {"living_to_kitchen", "kitchen_to_dining", "front_to_garden", "eye_level", "living_to_garden"}
FRONT_FACING_CAMERAS = {"living_front", "dining_to_living", "backroom_to_street"}


def _load_font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def build_mood_prompt(variant_geo: dict, style: StyleProfile, camera_name: str = "eye_level") -> str:
    """Build a deterministic architectural-preserving mood-render prompt from variant geometry + StyleProfile."""
    vinfo = variant_geo.get("variant") or {}
    vtitle = vinfo.get("title", vinfo.get("name", "Tirol 104 ground floor"))
    rooms = ", ".join(f"{r['name']} (ceiling {r['ceiling_height'] / 1000:.2f} m)" for r in variant_geo.get("rooms", []))
    items = [it for it in variant_geo.get("items", []) if not str(it.get("type", "")).startswith("person_")]
    item_summary = ", ".join(sorted({it.get("name", it.get("type", "")) for it in items})[:14])
    opening_ids = {o.get("id", "") for o in variant_geo.get("openings", [])}
    wall_ids = {w.get("id", "") for w in variant_geo.get("walls", [])}
    pier_removed = "O_rear_merged" in opening_ids or "pier removed" in vtitle.lower()
    has_glass_walls = any(wid.startswith("G_") for wid in wall_ids)

    palette_str = ", ".join(f"{s.name} ({s.hex})" for s in style.palette[:8]) if style.palette else ""
    mat_lines = []
    for key in (
        "floor",
        "walls",
        "kitchen_fronts",
        "kitchen_island_fronts",
        "kitchen_island_worktop",
        "kitchen_worktop",
        "sofa_fabric",
        "dining_wood",
        "accent_primary",
        "accent_secondary",
    ):
        m = style.materials.get(key)
        if m:
            desc = f"{key.replace('_', ' ')}: {m.pattern.replace('_', ' ')} {m.color}"
            if m.note:
                desc += f" ({m.note})"
            mat_lines.append(desc)
    motifs_str = ", ".join(f"{m.name} ({m.frequency})" for m in style.motifs)

    camera_hint = {
        "living_to_kitchen": "Eye-level interior view from the living room looking through the 1985 rear-wall openings and pier toward the kitchen and garden extension.",
        "kitchen_to_dining": "Eye-level interior view from the kitchen looking toward the dining area in the faceted rear-left glazed bay and garden.",
        "dining_to_living": "Eye-level interior view from the rear dining bay looking back past the kitchen island/peninsula into the living room.",
        "living_front": "Eye-level interior view across the living room toward the sofa, rug, TV wall, and front facade window.",
        "backroom_to_street": "Eye-level interior view from the rear half of the original 1985 house looking forward through the living room to the street-facing front window.",
        "front_to_garden": "Eye-level interior view along the full depth of the house, from just inside the front facade through the living room and kitchen to the garden glazing.",
        "entrance_to_stairs": "Eye-level interior view from just inside the front door along the narrow entrance hall toward the straight aubergine-painted stair rising to the rear.",
        "stairs_side": "Eye-level interior view from the living side looking sideways at the straight aubergine-painted stair along the party wall.",
    }.get(camera_name, f"Eye-level interior view ({camera_name}).")

    rear_wall_lock = (
        "wide merged ~4.6 m opening in the 1985 rear wall (middle pier removed)"
        if pier_removed
        else "structural pier in the 1985 rear wall"
    )
    glass_wall_lock = ", interior dark-steel glass partition walls (stalen pui)" if has_glass_walls else ""
    lines = [
        f"Photorealistic architectural interior photograph of a renovated 1985 Dutch end-of-terrace ground floor ({vtitle}).",
        camera_hint,
        "",
        "STRICT GEOMETRY LOCK (do NOT change the base Blender render geometry):",
        f"- Keep exact camera perspective, wall positions, {rear_wall_lock}{glass_wall_lock}, ceiling heights (2.45 m house / 2.35 m extension), door/window openings, slanted left extension wall, faceted rear garden glazing, and exact furniture positions and proportions.",
        f"- Rooms in layout: {rooms}.",
        f"- Key placed items: {item_summary}.",
        "",
        f"STYLE DIRECTION ({style.title}):",
        style.ai_prompt_style or style.description,
    ]
    if palette_str:
        lines.append(f"- Colour palette: {palette_str}.")
    if mat_lines:
        lines.append("- Materials: " + "; ".join(mat_lines) + ".")
    if motifs_str:
        lines.append(f"- Recurring & playful motifs: {motifs_str}.")
    ext = style.exterior
    if ext is not None:
        ext_lines: list[str] = []
        if camera_name in REAR_FACING_CAMERAS and ext.rear_view_description:
            ext_lines.append(
                f"- Rear garden glazing view (+y, actual Tirol 104 back garden): {ext.rear_view_description}"
            )
        if camera_name in FRONT_FACING_CAMERAS and ext.front_view_description:
            ext_lines.append(
                f"- Front facade window view (-y, actual Tirol 104 front street): {ext.front_view_description}"
            )
        if camera_name == "dining_to_living" and ext.rear_view_description:
            ext_lines.append(f"- Side/rear glazing glimpse (actual Tirol 104 back garden): {ext.rear_view_description}")
        if ext_lines:
            lines.append("")
            lines.append("ACTUAL SITE EXTERIOR THROUGH WINDOWS (match the attached Tirol 104 site photos):")
            lines.extend(ext_lines)
    lines.append(
        f"- Lighting: natural Utrecht daylight ({style.lighting.preset}) streaming through the rear garden glazing and overhead lichtstraat, balanced with warm {style.lighting.interior_kelvin}K architectural pendant and accent lighting."
    )
    if style.ai_prompt_negative:
        lines.append(f"- Avoid: {style.ai_prompt_negative}.")
    return "\n".join(lines).strip() + "\n"


def camera_exterior_photos(style: StyleProfile, camera_name: str, root: Path = ROOT) -> list[Path]:
    """Return existing site exterior photo paths relevant to `camera_name`."""
    ext = style.exterior
    if ext is None:
        return []
    rels: list[str] = []
    if camera_name in REAR_FACING_CAMERAS:
        rels.extend(ext.rear_view_photos)
    if camera_name in FRONT_FACING_CAMERAS:
        rels.extend(ext.front_view_photos)
    if camera_name == "dining_to_living":
        rels.extend(ext.rear_view_photos[:1])
    out: list[Path] = []
    for rel in rels:
        p = Path(rel) if Path(rel).is_absolute() else (root / rel)
        if p.exists() and p not in out:
            out.append(p)
    return out


def compose_reference_collage(
    image_paths: list[Path],
    out_path: Path,
    cols: int = 3,
    tile_w: int = 480,
    tile_h: int = 480,
    title: str = "",
) -> Path:
    """Build a crisp high-res grid of curated inspiration pins for Layer-2 AI mood conditioning."""
    if not image_paths:
        raise ValueError("image_paths must be non-empty")
    pad = 12
    title_h = 40 if title else 0
    rows = (len(image_paths) + cols - 1) // cols
    canvas = Image.new("RGB", (pad + cols * (tile_w + pad), title_h + pad + rows * (tile_h + pad)), "#FAF9F6")
    draw = ImageDraw.Draw(canvas)
    if title:
        draw.text((pad, 10), title, fill="#222222", font=_load_font(20))
    for idx, p in enumerate(image_paths):
        r, c = divmod(idx, cols)
        x = pad + c * (tile_w + pad)
        y = title_h + pad + r * (tile_h + pad)
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            fitted = ImageOps.fit(im, (tile_w, tile_h), method=Image.Resampling.LANCZOS)
            canvas.paste(fitted, (x, y))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, optimize=True)
    return out_path


def compose_comparison_strip(
    blender_img: Path,
    mood_img: Path,
    out_path: Path,
    title: str = "",
    cell_w: int = 960,
) -> Path:
    """Create a side-by-side [Blender Styled (Exact Geometry) | AI Mood Render (Atmosphere Only)] PNG."""
    with Image.open(blender_img) as a, Image.open(mood_img) as b:
        im_a = a.convert("RGB")
        im_b = b.convert("RGB")
        # Match heights cleanly
        target_h = round(cell_w * im_a.height / max(1, im_a.width))
        im_a = im_a.resize((cell_w, target_h), Image.Resampling.LANCZOS)
        im_b = im_b.resize((cell_w, target_h), Image.Resampling.LANCZOS)

    pad = 16
    title_h = 46 if title else 0
    cap_h = 34
    foot_h = 38
    w = pad * 3 + cell_w * 2
    h = title_h + pad + cap_h + target_h + foot_h + pad

    canvas = Image.new("RGB", (w, h), "#FAF9F6")
    draw = ImageDraw.Draw(canvas)
    f_title = _load_font(24)
    f_cap = _load_font(18)
    f_foot = _load_font(15)

    y = pad
    if title:
        draw.text((pad, y), title, fill="#1E1E1E", font=f_title)
        y += title_h

    draw.text((pad, y + 4), "Layer 1 - Blender Styled (Exact Dimensions)", fill="#1E1E1E", font=f_cap)
    draw.text((pad * 2 + cell_w, y + 4), "Layer 2 - AI Mood Render (Atmosphere Only)", fill="#1E1E1E", font=f_cap)
    y += cap_h

    canvas.paste(im_a, (pad, y))
    canvas.paste(im_b, (pad * 2 + cell_w, y))
    y += target_h + 10

    draw.text((pad, y), DISCLAIMER, fill="#666666", font=f_foot)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, optimize=True)
    return out_path


def compose_variant_grid(
    columns: list[tuple[str, dict[str, Path]]],
    camera_order: list[str],
    out_path: Path,
    title: str = "",
    cell_w: int = 860,
) -> Path | None:
    """Combine matching camera renders across multiple variants into one comparison matrix (rows=cameras, cols=variants)."""
    if not columns or not camera_order:
        return None

    loaded: list[list[Image.Image | None]] = []
    row_heights: list[int] = []
    for cam in camera_order:
        row_imgs: list[Image.Image | None] = []
        max_h = 0
        for _, cam_map in columns:
            p = cam_map.get(cam)
            if p and p.exists():
                with Image.open(p) as im:
                    rgb = im.convert("RGB")
                    rgb.thumbnail((cell_w, cell_w), Image.Resampling.LANCZOS)
                    max_h = max(max_h, rgb.height)
                    row_imgs.append(rgb)
            else:
                row_imgs.append(None)
        if max_h > 0:
            loaded.append(row_imgs)
            row_heights.append(max_h)

    if not loaded:
        return None

    pad = 14
    title_h = 46 if title else 0
    col_header_h = 34
    row_label_h = 28
    n_cols = len(columns)
    total_w = pad + n_cols * (cell_w + pad)
    total_h = title_h + pad + col_header_h + sum(row_label_h + rh + pad for rh in row_heights) + pad

    sheet = Image.new("RGB", (total_w, total_h), "#FAF9F6")
    draw = ImageDraw.Draw(sheet)
    f_title = _load_font(24)
    f_col = _load_font(20)
    f_row = _load_font(16)

    y = pad
    if title:
        draw.text((pad, y), title, fill="#1E1E1E", font=f_title)
        y += title_h

    for j, (vname, _) in enumerate(columns):
        x = pad + j * (cell_w + pad)
        draw.text((x, y + 2), vname, fill="#1E1E1E", font=f_col)
    y += col_header_h

    valid_cams = [
        cam
        for cam, _ in zip(camera_order, range(len(camera_order)))
        if any(cm.get(cam) and cm[cam].exists() for _, cm in columns)
    ]
    for cam, row_imgs, rh in zip(valid_cams, loaded, row_heights):
        draw.text((pad, y + 2), cam.replace("_", " "), fill="#444444", font=f_row)
        y += row_label_h
        for j, im in enumerate(row_imgs):
            x = pad + j * (cell_w + pad)
            if im is not None:
                sheet.paste(im, (x + (cell_w - im.width) // 2, y + (rh - im.height) // 2))
            else:
                draw.rectangle([x, y, x + cell_w, y + rh], outline="#CCCCCC", width=2)
                draw.text((x + 20, y + rh // 2), "(not rendered)", fill="#888888", font=f_row)
        y += rh + pad

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, optimize=True)
    return out_path


def styled_render_status(
    variant: str,
    style: str = "tirol_main",
    *,
    max_age_hours: float = 24.0,
    derived_dir: Path = DERIVED,
    now: float | None = None,
) -> dict[str, Any]:
    """Check existence and age (hours) of Layer-1 styled and Layer-2 mood renders for a variant.

    Used to enforce the opt-in / >1-day stale-confirmation rule before spending Blender or AI mood quota.
    """
    ref_now = time.time() if now is None else now
    sdir = outputs(variant, derived=derived_dir).view_dir(style)

    layer1_files: list[Path] = []
    if sdir.is_dir():
        eye_dir = sdir / "eye"
        if eye_dir.is_dir():
            layer1_files.extend(sorted(eye_dir.glob("*.png")))
        for fname in ("birdseye.png", "eye_level.png"):
            p = sdir / fname
            if p.is_file():
                layer1_files.append(p)

    mood_dir = sdir / "mood"
    mood_files = sorted(mood_dir.glob("*_mood.png")) if mood_dir.is_dir() else []

    def _age_stats(files: list[Path]) -> tuple[int, float | None, float | None, bool]:
        if not files:
            return 0, None, None, False
        ages = [max(0.0, (ref_now - p.stat().st_mtime) / 3600.0) for p in files]
        oldest = round(max(ages), 1)
        newest = round(min(ages), 1)
        return len(files), oldest, newest, oldest > max_age_hours

    l1_n, l1_old, l1_new, l1_stale = _age_stats(layer1_files)
    m_n, m_old, m_new, m_stale = _age_stats(mood_files)

    if l1_n == 0 and m_n == 0:
        status = "missing"
        action = "skip unless explicitly asked (or confirm on full rerun)"
    elif l1_stale or m_stale:
        status = "stale"
        action = f"older than {max_age_hours:g}h — confirm with user before regenerating"
    else:
        status = "fresh"
        action = f"within {max_age_hours:g}h — skip unless explicitly asked"

    return {
        "variant": variant,
        "style": style,
        "max_age_hours": max_age_hours,
        "status": status,
        "action": action,
        "layer1_count": l1_n,
        "layer1_oldest_age_h": l1_old,
        "layer1_newest_age_h": l1_new,
        "layer1_stale": l1_stale,
        "mood_count": m_n,
        "mood_oldest_age_h": m_old,
        "mood_newest_age_h": m_new,
        "mood_stale": m_stale,
    }
