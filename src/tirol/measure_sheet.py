"""Printable A4 measurement sheets in Dutch (PDF + PNG per page), generated from plan.json and the registry.

``uv run tirol measure-docs`` → ``docs/measurement_sheets/``. Page 1 = overview + conventions (incl. the *sparing MET
kozijn* sketch), then per zone one or more pages. **Every page has its own map**, zoomed to exactly the readings in
its table (red = priority A, blue = B, green ✓ = already measured, dashed = diagonal/check, dot = height/thickness/
count at that spot). Labels are placed by a small collision-avoiding placer (``LabelPlacer``) so they don't stack;
a label pushed off its arrow gets a thin leader line. Walls, rooms and the kitchen corners A/P0…P5 are named on
the map. The table shows the Dutch instruction (``tirol.measurements_nl``), the model value, any reading/note already
in ``model/measurements.csv`` and empty boxes for the rest.

Next to it, ``measurement_sheets_blank.pdf`` is the same set with every box empty and no model values: for measuring
everything again from scratch, without being led by earlier readings. It is a fillable PDF form: every empty box
(gemeten, notitie, and per page Datum / Gemeten door) is a text field, so it can be filled in on a tablet or laptop.
Field names: ``M24_gemeten``, ``M24_notitie``, ``Z3_datum``, ``Z3_gemeten_door`` (``Z3_2_…`` for a zone's 2nd page).
"""

from __future__ import annotations

import csv
import math
import textwrap
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import FancyArrowPatch, Rectangle
from matplotlib.patches import Polygon as MplPolygon
from shapely.geometry import LineString, Polygon, box

from tirol.apply_measurements import CSV_PATH, read_csv
from tirol.export import opening_boxes
from tirol.fields import get
from tirol.measurements import ZONE_VIEW, ZONES, expected_all, kitchen_anchor, readings_in_order
from tirol.measurements_nl import (
    CONVENTIES,
    DIKTE,
    HERCONTROLE,
    HOOGTE,
    OPTEL,
    PLAFOND,
    ROOM_NL,
    SPARING,
    TIP,
    WALL_NL,
    WAT,
    ZIJKANT,
    ZONES_NL,
)
from tirol.plan import ROOT, Plan, room_polygon, wall_solid

OUT_DIR = ROOT / "docs/measurement_sheets"
A4 = (8.27, 11.69)
COL = {"A": "#b91c1c", "B": "#1d4ed8"}
COL_DONE = "#059669"
COL_DONE_DARK = "#065f46"
FILL_DONE = "#ecfdf5"
COL_NOTE = "#d97706"
COL_NOTE_DARK = "#78350f"
FILL_NOTE = "#fffbeb"
COL_SKIP = "#9ca3af"
RECHECK_WORDS = ("re-check", "re-measure", "unsure", "not applied", "not measured", "hercontrole")
SKIP_WORDS = ("not needed", "vervalt")
MAP_BOX = (0.05, 0.525, 0.9, 0.415)  # left, bottom, width, height (figure fraction)
TOP_FIRST, BOTTOM = 0.505, 0.04
WRAP_WAT, WRAP_TIP, WRAP_NOTE = 80, 100, 38

# Long shared tips → short form in the table (the long form is on the overview page and in measurement_plan.md).
TIP_SHORT = {
    SPARING: "MET kozijn: van muur tot muur (dagmaat mag in notitie).",
    ZIJKANT: "Tot buitenkant kozijn, waar het tegen de muur zit (MET kozijn).",
    HOOGTE: "Vloer tot bovenkant kozijn (buitenkant), incl. bovenlicht.",
    DIKTE: "In de opening; lat plat tegen beide muurvlakken, meten tussen de latten.",
    PLAFOND: "Midden in de ruimte, rolmaat verticaal; noteer vloerbedekking.",
    OPTEL: "Optellend: één keer aanhaken, alles aflezen.",
}


@dataclass(frozen=True)
class Recorded:
    value: float | None = None
    measured_on: str = ""
    note: str = ""

    @property
    def is_measured(self) -> bool:
        return self.value is not None

    @property
    def skipped(self) -> bool:
        low = self.note.lower()
        return not self.is_measured and any(w in low for w in SKIP_WORDS)

    @property
    def needs_attention(self) -> bool:
        low = self.note.lower()
        return bool(self.note) and not self.skipped and (not self.is_measured or any(w in low for w in RECHECK_WORDS))


def read_recorded(csv_path: Path | None = CSV_PATH) -> dict[str, Recorded]:
    """Read recorded values and notes from ``model/measurements.csv`` (including notes on unmeasured rows)."""
    if csv_path is None or not csv_path.exists():
        return {}
    readings, _ = read_csv(csv_path)
    raw_dates: dict[str, str] = {}
    unmeasured_notes: dict[str, tuple[str, str]] = {}
    with csv_path.open(newline="") as fh:
        for line in csv.DictReader(fh):
            rid = (line.get("id") or "").strip()
            if not rid or rid.startswith("N"):
                continue
            date = (line.get("measured_on") or "").strip()
            raw_dates[rid] = date
            if rid not in readings:
                note = (line.get("note") or "").strip()
                if note:
                    unmeasured_notes[rid] = (date, note)
    out: dict[str, Recorded] = {
        rid: Recorded(row.value, raw_dates.get(rid, row.measured_on), row.note) for rid, row in readings.items()
    }
    for rid, (date, note) in unmeasured_notes.items():
        out[rid] = Recorded(None, date, note)
    for rid, msg in HERCONTROLE.items():
        rec = out.get(rid)
        if rec is not None and rec.is_measured and "hercontrole" not in rec.note.lower():
            out[rid] = Recorded(rec.value, rec.measured_on, f"{rec.note} {msg}".strip())
    return out


