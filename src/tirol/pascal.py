"""Export a plan (base or design variant) to a Pascal Editor scene graph (spike) for interactive editing.

Pascal (https://github.com/pascalorg/editor, MIT; run locally with ``npx @pascal-app/cli editor``) loads a
``{ nodes: {id: node}, rootNodeIds: [...] }`` JSON file through *Load Build*. This writes one such file per
plan (``derived/<plan>/pascal/scene.json``), checked against the zod schemas of ``@pascal-app/core``
``PASCAL_CORE_VERSION`` (``scripts/pascal/validate_scene.mjs``):

- site -> building -> level (floor-to-floor height) -> walls / zones / ceilings / items / cabinet runs;
- walls: one centred wall per path segment on the wall's centreline (face path shifted half the thickness to the
  ``grow`` side), free ends snapped onto the centreline of the wall they run into so Pascal sees
  every corner and tee as joined (``wall_lines``); the faces still land where plan.json has them; ends still loose
  after that are joined to a wall within reach (``_close_loose_ends``); short load-bearing pillars become columns;
- openings: ``door`` / ``window`` children of the wall segment they sit on (passages = door with
  ``openingKind: 'opening'``), ``position`` = centre in wall-local metres from the segment start;
- rooms: ``zone`` (polygon, name, ``ceilingHeight``) + a ``ceiling`` at the room's ceiling height + a floor ``slab``
  (top = finished floor, overlapping rooms cut so each spot has one slab);
- site: ``northRotation`` from plan.json ``site.garden_azimuth_deg`` (``north_rotation``) for Pascal's sun / compass;
- kitchen items: real ``cabinet`` runs (base / tall / wall tier) with ``cabinet-module`` children laid out from the
  item's ``features`` (sink, hob, dishwasher, oven, fridge, ...), so modules can be swapped, resized and raised;
- furniture: catalogue ``item`` nodes (Pascal's own models) scaled to our width / height / depth; items with our own
  model (``OWN_GLBS``, assets/furniture/<key>.glb) reference it as ``artifact://<sha256>`` (uploaded by
  ``pascal_live.push``); built-in storage without a catalogue match becomes a one-module cabinet run (a parametric box);
- hosted items: pendants hang from the ceiling of their room (catalogue ``ceiling-lamp``, child of the ``ceiling``),
  wall art and the wall TV sit on the nearest wall face (catalogue ``picture`` / own flat-panel GLB, ``WALL_GLBS``,
  child of the ``wall`` segment, wall-local position).

Coordinates: Pascal is metres, y up, floor plane ``[x, z]``; a top view shows +x right and +z *down*. Plan mm
``(x, y)`` map to ``[x / 1000, -y / 1000]`` so the plan is not mirrored: street at the bottom, garden at the top, as
in our plan PNGs. That flip swaps handedness, so a plan rotation ``r`` (counter-clockwise, front = local -y)
becomes the yaw ``+r`` (Pascal fronts face local +z). Every node is named ``<plan id> · <name>`` and carries
``metadata.tirol_id`` (+ ``confidence`` / ``source``) for the planned import-back step.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon

from tirol.design.kitchen import (
    FREESTANDING_RUNS,
    RUN_TIERS,
    SINGLE_UNITS,
    expand,
    kitchen_tier,
    layout_modules,
    module_label,
    roles_for,
)
from tirol.paths import outputs
from tirol.plan import Plan, footprint
from tirol.stair import is_stair, stair_layout

PASCAL_CORE_VERSION = "1.1.6"  # @pascal-app/core / @pascal-app/cli the output was validated against
GENERATOR = "tirol.pascal"
DEFAULT_STYLE = "tirol_main"  # model/styles/<name>.json: wall + joinery colours (same profile as the styled renders)

# ---------------------------------------------------------------- coordinates


def m(v_mm: float) -> float:
    """mm -> metres, rounded to 0.1 mm so the output is stable."""
    return round(v_mm / 1000.0, 4) + 0.0  # + 0.0 turns -0.0 into 0.0


def centreline(path: list[list[float]], thickness: float, grow: str) -> list[tuple[float, float]]:
    """Wall face path shifted half the thickness to the grow side, with mitred corners."""
    d = thickness / 2 * (1 if grow == "left" else -1)
    pts = [tuple(map(float, p)) for p in path]
    normals = []  # left normal of each segment
    for (x1, y1), (x2, y2) in itertools.pairwise(pts):
        length = math.hypot(x2 - x1, y2 - y1)
        normals.append((-(y2 - y1) / length, (x2 - x1) / length))
    out = []
    for i, (x, y) in enumerate(pts):
        if i == 0:
            nx, ny = normals[0]
        elif i == len(pts) - 1:
            nx, ny = normals[-1]
        else:  # mitre: bisector of the two normals, scaled so both faces stay at distance d
            (ax, ay), (bx, by) = normals[i - 1], normals[i]
            mx, my = ax + bx, ay + by
            denom = 1 + ax * bx + ay * by
            if denom < 1e-6:  # 180° turn: no sensible mitre
                nx, ny = ax, ay
            else:
                nx, ny = mx / denom, my / denom
        out.append((x + nx * d, y + ny * d))
    return out


def to_pascal(x: float, y: float) -> list[float]:
    """Plan mm (y towards the garden) -> Pascal floor-plane metres [x, z] (z towards the street)."""
    return [m(x), m(-y)]


def yaw(rotation_deg: float) -> float:
    """Plan rotation (deg, CCW, front = local -y) -> Pascal yaw about +y (rad, front = local +z)."""
    return round(math.radians(rotation_deg) % (2 * math.pi), 6)


def local_to_pascal(position: list[float], yaw_rad: float, lx: float, lz: float) -> list[float]:
    """Pascal's own ``runLocalToPlan`` (three.js rotation.y) on the floor plane: run-local [x, z] -> level [x, z]."""
    c, s = math.cos(yaw_rad), math.sin(yaw_rad)
    return [position[0] + lx * c + lz * s, position[2] - lx * s + lz * c]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def nid(prefix: str, *parts: str) -> str:
    """Stable Pascal id ``<prefix>_<slug>`` (Pascal ids are ``<type>_<anything>``)."""
    return f"{prefix}_{'-'.join(slug(p) for p in parts if p)}"


def _meta(tirol_id: str, confidence: str | None = None, source: str | None = None, **extra) -> dict:
    out = {"tirol_id": tirol_id}
    if confidence:
        out["confidence"] = confidence
    if source:
        out["source"] = source
    out.update({k: v for k, v in extra.items() if v is not None})
    return out


# ---------------------------------------------------------------- scene builder


@dataclass
class Scene:
    nodes: dict
    level_id: str
    artifacts: dict = field(default_factory=dict)  # sha256 -> repo-relative path of an own GLB used by an item
    materials: dict = field(default_factory=dict)  # scene materials (exact native finishes), the graph's `materials`

    def add(self, node: dict, parent: str | None) -> str:
        node.setdefault("object", "node")
        node.setdefault("visible", True)
        node["parentId"] = parent
        node.setdefault("metadata", {})
        if node["id"] in self.nodes:
            raise ValueError(f"duplicate Pascal id {node['id']}")
        self.nodes[node["id"]] = node
        if parent is not None:
            self.nodes[parent].setdefault("children", []).append(node["id"])
        return node["id"]


def _name(tirol_id: str, name: str | None) -> str:
    return f"{tirol_id} · {name}" if name else tirol_id


# ---------------------------------------------------------------- walls + openings


def opening_segment(plan: Plan, o: dict) -> tuple[int, float, float]:
    """(segment index, centre distance from the segment start, width) in mm; mirrors ``export.opening_boxes``."""
    pts = plan.wall(o["wall"])["path"]
    if "segment" in o and "x_range" not in o and "y_range" not in o:
        i = o["segment"]
        seg_len = math.dist(pts[i], pts[i + 1])
        margin = min(150, seg_len * 0.1)
        return i, seg_len / 2, seg_len - 2 * margin
    key, axis = ("x_range", 0) if "x_range" in o else ("y_range", 1)
    a, b = o[key]
    mid = (a + b) / 2
    for i, (p, q) in enumerate(itertools.pairwise(pts)):
        if "segment" in o and i != o["segment"]:
            continue
        if p[1 - axis] == q[1 - axis] and min(p[axis], q[axis]) <= mid <= max(p[axis], q[axis]):
            return i, abs(mid - p[axis]), b - a
    raise ValueError(f"opening {o['id']}: no axis-aligned segment of {o['wall']} spans {key}={o[key]}")


def _segment_wall_id(w: dict, i: int) -> str:
    return nid("wall", w["id"], f"s{i}") if len(w["path"]) > 2 else nid("wall", w["id"])


JOIN_TOUCH_MM = 30.0  # a wall end whose cap lies this close to another wall's body runs into it (Pascal: <3 cm = joint)
JOIN_MIN_SIN = math.sin(math.radians(10))  # flatter than this the two walls continue each other: no join point


@dataclass
class WallLine:
    """One exported wall segment on its centreline, plan mm."""

    wall: dict
    i: int
    start: tuple[float, float]
    end: tuple[float, float]
    unsnapped: bool = False  # ends left as drawn: snapping would collapse or flip this (short) wall, e.g. a pillar

    @property
    def shift(self) -> float:
        """How far the start lies ahead of the face-path vertex along the wall (mitre at a bend, or a snapped end):
        subtract it from a distance measured along the face path."""
        (fx, fy), (qx, qy) = self.wall["path"][self.i], self.wall["path"][self.i + 1]
        length = math.hypot(qx - fx, qy - fy)
        return ((self.start[0] - fx) * (qx - fx) + (self.start[1] - fy) * (qy - fy)) / length


def _body(p, q, t: float) -> Polygon:
    return LineString([p, q]).buffer(t / 2, cap_style="flat")


def _stretch(p, q, d: float):
    """The segment p -> q lengthened by ``d`` at both ends."""
    length = math.dist(p, q)
    ux, uy = (q[0] - p[0]) / length, (q[1] - p[1]) / length
    return (p[0] - ux * d, p[1] - uy * d), (q[0] + ux * d, q[1] + uy * d)


def is_pillar(w: dict) -> bool:
    """A short load-bearing block (a structural end pillar): exported as a Pascal column, not as a wall, because a
    wall shorter than the walls around it cannot share their joints (it would overlap them in line)."""
    return len(w["path"]) == 2 and w.get("load_bearing") is True and math.dist(*w["path"]) <= 2 * w["thickness"]


