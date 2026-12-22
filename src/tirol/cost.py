"""Cost range per design option: quantities from the model x sourced Dutch guide prices.

    uv run tirol cost <variant> ... | --all     derived/<variant>/costs.md; --all also derived/_compare/costs.md
    uv run tirol cost --prices                  the price list: ranges, confidence, keys without a price

Quantities are computed from `derived/<variant>/geometry.json` and `model/lighting/<variant>.json`; prices live in
`model/costs/prices.json` (every price: low, high, confidence, sources) and scope + budgets in `model/costs/scope.json`.
Meant for comparing options, not for agreeing a price with a contractor. See docs/tools/cost.md.
"""

from __future__ import annotations

import json
import math
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator
from shapely.affinity import rotate
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from tirol.paths import BASE_NAME, COMPARE_DIR, ROOT, outputs

COSTS_DIR = ROOT / "model" / "costs"
LOAD_BEARING = ("exterior_cavity", "exterior_extension", "party_wall", "former_exterior", "former_shed")
THICK_PARTITION = 150.0  # mm: a removed "partition" thicker than this is priced as a cavity wall
REUSED = 0.95  # share of a new opening that already was an opening: then only the frame is new
MIN_OPENING, MIN_OPENING_SHED = 2.0, 1.0  # m: a small opening still needs a lintel, propping and making good
SLIDER_UNIT = 2.0  # m of glazed door per priced `glass_door_pair`
SPLASH_H, TILE_H = 0.6, 1.2  # m: backsplash above a worktop, tiling around the WC
FITTED_H = 2400.0  # mm: fitted-cupboard prices are floor to ceiling; lower ones are scaled by height
FITTED = ("wardrobe", "coat_cabinet", "bench_cabinet")
APPLIANCES = {
    "fridge": "appl_fridge",
    "freezer": "appl_freezer",
    "oven": "appl_oven",
    "oven_compact": "appl_oven_compact",
    "dishwasher": "appl_dishwasher",
    "sink": "sink_tap",
}
GROUPS = ("Demolition", "Structure", "Walls and doors", "Floor and heating", "Electrics", "WC", "Kitchen", "Cupboards")
CONFIDENCE = ("quote", "supplier_price", "guide_price", "estimate")


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str
    retrieved: str
    quoted: str = ""


class Price(BaseModel):
    """EUR incl. VAT, incl. labour and materials unless `note` says otherwise; low/high null = no source found."""

    model_config = ConfigDict(extra="forbid")
    label: str
    unit: Literal["m2", "m", "item"]
    low: float | None
    high: float | None
    confidence: Literal["quote", "supplier_price", "guide_price", "estimate"]
    sources: list[Source] = []
    note: str = ""

    @model_validator(mode="after")
    def _check(self) -> Price:
        if (self.low is None) != (self.high is None):
            raise ValueError("low and high must both be set or both be null")
        if self.low is not None and self.high is not None:
            if not 0 <= self.low <= self.high:
                raise ValueError(f"need 0 <= low <= high, got {self.low}..{self.high}")
            if not self.sources:
                raise ValueError("a price needs at least one source")
        return self


class Budget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str
    eur: float
    groups: list[str]
    note: str = ""


class Scope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contingency: float
    unfinished_rooms: list[str]  # no new floor, heating or paint
    excluded: list[str]
    budget_source: str
    budgets: list[Budget]


@dataclass(frozen=True)
class Qty:
    group: str
    key: str
    amount: float
    why: str


@dataclass(frozen=True)
class Line:
    qty: Qty
    price: Price

    @property
    def priced(self) -> bool:
        return self.price.low is not None

    @property
    def low(self) -> float:
        return self.qty.amount * (self.price.low or 0)

    @property
    def high(self) -> float:
        return self.qty.amount * (self.price.high or 0)


@dataclass
class Estimate:
    name: str
    lines: list[Line]
    contingency: float

    def total(self, groups: Iterable[str] = GROUPS) -> tuple[float, float]:
        gs = set(groups)
        rows = [ln for ln in self.lines if ln.qty.group in gs]
        return sum(ln.low for ln in rows), sum(ln.high for ln in rows)

    def grand_total(self) -> tuple[float, float]:
        lo, hi = self.total()
        return lo * (1 + self.contingency), hi * (1 + self.contingency)

    @property
    def unpriced(self) -> list[Line]:
        return [ln for ln in self.lines if not ln.priced]


