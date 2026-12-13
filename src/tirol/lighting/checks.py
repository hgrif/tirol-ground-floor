"""Checks for a lighting & electrical plan against its composed variant.

Guidance, not law: NEN 1010 sets safety rules, not how many lights or sockets a home needs. The numbers here are
common Dutch / residential practice and are reported as warnings / info, never as errors (errors = broken refs).

- Light output per room as lm per m2 of floor, against a target per zone (rough rule of thumb, e.g. living
  ~100-200, kitchen ~300, dining ~200). Estimated average illuminance = lm/m2 x 0.4 (utilisation 0.5 x maintenance
  0.8). A first sanity check, not a lighting calculation.
- Ceiling construction: the 1985 house has a concrete slab with cast-in cables at unknown positions (no recessed
  fittings); the extension has plasterboard on timber joists; the lichtstraat has no ceiling to fix to; the old
  shed's ceiling is unknown.
- Pendants: underside 550-800 above a table, 650-850 above a worktop, else >= 2000 (head height).
- Worktop task light: >= 300 lm per metre of counter from fittings within 400 mm of it.
- Every room with switched light has a switch for it within 1000 mm; every exterior door has one inside.
- Circuits: <= 10 points per general circuit (common Dutch practice); dedicated circuits carry one point; hob,
  oven(s) and dishwasher get a socket on a dedicated circuit near them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from tirol.design.apply import AppliedVariant
from tirol.design.checks_common import BASE_ZONES, Finding
from tirol.export import opening_boxes
from tirol.lighting.model import LIGHT_TYPES, LightingPlan, PlacedFixture, place_fixtures
from tirol.plan import Plan, footprint, room_polygon, wall_solid
from tirol.products import PRODUCTS_DIR

HOUSE_SLAB = box(0, 0, 5200, 8400)  # fallback 1985 house inner 5200 x 8400 (1985 drawing p.16): concrete 1st-floor slab


def house_slab(plan: Plan) -> Polygon:
    """Derive the 1985 concrete 1st-floor slab polygon dynamically from plan walls (falling back to HOUSE_SLAB)."""
    walls = {w["id"]: w for w in plan.walls}
    if {"W_left", "W_party", "W_front", "W_rear_orig"} <= walls.keys():
        x0 = float(walls["W_left"]["path"][0][0])
        x1 = float(walls["W_party"]["path"][0][0])
        y0 = float(walls["W_front"]["path"][0][1])
        y1 = float(walls["W_rear_orig"]["path"][0][1])
        if x1 > x0 and y1 > y0:
            return box(x0, y0, x1, y1)
    return HOUSE_SLAB


LM_PER_M2 = {  # target light output per zone (lm/m2), residential rule of thumb
    "living": 150, "kitchen": 300, "dining": 200, "kitchen_dining": 250, "study": 300, "bedroom": 100,
    "hall": 100, "circulation": 100, "stair": 100, "wc": 150, "bathroom": 300, "utility": 150,
    "storage": 75, "technical": 50, "other": 100,
}  # fmt: skip
UTILISATION = 0.5 * 0.8
MAX_POINTS = 10
SWITCH_REACH = 1000.0
DEDICATED_ROLES = ("hob", "oven", "oven_compact", "dishwasher")
PLUG_ROLES = ("fridge", "freezer")
SOCKET_MIN = {"living": 5, "dining": 2, "kitchen_dining": 4, "study": 3, "bedroom": 3, "hall": 1}


@dataclass
class RoomLight:
    room: str
    name: str
    zone: str | None
    area_m2: float
    lumens: float
    target: float | None  # lm/m2

    @property
    def lm_per_m2(self) -> float:
        return self.lumens / self.area_m2 if self.area_m2 else 0.0

    @property
    def lux(self) -> float:
        return self.lm_per_m2 * UTILISATION


@dataclass
class LightingReport:
    variant: str
    findings: list[Finding]
    rooms: list[RoomLight]
    fixtures: list[PlacedFixture]
    circuit_points: dict[str, int] = field(default_factory=dict)
    ceiling_zone: dict[str, str] = field(default_factory=dict)  # fixture id -> zone

    def count(self, sev: str) -> int:
        return sum(f.severity == sev for f in self.findings)

    @property
    def ok(self) -> bool:
        return self.count("error") == 0


class _Geo:
    def __init__(self, av: AppliedVariant):
        self.av = av
        self.rooms = {r["id"]: r for r in av.plan.rooms}
        self.room_polys = {rid: room_polygon(r) for rid, r in self.rooms.items()}
        self.walls = unary_union([wall_solid(w) for w in av.plan.walls])
        self.opening_boxes = opening_boxes(av.plan)
        by_wall_full: dict[str, list[Polygon]] = {}
        walls_by_id = {w["id"]: w for w in av.plan.walls}
        for b in self.opening_boxes:
            wid = b.get("wall")
            if wid and wid in walls_by_id and b.get("z1", 2100) >= walls_by_id[wid].get("height", 2450) - 50:
                by_wall_full.setdefault(wid, []).append(_box_poly(b))
        ceil_solids = []
        for w in av.plan.walls:
            if w.get("height", 2450) < 2000:
                continue
            sol = wall_solid(w)
            if cuts := by_wall_full.get(w["id"]):
                sol = sol.difference(unary_union(cuts))
            if not sol.is_empty:
                ceil_solids.append(sol)
        self.ceiling_walls = unary_union(ceil_solids) if ceil_solids else Polygon()
        self.building = unary_union([footprint(av.plan), *self.room_polys.values()])
        self.house_slab = house_slab(av.base)
        self.rooflights = [
            Polygon(rf["polygon"]) for rf in av.plan.roof_features if rf.get("kind") == "rooflight_strip"
        ]
        base_shed = next((r for r in av.base.rooms if r["id"] == "R_kast"), None)
        self.shed = room_polygon(base_shed) if base_shed else None
        self.items = {it.id: it for it in av.items}

    def zone_of_room(self, rid: str) -> str | None:
        return self.rooms[rid].get("zone") or BASE_ZONES.get(rid)

    def room_of(self, p: tuple[float, float], reach: float = 400) -> str | None:
        pt = Point(p)
        for rid, poly in self.room_polys.items():
            if poly.contains(pt):
                return rid
        near = [(poly.distance(pt), rid) for rid, poly in self.room_polys.items()]
        d, rid = min(near) if near else (math.inf, None)
        return rid if d <= reach else None

    def ceiling(self, p: tuple[float, float]) -> str:
        pt = Point(p)
        if any(rl.buffer(1).contains(pt) for rl in self.rooflights):
            return "rooflight"
        if self.house_slab.buffer(1).contains(pt):
            return "concrete"
        if self.shed is not None and self.shed.buffer(1).contains(pt):
            return "unknown"
        return "timber"


def _fixture_room_lumens(f: PlacedFixture, g: _Geo) -> dict[str, float]:
    """Split a fixture's lumens across the room(s) it illuminates (multi-room tracks & strips)."""
    if f.spec.outdoor:
        return {}
    if f.type.linear:
        if f.type.mount == "track" and f.points:
            per_spot = f.lumens / len(f.points)
            out: dict[str, float] = {}
            for q in f.points:
                rid = g.room_of(q)
                if rid:
                    out[rid] = out.get(rid, 0.0) + per_spot
            if out:
                return out
        elif f.length > 0:
            line = LineString(f.spec.path)
            lens = {rid: line.intersection(poly).length for rid, poly in g.room_polys.items()}
            lens = {rid: ln for rid, ln in lens.items() if ln > 1e-6}
            total = sum(lens.values())
            if total > 1e-6:
                return {rid: f.lumens * ln / total for rid, ln in lens.items()}
    rid = g.room_of(f.anchor)
    return {rid: f.lumens} if rid else {}


