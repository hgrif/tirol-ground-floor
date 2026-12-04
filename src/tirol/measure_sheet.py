"""Printable A4 measurement sheets (PDF + PNG per page), generated from plan.json and the measurement registry.

``uv run tirol measure-docs`` → ``docs/measurement_sheets/``. Page 1 = overview + instructions, then one page per
zone (continued on extra pages when the table is long): the plan zoomed to the zone with numbered arrows
(red = priority A, blue = B, dashed = diagonal/check, dot = height/thickness/count at that spot) and a table with the
model value and an empty box to write the reading in.
"""

from __future__ import annotations

import math
import textwrap
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Polygon as MplPolygon
from matplotlib.patches import Rectangle

from tirol.export import opening_boxes
from tirol.measurements import ZONE_VIEW, ZONES, expected_all, readings_in_order
from tirol.plan import ROOT, Plan, room_polygon, wall_solid

OUT_DIR = ROOT / "docs/measurement_sheets"
A4 = (8.27, 11.69)
COL = {"A": "#b91c1c", "B": "#1d4ed8"}
TOP_FIRST, TOP_CONT, BOTTOM = 0.475, 0.93, 0.045

INSTRUCTIONS = [
    "Tools: 5 m + 8/10 m steel tape, pencil, spirit level or straight edge (≥1 m), 2 people, phone for photos.",
    "Read every value in mm. Measure at ~1 m height unless stated; keep the tape level and square to the wall (swing it",
    "slightly and take the SHORTEST reading). Faces = finished plaster/tile faces; ignore skirting boards and frames.",
    "Openings = wall (masonry) opening between the reveals. 'Cumulative' = hook the tape once, read every mark.",
    "Diagonals (dashed) are checks: they show non-square rooms and catch misreads. Write the value even if it 'looks wrong'.",
    "Enter readings in model/measurements.csv (value_mm + date), then: uv run tirol apply-measurements --dry-run.",
]


def draw_plan(ax, raw: dict, label_rooms: bool = True) -> None:
    plan = Plan(raw)
    for r in plan.rooms:
        ax.add_patch(MplPolygon(r["polygon"], closed=True, fc="#f6f3ee", ec="none", zorder=0))
        if label_rooms:
            c = room_polygon(r).representative_point()
            ax.text(
                c.x, c.y, r["name_en"], ha="center", va="center", fontsize=6, color="#9ca3af", zorder=1, clip_on=True
            )
    for f in plan.fixtures:
        if f.get("z0", 0) >= 1500:
            ax.add_patch(MplPolygon(f["polygon"], closed=True, fc="none", ec="#9ca3af", lw=0.6, ls="--", zorder=1))
        else:
            ax.add_patch(MplPolygon(f["polygon"], closed=True, fc="none", ec="#9ca3af", lw=0.4, hatch="///", zorder=1))
    for w in plan.walls:
        s = wall_solid(w)
        ax.add_patch(MplPolygon(list(s.exterior.coords), closed=True, fc="#6b7280", ec="none", zorder=2))
    for b in opening_boxes(plan):
        ca, sa = math.cos(b["angle_rad"]), math.sin(b["angle_rad"])
        hl, hd = b["length"] / 2, b["depth"] / 2
        cx, cy = b["center"]
        pts = [(cx + ca * u - sa * v, cy + sa * u + ca * v) for u, v in [(-hl, -hd), (hl, -hd), (hl, hd), (-hl, hd)]]
        colour = "#dbeafe" if b["kind"] == "window" else "#fef3c7"
        ax.add_patch(MplPolygon(pts, closed=True, fc=colour, ec="#6b7280", lw=0.3, zorder=3))


def _label(ax, x, y, text, colour, fs=6.5):
    ax.text(
        x,
        y,
        text,
        ha="center",
        va="center",
        fontsize=fs,
        color=colour,
        weight="bold",
        zorder=6,
        bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": colour, "lw": 0.5},
    )


