"""Shared geometry for the design checks: rooms, walls, hard item bodies, door geometry and swings."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import cached_property
from typing import Literal

from shapely.geometry import LineString, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from tirol.design.apply import AppliedVariant, PlacedItem
from tirol.export import opening_boxes
from tirol.plan import room_polygon, wall_solid

Severity = Literal["error", "warning", "info"]
Pt = tuple[float, float]


@dataclass
class Finding:
    check: str  # e.g. "items_in_rooms", "walkways", "door_swings", "kitchen", "sanitary", "soil_stack", ...
    severity: Severity
    message: str
    ids: list[str] = field(default_factory=list)  # item/wall/opening/room ids involved
    where: tuple[float, float] | None = None  # plan point (mm) for markers in the plan render


TOL = 10.0  # mm: geometric tolerance for "inside" / "overlap" tests
FLOOR_BLOCK_Z0 = 1000.0  # items hung at or above this height do not block floor / walkways
PASSABLE_KINDS = ("door", "door_pair", "sliding_door", "opening")
SWING_KINDS = ("door", "door_pair")

# plan.json rooms carry no zone; map the base rooms so zone-based checks also work on the base plan.
BASE_ZONES: dict[str, str] = {
    "R_living": "living",
    "R_hall": "hall",
    "R_toilet": "wc",
    "R_meterkast": "technical",
    "R_stair": "stair",
    "R_kitchen_dining": "kitchen_dining",
    "R_storage": "storage",
    "R_kast": "storage",
}
HABITABLE_ZONES = {"living", "kitchen", "dining", "kitchen_dining", "study", "bedroom"}
PARTY_END_WALLS = {"W_party", "W_left", "W_front"}


def pt(p) -> Pt:
    return (round(float(p[0]), 1), round(float(p[1]), 1))


def centre_of(g: BaseGeometry) -> Pt:
    return pt(g.representative_point().coords[0])


def load_bearing_state(wall: dict) -> Literal["yes", "unknown", "no"]:
    """plan.json uses True/False, 'unknown' or a descriptive string (= load-bearing, with caveats)."""
    v = wall.get("load_bearing", False)
    if isinstance(v, bool):
        return "yes" if v else "no"
    s = str(v).strip().lower()
    if s in ("", "false", "no"):
        return "no"
    if s == "unknown":
        return "unknown"
    return "yes"


def is_rug(it: PlacedItem) -> bool:
    return it.lib.key.startswith("rug") or it.h <= 20


def blocks_floor(it: PlacedItem) -> bool:
    """Hard body standing on (or close to) the floor: blocks walkways and clearance zones."""
    return not it.lib.soft and it.z0 < FLOOR_BLOCK_Z0


def z_overlap(a: PlacedItem, b: PlacedItem) -> bool:
    return a.z0 < b.z0 + b.h and b.z0 < a.z0 + a.h


def opening_corners(b: dict) -> list[Pt]:
    """Four world corners of an opening cutter box (from `tirol.export.opening_boxes`)."""
    ca, sa = math.cos(b["angle_rad"]), math.sin(b["angle_rad"])
    hl, hd = b["length"] / 2, b["depth"] / 2
    cx, cy = b["center"]
    return [(cx + ca * u - sa * v, cy + sa * u + ca * v) for u, v in ((-hl, -hd), (hl, -hd), (hl, hd), (-hl, hd))]


def opening_polygon(b: dict) -> Polygon:
    """Shapely polygon of an opening cutter box (from `tirol.export.opening_boxes`)."""
    return Polygon(opening_corners(b))


@dataclass(frozen=True)
class SwingLeaf:
    """One door leaf's swing geometry in plan coordinates (shared by checks, 2D render and DXF)."""

    hinge: Pt
    other: Pt  # closed-leaf direction target along the wall face
    normal: Pt  # unit vector into the swing side (open-leaf direction)
    radius: float
    theta1: float  # arc start angle (deg, CCW from +x)
    theta2: float  # arc end angle (deg, CCW from +x)

    @property
    def open_tip(self) -> Pt:
        return (self.hinge[0] + self.normal[0] * self.radius, self.hinge[1] + self.normal[1] * self.radius)


