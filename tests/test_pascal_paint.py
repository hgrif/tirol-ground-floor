"""Phase 4 of docs/pascal_plan.md: finishes painted in Pascal -> `tirol op paint` (no live editor needed)."""

from __future__ import annotations

import copy

import pytest

from tirol.design.apply import apply_variant, load_variant
from tirol.design.ops import prepare
from tirol.pascal import DEFAULT_STYLE, build_scene, main, tag_parts
from tirol.pascal_paint import library, paint_ops, resolve
from tirol.style.model import load_style

V = "optie_2"
SOFTWHITE = "library:preset-softwhite"  # what the research's `paint role:interior` wrote (Pascal 1.1.6)


@pytest.fixture(scope="module")
def pushed() -> dict:
    av = apply_variant(load_variant(V))
    scene = build_scene(av.plan, av.items, av.name)
    tag_parts(scene, av.variant._part_owner)
    return scene


@pytest.fixture
def edited(pushed) -> dict:
    return copy.deepcopy(pushed)


def _nodes(graph, type_=None, tid=None):
    return [n for n in graph["nodes"].values()
            if (type_ is None or n["type"] == type_)
            and (tid is None or (n.get("metadata") or {}).get("tirol_id") == tid)]  # fmt: skip


def _plaster_faces(w):
    """Interior faces of a wall that carry the style plaster (accent faces, `walls_paint`, are left out)."""
    accent = (w.get("metadata") or {}).get("accent") or {}
    return [f for f, side in (("a", "frontSide"), ("b", "backSide")) if w[side] == "interior" and f not in accent]


def _paint(node, slot, value):
    node.setdefault("slots", {})[slot] = value


def test_same_graph_gives_nothing(pushed):
    assert paint_ops(pushed, copy.deepcopy(pushed), V) == ([], [])


def test_resolve_hex_library_and_scene_material():
    graph = {"materials": {"mat_x": {"material": {"properties": {"color": "#3f5a4a"}}}}}
    assert resolve("#abc", graph) == ("#AABBCC", None)
    assert resolve(SOFTWHITE, graph) == ("#EBE7DF", None)
    assert resolve("scene:mat_x", graph) == ("#3F5A4A", None)
    hexv, remark = resolve("library:wood-hungarianparquet10", graph)
    assert hexv and "textured" in remark
    assert resolve("library:nope", graph)[0] is None
    assert len(library()) > 100 and all(v["color"].startswith("#") for v in library().values())


def test_all_interior_wall_faces_give_one_style_op(pushed, edited):
    n = 0
    for w in _nodes(edited, "wall"):
        for face in _plaster_faces(w):
            _paint(w, face, SOFTWHITE)
            n += 1
    assert n > 30
    ops, notes = paint_ops(pushed, edited, V)
    assert ops == [["paint", V, "walls", "#EBE7DF", "--style", DEFAULT_STYLE]]
    assert notes == []
    ws, _ = prepare(ops[0])  # a valid `tirol op` command (applied in memory only)
    assert ws.style_edits[0][1]["materials"]["walls"]["color"] == "#EBE7DF"


def test_exact_hex_scene_material_on_every_interior_face(pushed, edited):
    edited["materials"] = {"mat_1": {"id": "mat_1", "material": {"properties": {"color": "#d0c8b8"}}}}
    for w in _nodes(edited, "wall"):
        for face in _plaster_faces(w):
            _paint(w, face, "scene:mat_1")
    ops, _ = paint_ops(pushed, edited, V)
    assert ops == [["paint", V, "walls", "#D0C8B8", "--style", DEFAULT_STYLE]]


def test_one_wall_face_is_an_accent(pushed, edited):
    segs = _nodes(edited, "wall", "W_left")
    for w in segs:
        _paint(w, "a", "#C26450")
    ops, notes = paint_ops(pushed, edited, V)
    assert ops == [["paint-wall", V, "W_left", "#C26450", "--side", "right"]] and notes == []
    ws, _ = prepare(ops[0])  # a valid `tirol op` command (applied in memory only)
    assert {"wall": "W_left", "side": "right", "color": "#C26450"} in ws.recipe["tweaks"]["walls_paint"]


def test_part_of_a_wall_face_is_a_note(pushed, edited):
    w = max(_nodes(edited, "wall"), key=lambda n: (n.get("metadata") or {}).get("segment") or 0)
    assert (w.get("metadata") or {}).get("segment"), "a multi-segment wall is needed"
    _paint(w, "a", "#C26450")
    ops, notes = paint_ops(pushed, edited, V)
    assert ops == [] and len(notes) == 1 and "Not applied" in notes[0]


def test_exterior_face_is_an_accent_too(pushed, edited):
    for w in _nodes(edited, "wall", "W_front"):
        assert w["frontSide"] == "exterior"
        _paint(w, "a", "#333333")
    ops, _ = paint_ops(pushed, edited, V)
    assert ops == [["paint-wall", V, "W_front", "#333333", "--side", "right"]]


def test_one_cabinet_module_front_is_a_note(pushed, edited):
    mod = _nodes(edited, "cabinet-module", "K_island")[0]
    _paint(mod, "front", "#3F5A4A")
    ops, notes = paint_ops(pushed, edited, V)
    assert ops == []
    assert len(notes) == 1 and notes[0].startswith("K_island: module fronts") and "1 of" in notes[0]


