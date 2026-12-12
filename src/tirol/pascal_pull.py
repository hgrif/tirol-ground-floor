"""Pull edits back from the Pascal editor as `tirol op` commands (docs/pascal_plan.md §3; docs/tools/pascal_editor.md).

`tirol pascal <v> --pull` saves the editor's graph (`derived/<v>/pascal/edited/latest.json`, pascal_live.py) and
prints the edit commands that turn the variant into what was edited; `--apply` runs them through `tirol op`
(design/ops.py: owning part, checks, report) and shows `git diff --stat model/`.

The diff compares the graph we pushed (`pascal/pushed_scene.json`, saved by `--open`; the last export `scene.json`
as a fallback) with the edited one, node by node on the Pascal id (stable: derived from `metadata.tirol_id`), grouped
by `metadata.tirol_id`, in plan mm. Differences under ``TOL_MM`` / ``TOL_DEG`` are float noise.

| Pascal edit                                   | op                                                    |
|-----------------------------------------------|-------------------------------------------------------|
| item / cabinet run moved or turned            | `move-item <id> --dx --dy --drot`                     |
| run width changed                             | `resize-run <id> --w --anchor` (+ `move-item` for the rest) |
| one appliance module moved / resized          | `move-appliance <run> <role> --by [--w]`              |
| several modules moved (a swap)                | `move-appliance … --remove`, then `add-appliance … --offset` |
| appliance module deleted                      | `move-appliance <run> <role> --remove`                |
| wall moved (all segments by the same vector)  | `move-wall <id> --dx --dy` (review: may be structural) |
| door / window slid along its wall             | `move-opening <id> --dx --dy`                         |
| item deleted                                  | `remove-item <id>`                                    |
| new catalogue item (or a copy of one of ours) | `place <nearest library type> --x --y --rot` (review) |

Everything else (freehand walls, wall ends dragged alone, resized furniture, rooms / slabs, Pascal-only fields, ...)
is listed as *unmapped* and never applied. Paint (materials / colours) is not compared here: phase 4
(`tirol.pascal_paint.paint_ops`) adds those ops, so the two never double-report.
"""

from __future__ import annotations

import copy
import json
import math
import shlex
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from tirol.paths import outputs

TOL_MM = 5.0  # position / size differences below this are float noise
TOL_DEG = 0.5  # rotation differences below this are float noise
GENERIC_TOL = 1e-3  # other numeric fields (m, ratios)

# Fields that carry paint: left to phase 4 (pascal_paint.py) and never compared here, at any depth.
MATERIAL_KEYS = frozenset({
    "slots", "material", "materials", "materialId", "materialPreset", "color", "colour", "colors", "finish",
    "finishes", "texture", "textures", "paint", "frontMaterial", "carcassMaterial", "countertopMaterial",
})  # fmt: skip
# Bookkeeping fields that are not edits.
IGNORED_KEYS = frozenset({"id", "type", "name", "object", "children", "metadata", "collectionIds", "parentId"})
# Fields each node type maps (or reports) itself; other differing fields are listed as Pascal-only edits.
HANDLED = {
    "item": {"position", "rotation", "scale", "wallId", "wallT", "side"},
    "cabinet": {"position", "rotation", "width"},
    "cabinet-module": {"position", "width", "stack"},
    "wall": {"start", "end"},
    "door": {"position", "wallId"},
    "window": {"position", "wallId"},
}
STRUCTURAL_NOTE = "review: walls may be structural (engineer); joints are listed, not moved"


@dataclass
class Op:
    argv: list[str]  # as for `tirol op …` (ops.run takes it as is)
    why: str
    review: str | None = None  # a reason to look before applying

    def command(self) -> str:
        return "tirol op " + shlex.join(self.argv)


@dataclass
class PullDiff:
    variant: str
    ops: list[Op] = field(default_factory=list)
    unmapped: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.ops and not self.unmapped


# ---------------------------------------------------------------- small helpers


def _mm(v: float) -> float:
    """A rounded mm value (whole mm; edits finer than TOL_MM are noise anyway)."""
    return round(v) + 0


def _fmt(v: float) -> str:
    return str(_mm(v))


def _plan(pos) -> tuple[float, float]:
    """Pascal level [x, y, z] (m) -> plan (x, y) mm."""
    return pos[0] * 1000.0, -pos[2] * 1000.0


def _yaw_deg(node: dict) -> float:
    r = node.get("rotation", 0)
    return math.degrees(r[1] if isinstance(r, list) else r)


def _dangle(a: float, b: float) -> float:
    """b - a in degrees, in (-180, 180]."""
    d = (b - a) % 360.0
    return d - 360.0 if d > 180.0 else d


def _u(rot_deg: float) -> tuple[float, float]:
    a = math.radians(rot_deg)
    return math.cos(a), math.sin(a)


def _rot(v: tuple[float, float], deg: float) -> tuple[float, float]:
    c, s = _u(deg)
    return v[0] * c - v[1] * s, v[0] * s + v[1] * c


def _sub(a, b) -> tuple[float, float]:
    return a[0] - b[0], a[1] - b[1]


def _add(a, b) -> tuple[float, float]:
    return a[0] + b[0], a[1] + b[1]