def load_prices(path: Path = COSTS_DIR / "prices.json") -> dict[str, Price]:
    return {k: Price.model_validate(v) for k, v in json.loads(path.read_text(encoding="utf-8")).items()}


def load_scope(path: Path = COSTS_DIR / "scope.json") -> Scope:
    return Scope.model_validate_json(path.read_text(encoding="utf-8"))


# --- quantities ------------------------------------------------------------------------------------------------
def strip_length(poly: Polygon) -> float:
    """Centreline length (m) of a constant-thickness wall outline: area = L*t and perimeter = 2L + 2t."""
    p, a = poly.length, poly.area
    return (p + math.sqrt(max(p * p - 16 * a, 0.0))) / 4 / 1000


def _opening_line(o: dict) -> LineString:
    x, y = o["center"]
    h = o["length"] / 2
    return rotate(LineString([(x - h, y), (x + h, y)]), o["angle_rad"], origin=(x, y), use_radians=True)


def _area(o: dict) -> float:
    return o["length"] * (o["z1"] - o["z0"]) / 1e6


def quantities(geo: dict, base: dict, lighting: dict | None, scope: Scope) -> list[Qty]:
    out: list[Qty] = []

    def add(group: str, key: str, amount: float, why: str) -> None:
        if amount > 0:
            out.append(Qty(group, key, round(amount, 2), why))

    walls = {w["id"]: w for w in geo["walls"]}
    removed = {w["id"]: w for w in geo.get("removed_walls", [])}
    base_open = {o["id"]: o for o in base["openings"]}

    # demolition
    for w in removed.values():
        poly = Polygon(w["polygon"])
        length = strip_length(poly)
        m2 = length * w["height"] / 1000 - sum(_area(o) for o in base_open.values() if o["wall"] == w["id"])
        thick = poly.area / 1e6 / length * 1000
        cavity = w["type"] in LOAD_BEARING or thick > THICK_PARTITION
        add("Demolition", "demo_cavity_wall" if cavity else "demo_partition", m2, f"{w['id']} removed")
    add("Demolition", "demo_kitchen", 1, "existing kitchen")

    # structure
    if {"X_right", "X_dining_kast"} <= set(removed):
        add("Structure", "steel_corner_portal", 1, "X_right + X_dining_kast removed: roof corner")
    doors: list[dict] = []
    for o in geo["openings"]:
        if base_open.get(o["id"]) == o:
            continue
        w = walls[o["wall"]]
        line = _opening_line(o)
        old = [_opening_line(b).buffer(60) for b in base["openings"] if b["wall"] == o["wall"]]
        reused = line.intersection(unary_union(old)).length / line.length if old else 0.0
        if w["type"] in LOAD_BEARING and reused < REUSED:
            least = MIN_OPENING_SHED if w["type"] == "former_shed" else MIN_OPENING  # shed: single leaf, no floor above
            add("Structure", "opening_loadbearing", max(o["length"] / 1000, least), f"{o['id']} in {o['wall']}")
        if o["kind"] == "door":
            doors.append(o)
        elif w["type"] not in LOAD_BEARING:
            continue  # the lining's cut-out around a window: the window itself is counted in the outer wall
        elif o["kind"] == "window":
            add("Walls and doors", "window_new", _area(o), o["id"])
        elif o["kind"] in ("door_pair", "sliding_door"):
            add("Walls and doors", "glass_door_pair", o["length"] / 1000 / SLIDER_UNIT, f"{o['id']} per 2 m width")
    add("Structure", "engineer_calc", 1, "every option changes load-bearing walls")
    add("Structure", "permit_structural", 1, "structural change")

    # new walls, closed openings, doors
    for w in walls.values():
        if w.get("status") != "added" or "pillar" in w["id"]:
            continue  # pillars belong to the steel
        m2 = strip_length(Polygon(w["polygon"])) * w["height"] / 1000
        m2 -= sum(_area(o) for o in geo["openings"] if o["wall"] == w["id"])
        add("Walls and doors", "lining_insulated" if "insul" in w["id"] else "partition_new", m2, w["id"])
    now = {o["id"] for o in geo["openings"]}
    for o in base_open.values():
        if o["id"] in now or o["wall"] not in walls:
            continue
        new = [_opening_line(n).buffer(60) for n in geo["openings"] if n["wall"] == o["wall"]]
        line = _opening_line(o)
        left = 1 - (line.intersection(unary_union(new)).length / line.length if new else 0.0)
        if left > 1 - REUSED:
            add("Walls and doors", "partition_new", _area(o) * left, f"{o['id']} closed up")
    add("Walls and doors", "interior_door", len(doors), ", ".join(o["id"] for o in doors))

    # surfaces
    rooms = [(r, Polygon(r["polygon"])) for r in geo["rooms"] if r["id"] not in scope.unfinished_rooms]
    floor = sum(p.area for _, p in rooms) / 1e6
    ceiling = max(r["ceiling_height"] for r, _ in rooms) / 1000
    merged = unary_union([p.buffer(5, join_style="mitre") for _, p in rooms])
    skirting = merged.length / 1000
    # an opening takes its area off the walls of every finished space it borders
    parts = list(getattr(merged, "geoms", [merged]))
    holes = sum(
        _area(o) * sum(p.distance(Point(o["center"])) <= o["depth"] / 2 + 60 for p in parts) for o in geo["openings"]
    )
    wall_m2 = skirting * ceiling - holes
    for key, amount in (
        ("plaster_walls", wall_m2),
        ("plaster_ceiling", floor),
        ("paint_walls", wall_m2 + floor),
    ):
        add("Walls and doors", key, amount, "finished rooms")
    for key in ("demo_floor", "ufh_milled", "floor_levelling", "floor_oak_pattern", "floor_insulation_crawl"):
        group = "Demolition" if key == "demo_floor" else "Floor and heating"
        add(group, key, floor, "finished rooms")
    add("Floor and heating", "ufh_manifold", 1, "one manifold")
    add("Floor and heating", "skirting", skirting, "perimeter of the finished rooms, doors not deducted")

    # electrics (from the lighting plan: an upper bound, existing points are not deducted)
    if lighting:
        fixed = [f for f in lighting["fixtures"] if f["type"] not in ("floor_lamp", "desk_lamp")]
        add("Electrics", "socket_point", len(lighting["sockets"]), "lighting plan")
        add("Electrics", "light_point", len(fixed), "lighting plan, fittings excluded")
        add("Electrics", "switch_point", len(lighting["switches"]), "lighting plan")
        dedicated = [c for c in lighting["circuits"] if c["kind"] == "dedicated"]
        hob = [c for c in dedicated if "hob" in c["name"].lower()]
        add("Electrics", "circuit_hob", len(hob), "lighting plan")
        add("Electrics", "circuit_new", len(dedicated) - len(hob), "dedicated circuits, lighting plan")

    # WC
    types = [i["type"] for i in geo["items"]]
    add("WC", "toilet_wallhung_set", sum(t == "toilet_bowl_wall_hung" for t in types), "WC")
    add("WC", "hand_basin", sum(t == "hand_basin" for t in types), "WC")
    for r, p in rooms:
        if r["id"] == "R_toilet":
            add("WC", "wall_tiling", p.length / 1000 * TILE_H, f"WC walls to {TILE_H} m")

    # kitchen and cupboards
    base_m = tall_m = wall_m = std_top = steel_top = splash = fitted = 0.0
    islands: list[str] = []
    hob_on_island = False
    for i in geo["items"]:
        t, w = i["type"], i["w"] / 1000
        if t == "kitchen_run":
            base_m, std_top, splash = base_m + w, std_top + w, splash + w * SPLASH_H
        elif t in ("kitchen_island", "kitchen_peninsula", "kitchen_counter_through_wall"):
            base_m, steel_top = base_m + w, steel_top + w * i["d"] / 1000
            islands.append(i["id"])
            hob_on_island |= "hob" in i.get("features", {})
        elif t == "kitchen_run_tall":
            tall_m += w
        elif t == "wall_cabinets":
            wall_m += w
        elif t in FITTED:
            fitted += w * min(1.0, i["h"] / FITTED_H)
        elif t.startswith("kitchen_"):
            raise ValueError(f"{i['id']}: no cost rule for item type {t!r}")
    add("Kitchen", "kitchen_base", base_m, "runs + islands, width only")
    add("Kitchen", "kitchen_tall", tall_m, "tall units, including those in the old shed")
    add("Kitchen", "kitchen_wall", wall_m, "wall cabinets")
    add("Kitchen", "worktop_standard", std_top, "runs")
    add("Kitchen", "worktop_stainless", steel_top, "islands and counters (tirol_main: stainless)")
    add("Kitchen", "island_panels", len(islands), ", ".join(islands))
    add("Kitchen", "backsplash", splash, f"runs x {SPLASH_H} m")
    feats = [f for i in geo["items"] for f in i.get("features", {})]
    for role, key in APPLIANCES.items():
        add("Kitchen", key, feats.count(role), role)
    if "hob" in feats:
        venting = any("venting hob" in x["name"].lower() for x in (lighting or {}).get("circuits", []))
        if hob_on_island or venting:
            add("Kitchen", "appl_hob_downdraft", 1, "venting hob (lighting plan)" if venting else "hob on an island")
        else:
            add("Kitchen", "appl_hob", 1, "hob on a wall run")
            add("Kitchen", "appl_hood", 1, "hob on a wall run")
    add("Kitchen", "boiling_tap", 1, "Quooker (installer briefing)")
    add("Kitchen", "kitchen_plumbing_move", 1, "kitchen moves")
    add("Kitchen", "kitchen_fitting", 1, "one kitchen")
    add("Cupboards", "wardrobe_fitted", fitted, "wardrobes, coat and bench cabinets, scaled by height")
    return out


