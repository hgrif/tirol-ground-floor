"""Layer-2 AI mood-render prompt builder, reference collages and cross-variant comparison grids.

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

REAR_FACING_CAMERAS = {
    "living_to_kitchen",
    "kitchen_to_dining",
    "dining_to_shed",
    "front_to_garden",
    "eye_level",
    "living_to_garden",
}
FRONT_FACING_CAMERAS = {"living_front", "dining_to_living", "backroom_to_street"}

# Strict mode (2026-12-10 hallucination study, docs/research/mood_hallucinations.md): the style prose and motifs ask
# for gallery walls, pendants, plants and ceramics, and the model adds them to empty walls and ceilings. Clauses of the
# style prose that mention these are dropped, and the prompt ends with a closed inventory of what image 1 shows.
DECOR_WORDS = (
    "gallery",
    "art",
    "ceramic",
    "pendant",
    "lamp",
    "plant",
    "desk-nook",
    "accent",
    "flower",
    "vase",
    "shelf",
    "shelves",
    # loose furniture: its colour and form come from image 1 and the product photos, not from the style prose
    "sofa",
    "rug",
    "chair",
    "table",
    "lived-in",
)
NO_ADDITIONS = (
    "NOTHING ADDED (binding, overrides the style direction): show only what image 1 shows. Do not add pendant lamps, "
    "wall lamps or sconces, picture frames or wall art, plants, flowers, vases, books, cushions or throws, shelves, "
    "cabinets, wardrobes, tables, chairs, stools, curtains, TV furniture, staircases, skylights or accent-painted "
    "walls. Plain walls, empty floor and empty ceiling in image 1 stay plain and empty; where image 1 is unclear, "
    "keep it plain. Garden furniture stays outside."
)


# fixed finishes only: loose furniture and accent materials come from image 1 and the product photos in strict mode
STRICT_MATERIAL_KEYS = {
    "floor",
    "walls",
    "kitchen_fronts",
    "kitchen_island_fronts",
    "kitchen_island_worktop",
    "kitchen_worktop",
}
# negative-prompt clauses that push the model towards adding colour and decor
CLUTTER_INVITES = ("minimalism", "hotel look")


def strip_decor(text: str) -> str:
    """Drop the comma-separated clauses of a style prose that name decor or loose furniture (DECOR_WORDS); keep the
    architecture and fixed-material clauses."""
    import re

    pat = re.compile(r"\b(" + "|".join(re.escape(w) for w in DECOR_WORDS) + r")", re.IGNORECASE)
    out = []
    for sentence in re.split(r"(?<=\.)\s+", text.strip()):
        parts = [c for c in re.split(r",\s*", sentence) if not pat.search(c)]
        if parts:
            kept = ", ".join(p.removeprefix("and ") for p in parts).rstrip(". ")
            out.append(kept + ".")
    return " ".join(out)


def _load_font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def build_mood_prompt(
    variant_geo: dict,
    style: StyleProfile,
    camera_name: str = "eye_level",
    *,
    strict: bool = False,
    visible: list[str] | None = None,
) -> str:
    """Build a deterministic architectural-preserving mood-render prompt from variant geometry + StyleProfile.

    strict: no decor in the style direction or lighting line, a closed list of `visible` items (names of the plan
    items the camera sees, `tirol.style.visibility.visible_items`) and a binding NOTHING ADDED block at the end."""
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
        if m and strict and key not in STRICT_MATERIAL_KEYS:
            continue
        if m:
            desc = f"{key.replace('_', ' ')}: {m.pattern.replace('_', ' ')} {m.color}"
            if m.note and not strict:
                desc += f" ({m.note})"
            mat_lines.append(desc)
    motifs_str = ", ".join(f"{m.name} ({m.frequency})" for m in style.motifs)

    camera_hint = {
        "living_to_kitchen": "Eye-level interior view from the living room looking through the 1985 rear-wall openings and pier toward the kitchen and garden extension.",
        "kitchen_to_dining": "Eye-level interior view from the kitchen looking toward the dining area in the faceted rear-left glazed bay and garden.",
        "dining_to_shed": "Eye-level interior view from the dining/kitchen area along the room towards the open alcove of the old shed (former 1985 shed, now the cupboard/pantry) at the party-wall end.",
        "dining_wide": "Wide eye-level interior view from just inside the garden doors of the faceted rear-left dining bay (between the slanted left extension wall and the bay's corner pier), looking back over the dining table along the slanted left wall towards the (old) storage door.",
        "dining_to_living": "Eye-level interior view from the rear dining bay looking back past the kitchen island/peninsula into the living room.",
        "living_front": "Eye-level interior view across the living room toward the sofa, rug, TV wall, and front facade window.",
        "backroom_to_street": "Eye-level interior view from the rear half of the original 1985 house looking forward through the living room to the street-facing front window.",
        "front_to_garden": "Eye-level interior view along the full depth of the house, from just inside the front facade through the living room and kitchen to the garden glazing.",
        "entrance_to_stairs": "Eye-level interior view from just inside the front door along the narrow entrance hall toward the straight aubergine-painted stair rising to the rear.",
        "hall_to_toilet": "Portrait eye-level interior view from the entrance hall looking through the open WC doorway into the compact toilet room with its wall-hung toilet on the koof, white flush plate, overhead ceiling koof at the back wall, and small hand basin (fonteintje) with brushed stainless-steel tap.",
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
        (
            "- Do NOT add, remove or move furniture: show only the items visible in the base render, in the same places;"
            " keep plain plastered walls plain (no extra windows, doors or glazing)."
        ),
        *[
            f"- {k.replace('_', ' ').upper()} (binding): {m.ai_prompt}."
            for k, m in style.materials.items()
            if m.ai_prompt
        ],
        f"- Rooms in layout: {rooms}.",
        (
            f"- Loose items the camera sees (the ONLY furniture allowed, each where image 1 shows it): "
            f"{', '.join(dict.fromkeys(visible)) or 'none'}."
            if strict and visible is not None
            else f"- Items in the plan (only those already visible in the base render may appear): {item_summary}."
        ),
        "",
        f"STYLE DIRECTION ({style.title}):",
        strip_decor(style.ai_prompt_style or style.description)
        if strict
        else (style.ai_prompt_style or style.description),
    ]
    if palette_str:
        lines.append(f"- Colour palette: {palette_str}.")
    if mat_lines:
        lines.append("- Materials: " + "; ".join(mat_lines) + ".")
    if motifs_str and not strict:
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
        # strict: this view only glimpses the side courtyard, and the garden text (bistro table, patio chairs) made
        # the model furnish the courtyard / the dining bay
        if camera_name == "dining_to_living" and ext.rear_view_description and not strict:
            ext_lines.append(f"- Side/rear glazing glimpse (actual Tirol 104 back garden): {ext.rear_view_description}")
        if ext_lines:
            lines.append("")
            lines.append("ACTUAL SITE EXTERIOR THROUGH WINDOWS (match the attached Tirol 104 site photos):")
            lines.extend(ext_lines)
    if strict:
        lines.append(
            f"- Lighting: natural Utrecht daylight ({style.lighting.preset}) through the windows and glazing of "
            f"image 1, warm {style.lighting.interior_kelvin}K light only from fittings already in image 1."
        )
    else:
        lines.append(
            f"- Lighting: natural Utrecht daylight ({style.lighting.preset}) streaming through the rear garden glazing and overhead lichtstraat, balanced with warm {style.lighting.interior_kelvin}K architectural pendant and accent lighting."
        )
    if style.ai_prompt_negative:
        neg = style.ai_prompt_negative
        if strict:
            neg = ", ".join(c for c in neg.split(", ") if not any(w in c for w in CLUTTER_INVITES))
        lines.append(f"- Avoid: {neg}.")
    if strict:
        lines += ["", NO_ADDITIONS]
    return "\n".join(lines).strip() + "\n"


def camera_exterior_photos(
    style: StyleProfile,
    camera_name: str,
    root: Path = ROOT,
    *,
    strict: bool = False,
    max_per_view: int | None = None,
) -> list[Path]:
    """Return existing site exterior photo paths relevant to `camera_name`.

    When `max_per_view` is set, cap each view direction (front / rear) separately so dual-view cameras like
    `dining_to_living` keep both views when the prompt references both (loose mode) without sending duplicate
    same-direction photos on single-view cameras.
    """
    ext = style.exterior
    if ext is None:
        return []
    groups: list[list[str]] = []
    if camera_name in REAR_FACING_CAMERAS:
        groups.append(list(ext.rear_view_photos))
    if camera_name in FRONT_FACING_CAMERAS:
        groups.append(list(ext.front_view_photos))
    if camera_name == "dining_to_living" and not strict:
        groups.append(list(ext.rear_view_photos[:1]))
    out: list[Path] = []
    for rels in groups:
        added = 0
        for rel in rels:
            p = Path(rel) if Path(rel).is_absolute() else (root / rel)
            if p.exists() and p not in out:
                out.append(p)
                added += 1
                if max_per_view is not None and added >= max_per_view:
                    break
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