def test_every_module_front_of_a_run_gives_an_item_colour(pushed, edited):
    for mod in _nodes(edited, "cabinet-module", "K_island"):
        _paint(mod, "front", "#3f5a4a")
    ops, notes = paint_ops(pushed, edited, V)
    meta = _nodes(pushed, "cabinet", "K_island")[0]["metadata"]
    slot = meta["tirol_part"].split("/")[0]
    assert ops == [["paint", V, "K_island", "#3F5A4A", "--part", slot]]
    assert notes == []
    ws, _ = prepare(ops[0])
    assert ws.find("item", "K_island")[1]["color"] == "#3F5A4A"


def test_worktop_is_a_note(pushed, edited):
    for run in _nodes(edited, "cabinet", "K_island"):
        _paint(run, "countertop", "library:wood-finewood27")
    ops, notes = paint_ops(pushed, edited, V)
    assert ops == []
    assert any("K_island countertop" in n for n in notes)
    assert sum("K_island countertop" in n for n in notes) == 1  # not once per run part


def test_one_item_gives_an_item_colour_with_its_part(pushed, edited):
    rug = _nodes(edited, "item", "L_rug")[0]
    _paint(rug, "body", "#B4726C")
    ops, notes = paint_ops(pushed, edited, V)
    assert ops == [["paint", V, "L_rug", "#B4726C", "--part", rug["metadata"]["tirol_part"].split("/")[0]]]
    assert notes == []
    ws, _ = prepare(ops[0])
    assert ws.find("item", "L_rug")[1]["color"] == "#B4726C"


def test_item_with_two_colours_is_a_note(pushed, edited):
    rug = _nodes(edited, "item", "L_rug")[0]
    _paint(rug, "body", "#B4726C")
    _paint(rug, "fringe", "#111111")
    ops, notes = paint_ops(pushed, edited, V)
    assert ops == [] and "2 colours" in notes[0]


def test_floors_every_floor_room_vs_storage(pushed, edited):
    slabs = _nodes(edited, "slab")
    assert {s["metadata"].get("zone") for s in slabs} >= {"storage", "kitchen"}
    for s in slabs:
        _paint(s, "surface", "library:wood-hungarianparquet10")
    ops, notes = paint_ops(pushed, edited, V)
    hexv = resolve("library:wood-hungarianparquet10", edited)[0]
    assert ops == [["paint", V, "floor", hexv, "--style", DEFAULT_STYLE]]
    assert any("R_storage" in n and "terrace" in n for n in notes)
    assert any("textured" in n for n in notes)


def test_zone_floor_finish_counts_as_its_slab(pushed, edited):
    zone = _nodes(edited, "zone", "R_living_o2")[0]
    zone["floor"] = {"finish": "#AA8855"}
    ops, notes = paint_ops(pushed, edited, V)
    assert ops == [] and "R_living_o2" in notes[0] and "floor" in notes[0]


def test_repainting_the_style_colour_itself_is_no_op(pushed, edited):
    plaster = load_style(DEFAULT_STYLE).materials["walls"].color
    for w in _nodes(edited, "wall"):
        for face in _plaster_faces(w):
            w["slots"][face] = plaster.upper()  # other spelling, same colour
    assert paint_ops(pushed, edited, V) == ([], [])


def test_cli_paint_flag_is_gone():
    # paint comes back through the plain `--pull [--apply]` (pascal_pull.diff calls paint_ops)
    with pytest.raises(SystemExit):
        main([V, "--paint"])


def test_hex_rejects_non_hex_int_forms():
    for bad in ("#-12345", "#+12345", "#12_345", "#0x1234", "##123456", "#12345", "#gggggg"):
        hexv, remark = resolve(bad, {})
        assert hexv is None and remark


def test_empty_population_does_not_trigger_style_op():
    # a minimal scene with one frameless door (no slots at push time) -> _population(..., "window_frames") is empty
    pushed_min = {
        "nodes": {
            "door_o1": {"id": "door_o1", "type": "door", "metadata": {"tirol_id": "O_pass"}},
        }
    }
    edited_min = copy.deepcopy(pushed_min)
    edited_min["nodes"]["door_o1"]["slots"] = {"frame": "#222222"}
    ops, notes = paint_ops(pushed_min, edited_min, V)
    assert ops == []
    assert len(notes) == 1 and "window_frames" in notes[0] and "Not applied" in notes[0]


def test_repainting_all_walls_and_accent_to_new_colour_removes_accent():
    from tirol.design.model import Variant

    v = load_variant(V)
    data = v.model_dump(by_alias=True)
    data["walls_paint"] = [{"wall": "W_left", "side": "right", "color": "#C26450"}]
    with_accent = Variant.model_validate(data)
    with_accent._part_owner = v._part_owner
    av = apply_variant(with_accent)
    base = build_scene(av.plan, av.items, av.name)
    tag_parts(base, av.variant._part_owner)
    ed = copy.deepcopy(base)
    # repaint every interior wall face (both plaster faces AND the accented W_left face) to #EBE7DF
    for w in _nodes(ed, "wall"):
        for face, side in (("a", "frontSide"), ("b", "backSide")):
            if w[side] == "interior":
                _paint(w, face, SOFTWHITE)
    ops, notes = paint_ops(base, ed, V)
    assert ops == [
        ["paint", V, "walls", "#EBE7DF", "--style", DEFAULT_STYLE],
        ["paint-wall", V, "W_left", "none", "--side", "right"],
    ]
    assert notes == []


def test_dead_run_removed():
    from tirol import pascal_paint

    assert not hasattr(pascal_paint, "run")
