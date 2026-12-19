"""Lighting & electrical plan of a variant: `model/lighting/<variant>.json`.

A lighting plan sits *next to* a variant (it is not a furniture slot): its switches and sockets stay outside furniture
checks and Pascal, while its indoor fittings are exported to ``geometry.json`` (``fixtures_geometry``) and drawn in
Blender (``scripts/blender/light_fittings.py``). It reads the composed variant for rooms, walls, doors and furniture
(a pendant can be linked to a variant item with ``item``), and is checked by `tirol.lighting.checks`.

Conventions as plan.json: mm, origin = front-left inner corner of the living room, +x party wall, +y garden.
Heights (``z``) are above the finished floor: switches 1050, sockets 300 (Dutch practice), worktop sockets ~1100.

Three kinds of grouping:
- **group** = switching group (schakelgroep): the fixtures one switch gang turns on together.
- **circuit** = final circuit in the meter cupboard (groep in de meterkast, NEN 1010).
- **switch.controls** = the groups a switch (one box, one or more gangs) operates.
"""

from __future__ import annotations

import itertools
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from shapely.geometry import Point, Polygon, box

from tirol.paths import ROOT

if TYPE_CHECKING:
    from tirol.design.apply import AppliedVariant
    from tirol.plan import Plan

LIGHTING_DIR = ROOT / "model/lighting"

Mount = Literal["recessed", "surface", "pendant", "track", "wall", "linear", "plug"]


@dataclass(frozen=True)
class LightType:
    key: str
    name: str
    mount: Mount
    lumens: float  # per fixture; for linear types per metre; for track per spot
    ceiling: bool  # fixed to the ceiling (ceiling-construction checks apply)
    linear: bool = False  # placed with a `path`
    note: str = ""


# Typical LED output (lm) of common residential fittings; override per fixture with `lumens`.
# fmt: off
LIGHT_TYPES: dict[str, LightType] = {t.key: t for t in [
    LightType("downlight", "Recessed downlight (inbouwspot)", "recessed", 500, True,
              note="Needs ~80-100 mm void above the ceiling: plasterboard on joists, a lowered ceiling or a koof."),
    LightType("surface_spot", "Surface-mounted spot (opbouwspot)", "surface", 450, True),
    LightType("ceiling_light", "Surface-mounted ceiling light (plafondlamp)", "surface", 1200, True),
    LightType("pendant", "Pendant (hanglamp)", "pendant", 800, True),
    LightType("track", "Surface track / rail with spots (railsysteem)", "track", 450, True, linear=True,
              note="`count` spots on one rail; fed from one ceiling point, so it suits concrete ceilings."),
    LightType("led_strip", "LED profile / strip", "linear", 800, False, linear=True,
              note="Lumens per metre; wall, under-cabinet or cove mounted (not a ceiling point)."),
    LightType("wall_light", "Wall light (wandlamp)", "wall", 400, False),
    LightType("picture_light", "Picture / wall-washer light", "wall", 250, False),
    LightType("floor_lamp", "Floor lamp (plugged in)", "plug", 600, False),
    LightType("desk_lamp", "Desk lamp (plugged in)", "plug", 400, False),
    LightType("outdoor_wall", "Outdoor wall light (IP44+)", "wall", 400, False),
]}
# fmt: on