def _dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _strip(obj):
    """Drop paint (MATERIAL_KEYS) at any depth: geometry and paint diffs stay separate."""
    if isinstance(obj, dict):
        return {k: _strip(v) for k, v in obj.items() if k not in MATERIAL_KEYS}
    if isinstance(obj, list):
        return [_strip(v) for v in obj]
    return obj


def _same(a, b, tol: float = GENERIC_TOL) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, int | float) and isinstance(b, int | float):
        return abs(a - b) <= tol
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k], tol) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y, tol) for x, y in zip(a, b, strict=True))
    return a == b


def _feature(feats: list[dict], role: str, nth: int) -> float | None:
    """Offset of the nth feature with this role in a run's exported `metadata.features`."""
    hits = [f["offset"] for f in feats if f.get("role") == role]
    return hits[nth] if len(hits) > nth else None


def _module_offset(nodes: dict, m: str, left, u) -> float:
    """Distance (mm) from a run's left end (plan mm) to a module's centre, along the run (unit vector u)."""
    b = nodes[m]
    parent = nodes[b["parentId"]]
    centre = _add(_plan(parent["position"]), _rot((b["position"][0] * 1000, 0.0), _yaw_deg(parent)))
    return _dot(_sub(centre, left), u)


def _tid(n: dict) -> str | None:
    return (n.get("metadata") or {}).get("tirol_id")


def _md(n: dict) -> dict:
    return n.get("metadata") or {}


def _part_args(n: dict) -> list[str]:
    """`--part <slot>` from `metadata.tirol_part` ("slot/part"); none for base nodes and the recipe's tweaks."""
    part = _md(n).get("tirol_part")
    if not part or "/" not in part:
        return []
    return ["--part", part.split("/")[0]]


def _label(n: dict) -> str:
    return _tid(n) or n.get("name") or n["id"]


# ---------------------------------------------------------------- the diff