def _exterior_door_room(b: dict, g: _Geo) -> str | None:
    """Return the interior room an exterior door opens into (by inward approach), or None for interior doors."""
    door = _box_poly(b)
    if g.building.buffer(-1).contains(door.buffer(200)):
        return None
    cx, cy = b["center"]
    ang = b["angle_rad"]
    nx, ny = -math.sin(ang), math.cos(ang)
    half_d = b["depth"] / 2.0
    for step in (150.0, 350.0):
        off = half_d + step
        inward_pts = [
            pt for sgn in (1.0, -1.0) if g.building.contains(pt := Point(cx + sgn * nx * off, cy + sgn * ny * off))
        ]
        for pt in inward_pts:
            for rid, poly in g.room_polys.items():
                if poly.contains(pt):
                    return rid
    rids = [rid for rid, poly in g.room_polys.items() if poly.distance(door) < 160]
    if not rids:
        return None
    ref = Point(cx, cy)
    for sgn in (1.0, -1.0):
        pt = Point(cx + sgn * nx * (half_d + 150.0), cy + sgn * ny * (half_d + 150.0))
        if g.building.contains(pt):
            ref = pt
            break
    return min(rids, key=lambda rid: g.room_polys[rid].distance(ref))


def _shape(f: PlacedFixture):
    return Point(f.points[0]) if len(f.points) == 1 and not f.type.linear else LineString(f.spec.path or f.points)


