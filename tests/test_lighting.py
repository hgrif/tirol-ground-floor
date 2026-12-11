"""Lighting & electrical plans: model, checks, sheet and DXF (in memory / tmp; model files are never written)."""

import pytest
from pydantic import ValidationError

from tirol.design.apply import apply_variant, load_variant
from tirol.lighting.checks import check_lighting, report_text
from tirol.lighting.model import Fixture, Socket, Switch, list_lighting, load_lighting


@pytest.fixture(scope="module")
def av():
    return apply_variant(load_variant("optie_3"))


@pytest.fixture
def lp():
    return load_lighting("optie_3")


def _msgs(rep, check=None, sev=None):
    return [f.message for f in rep.findings
            if (check is None or f.check == f"lighting_{check}") and (sev is None or f.severity == sev)]  # fmt: skip


def test_every_lighting_plan_names_an_existing_variant():
    for name in list_lighting():
        assert load_lighting(name).variant == name
        load_variant(name)


def test_optie_3_has_no_errors(av, lp):
    rep = check_lighting(av, lp)
    assert rep.ok, _msgs(rep, sev="error")
    text = report_text(rep, lp)
    assert "Light per room" in text and "| C9 |" in text


def test_linear_fixture_needs_a_path():
    with pytest.raises(ValidationError):
        Fixture(id="x", type="track", group="g", x=0, y=0)


def test_unknown_group_is_an_error(av, lp):
    lp.fixtures[0].group = "G_nope"
    assert not check_lighting(av, lp).ok


def test_recessed_in_concrete_slab_warns(av, lp):
    lp.fixtures.append(Fixture(id="LF_t", type="downlight", group="G_hall", circuit="C2", x=4500, y=2500))
    assert any("LF_t: recessed in the concrete" in m for m in _msgs(check_lighting(av, lp), "ceiling", "warning"))


def test_fitting_under_the_lichtstraat_warns(av, lp):
    lp.fixtures.append(Fixture(id="LF_l", type="pendant", group="G_kit_pendant", circuit="C3", x=2100, y=8960, z=1600))
    assert any("LF_l" in m and "lichtstraat" in m for m in _msgs(check_lighting(av, lp), "ceiling"))


def test_unknown_product_is_an_error(av, lp):
    assert any(f.product == "track_lights_colour_rails" for f in lp.fixtures)
    lp.fixtures[0].product = "no_such_product"
    assert any("unknown product" in m for m in _msgs(check_lighting(av, lp), "refs", "error"))


def test_low_pendant_over_open_floor_warns(av, lp):
    lp.fixtures.append(Fixture(id="LF_p", type="pendant", group="G_hall", circuit="C2", x=4600, y=2000, z=1700))
    assert any("LF_p: underside at 1700" in m for m in _msgs(check_lighting(av, lp), "pendants", "warning"))


def test_dining_pendant_height_is_checked_against_the_table(av, lp):
    f = next(f for f in lp.fixtures if f.id == "LF_din_pendant")
    f.z = 1820  # 1070 above the table
    assert any("LF_din_pendant: underside 1070" in m for m in _msgs(check_lighting(av, lp), "pendants", "warning"))


def test_exterior_door_without_switch_warns(av, lp):
    lp.switches = [s for s in lp.switches if s.id != "SW_mud_front"]
    lp.switches.append(Switch(id="SW_out", x=-1500, y=7910, controls=["G_out_side"]))
    assert any("O_berging_front" in m for m in _msgs(check_lighting(av, lp), "switches", "warning"))


def test_switch_off_the_wall_warns(av, lp):
    lp.switches.append(Switch(id="SW_mid", x=2500, y=5000, controls=["G_hall"]))
    assert any("SW_mid: not on a wall" in m for m in _msgs(check_lighting(av, lp), "switches"))


def test_hob_without_dedicated_socket_warns(av, lp):
    lp.sockets = [s for s in lp.sockets if s.appliance != "hob"]
    assert any("hob has no socket" in m for m in _msgs(check_lighting(av, lp), "appliances", "warning"))


def test_overfull_and_shared_dedicated_circuits_warn(av, lp):
    lp.sockets += [Socket(id=f"SK_x{i}", x=10, y=1000 + 100 * i, circuit="C5") for i in range(5)]
    lp.sockets.append(Socket(id="SK_y", x=10, y=6000, circuit="C10"))
    msgs = _msgs(check_lighting(av, lp), "circuits", "warning")
    assert any(m.startswith("C5") and "split it" in m for m in msgs)
    assert any(m.startswith("C10") and "dedicated circuit with 2 points" in m for m in msgs)


def test_too_little_light_warns(av, lp):
    lp.fixtures = [f for f in lp.fixtures if f.group not in ("G_din_general",)]
    assert any(m.startswith("R_dining") for m in _msgs(check_lighting(av, lp), "light_level", "warning"))


def test_sheet_and_dxf_are_written(av, lp, tmp_path):
    import ezdxf

    from tirol.lighting.dxf import export_lighting_dxf
    from tirol.lighting.render import render_lighting

    rep = check_lighting(av, lp)
    png = render_lighting(av, lp, rep, tmp_path / "l.png")
    dxf = export_lighting_dxf(av, lp, rep, tmp_path / "l.dxf")
    assert png.stat().st_size > 50_000
    doc = ezdxf.readfile(dxf)
    layers = {e.dxf.layer for e in doc.modelspace()}
    assert {"E-LIGHT", "E-SWITCH", "E-SOCKET", "E-WIRE", "A-WALL-LOAD"} <= layers
