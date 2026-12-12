"""Render dressing: the optional `decor` slot (art, curtains, plants) and light fittings exported to geometry.json."""

import json

import pytest
from PIL import Image

from tirol.design.apply import apply_variant, load_variant, variant_geometry
from tirol.design.art import art_pieces
from tirol.design.checks import check_variant
from tirol.design.model import ItemSpec
from tirol.lighting.model import fixtures_geometry, load_lighting
from tirol.plan import ROOT


@pytest.fixture(scope="module")
def av1():
    return apply_variant(load_variant("optie_1"))


@pytest.fixture(scope="module")
def geo1(av1):
    return variant_geometry(av1)


def test_cutout_art_pieces_match_their_images():
    pieces = {k: p for k, p in art_pieces().items() if k.startswith("tirol_cutouts/")}
    assert len(pieces) >= 3
    for key, p in pieces.items():
        with Image.open(ROOT / p["image"]) as im:
            assert im.width / im.height == pytest.approx(p["w_mm"] / p["h_mm"], rel=0.01), key


def test_decor_items_are_soft_and_use_their_artwork_size(av1):
    decor = [it for it in av1.items if it.id.startswith("DE_")]
    assert {it.lib.key for it in decor} == {"wall_art", "curtain", "plant"}
    assert all(it.lib.soft for it in decor)
    pieces = art_pieces()
    for it in decor:
        if it.spec.art:
            p = pieces[it.spec.art]
            assert (it.w, it.h) == (p["w_mm"], p["h_mm"]), it.id
        if it.spec.asset:
            assert (ROOT / "assets/furniture" / f"{it.spec.asset}.glb").is_file(), it.id


def test_decor_adds_no_errors_and_curtains_need_no_ceiling_filler(av1):
    findings = check_variant(av1).findings
    decor_findings = [f for f in findings if any(str(i).startswith("DE_") for i in f.ids)]
    assert not [f for f in decor_findings if f.severity == "error"]
    assert not [f for f in decor_findings if "ceiling filler" in f.message]


def test_decor_slot_is_optional():
    av = apply_variant(load_variant("optie_2"))  # no decor part
    assert not [it for it in av.items if it.id.startswith("DE_")]


def test_lighting_fittings_are_exported_for_blender(geo1):
    fits = {e["id"]: e for e in geo1["lighting"]}
    assert not any(e.get("id", "").startswith("LF_out_") for e in geo1["lighting"])  # outdoor: not drawn
    rail = fits["LF_kit_track_susp"]
    assert rail["mount"] == "track" and rail["z"] == 2100 and rail["ceiling"] == 2350
    assert len(rail["points"]) == 5 and rail["color"] == "#BC7231" and rail["accent"] == "#579B64"
    assert fits["LF_din_pendant"]["z"] == 1450
    assert fits["LF_liv_wall_1"]["rotation_deg"] == 90.0  # on W_left's face, facing +x (into the room)
    assert fits["LF_stair"]["rotation_deg"] == 270.0  # on the party wall, facing -x
    json.dumps(geo1["lighting"])  # plain JSON


def test_item_linked_fittings_are_not_drawn_twice(av1, geo1):
    lp = load_lighting("optie_1")
    first = lp.fixtures[0]
    item = next(it for it in av1.items if it.lib.key == "plant")
    linked = lp.model_copy(update={"fixtures": [first.model_copy(update={"item": item.id})]})
    assert fixtures_geometry(linked, {it.id: it for it in av1.items}, geo1) == []


def test_optie_3_garden_curtains_and_window_seat():
    av = apply_variant(load_variant("optie_3"))
    decor = {it.id: it for it in av.items if it.id.startswith("DE_")}
    assert all(it.lib.soft for it in decor.values())
    bad = [f for f in check_variant(av).findings if f.severity != "info" and any(i in decor for i in f.ids)]
    assert bad == []
    bench = next(it for it in av.items if it.id == "L_bench")
    assert decor["DE_seat_pad"].z0 == bench.z0 + bench.h  # lies on the bench, inside its outline
    assert bench.footprint.contains(decor["DE_seat_pad"].footprint)
    table = next(it for it in av.items if it.id == "D_table")
    for k in ("vase", "candles", "bowl"):
        it = decor[f"DE_table_{k}"]
        assert it.z0 == table.z0 + table.h and table.footprint.contains(it.footprint)
    props = {e["id"]: e["prop"] for e in variant_geometry(av)["items"] if e["type"] == "styling"}
    assert props["DE_seat_pad"]["kind"] == "mattress"


def test_prop_belongs_to_styling_items_only():
    with pytest.raises(ValueError, match="styling"):
        ItemSpec(id="X", type="plant", x=0, y=0, prop={"kind": "vase"})
    with pytest.raises(ValueError, match="styling"):
        ItemSpec(id="X", type="styling", x=0, y=0)
