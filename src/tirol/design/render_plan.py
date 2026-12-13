"""2D plan PNG of a variant: zones, furniture + clearances, work triangle, soil-stack runs, changes vs the current
situation and check findings.

    render_variant_plan(av, report)   # -> derived/<name>/plan/plan.png (+ compare.png)

Same axes convention as `tirol.render`: x -> party wall, y -> garden, mm, equal aspect.
"""

from __future__ import annotations

import contextlib
import math
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Arc, Circle, Ellipse, Rectangle
from matplotlib.patches import Polygon as MplPolygon
from matplotlib.ticker import FuncFormatter, MultipleLocator
from shapely.geometry import Point, Polygon
from shapely.ops import polylabel, unary_union

from tirol.design.apply import DRAIN_ROLES, AppliedVariant, PlacedItem, soil_stack_point
from tirol.design.checks import Finding, Report
from tirol.design.kitchen import expand as expand_kitchen
from tirol.design.library import is_person
from tirol.export import opening_boxes
from tirol.paths import outputs
from tirol.plan import Plan, footprint, room_polygon, wall_solid

DPI = 160

ZONE_COLOURS = {
    "living": "#fbe4f0",
    "kitchen": "#ffe8cc",
    "dining": "#fdf1c4",
    "kitchen_dining": "#fde3c8",
    "bathroom": "#d9eefc",
    "wc": "#d5f3f6",
    "utility": "#ebe5fd",
    "storage": "#eceff3",
    "hall": "#efede9",
    "circulation": "#efede9",
    "stair": "#e4e1dd",
    "study": "#e8f7c9",
    "bedroom": "#dfe5fd",
    "technical": "#e9e9ec",
    "other": "#f4f4f5",
}
BASE_ROOM = "#f3ede4"  # base rooms without a zone

CATEGORY_COLOURS = {
    "kitchen": "#fb923c",
    "appliance": "#a78bfa",
    "sanitary": "#22d3ee",
    "living": "#f472b6",
    "dining": "#c08a4a",
    "storage": "#94a3b8",
    "technical": "#78716c",
    "bedroom": "#818cf8",
    "study": "#84cc16",
    "people": "#475569",
}

WALL_STYLE = {  # state -> (face colour, edge colour, line width)
    "load_bearing": ("#111827", "#000000", 1.2),
    "uncertain": ("#4b5563", "#111827", 0.8),
    "partition": ("#9ca3af", "#6b7280", 0.4),
    "added": ("#16a34a", "#14532d", 0.8),
}
DEMOLISH_FC, DEMOLISH_EC = "#fecaca", "#dc2626"
OPENING_FC = {"window": "#93c5fd", "door": "#fde68a", "door_pair": "#fde68a", "sliding_door": "#fde68a",
              "opening": "#ffffff"}  # fmt: skip
ADDED_EC, MODIFIED_EC = "#16a34a", "#7c3aed"
SEVERITY_COLOURS = {"error": "#dc2626", "warning": "#f59e0b", "info": "#3b82f6"}
TRIANGLE_C = "#b45309"
STACK_C = "#7c2d12"


# --------------------------------------------------------------------------------------------- helpers
def _wall_state(w: dict, added_ids: set[str]) -> str:
    if w["id"] in added_ids or w.get("added_by_variant"):
        return "added"
    lb = w.get("load_bearing", False)
    if lb is True:
        return "load_bearing"
    if lb is False or lb is None:
        return "partition"
    return "uncertain"  # 'unknown' or a descriptive string: to be confirmed by the structural engineer


def _poly_patch(poly: Polygon, **kw) -> MplPolygon:
    return MplPolygon(list(poly.exterior.coords), closed=True, **kw)


def _box_points(b: dict) -> list[tuple[float, float]]:
    ca, sa = math.cos(b["angle_rad"]), math.sin(b["angle_rad"])
    hl, hd = b["length"] / 2, b["depth"] / 2
    cx, cy = b["center"]
    return [(cx + ca * u - sa * v, cy + sa * u + ca * v) for u, v in [(-hl, -hd), (hl, -hd), (hl, hd), (-hl, hd)]]


def _short_name(it: PlacedItem) -> str:
    if it.spec.label:
        return it.spec.label
    name = it.lib.name.split(" (")[0]
    if len(name) > 16 and "," in name:
        name = name.split(",")[0]
    return name


def _upright(deg: float) -> float:
    deg = (deg + 180) % 360 - 180
    if deg > 90:
        deg -= 180
    elif deg <= -90:
        deg += 180
    return deg


