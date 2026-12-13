"""Shared Pascal constants, coordinate transforms, node ids and scene builder.

Coordinates: Pascal is metres, y up, floor plane ``[x, z]``; a top view shows +x right and +z *down*. Plan mm
``(x, y)`` map to ``[x / 1000, -y / 1000]`` so the plan is not mirrored: street at the bottom, garden at the top, as
in our plan PNGs. That flip swaps handedness, so a plan rotation ``r`` (counter-clockwise, front = local -y)
becomes the yaw ``+r`` (Pascal fronts face local +z).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

PASCAL_CORE_VERSION = "1.1.6"  # @pascal-app/core / @pascal-app/cli the output was validated against
GENERATOR = "tirol.pascal"
DEFAULT_STYLE = "tirol_main"  # model/styles/<name>.json: wall + joinery colours (same profile as the styled renders)

TERRACE_FLOOR = "#b8b0a2"  # scripts/blender/materials.py `style_terrace`: storage / technical / utility rooms
TERRACE_ZONES = ("storage", "technical", "utility")
PLAN_SIDE_FACE = {"right": "a", "left": "b"}  # Pascal face a = the right-hand side of the plan direction
FACE_SIDE = {face: side for side, face in PLAN_SIDE_FACE.items()}  # {"a": "right", "b": "left"}


def m(v_mm: float) -> float:
    """mm -> metres, rounded to 0.1 mm so the output is stable."""
    return round(v_mm / 1000.0, 4) + 0.0  # + 0.0 turns -0.0 into 0.0


def to_pascal(x: float, y: float) -> list[float]:
    """Plan mm (y towards the garden) -> Pascal floor-plane metres [x, z] (z towards the street)."""
    return [m(x), m(-y)]


def to_pascal_3d(p_mm) -> list[float]:
    """Plan mm (x, y[, z up]) -> Pascal / three.js metres [x, up, -y]."""
    x, y, z = (list(p_mm) + [0.0])[:3]
    return [m(x), m(z), m(-y)]


def from_pascal(pos) -> tuple[float, float]:
    """Pascal [x, y, z] or floor-plane [x, z] metres -> plan (x, y) mm."""
    return pos[0] * 1000.0, -pos[-1] * 1000.0


def yaw(rotation_deg: float) -> float:
    """Plan rotation (deg, CCW, front = local -y) -> Pascal yaw about +y (rad, front = local +z)."""
    return round(math.radians(rotation_deg) % (2 * math.pi), 6)


def local_to_pascal(position: list[float], yaw_rad: float, lx: float, lz: float) -> list[float]:
    """Pascal's own ``runLocalToPlan`` (three.js rotation.y) on the floor plane: run-local [x, z] -> level [x, z]."""
    c, s = math.cos(yaw_rad), math.sin(yaw_rad)
    return [position[0] + lx * c + lz * s, position[2] - lx * s + lz * c]


def north_rotation(garden_azimuth_deg: float) -> float:
    """Compass bearing of plan +y -> Pascal ``site.northRotation`` (rad).

    Pascal: "rotation of true north relative to plan -z (up), clockwise" (schema/nodes/site.js @ core 1.1.6); its
    floor-plan compass and sun use it, and the scene API reports it as ``northDeg``. Plan +y (garden) is Pascal -z, i.e.
    plan up, and points at bearing ``A``; north (bearing 0) therefore lies ``A`` degrees counter-clockwise of plan up,
    which is ``(360 - A) % 360`` clockwise. Example: garden due east (A = 90) -> north is 270 deg clockwise of up
    (= 90 deg to the left), as on a map with east at the top.
    """
    return round(math.radians((360.0 - garden_azimuth_deg) % 360.0), 6)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def nid(prefix: str, *parts: str) -> str:
    """Stable Pascal id ``<prefix>_<slug>`` (Pascal ids are ``<type>_<anything>``)."""
    return f"{prefix}_{'-'.join(slug(p) for p in parts if p)}"


def _meta(tirol_id: str, confidence: str | None = None, source: str | None = None, **extra) -> dict:
    out = {"tirol_id": tirol_id}
    if confidence:
        out["confidence"] = confidence
    if source:
        out["source"] = source
    out.update({k: v for k, v in extra.items() if v is not None})
    return out


def _name(tirol_id: str, name: str | None) -> str:
    return f"{tirol_id} · {name}" if name else tirol_id


@dataclass
class Scene:
    nodes: dict
    level_id: str
    artifacts: dict = field(default_factory=dict)  # sha256 -> repo-relative path of an own GLB used by an item
    materials: dict = field(default_factory=dict)  # scene materials (exact native finishes), the graph's `materials`

    def add(self, node: dict, parent: str | None) -> str:
        node.setdefault("object", "node")
        node.setdefault("visible", True)
        node["parentId"] = parent
        node.setdefault("metadata", {})
        if node["id"] in self.nodes:
            raise ValueError(f"duplicate Pascal id {node['id']}")
        self.nodes[node["id"]] = node
        if parent is not None:
            self.nodes[parent].setdefault("children", []).append(node["id"])
        return node["id"]
