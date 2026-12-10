"""`tirol op` and `tirol fit`, all in memory (prepare / evaluate): the model files are never written here."""

import json
import math

import pytest

from tirol.design.apply import apply_variant, load_variant, variant_path
from tirol.design.fit import evaluate, readings_for
from tirol.design.ops import OpError, prepare
from tirol.design.parts import TWEAKS
from tirol.plan import Plan


def _item(ws, label, item_id):
    return next(i for i in ws.doc(label)["items"] if i["id"] == item_id)


def test_move_item_edits_the_owning_part_only():
    ws, _ = prepare(["move-item", "optie_2", "K_island", "--dy", "100"])
    assert ws.dirty == {"kitchen/island_perpendicular"}
    assert _item(ws, "kitchen/island_perpendicular", "K_island")["y"] == 8320
    assert next(it for it in load_variant("optie_2").items if it.id == "K_island").y == 8220  # disk untouched


def test_move_item_sets_mounting_height():
    ws, _ = prepare(["move-item", "optie_2", "L_tv", "--dz", "100"])
    assert ws.dirty == {"living/sofa_play_zone"}
    z0 = _item(ws, "living/sofa_play_zone", "L_tv")["z0"]
    av = apply_variant(ws.compose().variant)
    assert [it.z0 for it in av.items if it.id == "L_tv"] == [z0]
    ws, _ = prepare(["move-item", "optie_2", "L_tv", "--z0", "1200"])
    assert _item(ws, "living/sofa_play_zone", "L_tv")["z0"] == 1200


def test_base_item_goes_to_tweaks(tmp_path):
    # optie_2 with the plain koof WC, which keeps the base-plan fontein I_wc_fontein (koof_cabinets_tiles replaces it)
    recipe = json.loads(variant_path("optie_2").read_text())
    recipe["parts"]["wc"] = "wall_hung_koof"
    path = tmp_path / "optie_2.json"
    path.write_text(json.dumps(recipe))
    ws, _ = prepare(["move-item", str(path), "I_wc_fontein", "--dx", "50"])
    assert ws.dirty == {TWEAKS}
    tw = ws.recipe["tweaks"]
    assert tw["items_remove"] == ["I_wc_fontein"] and tw["items"][0]["x"] == 3600
    av = apply_variant(ws.compose().variant)
    assert [it.spec.x for it in av.items if it.id == "I_wc_fontein"] == [3600]


def test_place_picks_the_slot_by_zone_or_category():
    ws, _ = prepare(["place", "optie_2", "armchair", "--x", "1200", "--y", "4200"])
    assert ws.dirty == {"living/sofa_play_zone"}
    assert _item(ws, "living/sofa_play_zone", "L_armchair_1")["type"] == "armchair"
    ws, _ = prepare(["place", "optie_2", "floor_lamp", "--x", "5600", "--y", "11200"])
    assert ws.dirty == {"shed/nook_kitchen_wrap"}  # inside the shed zone


def test_resize_run_keeps_the_anchored_end():
    def left_end(e):
        a = math.radians(e["rotation"])
        w = e["w"]
        return e["x"] - math.cos(a) * w / 2, e["y"] - math.sin(a) * w / 2

    ws0, _ = prepare(["show", "optie_2", "items"])
    before = left_end(_item(ws0, "kitchen/island_perpendicular", "K_run_sink"))
    ws, _ = prepare(["resize-run", "optie_2", "K_run_sink", "--w", "2100", "--anchor", "left"])
    e = _item(ws, "kitchen/island_perpendicular", "K_run_sink")
    assert e["w"] == 2100
    assert left_end(e) == pytest.approx(before, abs=0.2)


def test_appliance_rules_follow_the_kitchen_model():
    with pytest.raises(OpError, match="no room for the sink module"):
        prepare(["move-appliance", "optie_2", "K_run_sink", "sink", "--by", "-300"])
    with pytest.raises(OpError, match="already has a hob"):
        prepare(["add-appliance", "optie_2", "K_island", "hob", "--offset", "1500"])
    ws, _ = prepare(["move-appliance", "optie_2", "K_run_sink", "sink", "--by", "300"])
    feats = {f["role"]: f["offset"] for f in _item(ws, "kitchen/island_perpendicular", "K_run_sink")["features"]}
    assert feats["sink"] == 1695


def test_move_wall_slides_along_the_slanted_wall_and_drags_rooms():
    ws, _ = prepare(["move-wall", "optie_2", "X_berging_kitchen_o2", "--dy", "-200"])
    assert ws.dirty == {"storage/longer_cabinet_fronts", "layout/kitchen_in_house"}
    av = apply_variant(ws.compose().variant)
    wall = next(w for w in av.plan.walls if w["id"] == "X_berging_kitchen_o2")
    slant = next(w for w in av.plan.walls if w["id"] == "X_slant")
    (x1, y1), (x2, y2) = slant["path"]
    x_on_slant = x1 + (x2 - x1) * (7723 - y1) / (y2 - y1)
    assert wall["path"][0][1] == 7723
    assert abs(wall["path"][0][0] - x_on_slant) < 120  # on the slant's inner or outer face, not straight down
    from tirol.design.checks import check_variant

    assert check_variant(av).ok


def test_move_base_wall_uses_walls_modify_and_openings_follow():
    ws, _ = prepare(["move-wall", "optie_1", "X_rear_dining", "--dy", "50"])
    tw = ws.recipe["tweaks"]
    assert tw["walls_modify"][0]["id"] == "X_rear_dining"
    assert {o["id"] for o in tw["openings_modify"]} == {"O_dining_window_l", "O_dining_doors", "O_dining_window_r"}
    av = apply_variant(ws.compose().variant)
    base = Plan.load()
    y0 = next(w for w in base.walls if w["id"] == "X_rear_dining")["path"][0][1]
    assert next(w for w in av.plan.walls if w["id"] == "X_rear_dining")["path"][0][1] == y0 + 50


def test_fork_part_in_variant_repoints_the_recipe():
    ws, _ = prepare(["fork-part", "shed", "nook_cabinets", "my_nook", "--in", "optie_1", "--dry-run"])
    assert ws.recipe["parts"]["shed"] == "my_nook"
    assert "shed/my_nook" in ws.parts
    ws.compose()  # still composes


def test_add_wall_and_opening_land_in_the_same_part():
    ws, _ = prepare(["add-wall", "optie_3", "--id", "W_t", "--path", "1000,5000 2000,5000", "--grow", "left"])
    assert ws.dirty == {"layout/kitchen_on_rear_wall"}


def test_fit_verdicts():
    assert evaluate(apply_variant(load_variant("optie_2")), "K_island")["verdict"] == "fits"
    ws, _ = prepare(["place", "optie_2", "armchair", "--x", "1500", "--y", "1000", "--id", "L_x"])  # in the U-sofa
    assert evaluate(apply_variant(ws.compose().variant), "L_x")["verdict"] == "does not fit"
    res = evaluate(apply_variant(load_variant("optie_3")), "S_shed_cab_rear")
    assert res["verdict"] == "insufficient evidence"
    assert any(n["measure"] == "X_rear_dining" for n in res["uncertain"])


def test_readings_for_a_wall():
    todo, done = readings_for("W_party")
    assert "M04" in done and set(todo).isdisjoint(done)