def wall_lines(plan: Plan) -> list[WallLine]:
    """Wall segments on their centrelines, free ends snapped onto the centreline of the wall they run into.

    Pascal joins walls by their reference lines: two ends within 8 cm of each other, or an end on another wall's
    line (a tee). Our walls are face paths that meet face to face, so their lines miss each other by up to a wall
    thickness ("wall ends aren't joined"). Each end that touches another wall's body is moved along its own line to
    where it crosses that wall's centreline: an L corner then shares one point (both ends move there), a T ends on
    the through wall's line. Bends inside one wall are already mitred by ``centreline``. Parallel continuations
    (two walls in line) are left to ``_close_loose_ends``, which joins every end Pascal would still see as loose.
    Pillars (``is_pillar``) are not walls here.
    """
    walls = [w for w in plan.walls if not is_pillar(w)]
    lines: list[WallLine] = []
    for w in walls:
        cl = centreline(w["path"], w["thickness"], w["grow"])
        lines += [WallLine(w, i, cl[i], cl[i + 1]) for i in range(len(cl) - 1)]
    t_max = max(w["thickness"] for w in walls)
    # bodies stretched a wall thickness past both ends: two walls whose ends meet diagonally at an L corner
    # (the slanted extension wall) count as touching too
    bodies = [_body(*_stretch(ln.start, ln.end, t_max), ln.wall["thickness"]) for ln in lines]
    real_bodies = [_body(ln.start, ln.end, ln.wall["thickness"]) for ln in lines]
    n_seg = {id(w): len(w["path"]) - 1 for w in walls}
    snapped: list[tuple[WallLine, str, tuple[float, float]]] = []
    for ln in lines:
        t = ln.wall["thickness"]
        dx, dy = ln.end[0] - ln.start[0], ln.end[1] - ln.start[1]
        length = math.hypot(dx, dy)
        ux, uy = dx / length, dy / length
        ends = []
        if ln.i == 0:
            ends.append(("start", ln.start))
        if ln.i == n_seg[id(ln.wall)] - 1:
            ends.append(("end", ln.end))
        for which, e in ends:
            reach_in = min(length / 2, 2 * t_max)
            cap = LineString([(e[0] - uy * t / 2, e[1] + ux * t / 2), (e[0] + uy * t / 2, e[1] - ux * t / 2)])
            best = None
            for other, body, real in zip(lines, bodies, real_bodies, strict=True):
                if other.wall is ln.wall:
                    continue
                # the end's cap touches the body, or the wall runs on through it (an overshooting end)
                tip = LineString([(e[0] - ux * reach_in, e[1] - uy * reach_in), e])
                d = min(cap.distance(body), tip.distance(body) + JOIN_TOUCH_MM / 2)
                if d > JOIN_TOUCH_MM:
                    continue
                ox, oy = other.end[0] - other.start[0], other.end[1] - other.start[1]
                olen = math.hypot(ox, oy)
                cross = (ux * oy - uy * ox) / olen
                if abs(cross) < JOIN_MIN_SIN:
                    continue
                # crossing of this wall's line with the other's centreline, as a distance along this wall from e
                s = ((other.start[0] - e[0]) * oy - (other.start[1] - e[1]) * ox) / (ux * oy - uy * ox)
                reach = (max(t, other.wall["thickness"]) / abs(cross)) + JOIN_TOUCH_MM
                if abs(s) > reach:
                    continue
                # a wall the end really touches wins over one it only meets past that wall's end
                key = (cap.distance(real) > JOIN_TOUCH_MM and tip.distance(real) > 0, d, abs(s))
                if best is None or key < best[0]:
                    best = (key, (e[0] + ux * s, e[1] + uy * s))
            if best is not None:
                snapped.append((ln, which, best[1]))
    moved: dict[int, dict[str, tuple[float, float]]] = {}
    for ln, which, p in snapped:
        moved.setdefault(id(ln), {})[which] = p
    for ln in lines:
        m_ = moved.get(id(ln))
        if not m_:
            continue
        start, end = m_.get("start", ln.start), m_.get("end", ln.end)
        # a short wall (a pillar) can have both ends snapped onto the same crossing line, or past each other:
        # keep it as drawn rather than collapse or flip it
        dot = (end[0] - start[0]) * (ln.end[0] - ln.start[0]) + (end[1] - start[1]) * (ln.end[1] - ln.start[1])
        if math.dist(start, end) < JOIN_TOUCH_MM or dot <= 0:
            ln.unsnapped = True
            continue
        ln.start, ln.end = start, end
    _close_loose_ends(lines, n_seg)
    return lines


PASCAL_JOIN_MM = 1.0  # core systems/wall/wall-mitering: ends on one 1 mm grid key, or an end within 1 mm of a wall
WELD_MM = 30.0  # two loose ends this close become one joint
EXTEND_MM = 150.0  # a loose end on another wall's line, this far past that wall's free end: that wall is lengthened
GAP_MM = 100.0  # a loose end whose face stops this short of another wall: lengthened along its own line onto it


def _ends(lines: list[WallLine], n_seg: dict) -> list[tuple[WallLine, str]]:
    """The free (path) ends: bends inside one wall are joined by construction."""
    out = []
    for ln in lines:
        if ln.i == 0:
            out.append((ln, "start"))
        if ln.i == n_seg[id(ln.wall)] - 1:
            out.append((ln, "end"))
    return out


def _outward(ln: WallLine, which: str) -> tuple[float, float]:
    """Unit vector pointing out of the wall at that end."""
    p, q = (ln.end, ln.start) if which == "start" else (ln.start, ln.end)
    d = math.dist(p, q)
    return (q[0] - p[0]) / d, (q[1] - p[1]) / d


def _on_interior(p, ln: WallLine) -> bool:
    (sx, sy), (ex, ey) = ln.start, ln.end
    vx, vy = ex - sx, ey - sy
    length = math.hypot(vx, vy)
    t = ((p[0] - sx) * vx + (p[1] - sy) * vy) / length
    return PASCAL_JOIN_MM < t < length - PASCAL_JOIN_MM and abs((p[0] - sx) * vy - (p[1] - sy) * vx) / length < 0.5


def is_joined(p, ln: WallLine, lines: list[WallLine]) -> bool:
    """Pascal mitres this end with another wall: it shares that wall's end point, or it sits on that wall's line."""
    for o in lines:
        if o is ln or o.wall is ln.wall and o.i in (ln.i - 1, ln.i + 1):
            continue
        if math.dist(p, o.start) < PASCAL_JOIN_MM / 2 or math.dist(p, o.end) < PASCAL_JOIN_MM / 2:
            return True
        if _on_interior(p, o):
            return True
    return False


def _set(ln: WallLine, which: str, p) -> bool:
    """Move one end, unless that would collapse or flip the segment."""
    start, end = (p, ln.end) if which == "start" else (ln.start, p)
    dot = (end[0] - start[0]) * (ln.end[0] - ln.start[0]) + (end[1] - start[1]) * (ln.end[1] - ln.start[1])
    if math.dist(start, end) < JOIN_TOUCH_MM or dot <= 0:
        return False
    ln.start, ln.end = start, end
    return True


def _close_loose_ends(lines: list[WallLine], n_seg: dict) -> None:
    """Join every free end Pascal would still see as loose (``is_joined``) to the wall next to it, if there is one:

    1. the end lies on another wall's line just past that wall's free end (two walls in line, or a thinner wall
       running on past a corner): that wall is lengthened to the end, so the ends meet and whatever was joined at
       the old end becomes a tee on it;
    2. another loose end lies within ``WELD_MM``: the end moves onto it (a slight skew, at most a few mm/m);
    3. the end stops short of another wall: lengthened along its own line onto that wall's centreline.

    An end with no wall in reach stays loose (a wall against the stair or a cabinet, which are not walls in Pascal).
    """
    ends = _ends(lines, n_seg)
    for ln, which in ends:
        e = getattr(ln, which)
        if ln.unsnapped or is_joined(e, ln, lines):
            continue
        best = None  # 1. lengthen the wall whose line it continues
        for o, ow in ends:
            if o.wall is ln.wall:
                continue
            q, (vx, vy) = getattr(o, ow), _outward(o, ow)
            along = (e[0] - q[0]) * vx + (e[1] - q[1]) * vy
            perp = abs((e[0] - q[0]) * vy - (e[1] - q[1]) * vx)
            other_end = ln.end if which == "start" else ln.start
            lx, ly = _outward(ln, which)
            parallel = abs(lx * vy - ly * vx) < JOIN_MIN_SIN
            if parallel and (other_end[0] - q[0]) * vx + (other_end[1] - q[1]) * vy <= along:
                continue  # its own wall runs back over that end (already continues it in line, e.g. the hall stub)
            if perp <= 2 and 0 < along <= EXTEND_MM and (best is None or along < best[0]):
                best = (along, o, ow, (q[0] + vx * along, q[1] + vy * along))
        if best is not None:
            _, o, ow, p = best
            if _set(o, ow, p) and _set(ln, which, p):
                continue
        near = [  # 2. weld onto a nearby loose end
            (math.dist(e, getattr(o, ow)), getattr(o, ow))
            for o, ow in ends
            if o.wall is not ln.wall and 0 < math.dist(e, getattr(o, ow)) <= WELD_MM
        ]
        if near and _set(ln, which, min(near)[1]):
            continue
        ux, uy = _outward(ln, which)  # 3. lengthen onto the wall ahead
        best = None
        for o in lines:
            if o.wall is ln.wall:
                continue
            (sx, sy), (ex, ey) = o.start, o.end
            ox, oy = ex - sx, ey - sy
            olen = math.hypot(ox, oy)
            cross = (ux * oy - uy * ox) / olen
            if abs(cross) < JOIN_MIN_SIN:
                continue
            s = ((sx - e[0]) * oy - (sy - e[1]) * ox) / (ux * oy - uy * ox)  # along ln to o's centreline
            gap = s - o.wall["thickness"] / 2 / abs(cross)  # face to face
            p = (e[0] + ux * s, e[1] + uy * s)
            t = ((p[0] - sx) * ox + (p[1] - sy) * oy) / olen
            if s <= 0 or gap > GAP_MM or not -PASCAL_JOIN_MM <= t <= olen + PASCAL_JOIN_MM:
                continue
            if t < PASCAL_JOIN_MM or t > olen - PASCAL_JOIN_MM:  # onto that wall's end: share the point exactly
                p = o.start if t < PASCAL_JOIN_MM else o.end
            if best is None or s < best[0]:
                best = (s, p)
        if best is not None:
            _set(ln, which, best[1])
    # ends that coincide up to float noise get one point, so they land on the same Pascal 1 mm key
    pts = [(ln, w, getattr(ln, w)) for ln, w in ends]
    for k, (ln, w, p) in enumerate(pts):
        for ln2, w2, p2 in pts[:k]:
            if 0 < math.dist(getattr(ln, w), getattr(ln2, w2)) < PASCAL_JOIN_MM:
                setattr(ln, w, getattr(ln2, w2))
                break


@dataclass(frozen=True)
class Finish:
    """Surface colours of the export, from a style profile (``model/styles/<style>.json``): the same materials the
    styled Blender renders use (docs/tools/pascal_editor.md, Finishes)."""

    style: str
    wall: str  # interior wall faces: materials.walls.color (plaster)
    joinery: str  # window + door frames, casings, sills, door leaves: materials.window_frames.color
    mats: dict = field(default_factory=dict)  # style material -> "#rrggbb" (lower case), every material of the style
    secondary: dict = field(default_factory=dict)  # style material -> its secondary_color, where it has one
    floor: str = ""  # floor slabs: a Pascal library parquet (textured) nearest to materials.floor.color, else the hex
    metal: dict = field(default_factory=dict)  # style material -> (roughness, metallic) where metallic > 0 (RVS)

    @classmethod
    def from_style(cls, style: str = DEFAULT_STYLE) -> Finish:
        from tirol.style.model import load_style

        mats = load_style(style).materials
        missing = [k for k in ("walls", "window_frames") if k not in mats]
        if missing:
            raise ValueError(f"style {style!r} has no materials {missing}: needed for the Pascal wall / frame colours")
        colours = {k: v.color.lower() for k, v in mats.items()}
        secondary = {k: v.secondary_color.lower() for k, v in mats.items() if getattr(v, "secondary_color", None)}
        floor = colours.get("floor", "")
        metal = {k: (v.roughness, v.metallic) for k, v in mats.items() if v.metallic > 0}
        return cls(style, colours["walls"], colours["window_frames"], colours, secondary,
                   library_parquet(floor) if floor else "", metal)  # fmt: skip

    def get(self, material: str, fallback: str) -> str:
        return self.mats.get(material) or self.mats.get(fallback) or self.wall

    def ref(self, scene: Scene, material: str, fallback: str) -> str:
        """Slot value for a style material: its hex, or for a metal (brushed RVS) a scene material with the style's
        roughness / metalness (``scene:<id>``, registered in ``scene.materials``), so it reads as steel."""
        colour = self.get(material, fallback)
        if material not in self.metal:
            return colour
        rough, metal = self.metal[material]
        mid = f"mat_tirol_{slug(material).replace('-', '_')}"
        scene.materials[mid] = {"id": mid, "name": f"{material} ({self.style})", "material": {"properties": {
            "color": colour, "roughness": rough, "metalness": metal, "opacity": 1, "transparent": False,
            "side": "front"}}}  # fmt: skip
        return f"scene:{mid}"


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


