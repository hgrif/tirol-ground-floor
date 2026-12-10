"""Stair layout from plan data, shared by the Pascal export and the Blender build.

The fixture ``F_stair`` (plan.json) is the stair's footprint box. Its data: ``risers`` (count to the first floor,
M22: 13), optional ``turn`` (``left`` / ``right`` as seen walking up) and ``turn_steps`` (steps of the quarter turn at
the top, M22: the last 5). The flight rises towards +y (the rear); the storey is ``levels.first_floor_finish -
levels.ground_floor_finish`` (2700, 1985 drawing p.15), so every riser is ``storey / risers``.

Layout (square winder, the same plan as Pascal's ``winder`` segment with ``innerGap = 0``): a straight flight of
``risers - turn_steps`` steps over the box width from the front edge (y0), then a ``width x width`` square at the rear
whose ``turn_steps`` treads fan from the corner on the turn side (equal going along the walking line). The last tread
is level with the first floor and the flight exits towards the turn side.

``stair_layout`` returns plain mm data (``steps`` with polygon / front edge / top elevation) that goes into
``geometry.json`` for Blender; ``pascal.add_stairs`` builds the native Pascal ``stair`` from the same numbers.
"""

from __future__ import annotations

import math

RISER_TARGET_MM = 190.0  # used only when the fixture has no `risers`


def is_stair(fixture: dict) -> bool:
    return "stair" in fixture.get("kind", "").lower()


def storey_mm(levels: dict | None) -> float:
    levels = levels or {}
    return float(levels.get("first_floor_finish", 2700) - levels.get("ground_floor_finish", 0))


def _dedupe(pts: list[list[float]]) -> list[list[float]]:
    out: list[list[float]] = []
    for p in pts:
        if not out or math.dist(out[-1], p) > 1e-6:
            out.append(p)
    if len(out) > 1 and math.dist(out[0], out[-1]) <= 1e-6:
        out.pop()
    return out


def winder_angles(width: float, steps: int) -> list[float]:
    """Tread boundary angles of a square winder (Pascal's ``equal-going`` division, walking-line offset = width / 2):
    ``steps + 1`` values from 0 to pi / 2."""
    radius = width / 2
    out = []
    for i in range(steps + 1):
        s = i / steps * 2 * radius
        out.append(math.atan2(s, radius) if s <= radius else math.atan2(radius, 2 * radius - s))
    return out


def winder_point(r: float, angle: float, width: float, sign: int) -> list[float]:
    """Winder-local (x across, z along travel) point on the ray `angle` of the square ring of size `r` (gap 0).

    The pivot (r = 0) is the corner (sign * width / 2, 0); sign = -1 turns towards local -x (Pascal's ``left``).
    """
    scale = r / max(math.cos(angle), math.sin(angle))
    return [sign * (width / 2 - scale * math.cos(angle)), scale * math.sin(angle)]


def _r3(pts) -> list[list[float]]:
    return [[round(a, 3), round(b, 3)] for a, b in pts]


