"""Pull edits back from Pascal as `tirol op` commands (docs/pascal_plan.md §3): no live editor, graphs built in-process."""

from __future__ import annotations

import copy
import json
import math
import shutil

import pytest

from tirol import pascal_pull
from tirol.design.apply import apply_variant, load_recipe, load_variant
from tirol.design.parts import compose, mix_recipe
from tirol.pascal import build_scene, tag_parts
from tirol.pascal_pull import diff, nearest_library_type


def graph(name: str) -> dict:
    av = apply_variant(load_variant(name))
    g = build_scene(av.plan, av.items, av.name)
    tag_parts(g, av.variant._part_owner)
    return g


@pytest.fixture(scope="module")
def optie_2() -> dict:
    return graph("optie_2")


def cmds(d) -> list[list[str]]:
    return [o.argv for o in d.ops]


def test_no_edits_no_ops(optie_2):
    d = diff(optie_2, copy.deepcopy(optie_2), "optie_2")
    assert d.ops == [] and d.unmapped == []


def test_float_noise_is_ignored(optie_2):
    e = copy.deepcopy(optie_2)
    n = e["nodes"]["cabinet_k-run-sink"]
    n["position"][0] += 0.002  # 2 mm
    n["rotation"] += math.radians(0.2)
    d = diff(optie_2, e, "optie_2")
    assert d.ops == [] and d.unmapped == []


def test_move_one_run_and_one_wall(optie_2):
    e = copy.deepcopy(optie_2)
    nodes = e["nodes"]
    nodes["cabinet_k-run-sink"]["position"][2] -= 0.1  # Pascal z -> plan y +100
    w = nodes["wall_x-berging-kitchen-o2"]
    w["start"][1] -= 0.2
    w["end"][1] -= 0.2
    d = diff(optie_2, e, "optie_2")
    assert cmds(d) == [
        ["move-wall", "optie_2", "X_berging_kitchen_o2", "--dy", "200", "--part", "storage"],
        ["move-item", "optie_2", "K_run_sink", "--dy", "100", "--part", "kitchen"],
    ]
    assert d.ops[0].review and "structural" in d.ops[0].review
    assert d.unmapped == []
    assert d.ops[1].command() == "tirol op move-item optie_2 K_run_sink --dy 100 --part kitchen"


def test_rotation_and_base_item():
    # optie_2 with the plain koof WC, which keeps the base-plan fontein I_wc_fontein (koof_cabinets_tiles replaces it)
    av = apply_variant(compose(mix_recipe(load_recipe("optie_2"), {"wc": "wall_hung_koof"})).variant)
    base = build_scene(av.plan, av.items, av.name)
    tag_parts(base, av.variant._part_owner)
    e = copy.deepcopy(base)
    e["nodes"]["item_l-sofa-u"]["rotation"][1] += math.pi / 2
    e["nodes"]["item_i-wc-fontein"]["position"][0] += 0.03
    d = diff(base, e, "optie_2")
    assert ["move-item", "optie_2", "L_sofa_u", "--drot", "90", "--part", "living"] in cmds(d)
    # a base-plan item carries no tirol_part: the op puts it in the recipe's tweaks (no --part)
    assert ["move-item", "optie_2", "I_wc_fontein", "--dx", "30"] in cmds(d)


def test_island_moves_as_one_item(optie_2):
    e = copy.deepcopy(optie_2)
    for n in e["nodes"].values():
        if n["type"] == "cabinet" and n["metadata"]["tirol_id"] == "K_island":
            n["position"][0] += 0.05
    d = diff(optie_2, e, "optie_2")
    assert cmds(d) == [["move-item", "optie_2", "K_island", "--dx", "50", "--part", "kitchen"]]
    assert d.unmapped == []


def test_raised_wall_item_gives_dz(optie_2):
    e = copy.deepcopy(optie_2)
    e["nodes"]["item_l-tv"]["position"][1] += 0.2  # wall-hosted: [along, bottom, face] -> bottom 200 mm higher
    d = diff(optie_2, e, "optie_2")
    assert cmds(d) == [["move-item", "optie_2", "L_tv", "--dz", "200", "--part", "living"]]


