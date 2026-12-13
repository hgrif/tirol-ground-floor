"""Geometric measurement solvers: circle trilateration (KitchenFacets) and least-squares slanted wall (SlantWall)."""

from __future__ import annotations

import math
from dataclasses import dataclass

from tirol.fields import get, num, point_refs, set_
from tirol.measurements.engine import ApplyResult, MeasurementError, Spec


def _xy(raw: dict, ref: str) -> tuple[float, float]:
    p = get(raw, ref)
    return (p[0], p[1])


def circle_intersection(c1, r1, c2, r2, near) -> tuple[float, float]:
    """Intersection of two circles closest to ``near`` (trilateration with a tape: two distances → one point)."""
    (x1, y1), (x2, y2) = c1, c2
    d = math.dist(c1, c2)
    if d == 0 or d > r1 + r2 + 1e-9 or d < abs(r1 - r2) - 1e-9:
        raise MeasurementError(
            f"distances {r1:.0f} and {r2:.0f} from points {d:.0f} apart do not meet — re-check the readings"
        )
    a = (r1**2 - r2**2 + d**2) / (2 * d)
    h = math.sqrt(max(r1**2 - a**2, 0))
    mx, my = x1 + a * (x2 - x1) / d, y1 + a * (y2 - y1) / d
    cands = [(mx + h * (y2 - y1) / d, my - h * (x2 - x1) / d), (mx - h * (y2 - y1) / d, my + h * (x2 - x1) / d)]
    return min(cands, key=lambda p: math.dist(p, near))


def _nearest_vertex(raw: dict, eid: str, key: str, p: tuple[float, float], tol: float = 40) -> str | None:
    best = None
    for i, q in enumerate(get(raw, f"{eid}:{key}")):
        d = math.dist(q, p)
        if d <= tol and (best is None or d < best[0]):
            best = (d, f"{eid}:{key}.{i}")
    return best[1] if best else None


def kitchen_anchor(raw: dict) -> tuple[float, float]:
    """Corner A: rear end of the old end wall on the kitchen side (x = end-wall outer face, y = rear-facade outer face)."""
    return (-get(raw, "W_left:thickness"), get(raw, "W_rear_orig:path.0.1") + get(raw, "W_rear_orig:thickness"))


@dataclass
class KitchenFacets(Spec):
    """Readings come in (segment, diagonal) pairs for path points 4, 3, 2, 1, 0 of X_rear_kitchen. Point 5 (rear-left
    corner of the dining zone) is known from the dining measurements; each next corner is the intersection of a circle
    around the previous corner (segment length) and a circle around anchor A (diagonal)."""

    def model_element(self) -> str:
        return "X_rear_kitchen"

    def _pairs(self):
        return [(self.readings[2 * k], self.readings[2 * k + 1], 4 - k) for k in range(5)]

    def expected(self, raw: dict) -> dict[str, float | None]:
        anchor = kitchen_anchor(raw)
        out: dict[str, float | None] = {}
        for seg, diag, idx in self._pairs():
            p, prev = _xy(raw, f"X_rear_kitchen:path.{idx}"), _xy(raw, f"X_rear_kitchen:path.{idx + 1}")
            out[seg.id] = math.dist(p, prev)
            out[diag.id] = math.dist(anchor, p)
        return out

    def apply(self, raw: dict, vals: dict[str, float]) -> ApplyResult:
        anchor = kitchen_anchor(raw)
        touched: set[str] = set()
        for seg, diag, idx in self._pairs():
            if seg.id not in vals or diag.id not in vals:
                break
            ref = f"X_rear_kitchen:path.{idx}"
            old = _xy(raw, ref)
            prev = _xy(raw, f"X_rear_kitchen:path.{idx + 1}")
            new = [num(c) for c in circle_intersection(prev, vals[seg.id], anchor, vals[diag.id], near=old)]
            room_ref = _nearest_vertex(raw, "R_kitchen_dining", "polygon", old)
            set_(raw, ref, new)
            touched |= {f"{ref}.0", f"{ref}.1"}
            if room_ref:
                set_(raw, room_ref, list(new))
                touched |= {f"{room_ref}.0", f"{room_ref}.1"}
        return ApplyResult(touched=touched)


