"""Space checks: geometry validity, items in rooms, clearance zones, walkways, door swings."""

from __future__ import annotations

from collections.abc import Callable

from shapely.geometry import Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from tirol.design.checks_common import (
    PASSABLE_KINDS,
    SWING_KINDS,
    TOL,
    Ctx,
    DoorGeom,
    Finding,
    centre_of,
    is_rug,
    pt,
    z_overlap,
)
from tirol.validate import validate

CEILING_MARGIN = 50.0
CEILING_HUNG = {"curtain"}  # hung from a ceiling rail on purpose: reaching the ceiling is no filler problem
CEILING_HUNG_PROPS = {"curtain", "lanterns"}  # `styling` items hung from the ceiling
WALL_FINISH_PROPS = {"wall_panel"}  # `styling` wall finishes (paper, tiles): run up to the ceiling, no filler
SEAT_H = 300.0  # mm: a styling piece from this height up lies on furniture (cushion on a sofa), not on the floor
BACK_H = 500.0  # mm: how far a sofa back may rise above a cushion's underside
ROUTE_WARN, ROUTE_ERROR = 900.0, 800.0
ROUTE_MIN, ROUTE_MAX, ROUTE_STEP = 400.0, 1500.0, 10.0


# --- 1. geometry --------------------------------------------------------------------------------------------
def check_geometry(ctx: Ctx) -> list[Finding]:
    out = [Finding("geometry", "error", f"plan validation: {msg}") for msg in validate(ctx.plan, check_1985=False)]
    out += [Finding("geometry", "info", note) for note in ctx.av.notes]
    return out


def _wall_hits(ctx: Ctx, it) -> list[str]:
    """Walls the item's footprint runs into. Loose styling pieces may stand on furniture that passes through an opening
    (a bowl on an island): for them an opening over the piece's whole height is not wall."""
    fp = it.footprint.buffer(-TOL)
    hits = [wid for wid, ws in ctx.wall_solids.items() if fp.intersects(ws)]
    if it.lib.key != "styling" or not hits:
        return hits
    gaps = {wid: [] for wid in hits}
    for d in ctx.doors.values():
        sill = float(d.opening.get("sill") or 0)
        if d.wall["id"] in gaps and sill <= it.z0 and it.z0 + it.h <= sill + float(d.opening.get("height") or 2100):
            gaps[d.wall["id"]].append(d.box)
    return [wid for wid in hits if fp.intersection(ctx.wall_solids[wid].difference(unary_union(gaps[wid]))).area > 1]


def _may_reach_ceiling(it) -> bool:
    prop = it.spec.prop.kind if it.spec.prop is not None else None
    return it.lib.key in CEILING_HUNG or prop in CEILING_HUNG_PROPS or prop in WALL_FINISH_PROPS


def _rests_on(a, b) -> bool:
    """One is a loose styling piece lying on the other: at seat height or up, and the other's top (a sofa's back) is at
    most BACK_H above its underside."""
    return any(i.lib.key == "styling" and i.z0 >= SEAT_H and o.z0 + o.h <= i.z0 + BACK_H for i, o in ((a, b), (b, a)))


CHAIR_TUCK_MAX = 200  # mm a dining chair's seat may reach under a dining table's top (normal: ~100)


def _chair_tucked_under(a, b) -> bool:
    """A dining chair pushed in at a dining table: its centre outside the top and its seat at most CHAIR_TUCK_MAX
    under the edge. That is how a chair stands at a table, not a clash."""
    for c, t in ((a, b), (b, a)):
        if c.lib.key == "dining_chair" and t.lib.key.startswith("dining_table"):
            centre = c.footprint.centroid
            if not t.footprint.contains(centre) and t.footprint.exterior.distance(centre) >= c.d / 2 - CHAIR_TUCK_MAX:
                return True
    return False