def tip_short(rid: str) -> str:
    tip = TIP.get(rid, "")
    for long, short in TIP_SHORT.items():
        tip = tip.replace(long, short)
    return tip


# ------------------------------------------------------------------------------------------------- plan drawing
def draw_plan(ax, raw: dict, label_rooms: bool = True, placer: LabelPlacer | None = None) -> None:
    plan = Plan(raw)
    for r in plan.rooms:
        ax.add_patch(MplPolygon(r["polygon"], closed=True, fc="#f6f3ee", ec="none", zorder=0))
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
    if not label_rooms:
        return
    for r in plan.rooms:
        c = room_polygon(r).representative_point()
        name = ROOM_NL.get(r["id"], r.get("name_en", ""))
        if placer is None:
            ax.text(c.x, c.y, name, ha="center", va="center", fontsize=6, color="#9ca3af", zorder=1, clip_on=True)
        else:
            placer.text_fixed(c.x, c.y, name, fontsize=6.5, color="#a8a29e", style="italic", zorder=1)


def _opening_polys(raw: dict):
    out = []
    for b in opening_boxes(Plan(raw)):
        ca, sa = math.cos(b["angle_rad"]), math.sin(b["angle_rad"])
        hl, hd = b["length"] / 2, b["depth"] / 2
        cx, cy = b["center"]
        out.append(
            Polygon(
                [(cx + ca * u - sa * v, cy + sa * u + ca * v) for u, v in [(-hl, -hd), (hl, -hd), (hl, hd), (-hl, hd)]]
            )
        )
    return out


