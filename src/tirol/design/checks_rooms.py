"""Room/program checks: kitchen, sanitary, drains vs soil stack, structure, floor build-up, metrics."""

from __future__ import annotations

import math
from collections import defaultdict

from shapely import affinity, maximum_inscribed_circle
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from tirol.design.apply import DRAIN_ROLES, PlacedItem, soil_stack_point
from tirol.design.checks_common import (
    HABITABLE_ZONES,
    PARTY_END_WALLS,
    TOL,
    Ctx,
    Finding,
    Pt,
    centre_of,
    is_rug,
    load_bearing_state,
    pt,
)
from tirol.design.kitchen import rule
from tirol.plan import wall_solid

# kitchen: values (with sources) live in tirol.design.kitchen.RULES
LEG_MIN, LEG_MAX = rule("triangle_leg_min"), rule("triangle_leg_max")
SUM_MIN, SUM_MAX = rule("triangle_sum_min"), rule("triangle_sum_max")
COUNTER_MIN = rule("counter_min")
HOB_W, SINK_W = rule("assumed_hob_w"), rule("assumed_sink_w")  # for landing / prep-space measurements
HOB_LANDING = rule("hob_landing")
SINK_HOB_GAP = rule("sink_hob_gap")
ISLAND_WARN, ISLAND_ERROR = rule("island_warn"), rule("island_error")
# owner's appliance programme for every option (2026-12-04): large fridge + large freezer, each in a tall unit;
# dishwasher; two ovens (one full-size, one compact combi-microwave); electric (induction) hob; sink with tap
KITCHEN_PROGRAM = ("sink", "hob", "dishwasher", "fridge", "freezer", "oven", "oven_compact")
TALL_ROLES = ("fridge", "freezer")
TALL_MIN_H = rule("tall_min_h")  # a 178 cm integrated niche + plinth needs a column of ~1.9-2.0 m

# sanitary (Bouwbesluit 2012 / Bbl; NEN 1814 / Woonkeur practice)
WC_MIN = (850.0, 1200.0)
BATH_MIN_AREA, BATH_MIN_W = 1.6e6, 800.0
TURNING_D = 1500.0
KOOF_MAX_H = 1500  # walls up to this height count as a koof / voorzetwand (half-height, room continues above)

# drains
TOILET_FAR = 4000.0
CLEAR_HEIGHT_WARN = 2300.0
CURRENT_RISER = 2700.0 / 14  # ~13-14 risers for 2700 floor-to-floor (F_stair note)


def _sorted_dims(poly: Polygon) -> tuple[float, float]:
    rect = poly.minimum_rotated_rectangle
    c = list(rect.exterior.coords)
    a, b = math.dist(c[0], c[1]), math.dist(c[1], c[2])
    return (min(a, b), max(a, b))


def _roles(ctx: Ctx) -> dict[str, list[tuple[PlacedItem, Pt]]]:
    out: dict[str, list[tuple[PlacedItem, Pt]]] = defaultdict(list)
    for it in ctx.av.items:
        for role, p in it.feature_points().items():
            out[role].append((it, p))
    return out


# --- 6. kitchen -----------------------------------------------------------------------------------------------
def _runs(ctx: Ctx) -> list[list[PlacedItem]]:
    """Counter items grouped into runs: same rotation and touching (freestanding counters stay on their own)."""
    items = [it for it in ctx.av.items if it.lib.counter]
    groups: list[list[PlacedItem]] = []
    visited: set[int] = set()
    for idx, it in enumerate(items):
        if idx in visited:
            continue
        visited.add(idx)
        if it.lib.freestanding:
            groups.append([it])
            continue
        rot = it.spec.rotation % 360
        comp = [it]
        queue = [it]
        while queue:
            cur = queue.pop()
            for j, cand in enumerate(items):
                if j in visited or cand.lib.freestanding:
                    continue
                if cand.spec.rotation % 360 == rot and cur.footprint.distance(cand.footprint) < 20:
                    visited.add(j)
                    comp.append(cand)
                    queue.append(cand)
        groups.append(comp)
    return groups


def _axis(it: PlacedItem) -> tuple[float, float]:
    a = math.radians(it.spec.rotation)
    return (math.cos(a), math.sin(a))


