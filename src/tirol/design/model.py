"""Variant format: `model/variants/<name>.json` = base plan.json + changes described as data.

A variant never copies the base geometry. It lists what is removed, added or modified, plus the furniture and
fixtures placed with library types (see `tirol.design.library`). Dimensions come from plan.json and the library,
never from a sketch photo (see docs/design_workflow.md).

Conventions (same as plan.json): mm, origin = front-left inner corner of the living room, +x towards the party
wall, +y towards the garden.

Item placement: `x, y` = centre of the item's footprint; `rotation` in degrees counter-clockwise. In the item's
own frame the width runs along local x and the depth along local y, and the **front** (the side you use it from,
where its clearance zone is) faces local **-y**. So:

    rotation   0  -> front faces -y (towards the street)
    rotation  90  -> front faces +x (towards the party wall)
    rotation 180  -> front faces +y (towards the garden)
    rotation 270  -> front faces -x (towards the end wall / extension)
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator

Zone = Literal[
    "living",
    "kitchen",
    "dining",
    "kitchen_dining",
    "bathroom",
    "wc",
    "utility",
    "storage",
    "hall",
    "circulation",
    "stair",
    "study",
    "bedroom",
    "technical",
    "other",
]
VariantStatus = Literal["example", "owner_sketch", "draft"]
Point = tuple[float, float]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class WallSpec(_Strict):
    """A new wall, same shape as a plan.json wall: face path + thickness grown to one side."""

    id: str
    name: str = ""
    path: list[Point] = Field(min_length=2)
    thickness: float = 70
    grow: Literal["left", "right"]
    height: float = 2450
    type: str = "partition"
    load_bearing: bool | str = False
    confidence: str = "design"
    source: str = "variant"


class WallModify(_Strict):
    """Change fields of an existing base-plan wall (by id), e.g. move it (`tirol op move-wall`). Only the given
    fields change."""

    id: str
    name: str | None = None
    path: list[Point] | None = Field(default=None, min_length=2)
    thickness: float | None = None
    grow: Literal["left", "right"] | None = None
    height: float | None = None
    note: str | None = None


class WallPaint(_Strict):
    """An accent colour on one face of a wall (all its segments): ``side`` = the face on the left / right of the
    wall's path direction (as ``grow``). Other faces stay the style's ``walls`` plaster (Blender styled renders,
    Pascal). Edit with `tirol op paint-wall`."""

    wall: str
    side: Literal["left", "right"]
    color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    note: str = ""

    @property
    def id(self) -> str:
        return f"{self.wall}:{self.side}"


class Swing(_Strict):
    """Door leaf swing. `into` = side of the wall's path direction the leaf opens into ('left'/'right');
    `hinge` = which end of the opening range carries the hinges ('start' = lower x/y value, 'end' = higher)."""

    into: Literal["left", "right"]
    hinge: Literal["start", "end"] = "start"


class OpeningSpec(_Strict):
    id: str
    wall: str
    kind: Literal["door", "door_pair", "sliding_door", "window", "opening"]
    x_range: tuple[float, float] | None = None
    y_range: tuple[float, float] | None = None
    segment: int | None = None
    height: float = 2300
    sill: float = 0
    swing: Swing | None = None
    # "closed": solid interior door leaf + frame + lever handles;
    # "glass": glass door leaf in slim frame + vertical pull handles (even in a solid wall); on door_pair /
    #          sliding_door: glazed garden doors (Blender + Pascal glaze every opening with leaf "glass");
    # "cabinet": flush full-height cabinet-style door panel matching adjacent wardrobe fronts;
    # "fluted_oak": oak-veneer leaf with a tall rounded-rectangle reeded (fluted) glass vision panel, oak casing,
    #               black square pull (owner reference photo 2026-12-10, hall -> living door)
    leaf: Literal["closed", "glass", "cabinet", "fluted_oak"] | None = None
    frame_color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")  # this frame only (styled renders)
    confidence: str = "design"
    note: str = ""

    @model_validator(mode="after")
    def _one_position(self) -> OpeningSpec:
        has_range = (self.x_range is not None) + (self.y_range is not None)
        if has_range > 1 or (has_range == 0 and self.segment is None):
            raise ValueError(
                f"opening {self.id}: give x_range, y_range, or segment (segment may be combined with a range)"
            )
        return self


class OpeningModify(_Strict):
    """Change fields of an existing opening (by id). Only the given fields change."""

    id: str
    kind: Literal["door", "door_pair", "sliding_door", "window", "opening"] | None = None
    x_range: tuple[float, float] | None = None
    y_range: tuple[float, float] | None = None
    height: float | None = None
    sill: float | None = None
    swing: Swing | None = None
    # "closed" | "glass" | "cabinet" | "fluted_oak" (see OpeningSpec.leaf)
    leaf: Literal["closed", "glass", "cabinet", "fluted_oak"] | None = None
    frame_color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    note: str | None = None


class RoomSpec(_Strict):
    id: str
    name_en: str
    zone: Zone
    polygon: list[Point] = Field(min_length=3)
    ceiling_height: float | None = None  # None -> inherited from the base room it lies in
    note: str = ""


class RoomModify(_Strict):
    """Change fields of an existing room (by id), e.g. give it a zone. Only the given fields change."""

    id: str
    name_en: str | None = None
    zone: Zone | None = None
    polygon: list[Point] | None = None
    ceiling_height: float | None = None
    note: str | None = None


class Feature(_Strict):
    """A point of use inside a resizable item (sink/hob/fridge in a kitchen run or island), measured as the
    offset (mm) of its centre from the item's local left end (local -x edge). ``depth`` (mm, default 0) moves it
    from the item's centre line towards its front, e.g. a hob on the 600 deep cook side of a 1200 deep island = 300."""

    role: Literal["sink", "hob", "fridge", "freezer", "oven", "oven_compact", "dishwasher", "tap"]
    offset: float
    depth: float = 0
    w: float | None = None  # module width override (mm), e.g. a 700 fridge column; default from kitchen.APPLIANCES