FLOOR_LIBRARY_MAX_DIST = 40  # RGB distance: a library parquet further than this from the style colour is not used


def library_parquet(colour: str) -> str:
    """``library:<id>`` of the Pascal parquet (textured, `pascal_materials.json`) closest to ``colour``, or the hex
    itself when none is close (a parquet texture reads like the styled renders' Versailles oak far better than a flat
    colour)."""
    from tirol.pascal_paint import library

    best = min(
        ((math.dist(_rgb(v["color"]), _rgb(colour)), k) for k, v in library().items() if "parquet" in k),
        default=None,
    )
    return f"library:{best[1]}" if best and best[0] <= FLOOR_LIBRARY_MAX_DIST else colour


def glazed(o: dict) -> bool:
    """A glass door: the opening's ``leaf`` is ``"glass"`` or ``"fluted_oak"`` (an oak leaf with a reeded glass panel;
    plan / variant data, the Blender build reads the same)."""
    return o["kind"] in ("door", "door_pair", "sliding_door") and o.get("leaf") in ("glass", "fluted_oak")


def glass_segments() -> list[dict]:
    """Pascal door ``segments``: one full-height glass pane in each leaf (a French pair repeats it per leaf)."""
    return [{"type": "glass", "heightRatio": 1, "columnRatios": [1], "dividerThickness": 0.03,
             "panelDepth": 0.01, "panelInset": 0.04}]  # fmt: skip


GLASS_DOOR_STILE = 0.07  # m: slim stiles / rails around a glass pane (Pascal's panelled default is 0.11)
FLUTED_OAK_STILE = 0.13  # m: wide oak margins around the fluted panel of a "fluted_oak" leaf
FLUTED_OAK_COLOUR = "#b9824f"  # oak veneer of a "fluted_oak" door leaf, frame and casing
INTERIOR_PROBE = 100.0  # mm beyond a wall face where we look whether that side is inside the house


def wall_sides(ln: WallLine, house: Polygon) -> tuple[str, str]:
    """Pascal ``(frontSide, backSide)`` of an exported wall: ``interior`` where the space beyond that face lies inside
    the house footprint, else ``exterior``. Pascal's front (face ``a``) is the +normal side, normal (-dz, dx) of
    start -> end on its floor plane; with z = -y that is the right-hand side of the plan direction."""
    (sx, sy), (ex, ey) = ln.start, ln.end
    length = math.hypot(ex - sx, ey - sy)
    rx, ry = (ey - sy) / length, -(ex - sx) / length  # right-hand normal in plan mm
    reach = ln.wall["thickness"] / 2 + INTERIOR_PROBE

    def side(sign: int) -> str:
        probes = [(sx + (ex - sx) * f + sign * rx * reach, sy + (ey - sy) * f + sign * ry * reach)
                  for f in (0.25, 0.5, 0.75)]  # fmt: skip
        return "interior" if any(house.contains(Point(p)) for p in probes) else "exterior"

    return side(1), side(-1)


PLAN_SIDE_FACE = {"right": "a", "left": "b"}  # Pascal face a = the right-hand side of the plan direction


def wall_finish(ln: WallLine, house: Polygon, finish: Finish) -> dict:
    """Plaster colour on every interior face (slot ``a`` / ``b``); exterior faces keep Pascal's exterior finish.
    An accent (variant ``walls_paint`` -> the wall's ``paint`` {side: hex}) paints that face, interior or not."""
    front, back = wall_sides(ln, house)
    slots = {face: finish.wall for face, s in (("a", front), ("b", back)) if s == "interior"}
    for side, colour in (ln.wall.get("paint") or {}).items():
        slots[PLAN_SIDE_FACE[side]] = colour.lower()
    return {"frontSide": front, "backSide": back, **({"slots": slots} if slots else {})}


def opening_finish(o: dict, finish: Finish) -> dict:
    """Pascal fields painting a window / door in the joinery colour, and glazing glass doors."""
    if o["kind"] == "opening":  # frameless passage: nothing to paint
        return {}
    if o["kind"] == "window":
        return {"slots": {k: finish.joinery for k in ("frame", "sill", "casing-a", "casing-b")}}
    oak = o.get("leaf") == "fluted_oak"
    colour = FLUTED_OAK_COLOUR if oak else finish.joinery
    out: dict = {"slots": {k: colour for k in ("frame", "panel", "casing-a", "casing-b")}}
    if glazed(o):
        stile = FLUTED_OAK_STILE if oak else GLASS_DOOR_STILE
        out |= {"segments": glass_segments(), "contentPadding": [stile, stile]}
    return out


def add_walls(scene: Scene, plan: Plan, finish: Finish | None = None) -> None:
    finish = finish or Finish.from_style()
    house = footprint(plan)
    shifts: dict[tuple[str, int], float] = {}
    for ln in wall_lines(plan):
        w, i = ln.wall, ln.i
        n = len(w["path"]) - 1
        shifts[(w["id"], i)] = ln.shift
        scene.add(
            {
                "id": _segment_wall_id(w, i),
                "type": "wall",
                "name": _name(w["id"] + (f"#{i}" if n > 1 else ""), w.get("name")),
                "start": to_pascal(*ln.start),
                "end": to_pascal(*ln.end),
                "thickness": m(w["thickness"]),
                "height": m(w.get("height", 2700)),
                "children": [],
                "metadata": _meta(
                    w["id"],
                    w.get("confidence"),
                    w.get("source"),
                    segment=i if n > 1 else None,
                    wall_type=w.get("type"),
                    # accent faces (variant walls_paint): Pascal face -> hex; tirol.pascal_paint reads it on a pull
                    accent={PLAN_SIDE_FACE[k]: c.lower() for k, c in sorted(w["paint"].items())} or None
                    if w.get("paint")
                    else None,
                ),
                **wall_finish(ln, house, finish),
            },
            scene.level_id,
        )
    for w in plan.walls:
        if is_pillar(w):
            add_pillar(scene, w)
    for o in plan.openings:
        w = plan.wall(o["wall"])
        if is_pillar(w):
            raise ValueError(f"opening {o['id']} sits in pillar {w['id']}: not exportable as a Pascal column")
        seg, along, width = opening_segment(plan, o)
        along -= shifts[(w["id"], seg)]  # the segment start moved along the wall when its joint was snapped
        sill, height = o.get("sill", 0), o.get("height", 2100)
        node = {
            "name": _name(o["id"], o["kind"].replace("_", " ")),
            "wallId": _segment_wall_id(w, seg),
            "width": m(width),
            "height": m(height),
            "position": [m(along), m(sill + height / 2), 0],
            "rotation": [0, 0, 0],
            "metadata": _meta(
                o["id"], o.get("confidence"), o.get("source"), kind=o["kind"], swing=o.get("swing"), leaf=o.get("leaf")
            ),
        }
        node |= opening_finish(o, finish)
        if o["kind"] == "window":
            node |= {"id": nid("window", o["id"]), "type": "window", "windowType": "fixed"}
        else:
            node |= {"id": nid("door", o["id"]), "type": "door"}
            if o["kind"] == "opening":
                node["openingKind"] = "opening"
            elif o["kind"] == "door_pair":
                node |= {"doorType": "french", "leafCount": 2}
            elif o["kind"] == "sliding_door":
                node |= {"doorType": "sliding"}
        scene.add(node, node["wallId"])


def add_pillar(scene: Scene, w: dict) -> str:
    """A pillar as a plain rectangular Pascal column filling the wall's body (no base, no capital)."""
    (sx, sy), (ex, ey) = centreline(w["path"], w["thickness"], w["grow"])
    return scene.add(
        {
            "id": nid("column", w["id"]),
            "type": "column",
            "name": _name(w["id"], w.get("name")),
            "children": [],
            "position": [m((sx + ex) / 2), 0, m(-(sy + ey) / 2)],
            "rotation": round(math.atan2(ey - sy, ex - sx), 6) + 0.0,  # local x along the plan path
            "crossSection": "rectangular",
            "style": "plain",
            "width": m(math.dist((sx, sy), (ex, ey))),
            "depth": m(w["thickness"]),
            "height": m(w.get("height", 2700)),
            "edgeSoftness": 0,
            "baseStyle": "none",
            "baseHeight": 0,
            "capitalStyle": "none",
            "capitalHeight": 0,
            "metadata": _meta(w["id"], w.get("confidence"), w.get("source"), wall_type=w.get("type"), pillar=True),
        },
        scene.level_id,
    )


# ---------------------------------------------------------------- rooms


def add_rooms(scene: Scene, plan: Plan) -> None:
    for r in plan.rooms:
        zone_id = nid("zone", r["id"])
        poly = [to_pascal(*p) for p in r["polygon"]]
        ceiling = r.get("ceiling_height") or 2450
        meta = _meta(r["id"], r.get("confidence"), r.get("source"), name_nl=r.get("name_nl"))
        scene.add(
            {
                "id": zone_id,
                "type": "zone",
                "name": _name(r["id"], r.get("name_en")),
                "polygon": poly,
                "spaceRole": "room",
                "ceilingHeight": m(ceiling),
                "metadata": meta,
            },
            scene.level_id,
        )
        scene.add(
            {
                "id": nid("ceiling", r["id"]),
                "type": "ceiling",
                "name": _name(r["id"], f"ceiling {ceiling / 1000:.2f} m"),
                "polygon": poly,
                "height": m(ceiling),
                "zoneId": zone_id,
                "children": [],
                "metadata": meta,
            },
            scene.level_id,
        )


# mm, estimate: prefab concrete system floor (~200) + cement screed (TO 4.02 / 5.01, not dimensioned)
SLAB_THICKNESS = 250


def _rings(poly: Polygon) -> tuple[list[list[float]], list[list[list[float]]]]:
    """Shapely polygon (plan mm) -> Pascal outline + holes, rounded, without the closing point."""

    def ring(coords) -> list[list[float]]:
        return [to_pascal(x, y) for x, y in list(coords)[:-1]]

    return ring(poly.exterior.coords), [ring(h.coords) for h in poly.interiors]


def add_slabs(scene: Scene, plan: Plan, floor_top_mm: float = 0.0) -> None:
    """One floor ``slab`` per room (its zone's polygon), so the floor is a real surface you can paint.

    Top (``elevation``) = the finished floor (0 = peil, + a variant's added floor build-up), ``thickness`` grows down.
    Rooms that overlap (the stair inside the living room) would give two coplanar tops that z-fight: rooms are taken
    smallest first and each slab is cut by the smaller rooms already placed, so every spot has one slab.
    """
    from tirol.plan import room_polygon

    rooms = sorted(plan.rooms, key=lambda r: (round(room_polygon(r).area), r["id"]))
    taken = Polygon()
    for r in rooms:
        full = room_polygon(r)
        own = full.difference(taken) if not taken.is_empty else full
        taken = taken.union(full)
        parts = [own] if own.geom_type == "Polygon" else sorted(
            (g for g in getattr(own, "geoms", []) if g.geom_type == "Polygon"), key=lambda g: (-g.area, g.bounds)
        )  # fmt: skip
        parts = [p for p in parts if p.area > 1e4]  # drop slivers < 0.01 m2 from face-line rounding
        for i, part in enumerate(parts):
            outline, holes = _rings(part.simplify(0.5))
            suffix = f"-{i + 1}" if len(parts) > 1 else ""
            scene.add(
                {
                    "id": nid("slab", r["id"]) + suffix,
                    "type": "slab",
                    "name": _name(r["id"], f"floor{suffix.replace('-', ' ')}"),
                    "polygon": outline,
                    "holes": holes,
                    "elevation": m(floor_top_mm),
                    "thickness": m(SLAB_THICKNESS),
                    "zoneIds": [nid("zone", r["id"])],
                    # zone: which style floor material Blender gives this room (tirol.pascal_paint maps floor paint)
                    "metadata": _meta(
                        r["id"], "estimate", "slab thickness estimated; outline = room polygon", zone=r.get("zone")
                    ),
                },
                scene.level_id,
            )


