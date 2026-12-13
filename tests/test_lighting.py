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


def test_load_lighting_rejects_filename_variant_mismatch(tmp_path):
    import json

    bad = tmp_path / "optie_2.json"
    bad.write_text(json.dumps({"variant": "optie_3"}))
    with pytest.raises(ValueError, match="does not match filename stem"):
        load_lighting(bad)


def test_wall_light_on_wall_face_gets_inward_rotation():
    from tirol.lighting.model import LightingPlan, fixtures_geometry

    geo = {
        "rooms": [{"id": "R1", "polygon": [[0, 0], [4000, 0], [4000, 3000], [0, 3000]], "ceiling_height": 2400}],
        "walls": [{"id": "W_south", "polygon": [[0, -200], [4000, -200], [4000, 0], [0, 0]], "height": 2400}],
    }
    lp = LightingPlan(
        variant="t",
        fixtures=[
            Fixture(id="WL_face", type="wall_light", group="g", x=2000, y=0),
            Fixture(id="WL_in", type="wall_light", group="g", x=2000, y=-10),
        ],
    )
    entries = {e["id"]: e for e in fixtures_geometry(lp, {}, geo)}
    # Front (-y) rotated by 180 deg points into +y (into room R1)
    assert entries["WL_face"]["rotation_deg"] == pytest.approx(180.0)
    assert entries["WL_in"]["rotation_deg"] == pytest.approx(180.0)


def test_house_slab_derived_from_base_walls(av, lp):
    import copy
    from dataclasses import replace

    from tirol.lighting.checks import house_slab
    from tirol.plan import Plan

    raw_base = copy.deepcopy(av.base.raw)
    party = next(w for w in raw_base["walls"] if w["id"] == "W_party")
    for pt in party["path"]:
        pt[0] = 5600
    slab = house_slab(Plan(raw_base))
    assert slab.bounds[2] == pytest.approx(5600.0)

    av2 = replace(av, base=Plan(raw_base))
    lp.fixtures.append(Fixture(id="LF_ext", type="downlight", group="G_hall", circuit="C2", x=5400, y=2000))
    assert any("LF_ext: recessed in the concrete" in m for m in _msgs(check_lighting(av2, lp), "ceiling", "warning"))


def test_exterior_door_room_selection_independent_of_room_order_and_requires_interior_switch(av, lp):
    import copy
    from dataclasses import replace

    from tirol.plan import Plan

    # Reversing rooms order must still match O_front_door to R_hall, not R_toilet
    raw_rev = copy.deepcopy(av.plan.raw)
    raw_rev["rooms"].reverse()
    av_rev = replace(av, plan=Plan(raw_rev))
    # Remove the hall switch near O_front_door and place a switch OUTSIDE the house within 1000 mm
    lp.switches = [s for s in lp.switches if not (s.x > 3500 and s.y < 1500)]
    lp.switches.append(Switch(id="SW_outside", x=4500, y=-500, controls=["G_hall"]))
    msgs = _msgs(check_lighting(av_rev, lp), "switches", "warning")
    assert any("O_front_door" in m and "R_hall" in m for m in msgs)


def test_linear_track_wall_crossing_and_multi_room_lumen_split(av, lp):
    # Track crossing solid W_entree (x ~ 3088) between R_living and R_hall with 4 spots (2 in each)
    lp.fixtures.append(
        Fixture(
            id="LF_cross",
            type="track",
            group="G_hall",
            circuit="C2",
            path=[(2000, 2000), (4200, 2000)],
            count=4,
            lumens=500,
        )
    )
    rep_with = check_lighting(av, lp)
    assert any("LF_cross: crosses a solid wall" in m for m in _msgs(rep_with, "placement", "warning"))

    # Remove LF_cross to measure baseline lumens per room and verify multi-room split
    lp_base = load_lighting("optie_3")
    rep_base = check_lighting(av, lp_base)
    lm_base = {r.room: r.lumens for r in rep_base.rooms}
    lm_with = {r.room: r.lumens for r in rep_with.rooms}
    # 2000 lm total split 1000 lm to R_living (2 spots at x=2275, 2825) and 1000 lm to R_hall (2 spots at x=3375, 3925)
    assert lm_with["R_living"] - lm_base["R_living"] == pytest.approx(1000.0)
    assert lm_with["R_hall"] - lm_base["R_hall"] == pytest.approx(1000.0)


