"""Style profile schema: `model/styles/<name>.json`.

A style profile captures pixel-computed colour palettes, architectural & furniture materials, Utrecht sun/interior
lighting settings, optional local GLB furniture asset bindings, recurring visual motifs, and AI mood-render prompts.
It never overrides geometry or dimensions — those live strictly in `model/plan.json` and `model/variants/*.json`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from tirol.plan import ROOT

STYLES_DIR = ROOT / "model/styles"
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

MaterialPattern = Literal[
    "solid",
    "microcement",
    "oak_plank",
    "oak_herringbone",
    "oak_veneer",
    "limewash",
    "veined_stone",
    "terrazzo",
    "boucle",
    "fluted_wood",
    "brushed_metal",
    "glass",
    "image_tile",
    "chevron",
]
SwatchRole = Literal["neutral", "wood", "accent", "metal", "foliage"]
LightingPreset = Literal["morning", "afternoon", "overcast", "evening"]
StyleStatus = Literal["starter", "owner_profile", "draft"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


def _validate_hex(v: str) -> str:
    if not HEX_RE.match(v):
        raise ValueError(f"expected #RRGGBB hex colour, got {v!r}")
    return v.upper()


def hex_to_rgb01(hex_color: str) -> tuple[float, float, float]:
    """Convert #RRGGBB (sRGB) to linear-ish 0..1 RGB tuple for Blender / Matplotlib."""
    h = _validate_hex(hex_color).lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


class ColorSwatch(_Strict):
    hex: str
    name: str
    role: SwatchRole = "neutral"
    pixel_share: float = Field(default=0.0, ge=0.0, le=1.0)
    image_count: int = Field(default=0, ge=0)
    note: str = ""

    @field_validator("hex")
    @classmethod
    def _check_hex(cls, v: str) -> str:
        return _validate_hex(v)


class MaterialSpec(_Strict):
    color: str
    secondary_color: str | None = None
    roughness: float = Field(default=0.65, ge=0.0, le=1.0)
    metallic: float = Field(default=0.0, ge=0.0, le=1.0)
    pattern: MaterialPattern = "solid"
    scale: float = Field(default=1.0, gt=0.0)
    bump_strength: float = Field(default=0.08, ge=0.0, le=1.0)
    texture: str | None = None  # image_tile: repo-relative image of one tile (one seamless repeat)
    tile_size_mm: float | None = Field(default=None, gt=0.0)  # image_tile: real-world width (x) of that tile
    # image_tile: real-world height (y) of a non-square tile (e.g. a hexagonal/kubus repeat); None = square
    tile_size_y_mm: float | None = Field(default=None, gt=0.0)
    rotation_deg: float = 0.0  # image_tile: rotate the tile grid about Z (45 = laid diagonally to the house grid)
    # image_tile: "world" = one grid through all rooms (floors); "object" = tiled in each object's own frame from its
    # centre, so it turns with the item and a round item shows the image clipped to its outline (rugs); "wall" = world
    # (x + y, z) on vertical faces (backsplash tiles)
    mapping: Literal["world", "object", "wall"] = "world"
    note: str = ""
    # Layer-2 AI mood: binding wording for this material; with `texture` the image is attached as a sample
    ai_prompt: str | None = None

    @field_validator("color")
    @classmethod
    def _check_color(cls, v: str) -> str:
        return _validate_hex(v)

    @model_validator(mode="after")
    def _check_texture(self) -> MaterialSpec:
        if self.pattern == "image_tile" and not (self.texture and self.tile_size_mm):
            raise ValueError("pattern 'image_tile' needs texture and tile_size_mm")
        if self.texture and not (ROOT / self.texture).is_file():
            raise ValueError(f"texture not found: {self.texture}")
        return self

    @field_validator("secondary_color")
    @classmethod
    def _check_secondary(cls, v: str | None) -> str | None:
        return _validate_hex(v) if v is not None else None


class LightingSpec(_Strict):
    """Daylight & interior lighting settings for Utrecht (52.06 N, 5.13 E).

    `garden_azimuth_deg` is the compass bearing of +y (the rear garden): 0 = North, 90 = East, 180 = South, 270 = West.
    Leave it out (None) to use the plan's own bearing (plan.json `site.garden_azimuth_deg` -> geometry.json `site`);
    set it only to override that, e.g. for a lighting study.
    """

    garden_azimuth_deg: float | None = Field(default=None, ge=0.0, lt=360.0)
    latitude_deg: float = 52.06
    preset: LightingPreset = "afternoon"
    interior_kelvin: int = Field(default=2800, ge=2000, le=6500)
    interior_boost: float = Field(default=1.0, ge=0.0, le=5.0)
    sun_energy: float = Field(default=3.2, ge=0.0, le=15.0)
    hdri: str | None = None  # equirectangular .hdr (repo-relative) for sky light + reflections; None = flat sky colour
    hdri_strength: float = Field(default=1.0, ge=0.0, le=10.0)
    hdri_rotation_deg: float = 0.0  # extra Z rotation of the HDRI
    note: str = ""


