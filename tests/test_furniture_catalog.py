"""Furniture catalog, decor section (scripts/build_furniture_catalog.py): the cards follow the options and the trials.
No Blender: only the page data, not the pictures."""

import json
import sys

import pytest

from tirol.design.apply import apply_variant, list_variants, load_variant
from tirol.design.art import art_pieces
from tirol.plan import ROOT
from tirol.trials import list_trials, load_trial

sys.path.insert(0, str(ROOT / "scripts"))
import build_furniture_catalog as catalog


@pytest.fixture(scope="module")
def cards():
    return catalog.decor_cards()


def labels(card) -> set[str]:
    return {u["label"] for u in card["usage"]}


def test_every_artwork_has_a_card(cards):
    art = {c["key"]: c for c in cards if c["group"] == "Art"}
    want = {"art_" + k.replace("/", "_") for k in art_pieces() if not k.startswith("colour_block/")}
    assert set(art) == want | {"art_colour_block"}
    assert "In option 1" in labels(art["art_tirol_cutouts_dining_leaves"])


def test_every_kind_in_use_has_a_card(cards):
    kinds = {p.kind for n in list_trials() for p in load_trial(n).props}
    for v in list_variants():
        for it in apply_variant(load_variant(v)).items:
            if it.lib.key == "styling":
                kinds.add(it.spec.prop.kind)
            elif it.lib.key in ("wall_light", "floor_lamp", "plant", "plant_hanging", "wall_art"):
                kinds.add(f"item:{it.lib.key}")
            elif it.lib.key == "curtain":
                kinds.add("curtain")
    assert kinds <= {k for c in cards for k in c["kinds"]}
    assert all(c["group"] in catalog.GROUPS and c["size"] and c["what"] for c in cards)


def test_usage_labels(cards):
    by_key = {c["key"]: c for c in cards}
    # coral_dining is adopted: its pieces are option 3's, no longer a trial
    assert "In option 3" in labels(by_key["art_trial_prints_meadow"])
    assert not {"Trial for option 3", "Tried for option 3, not kept"} & labels(by_key["art_trial_prints_meadow"])
    assert "In option 3" in labels(by_key["curtain_d9776a"])
    # tiled_hall is a trial on option 1
    assert "Trial for option 1" in labels(by_key["wall_panel_patchwork"])


def test_usage_of_adopted_and_unused_pieces():
    def piece(status):
        return {"use": {"status": status, "variant": "optie_3", "title": "T"}}

    assert [u["label"] for u in catalog._usage([piece("adopted"), piece("option")])] == ["In option 3"]
    assert [u["label"] for u in catalog._usage([piece("adopted")])] == ["Tried for option 3, not kept"]
    assert [u["label"] for u in catalog._usage([{"use": None}])] == ["Not used yet"]


def test_a_kind_without_a_builder_fails_loudly():
    with pytest.raises(SystemExit, match="cannot build"):
        catalog._piece({"id": "x", "kind": "no_such_thing", "w": 1, "d": 1, "h": 1}, None)


def test_a_new_kind_gets_a_card_by_itself(monkeypatch):
    kinds = {k: v for k, v in catalog.KINDS.items() if k != "slat_bench"}
    monkeypatch.setattr(catalog, "KINDS", kinds)
    (card,) = [c for c in catalog.decor_cards() if c["kinds"] == ["slat_bench"]]
    assert card["group"] == catalog.NEW_GROUP and card["name"].startswith("Slat bench") and card["job"]["parts"]


def test_own_models_are_all_on_the_page():
    assert set(catalog.ORDER) == set(catalog.OWN_GLBS)
    json.dumps(catalog.decor_cards())  # page data stays plain JSON


def test_inline_missing_render_gives_actionable_error(monkeypatch, tmp_path):
    monkeypatch.setattr(catalog, "OUT", tmp_path)
    with pytest.raises(SystemExit, match="without --no-render"):
        catalog._inline("renders/missing_front.png")
    with pytest.raises(SystemExit, match="without --no-render"):
        catalog._inline("decor/missing_card.jpg")