@dataclass
class DoorGeom:
    """An opening resolved to plan geometry (from `tirol.export.opening_boxes`)."""

    opening: dict
    wall: dict
    box: Polygon  # cutter box through the wall (depth = wall thickness + 40)
    centre: Pt
    u: Pt  # unit vector along the wall path direction
    n: Pt  # unit normal to the wall's left side
    length: float
    thickness: float
    ends: tuple[Pt, Pt]  # opening ends on the wall centre line, ordered start -> end along the dominant axis

    @classmethod
    def from_box(cls, opening: dict, wall: dict, b: dict) -> DoorGeom:
        ang = b["angle_rad"]
        u = (math.cos(ang), math.sin(ang))
        n = (-u[1], u[0])
        cx, cy = b["center"]
        hl = b["length"] / 2
        e1 = (cx - u[0] * hl, cy - u[1] * hl)
        e2 = (cx + u[0] * hl, cy + u[1] * hl)
        axis = 0 if abs(u[0]) >= abs(u[1]) else 1
        if e2[axis] < e1[axis]:
            e1, e2 = e2, e1
        return cls(opening, wall, opening_polygon(b), (cx, cy), u, n, b["length"], wall["thickness"], (e1, e2))

    @property
    def id(self) -> str:
        return self.opening["id"]

    @property
    def kind(self) -> str:
        return self.opening["kind"]

    def side_normal(self, side: Literal["left", "right"]) -> Pt:
        return self.n if side == "left" else (-self.n[0], -self.n[1])

    def approach(self, sign: int, depth: float) -> Polygon:
        """Rectangle in front of the opening on side `sign` (+1 = wall left, -1 = right), `depth` from the face."""
        (ax, ay), (bx, by) = self.ends
        nx, ny = self.n[0] * sign, self.n[1] * sign
        h0, h1 = self.thickness / 2, self.thickness / 2 + depth
        return Polygon(
            [
                (ax + nx * h0, ay + ny * h0),
                (bx + nx * h0, by + ny * h0),
                (bx + nx * h1, by + ny * h1),
                (ax + nx * h1, ay + ny * h1),
            ]
        )

    def swing_leaves(self) -> list[SwingLeaf]:
        """Hinge, closed target, open normal, radius and arc angles of each swinging leaf."""
        sw = self.opening.get("swing")
        if not sw or self.kind not in SWING_KINDS:
            return []
        n = self.side_normal(sw["into"])
        face_off = self.thickness / 2  # ends are on the wall centre line; the leaf sits at the face of 'into'
        a, b = self.ends
        a = (a[0] + n[0] * face_off, a[1] + n[1] * face_off)
        b = (b[0] + n[0] * face_off, b[1] + n[1] * face_off)
        pairs = (
            [(a, b), (b, a)]
            if self.kind == "door_pair"
            else [(a, b) if sw.get("hinge", "start") == "start" else (b, a)]
        )
        radius = self.length / 2 if self.kind == "door_pair" else self.length
        a_open = math.degrees(math.atan2(n[1], n[0]))
        leaves: list[SwingLeaf] = []
        for hinge, other in pairs:
            a_closed = math.degrees(math.atan2(other[1] - hinge[1], other[0] - hinge[0]))
            if round((a_open - a_closed) % 360) == 90:
                t1, t2 = a_closed, a_open
            else:
                t1, t2 = a_open, a_closed
            leaves.append(SwingLeaf(hinge, other, n, radius, t1, t2))
        return leaves

    def swing_polygons(self) -> list[Polygon]:
        """Swept quarter circles of the leaves (door: one leaf; door_pair: two half-width leaves)."""
        return [_quarter(lf.hinge, lf.other, lf.normal, lf.radius) for lf in self.swing_leaves()]


def door_swing_leaves(b: dict, wall: dict, swing: dict) -> list[SwingLeaf]:
    """Canonical swing-leaf geometry for an opening box dict (shared by checks, 2D render and DXF)."""
    opening = {"id": b["id"], "kind": b["kind"], "swing": swing}
    return DoorGeom.from_box(opening, wall, b).swing_leaves()


def _quarter(hinge: Pt, towards: Pt, n: Pt, r: float, steps: int = 24) -> Polygon:
    dx, dy = towards[0] - hinge[0], towards[1] - hinge[1]
    L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    pts = [hinge]
    for i in range(steps + 1):
        t = math.pi / 2 * i / steps
        c, s = math.cos(t), math.sin(t)
        pts.append((hinge[0] + r * (c * ux + s * n[0]), hinge[1] + r * (c * uy + s * n[1])))
    return Polygon(pts)


