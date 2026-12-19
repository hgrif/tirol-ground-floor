"""Fixes from the 2026-12-10 mood-hallucination study (docs/research/mood_hallucinations.md): strict prompt, vertical
framing in the visibility check, additions in the structure judge and the free local diff map. No network."""

from __future__ import annotations

import json

import numpy as np
import pytest

from tirol.paths import outputs
from tirol.plan import ROOT
from tirol.style import gemini
from tirol.style.diffmask import diff_arrays
from tirol.style.judge import judge_prompt, parse_check
from tirol.style.model import load_style
from tirol.style.mood import NO_ADDITIONS, build_mood_prompt, strip_decor
from tirol.style.visibility import CameraSpec, in_vertical_frame, visible_items

# Renders are local only (not tracked since 2026-12-19): tests that plan a job on real base renders skip without them.
needs_renders = pytest.mark.skipif(
    not all(any((ROOT / "derived" / v / "views/tirol_main/eye").glob("*.png")) for v in ("optie_1", "optie_2")),
    reason="local tirol_main renders not present (renders are not tracked in git)",
)


def _geo(variant: str) -> dict:
    return json.loads(outputs(variant, derived=ROOT / "derived").geometry.read_text())


def test_strip_decor_keeps_materials_drops_decor_and_furniture():
    out = strip_decor(load_style("tirol_main").ai_prompt_style)
    assert "walnut" in out and "ikat" in out and "limewash" in out and "RVS" in out
    for word in ("gallery", "pendant", "plants", "ceramics", "sofa", "rug", "chairs", "lived-in"):
        assert word not in out.lower(), word
    assert ". " in out and out.endswith(".")


def test_strict_prompt_closed_inventory_and_no_additions_block():
    geo, style = _geo("optie_2"), load_style("tirol_main")
    loose = build_mood_prompt(geo, style, "living_to_kitchen")
    strict = build_mood_prompt(geo, style, "living_to_kitchen", strict=True, visible=["Kitchen island", "Rug"])
    assert "Recurring & playful motifs" in loose and "Recurring & playful motifs" not in strict
    assert "pendant" in loose and "pendant lamps" in strict  # only in the NOTHING ADDED list
    assert "the ONLY furniture allowed" in strict and "Kitchen island, Rug." in strict
    assert strict.rstrip().endswith(NO_ADDITIONS)  # last word wins with image models
    assert "hotel look" in loose and "hotel look" not in strict
    assert "sofa fabric" in loose and "sofa fabric" not in strict  # loose furniture colour comes from image 1


@needs_renders
def test_plan_job_strict_by_default_without_reference_boards():
    strict = gemini.plan_job("optie_2", "living_to_kitchen", "tirol_main")
    loose = gemini.plan_job("optie_2", "living_to_kitchen", "tirol_main", strict=False)
    assert strict.references == [] and loose.references
    assert "strict" in strict.prompt_source and NO_ADDITIONS in gemini.full_instruction(strict)
    assert "Kitchen island" in strict.visible
    assert "never the room, art, lamps" in gemini.full_instruction(loose)  # product-photo guard in both modes


def test_vertical_frame_drops_item_at_the_camera_feet():
    cam = CameraSpec(location=(0, 0), target=(5000, 0), lens=20.0, z=1550.0, target_z=1050.0)
    assert in_vertical_frame(cam, 3000, 0, 750, 1.5)  # a table across the room
    assert not in_vertical_frame(cam, 600, 0, 750, 1.5)  # a table right under the camera
    assert in_vertical_frame(cam, 600, 2300, 2350, 1.5) is False  # ceiling just above the camera: out of frame
    assert in_vertical_frame(cam, 4000, 2000, 2350, 1.5)  # a pendant across the room


def test_optie_4_dining_to_living_no_longer_sees_the_round_table():
    names = {it.get("name", "") for it, _ in visible_items(_geo("optie_4"), "dining_to_living", 1.5)}
    assert not any("Round dining table" in n for n in names)
    assert any("sofa" in n.lower() for n in names)


def test_judge_fails_on_added_furniture_but_not_on_accessories():
    base = (
        '"camera":"same","walls_openings":"same","windows_glazing":"same","kitchen":"same","score":8,"verdict":"pass"'
    )
    acc = parse_check("{" + base + ',"added":[{"what":"vase","where":"table","kind":"accessory"}]}')
    assert acc.passed
    chk = parse_check("{" + base + ',"added":[{"what":"round table","where":"right foreground","kind":"furniture"}]}')
    assert not chk.passed and "added round table" in chk.summary()
    assert not parse_check("{" + base + ',"added":["gallery wall"]}').passed  # bare strings count as additions


def test_judge_prompt_names_expected_items():
    p = judge_prompt(["Wardrobe (PAX)", "Wardrobe (PAX)", "Rug"])
    assert "Wardrobe (PAX), Rug" in p and '"added"' in p
    assert "{" not in judge_prompt(None).split("ALSO list")[1].split('"added"')[0]  # format braces resolved


def test_diffmask_boxes_an_invented_object_only():
    rng = np.random.default_rng(0)
    base = np.full((640, 960, 3), 200, np.uint8)
    base[300:640, 100:300] = 120  # a cabinet both images share
    mood = base.copy()
    mood += rng.integers(0, 3, mood.shape, dtype=np.uint8)  # sensor noise
    for k in range(6):  # a gallery wall of frames on the plain right wall
        y, x = 120 + 60 * (k // 3), 600 + 70 * (k % 3)
        mood[y : y + 45, x : x + 50] = 40
    res = diff_arrays(base, mood)
    assert res.boxes, res.summary()
    x, y, w, _h = res.boxes[0]
    assert 560 <= x <= 620 and 100 <= y <= 140 and w > 150
    assert diff_arrays(base, base).boxes == []


@pytest.mark.parametrize("cam", ["dining_to_living", "living_to_kitchen"])
def test_visible_names_match_visible_items(cam):
    geo = _geo("optie_4")
    base = outputs("optie_4", derived=ROOT / "derived").view_dir("tirol_main") / "eye" / f"{cam}.png"
    if not base.is_file():
        pytest.skip("no base render")
    assert gemini.visible_names(geo, cam, base) == [
        it.get("name", it.get("type")) for it, _ in visible_items(geo, cam, 1.5)
    ]


@needs_renders
def test_paid_run_stops_without_a_current_edges_pass(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(gemini, "ledger_path", lambda: tmp_path / "spend.jsonl")
    monkeypatch.setattr(gemini, "load_dotenv", lambda path=None: {})
    monkeypatch.setattr(gemini, "edges_pass", lambda *a, **k: (None, "no edges pass"))
    monkeypatch.setattr(gemini, "generate", lambda *a, **k: pytest.fail("must not call the paid API"))
    assert gemini.main(["optie_1", "--cam", "living_to_kitchen", "--yes"]) == 4
    assert "STOP before paying" in capsys.readouterr().out
    assert gemini.main(["optie_1", "--cam", "living_to_kitchen"]) == 0  # the dry run only notes it