def test_delete_node_gives_remove_item(optie_2):
    e = copy.deepcopy(optie_2)
    del e["nodes"]["item_l-rug"]
    d = diff(optie_2, e, "optie_2")
    assert cmds(d) == [["remove-item", "optie_2", "L_rug", "--part", "living"]]


def test_delete_cabinet_run(optie_2):
    e = copy.deepcopy(optie_2)
    for nid in [k for k, n in e["nodes"].items() if n["metadata"].get("tirol_id") == "K_run_sink"]:
        del e["nodes"][nid]
    assert cmds(diff(optie_2, e, "optie_2")) == [["remove-item", "optie_2", "K_run_sink", "--part", "kitchen"]]


def test_new_catalogue_item_is_placed_for_review(optie_2):
    e = copy.deepcopy(optie_2)
    new = copy.deepcopy(e["nodes"]["item_d-chair-1"])
    new["id"], new["metadata"], new["position"] = "item_xyz", {}, [2.0, 0, -3.0]
    e["nodes"]["item_xyz"] = new
    d = diff(optie_2, e, "optie_2")
    assert len(d.ops) == 1
    argv = d.ops[0].argv
    assert argv[:7] == ["place", "optie_2", "dining_chair", "--x", "2000", "--y", "3000"]
    assert d.ops[0].review


def test_freehand_wall_is_unmapped(optie_2):
    e = copy.deepcopy(optie_2)
    w = copy.deepcopy(e["nodes"]["wall_x-berging-kitchen-o2"])
    w["id"], w["metadata"] = "wall_free", {}
    e["nodes"]["wall_free"] = w
    d = diff(optie_2, e, "optie_2")
    assert d.ops == []
    assert len(d.unmapped) == 1 and "new wall wall_free" in d.unmapped[0]


def test_one_wall_end_dragged_is_unmapped(optie_2):
    e = copy.deepcopy(optie_2)
    e["nodes"]["wall_x-berging-kitchen-o2"]["end"][0] += 0.3
    d = diff(optie_2, e, "optie_2")
    assert d.ops == [] and len(d.unmapped) == 1 and "dragged on its own" in d.unmapped[0]


def test_appliance_swap_and_move(optie_2):
    e = copy.deepcopy(optie_2)
    nodes = e["nodes"]
    run = nodes["cabinet_k-run-sink"]
    half = run["width"] * 500
    # one module moved: the sink 100 mm to the right
    nodes["cabinet-module_k-run-sink-m2"]["position"][0] += 0.1
    d = diff(optie_2, e, "optie_2")
    assert cmds(d) == [["move-appliance", "optie_2", "K_run_sink", "sink", "--by", "100", "--part", "kitchen"]]
    # swap dishwasher (x0 220, 600 wide) and sink (x0 820, 800 wide): sink first, then the dishwasher
    nodes["cabinet-module_k-run-sink-m2"]["position"][0] = (220 + 400 - half) / 1000
    nodes["cabinet-module_k-run-sink-m1"]["position"][0] = (1020 + 300 - half) / 1000
    got = cmds(diff(optie_2, e, "optie_2"))
    assert [c[0] for c in got] == ["move-appliance", "move-appliance", "add-appliance", "add-appliance"]
    assert all("--remove" in c for c in got[:2])
    assert ["add-appliance", "optie_2", "K_run_sink", "dishwasher", "--offset", "1320", "--part", "kitchen"] in got


def test_resize_run_keeps_left_end(optie_2):
    e = copy.deepcopy(optie_2)
    t = e["nodes"]["cabinet_k-tall"]
    r = t["rotation"]
    t["width"] += 0.3
    t["position"][0] += 0.15 * math.cos(r)
    t["position"][2] -= 0.15 * math.sin(r)
    d = diff(optie_2, e, "optie_2")
    assert cmds(d) == [["resize-run", "optie_2", "K_tall", "--w", "1500", "--anchor", "left", "--part", "kitchen"]]


def test_paint_is_not_reported_here(optie_2):
    e = copy.deepcopy(optie_2)
    w = e["nodes"]["wall_x-berging-kitchen-o2"]
    w["slots"] = {"a": "#123456", "b": "#654321"}
    d = diff(optie_2, e, "optie_2", paint=False)
    assert d.empty