# ---------------------------------------------------------------- kitchen: cabinet runs + modules

PLINTH = 100  # mm, Pascal's default plinth
COUNTERTOP = 20  # mm, Pascal's default worktop thickness
MAX_RUN_WIDTH = 3000  # mm: Pascal cabinet.width max (schema/nodes/cabinet.js @ core 1.1.6)
MAX_BACK_OVERHANG = 450  # mm: Pascal cabinet.countertopBackOverhang max
# module layout, appliance widths and kitchen item kinds: one shared model (tirol.design.kitchen)
BASE_ROLES = roles_for("base")
TALL_ROLES = roles_for("tall")


def _stack(module_id: str, tier: str, roles: list[str], carcass: float) -> list[dict]:
    """Compartments bottom -> top, as Pascal's presets build them (presets.ts / stack.ts)."""

    def c(i: int, kind: str, **kw) -> dict:
        return {"id": f"{module_id}-c{i}", "type": kind, **kw}

    if tier == "wall":
        return [c(0, "door", doorType="double", shelfCount=2)]
    if tier == "tall":
        if "oven" in roles or "oven_compact" in roles:
            stack = [c(0, "drawer", height=0.42, drawerCount=2)]
            if "oven" in roles:
                stack.append(c(len(stack), "oven", height=0.595))
            if "oven_compact" in roles:
                stack.append(c(len(stack), "microwave", height=0.39))
            return [*stack, c(len(stack), "door", doorType="double", shelfCount=2)]
        if "fridge" in roles or "freezer" in roles:
            return [c(0, "fridge-single")]
        return [c(0, "door", doorType="double", shelfCount=4)]
    if "sink" in roles:
        return [c(0, "door", doorType="double"), c(1, "sink", sinkLayout="single")]
    if "hob" in roles and "oven" in roles:  # built-under oven below the hob
        return [
            c(0, "drawer", drawerCount=1),
            c(1, "oven", height=0.595),
            c(2, "cooktop-induction", height=0.08, cooktopLayout="induction-4zone", cooktopBurnersOn=False,
              cooktopActiveBurners=[], cooktopKnobProgress=[], cooktopShowGrate=True),
        ]  # fmt: skip
    if "oven" in roles:
        return [c(0, "drawer", drawerCount=1), c(1, "oven", height=0.595)]
    if "oven_compact" in roles:
        return [c(0, "drawer", drawerCount=2), c(1, "microwave", height=0.39)]
    if "hob" in roles:
        return [
            c(0, "drawer", drawerCount=2),
            c(1, "cooktop-induction", height=0.08, cooktopLayout="induction-4zone", cooktopBurnersOn=False,
              cooktopActiveBurners=[], cooktopKnobProgress=[], cooktopShowGrate=True),
        ]  # fmt: skip
    if "dishwasher" in roles:
        return [c(0, "dishwasher", height=round(carcass, 4))]
    return [c(0, "drawer", drawerCount=3)]


_module_label = module_label


def _split_runs(modules: list[dict], width: float) -> list[tuple[float, float, list[dict]]]:
    """Cut a module list into consecutive runs of at most ``MAX_RUN_WIDTH`` (Pascal's schema limit), at module
    boundaries. Returns ``(x0, x1, modules)`` per run in mm from the item's local left end."""
    runs: list[tuple[float, float, list[dict]]] = []
    x0, cur = 0.0, []
    for mod in modules:
        if cur and mod["x0"] + mod["w"] - x0 > MAX_RUN_WIDTH + 1e-6:
            runs.append((x0, mod["x0"], cur))
            x0, cur = mod["x0"], []
        cur.append(mod)
    runs.append((x0, width, cur))
    return runs


def _emit_runs(
    scene: Scene,
    it,
    *,
    key: str,
    label: str,
    tier: str,
    modules: list[dict],
    width: float,
    lx0: float,
    ly: float,
    rotation: float,
    depth: float,
    carcass: float,
    countertop: bool,
    back_overhang: float,
    z_shift: float,
    freestanding: bool,
    meta: dict,
) -> str:
    """One or more Pascal cabinet runs (split at MAX_RUN_WIDTH) for a strip of ``modules`` that starts at item-local
    x ``lx0`` (mm, from the item centre) at item-local depth ``ly``. ``rotation`` = plan degrees of the strip's front.
    Returns the first run's id."""
    a = math.radians(rotation - it.spec.rotation)  # strip direction inside the item frame (0 or 180 deg)
    first = ""
    parts = _split_runs(modules, width)
    for p, (x0, x1, mods) in enumerate(parts):
        rw = x1 - x0
        cx_local = lx0 + (x0 + rw / 2) * math.cos(a)
        wx, wy = it.local_to_world(cx_local, ly)
        suffix = [key] if key else []
        if len(parts) > 1 and p:
            suffix.append(f"part{p + 1}")
        run_id = nid("cabinet", it.id, *suffix)
        first = first or run_id
        name = label if len(parts) == 1 else f"{label} ({p + 1}/{len(parts)})"
        scene.add(
            {
                "id": run_id,
                "type": "cabinet",
                "name": _name(it.id, name),
                "runTier": tier,
                "position": [m(wx), m(it.z0) if tier == "wall" else 0, m(-wy)],
                "rotation": yaw(rotation),
                "width": m(rw),
                "depth": m(depth),
                "carcassHeight": m(carcass),
                "plinthHeight": m(PLINTH) if tier != "wall" else 0,
                "showPlinth": tier != "wall",
                "toeKickDepth": 0.075 if tier != "wall" else 0,
                "withCountertop": countertop,
                "countertopThickness": m(COUNTERTOP) if countertop else 0,
                "countertopOverhang": 0.02 if countertop else 0,
                "countertopBackOverhang": m(back_overhang),
                "withFinishedBack": freestanding,
                "withFinishedEnds": freestanding,
                "children": [],
                "metadata": _meta(it.id, "design", None, **meta, **({"run_part": p + 1} if len(parts) > 1 else {})),
            },
            scene.level_id,
        )
        cab_type = "tall" if tier == "tall" else "base"
        for mod in mods:
            k = modules.index(mod)
            mid = nid("cabinet-module", it.id, f"{key}m{k}" if key else f"m{k}")
            scene.add(
                {
                    "id": mid,
                    "type": "cabinet-module",
                    "name": _name(it.id, f"{key + ' ' if key else ''}{k + 1} {_module_label(tier, mod['roles'])}"),
                    "cabinetType": cab_type,
                    "position": [
                        m(mod["x0"] - x0 + mod["w"] / 2 - rw / 2),
                        m(PLINTH) if tier != "wall" else 0,
                        m(z_shift),
                    ],
                    "rotation": 0,
                    "width": m(mod["w"]),
                    "depth": m(depth),
                    "carcassHeight": m(carcass),
                    "plinthHeight": m(PLINTH) if tier != "wall" else 0,
                    "showPlinth": False,
                    "withCountertop": False,
                    "countertopThickness": 0,
                    "toeKickDepth": 0.075 if tier != "wall" else 0,
                    "stack": _stack(mid, tier, mod["roles"], carcass / 1000),
                    "children": [],
                    "metadata": _meta(
                        it.id,
                        "design",
                        None,
                        module=k,
                        roles=mod["roles"],
                        x0_mm=round(mod["x0"], 1),
                        w_mm=round(mod["w"], 1),
                        **({"part": key} if key else {}),
                    ),
                },
                run_id,
            )
    return first


def add_cabinet_run(
    scene: Scene,
    it,
    tier: str,
    features: list[tuple[str, float]],
    label: str,
    *,
    freestanding: bool = False,
    tirol_type: str | None = None,
) -> str:
    """Pascal cabinet run(s) for placed item ``it``: modules along local x, split into runs of at most
    MAX_RUN_WIDTH. A two-sided island (``back_cabinets``) gets back-facing runs too, each with its own worktop
    (Pascal caps the worktop's back overhang at MAX_BACK_OVERHANG)."""
    w, d, h, z0 = it.w, it.d, it.h, it.z0
    kit = expand(it) if kitchen_tier(it.lib.key) else None
    backs = kit["back"] if kit else []
    depth = kit["front_depth"] if kit else d
    back_overhang = 0.0 if backs or not freestanding else min(MAX_BACK_OVERHANG, d - depth)
    z_shift = (d - depth) / 2  # modules sit at the front of a deeper island footprint; the worktop overhangs behind
    if tier == "base":
        carcass = h - PLINTH - COUNTERTOP
    elif tier == "tall":
        carcass = h - PLINTH
    else:
        carcass = h
    carcass = min(max(carcass, 400), 2400)
    depth = min(max(depth, 300), 1200)
    meta = {
        "tirol_type": tirol_type or it.lib.key,
        "footprint_mm": {"w": w, "d": d, "h": h, "z0": z0},
        "features": [{"role": r, "offset": o} for r, o in features],
    }
    run_id = _emit_runs(
        scene, it, key="", label=label, tier=tier,
        modules=kit["modules"] if kit else layout_modules(w, features, tier), width=w,
        lx0=-w / 2, ly=0.0, rotation=it.spec.rotation, depth=depth, carcass=carcass, countertop=tier == "base",
        back_overhang=back_overhang, z_shift=z_shift, freestanding=freestanding, meta=meta,
    )  # fmt: skip
    y_back0 = -d / 2 + depth  # item-local y of the front row's back face (front = -y)
    for j, b in enumerate(backs):
        bw, bd = b["end"] - b["start"], b["depth"]
        knee = min(MAX_BACK_OVERHANG, max(0.0, d / 2 - (y_back0 + b["offset"] + bd)))  # open worktop beyond
        _emit_runs(
            scene, it, key=f"back{j}", label=f"{label} back {j + 1}", tier="base",
            modules=b["modules"], width=bw,
            lx0=b["end"] - w / 2,  # the back run faces the other way: its local left end is the stretch's end
            ly=y_back0 + b["offset"] + bd / 2, rotation=it.spec.rotation + 180, depth=bd, carcass=carcass,
            countertop=True, back_overhang=knee, z_shift=0.0, freestanding=True,
            meta={"tirol_type": it.lib.key,
                  "back_mm": {"start": b["start"], "end": b["end"], "depth": bd, "offset": b["offset"]}},
        )  # fmt: skip
    return run_id


# ---------------------------------------------------------------- furniture: catalogue items