class _Differ:
    def __init__(self, pushed: dict, edited: dict, variant: str) -> None:
        self.p = pushed["nodes"]
        self.e = edited["nodes"]
        self.v = variant
        self.out = PullDiff(variant)
        self.done: set[str] = set()  # pushed node ids fully handled by a group diff

    # -- output
    def op(self, argv: list[str], why: str, review: str | None = None) -> None:
        self.out.ops.append(Op(argv, why, review))

    def note(self, text: str) -> None:
        self.out.unmapped.append(text)

    # -- run
    def run(self) -> PullDiff:
        self.walls()
        self.openings()
        self.items()
        self.new_nodes()
        self.leftovers()
        order = {"move-wall": 0, "move-opening": 1, "resize-run": 2, "move-item": 3, "move-appliance": 4,
                 "add-appliance": 5, "remove-item": 6, "place": 7}  # fmt: skip
        self.out.ops.sort(key=lambda o: order.get(o.argv[0], 9))
        return self.out

    # -- walls
    def walls(self) -> None:
        groups: dict[str, list[str]] = {}
        for nid, n in self.p.items():
            if n["type"] == "wall" and _tid(n):
                groups.setdefault(_tid(n), []).append(nid)
        for wid, ids in groups.items():
            self.done |= set(ids)
            gone = [i for i in ids if i not in self.e]
            if gone:
                self.note(f"wall {wid}: segment(s) {', '.join(gone)} deleted in Pascal — no op removes a wall; "
                          "edit its part by hand (structural walls need the engineer)")  # fmt: skip
                continue
            deltas, odd = [], []
            for i in ids:
                a, b = self.p[i], self.e[i]
                ds = _sub(_plan([b["start"][0], 0, b["start"][1]]), _plan([a["start"][0], 0, a["start"][1]]))
                de = _sub(_plan([b["end"][0], 0, b["end"][1]]), _plan([a["end"][0], 0, a["end"][1]]))
                if math.dist(ds, de) > TOL_MM:
                    odd.append((i, ds, de))
                deltas.append(ds)
                for k in ("thickness", "height"):
                    if k in a and k in b and abs(a[k] - b[k]) * 1000 > TOL_MM:
                        self.note(f"wall {wid}: {k} {a[k] * 1000:.0f} -> {b[k] * 1000:.0f} mm — no op for this; "
                                  "edit the wall in its part by hand")  # fmt: skip
            if odd:
                for i, ds, de in odd:
                    moved = [s for s, d in (("start", ds), ("end", de)) if math.hypot(*d) > TOL_MM]
                    self.note(f"wall {wid} ({i}): {' and '.join(moved)} dragged on its own "
                              f"(start {_fmt(ds[0])},{_fmt(ds[1])} / end {_fmt(de[0])},{_fmt(de[1])} mm) — "
                              "a reshaped wall is not mapped; if it only followed a moved neighbour, "
                              "`move-wall` lists that joint to check")  # fmt: skip
                continue
            d0 = deltas[0]
            if any(math.dist(d, d0) > TOL_MM for d in deltas):
                self.note(f"wall {wid}: its segments moved by different amounts — not mapped")
                continue
            if math.hypot(*d0) > TOL_MM:
                argv = ["move-wall", self.v, wid]
                if abs(d0[0]) > TOL_MM / 2:
                    argv += ["--dx", _fmt(d0[0])]
                if abs(d0[1]) > TOL_MM / 2:
                    argv += ["--dy", _fmt(d0[1])]
                self.op(argv + _part_args(self.p[ids[0]]), f"wall {wid} moved", STRUCTURAL_NOTE)

    # -- openings
    def _wall_dir(self, wall_id: str) -> tuple[float, float] | None:
        w = self.p.get(wall_id)
        if not w:
            return None
        s, e = _plan([w["start"][0], 0, w["start"][1]]), _plan([w["end"][0], 0, w["end"][1]])
        L = math.dist(s, e)
        return ((e[0] - s[0]) / L, (e[1] - s[1]) / L) if L else None

    def openings(self) -> None:
        for nid, a in self.p.items():
            if a["type"] not in ("door", "window") or not _tid(a):
                continue
            self.done.add(nid)
            oid = _tid(a)
            b = self.e.get(nid)
            if b is None:
                self.note(f"{a['type']} {oid}: deleted in Pascal — no op removes an opening; edit its part by hand")
                continue
            if b.get("wallId") != a.get("wallId"):
                self.note(f"{a['type']} {oid}: moved to another wall ({a.get('wallId')} -> {b.get('wallId')}) — "
                          "not mapped")  # fmt: skip
                continue
            along = (b["position"][0] - a["position"][0]) * 1000
            if abs(along) > TOL_MM:
                u = self._wall_dir(a["wallId"])
                if u is None:
                    self.note(f"{a['type']} {oid}: slid {along:.0f} mm along its wall — wall direction unknown")
                else:
                    dx, dy = u[0] * along, u[1] * along
                    argv = ["move-opening", self.v, oid]
                    if abs(dx) > TOL_MM / 2:
                        argv += ["--dx", _fmt(dx)]
                    if abs(dy) > TOL_MM / 2:
                        argv += ["--dy", _fmt(dy)]
                    self.op(argv + _part_args(a), f"{a['type']} {oid} slid {along:.0f} mm along its wall")
            for k, what in (("width", "width"), ("height", "height")):
                if k in a and k in b and abs(a[k] - b[k]) * 1000 > TOL_MM:
                    self.note(f"{a['type']} {oid}: {what} {a[k] * 1000:.0f} -> {b[k] * 1000:.0f} mm — set its "
                              "x_range / y_range / height with `tirol op move-opening` by hand")  # fmt: skip
            if abs(a["position"][1] - b["position"][1]) * 1000 > TOL_MM and not (
                "height" in a and abs(a["height"] - b["height"]) * 1000 > TOL_MM
            ):
                self.note(f"{a['type']} {oid}: sill moved {1000 * (b['position'][1] - a['position'][1]):.0f} mm — "
                          "not mapped")  # fmt: skip

    # -- items and cabinet runs
    def items(self) -> None:
        groups: dict[str, list[str]] = {}
        for nid, n in self.p.items():
            if n["type"] in ("item", "cabinet") and _tid(n):
                groups.setdefault(_tid(n), []).append(nid)
        for iid, ids in groups.items():
            self.done |= set(ids)
            if any(self.p[i]["type"] == "cabinet" for i in ids):
                self.cabinet(iid, ids)
            else:
                self.item(iid, ids)

    def _item_ref(self, nodes: dict, nid: str) -> tuple[tuple[float, float], float] | None:
        """(item centre plan mm, plan rotation deg) from an item node, None when it cannot be told."""
        n = nodes[nid]
        md = _md(n)
        parent = nodes.get(n.get("parentId") or "")
        if parent and parent["type"] == "wall":  # wall-hosted: wall-local [along, bottom, face]
            s = _plan([parent["start"][0], 0, parent["start"][1]])
            e = _plan([parent["end"][0], 0, parent["end"][1]])
            L = math.dist(s, e) or 1.0
            t = n["position"][0] * 1000 / L
            return (s[0] + (e[0] - s[0]) * t, s[1] + (e[1] - s[1]) * t), 0.0
        c, r = _plan(n["position"]), _yaw_deg(n)
        if md.get("part") == "main" and md.get("footprint_mm"):  # L sofa: main leg sits back from the centre
            fp = md["footprint_mm"]
            off = _rot((0.0, fp["d"] / 2 - fp.get("leg", fp["d"]) / 2), r)
            c = _sub(c, off)
        return c, r

    def item(self, iid: str, ids: list[str]) -> None:
        main = [i for i in ids if "seat" not in _md(self.p[i]) and _md(self.p[i]).get("part") != "return"]
        ref = main[0] if main else ids[0]
        a = self.p[ref]
        if ref not in self.e:
            self.op(["remove-item", self.v, iid] + _part_args(a), f"{iid} deleted in Pascal")
            left = [i for i in ids if i in self.e and i != ref]
            if left:
                self.note(f"{iid}: removed, but {len(left)} of its other nodes are still in Pascal ({left[0]} …)")
            return
        b = self.e[ref]
        pa, pb = self.p.get(a.get("parentId") or ""), self.e.get(b.get("parentId") or "")
        if (pa or {}).get("type") == "wall":
            if a.get("parentId") != b.get("parentId"):
                self.note(f"{iid}: re-hung on another wall ({a.get('parentId')} -> {b.get('parentId')}) — not mapped; "
                          "`tirol op move-item` by hand")  # fmt: skip
                return
            if pb is None or pb.get("type") != "wall":
                self.note(f"{iid}: host wall {a.get('parentId')} deleted in Pascal — not mapped; "
                          "`tirol op move-item` / `remove-item` by hand")  # fmt: skip
                return
        (c0, r0), (c1, r1) = self._item_ref(self.p, ref), self._item_ref(self.e, ref)
        d, dr = _sub(c1, c0), _dangle(r0, r1)
        if (pa or {}).get("type") == "wall":
            dr = 0.0
            if not _same(a.get("rotation"), b.get("rotation"), 0.01) or a.get("side") != b.get("side"):
                self.note(f"{iid}: turned to the other face of its wall — not mapped")
        dz = (b["position"][1] - a["position"][1]) * 1000  # node y = bottom (z0) for floor and wall items alike
        self._move(iid, a, d, dr, dz=dz)
        self._scale(iid, a, b)
        # the item's other nodes (L sofa return leg, generated dining chairs) should follow rigidly
        for i in ids:
            if i == ref:
                continue
            n = self.p[i]
            if i not in self.e:
                what = "generated chair" if "seat" in _md(n) else "node"
                self.note(
                    f"{iid}: {what} {i} deleted in Pascal — not mapped"
                    + (" (chairs are laid out around the table on every export)" if "seat" in _md(n) else "")
                )
                continue
            want = _add(c1, _rot(_sub(_plan(n["position"]), c0), dr))
            got = _plan(self.e[i]["position"])
            if math.dist(want, got) > TOL_MM or abs(_dangle(_yaw_deg(n) + dr, _yaw_deg(self.e[i]))) > TOL_DEG:
                what = "generated chair" if "seat" in _md(n) else f"{_md(n).get('part', 'node')} part"
                self.note(
                    f"{iid}: {what} {i} moved on its own ({math.dist(want, got):.0f} mm) — not mapped"
                    + (" (chairs are laid out around the table on every export)" if "seat" in _md(n) else "")
                )

    def _move(self, iid: str, a: dict, d: tuple[float, float], dr: float, why: str = "", dz: float = 0.0) -> None:
        argv = ["move-item", self.v, iid]
        if abs(d[0]) > TOL_MM / 2 and math.hypot(*d) > TOL_MM:
            argv += ["--dx", _fmt(d[0])]
        if abs(d[1]) > TOL_MM / 2 and math.hypot(*d) > TOL_MM:
            argv += ["--dy", _fmt(d[1])]
        if abs(dr) > TOL_DEG:
            argv += ["--drot", f"{round(dr, 1):g}"]
        if abs(dz) > TOL_MM:
            argv += ["--dz", _fmt(dz)]
        if len(argv) > 3:
            what = [f"moved {math.hypot(*d):.0f} mm"] if "--dx" in argv or "--dy" in argv else []
            what += [f"turned {dr:.1f}°"] if abs(dr) > TOL_DEG else []
            what += [f"{'raised' if dz > 0 else 'lowered'} {abs(dz):.0f} mm"] if abs(dz) > TOL_MM else []
            self.op(argv + _part_args(a), why or f"{iid} {', '.join(what)}")

    def _scale(self, iid: str, a: dict, b: dict) -> None:
        sa, sb = a.get("scale"), b.get("scale")
        dims = (a.get("asset") or {}).get("dimensions")
        if not (sa and sb and dims) or _same(sa, sb, 1e-4):
            return
        old = [dims[k] * sa[k] * 1000 for k in range(3)]
        new = [dims[k] * sb[k] * 1000 for k in range(3)]
        if max(abs(x - y) for x, y in zip(old, new, strict=True)) > TOL_MM:
            self.note(f"{iid}: resized in Pascal to w {new[0]:.0f} × d {new[2]:.0f} × h {new[1]:.0f} mm "
                      f"(was {old[0]:.0f} × {old[2]:.0f} × {old[1]:.0f}) — no op resizes furniture; set w/d/h in "
                      "its part by hand")  # fmt: skip

    def _run_ends(self, nodes: dict, ids: list[str]) -> tuple[tuple, tuple, float, float] | None:
        """(left end, right end, rotation, width) in plan mm of a run's front row (its run parts in order)."""
        front = [i for i in ids if i in nodes and "back_mm" not in _md(self.p.get(i, nodes[i]))]
        front.sort(key=lambda i: _md(self.p.get(i, nodes[i])).get("run_part", 1))
        if not front:
            return None
        first, last = nodes[front[0]], nodes[front[-1]]
        r = _yaw_deg(first)
        u = _u(r)
        w1, wl = first["width"] * 500, last["width"] * 500
        left = _sub(_plan(first["position"]), (u[0] * w1, u[1] * w1))
        right = _add(_plan(last["position"]), (u[0] * wl, u[1] * wl))
        return left, right, r, sum(nodes[i]["width"] for i in front) * 1000

    def cabinet(self, iid: str, ids: list[str]) -> None:
        from tirol.design.kitchen import RUN_TIERS
        from tirol.design.library import LIBRARY

        runs = [i for i in ids if self.p[i]["type"] == "cabinet"]
        front = [i for i in runs if "back_mm" not in _md(self.p[i])]
        a = self.p[front[0]] if front else self.p[runs[0]]
        modules = [m for m, n in self.p.items() if n["type"] == "cabinet-module" and n.get("parentId") in runs]
        self.done |= set(modules)
        if not any(i in self.e for i in front):
            self.op(["remove-item", self.v, iid] + _part_args(a), f"{iid} deleted in Pascal")
            if any(i in self.e for i in runs):
                self.note(f"{iid}: removed, but some of its back runs are still in Pascal")
            return
        if any(i not in self.e for i in front):
            self.note(f"{iid}: one of its run parts was deleted in Pascal — not mapped")
            return
        ends0, ends1 = self._run_ends(self.p, runs), self._run_ends(self.e, runs)
        (l0, rr0, r0, w0), (l1, rr1, r1, w1) = ends0, ends1
        key = _md(a).get("tirol_type")
        c0, c1 = ((l0[0] + rr0[0]) / 2, (l0[1] + rr0[1]) / 2), ((l1[0] + rr1[0]) / 2, (l1[1] + rr1[1]) / 2)
        dr = _dangle(r0, r1)
        feat_shift = 0.0
        resized = abs(w1 - w0) > TOL_MM
        if resized and not (key in LIBRARY and LIBRARY[key].resizable):
            self.note(f"{iid}: width {w0:.0f} -> {w1:.0f} mm, but {key} is not resizable — not mapped")
            resized = False
        if resized:
            if math.dist(l0, l1) <= TOL_MM:
                anchor = "left"
            elif math.dist(rr0, rr1) <= TOL_MM:
                anchor = "right"
            else:
                anchor = "centre"
            self.op(["resize-run", self.v, iid, "--w", _fmt(w1), "--anchor", anchor] + _part_args(a),
                    f"{iid} width {w0:.0f} -> {w1:.0f} mm in Pascal")  # fmt: skip
            u = _u(r0)
            shift = {"left": (w1 - w0) / 2, "right": -(w1 - w0) / 2, "centre": 0.0}[anchor]
            c0 = _add(c0, (u[0] * shift, u[1] * shift))  # where resize-run leaves the centre
            feat_shift = {"left": 0.0, "right": w1 - w0, "centre": (w1 - w0) / 2}[anchor]
        self._move(iid, a, _sub(c1, c0), dr)
        # back runs (two-sided island) and further run parts should follow the front row rigidly
        if not resized:
            for i in runs:
                if i == front[0] or i not in self.e:
                    if i not in self.e:
                        self.note(f"{iid}: run {i} deleted in Pascal — not mapped")
                    continue
                want = _add(c1, _rot(_sub(_plan(self.p[i]["position"]), c0), dr))
                got = _plan(self.e[i]["position"])
                if math.dist(want, got) > TOL_MM:
                    self.note(f"{iid}: run {i} did not follow the front row ({math.dist(want, got):.0f} mm off) — "
                              "the op moves the whole item with its front row")  # fmt: skip
                if i not in front and abs(self.p[i]["width"] - self.e[i]["width"]) * 1000 > TOL_MM:
                    self.note(f"{iid}: back run {i} width changed — not mapped (edit back_cabinets by hand)")
        for k in ("depth", "carcassHeight"):
            if any(abs(self.p[i].get(k, 0) - self.e[i].get(k, 0)) * 1000 > TOL_MM for i in runs if i in self.e):
                self.note(f"{iid}: {k} changed in Pascal — not mapped (set the item's d / h by hand: "
                          "h = plinth + carcass (+ worktop))")  # fmt: skip
        if key in RUN_TIERS:  # single units / boxes: their one module is the item itself
            self.modules(iid, a, runs, modules, l0, r0, l1, r1, feat_shift, resized)

    def modules(self, iid, a, runs, modules, left0, r0, left1, r1, feat_shift, resized) -> None:
        """Appliance modules of a run's front row: moved / swapped / resized / deleted -> move-appliance."""
        seen: dict[str, int] = {}
        deletes: list[tuple[str, int]] = []
        moves: list[tuple] = []
        feats = _md(a).get("features") or []
        u0, u1 = _u(r0), _u(r1)
        front = [m for m in modules if "part" not in _md(self.p[m])]
        for m in sorted(front, key=lambda m: _md(self.p[m]).get("module", 0)):
            md = _md(self.p[m])
            roles = md.get("roles") or []
            nth = {r: seen.get(r, 0) for r in roles}
            for r in roles:
                seen[r] = seen.get(r, 0) + 1
            b = self.e.get(m)
            if b is None:
                for r in roles:
                    deletes.append((r, nth[r]))
                continue
            types0 = [c.get("type") for c in self.p[m].get("stack", [])]
            types1 = [c.get("type") for c in b.get("stack", [])]
            if types0 != types1:
                self.note(f"{iid}: module {md.get('module', 0) + 1} changed from {'+'.join(types0)} to "
                          f"{'+'.join(types1)} — not mapped; `tirol op add-appliance` / `move-appliance --remove` "
                          "by hand")  # fmt: skip
            elif not _same(_strip(self.p[m].get("stack")), _strip(b.get("stack")), GENERIC_TOL):
                self.note(f"{iid}: module {md.get('module', 0) + 1} compartments edited (drawers, shelves, …) — "
                          "Pascal-only, not mapped")  # fmt: skip
            if not roles:
                continue
            if b.get("parentId") not in runs:
                self.note(f"{iid}: {'+'.join(roles)} module moved to another run ({b.get('parentId')}) — not mapped")
                continue
            # module centre from the run's left end, from the geometry: metadata is as exported, and after an applied
            # pull the baseline is the edited graph, whose metadata no longer matches its positions
            offset0 = _module_offset(self.p, m, left0, u0) + feat_shift
            offset1 = _module_offset(self.e, m, left1, u1)
            by = offset1 - offset0
            new_w = b["width"] * 1000
            argv_w = ["--w", _fmt(new_w)] if abs(new_w - self.p[m]["width"] * 1000) > TOL_MM else []
            if abs(by) > TOL_MM or argv_w:
                # requested feature offset = laid-out module centre + how far the layout had pushed it (at export)
                push = {r: f - (md["x0_mm"] + md["w_mm"] / 2) for r in roles
                        if (f := _feature(feats, r, nth[r])) is not None}  # fmt: skip
                moves.append((roles, nth, by if abs(by) > TOL_MM else 0.0, argv_w, new_w, offset1, push))
        # emit same-role deletions in descending --nth order so earlier removals do not shift later indices
        for r, idx in sorted(deletes, key=lambda x: -x[1]):
            self.op(["move-appliance", self.v, iid, r, "--remove"]
                    + (["--nth", str(idx)] if idx else []) + _part_args(a),
                    f"{iid}: {r} module deleted in Pascal")  # fmt: skip
        deleted_by_role: dict[str, list[int]] = {}
        for r, idx in deletes:
            deleted_by_role.setdefault(r, []).append(idx)

        def adj_nth(role: str, orig_idx: int) -> int:
            return orig_idx - sum(1 for d_idx in deleted_by_role.get(role, ()) if d_idx < orig_idx)

        if resized and moves and not any(m[3] for m in moves) and max(m[2] for m in moves) - min(m[2] for m in moves) \
                <= TOL_MM:  # fmt: skip
            self.note(f"{iid}: after the resize every module shifted by the same {moves[0][2]:.0f} mm — taken as the "
                      "run re-flowing, not as appliance moves (the appliances keep their offsets from the anchor end)")  # fmt: skip
            moves = []
        if len(moves) == 1:
            roles, nth, by, argv_w, new_w, _o, _p = moves[0]
            for r in roles:
                idx = adj_nth(r, nth[r])
                self.op(["move-appliance", self.v, iid, r, "--by", _fmt(by), *argv_w]
                        + (["--nth", str(idx)] if idx else []) + _part_args(a),
                        f"{iid}: {r} module moved {by:.0f} mm" + (f", now {new_w:.0f} wide" if argv_w else ""))  # fmt: skip
        elif moves:  # several modules moved (a swap): one by one they would collide, so take them out, then re-add
            swap_removes = [(r, adj_nth(r, nth[r])) for roles, nth, *_ in moves for r in roles]
            for r, idx in sorted(swap_removes, key=lambda x: -x[1]):
                self.op(["move-appliance", self.v, iid, r, "--remove"]
                        + (["--nth", str(idx)] if idx else []) + _part_args(a),
                        f"{iid}: {r} module moved together with others (swap): taken out first")  # fmt: skip
            present = {
                r: seen[r] - len(deleted_by_role.get(r, ())) - sum(1 for sr, _ in swap_removes if sr == r) for r in seen
            }
            for roles, _nth, by, argv_w, _nw, offset1, push in moves:
                for r in roles:
                    extra = ["--allow-second"] if present.get(r, 0) > 0 else []
                    present[r] = present.get(r, 0) + 1
                    self.op(["add-appliance", self.v, iid, r, "--offset", _fmt(offset1 + push.get(r, 0.0)), *argv_w]
                            + extra + _part_args(a), f"{iid}: {r} back in at its new place ({by:+.0f} mm)",
                            "review: re-added, so extra feature fields (e.g. depth) are reset")  # fmt: skip
        new = [i for i, n in self.e.items() if n["type"] == "cabinet-module" and i not in self.p
               and n.get("parentId") in runs]  # fmt: skip
        for i in new:
            self.note(f"{iid}: new module {i} in Pascal — not mapped; `tirol op add-appliance` if it is an appliance")

    # -- nodes that are new in Pascal
    def new_nodes(self) -> None:
        from tirol.design.library import LIBRARY

        for nid, n in self.e.items():
            if nid in self.p:
                continue
            parent = self.e.get(n.get("parentId") or "")
            if parent is not None and parent["id"] not in self.p and n["type"] in ("cabinet-module", "door", "window"):
                continue  # part of a new run / wall: reported with it
            tid = _tid(n)
            if n["type"] == "item":
                if parent is not None and parent["type"] == "wall":
                    self.note(f"new wall-hung item {n.get('name') or nid} on {parent['id']} — not mapped; "
                              "`tirol op place` by hand")  # fmt: skip
                    continue
                key = _md(n).get("tirol_type") if tid else None
                key = key if key in LIBRARY else nearest_library_type(n)
                if key is None:
                    self.note(f"new item {n.get('name') or nid} ({(n.get('asset') or {}).get('id')}): no matching "
                              "library type — not mapped")  # fmt: skip
                    continue
                x, y = _plan(n["position"])
                argv = [
                    "place",
                    self.v,
                    key,
                    "--x",
                    _fmt(x),
                    "--y",
                    _fmt(y),
                    "--rot",
                    f"{round(_yaw_deg(n) % 360, 1):g}",
                ]
                dims = _dims(n)
                lib = LIBRARY[key]
                if dims and abs(dims[0] - lib.w) > 20:
                    argv += ["--w", _fmt(dims[0])]
                if dims and abs(dims[2] - lib.d) > 20:
                    argv += ["--d", _fmt(dims[2])]
                what = f"copy of {tid}" if tid else f"new catalogue item {(n.get('asset') or {}).get('id')}"
                self.op(argv, f"{what} in Pascal", "review: nearest library type, check type / size / slot")
            elif n["type"] == "cabinet":
                key = {"base": "kitchen_run", "tall": "kitchen_run_tall", "wall": "wall_cabinets"}.get(
                    n.get("runTier", "base"), "kitchen_run"
                )
                if tid:
                    key = _md(n).get("tirol_type") or key
                x, y = _plan(n["position"])
                self.op(["place", self.v, key, "--x", _fmt(x), "--y", _fmt(y),
                         "--rot", f"{round(_yaw_deg(n) % 360, 1):g}", "--w", _fmt(n["width"] * 1000)],
                        f"new cabinet run in Pascal{f' (copy of {tid})' if tid else ''}",
                        "review: appliances are not copied; add them with `tirol op add-appliance`")  # fmt: skip
            elif n["type"] == "wall":
                s, e = _plan([n["start"][0], 0, n["start"][1]]), _plan([n["end"][0], 0, n["end"][1]])
                kids = [c for c in self.e.values() if c.get("parentId") == nid and c["type"] in ("door", "window")]
                self.note(f"new wall {nid} drawn in Pascal: centreline {_fmt(s[0])},{_fmt(s[1])} -> "
                          f"{_fmt(e[0])},{_fmt(e[1])}, {n.get('thickness', 0) * 1000:.0f} thick"
                          + (f", with {len(kids)} opening(s)" if kids else "")
                          + " — not applied; `tirol op add-wall` (face path + grow side) after review")  # fmt: skip
            elif n["type"] in ("door", "window"):
                host = self.p.get(n.get("wallId") or "")
                self.note(f"new {n['type']} {nid} in wall {_tid(host) if host else n.get('wallId')} — not applied; "
                          "`tirol op add-opening` after review")  # fmt: skip
            elif n["type"] == "cabinet-module":
                continue  # reported per run (modules)
            else:
                self.note(f"new {n['type']} {nid} in Pascal — Pascal-only, not mapped")

    # -- everything else that changed
    def leftovers(self) -> None:
        for nid, a in self.p.items():
            b = self.e.get(nid)
            handled = HANDLED.get(a["type"], set())
            if b is None:
                if nid not in self.done:
                    self.note(f"{a['type']} {nid} ({_label(a)}) deleted in Pascal — not mapped")
                continue
            ka, kb = _strip(a), _strip(b)
            changed = sorted(
                k for k in ka.keys() | kb.keys()
                if k not in IGNORED_KEYS and k not in handled
                and not (a["type"] == "zone" and k == "floor" and not ka.get(k) and not kb.get(k))
                and not (k in ka and k in kb and _same(ka[k], kb[k]))
                and not (a["type"] == "wall" and k in ("thickness", "height"))
                and not (a["type"] in ("door", "window") and k in ("width", "height"))
                and not (a["type"] == "cabinet" and k in ("depth", "carcassHeight"))
            )  # fmt: skip
            if changed:
                what = {"zone": "room", "slab": "floor slab", "ceiling": "ceiling"}.get(a["type"], a["type"])
                self.note(f"{what} {_label(a)} ({nid}): {', '.join(changed)} changed in Pascal — not mapped")