class AssetBinding(_Strict):
    """Maps a library item type to a local CC0 .glb asset, always scaled to the variant's exact mm dimensions."""

    glb: str
    fit_mode: Literal["exact_bbox", "fit_aspect", "fit_footprint", "fit_height"] = "exact_bbox"
    front_axis: Literal["-y", "+y", "-x", "+x"] = "-y"
    repeat: Literal["none", "auto"] = "none"  # auto: a long item (w > 1.4 d) gets round(w/d) copies along local x
    clamp_top_mm: float | None = None  # squash geometry above this height onto it (pendant cord vs ceiling)
    yaw_deg: float = 0.0  # extra rotation of the asset inside its box (e.g. turn a plant for a nicer side)
    note: str = ""


class MotifSpec(_Strict):
    name: str
    frequency: Literal["recurring", "accent", "one_off"] = "recurring"
    applies_to: list[str] = []
    note: str = ""


class ExteriorContext(_Strict):
    """Real site exterior views (front street and rear garden) for Blender backdrops and AI mood renders."""

    front_view_photos: list[str] = []
    front_view_backdrop: str | None = None
    front_view_description: str = ""
    rear_view_photos: list[str] = []
    rear_view_backdrop: str | None = None
    rear_view_description: str = ""


class StyleProfile(_Strict):
    schema_ref: str | None = Field(default=None, alias="$schema")
    name: str
    title: str
    extends: str | None = None  # parent style: its fields, with `materials` / `furniture_assets` merged per key
    status: StyleStatus = "draft"
    description: str = ""
    inspiration_dir: str | None = None
    source_images: list[str] = []
    reference_boards: dict[str, list[str]] = Field(default_factory=dict)
    exterior: ExteriorContext | None = None
    palette: list[ColorSwatch] = []
    materials: dict[str, MaterialSpec] = Field(default_factory=dict)
    lighting: LightingSpec = LightingSpec()
    furniture_assets: dict[str, AssetBinding] = Field(default_factory=dict)
    motifs: list[MotifSpec] = []
    ai_prompt_style: str = ""
    ai_prompt_negative: str = (
        "changed wall layout, missing structural pier, altered window positions, extra rooms, "
        "distorted perspective, fisheye lens, text overlays, watermarks, cluttered mess"
    )


def style_path(name_or_path: str | Path) -> Path:
    p = Path(name_or_path)
    if p.suffix == ".json" and p.exists():
        return p
    return STYLES_DIR / f"{p.stem}.json"


def load_style(name_or_path: str | Path) -> StyleProfile:
    path = style_path(name_or_path)
    if not path.exists():
        raise FileNotFoundError(f"style profile not found: {path}")
    s = StyleProfile.model_validate(resolve_style_json(path))
    if s.name != path.stem:
        raise ValueError(f"style name {s.name!r} must equal its file name {path.stem!r}")
    return s


MERGED_KEYS = ("materials", "furniture_assets", "reference_boards")


def resolve_style_json(path: Path, _seen: tuple[str, ...] = ()) -> dict:
    """Raw style JSON with its `extends` chain applied: the child's top-level fields win, and `materials`,
    `furniture_assets` and `reference_boards` merge key by key (a child material replaces the parent's whole spec).
    Mirrored in scripts/blender/build_model.py (`load_style_json`), which cannot import tirol."""
    raw = json.loads(path.read_text())
    parent_name = raw.get("extends")
    if not parent_name:
        return raw
    if parent_name in _seen or parent_name == path.stem:
        raise ValueError(f"style {path.stem!r}: circular extends via {parent_name!r}")
    parent_path = style_path(parent_name)
    if not parent_path.exists():
        raise FileNotFoundError(f"style {path.stem!r} extends missing style {parent_name!r}")
    parent = resolve_style_json(parent_path, (*_seen, path.stem))
    merged = {**parent, **raw}
    for key in MERGED_KEYS:
        merged[key] = {**parent.get(key, {}), **raw.get(key, {})}
    return merged


def list_styles() -> list[str]:
    if not STYLES_DIR.exists():
        return []
    return sorted(p.stem for p in STYLES_DIR.glob("*.json") if not p.name.endswith(".schema.json"))


def style_json_schema() -> dict:
    return StyleProfile.model_json_schema()
