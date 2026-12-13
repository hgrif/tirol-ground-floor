"""Sanity checks on plan.json: schema, closed/valid polygons, no room/wall overlap, cross-checks with source dims."""

from __future__ import annotations

from pydantic import ValidationError
from shapely.geometry import LineString

from tirol.plan import (
    DEFAULT_OPENING_HEIGHT,
    DEFAULT_OPENING_SILL,
    DEFAULT_WALL_HEIGHT,
    Plan,
    PlanSchema,
    room_polygon,
    wall_solid,
)

TOL_OVERLAP_M2 = 0.02  # allow tiny overlaps from face-line rounding
_ID_COLLECTIONS = ("walls", "rooms", "openings", "fixtures", "items", "roof_features", "drainage")


def _schema_issues(raw: dict) -> list[str]:
    try:
        PlanSchema.model_validate(raw)
        return []
    except ValidationError as exc:
        out: list[str] = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err["loc"])
            out.append(f"schema {loc}: {err['msg']}")
        return out


def validate(plan: Plan, check_1985: bool = True) -> list[str]:
    """Geometry and schema sanity checks. `check_1985=False` skips the 1985 living-room cross-check (for variants)."""
    issues: list[str] = _schema_issues(plan.raw)

    ids: list[str] = []
    for col in _ID_COLLECTIONS:
        for el in plan.raw.get(col, []) or []:
            if isinstance(el, dict) and isinstance(el.get("id"), str):
                ids.append(el["id"])
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        issues.append(f"duplicate ids: {sorted(dupes)}")

    rooms: list[tuple[str, object]] = []
    for r in plan.rooms:
        if len(r.get("polygon", [])) < 3:
            continue
        p = room_polygon(r)
        if not p.is_valid:
            issues.append(f"room {r['id']}: invalid polygon (self-intersecting?)")
        else:
            rooms.append((r["id"], p))

    for i, (a, pa) in enumerate(rooms):
        for b, pb in rooms[i + 1 :]:
            ov = pa.intersection(pb).area / 1e6
            if ov > TOL_OVERLAP_M2 and {a, b} != {"R_living", "R_stair"}:
                issues.append(f"rooms {a} and {b} overlap by {ov:.2f} m2")

    walls_by_id: dict[str, dict] = {}
    for w in plan.walls:
        wid = w.get("id", "?")
        if isinstance(wid, str):
            walls_by_id.setdefault(wid, w)
        if w.get("grow") not in ("left", "right") or len(w.get("path", [])) < 2 or (w.get("thickness") or 0) <= 0:
            continue
        ws = wall_solid(w)
        if not ws.is_valid or ws.is_empty:
            issues.append(f"wall {wid}: invalid or empty wall solid")
            continue
        for rid, rp in rooms:
            ov = ws.intersection(rp).area / 1e6
            if ov > TOL_OVERLAP_M2:
                issues.append(f"wall {wid} intrudes into room {rid} by {ov:.2f} m2 (check 'grow' side)")

    for o in plan.openings:
        oid = o.get("id", "?")
        w = walls_by_id.get(o.get("wall", ""))
        if w is None:
            issues.append(f"opening {oid}: unknown wall {o.get('wall')}")
            continue
        path = w.get("path", [])
        if len(path) >= 2:
            if "segment" in o and o["segment"] is not None:
                seg = o["segment"]
                max_seg = len(path) - 2
                if isinstance(seg, bool) or not isinstance(seg, int) or not (0 <= seg <= max_seg):
                    issues.append(f"opening {oid}: segment {seg!r} out of range 0..{max_seg} for wall {w['id']}")
            line = LineString(path)
            minx, miny, maxx, maxy = line.bounds
            if "x_range" in o and o["x_range"] is not None:
                lo, hi = o["x_range"]
                if not (minx - 1 <= lo < hi <= maxx + 1):
                    issues.append(f"opening {oid}: x_range {o['x_range']} outside wall span {minx:.0f}..{maxx:.0f}")
            if "y_range" in o and o["y_range"] is not None:
                lo, hi = o["y_range"]
                if not (miny - 1 <= lo < hi <= maxy + 1):
                    issues.append(f"opening {oid}: y_range {o['y_range']} outside wall span {miny:.0f}..{maxy:.0f}")
        sill = o.get("sill", DEFAULT_OPENING_SILL)
        height = o.get("height", DEFAULT_OPENING_HEIGHT)
        wall_h = w.get("height", DEFAULT_WALL_HEIGHT)
        if sill < 0:
            issues.append(f"opening {oid}: sill {sill} < 0")
        if height <= 0:
            issues.append(f"opening {oid}: height {height} <= 0")
        elif sill + height > wall_h:
            issues.append(
                f"opening {oid}: top {sill + height} (sill {sill} + height {height}) "
                f"exceeds wall {w['id']} height {wall_h}"
            )

    site = plan.raw.get("site")
    if site is not None:
        az = site.get("garden_azimuth_deg")
        if isinstance(az, bool) or not isinstance(az, (int, float)) or not 0 <= az < 360:
            issues.append(f"site.garden_azimuth_deg {az!r}: expected a compass bearing, 0 <= deg < 360")
        known = (plan.raw.get("meta") or {}).get("confidence_levels") or {}
        if known and site.get("confidence") not in known:
            issues.append(f"site.confidence {site.get('confidence')!r} is not one of meta.confidence_levels")
        if not site.get("source"):
            issues.append("site.garden_azimuth_deg has no source")

    # Cross-check against the 1985 drawing: inner width 5200, inner depth 8400.
    living_room = next((r for r in plan.rooms if r.get("id") == "R_living"), None)
    if living_room is None or not check_1985 or len(living_room.get("polygon", [])) < 3:
        return issues
    living = room_polygon(living_room)
    minx, miny, maxx, maxy = living.bounds
    # Once measured on site, the tape wins over the drawing: skip the cross-check (apply-measurements reports it).
    w_party = walls_by_id.get("W_party")
    if w_party is not None and "measured_by" not in w_party and abs((maxx - minx) - 5200) > 20:
        issues.append(f"living room width {maxx - minx:.0f} != 5200 (1985 drawing)")
    w_rear = walls_by_id.get("W_rear_orig")
    if w_rear is not None and "measured_by" not in w_rear and abs((maxy - miny) - 8400) > 20:
        issues.append(f"living room depth {maxy - miny:.0f} != 8400 (1985 drawing)")
    return issues


def main() -> None:
    issues = validate(Plan.load())
    if issues:
        print("\n".join(f"- {i}" for i in issues))
        raise SystemExit(1)
    print("plan.json OK")


if __name__ == "__main__":
    main()