def check_kitchen(ctx: Ctx, metrics: dict) -> list[Finding]:
    out: list[Finding] = []
    roles = _roles(ctx)
    islands = [it for it in ctx.av.items if it.lib.freestanding]
    counters = [it for it in ctx.av.items if it.lib.counter]
    if not counters and not any(r in roles for r in ("sink", "hob", "fridge")):
        return out

    # appliance programme (only once a kitchen is modelled: at least one appliance placed)
    missing = [r for r in KITCHEN_PROGRAM if r not in roles]
    if missing and len(missing) < len(KITCHEN_PROGRAM):
        out.append(Finding("kitchen", "error", f"kitchen programme incomplete: no {', '.join(missing)} placed "
                           f"(owner: fridge + freezer in tall units, dishwasher, 2 ovens, induction hob, sink)"))  # fmt: skip
    for r in TALL_ROLES:
        for it, p in roles.get(r, []):
            if it.h < TALL_MIN_H:
                out.append(Finding("kitchen", "warning", f"{r} in {it.id} ({it.h:.0f} high) is not in a tall unit "
                                   f"(>= {TALL_MIN_H:.0f}; owner wants a large {r} in a tall cabinet)", [it.id], pt(p)))  # fmt: skip
    for r in KITCHEN_PROGRAM:
        if len(ids := list(dict.fromkeys(it.id for it, _ in roles.get(r, [])))) > 1:
            out.append(Finding("kitchen", "info", f"{r} placed more than once: {', '.join(ids)}", ids))
    if not missing:
        where = {r: "+".join(dict.fromkeys(it.id for it, _ in roles[r])) for r in KITCHEN_PROGRAM}
        out.append(
            Finding("kitchen", "info", "kitchen programme complete: " + ", ".join(f"{r} {w}" for r, w in where.items()))
        )

    # work triangle
    if all(r in roles for r in ("sink", "hob", "fridge")):
        (si, s), (hi, h), (fi, f) = roles["sink"][0], roles["hob"][0], roles["fridge"][0]
        legs = {"sink-hob": (s, h), "hob-fridge": (h, f), "fridge-sink": (f, s)}
        lengths = {k: math.dist(a, b) for k, (a, b) in legs.items()}
        total = sum(lengths.values())
        metrics["work_triangle"] = {k: round(v) for k, v in lengths.items()} | {"sum": round(total)}
        bad = [k for k, v in lengths.items() if not LEG_MIN <= v <= LEG_MAX]
        ids = list(dict.fromkeys([si.id, hi.id, fi.id]))
        legs_txt = ", ".join(f"{k} {v:.0f}" for k, v in lengths.items())
        if bad or not SUM_MIN <= total <= SUM_MAX:
            out.append(Finding("kitchen", "warning", f"work triangle outside guidance (legs {LEG_MIN:.0f}-"
                               f"{LEG_MAX:.0f}, sum {SUM_MIN:.0f}-{SUM_MAX:.0f}): {legs_txt}, sum {total:.0f} mm",
                               ids, pt(Polygon([s, h, f]).centroid.coords[0]) if total else pt(s)))  # fmt: skip
        else:
            out.append(Finding("kitchen", "info", f"work triangle OK: {legs_txt}, sum {total:.0f} mm", ids, pt(s)))
        for k, (a, b) in legs.items():
            line = LineString([a, b])
            for isl in islands:
                body = isl.footprint
                if body.buffer(1).contains(Point(a)) or body.buffer(1).contains(Point(b)):
                    continue
                if line.intersection(body).length > 100:
                    out.append(Finding("kitchen", "warning", f"work-triangle leg {k} crosses {isl.id} ({isl.lib.key})",
                                       list(dict.fromkeys([isl.id, *ids])), centre_of(line.intersection(body))))  # fmt: skip
    else:
        missing = [r for r in ("sink", "hob", "fridge") if r not in roles]
        out.append(Finding("kitchen", "info", f"work triangle not computed: no {', '.join(missing)} placed"))

    # counter length
    total_counter = sum(it.w for it in counters)
    metrics["counter_length_mm"] = round(total_counter)
    if counters and total_counter < COUNTER_MIN:
        out.append(Finding("kitchen", "warning", f"total counter length {total_counter:.0f} mm < {COUNTER_MIN:.0f}",
                           [it.id for it in counters], pt((counters[0].spec.x, counters[0].spec.y))))  # fmt: skip

    # landing space and sink-hob gap along each run
    for run in _runs(ctx):
        ux, uy = _axis(run[0])
        o = (run[0].spec.x, run[0].spec.y)

        def t(p: Pt, ux: float = ux, uy: float = uy, o: Pt = o) -> float:
            return (p[0] - o[0]) * ux + (p[1] - o[1]) * uy

        ts = [t(c) for it in run for c in it.footprint.exterior.coords]
        t0, t1 = min(ts), max(ts)
        ids = [it.id for it in run]
        pts = {role: p for it in run for role, p in it.feature_points().items()}
        if "hob" in pts:
            th = t(pts["hob"])
            left, right = th - HOB_W / 2 - t0, t1 - th - HOB_W / 2
            if min(left, right) < HOB_LANDING - 1:
                out.append(Finding("kitchen", "warning", f"hob landing space {left:.0f} / {right:.0f} mm on run "
                                   f"{'+'.join(ids)} (>= {HOB_LANDING:.0f} each side; {HOB_W:.0f} hob assumed)",
                                   ids, pt(pts["hob"])))  # fmt: skip
        if "hob" in pts and "sink" in pts:
            gap = abs(t(pts["hob"]) - t(pts["sink"])) - HOB_W / 2 - SINK_W / 2
            if gap < SINK_HOB_GAP - 1:
                out.append(Finding("kitchen", "warning", f"prep space between sink and hob {gap:.0f} mm < "
                                   f"{SINK_HOB_GAP:.0f} on run {'+'.join(ids)}", ids, pt(pts["sink"])))  # fmt: skip

    # island/peninsula <-> facing runs
    for isl in islands:
        ax, ay = math.cos(math.radians(isl.spec.rotation)), math.sin(math.radians(isl.spec.rotation))
        nx, ny = -ay, ax
        fa = isl.front_direction()
        hw, reach = isl.w / 2, isl.d / 2 + 2000
        cx, cy = isl.spec.x, isl.spec.y
        strip = Polygon([(cx + ax * s * hw + nx * r * reach, cy + ay * s * hw + ny * r * reach)
                         for s, r in ((-1, -1), (1, -1), (1, 1), (-1, 1))])  # fmt: skip
        for other in counters + [it for it in ctx.av.items if it.lib.tall_unit and not it.lib.counter]:
            if other.id == isl.id or other.footprint.intersection(strip).area < 0.05 * other.footprint.area:
                continue  # beside the island's ends, not facing it
            fb = other.front_direction()
            if abs(fa[0] * fb[0] + fa[1] * fb[1]) < 0.5:
                continue  # perpendicular (e.g. an L-return cabinet run), not facing across an aisle
            dist = isl.footprint.distance(other.footprint)
            if dist >= 2000 or dist <= 20:
                continue  # far away, or joined end to end into one continuous counter
            sev = "error" if dist < ISLAND_ERROR else "warning" if dist < ISLAND_WARN else "info"
            mid = LineString([isl.footprint.centroid, other.footprint.centroid]).interpolate(0.5, normalized=True)
            out.append(Finding("kitchen", sev, f"{isl.id} <-> {other.id}: {dist:.0f} mm between facing counters "
                               f"(>= {ISLAND_WARN:.0f} for two people / open dishwasher, minimum {ISLAND_ERROR:.0f})",
                               [isl.id, other.id], pt(mid.coords[0])))  # fmt: skip
    return out