def test_pendant_height_uses_item_top_z0_plus_h(av, lp):
    from dataclasses import replace

    from tirol.design.apply import place_items
    from tirol.design.model import ItemSpec

    # Place a wall cabinet (z0=1450, h=800 -> top=2250, NOT a table!) at (4600, 2000) under a low pendant (z=1700)
    extra = place_items([ItemSpec(id="WC_high", type="wall_cabinets", x=4600, y=2000, w=800)], av.plan)
    av2 = replace(av, items=[*av.items, *extra])
    lp.fixtures.append(Fixture(id="LF_p_hi", type="pendant", group="G_hall", circuit="C2", x=4600, y=2000, z=1700))
    msgs = _msgs(check_lighting(av2, lp), "pendants", "warning")
    assert any("LF_p_hi: underside at 1700 over open floor" in m for m in msgs)


def test_socket_placement_checks_and_empty_finding_ids(av, lp):
    # 1. Socket outside building warns
    lp.sockets.append(Socket(id="SK_out_bad", x=-4000, y=-2000, circuit="C5"))
    # 2. Floating indoor socket (>200 mm from walls/cabinets) warns; floor socket is allowed
    lp.sockets.append(Socket(id="SK_float", x=2000, y=4000, circuit="C5"))
    lp.sockets.append(Socket(id="SK_floor_ok", x=2000, y=4500, kind="floor", z=0, circuit="C5"))
    # 3. Socket inside O_front_window at z=1100 warns; low socket at z=300 under O_front_window (z0=800) does NOT warn
    lp.sockets.append(Socket(id="SK_win_high", x=1500, y=0, z=1100, circuit="C5"))
    lp.sockets.append(Socket(id="SK_win_low_ok", x=1500, y=0, z=300, circuit="C5"))

    rep = check_lighting(av, lp)
    msgs = _msgs(rep, "sockets", "warning")
    assert any("SK_out_bad: socket lies outside" in m for m in msgs)
    assert any("SK_float: not on a wall" in m for m in msgs)
    assert not any("SK_floor_ok" in m for m in msgs)
    assert any("SK_win_high: sits inside opening O_front_window" in m for m in msgs)
    assert not any("SK_win_low_ok" in m for m in msgs)

    # No Finding.ids entry should ever contain empty string ""
    assert all("" not in f.ids for f in rep.findings)


def test_render_sockets_colours_only_dedicated_circuits_red():
    import matplotlib.pyplot as plt
    from matplotlib.patches import Wedge

    from tirol.lighting.model import Circuit, LightingPlan
    from tirol.lighting.render import _draw_sockets

    lp = LightingPlan(
        variant="t",
        circuits=[
            Circuit(id="C_gen", name="General", kind="sockets"),
            Circuit(id="C_ded", name="Hob", kind="dedicated"),
        ],
        sockets=[
            Socket(id="SK_fridge", x=1000, y=1000, circuit="C_gen", appliance="fridge"),
            Socket(id="SK_hob", x=2000, y=1000, circuit="C_ded", appliance="hob"),
        ],
    )
    fig, ax = plt.subplots()
    _draw_sockets(ax, lp)
    wedges = [p for p in ax.patches if isinstance(p, Wedge)]
    plt.close(fig)
    assert len(wedges) == 2
    # General-circuit fridge socket = dark grey (#374151), dedicated hob socket = red (#b91c1c)
    from matplotlib.colors import to_hex

    assert to_hex(wedges[0].get_facecolor()) == "#374151"
    assert to_hex(wedges[1].get_facecolor()) == "#b91c1c"


def test_ceiling_zones_shared_helper(av):
    from tirol.lighting.model import ceiling_zones

    cz = ceiling_zones(av)
    kinds = [k for k, _ in cz.overlays()]
    assert "concrete" in kinds and "rooflight" in kinds and "unknown" in kinds
    assert cz.zone_at((2000, 4000)) == "concrete"
    assert cz.zone_at((2100, 8960)) == "rooflight"
    assert cz.zone_at((5700, 10000)) == "unknown"
    assert cz.zone_at((-1000, 10500)) == "timber"