CATALOG_CDN = "https://byrpxoiotywskoojsrzd.supabase.co/storage/v1/object/public/items/system/"
# Pascal catalogue (packages/editor/src/components/ui/item-catalog/catalog-items.tsx @ core PASCAL_CORE_VERSION):
# id -> (name, category, dimensions [w, h, d] m, offset, surface height or None)
CATALOG = {
    "sofa": ("Sofa", "furniture", [2.06, 0.74, 1.01], [-0.0023, 0.009, 0.0459], None),
    "livingroom-chair": ("Livingroom Chair", "furniture", [1.1, 0.75, 1.07], [0, 0.0001, 0.0053], None),
    "coffee-table": ("Coffee Table", "furniture", [1.72, 0.3, 1.04], [0, 0, 0.0089], 0.3),
    "dining-table": ("Dining Table", "furniture", [2.16, 0.7, 0.95], [0, 0, -0.0077], 0.7),
    "dining-chair": ("Dining Chair", "furniture", [0.47, 0.87, 0.5], [0, 0, 0.0016], None),
    "stool": ("Stool", "furniture", [0.52, 1.16, 0.55], [0, 0, 0], None),
    "tv-stand": ("TV Stand", "furniture", [1.86, 0.35, 0.32], [0, 0.2066, 0], 0.35),
    "bookshelf": ("Bookshelf", "furniture", [0.93, 1.99, 0.33], [0, 0, 0.0032], None),
    "closet": ("Closet", "furniture", [1.95, 2.26, 0.6], [0, 0, -0.0141], None),
    "dresser": ("Dresser", "furniture", [1.23, 0.73, 0.61], [0, 0, -0.0066], 0.73),
    "double-bed": ("Double Bed", "furniture", [1.52, 0.71, 2], [0.0042, 0, -0.0277], None),
    "office-table": ("Office Table", "furniture", [1.51, 0.76, 0.62], [-0.0001, 0, -0.0052], 0.75),
    "office-chair": ("Office Chair", "furniture", [0.66, 1.16, 0.69], [0.0024, 0.0015, 0.0332], None),
    "floor-lamp": ("Floor Lamp", "furniture", [0.7, 1.86, 0.69], [0.0341, 0.0045, 0.0219], None),
    "indoor-plant": ("Indoor Plant", "furniture", [0.69, 1.63, 0.83], [-0.0506, 0, 0.0664], None),
    "rectangular-carpet": ("Rectangular Carpet", "furniture", [2.78, 0.04, 1.81], [0, 0, 0], 0.03),
    "round-carpet": ("Round Carpet", "furniture", [1.99, 0.05, 1.99], [0, 0, 0], 0.04),
    "television": ("Television", "appliance", [1.62, 1.07, 0.38], [0, 0, 0], None),
    "toilet": ("Toilet", "bathroom", [0.42, 0.82, 0.72], [0, 0, -0.2393], None),
    "bathroom-sink": ("Bathroom Sink", "bathroom", [1.83, 0.97, 0.63], [0.1037, 0, 0.0221], None),
    "shower-square": ("Squared Shower", "bathroom", [0.81, 1.8, 0.81], [0.4, 0, -0.3995], None),
    "bathtub": ("Bathtub", "bathroom", [2.34, 0.79, 1.11], [0, 0, 0], None),
    "washing-machine": ("Washing Machine", "bathroom", [0.6, 0.86, 0.53], [0, 0, -0.0114], None),
    "fridge": ("Fridge", "kitchen", [0.7, 1.92, 0.72], [0, 0, -0.0507], None),
    "ceiling-lamp": ("Ceiling Lamp", "furniture", [0.55, 0.86, 0.55], [0, 0.8545, 0], None),
    "picture": ("Picture", "furniture", [1.47, 0.82, 0.06], [0, 0.41, 0], None),
}
# extra asset fields of hosted catalogue items, as in the catalogue: where they attach (`ceiling`: child of a ceiling,
# top flush with it; `wall-side`: child of a wall, on one of its faces) and the ceiling lamp's light
_LAMP_LIGHT = {
    "controls": [{"kind": "toggle"}, {"kind": "slider", "label": "Intensity", "min": 0, "max": 100, "step": 1,
                                       "unit": "%", "displayMode": "dial", "default": 100}],
    "effects": [{"kind": "light", "color": "#ffffff", "intensityRange": [0, 2], "offset": [0, -0.3, 0]}],
}  # fmt: skip
CATALOG_EXTRA = {
    "ceiling-lamp": {"attachTo": "ceiling", "interactive": _LAMP_LIGHT},
    "picture": {"attachTo": "wall-side"},
}
# our library key -> Pascal catalogue id
ITEM_MAP = {
    "sofa_2": "sofa", "sofa_3": "sofa", "sofa_1_5": "sofa", "sofa_chaise_end": "sofa", "sofa_corner": "sofa",
    "sofa_l": "sofa", "sofa_chaise_l": "sofa", "sofa_fat_joe": "sofa",  # L: two sofas (add_l_sofa) unless OWN_GLBS
    "sofa_l_rose_velvet": "sofa",  # owner photo L (own GLB; add_l_sofa as the fallback)
    "sofa_fat_joe_right": "sofa",  # (sofa_fat_joe_u: own GLB only; add_l_sofa cannot draw a U)
    "armchair": "livingroom-chair", "armchair_luca": "livingroom-chair", "armchair_evani": "livingroom-chair",
    "armchair_plump": "livingroom-chair",
    "ottoman": "stool", "bar_stool": "stool",
    "coffee_table": "coffee-table",
    "dining_table_4": "dining-table", "dining_table_6": "dining-table", "dining_table_8": "dining-table", "dining_table_oval": "dining-table",
    "dining_table_organic": "dining-table",
    "dining_table_round": "dining-table", "dining_table_round_d140": "dining-table",
    "dining_chair": "dining-chair",
    "tv_unit": "tv-stand", "tv_wall": "television",  # wall-hung own model (WALL_GLBS); catalogue TV only as fallback
    "pendant_light": "ceiling-lamp", "wall_art": "picture",  # hosted: add_ceiling_item / add_wall_item
    "bookcase": "bookshelf", "shelving": "bookshelf", "wardrobe": "closet", "sideboard": "dresser",
    "rug": "rectangular-carpet", "rug_round": "round-carpet",
    "floor_lamp": "floor-lamp", "plant": "indoor-plant", "plant_floor": "indoor-plant",
    "plant_hanging": "indoor-plant",  # shrunk and lifted by add_hanging_plant
    "desk": "office-table", "desk_160x80": "office-table", "desk_chair": "office-chair",
    "kids_chair": "dining-chair",  # scaled down to the 350 x 350 x 550 footprint
    "bed_double": "double-bed",
    "toilet_wall_hung": "toilet", "toilet_bowl_wall_hung": "toilet", "toilet_floor": "toilet",
    "washbasin": "bathroom-sink", "washbasin_double": "bathroom-sink", "hand_basin": "bathroom-sink",
    "shower": "shower-square", "bathtub": "bathtub",
    "washing_machine": "washing-machine", "dryer": "washing-machine", "washer_dryer_stack": "washing-machine",
    "fridge_american": "fridge",
}  # fmt: skip
# built-in storage / technical boxes without a catalogue match -> one-module cabinet run of the given tier
BOX_CABINETS = {
    "bench_cabinet": "base",
    "bench": "base",
    "coat_cabinet": "tall",
    "hp_indoor_unit": "tall",
    "stove": "base",
    "tall_wall_cabinet": "wall",
    "ufh_manifold": "wall",
}
HANGING_POT_DROP = 350  # mm below the item's top: pot bottom of a hanging plant (bracket ~ item top)
HANGING_PLANT_H = 600  # mm: catalogue plant scaled to this height
# left out, with the reason (listed in the scene's site metadata and in docs/tools/pascal_editor.md)
SKIPPED = {
    "slat_screen": "slatted screen on a counter: no Pascal equivalent",
    "bike_parking": "parking place, not an object",
}


def _item_node(item_id: str, tirol_id: str, name: str, cat_id: str, centre_mm, rot_deg, w, h, d, z0, meta) -> dict:
    cname, category, dims, offset, surface = CATALOG[cat_id]
    asset = {
        "id": cat_id,
        "category": category,
        "name": cname,
        "thumbnail": f"{CATALOG_CDN}{cat_id}/thumbnail.png",
        "floorPlanUrl": f"{CATALOG_CDN}{cat_id}/floor-plan.png",
        "src": f"{CATALOG_CDN}{cat_id}/model.glb",
        "dimensions": dims,
        "offset": offset,
        "rotation": [0, 0, 0],
        "scale": [1, 1, 1],
        "source": "library",
    }
    if surface is not None:
        asset["surface"] = {"height": surface}
    asset |= CATALOG_EXTRA.get(cat_id, {})
    scale = [round(w / 1000 / dims[0], 4), round(max(h, 10) / 1000 / dims[1], 4), round(d / 1000 / dims[2], 4)]
    return {
        "id": item_id,
        "type": "item",
        "name": _name(tirol_id, name),
        "position": [m(centre_mm[0]), m(z0), m(-centre_mm[1])],
        "rotation": [0, yaw(rot_deg), 0],
        "scale": scale,
        "children": [],
        "asset": asset,
        "metadata": meta,
    }


def add_hanging_plant(scene: Scene, it, name: str) -> str:
    """Wall-bracket plant as a small catalogue ``indoor-plant`` lifted to hang at the bracket. The library item spans
    ``z0`` .. ``z0 + h`` (bracket at the top, foliage trailing down); the plant sits in its upper part: pot bottom at
    ``z0 + h - HANGING_POT_DROP``, ``HANGING_PLANT_H`` tall, 0.8 x the footprint wide. ``position`` y is the base
    elevation, ``scale`` shrinks the model; the footprint centre is the item centre (pot ~ 250 off the wall)."""
    w, d = min(it.w, it.d) * 0.8, min(it.w, it.d) * 0.8
    base = it.z0 + it.h - HANGING_POT_DROP
    meta = _meta(it.id, "design", None, tirol_type=it.lib.key, footprint_mm={"w": it.w, "d": it.d, "h": it.h},
                 pot_bottom_mm=base, hanging=True)  # fmt: skip
    node = _item_node(nid("item", it.id), it.id, name, "indoor-plant", (it.spec.x, it.spec.y), it.spec.rotation,
                      w, HANGING_PLANT_H, d, base, meta)  # fmt: skip
    return scene.add(node, scene.level_id)


def add_dining_chairs(scene: Scene, it, table_id: str, items) -> list[str]:
    """Catalogue ``dining-chair`` items around a dining table, from ``tirol.design.seating`` (the Blender layout),
    rotated with the table, facing it. Skipped when the variant already has explicit ``dining_chair`` items at this
    table (centre within the table's chair ring, ``tirol.design.seating.has_own_chairs``). Each chair is our own
    dining-chair model (``OWN_GLBS["dining_chair"]``, the Cubu) when built, else the catalogue one at the library size.
    Returns the chair node ids."""
    from tirol.design.library import LIBRARY
    from tirol.design.seating import dining_chair_slots, has_own_chairs

    slots = dining_chair_slots(it.lib.key, it.w, it.d)
    chairs = [(o.spec.x, o.spec.y) for o in items if o.lib.key == "dining_chair"]
    if has_own_chairs((it.spec.x, it.spec.y), it.w, it.d, chairs):
        return []
    lib = LIBRARY["dining_chair"]
    own = own_glb("dining_chair")
    ids = []
    for k, (lx, ly, rot, _accent) in enumerate(slots):
        centre = it.local_to_world(lx * 1000, ly * 1000)
        meta = _meta(it.id, "design", None, tirol_type="dining_chair", seat=k, table=it.id,
                     footprint_mm={"w": lib.w, "d": lib.d, "h": lib.h}, **({"accent": True} if _accent else {}))  # fmt: skip
        node_id, name = nid("item", it.id, f"chair{k + 1:02d}"), f"{it.spec.label or it.lib.name} chair {k + 1}"
        if own:
            node = _own_model_node(scene, node_id, _name(it.id, name), "dining_chair", *own, centre,
                                   it.spec.rotation + rot, it.z0, [1, 1, 1], meta | {"model": own[0]})  # fmt: skip
        else:
            node = _item_node(node_id, it.id, name, "dining-chair", centre, it.spec.rotation + rot,
                              lib.w, lib.h, lib.d, 0, meta)  # fmt: skip
        ids.append(scene.add(node, scene.level_id))
    return ids