def test_paint_hook(optie_2, monkeypatch):
    import sys
    import types

    fake = types.ModuleType("tirol.pascal_paint")
    fake.paint_ops = lambda pushed, edited, variant: ([["paint", variant, "L_sofa", "#336699"]], ["a note"])
    monkeypatch.setitem(sys.modules, "tirol.pascal_paint", fake)
    d = diff(optie_2, copy.deepcopy(optie_2), "optie_2")
    assert cmds(d) == [["paint", "optie_2", "L_sofa", "#336699"]] and d.unmapped == ["a note"]


def test_nearest_library_type():
    node = {"asset": {"id": "sofa", "dimensions": [2.06, 0.74, 1.01]}, "scale": [1, 1, 1]}
    assert nearest_library_type(node).startswith("sofa")
    assert nearest_library_type({"asset": {"id": "tirol-sofa-fat-joe"}}) == "sofa_fat_joe"
    assert nearest_library_type({"asset": {"id": "no-such-thing"}}) is None


def test_ops_parse_as_tirol_op(optie_2):
    """Every op the diff makes is accepted by `tirol op`'s parser and applies in memory (nothing written)."""
    from tirol.design.ops import prepare

    e = copy.deepcopy(optie_2)
    e["nodes"]["cabinet_k-run-sink"]["position"][2] -= 0.1
    e["nodes"]["item_i-wc-fontein-walnut"]["position"][0] += 0.03
    del e["nodes"]["item_l-rug"]
    for o in diff(optie_2, e, "optie_2").ops:
        prepare([*o.argv, "--dry-run"])


# ---------------------------------------------------------------- apply round trip (isolated tmp_path copy of model/)


@pytest.fixture
def sandbox(monkeypatch, tmp_path):
    """Copy model/ into tmp_path and redirect derived/ + path constants so tests never touch repo model/ files."""
    from tirol import mix, paths
    from tirol import plan as plan_mod
    from tirol import style as style_mod
    from tirol.design import apply as apply_mod
    from tirol.design import ops
    from tirol.design import parts as parts_mod
    from tirol.lighting import model as lighting_model
    from tirol.style import model as style_model

    real_root = plan_mod.ROOT
    shutil.copytree(real_root / "model", tmp_path / "model")
    if (real_root / "assets").exists():
        (tmp_path / "assets").symlink_to(real_root / "assets")
    tmp_derived = tmp_path / "derived"
    orig_outputs = paths.outputs

    def out(name=None, derived=None):
        return orig_outputs(name, derived=tmp_derived if derived is None else derived)

    for mod in (paths, mix, apply_mod, ops, pascal_pull):
        monkeypatch.setattr(mod, "outputs", out)
    for mod in (paths, plan_mod, apply_mod, parts_mod, ops, mix):
        monkeypatch.setattr(mod, "ROOT", tmp_path)
    monkeypatch.setattr(paths, "DERIVED", tmp_derived)
    monkeypatch.setattr(apply_mod, "VARIANTS_DIR", tmp_path / "model/variants")
    monkeypatch.setattr(parts_mod, "PARTS_DIR", tmp_path / "model/parts")
    monkeypatch.setattr(style_mod, "STYLES_DIR", tmp_path / "model/styles")
    monkeypatch.setattr(style_model, "STYLES_DIR", tmp_path / "model/styles")
    monkeypatch.setattr(lighting_model, "LIGHTING_DIR", tmp_path / "model/lighting")
    monkeypatch.setattr(pascal_pull, "git_diff_stat", lambda _root: "(sandbox)")
    return out


