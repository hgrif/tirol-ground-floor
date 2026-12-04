"""2D top-view render of plan.json with room areas and key dimensions."""

from __future__ import annotations

import math

import matplotlib

matplotlib.use("Agg")
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MplPolygon

from tirol.export import opening_boxes
from tirol.paths import outputs
from tirol.plan import Plan, room_polygon, wall_solid

CONF_COLOURS = {
    "original_drawing": "#4b5563",
    "extension_drawing": "#7c3aed",
    "estimate": "#b45309",
    "funda_indicative": "#9a8478",
    "measured_on_site": "#065f46",
}


def _dim(ax, a, b, offset, text, horizontal=True):
    (x1, y1), (x2, y2) = a, b
    if horizontal:
        y = y1 + offset
        ax.annotate("", (x1, y), (x2, y), arrowprops={"arrowstyle": "<->", "lw": 0.7, "color": "#1f2937"})
        ax.text((x1 + x2) / 2, y + 80, text, ha="center", va="bottom", fontsize=7)
    else:
        x = x1 + offset
        ax.annotate("", (x, y1), (x, y2), arrowprops={"arrowstyle": "<->", "lw": 0.7, "color": "#1f2937"})
        ax.text(x + 80, (y1 + y2) / 2, text, ha="left", va="center", fontsize=7, rotation=90)


def render(plan: Plan, out=None, title="Tirol 104 — ground floor (current situation, v0.2)") -> None:
    fig, ax = plt.subplots(figsize=(11, 15))
    for r in plan.rooms:
        p = room_polygon(r)
        ax.add_patch(MplPolygon(r["polygon"], closed=True, fc="#f3ede4", ec="none"))
        c = p.representative_point()
        ax.text(c.x, c.y, f"{r['name_en']}\n{p.area / 1e6:.1f} m²", ha="center", va="center", fontsize=8)
    for f in plan.fixtures:
        if f.get("z0", 0) >= 1500:  # overhead ceiling koof / bulkhead: dashed outline only
            ax.add_patch(MplPolygon(f["polygon"], closed=True, fc="none", ec="#6b7280", lw=0.7, ls="--"))
        else:
            ax.add_patch(MplPolygon(f["polygon"], closed=True, fc="#e5e7eb", ec="#6b7280", lw=0.5, hatch="///"))
    for w in plan.walls:
        s = wall_solid(w)
        ax.add_patch(
            MplPolygon(list(s.exterior.coords), closed=True, fc=CONF_COLOURS.get(w["confidence"], "#888"), ec="none")
        )
    for b in opening_boxes(plan):
        ca, sa = math.cos(b["angle_rad"]), math.sin(b["angle_rad"])
        hl, hd = b["length"] / 2, b["depth"] / 2
        cx, cy = b["center"]
        pts = [(cx + ca * u - sa * v, cy + sa * u + ca * v) for u, v in [(-hl, -hd), (hl, -hd), (hl, hd), (-hl, hd)]]
        colour = {"window": "#93c5fd", "door": "#fde68a", "door_pair": "#fde68a"}.get(b["kind"], "#ffffff")
        ax.add_patch(MplPolygon(pts, closed=True, fc=colour, ec="#1e3a8a" if b["kind"] == "window" else "none", lw=0.4))
        if b.get("swing"):
            from tirol.design.render_plan import _draw_swing

            _draw_swing(ax, b, plan.wall(next(o["wall"] for o in plan.openings if o["id"] == b["id"])), b["swing"],
                        "#92400e")  # fmt: skip
    if plan.items:  # existing fittings (toilet, hand basin)
        from tirol.design.apply import base_items

        for it in base_items(plan):
            ax.add_patch(MplPolygon(list(it.footprint.exterior.coords), closed=True, fc="white", ec="#374151", lw=0.6))

    for f in plan.roof_features:
        if "polygon" in f:
            ax.add_patch(MplPolygon(f["polygon"], closed=True, fc="#bae6fd", ec="#0369a1", lw=0.8, ls="--", alpha=0.5))
            c = room_polygon(f).representative_point()
            ax.text(c.x, c.y, f.get("name_nl", f["id"]), ha="center", va="center", fontsize=6, color="#0369a1")
    for n in plan.raw.get("neighbours", []):
        if "polygon" in n:
            ax.add_patch(MplPolygon(n["polygon"], closed=True, fc="none", ec="#9ca3af", lw=0.8, ls=":"))
            c = room_polygon(n).representative_point()
            ax.text(
                c.x,
                c.y,
                f"{n['owner']}\n{n['kind'].replace('_', ' ')}",
                ha="center",
                va="center",
                fontsize=6,
                color="#6b7280",
            )
    for d in plan.drainage:
        ax.plot(*d["point"], "o", ms=4, color="#0369a1")
        ax.text(d["point"][0] + 120, d["point"][1], "hwa", fontsize=6, color="#0369a1", va="center")

    _dim(ax, (0, 0), (5200, 0), -900, "5200 (1985: 301.5 + 7 + 211.5)")
    _dim(ax, (5200, 0), (5200, 8400), 900, "8400 (1985: 326.5 + 7 + 506.5)", horizontal=False)
    _dim(ax, (5180, 8650), (5180, 10820), 900, "≈2170 (Funda)", horizontal=False)
    _dim(ax, (650, 10820), (5180, 10820), 1300, "≈4530 (Funda 4.49)")
    _dim(ax, (-1993, 2491), (-371, 2491), -700, "≈1620 (Funda 1.61)")

    handles = [plt.Rectangle((0, 0), 1, 1, fc=c) for c in CONF_COLOURS.values()]
    ax.legend(handles, [f"wall: {k}" for k in CONF_COLOURS], loc="upper right", fontsize=7)
    ax.set_aspect("equal")
    ax.autoscale_view()
    ax.margins(0.08)
    ax.grid(True, lw=0.2, color="#d1d5db")
    ax.set_title(title, fontsize=11)
    ax.set_xlabel("x [mm] → party wall / neighbour")
    ax.set_ylabel("y [mm] → rear garden")
    out = Path(out) if out else outputs().plan_png
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=160, bbox_inches="tight")
    plt.close(fig)