class BackCabinet(_Strict):
    """Base cupboards on the BACK side (local +y) of a freestanding counter (island/peninsula), back to back with the
    front (cook-side) units. ``start``/``end`` = mm from the item's local left end (as feature offsets); ``depth`` =
    carcass depth (mm) measured from the front units' back face; ``offset`` = gap (mm) between the front units' back
    face and this unit (e.g. where an enclosed pier sits behind the front row), so its back face is at
    ``offset + depth``. Worktop beyond that is open overhang (knee space). Stretches not covered get no back units."""

    start: float
    end: float
    depth: float = 600
    offset: float = 0


class PropFinish(_Strict):
    """What a render-only styling piece looks like: `kind` = the builder in scripts/blender/decor_props.py, the rest
    are its finishes. Used by `styling` items (decor part) and by the props of a decor trial (tirol.trials)."""

    kind: str = Field(pattern=r"^[a-z_]+$")
    color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    color2: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    colors: list[str] | None = None
    surface: Literal["patchwork", "marbled", "terracotta"] | None = None
    pattern: Literal["plain", "stripe", "check", "band"] | None = None
    art: str | None = Field(default=None, pattern=r"^[a-z0-9_]+/[a-z0-9_]+$")  # framed: the print behind the glass
    lean: float | None = None  # cushion: degrees leaning back
    drop: float | None = None  # throw: overhang (mm)
    stripe: float | None = None  # curtain: stripe width (mm)
    stems: int | None = None
    h_vase: float | None = None
    phase: float | None = None
    fruit: bool | None = None
    n: int | None = None
    watt: float | None = None


class ItemSpec(_Strict):
    id: str
    type: str  # key in tirol.design.library.LIBRARY
    x: float
    y: float
    rotation: float = 0
    w: float | None = None  # override the library width (only for resizable types)
    d: float | None = None
    h: float | None = None
    z0: float | None = None  # override the library mounting height (bottom above the finished floor, mm)
    room: str | None = None  # None -> detected from the position
    features: list[Feature] = []
    # islands with cupboards on both long sides: back-side units; the front units are then d - max(depth) deep
    back_cabinets: list[BackCabinet] = []
    # walls this item is built around on purpose (e.g. an island that encloses a pier): overlap with them is
    # reported as info instead of an error, and their floor-level openings do not block its clearances
    encloses: list[str] = []
    label: str | None = None
    style_tag: str | None = None  # optional style/accent tag for Blender styled mode (e.g. "accent_primary", "fluted")
    color: str | None = Field(
        default=None, pattern=r"^#[0-9A-Fa-f]{6}$"
    )  # finish colour (sRGB hex), overrides category/style colour in Blender
    # wall_art: which artwork it shows, "<set>/<piece>" in assets/art/<set>/manifest.json (image, shape, colour)
    art: str | None = Field(default=None, pattern=r"^[a-z0-9_]+/[a-z0-9_]+$")
    # Blender styled mode: model this item with assets/furniture/<asset>.glb (assets/furniture/manifest.json) instead of
    # the style's binding for its type (e.g. a different plant species per plant item)
    asset: str | None = Field(default=None, pattern=r"^[a-z0-9_]+$")
    prop: PropFinish | None = None  # `styling` items: what it is and its finishes (render only)
    note: str = ""

    @model_validator(mode="after")
    def _prop_only_on_styling(self) -> ItemSpec:
        if (self.type == "styling") != (self.prop is not None):
            raise ValueError(f"item {self.id}: `prop` goes with type 'styling', and only with it")
        return self


