"""Core site-measurement types, field links, and basic coordinate/fixture specs."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

from tirol.fields import Expr, eval_expr, get, has_element, num, point_refs, set_

Prim = tuple  # ("dim", p1, p2) | ("diag", p1, p2) | ("pt", p)


class MeasurementError(ValueError):
    pass


ZONES = {
    "Z1": "Street side (outside, front-left)",
    "Z2": "Hall, front door, WC & meter-cupboard doors",
    "Z3": "Living room & stair",
    "Z4": "Dining zone & rear cupboard (+ garden readings)",
    "Z5": "Kitchen (faceted rear glazing)",
    "Z6": "Storage (berging) & slanted wall",
}

# Plan-coordinate window shown on each zone sheet: (xmin, xmax, ymin, ymax)
ZONE_VIEW = {
    "Z1": (-3000, 1200, -1000, 3400),
    "Z2": (2300, 5800, -700, 3100),
    "Z3": (-700, 5800, -700, 9000),
    "Z4": (-900, 6700, 8000, 12300),
    "Z5": (-4600, 1600, 7200, 15000),
    "Z6": (-3300, 400, 1700, 8100),
}

# Field shorthands used across zone specs and markers
PX, PT = "W_party:path.0.0", "W_party:thickness"
RY, RT = "W_rear_orig:path.0.1", "W_rear_orig:thickness"
LT, FT = "W_left:thickness", "W_front:thickness"
EX, EY, ET = "W_entree:path.0.0", "W_entree:path.1.1", "W_entree:thickness"
SX, SY = "W_stair:path.0.0", "W_stair:path.1.1"
XR, XRT = "X_right:path.0.0", "X_right:thickness"
DY, DX0, DT = "X_rear_dining:path.0.1", "X_rear_dining:path.0.0", "X_rear_dining:thickness"
KY, KT = "X_dining_kast:path.0.1", "X_dining_kast:thickness"
BF, BFT = "X_berging_front:path.0.1", "X_berging_front:thickness"
BK, BKT = "X_berging_kitchen:path.0.1", "X_berging_kitchen:thickness"
CF, CR, CY, CL = "X_kast:path.0.1", "X_kast:path.1.0", "X_kast:path.2.1", "X_kast:path.3.0"

TIP_REVEAL = (
    "Measure at the side of the opening (the reveal), square to the wall, from finished face to finished face; "
    "ignore frames and sills that stick out."
)
TIP_CEIL = (
    "Tape from floor finish to ceiling, ~1 m from walls; hold the tape vertical (use a level). Note floor covering."
)
TIP_HEAD = "Floor finish to the underside of the opening (head/lintel or top of frame rebate)."


def g(raw: dict, ref: str):
    return get(raw, ref)


@dataclass
class Reading:
    id: str
    zone: str
    what: str
    marker: Callable[[dict], list[Prim]] = lambda raw: []
    base: Expr = field(default_factory=list)
    sign: float = 1
    unit: str = "mm"
    tip: str = ""


@dataclass
class Near:
    """Link: every path/polygon point of the ``scope`` elements whose ``axis`` coordinate is within ``tol`` of
    ``at`` (evaluated before the change) moves by ``factor × delta``."""

    axis: int
    at: Expr
    scope: list[str]
    tol: float = 5
    factor: float = 1
    other: tuple[float, float] | None = None  # optional filter on the other coordinate

    def resolve(self, raw: dict) -> list[str]:
        at = eval_expr(raw, self.at)
        refs = []
        for eid in self.scope:
            if not has_element(raw, eid):
                continue
            for prefix, p in point_refs(raw, eid):
                if abs(p[self.axis] - at) <= self.tol and (
                    self.other is None or self.other[0] <= p[1 - self.axis] <= self.other[1]
                ):
                    refs.append(f"{prefix}.{self.axis}")
        return refs


@dataclass
class Fields:
    """Link: explicit field references, moved by ``factor × delta`` (or set to ``new`` when ``absolute=True``)."""

    refs: list[str]
    factor: float = 1
    absolute: bool = False

    def resolve(self, raw: dict) -> list[str]:
        return [r for r in self.refs if get(raw, r, None) is not None]


@dataclass
class ApplyResult:
    """Stateless result returned by ``Spec.apply()`` (field refs touched + any fit residuals/warnings)."""

    touched: set[str] = field(default_factory=set)
    residuals: list[tuple[tuple[float, float], float]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class Spec:
    priority: str  # "A" defines the geometry, "B" details
    why: str
    readings: list[Reading]

    @property
    def key(self) -> str:
        return self.readings[0].id

    @property
    def ids(self) -> list[str]:
        return [r.id for r in self.readings]

    def model_element(self) -> str:
        return ""

    def expected(self, raw: dict) -> dict[str, float | None]:
        raise NotImplementedError

    def apply(self, raw: dict, vals: dict[str, float]) -> ApplyResult:
        """Apply the available readings; return an ApplyResult with the field refs this spec determines."""
        raise NotImplementedError


@dataclass
class Coord(Spec):
    target: str = ""
    links: list = field(default_factory=list)

    def model_element(self) -> str:
        return self.target.split(":")[0]

    def expected(self, raw: dict) -> dict[str, float | None]:
        old = get(raw, self.target, None)
        if old is None:
            return {r.id: None for r in self.readings}
        return {r.id: (old - eval_expr(raw, r.base)) / r.sign for r in self.readings}

    def apply(self, raw: dict, vals: dict[str, float]) -> ApplyResult:
        present = [r for r in self.readings if r.id in vals]
        if not present:
            return ApplyResult()
        values = [eval_expr(raw, r.base) + r.sign * vals[r.id] for r in present]
        new = num(sum(values) / len(values))
        old = get(raw, self.target, None)
        linked_delta: dict[str, float] = {}
        linked_abs: set[str] = set()
        if old is not None:
            for link in self.links:
                is_abs = isinstance(link, Fields) and link.absolute
                for ref in link.resolve(raw):
                    if ref != self.target:
                        if is_abs:
                            linked_abs.add(ref)
                        else:
                            linked_delta.setdefault(ref, link.factor)
        set_(raw, self.target, new)
        if old is not None:
            delta = new - old
            for ref, factor in linked_delta.items():
                set_(raw, ref, num(get(raw, ref) + factor * delta))
            for ref in linked_abs:
                set_(raw, ref, new)
        return ApplyResult(touched={self.target, *linked_delta, *linked_abs})


@dataclass
class Check(Spec):
    predict: Callable[[dict], float] | None = None
    element: str = ""

    def model_element(self) -> str:
        return self.element

    def expected(self, raw: dict) -> dict[str, float | None]:
        return {self.key: self.predict(raw)}

    def apply(self, raw: dict, vals: dict[str, float]) -> ApplyResult:
        return ApplyResult()


def _upsert_fixture(raw: dict, fid: str, kind: str, poly: list[list[int]]) -> None:
    fixtures = raw.setdefault("fixtures", [])
    for f in fixtures:
        if f["id"] == fid:
            f["polygon"] = poly
            return
    fixtures.append({"id": fid, "kind": kind, "polygon": poly, "confidence": "measured_on_site"})


@dataclass
class RectFixture(Spec):
    """Rectangular fixture from 4 readings: offset from the party-wall face to its near edge, offset from the front
    wall face to its near edge, size along x, size along y."""

    fixture_id: str = ""
    kind: str = ""

    def model_element(self) -> str:
        return self.fixture_id

    def expected(self, raw: dict) -> dict[str, float | None]:
        poly = get(raw, f"{self.fixture_id}:polygon", None)
        if poly is None:
            return {r.id: None for r in self.readings}
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        px = get(raw, "W_party:path.0.0")
        dx, dy, sx, sy = self.ids
        return {dx: px - max(xs), dy: min(ys), sx: max(xs) - min(xs), sy: max(ys) - min(ys)}

    def apply(self, raw: dict, vals: dict[str, float]) -> ApplyResult:
        if not all(i in vals for i in self.ids):
            return ApplyResult()
        dx, dy, sx, sy = (vals[i] for i in self.ids)
        x1 = get(raw, "W_party:path.0.0") - dx
        x0, y0, y1 = x1 - sx, dy, dy + sy
        poly = [[num(x0), num(y0)], [num(x1), num(y0)], [num(x1), num(y1)], [num(x0), num(y1)]]
        _upsert_fixture(raw, self.fixture_id, self.kind, poly)
        return ApplyResult(touched={f"{self.fixture_id}:polygon"})


@dataclass
class PointFixture(Spec):
    """Round object (soil stack): x of the centre from the living-room left wall, depth of the centre behind the
    shaft's living-room face, outside diameter."""

    fixture_id: str = ""
    kind: str = ""

    def model_element(self) -> str:
        return self.fixture_id

    @staticmethod
    def _face(raw: dict) -> float:
        return get(raw, "W_shaft:path.0.1") + get(raw, "W_shaft:thickness")

    def expected(self, raw: dict) -> dict[str, float | None]:
        poly = get(raw, f"{self.fixture_id}:polygon", None)
        if poly is None:
            return {r.id: None for r in self.readings}
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        ix, iy, idia = self.ids
        return {ix: cx, iy: self._face(raw) - cy, idia: max(xs) - min(xs)}

    def apply(self, raw: dict, vals: dict[str, float]) -> ApplyResult:
        if not all(i in vals for i in self.ids):
            return ApplyResult()
        x, depth, dia = (vals[i] for i in self.ids)
        cx, cy, r = x, self._face(raw) - depth, dia / 2
        poly = [[num(cx + r * math.cos(k * math.pi / 4)), num(cy + r * math.sin(k * math.pi / 4))] for k in range(8)]
        _upsert_fixture(raw, self.fixture_id, self.kind, poly)
        return ApplyResult(touched={f"{self.fixture_id}:polygon"})
