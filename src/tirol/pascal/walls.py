"""Wall snapping/mitering computational geometry, openings, pillars, rooms and floor slab cutting for Pascal export."""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from shapely.geometry import LineString, Point, Polygon

from tirol.pascal.coords import PLAN_SIDE_FACE, Scene, _meta, _name, m, nid, to_pascal
from tirol.plan import Plan, footprint

if TYPE_CHECKING:
    from tirol.pascal.export import Finish

JOIN_TOUCH_MM = 30.0  # a wall end whose cap lies this close to another wall's body runs into it (Pascal: <3 cm = joint)
JOIN_MIN_SIN = math.sin(math.radians(10))  # flatter than this the two walls continue each other: no join point
PASCAL_JOIN_MM = 1.0  # core systems/wall/wall-mitering: ends on one 1 mm grid key, or an end within 1 mm of a wall
WELD_MM = 30.0  # two loose ends this close become one joint
EXTEND_MM = 150.0  # a loose end on another wall's line, this far past that wall's free end: that wall is lengthened
GAP_MM = 100.0  # a loose end whose face stops this short of another wall: lengthened along its own line onto it

GLASS_DOOR_STILE = 0.07  # m: slim stiles / rails around a glass pane (Pascal's panelled default is 0.11)
FLUTED_OAK_STILE = 0.13  # m: wide oak margins around the fluted panel of a "fluted_oak" leaf
FLUTED_OAK_COLOUR = "#b9824f"  # oak veneer of a "fluted_oak" door leaf, frame and casing
INTERIOR_PROBE = 100.0  # mm beyond a wall face where we look whether that side is inside the house

# mm, estimate: prefab concrete system floor (~200) + cement screed (TO 4.02 / 5.01, not dimensioned)
SLAB_THICKNESS = 250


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
    pts = list(ends)
    for k, (ln, w) in enumerate(pts):
        for ln2, w2 in pts[:k]:
            if 0 < math.dist(getattr(ln, w), getattr(ln2, w2)) < PASCAL_JOIN_MM:
                setattr(ln, w, getattr(ln2, w2))
                break


def glazed(o: dict) -> bool:
    """A glass door: the opening's ``leaf`` is ``"glass"`` or ``"fluted_oak"`` (an oak leaf with a reeded glass panel;
    plan / variant data, the Blender build reads the same)."""
    return o["kind"] in ("door", "door_pair", "sliding_door") and o.get("leaf") in ("glass", "fluted_oak")


def glass_segments() -> list[dict]:
    """Pascal door ``segments``: one full-height glass pane in each leaf (a French pair repeats it per leaf)."""
    return [
        {
            "type": "glass",
            "heightRatio": 1,
            "columnRatios": [1],
            "dividerThickness": 0.03,
            "panelDepth": 0.01,
            "panelInset": 0.04,
        }
    ]


def wall_sides(ln: WallLine, house: Polygon) -> tuple[str, str]:
    """Pascal ``(frontSide, backSide)`` of an exported wall: ``interior`` where the space beyond that face lies inside
    the house footprint, else ``exterior``. Pascal's front (face ``a``) is the +normal side, normal (-dz, dx) of
    start -> end on its floor plane; with z = -y that is the right-hand side of the plan direction."""
    (sx, sy), (ex, ey) = ln.start, ln.end
    length = math.hypot(ex - sx, ey - sy)
    rx, ry = (ey - sy) / length, -(ex - sx) / length  # right-hand normal in plan mm
    reach = ln.wall["thickness"] / 2 + INTERIOR_PROBE

    def side(sign: int) -> str:
        probes = [
            (sx + (ex - sx) * f + sign * rx * reach, sy + (ey - sy) * f + sign * ry * reach) for f in (0.25, 0.5, 0.75)
        ]
        return "interior" if any(house.contains(Point(p)) for p in probes) else "exterior"

    return side(1), side(-1)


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
    if finish is None:
        from tirol.pascal.export import Finish

        finish = Finish.from_style()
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
        parts = (
            [own]
            if own.geom_type == "Polygon"
            else sorted(
                (g for g in getattr(own, "geoms", []) if g.geom_type == "Polygon"),
                key=lambda g: (-g.area, g.bounds),
            )
        )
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