class Ctx:
    """Lazily computed shared geometry of an applied variant."""

    def __init__(self, av: AppliedVariant):
        self.av = av
        self.plan = av.plan

    # --- rooms / walls -----------------------------------------------------------------------------------
    def zone(self, room: dict) -> str | None:
        return room.get("zone") or BASE_ZONES.get(room["id"])

    @cached_property
    def room_polys(self) -> dict[str, Polygon]:
        return {r["id"]: room_polygon(r) for r in self.plan.rooms}

    @cached_property
    def rooms_by_id(self) -> dict[str, dict]:
        return {r["id"]: r for r in self.plan.rooms}

    @cached_property
    def rooms_union(self) -> BaseGeometry:
        """Union of room polygons with hairline gaps (< ~120 mm, e.g. hall -> stair) closed."""
        return (
            unary_union(list(self.room_polys.values())).buffer(60, join_style="mitre").buffer(-60, join_style="mitre")
        )

    @cached_property
    def wall_solids(self) -> dict[str, Polygon]:
        return {w["id"]: wall_solid(w) for w in self.plan.walls}

    @cached_property
    def walls_union(self) -> BaseGeometry:
        return unary_union(list(self.wall_solids.values()))

    @cached_property
    def building(self) -> BaseGeometry:
        return unary_union([self.rooms_union, self.walls_union]).buffer(30).buffer(-30)

    def room_of_point(self, p: Pt) -> str | None:
        from shapely.geometry import Point

        q = Point(p)
        hits = [rid for rid, poly in self.room_polys.items() if poly.buffer(1).contains(q)]
        return hits[0] if hits else None

    def room_of_item(self, it: PlacedItem) -> str | None:
        if it.room and it.room in self.room_polys:
            return it.room
        return self.room_of_point((it.spec.x, it.spec.y))

    def item_zone(self, it: PlacedItem) -> str | None:
        rid = self.room_of_item(it)
        return self.zone(self.rooms_by_id[rid]) if rid else None

    # --- items -------------------------------------------------------------------------------------------
    @cached_property
    def hard_floor_items(self) -> list[PlacedItem]:
        return [it for it in self.av.items if blocks_floor(it)]

    @cached_property
    def hard_bodies(self) -> BaseGeometry:
        return unary_union([it.footprint for it in self.hard_floor_items])

    def hard_bodies_except(self, *ids: str) -> BaseGeometry:
        return unary_union([it.footprint for it in self.hard_floor_items if it.id not in ids])

    def enclosed_walls(self, it: PlacedItem) -> BaseGeometry:
        """Solids of the walls ``it`` is built around on purpose (``encloses``)."""
        return unary_union([self.wall_solids[w] for w in it.spec.encloses if w in self.wall_solids])

    def blocking_walls(self, it: PlacedItem) -> BaseGeometry:
        """Walls that block ``it``'s clearances: an enclosed wall blocks only where it has no floor-level opening."""
        if not it.spec.encloses:
            return self.walls_union
        others = unary_union([ws for wid, ws in self.wall_solids.items() if wid not in it.spec.encloses])
        return unary_union([others, self.enclosed_walls(it).difference(self.enclosed_gaps(it))])

    def enclosed_gaps(self, it: PlacedItem) -> BaseGeometry:
        """Floor-level openings in the walls ``it`` encloses: walkable floor between the rooms on both sides."""
        return unary_union([d.box for d in self.passable if d.wall["id"] in it.spec.encloses
                            and float(d.opening.get("sill", 0)) <= 0])  # fmt: skip

    def free_floor(self, area: BaseGeometry | None = None) -> BaseGeometry:
        base = self.rooms_union if area is None else area
        return base.difference(self.walls_union).difference(self.hard_bodies)

    # --- openings ----------------------------------------------------------------------------------------
    @cached_property
    def doors(self) -> dict[str, DoorGeom]:
        out: dict[str, DoorGeom] = {}
        boxes = {b["id"]: b for b in opening_boxes(self.plan)}
        for o in self.plan.openings:
            out[o["id"]] = DoorGeom.from_box(o, self.plan.wall(o["wall"]), boxes[o["id"]])
        return out

    @cached_property
    def passable(self) -> list[DoorGeom]:
        return [d for d in self.doors.values() if d.kind in PASSABLE_KINDS and float(d.opening.get("sill") or 0) <= 0]

    def wall_line(self, wall_id: str) -> LineString:
        return LineString(self.plan.wall(wall_id)["path"])