def test_apply_round_trip(sandbox, capsys):
    from tirol import mix

    name = mix.make_mix("optie_2", {"wc": "original"})
    pushed = graph(name)
    edited = copy.deepcopy(pushed)
    edited["nodes"]["item_i-wc-fontein"]["position"][2] -= 0.04  # base item: goes to the mix's tweaks
    edited["nodes"]["item_l-rug"]["position"][0] += 0.1  # living part
    del edited["nodes"]["item_de-art-b"]  # decor part
    half = edited["nodes"]["cabinet_k-run-sink"]["width"] * 500  # swap dishwasher and sink (kitchen part)
    edited["nodes"]["cabinet-module_k-run-sink-m2"]["position"][0] = (220 + 400 - half) / 1000
    edited["nodes"]["cabinet-module_k-run-sink-m1"]["position"][0] = (1020 + 300 - half) / 1000
    out = sandbox(name)
    out.pascal_dir.mkdir(parents=True, exist_ok=True)
    out.pascal_pushed_scene.write_text(json.dumps(pushed))
    out.pascal_edited_dir.mkdir(parents=True, exist_ok=True)
    (out.pascal_edited_dir / "latest.json").write_text(json.dumps(edited))

    assert pascal_pull.pull_ops(name, do_apply=False, fetch=False) == 0
    assert "--pull --apply" in capsys.readouterr().out
    rc = pascal_pull.pull_ops(name, do_apply=True, fetch=False)
    text = capsys.readouterr().out
    assert "rejected" not in text, text
    assert rc == 0
    # the variant now matches the edited graph (modules are renumbered by a re-export: compare the features instead)
    assert [o.argv for o in diff(graph(name), edited, name).ops if o.argv[0] != "move-appliance"] == []
    run = next(it for it in apply_variant(load_variant(name)).items if it.id == "K_run_sink")
    assert sorted((f.role, f.offset) for f in run.spec.features) == [("dishwasher", 1320), ("sink", 520)]
    # the baseline moved on, so a second pull finds nothing
    assert pascal_pull.pull_ops(name, do_apply=True, fetch=False) == 0
    assert "no edits" in capsys.readouterr().out


def test_deleted_host_wall_of_wall_item_is_unmapped(optie_2):
    e = copy.deepcopy(optie_2)
    tv = e["nodes"]["item_l-tv"]
    host_id = tv["parentId"]
    assert optie_2["nodes"][host_id]["type"] == "wall"
    del e["nodes"][host_id]
    d = diff(optie_2, e, "optie_2")
    assert not any(o.argv[0] == "move-item" and "L_tv" in o.argv for o in d.ops)
    assert any("L_tv" in u and "host wall" in u for u in d.unmapped)


def _tall_two_ovens_scene(sandbox):
    """Build a sandboxed variant whose tall run has [oven@300, fridge@900, oven@1500]."""
    from tirol import mix
    from tirol.design import ops

    name = mix.make_mix("optie_2", {"wc": "original"})
    assert ops.run(["resize-run", name, "K_tall", "--w", "1800", "--anchor", "left"]) in (0, 1)
    assert ops.run(["move-appliance", name, "K_tall", "freezer", "--remove"]) in (0, 1)
    assert ops.run(["add-appliance", name, "K_tall", "oven", "--offset", "300"]) in (0, 1)
    assert ops.run(["add-appliance", name, "K_tall", "oven", "--offset", "1500", "--allow-second"]) in (0, 1)
    return name, graph(name)


def test_multi_appliance_deletions_emit_descending_nth(sandbox):
    name, pushed = _tall_two_ovens_scene(sandbox)
    edited = copy.deepcopy(pushed)
    ovens = [
        nid
        for nid, n in pushed["nodes"].items()
        if n["type"] == "cabinet-module"
        and n["metadata"].get("tirol_id") == "K_tall"
        and "oven" in (n["metadata"].get("roles") or [])
    ]
    assert len(ovens) == 2
    for nid in ovens:
        del edited["nodes"][nid]
    d = diff(pushed, edited, name)
    rem_ops = [o.argv for o in d.ops if o.argv[0] == "move-appliance" and "--remove" in o.argv]
    assert len(rem_ops) == 2
    assert "--nth" in rem_ops[0] and rem_ops[0][rem_ops[0].index("--nth") + 1] == "1"
    assert "--nth" not in rem_ops[1]
    assert pascal_pull.apply(d) == []
    tall = next(it for it in apply_variant(load_variant(name)).items if it.id == "K_tall")
    assert [f.role for f in tall.spec.features if f.role == "oven"] == []


