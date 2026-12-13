"""2D lighting & electrical sheet (PNG): the variant's walls, doors and furniture greyed out, ceiling construction
zones, light fittings coloured by switching group, switches wired to the fittings they control, sockets, and a side
panel with the groups, circuits, light per room and findings.

    render_lighting(av, lp, rep)   # -> derived/<variant>/lighting/lighting.png

Symbols are simplified NEN 5152-style installation symbols (legend on the sheet).
"""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Wedge
from matplotlib.patches import Polygon as MplPolygon
from shapely.geometry import Point
from shapely.ops import unary_union

from tirol.design.apply import AppliedVariant
from tirol.design.render_plan import (
    SEVERITY_COLOURS,
    _draw_openings,
    _draw_rooms,
    _draw_walls,
    _Panel,
    _setup_axes,
    plan_bounds,
)
from tirol.lighting.checks import LightingReport, house_slab
from tirol.lighting.model import LightingPlan, PlacedFixture
from tirol.paths import outputs

DPI = 160
PALETTE = ["#e11d48", "#2563eb", "#16a34a", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#65a30d", "#ea580c",
           "#4f46e5", "#0d9488", "#b91c1c", "#9333ea", "#ca8a04", "#0284c7", "#15803d", "#c2410c", "#be185d"]  # fmt: skip
ZONE_STYLE = {  # ceiling construction -> (face, hatch, label)
    "concrete": ("#e5e7eb", "..", "concrete slab (surface fittings only)"),
    "rooflight": ("#bae6fd", "//", "lichtstraat (no ceiling)"),
    "unknown": ("#fef3c7", "xx", "ceiling unknown (old shed)"),
}
R = 110  # symbol radius, mm


def group_colours(lp: LightingPlan) -> dict[str, str]:
    return {g.id: PALETTE[i % len(PALETTE)] for i, g in enumerate(lp.groups)}


def _draw_ceiling_zones(ax, av: AppliedVariant) -> None:
    def patch(poly, key):
        fc, hatch, _ = ZONE_STYLE[key]
        ax.add_patch(MplPolygon(list(poly.exterior.coords), closed=True, fc=fc, ec="#9ca3af", hatch=hatch,
                                lw=0.4, alpha=0.35, zorder=4))  # fmt: skip

    patch(house_slab(av.base), "concrete")
    for rf in av.plan.roof_features:
        if rf.get("kind") == "rooflight_strip":
            from shapely.geometry import Polygon

            patch(Polygon(rf["polygon"]), "rooflight")
    shed = next((r for r in av.base.rooms if r["id"] == "R_kast"), None)
    if shed:
        from tirol.plan import room_polygon

        patch(room_polygon(shed), "unknown")


def _draw_items_faint(ax, av: AppliedVariant) -> None:
    for it in av.items:
        if it.lib.key.startswith("person_") or it.lib.key.startswith("rug"):
            continue
        ax.add_patch(MplPolygon(list(it.footprint.exterior.coords), closed=True, fc="#f9fafb", ec="#c4c8ce",
                                lw=0.5, zorder=3))  # fmt: skip


def _fixture_symbol(ax, f: PlacedFixture, col: str) -> None:
    mount = f.type.mount
    if f.type.linear:
        xs, ys = zip(*(f.spec.path or f.points), strict=False)
        if mount == "track":
            ax.plot(xs, ys, color=col, lw=3.2, solid_capstyle="butt", zorder=8)
            for x, y in f.points:
                ax.add_patch(Circle((x, y), R * 0.6, fc=col, ec="white", lw=0.8, zorder=9))
        else:
            ax.plot(xs, ys, color=col, lw=2.6, ls=(0, (4, 1.5)), zorder=8)
        return
    (x, y) = f.points[0]
    if mount == "recessed":
        ax.add_patch(Circle((x, y), R, fc="white", ec=col, lw=1.6, zorder=8))
        ax.add_patch(Circle((x, y), R * 0.35, fc=col, ec="none", zorder=9))
    elif mount == "surface" and f.spec.type == "surface_spot":
        ax.add_patch(Circle((x, y), R, fc=col, ec="white", lw=0.8, zorder=8))
    elif mount in ("surface", "pendant"):  # lamp point: circle with a cross
        r = R * (1.5 if mount == "pendant" else 1.25)
        ax.add_patch(Circle((x, y), r, fc="white", ec=col, lw=1.8 if mount == "pendant" else 1.3, zorder=8))
        d = r * 0.7
        ax.plot([x - d, x + d], [y - d, y + d], color=col, lw=1.2, zorder=9)
        ax.plot([x - d, x + d], [y + d, y - d], color=col, lw=1.2, zorder=9)
        if mount == "pendant":
            ax.add_patch(Circle((x, y), r * 1.35, fc="none", ec=col, lw=0.7, ls="--", zorder=8))
    elif mount == "wall":
        ax.add_patch(Wedge((x, y), R * 1.2, 0, 360, width=R * 0.45, fc=col, ec="white", lw=0.5, zorder=8))
        if f.spec.outdoor:
            ax.add_patch(Circle((x, y), R * 1.7, fc="none", ec=col, lw=0.8, zorder=8))
    else:  # plug-in lamp
        ax.add_patch(MplPolygon([(x, y + R * 1.3), (x - R * 1.1, y - R * 0.8), (x + R * 1.1, y - R * 0.8)],
                                closed=True, fc="white", ec=col, lw=1.3, zorder=8))  # fmt: skip


