"""Decor trials: one styled idea from the owner's boards, tried on top of a design variant (docs/tools/decor_trials.md).

`model/trials/<name>.json` names a variant and what the trial hides, recolours or adds. It never changes the variant:
the trial has its own geometry and renders in `derived/_trials/<name>/`. Library items (art, plants) go through the
normal item placement; everything else is a render-only *prop* (scripts/blender/decor_props.py).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from shapely import affinity
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from tirol.design.apply import AppliedVariant, apply_variant, load_variant, variant_geometry
from tirol.design.checks import check_variant
from tirol.design.model import CameraSpec, ItemSpec, PropFinish, WallPaint
from tirol.paths import DERIVED
from tirol.plan import ROOT, wall_solid

TRIALS_DIR = ROOT / "model/trials"
OUT_DIR = DERIVED / "_trials"

# props that stand on the floor and block it; the rest lies on furniture, hangs on a wall or is walked over
FLOOR_PROPS = {"kidney_table", "stool", "slat_bench", "library", "toilet_bowl", "fig_tree", "lanterns"}
WALL_PROPS = {"wall_panel", "mountains", "pinboard", "mirror", "curtain", "framed"}
BEHIND = 60  # mm: wall looked for behind a hung piece
PASSAGE = 600  # mm: smallest free gap we accept between a floor prop and the next hard thing it does not touch


class Prop(PropFinish):
    """Render-only prop: item frame (centre x / y, rotation, w x d x h, z0) + a builder `kind` and its finishes."""

    id: str
    x: float
    y: float
    rotation: float = 0
    w: float
    d: float
    h: float
    z0: float = 0
    note: str = ""

    @property
    def footprint(self) -> Polygon:
        if self.kind == "rug_round":
            b = affinity.scale(Point(0, 0).buffer(1, quad_segs=32), self.w / 2, self.d / 2, origin=(0, 0))
        else:
            b = box(-self.w / 2, -self.d / 2, self.w / 2, self.d / 2)
        return affinity.translate(affinity.rotate(b, self.rotation, origin=(0, 0)), self.x, self.y)


class Trial(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    title: str
    variant: str
    inspiration: list[str]
    adopted: bool = False  # now part of its option (decor part): kept for the record, no longer checked or rendered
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
    if not t.adopted:  # what an adopted trial hid may be gone from its option by now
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
    if not t.adopted:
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


def wall_support(it, walls: list[tuple], openings: list[tuple]) -> float:
    """Share (0..1) of a wall-hung piece's width that has solid wall right behind it over its whole height: openings
    (doors, windows) at the piece's height count as holes, and so does a piece sticking out past a wall's end."""
    if it.w <= 0:
        return 0.0
    strip = box(-it.w / 2, it.d / 2 + 20, it.w / 2, it.d / 2 + BEHIND)  # 20: paint, tiles or a slight gap
    strip = affinity.translate(affinity.rotate(strip, it.rotation, origin=(0, 0)), it.x, it.y)
    solid = unary_union([g for _, g, height in walls if height >= it.z0 + it.h])
    holes = [g for o, g in openings if o["z0"] < it.z0 + it.h and o["z1"] > it.z0]
    behind = strip.intersection(solid.difference(unary_union(holes)))
    return behind.area / strip.area


def check_wall_art(t: Trial, av: AppliedVariant, walls: list[tuple], openings: list[tuple]) -> list[str]:
    """Art, mirrors and frames hang fully on solid wall and clear of each other."""
    hung = [p for p in t.props if p.kind in {"framed", "mirror", "pinboard"}]
    hung += [
        Prop(id=i.id, kind="framed", x=i.spec.x, y=i.spec.y, rotation=i.spec.rotation, w=i.w, d=i.d, h=i.h, z0=i.z0)
        for i in av.items
        if i.lib.key == "wall_art"
    ]
    out = []
    for n, p in enumerate(hung):
        if (share := wall_support(p, walls, openings)) < 0.98:
            out.append(f"{p.id} has solid wall behind only {share:.0%} of it (door, window or wall end)")
        for q in hung[n + 1 :]:
            if p.z0 < q.z0 + q.h and q.z0 < p.z0 + p.h and p.footprint.intersects(q.footprint):
                out.append(f"{p.id} and {q.id} hang over each other")
    return out


def check_rugs(t: Trial, av: AppliedVariant) -> list[str]:
    """No rug lies on another one."""
    rugs = [(p.id, p.footprint) for p in t.props if p.kind in {"rug", "shag_rug", "rug_round"}]
    rugs += [(i.id, i.footprint) for i in av.items if i.lib.key.startswith("rug")]
    return [
        f"rugs {a} and {b} overlap ({fa.intersection(fb).area / 1e6:.2f} m2)"
        for n, (a, fa) in enumerate(rugs)
        for b, fb in rugs[n + 1 :]
        if fa.intersection(fb).area > 1e4
    ]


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
    openings = []
    for o in geo["openings"]:
        b = box(-o["length"] / 2, -o["depth"] / 2 - 50, o["length"] / 2, o["depth"] / 2 + 50)
        b = affinity.rotate(b, math.degrees(o["angle_rad"]), origin=(0, 0))
        openings.append((o, affinity.translate(b, *o["center"])))
    doors = [(o, g) for o, g in openings if o["z0"] <= 0]
    wall_of = {o["id"]: o["wall"] for o in av.plan.openings}
    openings_by_wall: dict[str, list[tuple]] = {}
    for o, og in openings:
        openings_by_wall.setdefault(wall_of.get(o["id"], ""), []).append((o, og))
    walls = [(w["id"], wall_solid(w), w["height"]) for w in av.plan.walls]
    solid = unary_union([g for _, g, _ in walls]).difference(unary_union([g for _, g in doors]))
    out += check_wall_art(t, av, walls, openings) + check_rugs(t, av)
    hard = [i for i in av.items if not i.lib.soft]
    for p in t.props:
        fp = p.footprint
        p_z0, p_z1 = p.z0, p.z0 + p.h
        for wid, g, height in walls:
            if p_z0 >= height:
                continue
            holes = [og for o, og in openings_by_wall.get(wid, ()) if o["z0"] < p_z1 and o["z1"] > p_z0]
            g_solid = g.difference(unary_union(holes)) if holes else g
            ov = fp.intersection(g_solid).area
            if ov > 500:
                out.append(f"prop {p.id} is {ov / 1e6:.3f} m2 inside wall {wid}")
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
