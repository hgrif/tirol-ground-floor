"""Kitchen model: the one place that turns a kitchen item into concrete cabinet modules, plus the kitchen rules.

A variant describes a kitchen compactly: a resizable run / island / tall run (library item) with ``features``
(``{role, offset[, depth, w]}``). :func:`expand` lays that out **once** into modules (``{x0, w, roles}`` in mm from
the item's local left end), back-side rows for two-sided islands, and the front-row depth. The result is written
to ``geometry.json`` (item key ``kitchen``) and every exporter draws from it - Pascal cabinet runs, Blender door
seams and ovens, the plan PNG - instead of re-deriving its own layout.

Appliance sizes live in :data:`APPLIANCES` (IKEA METOD 60/80 grid); a feature may override the width (``w``), e.g. a
700 fridge column. Kitchen ergonomics live in :data:`RULES`, each with its source, and the checks read them there.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tirol.design.apply import PlacedItem


# --------------------------------------------------------------------------------------------- appliances
@dataclass(frozen=True)
class Appliance:
    role: str
    label: str
    w: float  # module width (mm)
    tiers: tuple[str, ...]  # run tiers it can sit in: base (under the worktop) / tall (column)
    h: float | None = None  # appliance height (mm) where it matters for the build-up (ovens)
    door: float = 0  # front clearance (mm) of an open door / drawer, for checks and plan symbols
    note: str = ""


# fmt: off
APPLIANCES: dict[str, Appliance] = {a.role: a for a in [
    Appliance("sink", "Sink", 800, ("base",), note="80 cm sink base; the bowl itself ~540 wide."),
    Appliance("hob", "Induction hob", 800, ("base",), note="76-80 cm induction hob on an 80 base (or a 60 oven base)."),
    Appliance("dishwasher", "Dishwasher", 600, ("base",), door=600, note="Fully integrated 60; door opens ~600."),
    Appliance("oven", "Oven", 600, ("base", "tall"), h=595, door=500, note="60 cm built-in oven (59.5 high)."),
    Appliance("oven_compact", "Compact oven", 600, ("base", "tall"), h=455, door=400,
              note="45 cm compact combi-microwave."),
    Appliance("fridge", "Fridge", 600, ("tall",), door=600, note="Integrated fridge in a 60 column (178 niche)."),
    Appliance("freezer", "Freezer", 600, ("tall",), door=600, note="Integrated freezer in a 60 column (178 niche)."),
]}
# fmt: on

# library item -> run tier ("base" under a worktop, "tall" columns, "wall" hung)
RUN_TIERS = {
    "kitchen_run": "base",
    "kitchen_island": "base",
    "kitchen_peninsula": "base",
    "kitchen_counter_through_wall": "base",
    "kitchen_run_tall": "tall",
    "wall_cabinets": "wall",
}
# single-unit library items -> (tier, role): one module filling the item
SINGLE_UNITS = {
    "sink_unit": ("base", "sink"),
    "hob_unit": ("base", "hob"),
    "dishwasher": ("base", "dishwasher"),
    "oven_column": ("tall", "oven"),
    "fridge_tall": ("tall", "fridge"),
}
FREESTANDING_RUNS = {"kitchen_island", "kitchen_peninsula", "kitchen_counter_through_wall"}

MODULE_W = 600.0  # target width of filler modules (METOD grid)
FILLER_MIN = 150.0  # mm: a smaller leftover gap widens its neighbour instead of becoming a module
BASE_DEPTH = 600.0  # mm: carcass depth of a freestanding counter's cook-side row (the rest is worktop overhang)
MIN_FRONT_DEPTH = 300.0


def roles_for(tier: str) -> dict[str, tuple[float, str]]:
    """``role -> (module width, label)`` of the appliances that fit a tier."""
    return {r: (a.w, a.label) for r, a in APPLIANCES.items() if tier in a.tiers}


def module_label(tier: str, roles: list[str]) -> str:
    if roles:
        return " + ".join(APPLIANCES[r].label for r in roles)
    return {"base": "Drawer base", "tall": "Tall larder", "wall": "Wall cabinet"}[tier]


Feat = tuple  # (role, offset) or (role, offset, w | None)


def layout_modules(width: float, features: list[Feat], tier: str) -> list[dict]:
    """Split a run of ``width`` mm into modules: one per feature group (roles at the same offset share a module),
    centred on its offset where it fits, and ~600 filler modules in between. Returns ``{x0, w, roles}`` in mm from
    the run's local left end; the modules tile the run exactly."""
    table = roles_for(tier)
    groups: dict[float, list[tuple[str, float]]] = {}
    for f in sorted(features, key=lambda f: f[1]):
        role, off = f[0], f[1]
        w_override = f[2] if len(f) > 2 else None
        if role in table:
            groups.setdefault(off, []).append((role, w_override or table[role][0]))
    placed, end = [], 0.0
    for off, rw in sorted(groups.items()):
        roles = [r for r, _ in rw]
        ovens = [w for r, w in rw if r in ("oven", "oven_compact")]
        # a hob over a built-under oven sits on the oven's 600 unit (the hob glass may span the neighbours)
        w = max(ovens or [w for _, w in rw])
        x0 = min(max(off - w / 2, end, 0.0), width - w)
        if x0 < end - 1e-6:  # no room left: squeeze into what remains
            x0, w = end, width - end
        if w <= 0:
            continue
        placed.append({"x0": x0, "w": w, "roles": roles})
        end = x0 + w
    out, cursor = [], 0.0
    for mod in [*placed, {"x0": width, "w": 0.0, "roles": None}]:
        gap = mod["x0"] - cursor
        if gap >= FILLER_MIN:
            n = max(1, round(gap / MODULE_W))
            out += [{"x0": cursor + k * gap / n, "w": gap / n, "roles": []} for k in range(n)]
        elif gap > 1e-6:  # sliver: widen the previous module, or the next one at the start of the run
            if out:
                out[-1]["w"] += gap
            elif mod["roles"] is not None:
                mod["x0"], mod["w"] = cursor, mod["w"] + gap
        if mod["roles"] is not None:
            out.append(mod)
        cursor = mod["x0"] + mod["w"]
    return out