def draw_markers(ax, raw: dict, items) -> None:
    dots = defaultdict(list)
    for rd, spec in items:
        colour = COL[spec.priority]
        for prim in rd.marker(raw):
            if prim[0] in ("dim", "diag"):
                (x1, y1), (x2, y2) = prim[1], prim[2]
                style = "--" if prim[0] == "diag" else "-"
                ax.annotate(
                    "",
                    (x2, y2),
                    (x1, y1),
                    zorder=5,
                    arrowprops={
                        "arrowstyle": "<->",
                        "lw": 0.8,
                        "color": colour,
                        "ls": style,
                        "shrinkA": 0,
                        "shrinkB": 0,
                    },
                )
                f = prim[3] if len(prim) > 3 else (0.5 if prim[0] == "dim" else 0.62)
                _label(ax, x1 + (x2 - x1) * f, y1 + (y2 - y1) * f, rd.id, colour)
            else:
                (x, y) = prim[1]
                dots[(round(x, -1), round(y, -1))].append((rd.id, colour))
    for (x, y), lst in dots.items():
        ax.plot([x], [y], "o", ms=3, color=lst[0][1], zorder=5)
        ids = [i for i, _ in lst]
        text = f"{ids[0]}–{ids[-1]}" if len(ids) > 2 else " ".join(ids)
        _label(ax, x, y + 170, text, lst[0][1])


def _fmt(v, unit):
    if v is None:
        return "—"
    return f"{v:.0f}" if unit == "mm" else f"{v:.0f} {unit}"


def _table(fig, rows, top, exp, conf):
    """Rows of: ID | P | what (wrapped) | model | measured box | note box."""
    x_id, x_p, x_what, x_mod, x_box, x_note = 0.05, 0.105, 0.13, 0.66, 0.73, 0.85
    y = top
    fig.text(x_id, y, "ID", fontsize=7, weight="bold")
    fig.text(x_p, y, "P", fontsize=7, weight="bold")
    fig.text(x_what, y, "What (from → to)", fontsize=7, weight="bold")
    fig.text(x_mod, y, "model", fontsize=7, weight="bold")
    fig.text(x_box, y, "measured", fontsize=7, weight="bold")
    fig.text(x_note, y, "note / ✓", fontsize=7, weight="bold")
    y -= 0.012
    for rd, spec in rows:
        lines = _lines(rd)
        h = _row_h(rd)
        fig.text(x_id, y - 0.009, rd.id, fontsize=7, weight="bold", color=COL[spec.priority])
        fig.text(x_p, y - 0.009, spec.priority, fontsize=7, color=COL[spec.priority])
        for k, ln in enumerate(lines):
            fig.text(x_what, y - 0.009 - 0.0105 * k, ln, fontsize=6.2)
        fig.text(x_mod, y - 0.009, _fmt(exp[rd.id], rd.unit), fontsize=7)
        fig.text(x_mod, y - 0.009 - 0.0105, conf.get(spec.model_element(), ""), fontsize=4.5, color="#6b7280")
        for x0, w in ((x_box, 0.11), (x_note, 0.11)):
            fig.add_artist(
                Rectangle(
                    (x0, y - h + 0.002), w, h - 0.004, transform=fig.transFigure, fill=False, lw=0.6, ec="#374151"
                )
            )
        fig.add_artist(plt.Line2D([0.05, 0.96], [y - h, y - h], transform=fig.transFigure, lw=0.2, color="#d1d5db"))
        y -= h
    return y


def _lines(rd):
    return textwrap.wrap(rd.what + ("" if rd.unit == "mm" else f" [{rd.unit}]"), 92)


def _row_h(rd):
    return 0.0105 * max(len(_lines(rd)), 2) + 0.004


def _paginate(items):
    chunks, cur, avail = [], [], TOP_FIRST - 0.012 - BOTTOM
    for it in items:
        h = _row_h(it[0])
        if cur and h > avail:
            chunks.append(cur)
            cur, avail = [], TOP_CONT - 0.012 - BOTTOM
        cur.append(it)
        avail -= h
    return chunks + [cur]