# --- 7. sanitary ----------------------------------------------------------------------------------------------
def check_sanitary(ctx: Ctx, metrics: dict) -> list[Finding]:
    out: list[Finding] = []
    src_law, src_prac = "Bouwbesluit 2012 / Bbl", "NEN 1814 / Woonkeur practice"
    by_room: dict[str, list[PlacedItem]] = defaultdict(list)
    for it in ctx.av.items:
        rid = ctx.room_of_item(it)
        if rid:
            by_room[rid].append(it)
    sizes = {}
    for rid, room in ctx.rooms_by_id.items():
        zone = ctx.zone(room)
        kinds = {it.lib.sanitary_kind for it in by_room[rid]}
        has_toilet, has_bathing = "toilet" in kinds, "bathing" in kinds
        poly = ctx.room_polys[rid]
        short, long_ = _sorted_dims(poly)
        where = centre_of(poly)
        if zone == "wc" or (has_toilet and not has_bathing and zone not in ("bathroom",)):
            sizes[rid] = {"kind": "wc", "w": round(short), "l": round(long_), "area_m2": round(poly.area / 1e6, 2)}
            if short < WC_MIN[0] - 5 or long_ < WC_MIN[1] - 5:
                # a koof (low wall, e.g. around a Duofix frame) that alone takes the room below the minimum is
                # accepted for the renovation (owner 2026-12-04) and reported as a warning to verify
                koofs = [w for w in ctx.av.plan.walls if w.get("height", 2450) <= KOOF_MAX_H
                         and wall_solid(w).buffer(1).intersects(poly)]  # fmt: skip
                above = unary_union([poly, *(wall_solid(w) for w in koofs)]).minimum_rotated_rectangle
                s2, l2 = _sorted_dims(above) if koofs else (short, long_)
                if koofs and s2 >= WC_MIN[0] - 5 and l2 >= WC_MIN[1] - 5:
                    ids = [w["id"] for w in koofs]
                    out.append(Finding("sanitary", "warning", f"{rid}: toilet room floor {short:.0f} x {long_:.0f} mm "
                                       f"in front of koof {', '.join(ids)} ({s2:.0f} x {l2:.0f} above it) is below "
                                       f"{WC_MIN[0]:.0f} x {WC_MIN[1]:.0f} ({src_law}); accepted for the renovation "
                                       "- verify with the municipality / contractor", [rid, *ids], where))  # fmt: skip
                else:
                    out.append(Finding("sanitary", "error", f"{rid}: toilet room {short:.0f} x {long_:.0f} mm is "
                                       f"smaller than {WC_MIN[0]:.0f} x {WC_MIN[1]:.0f} ({src_law})", [rid], where))  # fmt: skip
        if zone == "bathroom" or has_bathing:
            sizes[rid] = {"kind": "bathroom", "w": round(short), "l": round(long_),
                          "area_m2": round(poly.area / 1e6, 2)}  # fmt: skip
            if poly.area < BATH_MIN_AREA - 1e4 or short < BATH_MIN_W - 5:
                out.append(Finding("sanitary", "error", f"{rid}: bathroom {poly.area / 1e6:.2f} m2, width {short:.0f} "
                                   f"mm (needs >= 1.6 m2 and >= 800 mm wide; {src_law})", [rid], where))  # fmt: skip
        if rid in sizes and by_room[rid]:
            free = ctx.free_floor(poly)
            if not free.is_empty:
                circle = maximum_inscribed_circle(free, tolerance=10)
                d = 2 * circle.length
                sizes[rid]["turning_circle_mm"] = round(d)
                ok = "fits" if d >= TURNING_D else "does not fit"
                out.append(Finding("sanitary", "info", f"{rid}: largest free circle D{d:.0f} mm - wheelchair turning "
                                   f"circle D{TURNING_D:.0f} {ok} (Woonkeur, not required)", [rid],
                                   pt(circle.coords[0])))  # fmt: skip

    zones = {"toilet": (800.0, 600.0), "basin": (None, 700.0), "bathing": (900.0, 700.0)}
    for it in ctx.av.items:
        kind = it.lib.sanitary_kind
        if kind is None:
            continue
        k = it.lib.key
        want_w, want_d = zones[kind]
        w = max(want_w or it.w, it.w)
        if k == "hand_basin":
            want_d = 500.0
        local = box(-w / 2, -it.d / 2 - want_d, w / 2, -it.d / 2)
        zone = affinity.translate(affinity.rotate(local, it.spec.rotation, origin=(0, 0)), it.spec.x, it.spec.y)
        z = zone.buffer(-TOL, join_style="mitre")
        blocked = unary_union([z.difference(ctx.rooms_union), z.intersection(ctx.walls_union),
                               z.intersection(ctx.hard_bodies_except(it.id))])  # fmt: skip
        frac = blocked.area / z.area if z.area else 0
        if frac > 0.05:
            out.append(Finding("sanitary", "warning", f"{it.id} ({k}): free zone {w:.0f} x {want_d:.0f} mm in front is "
                               f"{frac:.0%} blocked ({src_prac})", [it.id], centre_of(blocked)))  # fmt: skip
    metrics["sanitary_rooms"] = sizes
    return out