def check_lighting(av: AppliedVariant, lp: LightingPlan) -> LightingReport:
    g = _Geo(av)
    out: list[Finding] = []

    def add(check, sev, msg, ids=(), where=None):
        out.append(Finding(f"lighting_{check}", sev, msg, list(ids), where))

    # --- references -------------------------------------------------------------------------------------------
    groups = {gr.id: gr for gr in lp.groups}
    circuits = {c.id: c for c in lp.circuits}
    ids = [x.id for x in [*lp.circuits, *lp.groups, *lp.fixtures, *lp.switches, *lp.sockets]]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        add("refs", "error", f"id {dup} is used more than once", [dup])
    for f in lp.fixtures:
        if f.group not in groups:
            add("refs", "error", f"{f.id}: unknown group {f.group}", [f.id])
        if f.product and not (PRODUCTS_DIR / f"{f.product}.json").exists():
            add("refs", "error", f"{f.id}: unknown product {f.product} (model/products/)", [f.id])
        if f.circuit is not None and f.circuit not in circuits:
            add("refs", "error", f"{f.id}: unknown circuit {f.circuit}", [f.id])
        if f.circuit is None and LIGHT_TYPES[f.type].mount != "plug":
            add("refs", "warning", f"{f.id}: fixed fitting without a circuit", [f.id])
        if f.item is not None and f.item not in g.items:
            add("refs", "error", f"{f.id}: item {f.item} is not in variant {av.name}", [f.id])
    for s in lp.switches:
        for gid in s.controls:
            if gid not in groups:
                add("refs", "error", f"{s.id}: controls unknown group {gid}", [s.id])
    for k in lp.sockets:
        if k.kind != "data" and k.circuit is None:
            add("refs", "warning", f"{k.id}: socket without a circuit", [k.id])
        if k.circuit is not None and k.circuit not in circuits:
            add("refs", "error", f"{k.id}: unknown circuit {k.circuit}", [k.id])
        if k.switched_by is not None and k.switched_by not in groups:
            add("refs", "error", f"{k.id}: switched_by unknown group {k.switched_by}", [k.id])
    if any(x.severity == "error" for x in out):
        return LightingReport(av.name, out, [], [])

    fixtures = place_fixtures(lp, g.items)
    switched = {gid for s in lp.switches for gid in s.controls}
    for gr in lp.groups:
        members = [f for f in fixtures if f.spec.group == gr.id]
        if not members:
            add("refs", "warning", f"group {gr.id} has no fixtures", [gr.id])
        if gr.control == "switch" and gr.id not in switched:
            plug_only = members and all(f.type.mount == "plug" for f in members)
            if not plug_only:
                add("switches", "warning", f"group {gr.id} ({gr.name}) is not on any switch", [gr.id])

    # --- placement and ceiling construction ---------------------------------------------------------------------
    zones: dict[str, str] = {}
    on_slab: list[str] = []
    for f in fixtures:
        p = f.anchor
        zones[f.id] = g.ceiling(p)
        if f.spec.outdoor:
            if g.building.buffer(-50).contains(Point(p)):
                add("placement", "warning", f"{f.id}: outdoor fitting lies inside the building", [f.id], p)
            continue
        if g.room_of(p) is None:
            add("placement", "warning", f"{f.id}: not in (or against) any room", [f.id], p)
        if f.type.linear:
            line = LineString(f.spec.path)
            if g.walls.contains(line):
                add("placement", "warning", f"{f.id}: runs inside a wall", [f.id], p)
            else:
                wall_geom = g.ceiling_walls if f.type.ceiling else g.walls
                inter = line.intersection(wall_geom.buffer(-5))
                if inter.length > 5.0:
                    add("placement", "warning", f"{f.id}: crosses a solid wall ({inter.length:.0f} mm)", [f.id], p)
        elif g.walls.buffer(-5).contains(Point(p)):
            add("placement", "warning", f"{f.id}: sits inside a wall", [f.id], p)
        if not f.type.ceiling:
            continue
        zs = {g.ceiling(q) for q in f.points}
        if "rooflight" in zs:
            add("ceiling", "warning",
                f"{f.id} ({f.type.name}) hangs under the lichtstraat: no ceiling to fix it to and no cable route "
                "through the translucent roof. Move it, or hang it from the lightwell edge / a beam.", [f.id], p)  # fmt: skip
        if "concrete" in zs and f.type.mount == "recessed":
            add("ceiling", "warning",
                f"{f.id}: recessed in the concrete 1st-floor slab (cast-in cables at unknown positions). Use a "
                "surface fitting, or a lowered ceiling / koof here.", [f.id], p)  # fmt: skip
        if "concrete" in zs and f.type.mount in ("surface", "pendant", "track"):
            on_slab.append(f.id)
        if "unknown" in zs:
            add(
                "ceiling",
                "info",
                f"{f.id}: ceiling construction of the old shed unknown (measure / open up).",
                [f.id],
                p,
            )

    if on_slab:
        add("ceiling", "info",
            f"{len(on_slab)} fittings on the concrete slab ({', '.join(on_slab)}): feed each from an existing "
            "ceiling point or a surface cable duct, no new chases in the slab.", on_slab)  # fmt: skip

    # --- light output per room ----------------------------------------------------------------------------------
    per_room: dict[str, float] = {}
    fixture_rooms: dict[str, dict[str, float]] = {}
    for f in fixtures:
        split = _fixture_room_lumens(f, g)
        fixture_rooms[f.id] = split
        for rid, lm in split.items():
            per_room[rid] = per_room.get(rid, 0.0) + lm
    rooms: list[RoomLight] = []
    for rid, r in g.rooms.items():
        zone = g.zone_of_room(rid)
        target = lp.targets.get(rid, LM_PER_M2.get(zone) if zone else None)
        rl = RoomLight(rid, r.get("name_en", rid), zone, g.room_polys[rid].area / 1e6, per_room.get(rid, 0.0), target)
        rooms.append(rl)
        if target is None:
            continue
        if rl.lumens == 0:
            if zone not in ("storage", "technical"):
                add("light_level", "warning", f"{rid} ({rl.name}): no light at all", [rid], _centre(g.room_polys[rid]))
            continue
        ratio = rl.lm_per_m2 / target
        msg = (f"{rid} ({rl.name}): {rl.lumens:.0f} lm on {rl.area_m2:.1f} m2 = {rl.lm_per_m2:.0f} lm/m2 "
               f"(target {target:.0f}, ~{rl.lux:.0f} lux average)")  # fmt: skip
        if ratio < 0.6:
            add("light_level", "warning", msg + ": too little light", [rid], _centre(g.room_polys[rid]))
        elif ratio < 0.85:
            add("light_level", "info", msg + ": on the low side", [rid])

    # --- pendants -----------------------------------------------------------------------------------------------
    for f in fixtures:
        if f.type.mount != "pendant" or f.z is None:
            continue
        p = Point(f.anchor)
        below = [it for it in av.items if it.footprint.contains(p) and (it.z0 + it.h) < 1300 and not it.lib.soft]
        if f.spec.item and f.spec.z is not None and abs(g.items[f.spec.item].z0 - f.spec.z) > 1:
            add("pendants", "info",
                f"{f.id}: planned underside {f.spec.z:.0f}, but item {f.spec.item} is modelled at "
                f"{g.items[f.spec.item].z0:.0f} (library default): the renders show it at that height.", [f.id])  # fmt: skip
        if below:
            it = max(below, key=lambda i: i.z0 + i.h)
            top = it.z0 + it.h
            gap = f.z - top
            lo, hi = (650, 850) if it.lib.counter else (550, 800)
            if not lo <= gap <= hi:
                add("pendants", "warning",
                    f"{f.id}: underside {gap:.0f} above {it.id} (aim {lo}-{hi}): hang it at ~{top + (lo + hi) / 2:.0f}",
                    [f.id, it.id], f.anchor)  # fmt: skip
        elif f.z < 2000:
            add("pendants", "warning", f"{f.id}: underside at {f.z:.0f} over open floor (head height, aim >= 2000)",
                [f.id], f.anchor)  # fmt: skip

    # --- worktop task light -------------------------------------------------------------------------------------
    for it in av.items:
        if not it.lib.counter:
            continue
        near = [f for f in fixtures if f.type.mount != "plug" and not f.spec.outdoor
                and _shape(f).distance(it.footprint) <= 400]  # fmt: skip
        lm = sum(_lumens_near(f, it.footprint) for f in near)
        need = 300 * it.w / 1000
        sev = "warning" if lm < need else "info"
        add("task_light", sev,
            f"{it.id}: {lm:.0f} lm of task light within 400 mm of the worktop ({need:.0f} needed for {it.w / 1000:.1f} m)",
            [it.id, *(f.id for f in near)], (it.spec.x, it.spec.y) if sev == "warning" else None)  # fmt: skip

    # --- switches -------------------------------------------------------------------------------------------------
    group_rooms: dict[str, set[str]] = {}
    for f in fixtures:
        for rid in fixture_rooms.get(f.id, ()):
            group_rooms.setdefault(f.spec.group, set()).add(rid)
    for s in lp.switches:
        if g.walls.distance(Point(s.x, s.y)) > 200:
            add("switches", "warning", f"{s.id}: not on a wall (> 200 mm from any wall face)", [s.id], (s.x, s.y))
    room_switched_groups: dict[str, set[str]] = {}
    for gid, rids in group_rooms.items():
        if groups[gid].control == "switch":
            for rid in rids:
                room_switched_groups.setdefault(rid, set()).add(gid)
    for rid, gids in room_switched_groups.items():
        poly = g.room_polys[rid]
        ok = [s for s in lp.switches if set(s.controls) & gids and poly.distance(Point(s.x, s.y)) <= SWITCH_REACH]
        if not ok:
            add("switches", "warning", f"{rid}: no switch for its light within {SWITCH_REACH:.0f} mm of the room",
                [rid], _centre(poly))  # fmt: skip
    for b in g.opening_boxes:
        if b["kind"] not in ("door", "door_pair", "sliding_door"):
            continue
        rid = _exterior_door_room(b, g)
        if not rid:
            continue
        door = _box_poly(b)
        rpoly = g.room_polys[rid]
        gids = room_switched_groups.get(rid, set())
        near = [
            s
            for s in lp.switches
            if door.distance(Point(s.x, s.y)) <= SWITCH_REACH and rpoly.distance(Point(s.x, s.y)) <= 200
        ]
        if gids and not any(set(s.controls) & gids for s in near):
            add("switches", "warning", f"exterior door {b['id']}: no switch for {rid}'s light within "
                f"{SWITCH_REACH:.0f} mm inside it", [b["id"], rid], tuple(b["center"]))  # fmt: skip

    # --- circuits, sockets, appliances --------------------------------------------------------------------------
    points: dict[str, list[str]] = {c: [] for c in circuits}
    for f in lp.fixtures:
        if f.circuit:
            points[f.circuit].append(f.id)
    for k in lp.sockets:
        if k.circuit:
            points[k.circuit].append(k.id)
    for cid, pts in points.items():
        c = circuits[cid]
        if c.kind == "dedicated" and len(pts) != 1:
            add("circuits", "warning", f"{cid} ({c.name}): dedicated circuit with {len(pts)} points", [cid, *pts])
        elif c.kind != "dedicated" and len(pts) > MAX_POINTS:
            add("circuits", "warning", f"{cid} ({c.name}): {len(pts)} points (> {MAX_POINTS}): split it", [cid])
        if not pts:
            add("circuits", "info", f"{cid} ({c.name}): no points", [cid])
    for it in av.items:
        for role, p in it.feature_points().items():
            if role not in DEDICATED_ROLES + PLUG_ROLES:
                continue
            cand = [k for k in lp.sockets if k.appliance == role and math.dist((k.x, k.y), p) <= 2500]
            if role in DEDICATED_ROLES:
                ok = [k for k in cand if k.circuit and circuits[k.circuit].kind == "dedicated"]
                if not ok:
                    add("appliances", "warning", f"{it.id}: {role} has no socket on a dedicated circuit nearby",
                        [it.id], p)  # fmt: skip
            elif not cand:
                add("appliances", "info", f"{it.id}: {role} has no socket marked for it nearby", [it.id])
    support_items = [
        it for it in av.items if it.lib.counter or it.lib.category in ("kitchen", "storage", "appliance", "technical")
    ]
    for k in lp.sockets:
        pt = Point(k.x, k.y)
        if k.kind == "outdoor":
            if g.building.buffer(-50).contains(pt):
                add("sockets", "warning", f"{k.id}: outdoor socket lies inside the building", [k.id], (k.x, k.y))
            continue
        if not g.building.buffer(150).contains(pt):
            add("sockets", "warning", f"{k.id}: socket lies outside the building footprint", [k.id], (k.x, k.y))
            continue
        if k.kind != "floor":
            dw = g.walls.distance(pt)
            di = min((it.footprint.distance(pt) for it in support_items), default=math.inf)
            if min(dw, di) > 200:
                add(
                    "sockets",
                    "warning",
                    f"{k.id}: not on a wall, counter or cabinet (> 200 mm from any)",
                    [k.id],
                    (k.x, k.y),
                )
            for b in g.opening_boxes:
                if b["kind"] not in ("door", "door_pair", "sliding_door", "window", "opening"):
                    continue
                if not (b.get("z0", 0) <= k.z <= b.get("z1", 2100)):
                    continue
                dx, dy = k.x - b["center"][0], k.y - b["center"][1]
                ca, sa = math.cos(b["angle_rad"]), math.sin(b["angle_rad"])
                u = dx * ca + dy * sa
                v = -dx * sa + dy * ca
                if abs(u) < b["length"] / 2.0 and abs(v) <= b["depth"] / 2.0 + 30.0:
                    add(
                        "sockets",
                        "warning",
                        f"{k.id}: sits inside opening {b['id']} ({b['kind']}, "
                        f"z={b.get('z0', 0):.0f}-{b.get('z1', 2100):.0f} vs socket z={k.z:.0f})",
                        [k.id, b["id"]],
                        (k.x, k.y),
                    )
                    break

    sock_rooms: dict[str, int] = {}
    for k in lp.sockets:
        if k.kind == "data" or k.appliance:
            continue
        rid = g.room_of((k.x, k.y))
        if rid:
            sock_rooms[rid] = sock_rooms.get(rid, 0) + 1
    for rid in g.rooms:
        need = SOCKET_MIN.get(g.zone_of_room(rid) or "")
        if need and sock_rooms.get(rid, 0) < need:
            add("sockets", "warning", f"{rid}: {sock_rooms.get(rid, 0)} socket boxes (aim >= {need})", [rid],
                _centre(g.room_polys[rid]))  # fmt: skip
    for it in av.items:
        if it.lib.counter and it.feature_points():
            rid = it.room or g.room_of((it.spec.x, it.spec.y))
            n = sum(1 for k in lp.sockets if k.kind in ("worktop", "wall") and k.z >= 850 and not k.appliance
                    and it.footprint.buffer(600).contains(Point(k.x, k.y)))  # fmt: skip
            if n < 3:
                add(
                    "sockets",
                    "warning",
                    f"{it.id}: {n} worktop socket boxes (aim >= 3)",
                    [it.id, *([rid] if rid else [])],
                )

    return LightingReport(av.name, out, rooms, fixtures, {c: len(p) for c, p in points.items()}, zones)