def _mm_per_pt(ax) -> float:
    """Data mm per typographic point (after limits + equal aspect are fixed)."""
    fig = ax.figure
    fig.canvas.draw()  # resolve the equal-aspect box
    bb = ax.get_window_extent()
    (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
    pts_w, pts_h = bb.width / fig.dpi * 72, bb.height / fig.dpi * 72
    return max((x1 - x0) / pts_w, (y1 - y0) / pts_h)


def _drain_point(it: PlacedItem) -> tuple[float, float]:
    fp = it.feature_points()
    return next((fp[r] for r in ("sink", "tap", *DRAIN_ROLES) if r in fp), (it.spec.x, it.spec.y))


def plan_bounds(av: AppliedVariant, margin: float = 700) -> tuple[float, float, float, float]:
    geoms = [footprint(av.base), footprint(av.plan)] + [it.footprint for it in av.items]
    minx, miny, maxx, maxy = unary_union(geoms).bounds
    return minx - margin, miny - margin, maxx + margin, maxy + margin


# --------------------------------------------------------------------------------------------- drawing
def _draw_rooms(ax, plan: Plan, label_fs: float, avoid=None) -> None:
    for r in plan.rooms:
        p = room_polygon(r)
        zone = r.get("zone")
        ax.add_patch(_poly_patch(p, fc=ZONE_COLOURS.get(zone, BASE_ROOM) if zone else BASE_ROOM, ec="none",
                                 zorder=1))  # fmt: skip
    for r in plan.rooms:
        p = room_polygon(r)
        free = p.buffer(-150)
        if avoid is not None and not free.is_empty:
            free = free.difference(avoid)
        if free.is_empty or free.area < 0.4e6:
            free = p
        if free.geom_type != "Polygon":
            free = max(getattr(free, "geoms", [free]), key=lambda g: g.area)
        try:
            c = polylabel(free, tolerance=20)
        except Exception:  # noqa: BLE001 - degenerate polygon: fall back
            c = free.representative_point()
        h = r.get("ceiling_height")
        small = p.area < 3e6
        name = "\n".join(textwrap.wrap(r["name_en"], 14)) if small else r["name_en"]
        txt = f"{name}\n{p.area / 1e6:.1f} m²" + (f"{chr(10) if small else '  ·  '}h {h / 1000:.2f} m" if h else "")
        ax.text(c.x, c.y, txt, ha="center", va="center", fontsize=label_fs * (0.72 if small else 1), color="#374151", zorder=9,
                fontweight="bold", linespacing=1.2,
                bbox={"boxstyle": "round,pad=0.25", "fc": "white", "ec": "none", "alpha": 0.6})  # fmt: skip


def _draw_walls(ax, plan: Plan, added_ids: set[str]) -> None:
    for w in plan.walls:
        fc, ec, lw = WALL_STYLE[_wall_state(w, added_ids)]
        ax.add_patch(_poly_patch(wall_solid(w), fc=fc, ec=ec, lw=lw, zorder=5))


def _draw_removed_walls(ax, walls: list[dict], fs: float) -> None:
    for w in walls:
        s = wall_solid(w)
        ax.add_patch(_poly_patch(s, fc=DEMOLISH_FC, ec=DEMOLISH_EC, lw=1.2, ls="--", hatch="////", zorder=5))
        c = s.representative_point()
        lb = _wall_state(w, set())
        tag = "demolish" + {"load_bearing": " (load-bearing!)", "uncertain": " (structure?)"}.get(lb, "")
        (x1, y1), (x2, y2) = w["path"][0], w["path"][-1]
        ang = _upright(math.degrees(math.atan2(y2 - y1, x2 - x1)))
        ax.text(c.x, c.y, tag, fontsize=fs, color=DEMOLISH_EC, ha="center", va="center", rotation=ang, zorder=11,
                fontweight="bold", bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": "none", "alpha": 0.8})  # fmt: skip


def _draw_swing(ax, b: dict, wall: dict, swing: dict, colour: str) -> None:
    ang = b["angle_rad"]
    d = (math.cos(ang), math.sin(ang))
    n_left = (-math.sin(ang), math.cos(ang))
    n = n_left if swing.get("into") == "left" else (-n_left[0], -n_left[1])
    t = wall["thickness"]
    cx, cy = b["center"][0] + n[0] * t / 2, b["center"][1] + n[1] * t / 2  # face on the swing side
    L = b["length"]
    e1 = (cx - d[0] * L / 2, cy - d[1] * L / 2)
    e2 = (cx + d[0] * L / 2, cy + d[1] * L / 2)
    axis = 0 if abs(d[0]) >= abs(d[1]) else 1
    lo, hi = (e1, e2) if e1[axis] <= e2[axis] else (e2, e1)
    leaves = [(lo, hi), (hi, lo)] if b["kind"] == "door_pair" else [(lo, hi) if swing.get("hinge", "start") == "start" else (hi, lo)]  # fmt: skip
    radius = L / 2 if b["kind"] == "door_pair" else L
    a_open = math.degrees(math.atan2(n[1], n[0]))
    for hinge, other in leaves:
        a_closed = math.degrees(math.atan2(other[1] - hinge[1], other[0] - hinge[0]))
        if round((a_open - a_closed) % 360) == 90:
            t1, t2 = a_closed, a_open
        else:
            t1, t2 = a_open, a_closed
        ax.add_patch(Arc(hinge, 2 * radius, 2 * radius, theta1=t1, theta2=t2, color=colour, lw=0.8, ls="--",
                         zorder=7))  # fmt: skip
        ax.plot([hinge[0], hinge[0] + n[0] * radius], [hinge[1], hinge[1] + n[1] * radius], color=colour, lw=1.2,
                zorder=7, solid_capstyle="butt")  # fmt: skip


def _draw_openings(ax, plan: Plan, added: set[str], modified: set[str]) -> None:
    for b in opening_boxes(plan):
        o = next(o for o in plan.openings if o["id"] == b["id"])
        if b["id"] in added:
            ec, lw = ADDED_EC, 1.6
        elif b["id"] in modified:
            ec, lw = MODIFIED_EC, 1.6
        else:
            ec, lw = ("#1e3a8a", 0.5) if b["kind"] == "window" else ("#92400e", 0.3)
        ax.add_patch(MplPolygon(_box_points(b), closed=True, fc=OPENING_FC.get(b["kind"], "#ffffff"), ec=ec, lw=lw,
                                zorder=6))  # fmt: skip
        if b["kind"] == "sliding_door":
            pts = _box_points(b)
            mid = [((pts[0][0] + pts[3][0]) / 2, (pts[0][1] + pts[3][1]) / 2),
                   ((pts[1][0] + pts[2][0]) / 2, (pts[1][1] + pts[2][1]) / 2)]  # fmt: skip
            ax.plot(*zip(*mid, strict=True), color="#92400e", lw=0.8, zorder=7)
        if o.get("swing"):
            _draw_swing(ax, b, plan.wall(o["wall"]), o["swing"], ec if ec in (ADDED_EC, MODIFIED_EC) else "#92400e")


def _draw_removed_openings(ax, av: AppliedVariant) -> None:
    gone_walls = {w["id"] for w in av.removed_walls}
    ids = {o["id"] for o in av.removed_openings if o["wall"] not in gone_walls}
    for b in opening_boxes(av.base):
        if b["id"] in ids:
            ax.add_patch(MplPolygon(_box_points(b), closed=True, fc="#ffffff", ec=DEMOLISH_EC, lw=1.2, ls="--",
                                    hatch="xx", zorder=6))  # fmt: skip


def _draw_fixtures(ax, plan: Plan) -> None:
    for f in plan.fixtures:
        if f.get("z0", 0) >= 1500:  # overhead ceiling koof / bulkhead: dashed outline only (above plan cut)
            ax.add_patch(MplPolygon(f["polygon"], closed=True, fc="none", ec="#6b7280", lw=0.7, ls="--", zorder=8))
        else:
            ax.add_patch(
                MplPolygon(f["polygon"], closed=True, fc="#e5e7eb", ec="#6b7280", lw=0.5, hatch="///", zorder=2)
            )


def _draw_person(ax, it: PlacedItem) -> None:
    """Top view of a scale figure: shoulders (ellipse), head (circle) and a nose tick towards the front."""
    col = CATEGORY_COLOURS["people"]
    rot = it.spec.rotation
    ax.add_patch(Ellipse((it.spec.x, it.spec.y), it.w, it.d, angle=rot, fc=col, alpha=0.55, ec="#1f2937", lw=0.5,
                         zorder=11))  # fmt: skip
    r = 0.30 * it.w
    ax.add_patch(Circle((it.spec.x, it.spec.y), r, fc="#e2e8f0", ec="#1f2937", lw=0.6, zorder=12))
    fx, fy = it.front_direction()
    ax.plot([it.spec.x + fx * r, it.spec.x + fx * r * 1.45], [it.spec.y + fy * r, it.spec.y + fy * r * 1.45],
            color="#1f2937", lw=0.8, zorder=12)  # fmt: skip


def _draw_items(ax, items: list[PlacedItem], mmpt: float) -> None:
    people = [it for it in items if is_person(it.lib.key)]
    for it in people:
        _draw_person(ax, it)
    for it in (i for i in items if i.lib.key == "styling"):  # cushions, vases: a thin outline, no label
        ax.add_patch(_poly_patch(it.footprint, fc="none", ec="#6b7280", lw=0.3, zorder=9))
    items = [it for it in items if not is_person(it.lib.key) and it.lib.key != "styling"]
    for it in items:
        col = CATEGORY_COLOURS.get(it.lib.category, "#9ca3af")
        for zone in it.clearances.values():
            ax.add_patch(_poly_patch(zone, fc=col, alpha=0.10, ec="none", zorder=3))
            ax.add_patch(_poly_patch(zone, fc="none", ec=col, alpha=0.55, lw=0.5, ls=(0, (3, 3)), hatch="...",
                                     zorder=3))  # fmt: skip
    for it in items:
        col = CATEGORY_COLOURS.get(it.lib.category, "#9ca3af")
        overhead = it.z0 >= 1000
        if overhead:
            ax.add_patch(_poly_patch(it.footprint, fc="none", ec=col, lw=1.0, ls="--", zorder=8))
        else:
            ax.add_patch(_poly_patch(it.footprint, fc=col, alpha=0.45 if it.lib.soft else 0.75, ec="#1f2937",
                                     lw=0.4 if it.lib.soft else 0.7, ls="--" if it.lib.soft else "-", zorder=8))  # fmt: skip
        # front tick: small triangle on the front edge pointing outwards
        fx, fy = it.front_direction()
        px, py = -fy, fx
        mx, my = it.spec.x + fx * it.d / 2, it.spec.y + fy * it.d / 2
        if it.lib.l_leg:  # L / U: tick on the inner edge of the main run
            leg = min(it.lib.l_leg, it.w, it.d)
            mx, my = it.local_to_world(0 if it.lib.shape == "u" else -leg / 2, it.d / 2 - leg)
        s = min(140.0, 0.2 * it.w, 0.4 * it.d)
        tri = [(mx + px * s, my + py * s), (mx - px * s, my - py * s), (mx + fx * s * 1.1, my + fy * s * 1.1)]
        ax.add_patch(MplPolygon(tri, closed=True, fc="#1f2937", ec="none", zorder=9))
        _draw_kitchen_modules(ax, it)
        # feature points of runs (sink / hob / ...)
        for role, (x, y) in it.feature_points().items():
            if it.spec.features:
                ax.plot(x, y, marker="o", ms=4, mfc="white", mec="#1f2937", mew=0.7, zorder=10)
                ax.text(x, y + 0.0, role, fontsize=4.5, ha="center", va="bottom", zorder=10, color="#1f2937")
        # label along the long axis, font size fitted to the footprint
        name = _short_name(it)
        dims = f"{it.w / 10:.0f}×{it.d / 10:.0f}"
        long_, short = max(it.w, it.d), min(it.w, it.d)
        rot = it.spec.rotation if it.w >= it.d else it.spec.rotation + 90
        lx, ly = it.spec.x, it.spec.y
        if it.lib.l_leg:  # L: label in the longer leg, not in the free inner corner
            leg = min(it.lib.l_leg, it.w, it.d)
            short = leg
            lx, ly = (
                it.local_to_world(0, it.d / 2 - leg / 2) if it.w >= it.d else it.local_to_world(it.w / 2 - leg / 2, 0)
            )
        nchars = max(len(name), len(dims))
        fs = min(7.0, 0.85 * long_ / (nchars * 0.55 * mmpt), 0.8 * short / (2 * 1.25 * mmpt))
        if fs < 3.8:  # does not fit: one line, allow up to the long side
            txt = name if 0.85 * long_ / (len(name) * 0.55 * mmpt) >= 3.8 else name.split()[0]
            fs = max(3.8, min(6.0, 0.85 * long_ / (len(txt) * 0.55 * mmpt)))
        else:
            txt = f"{name}\n{dims}"
        ax.text(lx, ly, txt, fontsize=fs, ha="center", va="center", rotation=_upright(rot), zorder=10,
                color="#111827", linespacing=1.1, rotation_mode="anchor")  # fmt: skip


def _draw_kitchen_modules(ax, it: PlacedItem) -> None:
    """Cabinet module seams (thin lines across the front row) and back-row outlines, from the shared layout."""
    k = expand_kitchen(it)
    if not k or k["tier"] == "wall":
        return
    y0, y1 = -it.d / 2, -it.d / 2 + k["front_depth"]
    for m in k["modules"][1:]:
        x = m["x0"] - it.w / 2
        (ax0, ay0), (ax1, ay1) = it.local_to_world(x, y0), it.local_to_world(x, y1)
        ax.plot([ax0, ax1], [ay0, ay1], color="#1f2937", lw=0.35, zorder=9)
    for b in k["back"]:
        by0 = y1 + b["offset"]
        corners = [(b["start"], by0), (b["end"], by0), (b["end"], by0 + b["depth"]), (b["start"], by0 + b["depth"])]
        pts = [it.local_to_world(x - it.w / 2, y) for x, y in corners]
        ax.add_patch(MplPolygon(pts, closed=True, fc="none", ec="#1f2937", lw=0.45, zorder=9))
        for m in b["modules"][1:]:  # back rows are laid out from their end (they face the other way)
            x = b["end"] - m["x0"] - it.w / 2
            (ax0, ay0), (ax1, ay1) = it.local_to_world(x, by0), it.local_to_world(x, by0 + b["depth"])
            ax.plot([ax0, ax1], [ay0, ay1], color="#1f2937", lw=0.35, zorder=9)


def _draw_triangle(ax, items: list[PlacedItem]) -> list[float] | None:
    pts: dict[str, tuple[float, float]] = {}
    for it in items:
        for role, p in it.feature_points().items():
            pts.setdefault(role, p)
    if not all(r in pts for r in ("sink", "hob", "fridge")):
        return None
    tri = [pts["sink"], pts["hob"], pts["fridge"]]
    cx, cy = sum(p[0] for p in tri) / 3, sum(p[1] for p in tri) / 3
    runs = [it for it in items if it.spec.features]
    fx, fy = runs[0].front_direction() if runs else (0.0, -1.0)
    fallback = (-fx, -fy)  # 'side' is measured outwards; negate so labels land in front of the run
    legs = []
    for i in range(3):
        a, b = tri[i], tri[(i + 1) % 3]
        d = math.dist(a, b)
        legs.append(d)
        ax.plot([a[0], b[0]], [a[1], b[1]], color=TRIANGLE_C, lw=1.3, ls=(0, (5, 3)), zorder=12)
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        nx, ny = (-(b[1] - a[1]) / d, (b[0] - a[0]) / d) if d else (0.0, 0.0)
        side = (mx - cx) * nx + (my - cy) * ny
        if abs(side) < 50:  # (nearly) collinear: put the label on the working side of the run
            side = -(fallback[0] * nx + fallback[1] * ny) or 1.0
        off = 330 if side > 0 else -330
        ax.text(mx + nx * off, my + ny * off, f"{d / 1000:.2f} m", fontsize=6, color=TRIANGLE_C, zorder=13,
                ha="center", va="center", fontweight="bold",
                bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": TRIANGLE_C, "lw": 0.5})  # fmt: skip
    return legs


def _draw_stack(ax, av: AppliedVariant) -> list[tuple[str, float]]:
    try:
        sx, sy = soil_stack_point(av.base)
    except KeyError:
        return []
    runs = []
    for it in av.items:
        if not it.has_drain:
            continue
        x, y = _drain_point(it)
        d = math.dist((x, y), (sx, sy))
        runs.append((it.id, d))
        ax.plot([sx, x], [sy, y], color=STACK_C, lw=0.8, ls=(0, (2, 2)), zorder=11, alpha=0.8)
        ax.text(x + (sx - x) * 0.25, y + (sy - y) * 0.25, f"{d / 1000:.1f} m", fontsize=5.5, color=STACK_C,
                ha="center", va="center", zorder=12,
                bbox={"boxstyle": "round,pad=0.12", "fc": "white", "ec": "none", "alpha": 0.85})  # fmt: skip
    ax.add_patch(Circle((sx, sy), 110, fc="white", ec=STACK_C, lw=1.5, zorder=13))
    ax.plot([sx - 78, sx + 78], [sy - 78, sy + 78], color=STACK_C, lw=1.2, zorder=14)
    ax.plot([sx - 78, sx + 78], [sy + 78, sy - 78], color=STACK_C, lw=1.2, zorder=14)
    ax.annotate("soil stack", (sx, sy), (sx + 250, sy + 320), fontsize=6.5, color=STACK_C, fontweight="bold",
                zorder=14, arrowprops={"arrowstyle": "-", "color": STACK_C, "lw": 0.6},
                bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": "none", "alpha": 0.85})  # fmt: skip
    return runs


def _draw_findings(ax, findings: list[Finding]) -> None:
    for i, f in enumerate(findings, 1):
        if f.where is None:
            continue
        x, y = f.where
        col = SEVERITY_COLOURS.get(f.severity, "#6b7280")
        ax.add_patch(Circle((x, y), 150, fc=col, ec="white", lw=1.0, zorder=20, alpha=0.95))
        ax.text(x, y, str(i), fontsize=6.5, color="white", ha="center", va="center", fontweight="bold", zorder=21)


def _setup_axes(ax, bounds) -> None:
    minx, miny, maxx, maxy = bounds
    ax.set_xlim(minx, maxx)
    ax.set_ylim(miny, maxy)
    ax.set_aspect("equal")
    ax.xaxis.set_major_locator(MultipleLocator(1000))
    ax.yaxis.set_major_locator(MultipleLocator(1000))
    fmt = FuncFormatter(lambda v, _: f"{v / 1000:g}")
    ax.xaxis.set_major_formatter(fmt)
    ax.yaxis.set_major_formatter(fmt)
    ax.tick_params(labelsize=6)
    ax.grid(True, lw=0.2, color="#e5e7eb", zorder=0)
    ax.set_axisbelow(True)
    ax.set_xlabel("x [m] → party wall / neighbour", fontsize=7)
    ax.set_ylabel("y [m] → rear garden", fontsize=7)
    ax.text((minx + maxx) / 2, miny + 150, "▼ street (front)", ha="center", va="bottom", fontsize=7, color="#6b7280")
    ax.text((minx + maxx) / 2, maxy - 150, "▲ garden (rear)", ha="center", va="top", fontsize=7, color="#6b7280")


def _draw_base(ax, plan: Plan, bounds) -> None:
    """Current situation: same style, no variant changes."""
    _setup_axes(ax, bounds)
    _draw_rooms(ax, plan, 7)
    _draw_fixtures(ax, plan)
    _draw_walls(ax, plan, set())
    _draw_openings(ax, plan, set(), set())


def _draw_variant(ax, av: AppliedVariant, bounds, findings: list[Finding] | None) -> dict:
    _setup_axes(ax, bounds)
    mmpt = _mm_per_pt(ax)
    avoid = [it.footprint.buffer(80) for it in av.items if it.z0 < 1000]
    avoid += [Polygon(f["polygon"]) for f in av.plan.fixtures if f.get("z0", 0) < 1500]
    with contextlib.suppress(KeyError):
        avoid.append(Point(soil_stack_point(av.base)).buffer(350))
    avoid = unary_union(avoid) if avoid else None
    _draw_rooms(ax, av.plan, 7, avoid)
    _draw_fixtures(ax, av.plan)
    _draw_items(ax, av.items, mmpt)
    added_w = {w["id"] for w in av.added_walls}
    _draw_walls(ax, av.plan, added_w)
    _draw_removed_walls(ax, av.removed_walls, 6)
    _draw_openings(ax, av.plan, {o["id"] for o in av.added_openings}, {m["after"]["id"] for m in av.modified_openings})
    _draw_removed_openings(ax, av)
    legs = _draw_triangle(ax, av.items)
    runs = _draw_stack(ax, av)
    if findings:
        _draw_findings(ax, findings)
    return {"triangle": legs, "stack_runs": runs}


# --------------------------------------------------------------------------------------------- side panel
class _Panel:
    """Simple top-down writer in axes coordinates."""

    def __init__(self, ax):
        self.ax, self.y = ax, 0.995
        ax.set_axis_off()
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)

    def heading(self, text: str) -> None:
        self.y -= 0.012
        self.ax.text(0, self.y, text, fontsize=8.5, fontweight="bold", va="top", color="#111827")
        self.y -= 0.022

    def line(self, text: str, fs: float = 6.5, colour: str = "#1f2937", indent: float = 0.0, **kw) -> None:
        n = text.count("\n") + 1
        self.ax.text(indent, self.y, text, fontsize=fs, va="top", color=colour, linespacing=1.25, **kw)
        self.y -= n * fs * 0.0024 + 0.004

    def swatch(self, text: str, **style) -> None:
        h = 0.012
        self.ax.add_patch(Rectangle((0, self.y - h), 0.09, h, transform=self.ax.transAxes, **style))
        self.ax.text(0.12, self.y - h / 2, text, fontsize=6.5, va="center", color="#1f2937")
        self.y -= h + 0.006

    def line_swatch(self, text: str, **style) -> None:
        h = 0.012
        self.ax.plot([0, 0.09], [self.y - h / 2] * 2, **style)
        self.ax.text(0.12, self.y - h / 2, text, fontsize=6.5, va="center", color="#1f2937")
        self.y -= h + 0.006


def _summary(report: Report | None, info: dict) -> list[str]:
    lines = []
    if report is not None:
        n = {s: sum(f.severity == s for f in report.findings) for s in SEVERITY_COLOURS}
        lines.append(f"Checks: {n['error']} errors · {n['warning']} warnings · {n['info']} info")
    if info.get("triangle"):
        legs = info["triangle"]
        lines.append(
            "Work triangle: " + " / ".join(f"{v / 1000:.1f}" for v in legs) + f" m (Σ {sum(legs) / 1000:.1f} m)"
        )
    if info.get("stack_runs"):
        far = max(info["stack_runs"], key=lambda r: r[1])
        lines.append(f"Drains to soil stack: {len(info['stack_runs'])}, longest {far[0]} {far[1] / 1000:.1f} m")
    return lines


def _draw_panel(ax, av: AppliedVariant, report: Report | None, info: dict) -> None:
    p = _Panel(ax)
    errors = report is not None and not report.ok
    summary = _summary(report, info)
    if summary:
        col = "#fee2e2" if errors else ("#fef3c7" if report and report.findings else "#dcfce7")
        ax.text(0, p.y, "\n".join(summary), fontsize=7, va="top", linespacing=1.4,
                bbox={"boxstyle": "round,pad=0.5", "fc": col, "ec": "#9ca3af", "lw": 0.6})  # fmt: skip
        p.y -= len(summary) * 0.0245 + 0.02

    if av.variant.description:
        desc = textwrap.shorten(av.variant.description, 320, placeholder=" …")
        p.line("\n".join(textwrap.wrap(desc, 60)), fs=6.2, colour="#4b5563", style="italic")

    p.heading("Walls")
    for state, label in [("load_bearing", "existing, load-bearing"), ("uncertain", "existing, load-bearing ? (engineer)"),
                         ("partition", "existing partition"), ("added", "new wall (variant)")]:  # fmt: skip
        fc, ec, lw = WALL_STYLE[state]
        p.swatch(label, fc=fc, ec=ec, lw=lw)
    p.swatch("demolish (removed by variant)", fc=DEMOLISH_FC, ec=DEMOLISH_EC, lw=1.0, ls="--", hatch="////")

    p.heading("Openings")
    p.swatch("window", fc=OPENING_FC["window"], ec="#1e3a8a", lw=0.5)
    p.swatch("door / door pair", fc=OPENING_FC["door"], ec="#92400e", lw=0.3)
    p.swatch("new opening", fc="white", ec=ADDED_EC, lw=1.6)
    p.swatch("modified opening", fc="white", ec=MODIFIED_EC, lw=1.6)
    p.swatch("removed opening (closed up)", fc="white", ec=DEMOLISH_EC, lw=1.0, ls="--", hatch="xx")

    cats = sorted({it.lib.category for it in av.items if not is_person(it.lib.key)})
    cats_people = any(is_person(it.lib.key) for it in av.items)
    if cats:
        p.heading("Items (label = name, w×d cm; ▲ = front)")
        for c in cats:
            p.swatch(c, fc=CATEGORY_COLOURS.get(c, "#9ca3af"), alpha=0.75, ec="#1f2937", lw=0.6)
        p.swatch("clearance / free floor zone", fc="#9ca3af", alpha=0.2, ec="#6b7280", lw=0.5, ls="--", hatch="...")
        if info.get("triangle"):
            p.line_swatch("kitchen work triangle (sink–hob–fridge)", color=TRIANGLE_C, lw=1.3, ls=(0, (5, 3)))
        if info.get("stack_runs"):
            p.line_swatch("drain → soil stack (straight-line distance)", color=STACK_C, lw=0.8, ls=(0, (2, 2)))
        if cats_people:
            p.swatch("person (scale figure, 1.75 m / child 1.20 m)", fc=CATEGORY_COLOURS["people"], alpha=0.55,
                     ec="#1f2937", lw=0.5)  # fmt: skip

    zones = sorted({r.get("zone") for r in av.plan.rooms if r.get("zone")})
    p.heading("Room zones")
    for z in zones:
        p.swatch(z.replace("_", " + ") if z == "kitchen_dining" else z, fc=ZONE_COLOURS.get(z, BASE_ROOM), ec="#9ca3af",
                 lw=0.4)  # fmt: skip
    p.swatch("unchanged room (no zone)", fc=BASE_ROOM, ec="#9ca3af", lw=0.4)

    if report is not None and report.findings:
        p.heading(f"Findings ({len(report.findings)})")
        for i, f in enumerate(report.findings, 1):
            if p.y < 0.03:
                p.line(f"… {len(report.findings) - i + 1} more in report.md", fs=6, colour="#6b7280")
                break
            col = SEVERITY_COLOURS.get(f.severity, "#6b7280")
            ax.plot(0.02, p.y - 0.006, marker="o", ms=9, mfc=col, mec="none")
            ax.text(0.02, p.y - 0.006, str(i), fontsize=5.5, color="white", ha="center", va="center", fontweight="bold")
            msg = textwrap.shorten(f"[{f.check}] {f.message}", 150, placeholder=" …")
            p.line("\n".join(textwrap.wrap(msg, 58)), fs=6, indent=0.06)
        if any(f.where is None for f in report.findings):
            p.line("(findings without a location are listed but not marked on the plan)", fs=5.5, colour="#6b7280")


# --------------------------------------------------------------------------------------------- entry points
def _subtitle(av: AppliedVariant) -> tuple[str, str]:
    v = av.variant
    if v.status == "example":
        return "EXAMPLE — not the owner's design", "#dc2626"
    if v.status == "owner_sketch":
        return f"Owner sketch: {v.source_sketch or '(source sketch not given)'}", "#1d4ed8"
    return f"Draft variant '{v.name}'", "#4b5563"


def render_variant_plan(av: AppliedVariant, report: Report | None = None, out: Path | None = None) -> Path:
    """Write the variant plan PNG (and `compare.png` next to it). Returns the plan PNG path."""
    out = Path(out) if out else outputs(av.name).plan_png
    out.parent.mkdir(parents=True, exist_ok=True)
    bounds = plan_bounds(av)
    findings = report.findings if report is not None else None
    sub, sub_c = _subtitle(av)

    fig = plt.figure(figsize=(19, 17))
    gs = fig.add_gridspec(1, 2, width_ratios=[3.3, 1], wspace=0.03, left=0.04, right=0.985, top=0.93, bottom=0.04)
    ax = fig.add_subplot(gs[0])
    info = _draw_variant(ax, av, bounds, findings)
    _draw_panel(fig.add_subplot(gs[1]), av, report, info)
    fig.suptitle(av.variant.title, fontsize=15, fontweight="bold", y=0.985)
    fig.text(0.5, 0.955, sub, ha="center", va="center", fontsize=11, color=sub_c, fontweight="bold")
    fig.savefig(out, dpi=DPI)
    plt.close(fig)

    _render_compare(av, bounds, out.parent / "compare.png", sub, sub_c)
    return out


def _render_compare(av: AppliedVariant, bounds, out: Path, sub: str, sub_c: str) -> Path:
    fig, (a0, a1) = plt.subplots(1, 2, figsize=(22, 15.5))
    fig.subplots_adjust(left=0.035, right=0.99, top=0.9, bottom=0.04, wspace=0.08)
    _draw_base(a0, av.base, bounds)
    a0.set_title("Current situation (plan.json)", fontsize=12, fontweight="bold")
    _draw_variant(a1, av, bounds, None)
    a1.set_title(f"Variant: {av.variant.title}", fontsize=12, fontweight="bold")
    fig.suptitle(f"{av.variant.title} — compared with the current situation (same scale)", fontsize=14,
                 fontweight="bold", y=0.985)  # fmt: skip
    fig.text(0.5, 0.945, sub, ha="center", fontsize=10, color=sub_c, fontweight="bold")
    fig.savefig(out, dpi=DPI)
    plt.close(fig)
    return out
