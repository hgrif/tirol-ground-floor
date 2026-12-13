"""Focused tests for `tirol.design.fit.evaluate` clearance verdicts and uncertainty boundaries."""

from __future__ import annotations

from tirol.design.apply import apply_variant, load_variant
from tirol.design.fit import evaluate, next_action
from tirol.design.model import Variant

BASE_ITEMS = ["I_wc_toilet", "I_wc_fontein"]


def _av(**changes):
    v = Variant.model_validate({"name": "t", "title": "test", "status": "draft", "items_remove": BASE_ITEMS, **changes})
    return apply_variant(v)


def test_clearance_blocked_by_wall_beyond_uncertainty_does_not_fit():
    # Wardrobe placed facing directly into measured W_party (x=5202, u=±15): front clearance is 100% blocked
    av = _av(items=[{"id": "cab", "type": "wardrobe", "x": 4900, "y": 6000, "rotation": 90}])
    res = evaluate(av, "cab")
    assert res["verdict"] == "does not fit"
    assert any(f.check == "clearances" and "cab" in f.ids for f in res["findings"])
    assert "[clearances]" in next_action(res, None)

    # Live optie_4 K_island: back clearance overlaps measured W_left (-381 mm vs ±15) and W_rear_orig (-210 mm vs ±15)
    res_o4 = evaluate(apply_variant(load_variant("optie_4")), "K_island")
    assert res_o4["verdict"] == "does not fit"


def test_clearance_blocked_by_wall_within_uncertainty_is_insufficient_evidence():
    # Synthetic funda_indicative wall (u=±100 mm) intruding 60 mm into front clearance -> insufficient evidence
    av_funda = _av(
        walls_add=[
            {
                "id": "W_funda",
                "path": [[1000, 7140], [3000, 7140]],
                "thickness": 250,
                "grow": "left",
                "height": 2450,
                "confidence": "funda_indicative",
            }
        ],
        items=[{"id": "cab", "type": "wardrobe", "x": 2000, "y": 6000, "rotation": 180}],
    )
    res_funda = evaluate(av_funda, "cab")
    assert res_funda["verdict"] == "insufficient evidence"
    assert "W_funda" in {n["wall"] for n in res_funda["uncertain"]}

    # Exact boundary margin == -u: wardrobe (d=600) facing +y at y=6000 has front clearance y=6300..7200,
    # overlapping an estimate wall (y=7000..7250, u=±200 mm) by exactly 200 mm -> insufficient evidence
    av_eq = _av(
        walls_add=[
            {
                "id": "W_est",
                "path": [[1000, 7000], [3000, 7000]],
                "thickness": 250,
                "grow": "left",
                "height": 2450,
                "confidence": "estimate",
            }
        ],
        items=[{"id": "cab", "type": "wardrobe", "x": 2000, "y": 6000, "rotation": 180}],
    )
    res_eq = evaluate(av_eq, "cab")
    n_est = next(n for n in res_eq["near"] if n["wall"] == "W_est")
    assert n_est["margin"] == -200 and n_est["u"] == 200
    assert res_eq["verdict"] == "insufficient evidence"

    # 20 mm closer -> margin=-220 < -200 -> does not fit
    av_past = _av(
        walls_add=[
            {
                "id": "W_est",
                "path": [[1000, 7000], [3000, 7000]],
                "thickness": 250,
                "grow": "left",
                "height": 2450,
                "confidence": "estimate",
            }
        ],
        items=[{"id": "cab", "type": "wardrobe", "x": 2000, "y": 6020, "rotation": 180}],
    )
    res_past = evaluate(av_past, "cab")
    n_past = next(n for n in res_past["near"] if n["wall"] == "W_est")
    assert n_past["margin"] == -220 and n_past["u"] == 200
    assert res_past["verdict"] == "does not fit"


def test_clearance_severely_blocked_by_item_does_not_fit():
    # Two hard items in open floor, no walls near: wardrobe completely blocks tv_unit's 600 mm front clearance
    av = _av(
        items=[
            {"id": "tv", "type": "tv_unit", "x": 2000, "y": 6500, "rotation": 0},
            {"id": "blk", "type": "wardrobe", "x": 2000, "y": 5980, "rotation": 0, "w": 1800},
        ]
    )
    assert evaluate(av, "tv")["verdict"] == "does not fit"
    assert evaluate(av, "blk")["verdict"] == "does not fit"