# --- 8. drains / soil stack -----------------------------------------------------------------------------------
def _pipe(it: PlacedItem, role: str | None) -> tuple[int, float]:
    """(pipe diameter mm, minimum fall as 1:x) - toilet 110 mm, other appliances 40-50 mm."""
    if it.lib.sanitary_kind == "toilet":
        return 110, 50
    return (50, 50) if it.lib.sanitary_kind == "bathing" or role == "dishwasher" else (40, 50)


def check_drains(ctx: Ctx, metrics: dict) -> list[Finding]:
    out: list[Finding] = []
    try:
        stack = soil_stack_point(ctx.av.base)
    except KeyError:
        return [Finding("soil_stack", "warning", "no W_shaft in the base plan: drain distances not computed")]
    rows = []
    for it in ctx.av.items:
        if not it.has_drain:
            continue
        feats = {r: p for r, p in it.feature_points().items() if r in DRAIN_ROLES}
        if it.spec.features and not feats:
            continue  # e.g. a kitchen run that only holds the hob
        points = list(feats.items()) or [(it.lib.role, (it.spec.x, it.spec.y))]
        for role, p in points:
            e = math.dist(p, stack)
            m = abs(p[0] - stack[0]) + abs(p[1] - stack[1])
            dia, _ = _pipe(it, role)
            rows.append({"id": it.id, "type": it.lib.key, "role": role, "point": pt(p), "euclid_mm": round(e),
                         "manhattan_mm": round(m), "pipe_mm": dia, "drop_mm_1_100": round(m / 100),
                         "drop_mm_1_50": round(m / 50)})  # fmt: skip
            msg = (f"{it.id} ({it.lib.key}{', ' + role if role and role != it.lib.role else ''}): {e:.0f} mm to the "
                   f"soil stack (orthogonal run ~{m:.0f} mm); {dia} mm pipe at 1:100-1:50 fall needs "
                   f"{m / 100:.0f}-{m / 50:.0f} mm drop")  # fmt: skip
            if it.lib.sanitary_kind == "toilet" and m > TOILET_FAR:
                out.append(Finding("soil_stack", "warning", msg + f" - toilet > {TOILET_FAR / 1000:.0f} m from the "
                                   "stack: long 110 mm run in the crawl space, or a separate stack + vent, or a pump",
                                   [it.id, "W_shaft"], pt(p)))  # fmt: skip
            else:
                out.append(Finding("soil_stack", "info", msg, [it.id, "W_shaft"], pt(p)))
    metrics["drains"] = rows
    metrics["soil_stack_point"] = list(stack)
    if rows:
        out.append(Finding("soil_stack", "info", "drains run in the crawl space under the prefab concrete "
                           "systeemvloer only via existing provisions/sleeves (to be checked on site); core drilling "
                           "the prefab slab needs a structural engineer", ["W_shaft"], stack))  # fmt: skip
    return out


