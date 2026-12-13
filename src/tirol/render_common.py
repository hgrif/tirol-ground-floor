"""Shared 2D Matplotlib plan-drawing primitives used by base plan, variant plan and lighting sheets."""

from __future__ import annotations

import textwrap
from typing import TYPE_CHECKING

from matplotlib.patches import Arc, Rectangle
from matplotlib.patches import Polygon as MplPolygon
from matplotlib.ticker import FuncFormatter, MultipleLocator
from shapely.geometry import Polygon
from shapely.ops import polylabel, unary_union

from tirol.design.checks_common import door_swing_leaves, load_bearing_state, opening_corners
from tirol.export import opening_boxes
from tirol.plan import Plan, footprint, room_polygon, wall_solid

if TYPE_CHECKING:
    from tirol.design.apply import AppliedVariant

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

WALL_STYLE = {  # state -> (face colour, edge colour, line width)
    "load_bearing": ("#111827", "#000000", 1.2),
    "uncertain": ("#4b5563", "#111827", 0.8),
    "partition": ("#9ca3af", "#6b7280", 0.4),
    "added": ("#16a34a", "#14532d", 0.8),
}
DEMOLISH_FC, DEMOLISH_EC = "#fecaca", "#dc2626"
OPENING_FC = {
    "window": "#93c5fd",
    "door": "#fde68a",
    "door_pair": "#fde68a",
    "sliding_door": "#fde68a",
    "opening": "#ffffff",
}
ADDED_EC, MODIFIED_EC = "#16a34a", "#7c3aed"
SEVERITY_COLOURS = {"error": "#dc2626", "warning": "#f59e0b", "info": "#3b82f6"}


def wall_state(w: dict, added_ids: set[str] | None = None) -> str:
    """Classify a wall for 2D rendering, aligned with `checks_common.load_bearing_state`."""
    if (added_ids and w["id"] in added_ids) or w.get("added_by_variant"):
        return "added"
    lb = load_bearing_state(w)
    if lb == "yes":
        return "load_bearing"
    if lb == "unknown":
        return "uncertain"
    return "partition"


def poly_patch(poly: Polygon, **kw) -> MplPolygon:
    return MplPolygon(list(poly.exterior.coords), closed=True, **kw)


def plan_bounds(av: AppliedVariant, margin: float = 700) -> tuple[float, float, float, float]:
    geoms = [footprint(av.base), footprint(av.plan)] + [it.footprint for it in av.items]
    minx, miny, maxx, maxy = unary_union(geoms).bounds
    return minx - margin, miny - margin, maxx + margin, maxy + margin


def setup_axes(ax, bounds: tuple[float, float, float, float]) -> None:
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


def draw_rooms(ax, plan: Plan, label_fs: float = 7.0, avoid=None) -> None:
    for r in plan.rooms:
        p = room_polygon(r)
        zone = r.get("zone")
        fc = ZONE_COLOURS.get(zone, BASE_ROOM) if zone else BASE_ROOM
        ax.add_patch(poly_patch(p, fc=fc, ec="none", zorder=1))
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
        ax.text(
            c.x,
            c.y,
            txt,
            ha="center",
            va="center",
            fontsize=label_fs * (0.72 if small else 1),
            color="#374151",
            zorder=9,
            fontweight="bold",
            linespacing=1.2,
            bbox={"boxstyle": "round,pad=0.25", "fc": "white", "ec": "none", "alpha": 0.6},
        )


def draw_walls(ax, plan: Plan, added_ids: set[str] | None = None) -> None:
    for w in plan.walls:
        fc, ec, lw = WALL_STYLE[wall_state(w, added_ids)]
        ax.add_patch(poly_patch(wall_solid(w), fc=fc, ec=ec, lw=lw, zorder=5))


def draw_fixtures(ax, plan: Plan) -> None:
    for f in plan.fixtures:
        if f.get("z0", 0) >= 1500:  # overhead ceiling koof / bulkhead: dashed outline only (above plan cut)
            ax.add_patch(MplPolygon(f["polygon"], closed=True, fc="none", ec="#6b7280", lw=0.7, ls="--", zorder=8))
        else:
            ax.add_patch(
                MplPolygon(f["polygon"], closed=True, fc="#e5e7eb", ec="#6b7280", lw=0.5, hatch="///", zorder=2)
            )


