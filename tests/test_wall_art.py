"""Named artworks on wall_art items (`art`: assets/art/<set>/manifest.json, scripts/make_wall_art.py)."""

import pytest
from PIL import Image

from tirol.design.apply import apply_variant, items_geometry, load_variant
from tirol.design.art import art_pieces
from tirol.design.ops import OpError, prepare
from tirol.plan import ROOT


def test_manifest_pieces_have_images_and_sizes():
    pieces = art_pieces()
    assert len([k for k in pieces if k.startswith("colour_block/")]) == 9
    for key, p in pieces.items():
        assert p["shape"] in ("rect", "round"), key
        with Image.open(ROOT / p["image"]) as im:
            # the crop keeps the piece's proportions (discs: a square)
            assert im.width / im.height == pytest.approx(p["w_mm"] / p["h_mm"], rel=0.08), key
        if p["shape"] == "round":
            assert p["w_mm"] == p["h_mm"]


@pytest.mark.parametrize("variant", ["optie_3"])  # optie_2 has the canvas pair of its decor part instead
def test_colour_block_group_hangs_on_the_end_wall(variant):
    av = apply_variant(load_variant(variant))
    art = [it for it in av.items if it.lib.key == "wall_art" and it.id.startswith("L_art_")]  # not the decor part
    assert sorted(it.spec.art for it in art) == sorted(k for k in art_pieces() if k.startswith("colour_block/"))
    pieces = art_pieces()
    for it in art:
        p = pieces[it.spec.art]
        assert (it.w, it.h) == (p["w_mm"], p["h_mm"])
        assert it.spec.x == pytest.approx(it.d / 2) and it.spec.rotation == 90  # back on W_left's face, facing +x
        assert it.z0 >= 900 and it.z0 + it.h <= 2450 - 200  # above the sofa back, clear of the 2.45 m ceiling
    geo = {g["id"]: g for g in items_geometry(art)}
    assert all(geo[it.id]["art"] == it.spec.art for it in art)


def test_unknown_artwork_is_refused():
    with pytest.raises((OpError, ValueError)):
        prepare(["place", "optie_2", "wall_art", "--x", "15", "--y", "4500", "--rot", "90", "--w", "300",
                 "--d", "30", "--art", "colour_block/nope"])  # fmt: skip
    ws, _ = prepare(["place", "optie_2", "wall_art", "--x", "15", "--y", "4500", "--rot", "90", "--w", "300",
                     "--d", "30", "--z0", "1200", "--art", "colour_block/peach"])  # fmt: skip
    (e,) = [i for i in ws.doc("living/sofa_play_zone")["items"] if i["type"] == "wall_art" and i["y"] == 4500]
    assert e["art"] == "colour_block/peach" and e["z0"] == 1200