def kitchen_tier(key: str) -> str | None:
    if key in RUN_TIERS:
        return RUN_TIERS[key]
    if key in SINGLE_UNITS:
        return SINGLE_UNITS[key][0]
    return None


def item_features(it: PlacedItem) -> list[Feat]:
    """Features of a kitchen item as ``(role, offset, w)``; a single unit is one feature in its middle."""
    key = it.lib.key
    if key in SINGLE_UNITS:
        return [(SINGLE_UNITS[key][1], it.w / 2, it.w)]
    return [(f.role, f.offset, f.w) for f in it.spec.features]


def front_depth(it: PlacedItem) -> float:
    """Carcass depth of the cook-side (front) row: two-sided islands leave room for their back rows, freestanding
    counters keep a 600 row with worktop overhang behind it, wall runs fill their depth."""
    backs = it.spec.back_cabinets if it.lib.key in FREESTANDING_RUNS else []
    if backs:
        return max(MIN_FRONT_DEPTH, it.d - max(b.depth + b.offset for b in backs))
    if it.lib.key in FREESTANDING_RUNS and it.d > BASE_DEPTH:
        return BASE_DEPTH
    return it.d


def expand(it: PlacedItem) -> dict | None:
    """Concrete cabinet layout of a kitchen item (``None`` for anything else). Shape (mm, item-local):

    ``{tier, freestanding, front_depth, modules: [{x0, w, roles}], back: [{start, end, depth, offset, modules}]}``

    Back rows face the other way: their module ``x0`` is measured from the stretch's ``end`` (item-local x)."""
    tier = kitchen_tier(it.lib.key)
    if tier is None:
        return None
    freestanding = it.lib.key in FREESTANDING_RUNS
    backs = []
    for b in it.spec.back_cabinets if freestanding else []:
        bw = b.end - b.start
        if bw <= 50 or b.depth <= 50:
            continue
        backs.append({"start": b.start, "end": b.end, "depth": b.depth, "offset": b.offset,
                      "modules": _rounded(layout_modules(bw, [], "base"))})  # fmt: skip
    return {
        "tier": tier,
        "freestanding": freestanding,
        "front_depth": round(front_depth(it), 1),
        "modules": _rounded(layout_modules(it.w, item_features(it), tier)),
        "back": backs,
    }


def _rounded(mods: list[dict]) -> list[dict]:
    return [{"x0": round(m["x0"], 1), "w": round(m["w"], 1), "roles": m["roles"]} for m in mods]


# --------------------------------------------------------------------------------------------- rules
@dataclass(frozen=True)
class Rule:
    value: float
    unit: str
    text: str
    source: str


NKBA = "NKBA Kitchen Planning Guidelines (2022 ed.), kb.nkba.org"
METOD = "IKEA METOD planning grid (60/80 cm modules, 60 cm deep)"
# fmt: off
RULES: dict[str, Rule] = {
    "triangle_leg_min": Rule(1200, "mm", "work-triangle leg (sink-hob-fridge) at least 4 ft", NKBA),
    "triangle_leg_max": Rule(2700, "mm", "work-triangle leg at most 9 ft", NKBA),
    "triangle_sum_min": Rule(4000, "mm", "work-triangle total at least ~13 ft (practice)", NKBA),
    "triangle_sum_max": Rule(7900, "mm", "work-triangle total at most 26 ft", NKBA),
    "counter_min": Rule(2400, "mm", "total usable worktop length", "practice (NKBA: 158 in total frontage)"),
    "hob_landing": Rule(300, "mm", "landing space each side of the hob", NKBA),
    "sink_hob_gap": Rule(600, "mm", "prep space between sink and hob", NKBA),
    "aisle_one_cook": Rule(1050, "mm", "work aisle, one cook (42 in)", NKBA),
    "island_warn": Rule(1200, "mm", "island to opposite run, two cooks / open dishwasher (48 in)", NKBA),
    "island_error": Rule(900, "mm", "island to opposite run, absolute minimum (walkway 36 in)", NKBA),
    "tall_min_h": Rule(1800, "mm", "fridge/freezer column height for a 178 niche + plinth", METOD),
    "assumed_hob_w": Rule(600, "mm", "hob width assumed for landing measurements", METOD),
    "assumed_sink_w": Rule(600, "mm", "sink width assumed for prep-space measurements", METOD),
}
# fmt: on


def rule(key: str) -> float:
    return float(RULES[key].value)
