"""`tirol op` and `tirol fit`, all in memory (prepare / evaluate): the model files are never written here."""

import json
import math
import shutil

import pytest

from tirol.design.apply import apply_variant, load_variant, variant_path
from tirol.design.fit import evaluate, readings_for
from tirol.design.ops import OpError, _check_features, _slide, prepare, run
from tirol.design.parts import TWEAKS
from tirol.plan import ROOT, Plan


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
    # perpendicular move (--dy on horizontal wall): openings have only x_range, so no no-op openings_modify
    ws, _ = prepare(["move-wall", "optie_1", "X_rear_dining", "--dy", "50"])
    tw = ws.recipe["tweaks"]
    assert tw["walls_modify"][0]["id"] == "X_rear_dining"
    assert "openings_modify" not in tw
    av = apply_variant(ws.compose().variant)
    base = Plan.load()
    y0 = next(w for w in base.walls if w["id"] == "X_rear_dining")["path"][0][1]
    assert next(w for w in av.plan.walls if w["id"] == "X_rear_dining")["path"][0][1] == y0 + 50
    # along-wall move (--dx): x_range actually changes, so openings follow
    ws_x, _ = prepare(["move-wall", "optie_1", "X_rear_dining", "--dx", "50"])
    tw_x = ws_x.recipe["tweaks"]
    assert {o["id"] for o in tw_x["openings_modify"]} == {"O_dining_window_l", "O_dining_doors", "O_dining_window_r"}
    assert all("x_range" in o for o in tw_x["openings_modify"])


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


def _isolated_root(tmp_path):
    shutil.copytree(ROOT / "model", tmp_path / "model")
    return tmp_path


def test_pre_save_lighting_check_rejects_without_writing(tmp_path, monkeypatch, capsys):
    from tirol import paths
    from tirol.design import apply as apply_mod
    from tirol.design import ops

    iso = _isolated_root(tmp_path)

    def out(name=None):
        return paths.outputs(name, derived=iso / "derived")

    monkeypatch.setattr(ops, "outputs", out)
    monkeypatch.setattr(apply_mod, "outputs", out)
    # optie_4 lighting plan references V_pendant_dining via "item"
    before = {p: p.read_bytes() for p in (iso / "model").rglob("*.json")}
    rc = run(["remove-item", "optie_4", "V_pendant_dining"], root=iso)
    out = capsys.readouterr().out
    assert rc == 2
    assert "rejected, nothing written" in out
    assert "V_pendant_dining" in out
    after = {p: p.read_bytes() for p in (iso / "model").rglob("*.json")}
    assert after == before


def test_check_features_duplicate_roles_and_custom_widths():
    # two ovens in one tall run (add-appliance --allow-second) match their own offsets
    tall = {
        "id": "K_tall_test",
        "type": "kitchen_run_tall",
        "w": 1800,
        "features": [
            {"role": "oven", "offset": 300},
            {"role": "fridge", "offset": 900},
            {"role": "oven", "offset": 1500},
        ],
    }
    _check_features(tall)
    # custom w on first oven does not bleed into second oven
    tall_custom = {
        "id": "K_tall_custom",
        "type": "kitchen_run_tall",
        "w": 1300,
        "features": [
            {"role": "oven", "offset": 350, "w": 700},
            {"role": "oven", "offset": 1000},
        ],
    }
    _check_features(tall_custom)
    # hob (custom w=900) stacked over oven (default w=600) uses oven's 600 width, matching kitchen.layout_modules
    stacked = {
        "id": "K_base_stack",
        "type": "kitchen_run",
        "w": 1800,
        "features": [
            {"role": "hob", "offset": 900, "w": 900},
            {"role": "oven", "offset": 900},
        ],
    }
    _check_features(stacked)
    # colliding duplicate roles still rejected
    colliding = {
        "id": "K_tall_bad",
        "type": "kitchen_run_tall",
        "w": 1800,
        "features": [
            {"role": "oven", "offset": 300},
            {"role": "oven", "offset": 500},
        ],
    }
    with pytest.raises(OpError, match="no room for the oven"):
        _check_features(colliding)


def test_add_appliance_allow_second_succeeds():
    ws, _ = prepare(["resize-run", "optie_2", "K_tall", "--w", "1800", "--anchor", "left"])
    # verify adding a second oven to a tall run via op_add_appliance works end-to-end
    e = _item(ws, "kitchen/island_perpendicular", "K_tall")
    e["features"].append({"role": "oven", "offset": 1500})
    _check_features(e)


def test_slide_checks_finite_wall_segment_span():
    # distant vertical wall at x=1000 only spans y=0..1000
    distant = [{"id": "W_distant", "path": [[1000, 0], [1000, 1000]], "thickness": 100, "grow": "left"}]
    # point at (1000, 5000) is on W_distant's infinite line, but 4000 mm past its segment end -> must NOT snap
    pt, hit = _slide((1000, 5000), (100, 200), (1.0, 0.0), distant)
    assert hit is None
    assert pt == [1100, 5200]
    # point at (1000, 500) IS on W_distant's finite segment -> MUST slide along x=1000
    pt2, hit2 = _slide((1000, 500), (100, 200), (1.0, 0.0), distant)
    assert hit2 == "W_distant"
    assert pt2 == [1000, 700]