# --- 2. items in rooms ----------------------------------------------------------------------------------------
def check_items(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    inside = ctx.rooms_union.buffer(TOL)
    building = ctx.building.buffer(TOL)
    for it in ctx.av.items:
        fp = it.footprint
        where = pt((it.spec.x, it.spec.y))
        if it.z0 > 0:
            outside = fp.difference(building).area
            if outside > 1:
                out.append(Finding("items", "error", f"{it.id} ({it.lib.key}, wall-hung) lies partly outside the "
                                   f"building ({outside / 1e6:.2f} m2)", [it.id], where))  # fmt: skip
        else:
            outside = fp.difference(inside).difference(ctx.enclosed_walls(it)).area
            if outside > 1:
                out.append(Finding("items", "error", f"{it.id} ({it.lib.key}) lies partly outside the rooms "
                                   f"({outside / 1e6:.3f} m2 outside)", [it.id], where))  # fmt: skip
        if not is_rug(it):
            hits = _wall_hits(ctx, it)
            built_around = [w for w in hits if w in it.spec.encloses]
            if built_around:
                ov = fp.intersection(ctx.enclosed_walls(it).difference(ctx.enclosed_gaps(it))).area / 1e6
                out.append(Finding("items", "info", f"{it.id} ({it.lib.key}) is built around {', '.join(built_around)} "
                                   f"on purpose ({ov:.3f} m2 of wall inside it)", [it.id, *built_around], where))  # fmt: skip
            hits = [w for w in hits if w not in it.spec.encloses]
            if hits:
                ov = fp.intersection(ctx.walls_union).area / 1e6
                out.append(Finding("items", "error", f"{it.id} ({it.lib.key}) intersects wall(s) {', '.join(hits)} "
                                   f"({ov:.3f} m2)", [it.id, *hits], where))  # fmt: skip
        rid = ctx.room_of_item(it)
        if rid is None:
            out.append(
                Finding("items", "warning", f"{it.id} ({it.lib.key}): centre is not in any room", [it.id], where)
            )
        else:
            ceiling = float(ctx.rooms_by_id[rid].get("ceiling_height", 2350))
            top = it.z0 + it.h
            if top > ceiling:
                out.append(Finding("items", "error", f"{it.id} ({it.lib.key}) top at {top:.0f} mm exceeds "
                                   f"the {ceiling:.0f} mm ceiling of {rid}",
                                   [it.id, rid], where))  # fmt: skip
            elif top > ceiling - CEILING_MARGIN and not _may_reach_ceiling(it):
                out.append(Finding("items", "warning", f"{it.id} ({it.lib.key}) top at {top:.0f} mm is built to "
                                   f"the {ceiling:.0f} mm ceiling of {rid} (< {CEILING_MARGIN:.0f} mm margin; "
                                   f"custom/scribed ceiling filler needed, verify site ceiling height)",
                                   [it.id, rid], where))  # fmt: skip

    items = [it for it in ctx.av.items if not is_rug(it)]
    for i, a in enumerate(items):
        for b in items[i + 1 :]:
            if not z_overlap(a, b):
                continue
            ov = a.footprint.buffer(-TOL).intersection(b.footprint.buffer(-TOL))
            if ov.is_empty or ov.area < 1:
                continue
            ids = [a.id, b.id]
            if a.lib.soft and b.lib.soft:
                if "styling" in (a.lib.key, b.lib.key):  # cushions on a pad, books beside a lamp: on purpose
                    continue
                sev, why = "info", "two soft items overlap"
            elif _rests_on(a, b) or _chair_tucked_under(a, b):  # cushion on a sofa, chair pushed in at a table
                continue
            elif a.lib.soft or b.lib.soft:
                sev, why = "warning", "soft item overlaps a hard body (tucked under? check)"
            else:
                sev, why = "error", "hard bodies overlap"
            out.append(Finding("items", sev, f"{a.id} and {b.id}: {why} ({ov.area / 1e6:.3f} m2)", ids, centre_of(ov)))
    return out


# --- 3. clearance zones ---------------------------------------------------------------------------------------
def check_clearances(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    for it in ctx.av.items:
        # counter units that touch this one (corner of an L/U kitchen) may share its clearance zone
        corner = [o.id for o in ctx.av.items if it.lib.counter and o.lib.counter and o.id != it.id
                  and o.footprint.distance(it.footprint) < 20]  # fmt: skip
        others = ctx.hard_bodies_except(it.id, *corner)
        for side, zone in it.clearances.items():
            z = zone.buffer(-TOL, join_style="mitre")
            if z.is_empty or z.area <= 0:
                continue
            walls = ctx.blocking_walls(it)
            floor = unary_union([ctx.rooms_union, ctx.enclosed_gaps(it)]) if it.spec.encloses else ctx.rooms_union
            blocked = unary_union([z.difference(floor), z.intersection(walls),
                                   z.intersection(others)])  # fmt: skip
            frac = blocked.area / z.area
            if frac > 0.02:
                culprits = [
                    o.id
                    for o in ctx.hard_floor_items
                    if o.id != it.id and o.id not in corner and o.footprint.intersects(z)
                ]
                culprits += [w for w, ws in ctx.wall_solids.items() if ws.intersection(walls).intersects(z)]
                out.append(Finding("clearances", "warning",
                                   f"{it.id} ({it.lib.key}): {side} clearance ({it.lib.clearance[side]:.0f} mm) "
                                   f"{frac:.0%} blocked" + (f" by {', '.join(culprits)}" if culprits else
                                                            " (outside the rooms)"),
                                   [it.id, *culprits], centre_of(blocked)))  # fmt: skip
    return out


# --- 4. walkways ----------------------------------------------------------------------------------------------
def _side_rect(d: DoorGeom, sign: int, depth: float, pad: float) -> Polygon:
    """Rectangle on side `sign` of `d`, extending `depth` from the face and `pad` past each jamb."""
    (ax, ay), (bx, by) = d.ends
    ux, uy = (bx - ax) / d.length, (by - ay) / d.length
    nx, ny = d.n[0] * sign, d.n[1] * sign
    h0, h1 = d.thickness / 2, d.thickness / 2 + depth
    ax2, ay2 = ax - ux * pad, ay - uy * pad
    bx2, by2 = bx + ux * pad, by + uy * pad
    return Polygon(
        [
            (ax2 + nx * h0, ay2 + ny * h0),
            (bx2 + nx * h0, by2 + ny * h0),
            (bx2 + nx * h1, by2 + ny * h1),
            (ax2 + nx * h1, ay2 + ny * h1),
        ]
    )


class _RouteGraph:
    """Eroded free floor at a given route width; components linked through passable doors."""

    def __init__(self, ctx: Ctx, free: BaseGeometry, width: float):
        r = width / 2
        eroded = free.buffer(-r, join_style="round")
        self.parts = list(getattr(eroded, "geoms", [eroded])) if not eroded.is_empty else []
        self.depth = r + 400  # the free disk must come within 400 mm of the door face
        n = len(self.parts)
        self.parent = list(range(n))
        r_door = min(r, ROUTE_MIN / 2)
        for d in ctx.passable:
            if d.kind == "opening" or d.length <= 0:
                continue  # openings are merged into `_walk_free` so erosion measures their clear width
            door_box = d.box.difference(ctx.hard_bodies)
            if door_box.is_empty:
                continue
            sides: list[list[int]] = []
            for s in (+1, -1):
                app = d.approach(s, self.depth)
                cand = self.touching(app)
                if not cand:
                    sides.append([])
                    continue
                # Ensure the doorway face is connected within `free` (at least `2 * r_door` clear) to the approach,
                # so the bridge cannot jump over a shallow hard item directly blocking the doorway.
                half_s = _side_rect(d, s, self.depth + r_door, self.depth + r_door)
                side_free = unary_union([free.intersection(half_s), door_box, d.approach(-s, r_door)])
                passable_s = side_free.buffer(-r_door, join_style="round")
                if passable_s.is_empty:
                    sides.append([])
                    continue
                comps = [g for g in getattr(passable_s, "geoms", [passable_s]) if g.intersects(door_box)]
                if not comps:
                    sides.append([])
                    continue
                reach = unary_union(comps).intersection(app)
                sides.append([i for i in cand if self.parts[i].intersects(reach)])
            if sides[0] and sides[1]:
                for j in sides[0] + sides[1]:
                    self._union(sides[0][0], j)

    def _find(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def _union(self, i: int, j: int) -> None:
        self.parent[self._find(i)] = self._find(j)

    def touching(self, region: BaseGeometry) -> list[int]:
        return [i for i, p in enumerate(self.parts) if p.intersects(region)]

    def connected(self, a: BaseGeometry, b: BaseGeometry) -> bool:
        ra = {self._find(i) for i in self.touching(a)}
        return bool(ra & {self._find(i) for i in self.touching(b)})


def _walk_free(ctx: Ctx) -> BaseGeometry:
    free = ctx.rooms_union.difference(ctx.walls_union).difference(ctx.hard_bodies)
    # Wall openings without a leaf ('opening') are part of the floor. Doors are NOT added (that would merge the
    # rooms on both sides into one wide area); they are bridged in the route graph so their (narrow) clear width
    # does not fail the route and widths are measured away from the door leaf.
    return unary_union([free, *[d.box.difference(ctx.hard_bodies) for d in ctx.passable if d.kind == "opening"]])


Region = Callable[[float], BaseGeometry]  # target region as a function of the approach depth


def _door_inside(ctx: Ctx, d: DoorGeom) -> Region:
    """Approach region(s) of a door that lie inside the building."""
    return lambda depth: unary_union([d.approach(s, depth).intersection(ctx.rooms_union) for s in (+1, -1)])


def _static(g: BaseGeometry) -> Region:
    return lambda depth: g


def _route_targets(ctx: Ctx) -> list[tuple[str, Region, list[str]]]:
    targets: list[tuple[str, Region, list[str]]] = []
    zones = {rid: ctx.zone(r) for rid, r in ctx.rooms_by_id.items()}
    living = [rid for rid, z in zones.items() if z == "living"]
    if living:
        targets.append(("living", _static(unary_union([ctx.room_polys[r] for r in living])), living))
    kitchen_items = [it for it in ctx.av.items if it.lib.counter or it.lib.role in ("sink", "hob", "fridge", "oven")]
    zones_k = [it.clearances["front"] for it in kitchen_items if "front" in it.clearances]
    if zones_k:
        targets.append(("kitchen work zone", _static(unary_union(zones_k)), [it.id for it in kitchen_items]))
    else:
        k = [rid for rid, z in zones.items() if z in ("kitchen", "kitchen_dining")]
        if k:
            targets.append(("kitchen (room)", _static(unary_union([ctx.room_polys[r] for r in k])), k))
    for oid in ("O_dining_doors", "O_kitchen_doors"):
        if oid in ctx.doors and ctx.doors[oid].kind in PASSABLE_KINDS:
            targets.append((f"garden door {oid}", _door_inside(ctx, ctx.doors[oid]), [oid]))
    stair = next((f for f in ctx.plan.fixtures if f["id"] == "F_stair"), None)
    if stair:
        minx, miny, maxx, _ = Polygon(stair["polygon"]).bounds
        # the stair rises towards the rear: its foot is the front (low-y) end; target = the landing before it
        free = ctx.rooms_union.difference(ctx.walls_union)
        targets.append(("stair foot F_stair",
                        lambda depth: box(minx, miny - depth, maxx, miny + 100).intersection(free), ["F_stair"]))  # fmt: skip
    for d in ctx.passable:
        if d.kind == "opening":
            continue
        sides = []
        for s in (+1, -1):
            rid = ctx.room_of_point(centre_of(d.approach(s, 300)))
            sides.append((s, zones.get(rid) if rid else None))
        wet = [s for s, z in sides if z in ("wc", "bathroom")]
        if len(wet) == 1:
            targets.append((f"door {d.id} (wc/bathroom)", _side(ctx, d, -wet[0]), [d.id]))
    return targets


def _side(ctx: Ctx, d: DoorGeom, sign: int) -> Region:
    return lambda depth: d.approach(sign, depth).intersection(ctx.rooms_union)


def check_walkways(ctx: Ctx, metrics: dict) -> list[Finding]:
    """Narrowest free width per route from the front door: binary search on the erosion width."""
    out: list[Finding] = []
    start = ctx.doors.get("O_front_door")
    if start is None:
        return [Finding("walkways", "warning", "no O_front_door in the plan: routes not checked")]
    free = _walk_free(ctx)
    start_reg = _door_inside(ctx, start)
    graphs: dict[float, _RouteGraph] = {}

    def ok(width: float, target: Region) -> bool:
        if width not in graphs:
            graphs[width] = _RouteGraph(ctx, free, width)
        g = graphs[width]
        return g.connected(start_reg(g.depth), target(g.depth))

    routes: dict[str, float] = {}
    for name, target, ids in _route_targets(ctx):
        region = target(600)
        if region.is_empty:
            continue
        where = centre_of(region)
        if not ok(ROUTE_MIN, target):
            out.append(Finding("walkways", "error", f"front door -> {name}: no route even {ROUTE_MIN:.0f} mm wide",
                               ["O_front_door", *ids], where))  # fmt: skip
            routes[name] = 0
            continue
        lo, hi = ROUTE_MIN, ROUTE_MAX
        if ok(hi, target):
            lo = hi
        while hi - lo > ROUTE_STEP:
            mid = round((lo + hi) / 2 / ROUTE_STEP) * ROUTE_STEP
            if mid in (lo, hi):
                break
            lo, hi = (mid, hi) if ok(mid, target) else (lo, mid)
        routes[name] = lo
        label = f">= {lo:.0f}" if lo >= ROUTE_MAX else f"{lo:.0f}"
        sev = "error" if lo < ROUTE_ERROR else "warning" if lo < ROUTE_WARN else "info"
        out.append(Finding("walkways", sev, f"front door -> {name}: narrowest free width {label} mm "
                           f"(guidance >= {ROUTE_WARN:.0f}, minimum {ROUTE_ERROR:.0f}; doorways excluded)",
                           ["O_front_door", *ids], where))  # fmt: skip
    metrics["routes_mm"] = routes
    return out


# --- 5. door swings -------------------------------------------------------------------------------------------
def check_door_swings(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    changed = {o["id"] for o in ctx.av.added_openings} | {m["after"]["id"] for m in ctx.av.modified_openings}
    swings: dict[str, BaseGeometry] = {}
    for d in ctx.doors.values():
        if d.kind not in SWING_KINDS:
            continue
        polys = d.swing_polygons()
        if not polys:
            if d.id in changed:
                out.append(Finding("door_swings", "info", f"{d.id}: swing not specified (cannot check the leaf)",
                                   [d.id], pt(d.centre)))  # fmt: skip
            continue
        sw = unary_union(polys)
        swings[d.id] = sw
        z_top = float(d.opening.get("sill", 0)) + float(d.opening.get("height", 2100))
        inner = sw.buffer(-TOL)
        for it in ctx.av.items:
            if is_rug(it) or it.z0 >= z_top or not it.footprint.intersects(inner):
                continue
            ov = it.footprint.intersection(inner)
            sev = "warning" if it.lib.soft else "error"
            out.append(Finding("door_swings", sev, f"{d.id}: door leaf sweeps into {it.id} ({it.lib.key})",
                               [d.id, it.id], centre_of(ov)))  # fmt: skip
        own = ctx.wall_solids[d.wall["id"]]
        walls = [w for w, ws in ctx.wall_solids.items() if w != d.wall["id"] and ws.intersects(inner.difference(own))]
        if walls:
            out.append(Finding("door_swings", "warning", f"{d.id}: door leaf hits wall(s) {', '.join(walls)}",
                               [d.id, *walls], pt(d.centre)))  # fmt: skip
        outside = inner.difference(ctx.building.buffer(TOL))
        if outside.area > 0.05 * inner.area and not str(d.wall.get("type", "")).startswith("exterior"):
            out.append(Finding("door_swings", "warning", f"{d.id}: door leaf swings outside the rooms", [d.id],
                               pt(d.centre)))  # fmt: skip
    ids = list(swings)
    for i, a in enumerate(ids):
        for b in ids[i + 1 :]:
            ov = swings[a].intersection(swings[b])
            if ov.area > 1:
                out.append(Finding("door_swings", "warning", f"door swings of {a} and {b} collide", [a, b],
                                   centre_of(ov)))  # fmt: skip
    return out