def draw_swing(ax, b: dict, wall: dict, swing: dict, colour: str = "#92400e") -> None:
    """Draw door swing arc(s) and open leaf line(s) from the canonical `DoorGeom` swing geometry."""
    for lf in door_swing_leaves(b, wall, swing):
        ax.add_patch(
            Arc(
                lf.hinge,
                2 * lf.radius,
                2 * lf.radius,
                theta1=lf.theta1,
                theta2=lf.theta2,
                color=colour,
                lw=0.8,
                ls="--",
                zorder=7,
            )
        )
        tip = lf.open_tip
        ax.plot([lf.hinge[0], tip[0]], [lf.hinge[1], tip[1]], color=colour, lw=1.2, zorder=7, solid_capstyle="butt")


def draw_openings(ax, plan: Plan, added: set[str] | None = None, modified: set[str] | None = None) -> None:
    added = added or set()
    modified = modified or set()
    openings_by_id = {o["id"]: o for o in plan.openings}
    for b in opening_boxes(plan):
        o = openings_by_id[b["id"]]
        if b["id"] in added:
            ec, lw = ADDED_EC, 1.6
        elif b["id"] in modified:
            ec, lw = MODIFIED_EC, 1.6
        else:
            ec, lw = ("#1e3a8a", 0.5) if b["kind"] == "window" else ("#92400e", 0.3)
        pts = opening_corners(b)
        ax.add_patch(MplPolygon(pts, closed=True, fc=OPENING_FC.get(b["kind"], "#ffffff"), ec=ec, lw=lw, zorder=6))
        if b["kind"] == "sliding_door":
            mid = [
                ((pts[0][0] + pts[3][0]) / 2, (pts[0][1] + pts[3][1]) / 2),
                ((pts[1][0] + pts[2][0]) / 2, (pts[1][1] + pts[2][1]) / 2),
            ]
            ax.plot(*zip(*mid, strict=True), color="#92400e", lw=0.8, zorder=7)
        if o.get("swing"):
            draw_swing(ax, b, plan.wall(o["wall"]), o["swing"], ec if ec in (ADDED_EC, MODIFIED_EC) else "#92400e")


class Panel:
    """Top-down text/legend writer in axes coordinates, scaled to the axes' real height in inches."""

    def __init__(self, ax, *, compact: bool = False):
        self.ax = ax
        self.y = 0.995
        self.compact = compact
        ax.set_axis_off()
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        self._h_in = max(ax.get_position().height * ax.figure.get_figheight(), 1.0)

    def step(self, fs: float, mult: float = 1.32) -> float:
        """Convert a font size in points to a vertical axes-fraction step."""
        return fs * mult / 72.0 / self._h_in

    def heading(self, text: str) -> None:
        self.y -= self.step(4.0 if self.compact else 8.0)
        self.ax.text(0, self.y, text, fontsize=8.5, fontweight="bold", va="top", color="#111827")
        self.y -= self.step(8.5) + self.step(2.0 if self.compact else 6.0)

    def line(self, text: str, fs: float = 6.5, colour: str = "#1f2937", indent: float = 0.0, **kw) -> None:
        n = text.count("\n") + 1
        if not self.compact:
            kw.setdefault("linespacing", 1.25)
        self.ax.text(indent, self.y, text, fontsize=fs, va="top", color=colour, **kw)
        if self.compact:
            self.y -= self.step(fs) * n
        else:
            self.y -= self.step(fs, mult=1.55) * n + self.step(2.5)

    def swatch(self, text: str, fs: float | None = None, **style) -> None:
        size = fs if fs is not None else (6.3 if self.compact else 6.5)
        h = self.step(size) * (0.8 if self.compact else 1.25)
        self.ax.add_patch(Rectangle((0, self.y - h), 0.09, h, transform=self.ax.transAxes, **style))
        self.ax.text(0.12, self.y - h / 2, text, fontsize=size, va="center", color="#1f2937")
        self.y -= self.step(size) * (1.15 if self.compact else 1.85)

    def line_swatch(self, text: str, fs: float | None = None, **style) -> None:
        size = fs if fs is not None else (6.1 if self.compact else 6.5)
        h = self.step(size) * (1.0 if self.compact else 1.25)
        self.ax.plot([0, 0.09], [self.y - h / 2] * 2, **style)
        self.ax.text(0.12, self.y - h / 2, text, fontsize=size, va="center", color="#1f2937")
        self.y -= h * (1.05 if self.compact else 1.5)


__all__ = [
    "ADDED_EC",
    "BASE_ROOM",
    "DEMOLISH_EC",
    "DEMOLISH_FC",
    "MODIFIED_EC",
    "OPENING_FC",
    "SEVERITY_COLOURS",
    "WALL_STYLE",
    "ZONE_COLOURS",
    "Panel",
    "draw_fixtures",
    "draw_openings",
    "draw_rooms",
    "draw_swing",
    "draw_walls",
    "plan_bounds",
    "poly_patch",
    "setup_axes",
    "wall_state",
]