def add_l_sofa(scene: Scene, it, name: str) -> list[str]:
    """L-shaped sofa (library ``l_leg``) as two catalogue sofas: the main run along local x (full width, back at
    local +y) and the return leg along local y (back at local +x, front facing local -x)."""
    w, d, h, leg = it.w, it.d, it.h, min(it.lib.l_leg, it.w, it.d)
    parts = [
        ("main", it.local_to_world(0, d / 2 - leg / 2), it.spec.rotation, w, leg),
        ("return", it.local_to_world(w / 2 - leg / 2, -leg / 2), it.spec.rotation + 270, d - leg, leg),
    ]
    ids = []
    for part, centre, rot, pw, pd in parts:
        meta = _meta(it.id, "design", None, tirol_type=it.lib.key, part=part,
                     footprint_mm={"w": w, "d": d, "h": h, "leg": leg})  # fmt: skip
        node = _item_node(nid("item", it.id, part), it.id, f"{name} ({part})", "sofa", centre, rot, pw, h, pd, 0, meta)
        ids.append(scene.add(node, scene.level_id))
    return ids


# ---------------------------------------------------------------- furniture: our own models (GLB artifacts)

# library key -> our own model, built with `uv run python scripts/build_item_glbs.py` (Blender, from the styled
# builders in scripts/blender/furniture.py) at the library's default w x d x h, origin = footprint centre on the floor,
# glTF +y up, front +z. Used instead of the catalogue model when the file exists.
OWN_GLBS = {
    "sofa_fat_joe": {"path": "assets/furniture/sofa_fat_joe.glb", "name": "Sofa Fat Joe (Loods 5)"},
    "sofa_fat_joe_right": {"path": "assets/furniture/sofa_fat_joe_right.glb", "name": "Sofa Fat Joe, chaise right"},
    "sofa_fat_joe_u": {"path": "assets/furniture/sofa_fat_joe_u.glb", "name": "U-sofa Fat Joe, two chaises"},
    "sofa_l_rose_velvet": {"path": "assets/furniture/sofa_l_rose_velvet.glb", "name": "L sofa, dusty-rose velvet"},
    "armchair_luca": {"path": "assets/furniture/armchair_luca.glb", "name": "Lounge chair Luca (Bronx71)"},
    "armchair_evani": {"path": "assets/furniture/armchair_evani.glb", "name": "Lounge chair Evani (Sklum)"},
    "armchair_plump": {
        "path": "assets/furniture/armchair_plump.glb",
        "name": "Lounge chair Plump, bronze (Nous Living)",
    },
    "dining_chair": {"path": "assets/furniture/dining_chair_cubu.glb", "name": "Dining chair Cubu (Mondo Collection)"},
    "dining_table_organic": {"path": "assets/furniture/dining_table_organic.glb", "name": "Organic dining table"},
    "armchair_mani": {"path": "assets/furniture/armchair_mani.glb", "name": "Armchair Mani (Jotex)"},
    "dining_table_oval_lacquer": {
        "path": "assets/furniture/dining_table_oval_lacquer.glb",
        "name": "Oval lacquered dining table",
    },
    "rug_shag_pink": {"path": "assets/furniture/rug_shag_pink.glb", "name": "Pink shag rug"},
}
_GLB_MAGIC, _CHUNK_JSON = 0x46546C67, 0x4E4F534A  # b"glTF", b"JSON"


def _quat_rotate(q, v):
    x, y, z, w = q
    tx, ty, tz = 2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])
    return [v[0] + w * tx + y * tz - z * ty, v[1] + w * ty + z * tx - x * tz, v[2] + w * tz + x * ty - y * tx]


def _gltf_bbox(gltf: dict) -> tuple[list[float], list[float]]:
    """World bounding box of all mesh primitives (POSITION accessor min/max), through the node hierarchy (TRS)."""
    nodes = gltf.get("nodes", [])
    pts: list[list[float]] = []

    def visit(i: int, chain: list) -> None:
        n = nodes[i]
        if "matrix" in n:
            raise ValueError("glTF node matrices are not supported; export with TRS")
        chain = [(n.get("translation", [0, 0, 0]), n.get("rotation", [0, 0, 0, 1]), n.get("scale", [1, 1, 1])), *chain]
        for prim in gltf["meshes"][n["mesh"]]["primitives"] if "mesh" in n else []:
            acc = gltf["accessors"][prim["attributes"]["POSITION"]]
            for corner in itertools.product(*zip(acc["min"], acc["max"], strict=True)):
                v = list(corner)
                for t, r, s in chain:  # innermost node first
                    v = _quat_rotate(r, [v[k] * s[k] for k in range(3)])
                    v = [v[k] + t[k] for k in range(3)]
                pts.append(v)
        for c in n.get("children", []):
            visit(c, chain)

    roots = gltf["scenes"][gltf.get("scene", 0)]["nodes"] if gltf.get("scenes") else range(len(nodes))
    for i in roots:
        visit(i, [])
    if not pts:
        raise ValueError("GLB has no mesh")
    return [min(p[k] for p in pts) for k in range(3)], [max(p[k] for p in pts) for k in range(3)]


def glb_info(path: Path) -> dict:
    """sha256 of a .glb and its bounding box from the JSON chunk (stdlib only): dimensions [w, h, d] m, min, max."""
    data = Path(path).read_bytes()
    magic, version, _ = struct.unpack_from("<III", data, 0)
    clen, ctype = struct.unpack_from("<II", data, 12)
    if magic != _GLB_MAGIC or version != 2 or ctype != _CHUNK_JSON:
        raise ValueError(f"{path}: not a glTF 2.0 binary")
    lo, hi = _gltf_bbox(json.loads(data[20 : 20 + clen]))
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "dimensions": [round(b - a, 4) + 0.0 for a, b in zip(lo, hi, strict=True)],
        "min": [round(v, 4) + 0.0 for v in lo],
        "max": [round(v, 4) + 0.0 for v in hi],
    }


def own_glb(key: str, root: Path | None = None) -> tuple[str, Path] | None:
    """(repo-relative path, absolute path) of our own model for a library key, or None (no entry / not built)."""
    from tirol.plan import ROOT

    entry = OWN_GLBS.get(key)
    if not entry:
        return None
    path = (root or ROOT) / entry["path"]
    return (entry["path"], path) if path.is_file() else None


def add_own_item(scene: Scene, it, name: str, rel: str, path: Path) -> str:
    """One item node with our own model: ``asset.src = artifact://<sha256>`` (``source: mine``), dimensions = the
    GLB's bbox, placed at the item's footprint centre with its rotation. The model is built at the library size, so
    the scale is 1 unless the variant resized the item (then stretched by item / library size per axis)."""
    return scene.add(_own_item_node(scene, it, name, rel, path, OWN_GLBS[it.lib.key]), scene.level_id)


def _own_item_node(scene: Scene, it, name: str, rel: str, path: Path, entry: dict) -> dict:
    """Item node (level frame) with our own model ``rel`` as ``artifact://<sha256>``, registered for upload."""
    lib = it.lib
    scale = [round(it.w / lib.w, 4), round(max(it.h, 10) / lib.h, 4), round(it.d / lib.d, 4)]
    footprint = {"w": it.w, "d": it.d, "h": it.h} | ({"leg": min(lib.l_leg, it.w, it.d)} if lib.l_leg else {})
    meta = _meta(it.id, "design", None, tirol_type=lib.key, footprint_mm=footprint, model=rel)
    return _own_model_node(scene, nid("item", it.id), _name(it.id, name), lib.key, rel, path,
                           (it.spec.x, it.spec.y), it.spec.rotation, it.z0, scale, meta, entry)  # fmt: skip


def _own_model_node(scene: Scene, node_id: str, name: str, key: str, rel: str, path: Path, centre_mm, rot_deg: float,
                    z0: float, scale, meta: dict, entry: dict | None = None) -> dict:  # fmt: skip
    """Item node with our own model ``rel`` (library ``key``) as ``artifact://<sha256>``, registered for upload."""
    entry = entry or OWN_GLBS[key]
    info = glb_info(path)
    scene.artifacts[info["sha256"]] = rel
    asset = {
        "id": f"tirol-{slug(key)}",
        "category": entry.get("category", "furniture"),
        "name": entry["name"],
        "thumbnail": "",
        "src": f"artifact://{info['sha256']}",
        "dimensions": info["dimensions"],
        "offset": [0, 0, 0],
        "rotation": [0, 0, 0],
        "scale": [1, 1, 1],
        "source": "mine",
    }
    if entry.get("attachTo"):
        asset["attachTo"] = entry["attachTo"]
    return {
        "id": node_id,
        "type": "item",
        "name": name,
        "position": [m(centre_mm[0]), m(z0), m(-centre_mm[1])],
        "rotation": [0, yaw(rot_deg), 0],
        "scale": scale,
        "children": [],
        "asset": asset,
        "metadata": meta,
    }


# ---------------------------------------------------------------- furniture: hosted on a wall or a ceiling

# library key -> our own wall-hung model (stdlib box GLB from tirol.glb, `uv run python -m tirol.glb`): origin at the
# bottom centre of its back (= the wall face), front +z. Hung on the nearest wall face by add_wall_item.
WALL_GLBS = {
    "tv_wall": {"path": "assets/furniture/tv_wall.glb", "name": "TV, wall-mounted", "category": "appliance",
                "attachTo": "wall-side"},
}  # fmt: skip
WALL_REACH = 300  # mm: a wall item's back must be within this of a wall face, else it is skipped
WALL_SPAN_SLACK = 1000  # mm: penalty for a wall whose span the item's centre does not project onto (corners)


def wall_host(scene: Scene, back_mm, centre_mm) -> tuple[dict, float, bool] | None:
    """The exported wall segment whose body is nearest to a wall item's back (plan mm), within ``WALL_REACH``.
    Returns (wall node, along = projection of the item centre in m from the wall start, front side?) or None.
    Pascal's wall frame: local x from ``start`` to ``end``, local +z = the wall's left in [x, z] = its *front*."""
    bx, bz = to_pascal(*back_mm)
    cx, cz = to_pascal(*centre_mm)
    best, best_key = None, None
    for n in scene.nodes.values():
        if n["type"] != "wall":
            continue
        (sx, sz), (ex, ez) = n["start"], n["end"]
        length = math.dist((sx, sz), (ex, ez))
        if length < 1e-6:
            continue
        gap = max(0.0, LineString([(sx, sz), (ex, ez)]).distance(Point(bx, bz)) - n["thickness"] / 2)
        along = ((cx - sx) * (ex - sx) + (cz - sz) * (ez - sz)) / length
        key = gap + (0 if 0 <= along <= length else WALL_SPAN_SLACK / 1000)
        if gap * 1000 <= WALL_REACH and (best_key is None or key < best_key):
            front = -(ez - sz) * (cx - sx) + (ex - sx) * (cz - sz) >= 0
            best, best_key = (n, along, front), key
    return best


def own_wall_glb(key: str, root: Path | None = None) -> tuple[str, Path] | None:
    """(repo-relative path, absolute path) of our own wall-hung model for a library key, or None."""
    from tirol.plan import ROOT

    entry = WALL_GLBS.get(key)
    if not entry:
        return None
    path = (root or ROOT) / entry["path"]
    return (entry["path"], path) if path.is_file() else None


def hosted_attach(key: str) -> str | None:
    """How a library item is hosted in Pascal: ``wall-side`` (own wall model or a wall catalogue item), ``ceiling``,
    or None (stands on the floor)."""
    if own_wall_glb(key):
        return WALL_GLBS[key]["attachTo"]
    return CATALOG_EXTRA.get(ITEM_MAP.get(key, ""), {}).get("attachTo")