@dataclass
class SlantWall(Spec):
    """Inner face of the slanted extension wall = least-squares line x = a + b·y through the measured points:
    storage front corner, storage rear corner, kitchen corner at the partition and (if measured) the kitchen rear
    corner P0. Readings: out (outside storage-front width → thickness), k (kitchen width), f (storage front width),
    r (storage rear width). ``p0_ids`` = the kitchen readings that fix P0."""

    p0_ids: tuple[str, str] = ("", "")

    def model_element(self) -> str:
        return "X_slant"

    def _r(self, name: str):
        return {"out": self.readings[0], "k": self.readings[1], "f": self.readings[2], "r": self.readings[3]}[name]

    @staticmethod
    def _levels(raw: dict) -> tuple[float, float, float, float, float]:
        xe = -get(raw, "W_left:thickness")
        y_f = get(raw, "X_berging_front:path.0.1")
        y_p = get(raw, "X_berging_kitchen:path.0.1")
        y_k = y_p + get(raw, "X_berging_kitchen:thickness")
        ys = y_f - get(raw, "X_berging_front:thickness")
        return xe, y_f, y_p, y_k, ys

    @staticmethod
    def current_line(raw: dict) -> tuple[float, float]:
        (x1, y1), (x2, y2) = get(raw, "X_slant:path")
        b = (x2 - x1) / (y2 - y1)
        return x1 - b * y1, b

    @staticmethod
    def outer_width(raw: dict, a: float, b: float, t: float, xe: float, ys: float) -> float:
        xin = a + b * ys
        return xe - (xin - t / math.cos(math.atan(b)))

    def expected(self, raw: dict) -> dict[str, float | None]:
        a, b = self.current_line(raw)
        xe, y_f, y_p, y_k, ys = self._levels(raw)
        t = get(raw, "X_slant:thickness")
        return {
            self._r("out").id: self.outer_width(raw, a, b, t, xe, ys),
            self._r("k").id: xe - (a + b * y_k),
            self._r("f").id: xe - (a + b * y_f),
            self._r("r").id: xe - (a + b * y_p),
        }

    def apply(self, raw: dict, vals: dict[str, float]) -> ApplyResult:
        xe, y_f, y_p, y_k, ys = self._levels(raw)
        pts = []
        for name, y in (("f", y_f), ("r", y_p), ("k", y_k)):
            rid = self._r(name).id
            if rid in vals:
                pts.append((xe - vals[rid], y))
        p0_old = _xy(raw, "X_rear_kitchen:path.0")
        if all(i in vals for i in self.p0_ids):
            pts.append(p0_old)
        touched: set[str] = set()
        residuals: list[tuple[tuple[float, float], float]] = []
        warnings: list[str] = []
        if len(pts) >= 2:
            n = len(pts)
            my = sum(p[1] for p in pts) / n
            mx = sum(p[0] for p in pts) / n
            syy = sum((p[1] - my) ** 2 for p in pts)
            if abs(syy) < 1e-12:
                raise MeasurementError("slanted wall: cannot fit line — measured points share the same y coordinate")
            b = sum((p[1] - my) * (p[0] - mx) for p in pts) / syy
            a = mx - b * my
            residuals = [(p, p[0] - (a + b * p[1])) for p in pts]
            for p, d in residuals:
                if abs(d) > 30:
                    warnings.append(f"slanted wall: point ({p[0]:.0f}, {p[1]:.0f}) is {d:+.0f} mm off the fitted line")

            def line(y: float) -> int:
                return num(a + b * y)

            old_b = _xy(raw, "X_berging_front:path.1")
            old_c = _xy(raw, "X_berging_kitchen:path.0")
            k_ref = None
            for prefix, p in point_refs(raw, "R_kitchen_dining"):
                if abs(p[1] - y_k) <= 5 and p[0] < xe - 10:
                    k_ref = prefix
            p0_new = [line(p0_old[1]), num(p0_old[1])]
            room_p0 = _nearest_vertex(raw, "R_kitchen_dining", "polygon", p0_old)
            st_b = _nearest_vertex(raw, "R_storage", "polygon", old_b, tol=40)
            st_c = _nearest_vertex(raw, "R_storage", "polygon", old_c, tol=40)
            # keep how far the wall runs past the storage front face / kitchen rear corner (to its outer corners)
            (_, sy), (_, ey) = get(raw, "X_slant:path")
            y_start = y_f + (sy - get(raw, "X_berging_front:path.1.1"))
            y_end = p0_new[1] + (ey - p0_old[1])
            set_(raw, "X_slant:path", [[line(y_start), num(y_start)], [line(y_end), num(y_end)]])
            set_(raw, "X_rear_kitchen:path.0", list(p0_new))
            set_(raw, "X_berging_front:path.1.0", line(y_f))
            set_(raw, "X_berging_kitchen:path.0.0", line(y_p))
            touched |= {"X_slant:path.0.0", "X_slant:path.0.1", "X_slant:path.1.0", "X_slant:path.1.1"}
            touched |= {"X_rear_kitchen:path.0.0", "X_berging_front:path.1.0", "X_berging_kitchen:path.0.0"}
            for ref in (st_b, st_c):
                if ref:
                    set_(raw, f"{ref}.0", line(get(raw, f"{ref}.1")))
                    touched.add(f"{ref}.0")
            if k_ref:
                set_(raw, f"{k_ref}.0", line(y_k))
                touched.add(f"{k_ref}.0")
            if room_p0:
                set_(raw, room_p0, list(p0_new))
                touched |= {f"{room_p0}.0"}
        out_id = self._r("out").id
        if out_id in vals:
            a, b = self.current_line(raw)
            xin = a + b * ys
            xo = xe - vals[out_id]
            set_(raw, "X_slant:thickness", num((xin - xo) * math.cos(math.atan(b))))
            touched.add("X_slant:thickness")
        return ApplyResult(touched=touched, residuals=residuals, warnings=warnings)