def label_walls(ax, raw: dict, view, placer: LabelPlacer) -> None:
    """Name the main walls (Dutch): white text on the wall body, on a stretch without openings, fully inside the view.
    Walls too thin to carry readable text are skipped."""
    x0, x1, y0, y1 = view
    vbox = box(x0, y0, x1, y1).buffer(-80)
    px_per_mm = placer.px_per_mm()
    holes = _opening_polys(raw)
    seen = set()
    for w in raw["walls"]:
        name = WALL_NL.get(w["id"])
        t = w.get("thickness", 0)
        if not name or name in seen or t * px_per_mm < 8.5:
            continue
        fs = min(6.0, max(4.8, t * px_per_mm * 0.6))
        tw, _th = placer._size(name, fontsize=fs)
        span = tw / px_per_mm + 150  # label length along the wall (mm) incl. margin
        done = False
        for a, b in sorted(zip(w["path"], w["path"][1:], strict=False), key=lambda ab: -math.dist(ab[0], ab[1])):
            dx, dy = b[0] - a[0], b[1] - a[1]
            n = math.hypot(dx, dy)
            if n < span:
                continue
            ux, uy = dx / n, dy / n
            nx, ny = (-uy, ux) if w.get("grow", "left") == "left" else (uy, -ux)
            for f in (0.5, 0.35, 0.65, 0.2, 0.8, 0.1, 0.9):
                s0 = f * n - span / 2
                if s0 < 0 or s0 + span > n:
                    continue
                pa = (a[0] + ux * s0 + nx * t / 2, a[1] + uy * s0 + ny * t / 2)
                pb = (pa[0] + ux * span, pa[1] + uy * span)
                piece = LineString([pa, pb])
                if not vbox.contains(piece) or any(piece.intersects(h) for h in holes):
                    continue
                ang = math.degrees(math.atan2(dy, dx))
                if ang > 90:
                    ang -= 180
                elif ang <= -90:
                    ang += 180
                cx, cy = (pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2
                txt = ax.text(
                    cx,
                    cy,
                    name,
                    ha="center",
                    va="center",
                    rotation=ang,
                    rotation_mode="anchor",
                    fontsize=fs,
                    color="white",
                    zorder=4,
                    clip_on=True,
                )
                bb = txt.get_window_extent(placer.renderer)
                placer.boxes.append((bb.x0, bb.y0, bb.x1, bb.y1))  # measurement labels keep off the wall names
                seen.add(name)
                done = True
                break
            if done:
                break


def kitchen_points(raw: dict) -> dict[str, tuple[float, float]]:
    pts = {"A": kitchen_anchor(raw)}
    for i, p in enumerate(get(raw, "X_rear_kitchen:path")):
        if i <= 5:
            pts[f"P{i}"] = tuple(p)
    return pts


# ------------------------------------------------------------------------------------------------- label placer
class LabelPlacer:
    """Greedy label placement in display space: try candidate spots in order, skip any that overlap an already placed
    label (or leave the axes), prefer spots that cross no other arrow."""

    def __init__(self, ax):
        self.ax = ax
        self.fig = ax.figure
        self.renderer = self.fig.canvas.get_renderer()
        self.boxes: list[tuple[float, float, float, float]] = []
        self.segments: list[tuple[tuple[float, float], tuple[float, float], str]] = []
        ab = ax.get_window_extent(self.renderer)
        self.bounds = (ab.x0, ab.y0, ab.x1, ab.y1)

    def px_per_mm(self) -> float:
        (xa, _), (xb, _) = self.ax.transData.transform([(0, 0), (1000, 0)])
        return (xb - xa) / 1000

    def _disp(self, p):
        return tuple(self.ax.transData.transform(p))

    def _data(self, p):
        return tuple(self.ax.transData.inverted().transform(p))

    def add_segment(self, p1, p2, key: str) -> None:
        self.segments.append((self._disp(p1), self._disp(p2), key))

    def add_box_at(self, p, w=6, h=6) -> None:
        x, y = self._disp(p)
        self.boxes.append((x - w / 2, y - h / 2, x + w / 2, y + h / 2))

    def _size(self, text, **kw) -> tuple[float, float]:
        t = self.ax.text(0, 0, text, **kw)
        bb = t.get_window_extent(self.renderer)
        t.remove()
        return bb.width, bb.height

    @staticmethod
    def _overlap(a, b, m=1.5) -> float:
        w = min(a[2], b[2]) - max(a[0], b[0]) + m
        h = min(a[3], b[3]) - max(a[1], b[1]) + m
        return w * h if w > 0 and h > 0 else 0.0

    def _crossings(self, bx, key) -> int:
        n = 0
        rect = box(*bx)
        for p1, p2, k in self.segments:
            if k != key and LineString([p1, p2]).intersects(rect):
                n += 1
        return n

    def _choose(self, cands_disp, w, h, key):
        best, best_score = None, None
        x0, y0, x1, y1 = self.bounds
        for rank, (cx, cy) in enumerate(cands_disp):
            bx = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            if bx[0] < x0 + 1 or bx[2] > x1 - 1 or bx[1] < y0 + 1 or bx[3] > y1 - 1:
                continue
            ov = sum(self._overlap(bx, o) for o in self.boxes)
            score = ov * 100 + self._crossings(bx, key) * 6 + rank
            if best_score is None or score < best_score:
                best, best_score = bx, score
            if ov == 0 and score == rank:
                break
        if best is None:  # everything off-axes: take the first candidate
            cx, cy = cands_disp[0]
            best = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
        self.boxes.append(best)
        return ((best[0] + best[2]) / 2, (best[1] + best[3]) / 2)

    def text_fixed(self, x, y, text, **kw):
        """Low-priority text (room names): nudged around its spot, registered so later labels avoid it."""
        w, h = self._size(text, fontsize=kw.get("fontsize", 6), style=kw.get("style", "normal"))
        cx, cy = self._disp((x, y))
        offs = [(0, 0), (0, h * 1.6), (0, -h * 1.6), (w * 0.6, 0), (-w * 0.6, 0), (0, h * 3.2), (0, -h * 3.2)]
        px, py = self._choose([(cx + dx, cy + dy) for dx, dy in offs], w + 2, h + 2, "")
        dx, dy = self._data((px, py))
        self.ax.text(dx, dy, text, ha="center", va="center", clip_on=True, **kw)

    def label_on_line(self, p1, p2, f0, text, colour, fc, key, fs=6.5):
        w, h = self._size(text, fontsize=fs, weight="bold")
        w, h = w + 5, h + 4
        d1, d2 = self._disp(p1), self._disp(p2)
        vx, vy = d2[0] - d1[0], d2[1] - d1[1]
        n = math.hypot(vx, vy) or 1.0
        nx, ny = -vy / n, vx / n
        fracs = [f0, 0.5, 0.35, 0.65, 0.2, 0.8, 0.1, 0.9]
        cands, anchors = [], []
        for f in fracs:
            on = (d1[0] + vx * f, d1[1] + vy * f)
            cands.append(on)
            anchors.append(on)
        for step in (1, 2, 3):
            off = (abs(nx) * w + abs(ny) * h) / 2 + 4 + (step - 1) * (h + 2)
            for f in fracs:
                on = (d1[0] + vx * f, d1[1] + vy * f)
                for s in (1, -1):
                    cands.append((on[0] + s * nx * off, on[1] + s * ny * off))
                    anchors.append(on)
        cx, cy = self._choose(cands, w, h, key)
        idx = cands.index(min(cands, key=lambda c: (c[0] - cx) ** 2 + (c[1] - cy) ** 2))
        self._draw_label(cx, cy, anchors[idx], text, colour, fc, fs)

    def label_at_point(self, p, text, colour, fc, key, fs=6.5):
        w, h = self._size(text, fontsize=fs, weight="bold")
        w, h = w + 5, h + 4
        x, y = self._disp(p)
        offs = []
        for r in (1, 1.8, 2.8):
            offs += [
                (0, r * (h / 2 + 5)),
                (0, -r * (h / 2 + 5)),
                (r * (w / 2 + 5), 0),
                (-r * (w / 2 + 5), 0),
                (r * (w / 2 + 4), r * (h / 2 + 4)),
                (-r * (w / 2 + 4), r * (h / 2 + 4)),
                (r * (w / 2 + 4), -r * (h / 2 + 4)),
                (-r * (w / 2 + 4), -r * (h / 2 + 4)),
            ]
        cx, cy = self._choose([(x + dx, y + dy) for dx, dy in offs], w, h, key)
        self._draw_label(cx, cy, (x, y), text, colour, fc, fs, always_leader=True)

    def _draw_label(self, cx, cy, anchor, text, colour, fc, fs, always_leader=False):
        dx, dy = self._data((cx, cy))
        if always_leader or math.hypot(cx - anchor[0], cy - anchor[1]) > 3:
            ax_, ay_ = self._data(anchor)
            self.ax.add_patch(
                FancyArrowPatch((dx, dy), (ax_, ay_), arrowstyle="-", lw=0.4, color=colour, zorder=5, shrinkA=4)
            )
        self.ax.text(
            dx,
            dy,
            text,
            ha="center",
            va="center",
            fontsize=fs,
            color=colour,
            weight="bold",
            zorder=7,
            bbox={"boxstyle": "round,pad=0.15", "fc": fc, "ec": colour, "lw": 0.5},
        )


# ------------------------------------------------------------------------------------------------- markers
def _state(rid, rec_map):
    rec = rec_map.get(rid)
    if rec and rec.is_measured:
        return "done"
    if rec and rec.skipped:
        return "skip"
    return "open"


def page_extent(raw: dict, items, zone: str, aspect: float, pad: float = 650, min_size: float = 2600):
    """Bounding box of the page's markers (+ padding), widened to the map box's aspect (width / height)."""
    xs, ys = [], []
    for rd, _ in items:
        for prim in rd.marker(raw):
            for p in prim[1:3] if prim[0] in ("dim", "diag") else prim[1:2]:
                xs.append(p[0])
                ys.append(p[1])
    if not xs:
        x0, x1, y0, y1 = ZONE_VIEW[zone]
    else:
        x0, x1, y0, y1 = min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w, h = max(x1 - x0, min_size), max(y1 - y0, min_size)
    if w / h < aspect:
        w = h * aspect
    else:
        h = w / aspect
    return cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2


def _format_id_group(ids: list[str]) -> str:
    """Format co-located dot IDs; compress only strictly contiguous runs of >= 3 (e.g. M17–M20, never M06–M107)."""
    if len(ids) <= 2:
        return " ".join(ids)
    parsed = [(rid, rid[:1], int(rid[1:]) if rid[1:].isdigit() else None) for rid in ids]
    parts: list[str] = []
    i = 0
    while i < len(parsed):
        j = i + 1
        if parsed[i][2] is not None:
            while (
                j < len(parsed)
                and parsed[j][1] == parsed[i][1]
                and parsed[j][2] is not None
                and parsed[j][2] == parsed[j - 1][2] + 1
            ):
                j += 1
        run = [p[0] for p in parsed[i:j]]
        if len(run) >= 3:
            parts.append(f"{run[0]}–{run[-1]}")
        else:
            parts.extend(run)
        i = j
    return " ".join(parts)


def draw_markers(ax, raw: dict, items, recorded: dict[str, Recorded] | None = None, placer=None) -> None:
    rec_map = recorded or {}
    placer = placer or LabelPlacer(ax)
    lines, dots = [], defaultdict(list)
    for rd, spec in items:
        state = _state(rd.id, rec_map)
        if state == "skip":
            continue
        for prim in rd.marker(raw):
            if prim[0] in ("dim", "diag"):
                lines.append((rd, spec, state, prim))
            else:
                dots[(round(prim[1][0], -1), round(prim[1][1], -1))].append((rd, spec, state))

    for rd, spec, state, prim in lines:
        colour = COL_DONE if state == "done" else COL[spec.priority]
        (x1, y1), (x2, y2) = prim[1], prim[2]
        ax.annotate(
            "",
            (x2, y2),
            (x1, y1),
            zorder=5,
            arrowprops={
                "arrowstyle": "<|-|>",
                "mutation_scale": 6,
                "lw": 0.6 if state == "done" else 0.9,
                "color": colour,
                "ls": "--" if prim[0] == "diag" else "-",
                "shrinkA": 0,
                "shrinkB": 0,
            },
        )
        placer.add_segment(prim[1], prim[2], rd.id)
    for x, y in dots:
        placer.add_box_at((x, y))

    # labels: open A first, then open B, then dots, then done — the important ones get the best spots
    def order(entry):
        _rd, spec, state, _ = entry
        return (state == "done", spec.priority)

    for rd, spec, state, prim in sorted(lines, key=order):
        colour = COL_DONE if state == "done" else COL[spec.priority]
        fc = FILL_DONE if state == "done" else "white"
        f = prim[3] if len(prim) > 3 else (0.5 if prim[0] == "dim" else 0.62)
        lbl = f"{rd.id} ✓" if state == "done" else rd.id
        placer.label_on_line(prim[1], prim[2], f, lbl, colour, fc, rd.id, fs=5.8 if state == "done" else 6.5)

    for (x, y), lst in sorted(dots.items(), key=lambda kv: all(s == "done" for _, _, s in kv[1])):
        all_done = all(s == "done" for _, _, s in lst)
        dot_colour = COL_DONE if all_done else next(COL[sp.priority] for _, sp, s in lst if s != "done")
        ax.plot([x], [y], "o", ms=3, color=dot_colour, zorder=6)
        ids = [rd.id for rd, _, _ in lst]
        text = _format_id_group(ids)
        if all_done:
            text += " ✓"
        placer.label_at_point((x, y), text, dot_colour, FILL_DONE if all_done else "white", ids[0])


def draw_kitchen_points(ax, raw, placer: LabelPlacer, view) -> None:
    x0, x1, y0, y1 = view
    for name, (x, y) in kitchen_points(raw).items():
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            continue
        ax.plot([x], [y], marker="X", ms=5, color="#111827", zorder=8)
        placer.label_at_point((x, y), name, "#111827", "#fde68a", "pt" + name, fs=7)


def draw_orientation(ax, view) -> None:
    x0, x1, y0, y1 = view
    kw = {"fontsize": 6.5, "color": "#6b7280", "weight": "bold", "zorder": 9}
    ax.text(0.01, 0.99, "↑ tuin", transform=ax.transAxes, ha="left", va="top", **kw)
    ax.text(0.01, 0.01, "↓ straat", transform=ax.transAxes, ha="left", va="bottom", **kw)
    # 1 m scale bar, bottom right
    L = 1000
    bx1 = x1 - (x1 - x0) * 0.03
    by = y0 + (y1 - y0) * 0.03
    ax.plot([bx1 - L, bx1], [by, by], color="#111827", lw=1.5, zorder=9, solid_capstyle="butt")
    ax.text(bx1 - L / 2, by + (y1 - y0) * 0.008, "1 m", ha="center", va="bottom", fontsize=6, zorder=9)


# ------------------------------------------------------------------------------------------------- table
def _fmt(v, unit):
    if v is None:
        return "—"
    return f"{v:.0f}" if unit == "mm" else f"{v:.0f} {'st.' if unit == 'count' else unit}"


def _wat_lines(rd):
    unit = "" if rd.unit == "mm" else " [aantal]" if rd.unit == "count" else f" [{rd.unit}]"
    return textwrap.wrap(WAT.get(rd.id, rd.what) + unit, WRAP_WAT)


def _tip_lines(rd):
    tip = tip_short(rd.id)
    return textwrap.wrap(tip, WRAP_TIP) if tip else []


def _note_lines(rec: Recorded | None):
    if not rec or not rec.note:
        return []
    return textwrap.wrap(rec.note, WRAP_NOTE)


def _hint_lines(hint: str):
    return textwrap.wrap(hint, WRAP_TIP) if hint else []


def _row_h(rd, rec: Recorded | None = None, hint: str = ""):
    n_tip = len(_tip_lines(rd)) + len(_hint_lines(hint))
    h_what = 0.0105 * len(_wat_lines(rd)) + 0.0088 * n_tip + 0.005
    h_what = max(h_what, 0.023)
    n_note = len(_note_lines(rec))
    h_note = (0.0078 * n_note + 0.0085) if n_note else 0.0
    return max(h_what, h_note)


def _box(fig, x, y, w, h, **kw):
    fig.add_artist(Rectangle((x, y - h + 0.002), w, h - 0.004, transform=fig.transFigure, **kw))


def _field(fig, name: str, x, y, w, h, multiline: bool = False) -> None:
    """Remember an empty box (same geometry as ``_box``, figure fraction) as a fillable PDF text field."""
    if not hasattr(fig, "tirol_fields"):
        fig.tirol_fields = []
    fig.tirol_fields.append((name, x, y - h + 0.002, w, h - 0.004, multiline))


def add_form_fields(pdf_path: Path, page_fields: list[list[tuple]], values: dict[str, str] | None = None) -> int:
    """Turn the remembered boxes into AcroForm text fields (pymupdf), one list of fields per PDF page.
    ``values``: field name -> prefilled text (editable)."""
    import pymupdf as fitz

    with fitz.open(pdf_path) as doc:
        n = 0
        for page, fields in zip(doc, page_fields, strict=True):
            pw, ph = page.rect.width, page.rect.height
            for name, x, y0, w, h, multiline in fields:
                wd = fitz.Widget()
                wd.field_type = fitz.PDF_WIDGET_TYPE_TEXT
                wd.field_name = name
                wd.rect = fitz.Rect(x * pw, (1 - y0 - h) * ph, (x + w) * pw, (1 - y0) * ph)
                wd.text_font = "Helv"
                wd.text_fontsize = 6 if multiline else 10  # small for notes: they wrap inside the box
                wd.text_color = (0.02, 0.37, 0.27)
                wd.border_width = 0
                if multiline:
                    wd.field_flags |= fitz.PDF_TX_FIELD_IS_MULTILINE
                if values and name in values:
                    wd.field_value = values[name]
                page.add_widget(wd)
                n += 1
        tmp = pdf_path.with_suffix(".tmp.pdf")
        doc.save(tmp, garbage=3, deflate=True)
    tmp.replace(pdf_path)
    return n


def _table(
    fig,
    rows,
    top,
    exp,
    conf,
    recorded: dict[str, Recorded] | None = None,
    blank: bool = False,
    hints: dict[str, str] | None = None,
):
    """Rows of: ID | P | wat (+ tip) | model | gemeten box | notitie box. ``blank`` leaves the model column empty."""
    rec_map = recorded or {}
    x_id, x_p, x_what, x_mod, x_box, x_note = 0.05, 0.098, 0.12, 0.615, 0.695, 0.795
    w_box, w_note = 0.09, 0.165
    y = top
    heads = [(x_id, "ID"), (x_p, "P"), (x_what, "Wat meten (van → tot)"), (x_box, "gemeten")]
    if not blank:
        heads.append((x_mod, "model"))
    for x, t in heads:
        fig.text(x, y, t, fontsize=7, weight="bold")
    fig.text(x_note, y, "notitie / ✓", fontsize=7, weight="bold")
    y -= 0.012
    for rd, spec in rows:
        rec = rec_map.get(rd.id)
        state = _state(rd.id, rec_map)
        hint = (hints or {}).get(rd.id, "")
        h = _row_h(rd, rec, hint)
        id_col = {"done": COL_DONE, "skip": COL_SKIP}.get(state, COL[spec.priority])
        fig.text(x_id, y - 0.009, rd.id, fontsize=7, weight="bold", color=id_col)
        fig.text(x_p, y - 0.009, spec.priority, fontsize=7, color=COL[spec.priority])
        wat = _wat_lines(rd)
        txt_col = {"done": "#4b5563", "skip": COL_SKIP}.get(state, "#111827")
        for k, ln in enumerate(wat):
            fig.text(x_what, y - 0.009 - 0.0105 * k, ln, fontsize=6.3, color=txt_col)
        tips = _tip_lines(rd)
        for k, ln in enumerate(tips):
            fig.text(
                x_what,
                y - 0.009 - 0.0105 * len(wat) - 0.0088 * k + 0.001,
                ln,
                fontsize=5.1,
                style="italic",
                color="#6b7280",
            )
        for k, ln in enumerate(_hint_lines(hint)):  # why this reading is measured again (orange)
            fig.text(
                x_what,
                y - 0.009 - 0.0105 * len(wat) - 0.0088 * (len(tips) + k) + 0.001,
                ln,
                fontsize=5.1,
                weight="bold",
                color=COL_NOTE_DARK,
            )
        if not blank:
            fig.text(x_mod, y - 0.009, _fmt(exp[rd.id], rd.unit), fontsize=7)
            fig.text(x_mod, y - 0.009 - 0.0105, conf.get(spec.model_element(), ""), fontsize=4.5, color="#6b7280")

        # gemeten box
        if state == "done" and rec is not None:
            _box(fig, x_box, y, w_box, h, fc=FILL_DONE, ec=COL_DONE, lw=0.7)
            fig.text(
                x_box + 0.005,
                y - 0.0048,
                _fmt(rec.value, rd.unit),
                fontsize=7,
                weight="bold",
                va="top",
                color=COL_DONE_DARK,
            )
            sub = f"✓ {rec.measured_on}" if rec.measured_on else "✓"
            fig.text(x_box + 0.005, y - 0.015, sub, fontsize=4.7, va="top", color=COL_DONE)
        elif state == "skip":
            _box(fig, x_box, y, w_box, h, fc="#f3f4f6", ec=COL_SKIP, lw=0.5)
            fig.text(x_box + w_box / 2, y - h / 2, "vervalt", ha="center", va="center", fontsize=6, color=COL_SKIP)
        else:
            _box(fig, x_box, y, w_box, h, fill=False, lw=0.6, ec="#374151")
            _field(fig, f"{rd.id}_gemeten", x_box, y, w_box, h)

        # notitie box
        note_lines = _note_lines(rec)
        if rec and note_lines:
            amber = rec.needs_attention
            _box(
                fig,
                x_note,
                y,
                w_note,
                h,
                fc=FILL_NOTE if amber else ("#f3f4f6" if state == "skip" else FILL_DONE),
                ec=COL_NOTE if amber else (COL_SKIP if state == "skip" else COL_DONE),
                lw=0.7,
            )
            for k, ln in enumerate(note_lines):
                fig.text(
                    x_note + 0.004,
                    y - 0.0048 - 0.0078 * k,
                    ln,
                    fontsize=4.7,
                    va="top",
                    color=COL_NOTE_DARK if amber else ("#4b5563" if state == "skip" else COL_DONE_DARK),
                )
        elif state == "done":
            _box(fig, x_note, y, w_note, h, fc=FILL_DONE, ec=COL_DONE, lw=0.7)
            fig.text(
                x_note + w_note / 2,
                y - h / 2,
                "✓",
                ha="center",
                va="center",
                fontsize=8.5,
                weight="bold",
                color=COL_DONE,
            )
        else:
            _box(fig, x_note, y, w_note, h, fill=False, lw=0.6, ec="#374151")
            _field(fig, f"{rd.id}_notitie", x_note, y, w_note, h, multiline=True)

        fig.add_artist(plt.Line2D([0.05, 0.96], [y - h, y - h], transform=fig.transFigure, lw=0.2, color="#d1d5db"))
        y -= h
    return y


# Readings that are measured in one go (one tape hook, one hatch, one terrace tile) stay on the same page.
KEEP_TOGETHER = [
    ("M17", "M20"),
    ("M30", "M33"),
    ("M36", "M37"),
    ("M48", "M50"),
    ("M57", "M60"),
    ("M65", "M68"),
    ("M113", "M114"),
    ("M77", "M87"),
]


def _blocks(items):
    ranges = {}
    for a, b in KEEP_TOGETHER:
        for n in range(int(a[1:]), int(b[1:]) + 1):
            ranges[f"M{n}"] = a
    blocks = []
    for it in items:
        key = ranges.get(it[0].id)
        if blocks and key is not None and ranges.get(blocks[-1][-1][0].id) == key:
            blocks[-1].append(it)
        else:
            blocks.append([it])
    return blocks


def _greedy(blocks, heights, cap):
    if not blocks:
        return []
    chunks, cur, avail = [], [], cap
    for blk, h in zip(blocks, heights, strict=True):
        if cur and h > avail:
            chunks.append(cur)
            cur, avail = [], cap
        cur.extend(blk)
        avail -= h
    return chunks + [cur]


def _paginate(items, recorded: dict[str, Recorded] | None = None, hints: dict[str, str] | None = None):
    """Split a zone's rows over pages: keep measuring groups together, and balance the pages so the last one is not
    a near-empty orphan."""
    rec_map = recorded or {}
    blocks = _blocks(items)
    hints = hints or {}
    heights = [sum(_row_h(rd, rec_map.get(rd.id), hints.get(rd.id, "")) for rd, _ in blk) for blk in blocks]
    cap = TOP_FIRST - 0.012 - BOTTOM
    chunks = _greedy(blocks, heights, cap)
    n = len(chunks)
    if n > 1:
        target = sum(heights) / n
        while target < cap:
            balanced = _greedy(blocks, heights, target)
            if len(balanced) == n:
                return balanced
            target += 0.005
    return chunks


def _conf_map(raw):
    out = {}
    for lst in ("walls", "rooms", "openings", "fixtures"):
        for el in raw.get(lst, []):
            out[el["id"]] = el.get("confidence", "")
    return out


# ------------------------------------------------------------------------------------------------- pages
def _door_sketch(fig, rect) -> None:
    """Plan-view sketch of a door opening: what 'sparing MET kozijn', 'dagmaat' and 'zijkant sparing' mean."""
    ax = fig.add_axes(rect)
    ax.set_xlim(-200, 1500)
    ax.set_ylim(-420, 470)
    ax.set_aspect("equal")
    ax.axis("off")
    wall = "#6b7280"
    ax.add_patch(Rectangle((-200, 0), 400, 200, fc=wall, ec="none"))  # wall left of the opening
    ax.add_patch(Rectangle((1100, 0), 400, 200, fc=wall, ec="none"))  # wall right of the opening
    for x in (200, 1030):  # frame jambs (kozijnstijlen) inside the opening
        ax.add_patch(Rectangle((x, 30), 70, 140, fc="#d4a373", ec="#7c4a1e", lw=0.6))
    ax.text(235, 100, "kozijn", rotation=90, ha="center", va="center", fontsize=5.5, color="#3f2a14")
    ax.text(1065, 100, "kozijn", rotation=90, ha="center", va="center", fontsize=5.5, color="#3f2a14")
    ax.text(0, 100, "muur", ha="center", va="center", fontsize=6, color="white")
    ax.text(1300, 100, "muur", ha="center", va="center", fontsize=6, color="white")

    def arrow(xa, xb, y, colour, ls, text):
        ax.annotate(
            "",
            (xb, y),
            (xa, y),
            arrowprops={"arrowstyle": "<|-|>", "mutation_scale": 7, "color": colour, "ls": ls, "lw": 1},
        )
        ax.text((xa + xb) / 2, y + 30, text, ha="center", va="bottom", fontsize=6.5, color=colour, weight="bold")

    arrow(200, 1100, 300, COL["A"], "-", "SPARING = MET kozijn (dit meten)")
    arrow(270, 1030, -120, "#6b7280", "--", "dagmaat = zonder kozijn (mag in notitie)")
    ax.annotate(
        "",
        (200, -330),
        (-200, -330),
        arrowprops={"arrowstyle": "<|-|>", "mutation_scale": 7, "color": COL["B"], "lw": 1},
    )
    ax.text(0, -300, "'tot zijkant sparing'", ha="center", va="bottom", fontsize=6, color=COL["B"], weight="bold")
    for x in (200, 1100):
        ax.plot([x, x], [0, 330], color=COL["A"], lw=0.4, ls=":")
    ax.plot([200, 200], [-330, 0], color=COL["B"], lw=0.4, ls=":")


def _overview(raw, by_zone, rec_map):
    fig = plt.figure(figsize=A4)
    total_all = sum(len(v) for v in by_zone.values())
    total_done = sum(1 for v in by_zone.values() for rd, _ in v if _state(rd.id, rec_map) == "done")
    open_a = sum(1 for v in by_zone.values() for rd, s in v if s.priority == "A" and _state(rd.id, rec_map) == "open")
    fig.text(0.05, 0.965, "Tirol 104 — inmeten begane grond: overzicht", fontsize=13, weight="bold")
    fig.text(
        0.05,
        0.946,
        f"Loop de zones in volgorde Z1 → Z6.  {total_done}/{total_all} gemeten ✓  ·  nog {open_a} rode (A) metingen open.",
        fontsize=8,
    )
    ax = fig.add_axes([0.05, 0.43, 0.9, 0.505])
    ax.set_aspect("equal")
    ax.set_xlim(-5000, 7000)
    ax.set_ylim(-1200, 15200)
    ax.axis("off")
    draw_plan(ax, raw, label_rooms=False)
    plan = Plan(raw)
    for r in plan.rooms:
        c = room_polygon(r).representative_point()
        ax.text(
            c.x, c.y - 350, ROOM_NL.get(r["id"], ""), ha="center", va="center", fontsize=6, color="#78716c", zorder=8
        )
    for x0, x1, y0, y1 in ZONE_VIEW.values():
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec="#059669", lw=0.8, ls="--", zorder=7))
    # zone tags at the zone's centre of its own readings (zone boxes overlap; tags must not)
    for z in ZONE_VIEW:
        x0, x1, y0, y1 = ZONE_VIEW[z]
        ax.text(
            (x0 + x1) / 2,
            (y0 + y1) / 2 + 250,
            z,
            fontsize=12,
            weight="bold",
            color="#059669",
            ha="center",
            va="center",
            zorder=9,
            bbox={"boxstyle": "round,pad=0.2", "fc": "white", "ec": "#059669", "lw": 0.8},
        )
    ax.text(-4800, 15000, "↑ tuin", fontsize=8, color="#6b7280", weight="bold", va="top")
    ax.text(-4800, -1100, "↓ straat", fontsize=8, color="#6b7280", weight="bold", va="bottom")

    y = 0.415
    fig.text(0.05, y, "Zone", fontsize=7.5, weight="bold")
    fig.text(0.47, y, "metingen", fontsize=7.5, weight="bold")
    fig.text(0.56, y, "gemeten", fontsize=7.5, weight="bold")
    fig.text(0.65, y, "open A (rood)", fontsize=7.5, weight="bold", color=COL["A"])
    fig.text(0.77, y, "open B (blauw)", fontsize=7.5, weight="bold", color=COL["B"])
    y -= 0.014
    for z in ZONES:
        items = by_zone[z]
        st = [(_state(rd.id, rec_map), s.priority) for rd, s in items]
        nd = sum(1 for s, _ in st if s == "done")
        fig.text(0.05, y, f"{z}  {ZONES_NL[z]}", fontsize=7.5)
        fig.text(0.47, y, f"{len(items)}", fontsize=7.5)
        fig.text(0.56, y, f"{nd}", fontsize=7.5, color=COL_DONE_DARK)
        fig.text(0.65, y, f"{sum(1 for s, p in st if s == 'open' and p == 'A')}", fontsize=7.5, color=COL["A"])
        fig.text(0.77, y, f"{sum(1 for s, p in st if s == 'open' and p == 'B')}", fontsize=7.5, color=COL["B"])
        y -= 0.0125
    y -= 0.008
    fig.text(0.05, y, "Zo meten we (geldt voor alle bladen)", fontsize=8.5, weight="bold")
    y -= 0.014
    for line in CONVENTIES:
        for k, ln in enumerate(textwrap.wrap(line, 72)):
            fig.text(0.05 if k == 0 else 0.062, y, ("• " if k == 0 else "") + ln, fontsize=6.8)
            y -= 0.0115
    _door_sketch(fig, [0.55, 0.07, 0.4, 0.24])
    fig.text(
        0.05,
        0.035,
        "Mee: rolmaat 5 m + 8/10 m, potlood, waterpas of rechte lat (≥ 1 m), schilderstape, telefoon voor foto's, 2 personen.",
        fontsize=6.8,
    )
    fig.text(
        0.05,
        0.018,
        "Gemaakt met `uv run tirol measure-docs` uit model/plan.json + model/measurements.csv — uitleg in docs/measurement_plan.md",
        fontsize=5.8,
        color="#6b7280",
    )
    return fig