def add_wall_item(scene: Scene, it, node: dict) -> str | None:
    """Hang an item node on the nearest wall face (Pascal ``attachTo: wall-side``): parent = the wall segment,
    ``position`` wall-local [along, bottom = z0, face offset ±thickness / 2], turned to face the room on the side the
    item centre is on (back face: rotation pi), centre kept on the segment and top under the wall's height (a wide
    item may overhang the segment end where the wall continues as another segment). None if no wall in reach."""
    host = wall_host(scene, it.local_to_world(0, it.d / 2), (it.spec.x, it.spec.y))
    if host is None:
        return None
    wall, along, front = host
    (sx, sz), (ex, ez) = wall["start"], wall["end"]
    length = math.dist((sx, sz), (ex, ez))
    h = it.h / 1000
    along = min(max(along, 0.0), length)  # centre on the segment; it may overhang onto a collinear neighbour
    bottom = min(max(it.z0 / 1000, 0.0), max(wall["height"] - h, 0.0))
    t = wall["thickness"] / 2
    node |= {
        "position": [round(along, 4) + 0.0, round(bottom, 4) + 0.0, t if front else -t],
        "rotation": [0, 0 if front else round(math.pi, 6), 0],
        "side": "front" if front else "back",
        "wallId": wall["id"],
        "wallT": round(along / length, 6),
    }
    node["metadata"] |= {"host": wall["metadata"].get("tirol_id"), "host_side": node["side"]}
    return scene.add(node, wall["id"])


def ceiling_host(scene: Scene, centre_mm) -> dict | None:
    """The exported ceiling (one per room) over a plan point; the smallest when rooms overlap."""
    p = Point(*to_pascal(*centre_mm))
    hits = [n for n in scene.nodes.values() if n["type"] == "ceiling" and Polygon(n["polygon"]).covers(p)]
    return min(hits, key=lambda n: Polygon(n["polygon"]).area) if hits else None


def add_ceiling_item(scene: Scene, it, name: str) -> str | None:
    """A ceiling-hung item (pendant) as a catalogue item parented to the ceiling of the room it is in (Pascal
    ``attachTo: ceiling``): plan position in the ceiling's frame (= level [x, z]), y relative to the ceiling. It hangs
    with its top on the ceiling and its bottom at the library ``z0`` (cord + shade: the model is stretched to that
    drop), footprint w x d. None if the point is under no room's ceiling."""
    ceiling = ceiling_host(scene, (it.spec.x, it.spec.y))
    if ceiling is None:
        return None
    ceiling_mm = ceiling["height"] * 1000
    drop = max(ceiling_mm - it.z0, it.h)  # z0 above the ceiling: just the shade
    key = it.lib.key
    meta = _meta(it.id, "design", None, tirol_type=key, footprint_mm={"w": it.w, "d": it.d, "h": it.h},
                 host=ceiling["metadata"].get("tirol_id"), drop_mm=round(drop))  # fmt: skip
    node = _item_node(nid("item", it.id), it.id, name, ITEM_MAP[key], (it.spec.x, it.spec.y), it.spec.rotation,
                      it.w, drop, it.d, 0, meta)  # fmt: skip
    node["position"][1] = m(-drop)
    return scene.add(node, ceiling["id"])


def add_catalogue_item(scene: Scene, it, name: str) -> str:
    """One catalogue item scaled to the library item's w x h x d at its footprint centre."""
    key = it.lib.key
    meta = _meta(it.id, "design", None, tirol_type=key, footprint_mm={"w": it.w, "d": it.d, "h": it.h})
    node = _item_node(nid("item", it.id), it.id, name, ITEM_MAP[key], (it.spec.x, it.spec.y),
                      it.spec.rotation, it.w, it.h, it.d, it.z0, meta)  # fmt: skip
    return scene.add(node, scene.level_id)


def add_items(scene: Scene, items) -> tuple[list[dict], dict]:
    """Furniture, kitchen and sanitary items. Returns (skipped [{id, type, reason}], collections)."""
    from tirol.design.library import is_person

    skipped, collections = [], {}
    for it in items:
        key, name = it.lib.key, it.spec.label or it.lib.name
        features = [(f.role, f.offset) for f in it.spec.features]
        if is_person(key):
            skipped.append({"id": it.id, "type": key, "reason": "scale figure"})
        elif key in SKIPPED:
            skipped.append({"id": it.id, "type": key, "reason": SKIPPED[key]})
        elif key in RUN_TIERS:
            add_cabinet_run(scene, it, RUN_TIERS[key], features, name, freestanding=key in FREESTANDING_RUNS)
        elif key in SINGLE_UNITS:
            tier, role = SINGLE_UNITS[key]
            add_cabinet_run(scene, it, tier, [(role, it.w / 2)], name)
        elif key in BOX_CABINETS:
            add_cabinet_run(scene, it, BOX_CABINETS[key], [], name)
        elif key == "plant_hanging":
            add_hanging_plant(scene, it, name)
        elif (attach := hosted_attach(key)) == "ceiling":
            if add_ceiling_item(scene, it, name) is None:
                skipped.append({"id": it.id, "type": key, "reason": "ceiling-hung, but under no room's ceiling"})
        elif attach == "wall-side":
            if (own := own_wall_glb(key)) is not None:
                node = _own_item_node(scene, it, name, *own, WALL_GLBS[key])
            else:
                node = _item_node(nid("item", it.id), it.id, name, ITEM_MAP[key], (it.spec.x, it.spec.y),
                                  it.spec.rotation, it.w, it.h, it.d, it.z0,
                                  _meta(it.id, "design", None, tirol_type=key,
                                        footprint_mm={"w": it.w, "d": it.d, "h": it.h}))  # fmt: skip
            if add_wall_item(scene, it, node) is None:
                skipped.append({"id": it.id, "type": key,
                                "reason": f"wall-hung, but no wall face within {WALL_REACH} mm of its back"})  # fmt: skip
        elif (own := own_glb(key)) or key.startswith("dining_table"):
            table = add_own_item(scene, it, name, *own) if own else add_catalogue_item(scene, it, name)
            chairs = add_dining_chairs(scene, it, table, items)
            if chairs:
                cid = nid("collection", it.id)
                collections[cid] = {"id": cid, "name": _name(it.id, name), "nodeIds": [table, *chairs]}
                for i in [table, *chairs]:
                    scene.nodes[i]["collectionIds"] = [cid]
        elif key in ITEM_MAP and it.lib.l_leg:
            ids = add_l_sofa(scene, it, name)
            cid = nid("collection", it.id)
            collections[cid] = {"id": cid, "name": _name(it.id, name), "nodeIds": ids}
            for i in ids:
                scene.nodes[i]["collectionIds"] = [cid]
        elif key in ITEM_MAP:
            add_catalogue_item(scene, it, name)
        else:  # unknown library type: keep it visible as a parametric box
            add_cabinet_run(scene, it, "tall" if it.h > 1200 else "base", [], name)
    return skipped, collections


# ---------------------------------------------------------------- stairs


def add_stairs(scene: Scene, plan: Plan) -> list[dict]:
    """Native Pascal ``stair`` (+ ``stair-segment`` children) for every stair fixture; returns [] or skip records.

    Numbers come from ``tirol.stair.stair_layout`` (the same layout Blender builds): a straight flight of
    ``risers - turn_steps`` steps rising towards the rear (plan +y) and, when the fixture has ``turn_steps``, a square
    winder segment with the remaining steps (``innerGap`` 0, walking line at half the width, equal going). The stair
    is rotated by pi so its local +z (travel) is plan +y; Pascal's ``left`` winder turns towards local -x = plan +x, so
    the physical left turn (plan -x) is exported as ``right`` (and vice versa). ``totalRise`` = the storey height.
    """
    skipped = []
    for f in plan.fixtures:
        if not is_stair(f):
            continue
        lay = stair_layout(f, plan.raw.get("levels"))
        x0, y0, x1, _ = lay["box"]
        rise = m(lay["rise"])
        sid = nid("stair", f["id"])
        segments = [
            {
                "id": nid("sseg", f["id"], "flight"),
                "type": "stair-segment",
                "name": _name(f["id"], "straight flight"),
                "segmentType": "stair",
                "width": m(lay["width"]),
                "length": m(lay["straight_length"]),
                "height": round(rise * lay["straight_steps"], 6),
                "stepCount": lay["straight_steps"],
                "attachmentSide": "front",
                "fillToFloor": True,
                "thickness": 0.25,
            }
        ]
        if lay["turn"]:
            segments.append(
                {
                    "id": nid("sseg", f["id"], "winder"),
                    "type": "stair-segment",
                    "name": _name(f["id"], "quarter turn (winder)"),
                    "segmentType": "stair",
                    "width": m(lay["width"]),
                    "length": m(lay["width"]),
                    "height": round(rise * lay["turn_steps"], 6),
                    "stepCount": lay["turn_steps"],
                    "attachmentSide": "front",
                    "fillToFloor": True,
                    "thickness": 0.25,
                    "winder": {
                        "turn": "right" if lay["turn"] == "left" else "left",
                        "innerGap": 0,
                        "walkingLineOffset": m(lay["width"]) / 2,
                        "division": "equal-going",
                    },
                }
            )
        scene.add(
            {
                "id": sid,
                "type": "stair",
                "name": _name(f["id"], f["kind"]),
                "children": [],
                "position": [m((x0 + x1) / 2), 0, m(-y0)],
                "rotation": round(math.pi, 6),
                "stairType": "straight",
                "fromLevelId": scene.level_id,
                "width": m(lay["width"]),
                "totalRise": m(lay["storey"]),
                "stepCount": lay["risers"],
                "fillToFloor": True,
                "thickness": 0.25,
                "metadata": _meta(
                    f["id"], f.get("confidence"), f.get("source"),
                    risers=lay["risers"], turn=lay["turn"], turn_steps=lay["turn_steps"],
                    footprint_mm=f["polygon"],
                ),
            },
            scene.level_id,
        )  # fmt: skip
        for seg in segments:
            seg["metadata"] = _meta(f["id"], f.get("confidence"), f.get("source"), part=seg["name"].split(" · ")[1])
            scene.add(seg, sid)
    return skipped


# ---------------------------------------------------------------- scene


def north_rotation(garden_azimuth_deg: float) -> float:
    """Compass bearing of plan +y -> Pascal ``site.northRotation`` (rad).

    Pascal: "rotation of true north relative to plan -z (up), clockwise" (schema/nodes/site.js @ core 1.1.6); its
    floor-plan compass and sun use it, and the scene API reports it as ``northDeg``. Plan +y (garden) is Pascal -z, i.e.
    plan up, and points at bearing ``A``; north (bearing 0) therefore lies ``A`` degrees counter-clockwise of plan up,
    which is ``(360 - A) % 360`` clockwise. Example: garden due east (A = 90) -> north is 270 deg clockwise of up
    (= 90 deg to the left), as on a map with east at the top.
    """
    return round(math.radians((360.0 - garden_azimuth_deg) % 360.0), 6)


# ---------------------------------------------------------------- finishes on floors, ceilings, cabinets, items

TERRACE_FLOOR = "#b8b0a2"  # scripts/blender/materials.py `style_terrace`: storage / technical / utility rooms
TERRACE_ZONES = ("storage", "technical", "utility")
ISLAND_TYPES = ("kitchen_island", "kitchen_peninsula", "kitchen_counter_through_wall")
# library key -> (front material, worktop material), as scripts/blender/furniture.py draws them
KITCHEN_TYPES = ("kitchen_run", "kitchen_run_tall", "oven_column", "fridge_tall", "fridge_american", "wall_cabinets",
                 "sink_unit", "hob_unit", "dishwasher")  # fmt: skip