# --- estimate + reports ----------------------------------------------------------------------------------------
def estimate(name: str, prices: dict[str, Price], scope: Scope, root: Path = ROOT) -> Estimate:
    def geometry(n: str) -> dict:
        return json.loads(outputs(n, derived=root / "derived").geometry.read_text(encoding="utf-8"))

    plan = root / "model" / "lighting" / f"{name}.json"
    lighting = json.loads(plan.read_text(encoding="utf-8")) if plan.exists() else None
    qs = quantities(geometry(name), geometry(BASE_NAME), lighting, scope)
    missing = sorted({q.key for q in qs} - set(prices))
    if missing:
        raise ValueError(f"model/costs/prices.json has no entry for: {', '.join(missing)}")
    return Estimate(name, [Line(q, prices[q.key]) for q in qs], scope.contingency)


def _k(v: float) -> str:
    """Rounded to EUR 100: more digits would suggest precision these prices don't have."""
    return f"{math.floor(v / 100 + 0.5) * 100:,}"


def _rng(lo: float, hi: float) -> str:
    return f"{_k(lo)} – {_k(hi)}"


def _caveats(scope: Scope) -> list[str]:
    return [
        "## Not included",
        "",
        *[f"- {x}" for x in scope.excluded],
        "",
        "Guide prices for comparing options, not a quote. Method and limits: `docs/tools/cost.md`.",
    ]


