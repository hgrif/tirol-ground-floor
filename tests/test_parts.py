"""Mix and match (docs/pascal_plan.md §2b): parts, recipes, composition rules, mixes, Pascal part tags."""

import json

import pytest

from tirol.design.apply import apply_variant, list_variants, load_recipe, load_variant
from tirol.design.checks import check_variant
from tirol.design.model import Part
from tirol.design.parts import CompositionError, compose, dump_json, list_parts, load_part, load_slots, mix_recipe

RECIPES = ["optie_1", "optie_2", "optie_3", "optie_5"]


@pytest.mark.parametrize("name", RECIPES)
def test_active_options_are_recipes(name):
    r = load_recipe(name)
    assert r.parts and r.is_empty(), "a recipe keeps its changes in parts / tweaks"
    assert len(json.dumps(r.model_dump(exclude_unset=True))) < 12_000  # ~40 lines, history lives in docs/


def test_optie_4_stays_monolithic():
    assert not load_recipe("optie_4").parts


def test_shared_parts_are_shared():
    assert {load_recipe(n).parts["wc"] for n in RECIPES} == {"koof_cabinets_tiles"}
    assert {load_recipe(n).parts["hall"] for n in ("optie_1", "optie_2", "optie_3")} == {"original_1985"}  # 2026-12-08


def test_owner_map_names_the_part():
    comp = compose(load_recipe("optie_2"))
    assert comp.owner[("item", "K_island")] == "kitchen/island_perpendicular"
    assert comp.owner[("wall", "W_shed_insul")] == "shed_structure/two_pillars"
    assert comp.owner[("wall", "W_entree")] == "hall/original_1985"  # moved by it
    assert load_variant("optie_2")._part_owner == comp.owner


def _loader_with(slot, part, data):
    def loader(s, p):
        return Part.model_validate(data) if (s, p) == (slot, part) else load_part(s, p)

    return loader


def test_duplicate_ids_name_both_parts():
    data = json.loads(dump_json(load_part("shed", "nook_kitchen_wrap").model_dump(exclude_unset=True)))
    data["items_remove"] = ["I_wc_toilet"]  # already removed by wc/koof_cabinets_tiles
    with pytest.raises(
        CompositionError, match=r"I_wc_toilet is used by both shed/nook_kitchen_wrap and wc/koof_cabinets_tiles"
    ):
        compose(load_recipe("optie_2"), part_loader=_loader_with("shed", "nook_kitchen_wrap", data))


def test_requires_and_cross_part_references():
    mixed = mix_recipe(load_recipe("optie_1"), {"storage": "longer_cabinet_fronts"})
    with pytest.raises(CompositionError) as e:
        compose(mixed)
    msg = str(e.value)
    assert "kitchen/island_parallel requires storage:shorter" in msg
    assert "refers to unknown wall X_berging_kitchen_new" in msg


def test_conflicts():
    data = load_part("shed", "tall_cabinets").model_dump(exclude_unset=True, by_alias=True)
    data["conflicts"] = ["hall:original_1985"]
    with pytest.raises(CompositionError, match="conflicts with hall:original_1985"):
        compose(mix_recipe(load_recipe("optie_2"), {"shed": "tall_cabinets"}),
                part_loader=_loader_with("shed", "tall_cabinets", data))  # fmt: skip


def test_zones_keep_parts_apart():
    data = load_part("living", "sofa_play_zone").model_dump(exclude_unset=True, by_alias=True)
    data["items"].append({"id": "L_in_wc", "type": "plant", "x": 3300, "y": 500})
    with pytest.raises(CompositionError, match="L_in_wc .* lies in the wc zone"):
        compose(load_recipe("optie_2"), part_loader=_loader_with("living", "sofa_play_zone", data))
    data = load_part("wc", "koof_cabinets_tiles").model_dump(exclude_unset=True, by_alias=True)
    data["items"].append({"id": "W_far", "type": "plant", "x": 1000, "y": 5000})
    with pytest.raises(CompositionError, match="W_far .* outside the wc zone"):
        compose(load_recipe("optie_2"), part_loader=_loader_with("wc", "koof_cabinets_tiles", data))


def test_mix_shed_tall_cabinets_on_optie_2():
    """The plan's acceptance example: optie_2, but cabinets in the old shed instead of the sitting nook."""
    av = apply_variant(compose(mix_recipe(load_recipe("optie_2"), {"shed": "tall_cabinets"})).variant)
    assert {"S_shed_tall", "S_shed_cab_rear"} <= {it.id for it in av.items}
    assert not {"P_chair_s", "P_chair_n"} & {it.id for it in av.items}
    assert check_variant(av).ok


def test_every_hall_part_composes_on_optie_3():
    """`tirol compare-slot hall --on optie_3`: the three hallway versions."""
    halls = list_parts("hall")
    assert {"original", "open_stair", "extended"} <= set(halls)
    for h in halls:
        apply_variant(compose(mix_recipe(load_recipe("optie_3"), {"hall": h})).variant)


def test_every_part_is_used_or_composes_somewhere():
    for slot in load_slots():
        for p in list_parts(slot.name):
            ok = [n for n in RECIPES if _composes(n, slot.name, p)]
            assert ok, f"{slot.name}/{p} composes on none of {RECIPES}"


def _composes(name, slot, part):
    try:
        compose(mix_recipe(load_recipe(name), {slot: part}))
        return True
    except CompositionError:
        return False


def test_mix_variant_paths_and_loading(tmp_path, monkeypatch):
    from tirol import mix, paths

    monkeypatch.setattr(paths, "DERIVED", tmp_path)
    monkeypatch.setattr(mix, "outputs", lambda n: paths.outputs(n, derived=tmp_path))
    name = mix.make_mix("optie_2", {"wc": "original"})
    assert name == "_mix_optie_2_wc-original"
    assert (tmp_path / "_mix" / name / "recipe.json").exists()
    assert paths.outputs(name, derived=tmp_path).root == tmp_path / "_mix" / name
    assert paths.outputs("optie_2", derived=tmp_path).root == tmp_path / "optie_2"


def test_dump_json_round_trips_and_is_compact():
    data = load_part("kitchen", "island_perpendicular").model_dump(exclude_unset=True, by_alias=True)
    text = dump_json(data)
    assert json.loads(text) == json.loads(json.dumps(data))
    assert not any(line.strip().rstrip(",").replace(".", "").replace("-", "").isdigit() for line in text.splitlines())


def test_pascal_nodes_carry_their_part():
    from tirol.pascal import build_scene, tag_parts

    av = apply_variant(load_variant("optie_2"))
    scene = build_scene(av.plan, av.items, av.name)
    assert tag_parts(scene, av.variant._part_owner) > 50
    parts = {n["metadata"].get("tirol_id"): n["metadata"].get("tirol_part") for n in scene["nodes"].values()}
    assert parts["K_island"] == "kitchen/island_perpendicular"
    assert parts.get("W_party") is None  # base wall: no part


def test_variant_list_unchanged():
    assert set(RECIPES) <= set(list_variants())