def diff(pushed: dict, edited: dict, variant: str, paint: bool = True) -> PullDiff:
    """The op list that turns the pushed graph into the edited one, plus the edits that have no op."""
    out = _Differ(pushed, edited, variant).run()
    if paint:
        from tirol.pascal_paint import paint_ops  # paint / material / colour ops (phase 4)

        ops, notes = paint_ops(pushed, edited, variant)
        out.ops += [Op(list(o), "paint edited in Pascal") for o in ops]
        out.unmapped += list(notes)
    return out


# ---------------------------------------------------------------- nearest library type for a new catalogue item


def _dims(n: dict) -> list[float] | None:
    asset = n.get("asset") or {}
    dims, scale = asset.get("dimensions"), n.get("scale") or [1, 1, 1]
    return [dims[k] * scale[k] * 1000 for k in range(3)] if dims else None


def nearest_library_type(n: dict) -> str | None:
    """The library key for a Pascal catalogue (or own-model) item: among the keys our export maps to that catalogue
    id, the one whose w x d is closest to the node's size."""
    from tirol.design.library import LIBRARY
    from tirol.pascal import ITEM_MAP, OWN_GLBS, WALL_GLBS, slug

    cat = (n.get("asset") or {}).get("id") or ""
    own = {f"tirol-{slug(k)}": k for k in (*OWN_GLBS, *WALL_GLBS)}
    if cat in own:
        return own[cat]
    keys = [k for k, c in ITEM_MAP.items() if c == cat and k in LIBRARY]
    if not keys:
        return None
    dims = _dims(n)
    if not dims:
        return keys[0]
    return min(keys, key=lambda k: abs(LIBRARY[k].w - dims[0]) + abs(LIBRARY[k].d - dims[2]))