LEGEND = [
    "Rood = A (vorm), blauw = B (details), groen ✓ = al gemeten, oranje notitie = hercontrole, grijs = vervalt.",
    (
        "Stippellijn = diagonaal (controle); stip = hoogte/dikte/aantal op die plek; ✕ = meetpunt A/P0…P5; "
        "links/rechts = gezien vanaf de straat."
    ),
]


def build_pages(
    raw: dict,
    recorded: dict[str, Recorded] | None = None,
    blank: bool = False,
    only: set[str] | None = None,
    hints: dict[str, str] | None = None,
):
    """``blank``: no recorded readings/notes and no model values — a clean set to measure everything again.
    ``only``: just these reading ids (zones without any are skipped); ``hints``: per id a short Dutch line printed
    in orange under the instruction (e.g. why it is measured again)."""
    rec_map = {} if blank else (recorded if recorded is not None else read_recorded())
    exp = expected_all(raw)
    conf = _conf_map(raw)
    by_zone = defaultdict(list)
    for rd, spec in readings_in_order():
        if only is None or rd.id in only:
            by_zone[rd.zone].append((rd, spec))
    pages = [("overview", _overview(raw, by_zone, rec_map))]

    for z in ZONES:
        if not by_zone[z]:
            continue
        chunks = _paginate(by_zone[z], rec_map, hints)
        for k, chunk in enumerate(chunks):
            fig = plt.figure(figsize=A4)
            n_open = sum(1 for rd, _ in chunk if _state(rd.id, rec_map) == "open")
            part = f"  (blad {k + 1}/{len(chunks)})" if len(chunks) > 1 else ""
            fig.text(0.05, 0.968, f"{z} — {ZONES_NL[z]}{part}", fontsize=12, weight="bold")
            page_name = z if k == 0 else f"{z}_{k + 1}"
            ids_open = f"{chunk[0][0].id}–{chunk[-1][0].id}  ·  nog {n_open} open"
            if blank:  # boxes instead of underscores, so they can be form fields
                fig.text(0.05, 0.952, ids_open, fontsize=8)
                for label, xl, xb, wb, key in [
                    ("Datum:", 0.36, 0.42, 0.13, "datum"),
                    ("Gemeten door:", 0.585, 0.695, 0.255, "gemeten_door"),
                ]:
                    fig.text(xl, 0.952, label, fontsize=8)
                    _box(fig, xb, 0.9605, wb, 0.0155, fill=False, lw=0.6, ec="#374151")
                    _field(fig, f"{page_name}_{key}", xb, 0.9605, wb, 0.0155)
            else:
                fig.text(
                    0.05,
                    0.952,
                    f"{ids_open}  ·  Datum: ____________   Gemeten door: ______________",
                    fontsize=8,
                )
            ax = fig.add_axes(MAP_BOX)
            aspect = (MAP_BOX[2] * A4[0]) / (MAP_BOX[3] * A4[1])
            view = page_extent(raw, chunk, z, aspect)
            ax.set_xlim(view[0], view[1])
            ax.set_ylim(view[2], view[3])
            ax.set_aspect("equal", adjustable="box")
            ax.set_xticks([])
            ax.set_yticks([])
            for s in ax.spines.values():
                s.set_color("#d1d5db")
            placer = LabelPlacer(ax)
            draw_plan(ax, raw, placer=None, label_rooms=False)
            label_walls(ax, raw, view, placer)
            draw_markers(ax, raw, chunk, rec_map, placer)
            ids = {rd.id for rd, _ in chunk}
            if z == "Z5" or ids & {"M56", "M52", "M53"}:
                draw_kitchen_points(ax, raw, placer, view)
            # room names last, in the space that is left
            for r in Plan(raw).rooms:
                c = room_polygon(r).representative_point()
                if view[0] <= c.x <= view[1] and view[2] <= c.y <= view[3]:
                    placer.text_fixed(
                        c.x, c.y, ROOM_NL.get(r["id"], ""), fontsize=7, color="#a8a29e", style="italic", zorder=1
                    )
            draw_orientation(ax, view)
            _table(fig, chunk, TOP_FIRST, exp, conf, rec_map, blank=blank, hints=hints)
            for j, ln in enumerate(LEGEND):
                fig.text(0.05, 0.026 - 0.011 * j, ln, fontsize=5.8, color="#6b7280")
            pages.append((page_name, fig))
    return pages