SocketKind = Literal["wall", "worktop", "floor", "under_counter", "outdoor", "perilex", "data"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Circuit(_Strict):
    id: str
    name: str
    kind: Literal["lighting", "sockets", "dedicated"]
    phases: Literal[1, 2, 3] = 1
    note: str = ""


class Group(_Strict):
    """Switching group. ``control``: "switch" = operated by wall switches (must appear in a switch's `controls`;
    switched plug-in lamps attach via ``Socket.switched_by`` referencing a "switch" group); "local" = switch on the
    fitting / pull cord (floor lamp, meter-cupboard light)."""

    id: str
    name: str
    dimmable: bool = False
    control: Literal["switch", "local"] = "switch"
    note: str = ""


class Fixture(_Strict):
    id: str
    type: str  # key in LIGHT_TYPES
    group: str
    circuit: str | None = None  # None for plug-in lamps (their socket carries the circuit)
    x: float | None = None
    y: float | None = None
    path: list[tuple[float, float]] | None = None  # linear types (track, led_strip)
    count: int = 1  # spots on a track
    item: str | None = None  # variant item id this fixture *is* (pendant / floor lamp drawn by the variant)
    product: str | None = None  # model/products/<id>.json (kind "lighting") the owner picked for this fitting
    z: float | None = None  # wall lights: centre height; pendants: underside of the shade; default from type / item
    lumens: float | None = None  # override (per fixture, per metre for led_strip, per spot for track)
    kelvin: int = 2700
    # finish for the Blender model (sRGB hex): rail / shade / body colour, and the spots' colour on a track
    color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    accent: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    outdoor: bool = False
    label: str = ""
    note: str = ""

    @model_validator(mode="after")
    def _position(self) -> Fixture:
        if self.type not in LIGHT_TYPES:
            raise ValueError(f"fixture {self.id}: unknown type {self.type!r} (known: {', '.join(LIGHT_TYPES)})")
        lt = LIGHT_TYPES[self.type]
        if lt.linear and (not self.path or len(self.path) < 2):
            raise ValueError(f"fixture {self.id}: a {self.type} needs a `path` of 2+ points")
        if not lt.linear and self.item is None and (self.x is None or self.y is None):
            raise ValueError(f"fixture {self.id}: give x/y or `item`")
        return self


class Switch(_Strict):
    id: str
    x: float
    y: float
    z: float = 1050
    controls: list[str] = Field(min_length=1)  # group ids, one gang each
    kind: Literal["switch", "dimmer", "sensor"] = "switch"
    note: str = ""


class Socket(_Strict):
    """One outlet box. ``gangs`` = outlets in the box (2 = double). ``appliance`` = the fixed appliance it feeds
    (hob / oven / oven_compact / dishwasher / fridge / freezer / quooker / ...), matched against the variant's kitchen
    features. A data outlet (``kind: data``) has no circuit."""

    id: str
    x: float
    y: float
    z: float = 300
    gangs: int = 2
    kind: SocketKind = "wall"
    circuit: str | None = None
    appliance: str | None = None
    switched_by: str | None = None  # group id: a switched socket for a plug-in lamp
    note: str = ""


class LightingPlan(_Strict):
    schema_ref: str | None = Field(default=None, alias="$schema")
    variant: str
    title: str = ""
    status: Literal["draft", "proposal", "agreed"] = "draft"
    notes: list[str] = []
    targets: dict[str, float] = {}  # room id -> lm/m2 target (overrides the zone default)
    circuits: list[Circuit] = []
    groups: list[Group] = []
    fixtures: list[Fixture] = []
    switches: list[Switch] = []
    sockets: list[Socket] = []


def lighting_path(variant: str) -> Path:
    return LIGHTING_DIR / f"{variant}.json"


def list_lighting() -> list[str]:
    return sorted(p.stem for p in LIGHTING_DIR.glob("*.json") if not p.name.endswith(".schema.json"))


def load_lighting(variant_or_path: str | Path) -> LightingPlan:
    p = Path(variant_or_path)
    if not p.suffix:
        p = lighting_path(str(variant_or_path))
    lp = LightingPlan.model_validate(json.loads(p.read_text()))
    if lp.variant != p.stem:
        raise ValueError(f"lighting file {p.name}: variant {lp.variant!r} does not match filename stem {p.stem!r}")
    return lp


def json_schema() -> dict:
    return LightingPlan.model_json_schema()


# ------------------------------------------------------------------------------------------- ceiling zones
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


@dataclass(frozen=True)
class CeilingZones:
    """Ceiling construction zones of an applied variant (mm polygons)."""

    concrete: Polygon  # 1985 concrete 1st-floor slab
    rooflights: tuple[Polygon, ...]  # lichtstraat / rooflight strips (no ceiling)
    unknown: Polygon | None  # old shed (R_kast) whose ceiling construction is unverified

    def zone_at(self, p: tuple[float, float]) -> Literal["rooflight", "concrete", "unknown", "timber"]:
        pt = Point(p)
        if any(rl.buffer(1).contains(pt) for rl in self.rooflights):
            return "rooflight"
        if self.concrete.buffer(1).contains(pt):
            return "concrete"
        if self.unknown is not None and self.unknown.buffer(1).contains(pt):
            return "unknown"
        return "timber"

    def overlays(self) -> list[tuple[Literal["concrete", "rooflight", "unknown"], Polygon]]:
        """Ordered (kind, polygon) pairs for 2D / DXF rendering."""
        out: list[tuple[Literal["concrete", "rooflight", "unknown"], Polygon]] = [("concrete", self.concrete)]
        out.extend(("rooflight", rl) for rl in self.rooflights)
        if self.unknown is not None:
            out.append(("unknown", self.unknown))
        return out


def ceiling_zones(av: AppliedVariant) -> CeilingZones:
    """Derive ceiling construction zones (concrete slab, rooflights, old shed) once for checks, 2D and DXF."""
    from tirol.plan import room_polygon

    rooflights = tuple(Polygon(rf["polygon"]) for rf in av.plan.roof_features if rf.get("kind") == "rooflight_strip")
    base_shed = next((r for r in av.base.rooms if r["id"] == "R_kast"), None)
    unknown = room_polygon(base_shed) if base_shed else None
    return CeilingZones(concrete=house_slab(av.base), rooflights=rooflights, unknown=unknown)


# ------------------------------------------------------------------------------------------- resolved fixtures
@dataclass
class PlacedFixture:
    spec: Fixture
    type: LightType
    points: list[tuple[float, float]]  # spot positions (1 for point fixtures, `count` along a track, path for strips)
    z: float | None
    lumens: float  # total output of this fixture
    length: float = 0.0  # mm, linear types

    @property
    def id(self) -> str:
        return self.spec.id

    @property
    def anchor(self) -> tuple[float, float]:
        """Representative point: the fixture itself, or the middle of a track / strip."""
        if len(self.points) == 1:
            return self.points[0]
        return _along(self.spec.path or self.points, 0.5)


def _length(path: list[tuple[float, float]]) -> float:
    return sum(math.dist(a, b) for a, b in itertools.pairwise(path))


def _along(path: list[tuple[float, float]], t: float) -> tuple[float, float]:
    """Point at fraction t (0..1) of the path length."""
    total = _length(path)
    target = t * total
    for a, b in itertools.pairwise(path):
        seg = math.dist(a, b)
        if target <= seg or b == path[-1]:
            f = 0 if seg == 0 else min(1.0, target / seg)
            return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
        target -= seg
    return path[-1]


def place_fixtures(lp: LightingPlan, items_by_id: dict) -> list[PlacedFixture]:
    """Resolve positions, heights and total lumens. ``items_by_id``: variant PlacedItem by id (for ``item`` links)."""
    out = []
    for f in lp.fixtures:
        lt = LIGHT_TYPES[f.type]
        per = f.lumens if f.lumens is not None else lt.lumens
        z = f.z
        if lt.linear:
            path = [tuple(p) for p in f.path or []]
            length = _length(path)
            if lt.mount == "track":
                n = max(1, f.count)
                pts = [_along(path, (i + 0.5) / n) for i in range(n)]
                lumens = per * n
            else:
                pts = path
                lumens = per * length / 1000
            out.append(PlacedFixture(f, lt, pts, z, lumens, length))
            continue
        x, y = f.x, f.y
        if f.item is not None:
            it = items_by_id.get(f.item)
            if it is None:
                raise KeyError(f"fixture {f.id}: item {f.item!r} is not in the variant")
            x = f.x if f.x is not None else it.spec.x
            y = f.y if f.y is not None else it.spec.y
            if z is None and lt.mount == "pendant":
                z = it.z0
        if z is None and lt.mount == "pendant":
            z = 1600.0
        if z is None and lt.mount == "wall":
            z = 1800.0
        out.append(PlacedFixture(f, lt, [(float(x), float(y))], z, per))
    return out


def fixtures_geometry(lp: LightingPlan, items_by_id: dict, geo: dict) -> list[dict]:
    """geometry.json "lighting" entries: the fittings the Blender build draws (scripts/blender/light_fittings.py).

    Skips fittings that *are* a variant item (``item``: the item is drawn already) and outdoor fittings. Adds what the
    3D build needs and the plan does not say: ``ceiling`` (mm, the ceiling height of the room the fitting hangs in)
    and, for wall-mounted types, ``rotation_deg`` facing away from the nearest wall (item convention: front = local -y).
    """
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import nearest_points

    rooms = [(Polygon(r["polygon"]), float(r.get("ceiling_height") or 2350)) for r in geo.get("rooms", [])]
    walls = [Polygon(w["polygon"]) for w in geo.get("walls", []) if len(w.get("polygon", [])) >= 3]
    out: list[dict] = []
    for pf in place_fixtures(lp, items_by_id):
        f = pf.spec
        # a fitting that *is* a variant item is drawn by that item, unless the plan picks a product for a pendant:
        # then the fitting is drawn (product shape) and the item is skipped in Blender (``replaces_item``)
        replaces = f.item is not None and bool(f.product) and pf.type.mount == "pendant"
        if (f.item is not None and not replaces) or f.outdoor:
            continue
        ax, ay = pf.anchor
        pt = Point(ax, ay)
        room_poly = next((poly for poly, _ in rooms if poly.covers(pt)), None)
        ceiling = next((h for poly, h in rooms if poly.covers(pt)), None)
        if ceiling is None and rooms:
            room_poly, ceiling = min(rooms, key=lambda r: r[0].distance(pt))
        e = {
            "id": f.id,
            "type": f.type,
            "mount": pf.type.mount,
            "points": [[round(x, 1), round(y, 1)] for x, y in pf.points],
            "ceiling": ceiling or 2350.0,
            **({"path": [[round(x, 1), round(y, 1)] for x, y in f.path]} if f.path else {}),
            **({"z": pf.z} if pf.z is not None else {}),
            **({"color": f.color} if f.color else {}),
            **({"accent": f.accent} if f.accent else {}),
            **({"product": f.product} if f.product else {}),
            **({"replaces_item": f.item} if replaces else {}),
        }
        if pf.type.mount == "pendant":  # long pendants (arched rods) follow the table they hang over
            under = [
                it
                for it in items_by_id.values()
                if "table" in str(it.spec.type) and it.footprint.buffer(1.0).covers(pt)
            ]
            if under:
                e["rotation_deg"] = float(under[0].spec.rotation or 0.0)
        if pf.type.mount == "wall" and walls:
            wall = min(walls, key=lambda w: w.distance(pt))
            near = nearest_points(wall, pt)[0]
            nx, ny = ax - near.x, ay - near.y
            if math.hypot(nx, ny) <= 1e-6:
                # Wall light lies directly on or inside its host wall: derive inward normal from the closest wall face
                segs = [
                    (LineString([a, b]).distance(pt), math.dist(a, b), a, b)
                    for a, b in itertools.pairwise(wall.exterior.coords)
                    if math.dist(a, b) > 1e-6
                ]
                if segs:
                    min_d = min(s[0] for s in segs)
                    # Prefer the longer wall face when equidistant (e.g. near a corner / end cap)
                    _, seg_len, (x1, y1), (x2, y2) = max(
                        (s for s in segs if s[0] <= min_d + 1.0),
                        key=lambda s: s[1],
                    )
                    nx, ny = -(y2 - y1) / seg_len, (x2 - x1) / seg_len
                    if room_poly is not None:
                        rc = room_poly.representative_point()
                        if nx * (rc.x - ax) + ny * (rc.y - ay) < 0:
                            nx, ny = -nx, -ny
                    else:
                        wc = wall.centroid
                        if nx * (ax - wc.x) + ny * (ay - wc.y) < 0:
                            nx, ny = -nx, -ny
            if math.hypot(nx, ny) > 1e-6:
                e["rotation_deg"] = round(math.degrees(math.atan2(nx, -ny)) % 360, 1)
        out.append(e)
    return out
