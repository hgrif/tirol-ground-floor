"""Decor trials: one styled idea from the owner's boards, tried on top of a design variant (docs/tools/decor_trials.md).

`model/trials/<name>.json` names a variant and what the trial hides, recolours or adds. It never changes the variant:
the trial has its own geometry and renders in `derived/_trials/<name>/`. Library items (art, plants) go through the
normal item placement; everything else is a render-only *prop* (scripts/blender/decor_props.py).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from shapely import affinity
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from tirol.design.apply import AppliedVariant, apply_variant, load_variant, variant_geometry
from tirol.design.checks import check_variant
from tirol.design.model import CameraSpec, ItemSpec, WallPaint
from tirol.paths import DERIVED
from tirol.plan import ROOT, wall_solid

TRIALS_DIR = ROOT / "model/trials"
OUT_DIR = DERIVED / "_trials"
Hex = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")

# props that stand on the floor and block it; the rest lies on furniture, hangs on a wall or is walked over
FLOOR_PROPS = {"kidney_table", "stool", "slat_bench", "library", "toilet_bowl"}
WALL_PROPS = {"wall_panel", "mountains", "pinboard", "mirror", "curtain"}
PASSAGE = 600  # mm: smallest free gap we accept between a floor prop and the next hard thing it does not touch


class Prop(BaseModel):
    """Render-only prop: item frame (centre x / y, rotation, w x d x h, z0) + a builder `kind` and its finishes."""

    model_config = ConfigDict(extra="forbid")
    id: str
    kind: str
    x: float
    y: float
    rotation: float = 0
    w: float
    d: float
    h: float
    z0: float = 0
    color: str | None = Hex
    color2: str | None = Hex
    colors: list[str] | None = None
    surface: Literal["patchwork", "marbled", "terracotta"] | None = None
    pattern: Literal["plain", "stripe", "check", "band"] | None = None
    lean: float | None = None
    drop: float | None = None
    stripe: float | None = None
    stems: int | None = None
    h_vase: float | None = None
    phase: float | None = None
    fruit: bool | None = None
    n: int | None = None
    watt: float | None = None
    note: str = ""

    @property
    def footprint(self) -> Polygon:
        b = box(-self.w / 2, -self.d / 2, self.w / 2, self.d / 2)
        return affinity.translate(affinity.rotate(b, self.rotation, origin=(0, 0)), self.x, self.y)


class Trial(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    title: str
    variant: str
    inspiration: list[str]
    note: str = ""
    exposure: float = 0.6  # stops added to the (Cycles) picture
    render: list[str]  # camera names
    cameras: dict[str, CameraSpec] = {}  # extra cameras, next to the variant's
    hide_items: list[str] = []
    hide_lights: list[str] = []
    items_modify: dict[str, dict] = {}
    items: list[ItemSpec] = []
    walls_paint: list[WallPaint] = []
    frame_colors: dict[str, str] = {}  # opening id -> frame colour
    props: list[Prop] = []


def list_trials() -> list[str]:
    return sorted(p.stem for p in TRIALS_DIR.glob("*.json"))


def load_trial(name: str) -> Trial:
    t = Trial.model_validate_json((TRIALS_DIR / f"{name}.json").read_text(encoding="utf-8"))
    if t.name != name:
        raise ValueError(f"trial name {t.name!r} must equal its file name {name!r}")
    return t


def _need(ids, known, what: str, trial: str) -> None:
    if missing := sorted(set(ids) - set(known)):
        raise KeyError(f"{trial}: unknown {what} {missing}")


def apply_trial(t: Trial) -> AppliedVariant:
    v = load_variant(t.variant)
    known = {i.id for i in v.items}
    _need([*t.hide_items, *t.items_modify], known, "item", t.name)
    items = [
        ItemSpec.model_validate({**i.model_dump(), **t.items_modify.get(i.id, {})})
        for i in v.items
        if i.id not in t.hide_items
    ]
    return apply_variant(
        v.model_copy(update={
            "items": [*items, *t.items],
            "walls_paint": [*v.walls_paint, *t.walls_paint],
            "cameras": {**v.cameras, **t.cameras},
        })
    )  # fmt: skip


def trial_geometry(t: Trial) -> dict:
    geo = variant_geometry(apply_trial(t))
    _need(t.hide_lights, [e["id"] for e in geo.get("lighting", [])], "light", t.name)
    geo["lighting"] = [e for e in geo.get("lighting", []) if e["id"] not in t.hide_lights]
    _need(t.frame_colors, [o["id"] for o in geo["openings"]], "opening", t.name)
    for o in geo["openings"]:
        if o["id"] in t.frame_colors:
            o["frame_color"] = t.frame_colors[o["id"]]
    geo["props"] = [
        {
            **p.model_dump(exclude_none=True, exclude={"x", "y", "rotation", "note"}),
            "center": [p.x, p.y],
            "rotation_deg": p.rotation,
        }
        for p in t.props
    ]
    geo["trial"] = {"name": t.name, "title": t.title, "variant": t.variant, "exposure": t.exposure}
    return geo


def check_trial(t: Trial) -> list[str]:
    """Problems: new design errors against the plain variant, props in walls / hard items / door openings, tight gaps."""
    av = apply_trial(t)
    key = lambda f: (f.severity, f.message)
    before = {key(f) for f in check_variant(apply_variant(load_variant(t.variant))).findings}
    out = [
        f"{f.severity}: {f.message}"
        for f in check_variant(av).findings
        if f.severity in ("error", "warning") and key(f) not in before
    ]
    # openings are free floor below their head: cut them out of the walls
    geo = variant_geometry(av)
    doors = []
    for o in geo["openings"]:
        if o["z0"] <= 0:
            b = box(-o["length"] / 2, -o["depth"] / 2 - 50, o["length"] / 2, o["depth"] / 2 + 50)
            b = affinity.rotate(b, math.degrees(o["angle_rad"]), origin=(0, 0))
            doors.append((o, affinity.translate(b, *o["center"])))
    walls = [(w["id"], wall_solid(w), w["height"]) for w in av.plan.walls]
    solid = unary_union([g for _, g, _ in walls]).difference(unary_union([g for _, g in doors]))
    hard = [i for i in av.items if not i.lib.soft]
    for p in t.props:
        fp = p.footprint
        for wid, g, height in walls:
            if p.z0 < height and fp.intersection(g).area > 500 and fp.intersection(solid).area > 500:
                out.append(f"prop {p.id} is {fp.intersection(g).area / 1e6:.3f} m2 inside wall {wid}")
        if p.kind in WALL_PROPS and p.kind != "curtain" and fp.distance(solid) > 30:
            out.append(f"prop {p.id} hangs {fp.distance(solid):.0f} mm off the nearest wall")
        if p.kind not in FLOOR_PROPS:
            continue
        for i in hard:
            overlap = fp.intersection(i.footprint).area
            if overlap > 100 and p.z0 < i.z0 + i.h and i.z0 < p.z0 + p.h:
                out.append(f"prop {p.id} overlaps {i.id} ({overlap / 1e6:.3f} m2)")
        for o, g in doors:
            if o["kind"] != "window" and fp.intersects(g):
                out.append(f"prop {p.id} stands in opening {o['id']}")
        for other in [*((i.id, i.footprint) for i in hard if i.z0 < 900), *((w, g) for w, g, _ in walls)]:
            gap = fp.distance(other[1])
            if 60 < gap < PASSAGE:
                out.append(f"note: {gap:.0f} mm between {p.id} and {other[0]}")
    return out


def out_dir(name: str) -> Path:
    return OUT_DIR / name


def export_trial(t: Trial) -> Path:
    path = out_dir(t.name) / "geometry.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(trial_geometry(t), indent=1))
    return path
