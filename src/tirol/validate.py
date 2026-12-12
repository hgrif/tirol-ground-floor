"""Sanity checks on plan.json: closed/valid polygons, no room/wall overlap, cross-checks with source dimensions."""

from __future__ import annotations

from shapely.geometry import LineString

from tirol.plan import Plan, room_polygon, wall_solid

TOL_OVERLAP_M2 = 0.02  # allow tiny overlaps from face-line rounding


def validate(plan: Plan, check_1985: bool = True) -> list[str]:
    """Geometry sanity checks. `check_1985=False` skips the 1985 living-room cross-check (for variants)."""
    issues: list[str] = []
    ids = [w["id"] for w in plan.walls] + [r["id"] for r in plan.rooms] + [o["id"] for o in plan.openings]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        issues.append(f"duplicate ids: {sorted(dupes)}")

    for r in plan.rooms:
        p = room_polygon(r)
        if not p.is_valid:
            issues.append(f"room {r['id']}: invalid polygon (self-intersecting?)")

    rooms = [(r["id"], room_polygon(r)) for r in plan.rooms]
    for i, (a, pa) in enumerate(rooms):
        for b, pb in rooms[i + 1 :]:
            ov = pa.intersection(pb).area / 1e6
            if ov > TOL_OVERLAP_M2 and {a, b} != {"R_living", "R_stair"}:
                issues.append(f"rooms {a} and {b} overlap by {ov:.2f} m2")

    for w in plan.walls:
        ws = wall_solid(w)
        for rid, rp in rooms:
            ov = ws.intersection(rp).area / 1e6
            if ov > TOL_OVERLAP_M2:
                issues.append(f"wall {w['id']} intrudes into room {rid} by {ov:.2f} m2 (check 'grow' side)")

    wall_ids = {w["id"] for w in plan.walls}
    for o in plan.openings:
        if o["wall"] not in wall_ids:
            issues.append(f"opening {o['id']}: unknown wall {o['wall']}")
            continue
        w = plan.wall(o["wall"])
        line = LineString(w["path"])
        minx, miny, maxx, maxy = line.bounds
        if "x_range" in o and not (minx - 1 <= o["x_range"][0] < o["x_range"][1] <= maxx + 1):
            issues.append(f"opening {o['id']}: x_range {o['x_range']} outside wall span {minx:.0f}..{maxx:.0f}")
        if "y_range" in o and not (miny - 1 <= o["y_range"][0] < o["y_range"][1] <= maxy + 1):
            issues.append(f"opening {o['id']}: y_range {o['y_range']} outside wall span {miny:.0f}..{maxy:.0f}")
        sill = o.get("sill", 0)
        height = o.get("height", 2100)
        if sill < 0:
            issues.append(f"opening {o['id']}: sill {sill} < 0")
        if height <= 0:
            issues.append(f"opening {o['id']}: height {height} <= 0")
        elif sill + height > w["height"]:
            issues.append(
                f"opening {o['id']}: top {sill + height} (sill {sill} + height {height}) "
                f"exceeds wall {w['id']} height {w['height']}"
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
    living_room = next((r for r in plan.rooms if r["id"] == "R_living"), None)
    if living_room is None or not check_1985:
        return issues
    living = room_polygon(living_room)
    minx, miny, maxx, maxy = living.bounds
    # Once measured on site, the tape wins over the drawing: skip the cross-check (apply-measurements reports it).
    if "measured_by" not in plan.wall("W_party") and abs((maxx - minx) - 5200) > 20:
        issues.append(f"living room width {maxx - minx:.0f} != 5200 (1985 drawing)")
    if "measured_by" not in plan.wall("W_rear_orig") and abs((maxy - miny) - 8400) > 20:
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