def _mst_edges(pts: list[tuple[float, float]]) -> list[tuple[int, int]]:
    """Minimum spanning tree (Prim) over the points: the wiring chain between fittings of one group."""
    if len(pts) < 2:
        return []
    inside, edges = {0}, []
    while len(inside) < len(pts):
        i, j = min(((i, j) for i in inside for j in range(len(pts)) if j not in inside),
                   key=lambda e: math.dist(pts[e[0]], pts[e[1]]))  # fmt: skip
        edges.append((i, j))
        inside.add(j)
    return edges


def _draw_wiring(ax, lp: LightingPlan, fixtures: list[PlacedFixture], cols: dict[str, str]) -> None:
    by_group: dict[str, list[PlacedFixture]] = {}
    for f in fixtures:
        by_group.setdefault(f.spec.group, []).append(f)
    for gid, fs in by_group.items():
        pts = [f.anchor for f in fs]
        for i, j in _mst_edges(pts):
            ax.plot(*zip(pts[i], pts[j], strict=False), color=cols[gid], lw=0.7, ls=":", zorder=6)
    for s in lp.switches:
        for gid in s.controls:
            fs = by_group.get(gid, [])
            if not fs:
                continue
            tgt = min((f.anchor for f in fs), key=lambda p: math.dist(p, (s.x, s.y)))
            ax.annotate("", xy=tgt, xytext=(s.x, s.y),
                        arrowprops={"arrowstyle": "-", "color": cols[gid], "lw": 0.9, "ls": "--",
                                    "connectionstyle": "arc3,rad=0.18", "shrinkA": 3, "shrinkB": 4}, zorder=6)  # fmt: skip
    for k in lp.sockets:
        if k.switched_by and by_group.get(k.switched_by):
            tgt = min((f.anchor for f in by_group[k.switched_by]), key=lambda p: math.dist(p, (k.x, k.y)))
            ax.plot([k.x, tgt[0]], [k.y, tgt[1]], color=cols[k.switched_by], lw=0.7, ls=":", zorder=6)