def stair_layout(fixture: dict, levels: dict | None) -> dict | None:
    """Layout of a stair fixture rising towards +y, or None for other fixtures."""
    if not is_stair(fixture):
        return None
    xs = [p[0] for p in fixture["polygon"]]
    ys = [p[1] for p in fixture["polygon"]]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    width = x1 - x0
    storey = storey_mm(levels)
    risers = int(fixture.get("risers") or round(storey / RISER_TARGET_MM))
    rise = storey / risers
    turn = fixture.get("turn") if fixture.get("turn_steps") else None
    if turn not in (None, "left", "right"):
        raise ValueError(f"{fixture['id']}: turn must be 'left' or 'right', got {turn!r}")
    turn_steps = int(fixture["turn_steps"]) if turn else 0
    straight_steps = risers - turn_steps
    straight_len = (y1 - y0) - (width if turn else 0.0)
    if straight_steps < 1 or straight_len <= 0:
        raise ValueError(f"{fixture['id']}: {risers} risers / {turn_steps} turning do not fit the box")
    cx = (x0 + x1) / 2
    going = straight_len / straight_steps
    steps = []
    for k in range(straight_steps):
        ya, yb = y0 + k * going, y0 + (k + 1) * going
        steps.append({
            "polygon": _r3([[x0, ya], [x1, ya], [x1, yb], [x0, yb]]),
            "front": _r3([[x0, ya], [x1, ya]]),
            "elevation": round((k + 1) * rise, 3),
        })  # fmt: skip
    exit_dir = [0.0, 1.0]
    if turn:
        # Walking +y, left = plan -x. Pascal's stair is rotated by pi (local +z = plan +y, local +x = plan -x) and its
        # `left` winder turns towards local -x = plan +x, so a physical left turn is Pascal's `right` (sign +1).
        sign = 1 if turn == "left" else -1
        y_start = y0 + straight_len
        angles = winder_angles(width, turn_steps)

        def plan(r: float, a: float) -> list[float]:
            lx, lz = winder_point(r, a, width, sign)
            return [cx - lx, y_start + lz]

        def rim(r: float, a: float, b: float) -> list[list[float]]:
            return [plan(r, a)] + ([plan(r, math.pi / 4)] if a < math.pi / 4 < b else []) + [plan(r, b)]

        for i in range(turn_steps):
            a, b = angles[i], angles[i + 1]
            steps.append({
                "polygon": _r3(_dedupe(rim(width, a, b) + list(reversed(rim(0.0, a, b))))),
                "front": _r3([plan(width, a), plan(0.0, a)]),
                "elevation": round((straight_steps + i + 1) * rise, 3),
            })  # fmt: skip
        exit_dir = [-1.0, 0.0] if turn == "left" else [1.0, 0.0]
    return {
        "id": fixture["id"],
        "storey": storey,
        "risers": risers,
        "rise": round(rise, 3),
        "width": width,
        "box": [x0, y0, x1, y1],
        "straight_steps": straight_steps,
        "straight_length": straight_len,
        "turn": turn,
        "turn_steps": turn_steps,
        "exit_dir": exit_dir,
        "steps": steps,
    }


RUNNER_MARGIN_MM = 130.0  # bare painted tread each side of the runner (owner photo 2026-12-10: ~70 % of the tread)
RUNNER_BORDER_MM = 80.0  # olive border band on each side of the chevron field


def runner_strips(lay: dict, margin: float = RUNNER_MARGIN_MM, border: float = RUNNER_BORDER_MM) -> list[dict]:
    """Stair runner over the layout of `stair_layout`: per step the runner band (`tread` polygon, `front` edge, the
    border colour) and its inner chevron `field` (`field_front`), in mm.

    The band follows the flight at a lateral distance `margin`..`width - margin` from the side edges: straight across
    the straight steps and round the square winder (distance from the pivot corner on the turn side), so it turns
    with the treads like a fitted runner."""
    x0, y0, x1, _ = lay["box"]
    w = lay["width"]
    turn = lay.get("turn")
    sign = 1 if turn == "left" else -1
    cx = (x0 + x1) / 2
    y_start = y0 + lay["straight_length"]
    angles = winder_angles(w, lay["turn_steps"]) if turn else []

    def plan(r: float, a: float) -> list[float]:
        lx, lz = winder_point(r, a, w, sign)
        return [cx - lx, y_start + lz]

    def rim(r: float, a: float, b: float) -> list[list[float]]:
        return [plan(r, a)] + ([plan(r, math.pi / 4)] if a < math.pi / 4 < b else []) + [plan(r, b)]

    def x_at(r: float) -> float:  # lateral distance from the turn-side edge (r = 0 at the winder pivot)
        return x1 - r if turn == "right" else x0 + r

    def band(k: int, r1: float, r2: float) -> tuple[list, list]:
        st = lay["steps"][k]
        if k < lay["straight_steps"]:
            ya = st["front"][0][1]
            yb = max(p[1] for p in st["polygon"])
            xa, xb = sorted((x_at(r1), x_at(r2)))
            return _r3([[xa, ya], [xb, ya], [xb, yb], [xa, yb]]), _r3([[xa, ya], [xb, ya]])
        i = k - lay["straight_steps"]
        a, b = angles[i], angles[i + 1]
        return _r3(_dedupe(rim(r2, a, b) + list(reversed(rim(r1, a, b))))), _r3([plan(r2, a), plan(r1, a)])

    out = []
    for k in range(len(lay["steps"])):
        tread, front = band(k, margin, w - margin)
        field, field_front = band(k, margin + border, w - margin - border)
        out.append({"tread": tread, "front": front, "field": field, "field_front": field_front})
    return out