# ---------------------------------------------------------------- files, CLI


def pushed_graph(name: str) -> tuple[dict, Path]:
    """The graph last sent to the editor (`pushed_scene.json`), else the last export (`scene.json`)."""
    out = outputs(name)
    for p in (out.pascal_pushed_scene, out.pascal_scene):
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8")), p
    raise FileNotFoundError(f"nothing pushed for {name}: run `tirol pascal {name} --open` first")


def edited_graph(name: str) -> tuple[dict, Path]:
    p = outputs(name).pascal_edited_dir / "latest.json"
    if not p.exists():
        raise FileNotFoundError(f"no {p}: run `tirol pascal {name} --pull` with the editor running")
    return json.loads(p.read_text(encoding="utf-8")), p


def print_diff(d: PullDiff) -> None:
    if d.empty:
        print(f"pull {d.variant}: no edits")
        return
    print(f"pull {d.variant}: {len(d.ops)} op(s)")
    for o in d.ops:
        print(f"  {o.command()}")
        print(f"      # {o.why}" + (f" — {o.review}" if o.review else ""))
    if d.unmapped:
        print(f"unmapped ({len(d.unmapped)}, never applied):")
        for u in d.unmapped:
            print(f"  - {u}")


def apply(d: PullDiff, root: Path | None = None) -> list[Op]:
    """Run every op through `tirol op` (each validates, writes the owning file, re-runs the checks). Returns the ops
    that were rejected."""
    from tirol.design.ops import OpError
    from tirol.design.ops import run as op_run
    from tirol.design.parts import CompositionError

    failed = []
    for o in d.ops:
        print(f"\n$ {o.command()}")
        try:
            rc = op_run(list(o.argv), root=root) if root is not None else op_run(list(o.argv))
        except (OpError, CompositionError, FileNotFoundError, SystemExit) as e:
            print(f"op: {e}")
            rc = 2
        if rc == 2:
            failed.append(o)
    return failed