def _draw_switches(ax, lp: LightingPlan, cols: dict[str, str], codes: dict[str, str]) -> None:
    for s in lp.switches:
        ax.add_patch(Circle((s.x, s.y), R * 0.8, fc="#111827", ec="white", lw=0.8, zorder=12))
        if s.kind == "dimmer":
            ax.add_patch(Circle((s.x, s.y), R * 1.25, fc="none", ec="#111827", lw=0.8, zorder=12))
        ax.plot([s.x, s.x + R * 1.6], [s.y, s.y + R * 1.6], color="#111827", lw=1.1, zorder=12)
        txt = " ".join(codes[g] for g in s.controls)
        ax.text(s.x + R * 1.9, s.y + R * 1.2, txt, fontsize=5.2, color="#111827", zorder=13,
                bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": "#d1d5db", "lw": 0.4, "alpha": 0.9})  # fmt: skip


def _draw_sockets(ax, lp: LightingPlan) -> None:
    circuits = {c.id: c for c in lp.circuits}
    for k in lp.sockets:
        if k.kind == "data":
            ax.add_patch(MplPolygon([(k.x - R, k.y - R * 0.8), (k.x + R, k.y - R * 0.8), (k.x, k.y + R)], closed=True,
                                    fc="#0ea5e9", ec="white", lw=0.5, zorder=11))  # fmt: skip
            continue
        ded = bool(k.circuit and k.circuit in circuits and circuits[k.circuit].kind == "dedicated")
        fc = "#b91c1c" if ded else ("#16a34a" if k.kind == "outdoor" else "#374151")
        ax.add_patch(Wedge((k.x, k.y), R * 1.05, 0, 180, fc=fc, ec="white", lw=0.5, zorder=11))
        ax.plot([k.x - R * 1.05, k.x + R * 1.05], [k.y, k.y], color=fc, lw=1.0, zorder=11)
        lab = k.appliance or (str(k.gangs) if k.gangs > 1 else "")
        if k.kind == "worktop":
            lab = f"W{k.gangs}"
        if k.switched_by:
            lab += " (sw)"
        if lab:
            ax.text(k.x, k.y - R * 1.3, lab, fontsize=4.6, color=fc, ha="center", va="top", zorder=11)


def render_lighting(av: AppliedVariant, lp: LightingPlan, rep: LightingReport, out: Path | None = None) -> Path:
    out = Path(out) if out else outputs(av.name).lighting_png
    out.parent.mkdir(parents=True, exist_ok=True)
    cols = group_colours(lp)
    codes = {g.id: f"L{i + 1}" for i, g in enumerate(lp.groups)}

    fig = plt.figure(figsize=(19, 17))
    gs = fig.add_gridspec(1, 2, width_ratios=[3.0, 1.15], wspace=0.03, left=0.04, right=0.985, top=0.93, bottom=0.04)
    ax = fig.add_subplot(gs[0])
    _setup_axes(ax, plan_bounds(av))
    marks = [Point(q).buffer(250) for f in rep.fixtures for q in f.points]
    marks += [Point(o.x, o.y).buffer(250) for o in [*lp.switches, *lp.sockets]]
    _draw_rooms(ax, av.plan, 6.5, unary_union(marks) if marks else None)
    _draw_ceiling_zones(ax, av)
    _draw_items_faint(ax, av)
    _draw_walls(ax, av.plan, set())
    _draw_openings(ax, av.plan, set(), set())
    _draw_wiring(ax, lp, rep.fixtures, cols)
    for f in rep.fixtures:
        _fixture_symbol(ax, f, cols[f.spec.group])
    _draw_sockets(ax, lp)
    _draw_switches(ax, lp, cols, codes)
    numbered = [f for f in rep.findings if f.severity != "info"]
    for i, f in enumerate(numbered, 1):
        if f.where is None:
            continue
        x, y = f.where
        ax.add_patch(Circle((x + 260, y + 260), 140, fc=SEVERITY_COLOURS[f.severity], ec="white", lw=1, zorder=20))
        ax.text(x + 260, y + 260, str(i), fontsize=6.5, color="white", ha="center", va="center", fontweight="bold",
                zorder=21)  # fmt: skip

    _panel(fig.add_subplot(gs[1]), lp, rep, cols, codes, numbered)
    fig.suptitle(f"Lighting & electrical plan: {av.name}", fontsize=15, fontweight="bold", y=0.985)
    fig.text(0.5, 0.955, f"{lp.title}  [{lp.status}]  ·  {av.variant.title}", ha="center", fontsize=9.5,
             color="#1d4ed8", fontweight="bold")  # fmt: skip
    fig.savefig(out, dpi=DPI)
    plt.close(fig)
    return out


class _Compact(_Panel):
    """_Panel with line steps derived from the font size and the real axes height (fits long lists)."""

    def __init__(self, ax):
        super().__init__(ax)
        fig = ax.figure
        self.h_in = ax.get_position().height * fig.get_figheight()

    def _step(self, fs: float) -> float:
        return fs * 1.32 / 72 / self.h_in

    def heading(self, text: str) -> None:
        self.y -= self._step(4)
        self.ax.text(0, self.y, text, fontsize=8.5, fontweight="bold", va="top", color="#111827")
        self.y -= self._step(8.5) + self._step(2)

    def line(self, text: str, fs: float = 6.5, colour: str = "#1f2937", indent: float = 0.0, **kw) -> None:
        self.ax.text(indent, self.y, text, fontsize=fs, va="top", color=colour, **kw)
        self.y -= self._step(fs) * (text.count("\n") + 1)

    def swatch(self, text: str, **style) -> None:
        from matplotlib.patches import Rectangle

        h = self._step(6.3) * 0.8
        self.ax.add_patch(Rectangle((0, self.y - h), 0.09, h, **style))
        self.ax.text(0.12, self.y - h / 2, text, fontsize=6.3, va="center", color="#1f2937")
        self.y -= self._step(6.3) * 1.15

    def line_swatch(self, text: str, **style) -> None:
        h = self._step(6.1)
        self.ax.plot([0, 0.09], [self.y - h / 2] * 2, **style)
        self.ax.text(0.12, self.y - h / 2, text, fontsize=6.1, va="center", color="#1f2937")
        self.y -= h * 1.05


def _panel(ax, lp, rep: LightingReport, cols, codes, numbered) -> None:
    p = _Compact(ax)
    p.line(f"Checks: {rep.count('error')} errors · {rep.count('warning')} warnings · {rep.count('info')} info",
           fs=7.5, fontweight="bold")  # fmt: skip
    p.heading("Symbols")
    m = {"ls": "", "color": "#374151"}
    legend = [
        ({**m, "marker": "o", "mfc": "white", "ms": 6}, "recessed downlight (extension only)"),
        ({**m, "marker": "o", "ms": 6}, "surface spot"),
        ({**m, "marker": "$\\otimes$", "ms": 8}, "ceiling light; dashed ring = pendant"),
        ({"color": "#374151", "lw": 3}, "track with spots"),
        ({"color": "#374151", "lw": 2.4, "ls": (0, (4, 1.5))}, "LED profile / strip"),
        ({**m, "marker": "o", "mfc": "none", "mew": 2.5, "ms": 6}, "wall light (outer ring = outdoor)"),
        ({**m, "marker": "^", "mfc": "white", "ms": 6}, "plug-in lamp"),
        ({**m, "marker": "o", "color": "#111827", "ms": 5}, "switch (ring = dimmer); Ln = groups it switches"),
        ({**m, "marker": "$\\frown$", "ms": 8}, "socket box: digit = outlets, W = worktop, (sw) = switched"),
        ({**m, "marker": "$\\frown$", "color": "#b91c1c", "ms": 8}, "dedicated appliance socket"),
        ({**m, "marker": "$\\frown$", "color": "#16a34a", "ms": 8}, "outdoor socket"),
        ({**m, "marker": "^", "color": "#0ea5e9", "ms": 5}, "data (UTP)"),
        ({"color": "#6b7280", "lw": 0.9, "ls": "--"}, "switch → fitting; dotted = fittings on one group"),
    ]
    for style, text in legend:
        y = p.y - p._step(6.3) / 2
        xs = [0.05] if style.get("ls") == "" else [0.01, 0.09]
        ax.plot(xs, [y] * len(xs), **style)
        ax.text(0.12, y, text, fontsize=6.3, va="center")
        p.y -= p._step(6.3) * 1.25
    for _key, (fc, hatch, label) in [("concrete", ZONE_STYLE["concrete"]), ("rooflight", ZONE_STYLE["rooflight"]),
                                     ("unknown", ZONE_STYLE["unknown"])]:  # fmt: skip
        p.swatch(label, fc=fc, hatch=hatch, ec="#9ca3af")
    p.heading("Switching groups (lm)")
    for g in lp.groups:
        fs = [f for f in rep.fixtures if f.spec.group == g.id]
        lm = sum(f.lumens for f in fs)
        tag = " dim" if g.dimmable else ""
        tag += " (on fitting)" if g.control == "local" else ""
        p.line_swatch(f"{codes[g.id]}  {g.name} · {lm:.0f}{tag}", color=cols[g.id], lw=3)
    p.heading("Circuits (groepen)")
    for c in lp.circuits:
        n = rep.circuit_points.get(c.id, 0)
        p.line(f"{c.id:<4} {c.name} · {n} pt{' · ' + str(c.phases) + '-ph' if c.phases > 1 else ''}", fs=5.9)
    p.heading("Light per room (lm/m², target)")
    for r in rep.rooms:
        if r.target is None:
            continue
        flag = " ▲ low" if r.lumens and r.lm_per_m2 < 0.85 * r.target else ""
        p.line(f"{r.name.split(' (')[0][:30]:<30} {r.lm_per_m2:4.0f} / {r.target:.0f}{flag}", fs=6.0,
               family="monospace")  # fmt: skip
    p.heading(f"Findings ({len(numbered)} numbered; info in report.md)")
    import textwrap

    for i, f in enumerate(numbered, 1):
        for j, ln in enumerate(textwrap.wrap(f"{i}. {f.message}", 78)):
            p.line(
                ln, fs=5.9, colour=SEVERITY_COLOURS[f.severity] if j == 0 else "#374151", indent=0.0 if j == 0 else 0.03
            )
