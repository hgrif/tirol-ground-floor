"""Load plan.json and derive geometry (wall solids, room polygons, areas)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
PLAN_PATH = ROOT / "model/plan.json"
DEFAULT_GARDEN_AZIMUTH_DEG = 90.0  # used only when plan.json has no site.garden_azimuth_deg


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
        return next(w for w in self.walls if w["id"] == wall_id)


def wall_solid(wall: dict) -> Polygon:
    """Polygon of a wall: its face path thickened to the 'grow' side."""
    line = LineString(wall["path"])
    dist = wall["thickness"] if wall["grow"] == "left" else -wall["thickness"]
    return line.buffer(dist, single_sided=True, join_style="mitre", mitre_limit=10)


def wall_face(wall: dict, side: str) -> list[list[float]]:
    """The face polyline (mm) on the ``side`` ("left" / "right" of the path direction) of a wall: the path itself on
    the side the wall does not grow to, else the path offset by the thickness."""
    if side == wall["grow"]:
        line = LineString(wall["path"]).offset_curve(
            wall["thickness"] if side == "left" else -wall["thickness"], join_style="mitre", mitre_limit=10
        )
        return [[round(x, 1), round(y, 1)] for x, y in line.coords]
    return [[round(x, 1), round(y, 1)] for x, y in wall["path"]]


def room_polygon(room: dict) -> Polygon:
    return Polygon(room["polygon"])


def walls_union(plan: Plan) -> Polygon:
    return unary_union([wall_solid(w) for w in plan.walls])


def footprint(plan: Plan) -> Polygon:
    """Outer footprint = union of rooms and walls, holes filled."""
    u = unary_union([room_polygon(r) for r in plan.rooms] + [wall_solid(w) for w in plan.walls])
    u = u.buffer(30).buffer(-30)  # close hairline gaps between wall/room faces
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
                "ceiling_m": r.get("ceiling_height", 0) / 1000,
                "confidence": r.get("confidence", ""),
            }
        )
    return rows