def write_blank_pdf(
    raw: dict,
    path: Path,
    only: set[str] | None = None,
    hints: dict[str, str] | None = None,
    notes: dict[str, str] | None = None,
) -> Path:
    """Blank fillable sheets (form fields over every empty box), optionally only for some readings.
    ``notes``: reading id -> text prefilled in its (still editable) notitie field, e.g. the earlier readings."""
    page_fields = []
    with PdfPages(path) as pdf:
        for _, fig in build_pages(raw, blank=True, only=only, hints=hints):
            pdf.savefig(fig)
            page_fields.append(getattr(fig, "tirol_fields", []))
            plt.close(fig)
    values = {f"{rid}_notitie": text for rid, text in (notes or {}).items()}
    add_form_fields(path, page_fields, values)
    return path


def build_sheets(
    raw: dict | None = None,
    out_dir=OUT_DIR,
    csv_path: Path | None = CSV_PATH,
) -> list:
    raw = raw or Plan.load().raw
    recorded = read_recorded(csv_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("sheet_*.png"):  # page count changes with the pagination: no stale pages
        old.unlink()
    pages = build_pages(raw, recorded=recorded)
    written = []
    with PdfPages(out_dir / "measurement_sheets.pdf") as pdf:
        for i, (name, fig) in enumerate(pages):
            pdf.savefig(fig)
            png = out_dir / f"sheet_{i:02d}_{name}.png"
            fig.savefig(png, dpi=110)
            written.append(png)
            plt.close(fig)
    blank_pdf = write_blank_pdf(raw, out_dir / "measurement_sheets_blank.pdf")
    return [out_dir / "measurement_sheets.pdf", blank_pdf, *written]