def _lumens_near(f: PlacedFixture, area) -> float:
    """Share of a linear fixture's output that runs within 400 mm of the area; whole output for point fittings."""
    if not f.type.linear or f.length == 0:
        return f.lumens
    line = LineString(f.spec.path)
    return f.lumens * line.intersection(area.buffer(400)).length / line.length


def _box_poly(b: dict) -> Polygon:
    ca, sa = math.cos(b["angle_rad"]), math.sin(b["angle_rad"])
    hl, hd = b["length"] / 2, b["depth"] / 2
    cx, cy = b["center"]
    return Polygon(
        [(cx + ca * u - sa * v, cy + sa * u + ca * v) for u, v in [(-hl, -hd), (hl, -hd), (hl, hd), (-hl, hd)]]
    )


def _centre(poly) -> tuple[float, float]:
    p = poly.representative_point()
    return (p.x, p.y)


def report_text(rep: LightingReport, lp: LightingPlan) -> str:
    lines = [f"# Lighting plan: {rep.variant}", "", f"{lp.title} ({lp.status})", "",
             f"Checks: {rep.count('error')} errors · {rep.count('warning')} warnings · {rep.count('info')} info", ""]  # fmt: skip
    if lp.notes:
        lines += ["## Notes", "", *[f"- {n}" for n in lp.notes], ""]
    lines += [
        "## Light per room",
        "",
        "| room | zone | m² | lm | lm/m² | target | ~lux |",
        "|---|---|--:|--:|--:|--:|--:|",
    ]
    for r in rep.rooms:
        if r.target is None and not r.lumens:
            continue
        tgt = f"{r.target:.0f}" if r.target else "–"
        lines.append(f"| {r.room} {r.name} | {r.zone or '–'} | {r.area_m2:.1f} | {r.lumens:.0f} | "
                     f"{r.lm_per_m2:.0f} | {tgt} | {r.lux:.0f} |")  # fmt: skip
    lines += [
        "",
        "## Switching groups",
        "",
        "| group | name | fixtures | lm | dim | switched from |",
        "|---|---|--:|--:|---|---|",
    ]
    for gr in lp.groups:
        fs = [f for f in rep.fixtures if f.spec.group == gr.id]
        sw = ", ".join(s.id for s in lp.switches if gr.id in s.controls) or (
            "on the fitting" if gr.control == "local" else "–"
        )
        lines.append(f"| {gr.id} | {gr.name} | {len(fs)} | {sum(f.lumens for f in fs):.0f} | "
                     f"{'yes' if gr.dimmable else ''} | {sw} |")  # fmt: skip
    lines += ["", "## Circuits (groepen)", "", "| circuit | name | kind | points |", "|---|---|---|--:|"]
    for c in lp.circuits:
        ph = f", {c.phases}-phase" if c.phases > 1 else ""
        lines.append(f"| {c.id} | {c.name} | {c.kind}{ph} | {rep.circuit_points.get(c.id, 0)} |")
    lines += ["", "## Findings", ""]
    for i, f in enumerate(rep.findings, 1):
        lines.append(f"{i}. **{f.severity}** [{f.check}] {f.message}")
    return "\n".join(lines) + "\n"