# --- 9. structure ---------------------------------------------------------------------------------------------
PIER = (2600.0, 3230.0)  # fallback if base plan lacks O_rear_1 / O_rear_2


def _rear_pier(base) -> tuple[float, float]:
    ops = {o["id"]: o for o in base.openings if o.get("wall") == "W_rear_orig" and "x_range" in o}
    o1, o2 = ops.get("O_rear_1"), ops.get("O_rear_2")
    if o1 and o2:
        a, b = float(o1["x_range"][1]), float(o2["x_range"][0])
        if a < b:
            return (a, b)
    return PIER


def check_structure(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    av = ctx.av
    pier = _rear_pier(av.base)
    for w in av.removed_walls:
        state = load_bearing_state(w)
        where = centre_of(wall_solid(w))
        if w["id"] == "W_rear_orig":
            out.append(Finding("structure", "warning", "W_rear_orig removed: the 1985 rear wall carries the facade "
                               "above; pier + lintels: structural engineer", [w["id"]], where))  # fmt: skip
            continue
        if state == "no":
            continue
        if w["id"] in PARTY_END_WALLS:
            out.append(Finding("structure", "error", f"{w['id']} ({w.get('type')}) removed: party/end wall is "
                               "load-bearing - needs structural engineer (and is normally not removable)",
                               [w["id"]], where))  # fmt: skip
        else:
            txt = "load-bearing" if state == "yes" else "load-bearing status unknown"
            out.append(Finding("structure", "warning", f"{w['id']} ({w.get('type')}) removed: {txt} - needs "
                               "structural engineer", [w["id"]], where))  # fmt: skip

    for m in av.modified_walls:
        before, after = m["before"], m["after"]
        if all(before.get(k) == after.get(k) for k in ("path", "thickness", "grow", "height")):
            continue
        state = load_bearing_state(before)
        where = centre_of(wall_solid(after))
        if before["id"] == "W_rear_orig":
            out.append(Finding("structure", "warning", "W_rear_orig modified: the 1985 rear wall carries the facade "
                               "above; pier + lintels: structural engineer", [before["id"]], where))  # fmt: skip
            continue
        if state == "no":
            continue
        if before["id"] in PARTY_END_WALLS:
            out.append(Finding("structure", "error", f"{before['id']} ({before.get('type')}) modified: party/end wall "
                               "is load-bearing - needs structural engineer (and cannot be moved/thinned freely)",
                               [before["id"]], where))  # fmt: skip
        else:
            txt = "load-bearing" if state == "yes" else "load-bearing status unknown"
            out.append(Finding("structure", "warning", f"{before['id']} ({before.get('type')}) modified: {txt} - needs "
                               "structural engineer", [before["id"]], where))  # fmt: skip

    changed = [(o, "added") for o in av.added_openings] + [(m["after"], "modified") for m in av.modified_openings]
    for o, how in changed:
        if o["wall"] not in ctx.wall_solids:
            continue
        wall = ctx.plan.wall(o["wall"])
        d = ctx.doors.get(o["id"])
        where = pt(d.centre) if d else None
        if o["wall"] == "W_rear_orig" and "x_range" in o:
            a, b = o["x_range"]
            if a < pier[1] and b > pier[0]:
                out.append(Finding("structure", "warning", f"{o['id']} ({how}) extends into the pier x {pier[0]:.0f}-"
                                   f"{pier[1]:.0f} of W_rear_orig: pier + lintels: structural engineer",
                                   [o["id"], "W_rear_orig"], where))  # fmt: skip
        state = load_bearing_state(wall)
        if state == "no":
            continue
        if o["wall"] == "W_party":
            out.append(Finding("structure", "error", f"{o['id']} ({how}) in the party wall: opening into the "
                               "neighbour's house is not possible (fire/sound separation, shared ownership)",
                               [o["id"], "W_party"], where))  # fmt: skip
        elif o["wall"] != "W_rear_orig" or how == "added":
            txt = "load-bearing" if state == "yes" else "possibly load-bearing (unknown)"
            out.append(Finding("structure", "warning", f"{o['id']} ({how}) in {txt} wall {o['wall']}: lintel / "
                               "structural engineer", [o["id"], o["wall"]], where))  # fmt: skip

    lb = {wid: ws for wid, ws in ctx.wall_solids.items() if load_bearing_state(ctx.plan.wall(wid)) == "yes"}
    against: list[str] = []
    ids: list[str] = []
    for it in av.items:
        if is_rug(it) or it.lib.soft:
            continue
        near = [wid for wid, ws in lb.items() if it.footprint.distance(ws) <= 20]
        if not near:
            continue
        against.append(f"{it.id} ({', '.join(near)})")
        ids += [it.id, *near]
        if it.lib.wet and "W_party" in near:
            out.append(Finding("structure", "info", f"{it.id} ({it.lib.key}) is a wet item against W_party: no pipe "
                               "chases in the party wall (sound insulation/fire) - use a pre-wall (voorzetwand)",
                               [it.id, "W_party"], pt((it.spec.x, it.spec.y))))  # fmt: skip
    if against:
        out.append(Finding("structure", "info", "items against load-bearing walls (fixing units to the concrete is "
                           f"fine; no chasing without an engineer): {'; '.join(against)}",
                           list(dict.fromkeys(ids))))  # fmt: skip
    return out


# --- 10. floor build-up ---------------------------------------------------------------------------------------
def check_floor(ctx: Ctx, metrics: dict) -> list[Finding]:
    fb = ctx.av.variant.floor_buildup
    added = float(fb.added_height_mm)
    out = [
        Finding("floor", "info", f"underfloor heating: system '{fb.system}', +{added:.0f} mm on the current floor. "
                "Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the "
                "first riser unchanged."),
        Finding("floor", "info", "the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be "
                "measured on site (floor levels, not only ceilings) before choosing the build-up."),
    ]  # fmt: skip
    clear = {}
    low = []
    for rid, r in ctx.rooms_by_id.items():
        h = float(r.get("ceiling_height", 2350)) - added
        clear[rid] = round(h)
        if ctx.zone(r) in HABITABLE_ZONES and h < CLEAR_HEIGHT_WARN:
            low.append(rid)
            out.append(Finding("floor", "warning", f"{rid}: clear height {h:.0f} mm after +{added:.0f} mm floor "
                               f"(< {CLEAR_HEIGHT_WARN:.0f} in a living space)", [rid],
                               centre_of(ctx.room_polys[rid])))  # fmt: skip
    metrics["clear_height_mm"] = clear
    out.append(Finding("floor", "info", "Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for "
                       "renovating an existing building the 'rechtens verkregen niveau' applies (the existing "
                       "2.45 / 2.35 m may stay, not get worse without reason)."))  # fmt: skip
    if added > 0:
        doors = [oid for oid in ("O_front_door", "O_dining_doors", "O_kitchen_doors", "O_berging_front")
                 if oid in ctx.doors]  # fmt: skip
        out.append(Finding("floor", "info", f"thresholds at {', '.join(doors)} rise by {added:.0f} mm relative to the "
                           "floor: check door heights, threshold/water-tightness at exterior doors", doors))  # fmt: skip
    if added > 10:
        first = CURRENT_RISER - added
        where = None
        stair = next((f for f in ctx.plan.fixtures if f["id"] == "F_stair"), None)
        if stair:
            where = centre_of(Polygon(stair["polygon"]))
        out.append(Finding("floor", "warning", f"first riser of the stair changes: ~{CURRENT_RISER:.0f} -> "
                           f"~{first:.0f} mm. Risers must be equal (keep variation within ~5 mm; Bbl existing-building "
                           "max riser 220 mm) - adapt the bottom step or the stair", ["F_stair"], where))  # fmt: skip
    return out


# --- 11. metrics ----------------------------------------------------------------------------------------------
def room_metrics(ctx: Ctx, metrics: dict) -> None:
    by_zone: dict[str, float] = defaultdict(float)
    rooms = {}
    for rid, r in ctx.rooms_by_id.items():
        a = ctx.room_polys[rid].area / 1e6
        z = ctx.zone(r) or "other"
        by_zone[z] += a
        rooms[rid] = {"zone": z, "area_m2": round(a, 2)}
    metrics["rooms"] = rooms
    metrics["area_by_zone_m2"] = {z: round(a, 2) for z, a in sorted(by_zone.items())}
    metrics["total_room_area_m2"] = round(sum(by_zone.values()), 2)
    av = ctx.av
    metrics["counts"] = {
        "items": len(av.items),
        "walls_removed": len(av.removed_walls),
        "walls_added": len(av.added_walls),
        "openings_removed": len(av.removed_openings),
        "openings_added": len(av.added_openings),
        "openings_modified": len(av.modified_openings),
        "rooms_removed": len(av.removed_rooms),
        "rooms_added": len(av.added_rooms),
    }
