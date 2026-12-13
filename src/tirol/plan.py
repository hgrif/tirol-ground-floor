"""Load plan.json, validate its schema, and derive geometry (wall solids, room polygons, areas)."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from tirol.paths import ROOT

PLAN_PATH = ROOT / "model/plan.json"
DEFAULT_GARDEN_AZIMUTH_DEG = 90.0  # used only when plan.json has no site.garden_azimuth_deg
DEFAULT_CEILING_HEIGHT = 2350
DEFAULT_WALL_HEIGHT = 2450
DEFAULT_OPENING_HEIGHT = 2100
DEFAULT_OPENING_SILL = 0


def _check_finite_point(pt: tuple[float, float]) -> tuple[float, float]:
    x, y = pt
    if isinstance(x, bool) or isinstance(y, bool) or not (math.isfinite(x) and math.isfinite(y)):
        raise ValueError(f"point must contain two finite numbers, got {pt!r}")
    return (float(x), float(y))


class WallSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(min_length=1)
    path: list[tuple[float, float]] = Field(min_length=2)
    thickness: float = Field(gt=0)
    grow: Literal["left", "right"]
    height: float = Field(default=DEFAULT_WALL_HEIGHT, gt=0)

    @field_validator("path")
    @classmethod
    def _finite_path(cls, v: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [_check_finite_point(p) for p in v]


class OpeningSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(min_length=1)
    wall: str = Field(min_length=1)
    kind: str = Field(default="opening", min_length=1)
    sill: float = Field(default=DEFAULT_OPENING_SILL, ge=0)
    height: float = Field(default=DEFAULT_OPENING_HEIGHT, gt=0)
    segment: int | None = Field(default=None, ge=0)
    x_range: tuple[float, float] | None = None
    y_range: tuple[float, float] | None = None

    @field_validator("segment", mode="before")
    @classmethod
    def _no_bool_segment(cls, v: Any) -> Any:
        if isinstance(v, bool):
            raise ValueError("segment must be an integer, not bool")
        return v

    @model_validator(mode="after")
    def _ordered_ranges(self) -> OpeningSchema:
        for attr in ("x_range", "y_range"):
            rng = getattr(self, attr)
            if rng is not None:
                lo, hi = rng
                if not (math.isfinite(lo) and math.isfinite(hi)) or lo >= hi:
                    raise ValueError(f"{attr} must satisfy lo < hi, got {list(rng)!r}")
        return self


class RoomSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(min_length=1)
    name_en: str = Field(min_length=1)
    polygon: list[tuple[float, float]] = Field(min_length=3)
    ceiling_height: float = Field(default=DEFAULT_CEILING_HEIGHT, gt=0)

    @field_validator("polygon")
    @classmethod
    def _finite_polygon(cls, v: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [_check_finite_point(p) for p in v]


class PlanSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    walls: list[WallSchema]
    rooms: list[RoomSchema]
    openings: list[OpeningSchema]
    fixtures: list[dict[str, Any]] = Field(default_factory=list)
    items: list[dict[str, Any]] = Field(default_factory=list)
    roof_features: list[dict[str, Any]] = Field(default_factory=list)
    drainage: list[dict[str, Any]] = Field(default_factory=list)


@dataclass
class Plan:
    raw: dict

    @classmethod
    def load(cls, path: Path = PLAN_PATH) -> Plan:
        return cls(json.loads(Path(path).read_text()))

    @property
    def walls(self) -> list[dict]:
        return self.raw["walls"]

    @property
    def rooms(self) -> list[dict]:
        return self.raw["rooms"]

    @property
    def openings(self) -> list[dict]:
        return self.raw["openings"]

    @property
    def fixtures(self) -> list[dict]:
        return self.raw.get("fixtures", [])

    @property
    def items(self) -> list[dict]:
        """Existing loose fittings (toilet, hand basin, ...) in the variant item format (tirol.design.model.ItemSpec)."""
        return self.raw.get("items", [])

    @property
    def roof_features(self) -> list[dict]:
        return self.raw.get("roof_features", [])

    @property
    def drainage(self) -> list[dict]:
        return self.raw.get("drainage", [])

    @property
    def site(self) -> dict:
        return self.raw.get("site") or {}

    @property
    def garden_azimuth_deg(self) -> float:
        """Compass bearing (deg clockwise from true north) of plan +y, the view from the house into the garden.

        +x (party wall) then bears azimuth + 90 and the street (-y) azimuth + 180. Falls back to 90 (east, the old
        default of the Blender styles) when plan.json has no ``site`` block.
        """
        return float(self.site.get("garden_azimuth_deg", DEFAULT_GARDEN_AZIMUTH_DEG)) % 360.0

    def wall(self, wall_id: str) -> dict:
        for w in self.walls:
            if w["id"] == wall_id:
                return w
        raise KeyError(f"unknown wall {wall_id!r}")


def wall_solid(wall: dict) -> Polygon:
    """Polygon of a wall: its face path thickened to the 'grow' side."""
    grow = wall["grow"]
    if grow not in ("left", "right"):
        raise ValueError(f"wall {wall.get('id', '?')}: invalid grow side {grow!r} (expected 'left' or 'right')")
    line = LineString(wall["path"])
    dist = wall["thickness"] if grow == "left" else -wall["thickness"]
    return line.buffer(dist, single_sided=True, join_style="mitre", mitre_limit=10)


def wall_face(wall: dict, side: str) -> list[list[float]]:
    """The face polyline (mm) on the ``side`` ("left" / "right" of the path direction) of a wall: the path itself on
    the side the wall does not grow to, else the path offset by the thickness."""
    if side == wall["grow"]:
        line = LineString(wall["path"]).offset_curve(
            wall["thickness"] if side == "left" else -wall["thickness"], join_style="mitre", mitre_limit=10
        )
        if line.is_empty:
            raise ValueError(f"wall {wall.get('id', '?')}: offset_curve produced empty geometry")
        if line.geom_type == "MultiLineString":
            line = max(line.geoms, key=lambda g: g.length)
        return [[round(x, 1), round(y, 1)] for x, y in line.coords]
    return [[round(x, 1), round(y, 1)] for x, y in wall["path"]]


def room_polygon(room: dict) -> Polygon:
    return Polygon(room["polygon"])


def walls_union(plan: Plan) -> Polygon:
    return unary_union([wall_solid(w) for w in plan.walls])


def footprint(plan: Plan) -> Polygon:
    """Outer footprint = union of rooms and walls, holes filled with sharp architectural corners."""
    u = unary_union([room_polygon(r) for r in plan.rooms] + [wall_solid(w) for w in plan.walls])
    u = u.buffer(30, join_style="mitre").buffer(-30, join_style="mitre")  # close hairline gaps between wall/room faces
    if u.geom_type == "MultiPolygon":
        u = max(u.geoms, key=lambda g: g.area)
    return Polygon(u.exterior)


def room_table(plan: Plan) -> list[dict]:
    rows = []
    for r in plan.rooms:
        p = room_polygon(r)
        minx, miny, maxx, maxy = p.bounds
        rows.append(
            {
                "id": r["id"],
                "name": r["name_en"],
                "area_m2": round(p.area / 1e6, 2),
                "bbox_w_m": round((maxx - minx) / 1000, 2),
                "bbox_d_m": round((maxy - miny) / 1000, 2),
                "ceiling_m": r.get("ceiling_height", DEFAULT_CEILING_HEIGHT) / 1000,
                "confidence": r.get("confidence", ""),
            }
        )
    return rows