def _unpriced_note(ests: list[Estimate]) -> list[str]:
    keys = sorted({ln.price.label for e in ests for ln in e.unpriced})
    return [f"**Incomplete: no price found for {', '.join(keys)}. The totals leave these out.**", ""] if keys else []


def report_text(est: Estimate, scope: Scope) -> str:
    lo, hi = est.total()
    glo, ghi = est.grand_total()
    md = [
        f"# Cost range: {est.name}",
        "",
        f"**EUR {_rng(glo, ghi)}** incl. VAT and {est.contingency:.0%} contingency.",
        "",
    ]
    md += _unpriced_note([est])
    for g in GROUPS:
        rows = [ln for ln in est.lines if ln.qty.group == g]
        if not rows:
            continue
        md += [f"## {g}: EUR {_rng(*est.total([g]))}", "", "| item | quantity | unit price | range (EUR) | price from | for |",
               "|---|--:|--:|--:|---|---|"]  # fmt: skip
        for ln in rows:
            p, u = ln.price, {"m2": "m²", "m": "m", "item": "×"}[ln.price.unit]
            unit = f"{p.low:,.0f} – {p.high:,.0f}" if ln.priced else "?"
            md.append(f"| {p.label} | {ln.qty.amount:g} {u} | {unit} | {_rng(ln.low, ln.high) if ln.priced else '?'} "
                      f"| {p.confidence.replace('_', ' ')} | {ln.qty.why} |")  # fmt: skip
        md.append("")
    md += [f"Subtotal {_rng(lo, hi)}; contingency {_rng(glo - lo, ghi - hi)}.", "", *_caveats(scope)]
    return "\n".join(md) + "\n"