# catalogue model -> {surface (glTF material name): style material}; "*" = the item's own colour when it has one
ITEM_SLOTS = {
    "sofa": {"slot_body": "*sofa_fabric", "slot_cushion": "*sofa_fabric", "slot_pillow": "accent_primary"},
    "livingroom-chair": {"slot_body.009": "*sofa_fabric", "slot_cushion": "*sofa_fabric",
                         "slot_pillow": "accent_secondary"},
    "rectangular-carpet": {"slot_b": "*rug", "slot_a": "rug:secondary"},
    "round-carpet": {"slot_b": "*rug", "slot_a": "rug:secondary"},
    "dining-chair": {"slot_seat": "*dining_chairs", "slot_headrest": "*dining_chairs", "slot_legs": "metal_hardware"},
    "stool": {"slot_seat": "*dining_wood", "slot_base": "metal_hardware"},
}  # fmt: skip


def cabinet_materials(key: str) -> tuple[str, str]:
    """(front, worktop) style materials of a kitchen / storage item, as the styled Blender build draws it."""
    if key in ISLAND_TYPES:
        return "kitchen_island_fronts", "kitchen_island_worktop"
    if key in KITCHEN_TYPES or kitchen_tier(key):
        return "kitchen_fronts", "kitchen_worktop"
    return "storage_fronts", "kitchen_worktop"


def paint_scene(scene: Scene, finish: Finish, items) -> None:
    """Style finishes on what the export left unpainted: floors (library parquet), ceilings, cabinet runs + modules
    (fronts, carcass, worktop, plinth) and catalogue furniture surfaces. An item's own ``color`` (variant data) wins
    over the style, as in Blender. Own models (``source: mine``) carry their Blender materials already."""
    by_id = {it.id: it for it in items}
    for n in scene.nodes.values():
        t, meta = n["type"], n.get("metadata") or {}
        slots: dict[str, str] = {}
        if t == "slab":
            slots["surface"] = TERRACE_FLOOR if meta.get("zone") in TERRACE_ZONES else (finish.floor or finish.wall)
        elif t == "ceiling":
            slots["surface"] = finish.get("ceiling", "walls")
        elif t in ("cabinet", "cabinet-module"):
            it = by_id.get(meta.get("tirol_id"))
            key = meta.get("tirol_type") or (it.lib.key if it else "")
            front_m, top_m = cabinet_materials(key)
            front = (it.spec.color.lower() if it and it.spec.color else None) or finish.ref(
                scene, front_m, "storage_fronts"
            )
            slots |= {"front": front, "carcass": front, "plinth": finish.get("metal_hardware", "walls")}
            if t == "cabinet" and n.get("withCountertop"):
                slots["countertop"] = finish.ref(scene, top_m, "kitchen_worktop")
        elif t == "item" and (n.get("asset") or {}).get("source") == "library":
            it = by_id.get(meta.get("tirol_id"))
            own = it.spec.color.lower() if it and it.spec.color and not meta.get("table") else None
            accent = meta.get("table") and meta.get("accent")
            for surface, spec in ITEM_SLOTS.get(n["asset"]["id"], {}).items():
                mat, _, which = spec.lstrip("*").partition(":")
                if spec.startswith("*") and own:
                    slots[surface] = own
                elif spec.startswith("*") and accent:
                    slots[surface] = finish.get("accent_primary", mat)
                elif which == "secondary":
                    slots[surface] = finish.secondary.get(mat) or finish.get("accent_primary", mat)
                elif mat in finish.mats:
                    slots[surface] = finish.mats[mat]
        if slots:
            n["slots"] = {**slots, **(n.get("slots") or {})}  # paint set while building wins


def build_scene(plan: Plan, items, name: str, floor_top_mm: float = 0.0, style: str = DEFAULT_STYLE) -> dict:
    finish = Finish.from_style(style)
    levels = plan.raw.get("levels") or {}
    storey = levels.get("first_floor_finish", 2700) - levels.get("ground_floor_finish", 0)
    site_id, building_id, level_id = nid("site", "tirol-104"), nid("building", "tirol-104"), nid("level", "ground")
    scene = Scene({}, level_id)
    scene.add(
        {"id": site_id, "type": "site", "name": f"Tirol 104 · {name}", "children": [],
         "northRotation": north_rotation(plan.garden_azimuth_deg)},
        None,
    )  # fmt: skip
    scene.add(
        {"id": building_id, "type": "building", "name": "Tirol 104", "children": [],
         "position": [0, 0, 0], "rotation": [0, 0, 0]},
        site_id,
    )  # fmt: skip
    scene.add(
        {"id": level_id, "type": "level", "name": "Ground floor (begane grond)", "level": 0, "height": m(storey),
         "baseElevation": 0, "children": [], "metadata": _meta("ground_floor", "original_drawing", levels.get("source"))},
        building_id,
    )  # fmt: skip
    add_walls(scene, plan, finish)
    add_rooms(scene, plan)
    add_slabs(scene, plan, floor_top_mm)
    skipped, collections = add_items(scene, items)
    add_stairs(scene, plan)
    paint_scene(scene, finish, items)
    skipped += [{"id": f["id"], "type": f["kind"], "reason": "fixture (ceiling box) not exported"}
                for f in plan.fixtures if not is_stair(f)]  # fmt: skip
    scene.nodes[site_id]["metadata"] = {
        "tirol_export": {
            "plan": name,
            "generator": GENERATOR,
            "pascal_core_version": PASCAL_CORE_VERSION,
            "units": "m; plan (x, y) mm -> [x/1000, y up, -y/1000]",
            "garden_azimuth_deg": plan.garden_azimuth_deg,
            "garden_azimuth_confidence": plan.site.get("confidence", "estimate"),
            "style": {"name": finish.style, "walls": finish.wall, "joinery": finish.joinery, "floor": finish.floor},
            "skipped": skipped,
        }
    }
    if scene.artifacts:  # own models: pascal_live.push uploads them to the editor's /api/artifacts/<sha256>
        scene.nodes[site_id]["metadata"]["tirol_export"]["artifacts"] = [
            {"sha256": sha, "path": rel} for sha, rel in sorted(scene.artifacts.items(), key=lambda kv: kv[1])
        ]
    out = {"nodes": scene.nodes, "rootNodeIds": [site_id]}
    if collections:
        out["collections"] = collections
    if scene.materials:
        out["materials"] = dict(sorted(scene.materials.items()))
    return out


def scene_path(name: str | None = None) -> Path:
    return outputs(name).pascal_scene


def tag_parts(scene: dict, part_owner: dict[tuple[str, str], str]) -> int:
    """`metadata.tirol_part` = "slot/part" (or "tweaks") next to `tirol_id` on every node a recipe part owns, so a
    pulled edit can be written back into the right file (docs/pascal_plan.md §2b/§3). Returns the tagged count."""
    by_id = {i: part for (_, i), part in part_owner.items()}
    n = 0
    for node in scene["nodes"].values():
        meta = node.get("metadata") or {}
        part = by_id.get(meta.get("tirol_id"))
        if part:
            meta["tirol_part"] = part
            n += 1
    return n


def write_scene(plan: Plan, items, name: str, out: Path, floor_top_mm: float = 0.0, style: str = DEFAULT_STYLE,
                part_owner: dict | None = None) -> Path:  # fmt: skip
    out.parent.mkdir(parents=True, exist_ok=True)
    scene = build_scene(plan, items, name, floor_top_mm, style)
    if part_owner:
        tag_parts(scene, part_owner)
    out.write_text(json.dumps(scene, indent=1, ensure_ascii=False) + "\n")
    return out


def export_base(plan: Plan | None = None, style: str = DEFAULT_STYLE) -> Path:
    from tirol.design.apply import base_items

    plan = plan or Plan.load()
    return write_scene(plan, base_items(plan), "current", scene_path(), style=style)


def export_variant(name: str, style: str = DEFAULT_STYLE) -> Path:
    from tirol.design.apply import apply_variant, load_variant

    av = apply_variant(load_variant(name))
    floor_top = max(av.variant.floor_buildup.added_height_mm, 0.0)  # raised finished floor (UFH build-up), if any
    return write_scene(av.plan, av.items, av.name, scene_path(av.name), floor_top, style, av.variant._part_owner)


def _pop_only(args: list[str]) -> tuple[list[str], list[str] | None]:
    """Take `--only a,b` / `--only=a,b` out of args -> (rest, [a, b]) or (args, None)."""
    rest, only, it = [], None, iter(args)
    for a in it:
        if a == "--only":
            only = [*(only or []), *next(it, "").split(",")]
        elif a.startswith("--only="):
            only = [*(only or []), *a.split("=", 1)[1].split(",")]
        else:
            rest.append(a)
    return rest, ([o for o in only if o] if only is not None else None)


def main(args: list[str]) -> None:
    """`tirol pascal [<variant> ...] [--all] [--style=<name>] [--open [--no-browser] | --pull [--apply] [--no-fetch]]
    [--shots [--only a,b]]`.

    No names = the base plan; --all = base plan + every variant. --open sends each scene to the local editor (project
    `tirol-<name>`) and opens it; --pull saves the editor's current graph without exporting (pascal_live.py) and prints
    the edits as `tirol op` commands (pascal_pull.py; a dry run); --apply runs them, --no-fetch diffs the graph saved
    by the last pull instead of asking the editor. --style picks the style profile for the wall / frame colours
    (default DEFAULT_STYLE). --shots captures the Blender cameras from the editor's project as PNGs
    (pascal_shots.py; needs `uv run --group shots`): alone it shoots what the editor holds now, with --open it exports
    and pushes first (no system browser); --only limits the cameras.
    """
    from tirol.design.apply import list_variants
    from tirol.pascal_live import PascalError, open_scene
    from tirol.plan import ROOT

    given = args
    args, only = _pop_only(args)
    styles = [a.split("=", 1)[1] for a in args if a.startswith("--style=")]
    style = styles[-1] if styles else DEFAULT_STYLE
    flags = {"--all", "--open", "--pull", "--no-browser", "--apply", "--no-fetch", "--shots"}
    unknown = [a for a in args if a.startswith("-") and a not in flags and not a.startswith("--style=")]
    pull_only = {"--apply", "--no-fetch"} & set(args)
    shots = "--shots" in args
    if (
        unknown
        or ("--open" in args and "--pull" in args)
        or (pull_only and "--pull" not in args)
        or (shots and "--pull" in args)
        or (only is not None and not shots)
    ):
        raise SystemExit(
            "usage: tirol pascal [<variant> ...] [--all] [--style=<name>] "
            f"[--open [--no-browser] | --pull [--apply] [--no-fetch]] [--shots [--only a,b]]  (got {given})"
        )
    names = [a for a in args if not a.startswith("-")]
    if "--all" in args:
        names = ["current", *list_variants()]
    names = names or ["current"]
    try:
        if "--pull" in args:
            from tirol.pascal_pull import pull_ops

            rc = 0
            for n in names:
                try:
                    rc |= pull_ops(n, do_apply="--apply" in args, fetch="--no-fetch" not in args)
                except FileNotFoundError as e:
                    print(f"pascal: {e}")
                    rc |= 2
            if rc:
                raise SystemExit(rc)
            return
        if shots and "--open" not in args:  # shoot what the editor holds now: no export, no push
            from tirol.pascal_shots import shoot

            for n in names:
                print(f"pascal: {shoot(n, only).relative_to(ROOT)}")
            return
        paths = [export_base(style=style) if n == "current" else export_variant(n, style) for n in names]
        for n, p in zip(names, paths, strict=True):
            print(f"pascal: {p.relative_to(ROOT)}")
            if "--open" in args:
                open_scene(n, p, browser="--no-browser" not in args and not shots)
            if shots:
                from tirol.pascal_shots import shoot

                print(f"pascal: {shoot(n, only).relative_to(ROOT)}")
    except ValueError as e:  # --only with an unknown camera
        raise SystemExit(f"pascal: {e}") from None
    except PascalError as e:
        raise SystemExit(f"pascal: {e}") from None