def _conf_map(raw):
    out = {}
    for lst in ("walls", "rooms", "openings", "fixtures"):
        for el in raw.get(lst, []):
            out[el["id"]] = el.get("confidence", "")
    return out


def build_pages(raw: dict):
    exp = expected_all(raw)
    conf = _conf_map(raw)
    by_zone = defaultdict(list)
    for rd, spec in readings_in_order():
        by_zone[rd.zone].append((rd, spec))
    pages = []

    # overview
    fig = plt.figure(figsize=A4)
    fig.text(0.05, 0.965, "Tirol 104 — ground-floor site measurement: overview", fontsize=13, weight="bold")
    fig.text(
        0.05,
        0.945,
        "Walk the zones in order Z1 → Z6. Red = priority A (defines the geometry), blue = B (details).",
        fontsize=8,
    )
    ax = fig.add_axes([0.05, 0.25, 0.9, 0.68])
    draw_plan(ax, raw)
    for z, (x0, x1, y0, y1) in ZONE_VIEW.items():
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec="#059669", lw=1, ls="--", zorder=7))
        ax.text(x0 + 100, y1 - 150, z, fontsize=10, weight="bold", color="#059669", va="top", zorder=7)
    ax.set_aspect("equal")
    ax.set_xlim(-5000, 7000)
    ax.set_ylim(-1200, 15200)
    ax.axis("off")
    y = 0.225
    for z, title in ZONES.items():
        na = sum(1 for _, s in by_zone[z] if s.priority == "A")
        fig.text(0.07, y, f"{z}  {title}  —  {len(by_zone[z])} readings ({na} A)", fontsize=8)
        y -= 0.014
    y -= 0.008
    for line in INSTRUCTIONS:
        fig.text(0.05, y, line, fontsize=7.2)
        y -= 0.013
    fig.text(
        0.05,
        0.02,
        "Generated by `uv run tirol measure-docs` from model/plan.json — details per reading in docs/measurement_plan.md",
        fontsize=6,
        color="#6b7280",
    )
    pages.append(("overview", fig))

    for z, title in ZONES.items():
        items = by_zone[z]
        chunks = _paginate(items)
        for k, chunk in enumerate(chunks):
            fig = plt.figure(figsize=A4)
            suffix = "" if k == 0 else f" (continued {k + 1}/{len(chunks)})"
            fig.text(0.05, 0.968, f"{z} — {title}{suffix}", fontsize=12, weight="bold")
            fig.text(0.05, 0.952, "Date: ____________   Measured by: ________________   Tape: ________", fontsize=8)
            if k == 0:
                ax = fig.add_axes([0.05, 0.50, 0.9, 0.44])
                draw_plan(ax, raw)
                draw_markers(ax, raw, items)
                x0, x1, y0, y1 = ZONE_VIEW[z]
                ax.set_xlim(x0, x1)
                ax.set_ylim(y0, y1)
                ax.set_aspect("equal", adjustable="box")
                ax.tick_params(labelsize=5)
                ax.grid(True, lw=0.2, color="#e5e7eb")
                top = TOP_FIRST
            else:
                top = TOP_CONT
            _table(fig, chunk, top, exp, conf)
            fig.text(
                0.05,
                0.02,
                "Red = A, blue = B; dashed = diagonal check; dot = height/thickness/count taken at that spot. "
                "'model' = what plan.json predicts now.",
                fontsize=6,
                color="#6b7280",
            )
            pages.append((z if k == 0 else f"{z}_{k + 1}", fig))
    return pages


def build_sheets(raw: dict | None = None, out_dir=OUT_DIR) -> list:
    raw = raw or Plan.load().raw
    out_dir.mkdir(parents=True, exist_ok=True)
    pages = build_pages(raw)
    written = []
    with PdfPages(out_dir / "measurement_sheets.pdf") as pdf:
        for i, (name, fig) in enumerate(pages):
            pdf.savefig(fig)
            png = out_dir / f"sheet_{i:02d}_{name}.png"
            fig.savefig(png, dpi=110)
            written.append(png)
            plt.close(fig)
    return [out_dir / "measurement_sheets.pdf", *written]