def git_diff_stat(root: Path) -> str:
    r = subprocess.run(["git", "diff", "--stat", "--", "model/"], cwd=root, capture_output=True, text=True,
                       check=False)  # fmt: skip
    return r.stdout.strip() or "(no changes under model/)"


def pull_ops(name: str, do_apply: bool = False, fetch: bool = True) -> int:
    """`tirol pascal <name> --pull [--apply] [--no-fetch]`: fetch (pascal_live.pull), diff, print; --apply runs them."""
    from tirol.plan import ROOT

    if fetch:
        from tirol.pascal_live import pull

        pull(name)
    pushed, ppath = pushed_graph(name)
    edited, _epath = edited_graph(name)
    if ppath.name != "pushed_scene.json":
        print(
            f"pull {name}: no pushed_scene.json (pushed before phase 3?); comparing with the last export {ppath.name}"
        )
    d = diff(pushed, edited, name)
    print_diff(d)
    if not do_apply:
        if d.ops:
            print(f"dry run: `tirol pascal {name} --pull --apply` applies the ops above")
        return 0
    if not d.ops:
        if d.unmapped:
            print(f"warning: {len(d.unmapped)} unmapped edit(s) were not applied; baseline unchanged")
        return 0
    failed = apply(d)
    base = outputs(name).pascal_pushed_scene
    if failed:
        print(
            f"\npull {name}: applied {len(d.ops) - len(failed)} of {len(d.ops)} op(s); "
            f"baseline NOT updated ({len(failed)} rejected)"
        )
        for o in failed:
            print(f"  rejected (run by hand once fixed): {o.command()}")
        if d.unmapped:
            print(f"warning: {len(d.unmapped)} unmapped edit(s) were also not applied (see above)")
    else:
        # the edits are in the variant now: diff later pulls against this graph, so the same edit is not applied twice
        base.parent.mkdir(parents=True, exist_ok=True)
        base.write_text(json.dumps(copy.deepcopy(edited), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\npull {name}: applied {len(d.ops)} of {len(d.ops)} op(s); baseline -> {base.name}")
        if d.unmapped:
            print(
                f"warning: {len(d.unmapped)} unmapped edit(s) were NOT applied (see above) and will not appear in "
                "later pulls; apply them by hand if wanted"
            )
    print(git_diff_stat(ROOT))
    print(f"next: `tirol pascal {name} --open` pushes the updated variant back (re-export)")
    return 1 if failed else 0


__all__ = ["Op", "PullDiff", "apply", "diff", "nearest_library_type", "print_diff", "pull_ops"]
