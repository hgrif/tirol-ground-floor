"""Stair runner strips (tirol.stair.runner_strips) follow the flight inside the tread band."""

from shapely.geometry import Polygon

from tirol.plan import Plan
from tirol.stair import RUNNER_BORDER_MM, RUNNER_MARGIN_MM, runner_strips, stair_layout


def _layout():
    plan = Plan.load()
    f = next(f for f in plan.fixtures if "stair" in f["kind"])
    return stair_layout(f, plan.raw["levels"])


def test_runner_inside_each_tread_and_field_inside_runner():
    lay = _layout()
    strips = runner_strips(lay)
    assert len(strips) == len(lay["steps"])
    for st, sp in zip(lay["steps"], strips, strict=True):
        tread, run, field = (Polygon(p) for p in (st["polygon"], sp["tread"], sp["field"]))
        assert run.is_valid and field.is_valid and field.area > 0
        assert tread.buffer(1).contains(run)
        assert run.buffer(1).contains(field)


def test_straight_runner_width():
    lay = _layout()
    sp = runner_strips(lay)[0]
    xs = [p[0] for p in sp["front"]]
    assert abs(abs(xs[1] - xs[0]) - (lay["width"] - 2 * RUNNER_MARGIN_MM)) < 1e-6
    fx = [p[0] for p in sp["field_front"]]
    assert abs(abs(fx[1] - fx[0]) - (lay["width"] - 2 * (RUNNER_MARGIN_MM + RUNNER_BORDER_MM))) < 1e-6