def test_multi_appliance_swap_emits_nth_and_allow_second(sandbox):
    name, pushed = _tall_two_ovens_scene(sandbox)
    edited = copy.deepcopy(pushed)
    mods = sorted(
        (
            nid
            for nid, n in pushed["nodes"].items()
            if n["type"] == "cabinet-module" and n["metadata"].get("tirol_id") == "K_tall"
        ),
        key=lambda nid: pushed["nodes"][nid]["metadata"].get("module", 0),
    )
    oven0, fridge, oven1 = mods[0], mods[1], mods[2]
    assert "oven" in pushed["nodes"][oven0]["metadata"]["roles"]
    assert "fridge" in pushed["nodes"][fridge]["metadata"]["roles"]
    assert "oven" in pushed["nodes"][oven1]["metadata"]["roles"]
    # swap fridge (centre 900) and second oven (centre 1500), leaving first oven (300) untouched
    pos_f = copy.deepcopy(edited["nodes"][fridge]["position"])
    pos_o1 = copy.deepcopy(edited["nodes"][oven1]["position"])
    edited["nodes"][fridge]["position"] = pos_o1
    edited["nodes"][oven1]["position"] = pos_f
    d = diff(pushed, edited, name)
    got = cmds(d)
    # oven removal must target --nth 1 (the second oven, not oven0)
    oven_rem = [c for c in got if c[0] == "move-appliance" and "oven" in c and "--remove" in c]
    assert len(oven_rem) == 1 and "--nth" in oven_rem[0] and oven_rem[0][oven_rem[0].index("--nth") + 1] == "1"
    # oven re-add must pass --allow-second since oven0 is still on the run
    oven_add = [c for c in got if c[0] == "add-appliance" and "oven" in c]
    assert len(oven_add) == 1 and "--allow-second" in oven_add[0]
    assert pascal_pull.apply(d) == []
    tall = next(it for it in apply_variant(load_variant(name)).items if it.id == "K_tall")
    assert sorted((f.role, round(f.offset)) for f in tall.spec.features) == [
        ("fridge", 1500),
        ("oven", 300),
        ("oven", 900),
    ]


def test_leftovers_detects_added_and_removed_fields_without_double_reporting_zone_floor(optie_2):
    e = copy.deepcopy(optie_2)
    rug = e["nodes"]["item_l-rug"]
    rug["customAddedFlag"] = True
    del rug["visible"]
    zone = next(n for n in e["nodes"].values() if n["type"] == "zone")
    zone["floor"] = {"finish": "#AA8855"}  # paint-only: handled by pascal_paint, not leftovers
    d = diff(optie_2, e, "optie_2", paint=False)
    assert any("L_rug" in u and "customAddedFlag" in u and "visible" in u for u in d.unmapped)
    assert not any(zone["id"] in u and "floor" in u for u in d.unmapped)


def test_pull_ops_preserves_baseline_on_failed_op_and_warns_on_unmapped(sandbox, capsys):
    from tirol import mix

    name = mix.make_mix("optie_2", {"wc": "original"})
    pushed = graph(name)
    edited = copy.deepcopy(pushed)
    # 1. an op that will fail: move sink -300 mm into the dishwasher (rejected by _check_features)
    edited["nodes"]["cabinet-module_k-run-sink-m2"]["position"][0] -= 0.3
    # 2. an unmapped edit: drag one end of a wall
    edited["nodes"]["wall_x-berging-kitchen-o2"]["end"][0] += 0.3
    out = sandbox(name)
    out.pascal_dir.mkdir(parents=True, exist_ok=True)
    baseline_text = json.dumps(pushed)
    out.pascal_pushed_scene.write_text(baseline_text)
    out.pascal_edited_dir.mkdir(parents=True, exist_ok=True)
    (out.pascal_edited_dir / "latest.json").write_text(json.dumps(edited))

    rc = pascal_pull.pull_ops(name, do_apply=True, fetch=False)
    text = capsys.readouterr().out
    assert rc == 1
    assert "baseline NOT updated" in text
    assert "warning:" in text and "unmapped" in text
    assert out.pascal_pushed_scene.read_text() == baseline_text

    # now make only a valid edit + an unmapped edit: baseline advances AND unmapped warning is printed
    edited2 = copy.deepcopy(pushed)
    edited2["nodes"]["item_l-rug"]["position"][0] += 0.1
    edited2["nodes"]["wall_x-berging-kitchen-o2"]["end"][0] += 0.3
    (out.pascal_edited_dir / "latest.json").write_text(json.dumps(edited2))
    rc2 = pascal_pull.pull_ops(name, do_apply=True, fetch=False)
    text2 = capsys.readouterr().out
    assert rc2 == 0
    assert "warning:" in text2 and "unmapped" in text2
    assert json.loads(out.pascal_pushed_scene.read_text()) == edited2