def compare_text(ests: list[Estimate], scope: Scope, plain: Price | None = None) -> str:
    """`plain`: price of the cheaper floor, for one what-if row."""
    head = "| | " + " | ".join(e.name for e in ests) + " |"
    rule = "|---|" + "--:|" * len(ests)
    md = ["# Cost range per option", "", "EUR incl. VAT.", "", *_unpriced_note(ests), head, rule]
    for g in GROUPS:
        md.append(f"| {g} | " + " | ".join(_rng(*e.total([g])) for e in ests) + " |")
    md.append(f"| Contingency {scope.contingency:.0%} | " + " | ".join(
        _rng(e.total()[0] * e.contingency, e.total()[1] * e.contingency) for e in ests) + " |")  # fmt: skip
    md.append("| **Total** | " + " | ".join(f"**{_rng(*e.grand_total())}**" for e in ests) + " |")
    mids = [sum(e.grand_total()) / 2 for e in ests]
    md.append("| Midpoint vs cheapest | " + " | ".join(f"+{_k(m - min(mids))}" for m in mids) + " |")
    alt = []
    for e in ests:
        lo, hi = e.grand_total()
        for ln in e.lines:
            if ln.qty.key == "floor_oak_pattern" and ln.priced and plain is not None and plain.low is not None:
                k = ln.qty.amount * (1 + e.contingency)
                lo, hi = lo + k * (plain.low - ln.price.low), hi + k * (plain.high - ln.price.high)
        alt.append(_rng(lo, hi))
    if plain is not None:
        md.append("| Total with plain oak instead of the kubus floor | " + " | ".join(alt) + " |")
    md += ["", "## Against the budget", "", f"Source: {scope.budget_source}", "",
           "| budget line | budget | " + " | ".join(e.name for e in ests) + " |", "|---|--:|" + "--:|" * len(ests)]  # fmt: skip
    for b in scope.budgets:
        md.append(f"| {b.label} | {_k(b.eur)} | " + " | ".join(_rng(*e.total(b.groups)) for e in ests) + " |")
    notes = [f"- {b.label}: {b.note}" for b in scope.budgets if b.note]
    md += ["", *notes, "", *_caveats(scope)]
    return "\n".join(md) + "\n"


def cost_reports(root: Path = ROOT) -> dict[Path, str]:
    """Every cost report of the repo at `root` (path -> text); what `tirol cost --all` writes and CI compares."""
    cdir = root / "model" / "costs"
    prices, scope = load_prices(cdir / "prices.json"), load_scope(cdir / "scope.json")
    names = sorted(p.stem for p in (root / "model" / "variants").glob("*.json") if not p.name.endswith(".schema.json"))
    derived = root / "derived"
    ests = [estimate(n, prices, scope, root) for n in names if outputs(n, derived=derived).geometry.exists()]
    texts = {outputs(e.name, derived=derived).costs: report_text(e, scope) for e in ests}
    texts[derived / COMPARE_DIR.name / "costs.md"] = compare_text(ests, scope, prices.get("floor_oak_plain"))
    return texts


def main(args: list[str]) -> int:
    if "--prices" in args:
        for key, p in load_prices().items():
            rng = f"{p.low:,.0f} – {p.high:,.0f}" if p.low is not None else "no price"
            print(f"{key:<24}{rng:>18} /{p.unit:<5}{p.confidence:<16}{len(p.sources)} source(s)  {p.label}")
        return 0
    names = [a for a in args if not a.startswith("-")]
    if "--all" in args:
        for path, text in cost_reports().items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print(f"wrote {path.relative_to(ROOT)}")
        return 0
    if not names:
        print("usage: tirol cost <variant> ... | --all | --prices", file=sys.stderr)
        return 2
    prices, scope = load_prices(), load_scope()
    for n in names:
        if not outputs(n).geometry.exists():
            print(f"cost: no geometry for {n!r} (run 'uv run tirol render-variant {n}')", file=sys.stderr)
            return 2
        est = estimate(n, prices, scope)
        outputs(n).costs.write_text(report_text(est, scope), encoding="utf-8")
        print(f"{n}: EUR {_rng(*est.grand_total())}  -> {outputs(n).costs.relative_to(ROOT)}")
        for ln in est.unpriced:
            print(f"  no price: {ln.qty.key}")
    return 0