class FloorBuildup(_Strict):
    """Underfloor heating build-up. `milled` = pipes milled into the existing screed (no added height)."""

    system: Literal["milled", "on_screed", "new_screed"] = "milled"
    added_height_mm: float = 0  # height added on top of the current finished floor (finish included)
    finish: str = "tiles/PVC"
    finish_mm: float = 10
    note: str = ""


class CameraSpec(_Strict):
    """Eye-level camera for the Blender render (mm). Default: chosen by the Blender script."""

    location: tuple[float, float, float]
    target: tuple[float, float, float]
    lens: float = 18
    orientation: Literal["landscape", "portrait"] | None = None


class Delta(_Strict):
    """The change lists shared by a variant, a part (`model/parts/<slot>/<part>.json`) and a recipe's `tweaks`."""

    walls_remove: list[str] = []
    walls_modify: list[WallModify] = []
    walls_add: list[WallSpec] = []
    walls_paint: list[WallPaint] = []  # accent colours on single wall faces
    openings_remove: list[str] = []
    openings_add: list[OpeningSpec] = []
    openings_modify: list[OpeningModify] = []
    rooms_remove: list[str] = []
    rooms_add: list[RoomSpec] = []
    rooms_modify: list[RoomModify] = []
    items_remove: list[str] = []  # ids of base-plan items (plan.json "items", e.g. the existing WC) to drop
    items: list[ItemSpec] = []

    def is_empty(self) -> bool:
        return not any(getattr(self, k) for k in DELTA_FIELDS)


class Part(Delta):
    """One choice for one slot (docs/pascal_plan.md §2b). Same change lists as a variant, plus how it combines."""

    schema_ref: str | None = Field(default=None, alias="$schema")
    description: str = ""  # one or two lines: what this choice is (history goes to git, not here)
    requires: list[str] = []  # "slot:part" that must be in the same recipe (the only way to refer to its ids)
    conflicts: list[str] = []  # "slot:part" known not to work with this part
    structural_notes: list[str] = []


class Variant(Delta):
    """A design option. Either monolithic (its own change lists) or a **recipe**: `parts` picks one part per slot
    and `tweaks` is a normal delta applied last. `load_variant` composes a recipe into the flat form."""

    schema_ref: str | None = Field(default=None, alias="$schema")  # editor hint, e.g. "variant.schema.json"
    name: str
    title: str
    status: VariantStatus
    description: str = ""
    base: str = "model/plan.json"
    source_sketch: str | None = None  # e.g. data/schetsen/2027-01-sketch-1.jpg
    assumptions: list[str] = []
    structural_notes: list[str] = []
    parts: dict[str, str] = {}  # slot -> part name (model/parts/<slot>/<part>.json)
    tweaks: Delta | None = None
    # set by `parts.compose`: (kind, id) -> "slot/part" | "tweaks" that owns the node (not serialised)
    _part_owner: dict[tuple[str, str], str] = PrivateAttr(default_factory=dict)

    floor_buildup: FloorBuildup = FloorBuildup()
    camera: CameraSpec | None = None
    cameras: dict[str, CameraSpec] = {}  # optional named eye-level cameras for multi-view Blender renders

    @model_validator(mode="after")
    def _status_label(self) -> Variant:
        if self.parts and not self.is_empty():
            raise ValueError("a recipe (with `parts`) keeps its own changes in `tweaks`, not in the top-level lists")
        if self.status == "example" and "example" not in self.title.lower():
            raise ValueError("example variants must say 'EXAMPLE' in their title (they are not the owner's design)")
        return self


DELTA_FIELDS: tuple[str, ...] = tuple(Delta.model_fields)


def json_schema() -> dict:
    return Variant.model_json_schema()


def part_json_schema() -> dict:
    return Part.model_json_schema()