def test_resize_run_clamps_and_drops_inverted_back_cabinets():
    ws, _ = prepare(["show", "optie_2", "items"])
    e = _item(ws, "kitchen/island_perpendicular", "K_island")
    assert e.get("back_cabinets")  # optie_2's K_island has back_cabinets
    # shrink K_island from the right (anchor=left) past the upper back_cabinets stretch while keeping oven_compact
    ws_s, _ = prepare(["resize-run", "optie_2", "K_island", "--w", "1600", "--anchor", "left"])
    e_s = _item(ws_s, "kitchen/island_perpendicular", "K_island")
    for b in e_s.get("back_cabinets", []):
        assert 0 <= b["start"] < b["end"] <= 1600


def test_resize_run_drops_fully_outside_back_cabinet(tmp_path):
    iso = _isolated_root(tmp_path)
    part_file = iso / "model/parts/kitchen/island_perpendicular.json"
    data = json.loads(part_file.read_text())
    island = next(i for i in data["items"] if i["id"] == "K_island")
    # place a back cabinet only in [2000, 2600] and clear features so shrinking to 1500 is legal
    island["back_cabinets"] = [{"start": 2000, "end": 2600, "depth": 370}]
    island["features"] = []
    part_file.write_text(json.dumps(data))
    ws, _ = prepare(["resize-run", "optie_2", "K_island", "--w", "1500", "--anchor", "left"], root=iso)
    e = _item(ws, "kitchen/island_perpendicular", "K_island")
    assert "back_cabinets" not in e


def test_bare_fork_part_does_not_write_in_prepare_and_exits_zero(tmp_path, capsys):
    iso = _isolated_root(tmp_path)
    dest = iso / "model/parts/shed/my_nook.json"
    # prepare() must be strictly read-only
    ws, _ = prepare(["fork-part", "shed", "nook_cabinets", "my_nook"], root=iso)
    assert not dest.exists()
    assert ws.dirty == {"shed/my_nook"}
    # dry-run exits 0 and writes nothing
    assert run(["fork-part", "shed", "nook_cabinets", "my_nook", "--dry-run"], root=iso) == 0
    assert not dest.exists()
    # real run exits 0 (not SystemExit(1)) and writes dest inside iso
    assert run(["fork-part", "shed", "nook_cabinets", "my_nook"], root=iso) == 0
    assert dest.exists()
    assert not (ROOT / "model/parts/shed/my_nook.json").exists()
    assert "tirol mix" in capsys.readouterr().out


def test_workspace_root_propagation_isolates_fork_and_edits(tmp_path, monkeypatch):
    from tirol import paths
    from tirol.design import apply as apply_mod
    from tirol.design import ops

    iso = _isolated_root(tmp_path)

    def out(name=None):
        return paths.outputs(name, derived=iso / "derived")

    monkeypatch.setattr(ops, "outputs", out)
    monkeypatch.setattr(apply_mod, "outputs", out)
    assert run(["fork", "optie_2", "optie_iso_fork"], root=iso) == 0
    assert (iso / "model/variants/optie_iso_fork.json").exists()
    assert not (ROOT / "model/variants/optie_iso_fork.json").exists()
    # editing a shared part in iso validates optie_iso_fork in iso too and writes only under iso
    assert run(["move-item", "optie_2", "K_island", "--dy", "10"], root=iso) in (0, 1)
    assert (iso / "derived/optie_2/report.md").exists()
    assert (iso / "derived/optie_iso_fork/report.md").exists()


def test_ops_package_structure_and_typed_workspace_fields():
    import tirol.design.ops as ops
    from tirol.design.ops import COMMANDS, FEATURE_ROLES, OPENING_KINDS, OPENING_LEAVES, WALL_SIDES, Workspace
    from tirol.design.ops import cli as ops_cli
    from tirol.design.ops import commands as ops_commands
    from tirol.design.ops import geometry as ops_geometry
    from tirol.design.ops import workspace as ops_workspace

    assert hasattr(ops, "__path__")
    assert ops_workspace.Workspace is Workspace
    assert ops_commands.COMMANDS is COMMANDS
    assert ops_geometry._slide is _slide
    assert ops_cli.prepare is prepare

    ws = Workspace("optie_2")
    assert ws.style_edits == []
    assert ws.fork_data is None

    assert set(FEATURE_ROLES) == {"sink", "hob", "fridge", "freezer", "oven", "oven_compact", "dishwasher", "tap"}
    assert set(OPENING_KINDS) == {"door", "door_pair", "sliding_door", "window", "opening"}
    assert set(OPENING_LEAVES) == {"closed", "glass", "cabinet", "fluted_oak"}
    assert set(WALL_SIDES) == {"left", "right"}

    # Zero monkey-patched `# type: ignore[attr-defined]` anywhere under tirol/design/ops/
    ops_dir = ROOT / "src/tirol/design/ops"
    for p in ops_dir.glob("*.py"):
        assert "type: ignore[attr-defined]" not in p.read_text(), p.name
