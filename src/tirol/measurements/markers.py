"""Drawing marker primitives and coordinate helpers for measurement sheets and the measurement app."""

from __future__ import annotations

from tirol.measurements.engine import DY, RY, XR, g
from tirol.measurements.solvers import SlantWall, _xy, kitchen_anchor


def dim(p1, p2):
    return ("dim", tuple(p1), tuple(p2))


def cdim(p1, p2):
    """Cumulative reading (tape hooked at p1): label near the far end so the labels don't stack."""
    return ("dim", tuple(p1), tuple(p2), 0.88)


def diag(p1, p2):
    return ("diag", tuple(p1), tuple(p2))


def pt(p):
    return ("pt", tuple(p))


def _x_open(raw: dict, oid: str, i: int):
    return g(raw, f"{oid}:x_range.{i}")


def _y_open(raw: dict, oid: str, i: int):
    return g(raw, f"{oid}:y_range.{i}")


def _open_mid(raw: dict, oid: str) -> tuple[float, float]:
    """Midpoint of an opening on its host wall path (works for straight, L-shaped, and faceted walls)."""
    o = next(o for o in raw["openings"] if o["id"] == oid)
    w = next(w for w in raw["walls"] if w["id"] == o["wall"])
    path = w["path"]
    if "segment" in o:
        (x1, y1), (x2, y2) = path[o["segment"]], path[o["segment"] + 1]
        return ((x1 + x2) / 2, (y1 + y2) / 2)
    if "x_range" in o:
        a, b = o["x_range"]
        mid = (a + b) / 2
        for (x1, y1), (x2, y2) in zip(path, path[1:], strict=False):
            lo, hi = (x1, x2) if x1 <= x2 else (x2, x1)
            if abs(x2 - x1) > 1e-6 and lo - 1 <= mid <= hi + 1:
                t = (mid - x1) / (x2 - x1)
                return (mid, y1 + t * (y2 - y1))
        return (mid, path[0][1])
    a, b = o["y_range"]
    mid = (a + b) / 2
    for (x1, y1), (x2, y2) in zip(path, path[1:], strict=False):
        lo, hi = (y1, y2) if y1 <= y2 else (y2, y1)
        if abs(y2 - y1) > 1e-6 and lo - 1 <= mid <= hi + 1:
            t = (mid - y1) / (y2 - y1)
            return (x1 + t * (x2 - x1), mid)
    return (path[0][0], mid)


def _slant_x(raw: dict, y: float) -> float:
    a, b = SlantWall.current_line(raw)
    return a + b * y


def _m02_points(r: dict) -> tuple[tuple[float, float], tuple[float, float]]:
    a, b = SlantWall.current_line(r)
    xe, *_, ys = SlantWall._levels(r)
    out = SlantWall.outer_width(r, a, b, g(r, "X_slant:thickness"), xe, ys)
    return (xe, ys - 150), (xe - out, ys - 150)


def _cum_marker(oid: str, i: int, k: int):
    return lambda r: [cdim((0, g(r, RY) - 150 - 230 * k), (_x_open(r, oid, i), g(r, RY) - 150 - 230 * k))]


def _lintel_marker(oid: str):
    return lambda r: [pt((sum(g(r, f"{oid}:x_range")) / 2, g(r, RY) - 250))]


def _window_marker(i: int):
    return lambda r: [cdim((0, 250 + 230 * i), (_x_open(r, "O_front_window", i), 250 + 230 * i))]


def _dining_marker(target: str, k: int):
    return lambda r: [cdim((g(r, XR), g(r, DY) - 300 - 200 * k), (g(r, target), g(r, DY) - 300 - 200 * k))]


def _facet_marker(idx: int):
    return lambda r: [dim(_xy(r, f"X_rear_kitchen:path.{idx + 1}"), _xy(r, f"X_rear_kitchen:path.{idx}"))]


def _facet_diag_marker(idx: int):
    return lambda r: [diag(kitchen_anchor(r), _xy(r, f"X_rear_kitchen:path.{idx}"))]
