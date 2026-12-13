"""Geometry and kitchen-layout validation helpers for `tirol.design.ops`."""

from __future__ import annotations

import itertools
import math

from shapely.geometry import Point as ShpPoint
from shapely.geometry import Polygon

from tirol.design.library import get
from tirol.design.ops.workspace import OpError, _r
from tirol.plan import wall_face

MAX_PUSH = 150  # mm: a module the run layout has to push further than this from its offset does not fit there


def _pair(s: str) -> tuple[float, float]:
    a, b = (float(v) for v in s.replace(" ", "").split(","))
    return a, b


def _path(s: str) -> list[list[float]]:
    return [[_r(v) for v in _pair(p)] for p in s.split()]


def _range_args(a) -> dict:
    out = {}
    if a.x_range:
        out["x_range"] = [_r(v) for v in _pair(a.x_range)]
    if a.y_range:
        out["y_range"] = [_r(v) for v in _pair(a.y_range)]
    return out


def _width(e: dict) -> float:
    return e.get("w") or get(e["type"]).w


def _module_w(role: str, f: dict) -> float:
    from tirol.design.kitchen import APPLIANCES

    return f.get("w") or (APPLIANCES[role].w if role in APPLIANCES else 600)


def _check_features(e: dict) -> None:
    w = _width(e)
    for f in e.get("features", []):
        half = _module_w(f["role"], f) / 2
        if f["offset"] - half < -1 or f["offset"] + half > w + 1:
            raise OpError(
                f"{e['id']}: {f['role']} at offset {f['offset']} (module {2 * half:.0f}) does not fit in the {w:.0f} run"
            )
    # the shared kitchen model (kitchen.layout_modules) pushes a module aside when it collides with its neighbour and
    # stacks modules at the same offset (oven + compact oven, hob over oven); refuse only real displacements
    from tirol.design.kitchen import kitchen_tier, layout_modules, roles_for

    tier = kitchen_tier(e["type"])
    if not tier:
        return
    table = roles_for(tier)
    groups: dict[float, list[dict]] = {}
    for f in sorted(e.get("features", []), key=lambda f: f["offset"]):
        if f["role"] in table:
            groups.setdefault(f["offset"], []).append(f)
    sorted_groups = sorted(groups.items())
    feats = [(f["role"], f["offset"], f.get("w")) for f in e.get("features", [])]
    role_mods = [mod for mod in layout_modules(w, feats, tier) if mod["roles"]]
    if len(role_mods) < len(sorted_groups):
        off, grp = sorted_groups[len(role_mods)]
        roles_str = " + ".join(f["role"] for f in grp)
        raise OpError(f"{e['id']}: no room for the {roles_str} module at offset {off}; its neighbours are in the way")
    for (off, grp), mod in zip(sorted_groups, role_mods, strict=True):
        ovens = [_module_w(f["role"], f) for f in grp if f["role"] in ("oven", "oven_compact")]
        want = max(ovens or [_module_w(f["role"], f) for f in grp])
        moved = abs(mod["x0"] + mod["w"] / 2 - off)
        if moved > MAX_PUSH or mod["w"] < want - 1:
            raise OpError(
                f"{e['id']}: no room for the {' + '.join(mod['roles'])} module at offset "
                f"{off}: the run layout puts it at {mod['x0'] + mod['w'] / 2:.0f} "
                f"({mod['w']:.0f} wide); its neighbours are in the way"
            )


def _face_lines(w: dict) -> list[tuple[tuple[float, float], tuple[float, float], float]]:
    """Both faces of every segment of a wall: (start point, unit direction, segment length)."""
    out = []
    pts = w["path"]
    for (x1, y1), (x2, y2) in itertools.pairwise(pts):
        L = math.hypot(x2 - x1, y2 - y1)
        if L <= 1e-6:
            continue
        ux, uy = (x2 - x1) / L, (y2 - y1) / L
        nx, ny = (-uy, ux) if w["grow"] == "left" else (uy, -ux)
        t = w["thickness"]
        out += [((x1, y1), (ux, uy), L), ((x1 + nx * t, y1 + ny * t), (ux, uy), L)]
    return out


def _slide(p, d, along, walls: list[dict], tol: float = 5.0) -> tuple[list[float], str | None]:
    """Move point `p` by `d`; if it sits on the face of a wall that crosses the moved wall (e.g. the slanted wall),
    keep it on that face: the intersection of the moved wall's line with that face. Returns (point, wall id)."""
    tx, ty = p[0] + d[0], p[1] + d[1]
    best = None
    for w in walls:
        for (fx, fy), (ux, uy), seg_len in _face_lines(w):
            cross = along[0] * uy - along[1] * ux
            if abs(cross) < 0.1:  # parallel to the moved wall: not a crossing wall
                continue
            dist = abs((p[0] - fx) * uy - (p[1] - fy) * ux)  # distance to the face line
            proj = (p[0] - fx) * ux + (p[1] - fy) * uy
            seg_ok = -tol <= proj <= seg_len + tol
            if dist < tol and seg_ok and (best is None or dist < best[0]):
                # line through (tx, ty) along `along` ∩ face line
                s_ = ((fx - tx) * uy - (fy - ty) * ux) / cross
                best = (dist, [tx + along[0] * s_, ty + along[1] * s_], w["id"])
    if best is None:
        return [_r(tx), _r(ty)], None
    return [_r(best[1][0]), _r(best[1][1])], best[2]


def wall_side_towards(wall: dict, room: dict) -> str:
    """'left' / 'right': the face of ``wall`` that looks into ``room`` (a probe 100 mm off each face's middle)."""
    poly = Polygon(room["polygon"])
    best = None
    for side in ("left", "right"):
        face = wall_face(wall, side)
        hits = 0
        for (x1, y1), (x2, y2) in itertools.pairwise(face):
            L = math.hypot(x2 - x1, y2 - y1) or 1.0
            ux, uy = (x2 - x1) / L, (y2 - y1) / L
            nx, ny = (-uy, ux) if side == "left" else (uy, -ux)
            hits += poly.contains(ShpPoint((x1 + x2) / 2 + nx * 100, (y1 + y2) / 2 + ny * 100))
        if hits and (best is None or hits > best[0]):
            best = (hits, side)
    if best is None:
        raise OpError(f"wall {wall['id']} has no face towards room {room['id']}")
    return best[1]
