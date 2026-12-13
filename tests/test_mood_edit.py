"""Mood edits (`tirol mood --fix / --add`): regions, masks, what is sent, judging and publishing. No network."""

from __future__ import annotations

import base64
import io
from types import SimpleNamespace

import pytest
from PIL import Image
from test_gemini_mood import _job, ledger  # noqa: F401

from tirol.style import edit, gemini, judge

GREY, RED = (120, 120, 120), (200, 0, 0)
BOX = (0.25, 0.25, 0.5, 0.5)


@pytest.fixture
def mood(tmp_path):
    job = _job(tmp_path, n_ext=0)
    job.out_mood.parent.mkdir(parents=True)
    Image.new("RGB", (1248, 832), GREY).save(job.out_mood)
    return job


@pytest.fixture
def api(monkeypatch):
    """Fake client that returns a fully red picture."""
    from google import genai

    calls: list[dict] = []

    def generate_content(**kw):
        calls.append(kw)
        buf = io.BytesIO()
        Image.new("RGB", (1248, 832), RED).save(buf, format="PNG")
        part = SimpleNamespace(inline_data=SimpleNamespace(data=buf.getvalue()))
        return SimpleNamespace(
            usage_metadata=SimpleNamespace(
                prompt_token_count=2500, candidates_token_count=1120, thoughts_token_count=400
            ),
            candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]), finish_reason="STOP")],
        )

    def create(**kw):
        calls.append(kw)
        buf = io.BytesIO()
        Image.new("RGB", (1248, 832), RED).save(buf, format="PNG")
        usage = SimpleNamespace(
            total_input_tokens=2500, total_output_tokens=1120, total_thought_tokens=400, total_tokens=4020
        )
        picture = SimpleNamespace(data=base64.b64encode(buf.getvalue()).decode())
        return SimpleNamespace(usage=usage, output_image=picture, status="completed", errors=None, output_text=None)

    client = SimpleNamespace(
        models=SimpleNamespace(generate_content=generate_content), interactions=SimpleNamespace(create=create)
    )
    monkeypatch.setattr(genai, "Client", lambda **_: client)
    return calls


def _judge(monkeypatch, *verdicts):
    seen: list[dict] = []

    def check(base, picture, **kw):
        seen.append(kw)
        return judge.StructureCheck(verdict=verdicts[len(seen) - 1], score=5, cost_eur=0.004)

    monkeypatch.setattr(judge, "check_structure", check)
    return seen


def test_parse_box():
    assert edit.parse_box("0.1,0.2,0.3,0.4") == (0.1, 0.2, 0.3, 0.4)
    assert edit.parse_box("diff:2", [(0, 0, 1, 1), BOX]) == BOX
    for bad in ("0.3,0.2,0.1,0.4", "0,0,1,1.2", "0,0,1", "a,b,c,d", "diff:3", "diff:x", "diff:0"):
        with pytest.raises(ValueError):
            edit.parse_box(bad, [BOX, BOX])


def test_mask_is_binary_matches_the_picture_and_is_grown():
    m = edit.box_mask((1000, 600), [BOX])
    assert m.size == (1000, 600) and {v for _, v in m.getcolors()} == {0, 255}
    assert m.getbbox() == (238, 138, 513, 313)  # 12 px (1.2 % of the width) around 250,150 - 500,300


def test_send_size_stays_under_the_mask_limit():
    assert edit._send_size((2496, 1664)) == (2496, 1664)
    w, h = edit._send_size((2528, 1696))
    assert w * h <= edit.MAX_PIXELS and w / h == pytest.approx(2528 / 1696, abs=0.002)
    with pytest.raises(ValueError):
        edit._send_size((800, 400))


def test_masked_fix_sends_base_and_mask_and_keeps_the_rest(mood, ledger, api, tmp_path, monkeypatch):  # noqa: F811
    seen = _judge(monkeypatch, "pass")
    job = edit.plan_edit(mood, "bare white plaster", boxes=["0.25,0.25,0.5,0.5"], use_base=True)
    assert job.n_images == 3
    r = edit.run_edit(job, attempts_dir=tmp_path / "att", log=lambda *_: None)
    (call,) = api
    items = call["input"]
    roles = [i["annotations"][0]["reference_type"] for i in items if "annotations" in i]
    assert roles == ["base_image", "mask"] and call["store"] is False
    assert items[2] == {"type": "text", "text": "3D render:"}
    assert all(i["mime_type"] == "image/png" for i in items[:2])
    with Image.open(io.BytesIO(base64.b64decode(items[1]["data"]))) as mask:
        assert mask.size == (1248, 832)
    assert "image_size" not in call["response_format"] and call["model"] == "gemini-nano-banana-3"
    # published over the mood: red inside the box, the very same pixels elsewhere; the old picture is kept
    assert r["published"] == mood.out_mood
    with Image.open(mood.out_mood) as im:
        assert im.size == (1248, 832) and im.getpixel((468, 312)) == RED
        assert im.getpixel((20, 20)) == GREY and im.getpixel((1000, 700)) == GREY
    with Image.open(tmp_path / "att" / "living_to_kitchen_1_before.png") as old:
        assert old.getpixel((468, 312)) == GREY
    assert seen[0]["request"] == "bare white plaster" and seen[0]["request_adds"] is False
    (entry,) = gemini.read_ledger()
    assert entry["camera"] == "living_to_kitchen [fix]" and (entry["output_tokens"], entry["thinking_tokens"]) == (
        1520,
        400,
    )


