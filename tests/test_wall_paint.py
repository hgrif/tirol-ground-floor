"""Accent wall faces (variant `walls_paint`): data -> geometry.json -> Pascal slots -> pull -> `tirol op paint-wall`."""

from __future__ import annotations

import copy

import pytest

from tirol.design.apply import apply_variant, load_variant, variant_geometry
from tirol.design.model import Variant
from tirol.design.ops import prepare, wall_side_towards
from tirol.design.parts import CompositionError
from tirol.pascal import PLAN_SIDE_FACE, build_scene
from tirol.pascal_paint import paint_ops
from tirol.plan import wall_face

V = "optie_2"


def _with_paint(wall: str, side: str, colour: str) -> Variant:
    v = load_variant(V)
    data = v.model_dump(by_alias=True)
    data["walls_paint"] = [{"wall": wall, "side": side, "color": colour}]
    out = Variant.model_validate(data)
    out._part_owner = v._part_owner
    return out


def test_wall_face_is_the_path_or_its_offset():
    w = {"path": [[0, 0], [1000, 0]], "thickness": 100, "grow": "left"}
    assert wall_face(w, "right") == [[0, 0], [1000, 0]]
    assert wall_face(w, "left") == [[0.0, 100.0], [1000.0, 100.0]]


def test_paint_reaches_geometry_and_pascal():
    av = apply_variant(_with_paint("W_left", "right", "#c26450"))
    geo = variant_geometry(av)
    w = next(w for w in geo["walls"] if w["id"] == "W_left")
    assert w["paint"][0]["side"] == "right" and w["paint"][0]["color"] == "#C26450" and len(w["paint"][0]["face"]) >= 2
    scene = build_scene(av.plan, av.items, av.name)
    segs = [n for n in scene["nodes"].values() if n["type"] == "wall" and n["metadata"]["tirol_id"] == "W_left"]
    face = PLAN_SIDE_FACE["right"]
    assert segs and all(n["slots"][face] == "#c26450" and n["metadata"]["accent"] == {face: "#c26450"} for n in segs)


def test_unknown_wall_is_refused():
    with pytest.raises((KeyError, CompositionError, ValueError)):
        apply_variant(_with_paint("W_nope", "left", "#C26450"))


def test_repainting_an_accent_plaster_removes_it():
    av = apply_variant(_with_paint("W_left", "right", "#C26450"))
    pushed = build_scene(av.plan, av.items, av.name)
    edited = copy.deepcopy(pushed)
    plaster = pushed["nodes"][next(iter(pushed["nodes"]))]["metadata"]["tirol_export"]["style"]["walls"]
    for n in edited["nodes"].values():
        if n["type"] == "wall" and n["metadata"]["tirol_id"] == "W_left":
            n["slots"]["a"] = plaster
    ops, _ = paint_ops(pushed, edited, V)
    assert ops == [["paint-wall", V, "W_left", "none", "--side", "right"]]


def test_op_paint_wall_by_room_and_remove():
    av = apply_variant(load_variant(V))
    wall = next(w for w in av.plan.walls if w["id"] == "W_left")
    room = next(r for r in av.plan.rooms if r["id"] == "R_living_o2")
    side = wall_side_towards(wall, room)
    assert side == "right"  # W_left runs +y and grows to -x: its room side is the path face, on the right
    ws, _ = prepare(["paint-wall", V, "W_left", "#737E4B", "--room", room["id"], "--dry-run"])
    assert ws.recipe["tweaks"]["walls_paint"][-1] == {"wall": "W_left", "side": side, "color": "#737E4B"}
    with pytest.raises(ValueError):
        prepare(["paint-wall", V, "W_left", "none", "--side", side, "--dry-run"])  # no accent there yet
