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
from matplotlib.patches import Circle, Ellipse
from matplotlib.patches import Polygon as MplPolygon
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from tirol.design.apply import DRAIN_ROLES, AppliedVariant, PlacedItem, soil_stack_point
from tirol.design.checks import Finding, Report
from tirol.design.checks_common import opening_corners
from tirol.design.kitchen import expand as expand_kitchen
from tirol.design.library import is_person
from tirol.export import opening_boxes
from tirol.paths import outputs
from tirol.plan import Plan, wall_solid
from tirol.render_common import (
    ADDED_EC,
    BASE_ROOM,
    DEMOLISH_EC,
    DEMOLISH_FC,
    MODIFIED_EC,
    OPENING_FC,
    SEVERITY_COLOURS,
    WALL_STYLE,
    ZONE_COLOURS,
    Panel,
    draw_fixtures,
    draw_openings,
    draw_rooms,
    draw_walls,
    plan_bounds,
    poly_patch,
    setup_axes,
    wall_state,
)

DPI = 160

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

TRIANGLE_C = "#b45309"
STACK_C = "#7c2d12"


# --------------------------------------------------------------------------------------------- helpers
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


# --------------------------------------------------------------------------------------------- drawing
def _draw_removed_walls(ax, walls: list[dict], fs: float) -> None:
    for w in walls:
        s = wall_solid(w)
        ax.add_patch(poly_patch(s, fc=DEMOLISH_FC, ec=DEMOLISH_EC, lw=1.2, ls="--", hatch="////", zorder=5))
        c = s.representative_point()
        lb = wall_state(w)
        tag = "demolish" + {"load_bearing": " (load-bearing!)", "uncertain": " (structure?)"}.get(lb, "")
        (x1, y1), (x2, y2) = w["path"][0], w["path"][-1]
        ang = _upright(math.degrees(math.atan2(y2 - y1, x2 - x1)))
        ax.text(c.x, c.y, tag, fontsize=fs, color=DEMOLISH_EC, ha="center", va="center", rotation=ang, zorder=11,
                fontweight="bold", bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": "none", "alpha": 0.8})  # fmt: skip


def _draw_removed_openings(ax, av: AppliedVariant) -> None:
    gone_walls = {w["id"] for w in av.removed_walls}
    ids = {o["id"] for o in av.removed_openings if o["wall"] not in gone_walls}
    for b in opening_boxes(av.base):
        if b["id"] in ids:
            ax.add_patch(
                MplPolygon(
                    opening_corners(b), closed=True, fc="#ffffff", ec=DEMOLISH_EC, lw=1.2, ls="--", hatch="xx", zorder=6
                )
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
        ax.add_patch(poly_patch(it.footprint, fc="none", ec="#6b7280", lw=0.3, zorder=9))
    items = [it for it in items if not is_person(it.lib.key) and it.lib.key != "styling"]
    for it in items:
        col = CATEGORY_COLOURS.get(it.lib.category, "#9ca3af")
        for zone in it.clearances.values():
            ax.add_patch(poly_patch(zone, fc=col, alpha=0.10, ec="none", zorder=3))
            ax.add_patch(poly_patch(zone, fc="none", ec=col, alpha=0.55, lw=0.5, ls=(0, (3, 3)), hatch="...",
                                    zorder=3))  # fmt: skip
    for it in items:
        col = CATEGORY_COLOURS.get(it.lib.category, "#9ca3af")
        overhead = it.z0 >= 1000
        if overhead:
            ax.add_patch(poly_patch(it.footprint, fc="none", ec=col, lw=1.0, ls="--", zorder=8))
        else:
            ax.add_patch(poly_patch(it.footprint, fc=col, alpha=0.45 if it.lib.soft else 0.75, ec="#1f2937",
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


def _draw_base(ax, plan: Plan, bounds) -> None:
    """Current situation: same style, no variant changes."""
    setup_axes(ax, bounds)
    draw_rooms(ax, plan, 7)
    draw_fixtures(ax, plan)
    draw_walls(ax, plan)
    draw_openings(ax, plan)


def _draw_variant(ax, av: AppliedVariant, bounds, findings: list[Finding] | None) -> dict:
    setup_axes(ax, bounds)
    mmpt = _mm_per_pt(ax)
    avoid = [it.footprint.buffer(80) for it in av.items if it.z0 < 1000]
    avoid += [Polygon(f["polygon"]) for f in av.plan.fixtures if f.get("z0", 0) < 1500]
    with contextlib.suppress(KeyError):
        avoid.append(Point(soil_stack_point(av.base)).buffer(350))
    avoid = unary_union(avoid) if avoid else None
    draw_rooms(ax, av.plan, 7, avoid)
    draw_fixtures(ax, av.plan)
    _draw_items(ax, av.items, mmpt)
    added_w = {w["id"] for w in av.added_walls}
    draw_walls(ax, av.plan, added_w)
    _draw_removed_walls(ax, av.removed_walls, 6)
    draw_openings(ax, av.plan, {o["id"] for o in av.added_openings}, {m["after"]["id"] for m in av.modified_openings})
    _draw_removed_openings(ax, av)
    legs = _draw_triangle(ax, av.items)
    runs = _draw_stack(ax, av)
    if findings:
        _draw_findings(ax, findings)
    return {"triangle": legs, "stack_runs": runs}


# --------------------------------------------------------------------------------------------- side panel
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


def _banner_colour(report: Report | None) -> str:
    if report is not None and report.count("error") > 0:
        return "#fee2e2"
    if report is not None and report.count("warning") > 0:
        return "#fef3c7"
    return "#dcfce7"


def _draw_panel(ax, av: AppliedVariant, report: Report | None, info: dict) -> None:
    p = Panel(ax)
    summary = _summary(report, info)
    if summary:
        col = _banner_colour(report)
        ax.text(0, p.y, "\n".join(summary), fontsize=7, va="top", linespacing=1.4,
                bbox={"boxstyle": "round,pad=0.5", "fc": col, "ec": "#9ca3af", "lw": 0.6})  # fmt: skip
        p.y -= len(summary) * p.step(7.0, mult=2.1) + p.step(14.0)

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