def test_add_leaves_the_plan_true_mood_alone(mood, ledger, api, tmp_path, monkeypatch):  # noqa: F811
    seen = _judge(monkeypatch, "pass")
    before = mood.out_mood.read_bytes()
    ref = tmp_path / "basket.jpg"
    Image.new("RGB", (300, 300), "brown").save(ref)
    job = edit.plan_edit(mood, "a woven basket", add=True, boxes=["0.25,0.25,0.5,0.5"], refs=[ref])
    r = edit.run_edit(job, attempts_dir=tmp_path / "att", log=lambda *_: None)
    assert r["published"].name == "living_to_kitchen_decor.png" and mood.out_mood.read_bytes() == before
    assert seen[0]["request_adds"] is True
    texts = [i["text"] for i in api[0]["input"] if i["type"] == "text"]
    assert texts[0] == "Reference photo 1:" and "Add this one thing once" in texts[-1]
    # a second item can build on the first
    again = edit.plan_edit(mood, "a vase", add=True, source_tag="decor")
    assert again.source == r["published"] == again.dest
    with pytest.raises(ValueError):
        edit.plan_edit(mood, "a vase", add=True, tag="mood")


def test_failed_edit_is_not_published_unless_asked(mood, ledger, api, tmp_path, monkeypatch):  # noqa: F811
    before = mood.out_mood.read_bytes()
    job = edit.plan_edit(mood, "bare wall")
    _judge(monkeypatch, "fail", "fail")
    r = edit.run_edit(job, retries=1, attempts_dir=tmp_path / "att", log=lambda *_: None)
    assert len(api) == 2 and r["published"] is None and mood.out_mood.read_bytes() == before
    assert api[0]["config"].image_config.image_size == "1K"  # text edit: no mask, size of the source
    _judge(monkeypatch, "fail")
    r = edit.run_edit(job, keep_failed=True, attempts_dir=tmp_path / "att", log=lambda *_: None)
    assert r["published"] == mood.out_mood and mood.out_mood.read_bytes() != before


def test_budget_blocks_an_edit_before_the_call(mood, ledger, api, tmp_path):  # noqa: F811
    gemini.append_ledger({"cost_eur": 19.95})
    with pytest.raises(gemini.BudgetExceeded):
        edit.run_edit(edit.plan_edit(mood, "x"), attempts_dir=tmp_path / "att", log=lambda *_: None)
    assert api == []


def test_judge_knows_the_request():
    assert "request_done" not in judge.judge_prompt(None)
    fix, add = judge.judge_prompt(None, "bare {wall}"), judge.judge_prompt(None, "a basket", True)
    assert "<<bare {wall}>>" in fix and "is wanted" not in fix and "is wanted" in add
    ok = '{"camera": "same", "verdict": "pass", "score": 9, "request_done": %s}'
    assert judge.parse_check(ok % "true").passed
    undone = judge.parse_check(ok % "false")
    assert not undone.passed and "requested edit not visible" in undone.summary()


def test_cli_dry_run_and_bad_combinations(mood, ledger, api, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(gemini, "plan_job", lambda *a, **k: mood)
    assert gemini.main(["optie_x", "--cam", "living_to_kitchen", "--fix", "bare ceiling"]) == 0
    out = capsys.readouterr().out
    assert "dry run" in out and "1 attempt(s)" in out and "thinking minimal" in out and api == []
    for bad in (
        ["--fix", "x"],  # default = several cameras
        ["--cam", "a", "--fix", "x", "--model", "pro"],
        ["--cam", "a", "--box", "0,0,1,1"],
        ["--cam", "a", "--fix", "x", "--box", "1,1,0,0"],
    ):
        with pytest.raises(SystemExit):
            gemini.main(["optie_x", *bad])


def test_tier_handles_1k_2k_and_4k_images(tmp_path, ledger, api, monkeypatch):  # noqa: F811
    assert edit._tier((1248, 832)) == "1K"
    assert edit._tier((1600, 1067)) == "1K"
    assert edit._tier((2496, 1664)) == "2K"
    assert edit._tier((2528, 1696)) == "2K"
    assert edit._tier((2752, 1536)) == "2K"
    assert edit._tier((3840, 2560)) == "4K"
    assert edit._tier((4992, 3328)) == "4K"

    # A 4K source image estimates and requests 4K on unmasked text edits (no silent downscale to 2K)
    job_4k = _job(tmp_path, n_ext=0)
    job_4k.out_mood.parent.mkdir(parents=True)
    Image.new("RGB", (3840, 2560), GREY).save(job_4k.out_mood)
    ed = edit.plan_edit(job_4k, "bare wall")
    assert edit.estimate(ed) == gemini.estimate_cost(edit.MODEL, "4K", ed.n_images, len(edit.instruction(ed)))
    assert edit.estimate(ed) > gemini.estimate_cost(edit.MODEL, "2K", ed.n_images, len(edit.instruction(ed)))

    seen = _judge(monkeypatch, "pass")
    edit.run_edit(ed, budget=15.0, attempts_dir=tmp_path / "att", log=lambda *_: None)
    assert api[0]["config"].image_config.image_size == "4K"
    assert seen[0]["budget"] == 15.0
    (entry,) = gemini.read_ledger()
    assert entry["image_size"] == "4K"
