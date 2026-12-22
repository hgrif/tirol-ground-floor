"""Cost ranges: quantities on a hand-checkable plan, price rules, and the real options (read-only)."""

import json
from collections import defaultdict

import pytest
from pydantic import ValidationError
from shapely.geometry import LineString, box

from tirol.cost import (
    GROUPS,
    Estimate,
    Line,
    Price,
    Qty,
    compare_text,
    cost_reports,
    estimate,
    load_prices,
    load_scope,
    quantities,
    report_text,
    strip_length,
)
from tirol.paths import ROOT, outputs

OPTIONS = [f"optie_{n}" for n in range(1, 6)]
SRC = [{"url": "https://example.test", "retrieved": "2026-12-22"}]


def _rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def _opening(oid, wall, x, length, kind="opening", z1=2000):
    return {"id": oid, "wall": wall, "kind": kind, "center": [x, 50], "length": length, "depth": 100,
            "angle_rad": 0.0, "z0": 0, "z1": z1}  # fmt: skip


def _geo(openings=(), items=(), walls=(), removed=()):
    return {
        "walls": [
            {"id": "W_lb", "polygon": _rect(0, 0, 5000, 100), "height": 2500, "type": "exterior_cavity"},
            *walls,
        ],
        "removed_walls": list(removed),
        "openings": list(openings),
        "rooms": [{"id": "R_a", "polygon": _rect(0, 100, 5000, 4100), "ceiling_height": 2500}],
        "items": list(items),
    }


@pytest.fixture(scope="module")
def scope():
    return load_scope()


def _sum(qs):
    out = defaultdict(float)
    for q in qs:
        out[q.key] += q.amount
    return out


def test_strip_length_of_straight_and_bent_walls():
    assert strip_length(box(0, 0, 3000, 100)) == pytest.approx(3.0)
    bent = LineString([(0, 0), (2000, 0), (2000, 1500)]).buffer(50, cap_style="flat", join_style="mitre")
    assert strip_length(bent) == pytest.approx(3.5, abs=0.01)


def test_floor_and_wall_area(scope):
    q = _sum(quantities(_geo(), _geo(), None, scope))
    assert q["floor_levelling"] == pytest.approx(20.0)
    assert q["plaster_walls"] == pytest.approx(18.0 * 2.5, abs=0.2)


def test_new_opening_in_load_bearing_wall_is_charged_over_its_full_width(scope):
    base = _geo([_opening("O_a", "W_lb", 1000, 1000), _opening("O_b", "W_lb", 3000, 1000)])
    merged = _geo([_opening("O_m", "W_lb", 2000, 3000)])  # the pier between O_a and O_b goes
    assert _sum(quantities(merged, base, None, scope))["opening_loadbearing"] == pytest.approx(3.0)


def test_small_opening_is_charged_a_minimum_width(scope):
    geo = _geo([_opening("O_s", "W_lb", 1000, 900)])
    assert _sum(quantities(geo, _geo(), None, scope))["opening_loadbearing"] == pytest.approx(2.0)


def test_new_frame_in_an_existing_opening_needs_no_beam(scope):
    base = _geo([_opening("O_a", "W_lb", 1000, 2000, "door_pair")])
    geo = _geo([_opening("O_new", "W_lb", 1000, 2000, "sliding_door")])
    q = _sum(quantities(geo, base, None, scope))
    assert q["opening_loadbearing"] == 0 and q["glass_door_pair"] == pytest.approx(1.0)


def test_unchanged_opening_costs_nothing(scope):
    geo = _geo([_opening("O_a", "W_lb", 1000, 900, "door")])
    assert _sum(quantities(geo, geo, None, scope))["interior_door"] == 0


def test_removed_walls_split_by_construction(scope):
    thin = {"id": "P", "polygon": _rect(0, 2000, 2000, 2070), "height": 2500, "type": "partition"}
    thick = {"id": "C", "polygon": _rect(0, 3000, 2000, 3300), "height": 2500, "type": "partition"}
    q = _sum(quantities(_geo(removed=[thin, thick]), _geo(), None, scope))
    assert q["demo_partition"] == pytest.approx(5.0) and q["demo_cavity_wall"] == pytest.approx(5.0)


def test_low_cupboard_is_scaled_by_height(scope):
    items = [{"id": "a", "type": "wardrobe", "w": 1000, "d": 600, "h": 2400},
             {"id": "b", "type": "bench_cabinet", "w": 2000, "d": 500, "h": 600}]  # fmt: skip
    assert _sum(quantities(_geo(items=items), _geo(), None, scope))["wardrobe_fitted"] == pytest.approx(1.5)


def test_unknown_kitchen_item_is_refused(scope):
    item = {"id": "K", "type": "kitchen_spaceship", "w": 1000, "d": 600}
    with pytest.raises(ValueError, match="no cost rule"):
        quantities(_geo(items=[item]), _geo(), None, scope)


def test_price_rules():
    ok = {"label": "x", "unit": "m2", "low": 1, "high": 2, "confidence": "guide_price", "sources": SRC}
    Price.model_validate(ok)
    for bad in ({"low": 3}, {"high": None}, {"sources": []}, {"confidence": "guess"}):
        with pytest.raises(ValidationError):
            Price.model_validate(ok | bad)


def test_missing_price_is_reported_not_counted_as_zero(scope):
    known = Price(label="known", unit="m", low=10, high=20, confidence="guide_price", sources=SRC)
    gap = Price(label="gap", unit="m", low=None, high=None, confidence="estimate")
    est = Estimate("o", [Line(Qty("WC", "a", 2, ""), known), Line(Qty("WC", "b", 9, ""), gap)], 0.1)
    assert est.grand_total() == pytest.approx((22, 44))
    for text in (report_text(est, scope), compare_text([est], scope)):
        assert "Incomplete: no price found for gap" in text


@pytest.mark.parametrize("name", OPTIONS)
def test_options_are_complete(name, scope):
    est = estimate(name, load_prices(), scope)
    lo, hi = est.grand_total()
    assert 0 < lo < hi
    assert {ln.qty.group for ln in est.lines} <= set(GROUPS)
    items = json.loads(outputs(name).geometry.read_text())["items"]
    q = _sum(ln.qty for ln in est.lines)
    tall = sum(i["w"] for i in items if i["type"] == "kitchen_run_tall") / 1000
    assert q["kitchen_tall"] == pytest.approx(tall, abs=0.01)
    assert q["appl_hob"] + q["appl_hob_downdraft"] == 1


def test_only_options_4_and_5_pay_for_removing_the_pier(scope):
    wide = {n for n in OPTIONS
            if any(ln.qty.key == "opening_loadbearing" and ln.qty.amount > 4 for ln in
                   estimate(n, load_prices(), scope).lines)}  # fmt: skip
    assert wide == {"optie_4", "optie_5"}


def test_budget_groups_exist(scope):
    assert {g for b in scope.budgets for g in b.groups} <= set(GROUPS)


def test_reports_on_disk_are_current():
    for path, text in cost_reports(ROOT).items():
        assert path.read_text(encoding="utf-8") == text, f"{path}: run 'uv run tirol cost --all'"
