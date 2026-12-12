"""Gemini Layer-2 mood generator: pricing, budget guard, ledger and a mocked API call (never hits the network)."""

from __future__ import annotations

import io
from types import SimpleNamespace

import pytest
from PIL import Image

from tirol.style import gemini


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    path = tmp_path / "spend.jsonl"
    monkeypatch.setattr(gemini, "ledger_path", lambda: path)
    monkeypatch.setattr(gemini, "load_dotenv", lambda path=None: {})
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_BUDGET_EUR", "20")
    return path


def _job(tmp_path, n_ext=1):
    base = tmp_path / "eye.png"
    Image.new("RGB", (960, 640), (200, 190, 180)).save(base)
    ext = []
    for i in range(n_ext):
        p = tmp_path / f"ext{i}.png"
        Image.new("RGB", (400, 300), (40, 120, 40)).save(p)
        ext.append(p)
    return gemini.MoodJob(
        variant="optie_x",
        style="tirol_main",
        camera="living_to_kitchen",
        base_render=base,
        prompt="STRICT GEOMETRY LOCK\n",
        prompt_source="test",
        references=[],
        samples=[],
        exterior=ext,
        out_mood=tmp_path / "mood" / "living_to_kitchen_mood.png",
    )


def _fake_client(calls, *, with_image=True):
    buf = io.BytesIO()
    Image.new("RGB", (1024, 683), (180, 140, 110)).save(buf, format="PNG")
    part = SimpleNamespace(inline_data=SimpleNamespace(data=buf.getvalue()) if with_image else None)
    resp = SimpleNamespace(
        usage_metadata=SimpleNamespace(prompt_token_count=3000, candidates_token_count=1120, thoughts_token_count=600),
        candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]), finish_reason="STOP")],
    )

    class Models:
        def generate_content(self, **kw):
            calls.append(kw)
            return resp

    class Client:
        def __init__(self, api_key, **_):
            assert api_key == "test-key"
            self.models = Models()

    return Client


def test_estimates_are_conservative_and_ordered():
    flash = gemini.estimate_cost("flash", "1K", 4, 6000)
    pro = gemini.estimate_cost("pro", "2K", 4, 6000)
    assert 0.067 < flash < 0.10  # price page: $0.067 for the 1K image alone
    assert 0.134 < pro < 0.25  # price page: $0.134 for the 2K image alone
    assert gemini.estimate_cost("pro", "4K", 4, 6000) > pro
    # €20 buys at least ~60 Pro 2K shots and ~100 Flash 1K shots at these worst-case prices
    assert 20 / pro > 60 and 20 / flash > 100


def test_generate_writes_mood_and_ledger(tmp_path, ledger, monkeypatch):
    from google import genai

    calls: list = []
    monkeypatch.setattr(genai, "Client", _fake_client(calls))
    job = _job(tmp_path, n_ext=2)
    entry = gemini.generate(job, "flash", "1K")  # explicit flash still allowed
    assert job.out_mood.is_file()
    assert not (job.out_mood.parent / "living_to_kitchen_compare.png").exists()
    assert len(calls) == 1 and calls[0]["model"] == "gemini-3.1-flash-image"
    assert len(calls[0]["contents"]) == 1 + 3  # instruction + base + 2 site photos
    assert entry["ok"] and entry["cost_eur"] == gemini.usage_cost("flash", 3000, 1120, 600)
    assert entry["output_tokens"] == 1720 and entry["thinking_tokens"] == 600
    assert gemini.spent_eur() == entry["cost_eur"]


def test_budget_cap_blocks_before_calling_api(tmp_path, ledger, monkeypatch):
    from google import genai

    calls: list = []
    monkeypatch.setattr(genai, "Client", _fake_client(calls))
    gemini.append_ledger({"cost_eur": 19.95})
    with pytest.raises(gemini.BudgetExceeded):
        gemini.generate(_job(tmp_path), "pro", "2K")
    assert calls == []
    assert len(gemini.read_ledger()) == 1


def test_no_image_is_still_charged(tmp_path, ledger, monkeypatch):
    from google import genai

    monkeypatch.setattr(genai, "Client", _fake_client([], with_image=False))
    with pytest.raises(RuntimeError, match="no image"):
        gemini.generate(_job(tmp_path), "flash", "1K")
    (entry,) = gemini.read_ledger()
    assert not entry["ok"] and entry["cost_eur"] > 0


def test_cli_dry_run_by_default_and_shot_limit(ledger, monkeypatch, capsys):
    monkeypatch.setattr(gemini, "generate", lambda *a, **k: pytest.fail("paid call in dry run"))
    assert gemini.main(["optie_1"]) == 0
    out = capsys.readouterr().out
    assert "dry run" in out
    for cam in ("living_to_kitchen", "living_front", "dining_wide", "dining_to_living"):
        assert f"optie_1/{cam}:" in out
    with pytest.raises(SystemExit, match="max-images"):
        gemini.main(["optie_1", "--cam", "a,b,c,d,e"])


def test_dining_to_living_uses_kitchen_dining_reference_board():
    from tirol.style import load_style

    style = load_style("tirol_main")
    assert "dining_to_living" in gemini.HERO_CAMERAS
    assert len(gemini.HERO_CAMERAS) <= gemini.DEFAULT_MAX_IMAGES
    refs = gemini.reference_boards(style, "dining_to_living")
    assert [p.name for p in refs] == ["ref_kitchen_dining.png"]


def test_load_dotenv_does_not_override_environment(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# comment\nGEMINI_API_KEY='from-file'\nexport GEMINI_BUDGET_EUR=12\n")
    monkeypatch.setenv("GEMINI_API_KEY", "from-env")
    monkeypatch.setenv("GEMINI_BUDGET_EUR", "placeholder")  # register for restore, then remove
    monkeypatch.delenv("GEMINI_BUDGET_EUR")
    found = gemini.load_dotenv(env)
    assert found == {"GEMINI_API_KEY": "from-file", "GEMINI_BUDGET_EUR": "12"}
    import os

    assert os.environ["GEMINI_API_KEY"] == "from-env"
    assert gemini.budget_eur() == 12.0


def test_plan_job_defaults_to_fresh_prompt_with_binding_floor_and_sample():
    job = gemini.plan_job("optie_1", "living_to_kitchen", "tirol_main")
    assert job.prompt_source.startswith("build_mood_prompt")
    assert "FLOOR (binding)" in job.prompt and "NOT herringbone" in job.prompt
    assert [name for name, _ in job.samples] == ["floor"]
    assert job.samples[0][1].name == "floor_kubus_oak_140.jpg"
    text = gemini.full_instruction(job)
    assert "floor material sample" in text
    assert job.images[0] == job.base_render and len(job.images) == job.n_images


def test_cli_defaults_to_nano_banana_3_2k(ledger, monkeypatch, capsys):
    gemini.main(["optie_1", "--cam", "living_to_kitchen"])
    assert "gemini-nano-banana-3 @ 2K" in capsys.readouterr().out


# ---------------------------------------------------------------- structure lock (edges pass, judge, retries)


def test_nano_banana_3_estimate_is_cheaper_than_pro():
    nb3 = gemini.estimate_cost("nb3", "2K", 6, 9000)
    assert nb3 >= gemini.usage_cost("nb3", 13026, 1680, 4319 - 1680) - 0.005  # largest call measured 2026-12-10
    assert nb3 < 0.12
    assert nb3 < gemini.estimate_cost("pro", "2K", 6, 9000)
    assert gemini.MODELS["nb3"].model_id == "gemini-nano-banana-3"


def test_thinking_is_priced_below_image_output():
    # price page 2026-12-12: $1.50 input, $30 image output, $7.50 thinking per M; a 2K image is 1680 tokens
    assert gemini.usage_cost("nb3", 0, 1680) == 0.0504
    assert gemini.usage_cost("nb3", 8444, 1680, 1082) == pytest.approx(0.0712, abs=1e-4)


def test_parse_check_forces_fail_on_any_hard_difference():
    from tirol.style.judge import parse_check

    ok = parse_check('{"camera":"same","walls_openings":"same","windows_glazing":"minor","kitchen":"same",'
                     '"differences":[],"score":8,"verdict":"pass"}')  # fmt: skip
    assert ok.passed and ok.score == 8
    bad = parse_check('{"camera":"same","walls_openings":"same","windows_glazing":"different","kitchen":"same",'
                      '"differences":["window added"],"score":6,"verdict":"pass"}')  # fmt: skip
    assert not bad.passed and "window added" in bad.summary()
    assert not parse_check('{"camera":"different","verdict":"pass","score":7}').passed


def test_edges_pass_is_sent_second_and_only_when_current(tmp_path):
    import os

    geo = tmp_path / "geometry.json"
    geo.write_text("{}")
    edges = tmp_path / "passes" / "living_to_kitchen" / "edges.png"
    assert gemini.edges_pass(tmp_path / "passes", "living_to_kitchen", geo) == (None, "no edges pass")
    edges.parent.mkdir(parents=True)
    Image.new("RGB", (960, 640), "white").save(edges)
    os.utime(edges, (geo.stat().st_mtime - 100, geo.stat().st_mtime - 100))
    assert gemini.edges_pass(tmp_path / "passes", "living_to_kitchen", geo)[0] is None  # stale
    os.utime(edges, None)
    assert gemini.edges_pass(tmp_path / "passes", "living_to_kitchen", geo) == (edges, "")

    job = _job(tmp_path, n_ext=0)
    job.edges = edges
    assert job.images[:2] == [job.base_render, edges] and job.n_images == 2
    assert "Image 2: pixel-aligned line drawing" in gemini.full_instruction(job)


def _fake_run(monkeypatch, verdicts):
    """generate() writes a file; check_structure() answers the next verdict; both record calls."""
    from tirol.style import judge

    calls = {"gen": [], "chk": []}

    def fake_generate(job, model, size, *, budget=None, out=None):
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (64, 48), (len(calls["gen"]) * 40, 0, 0)).save(out)
        calls["gen"].append(out)
        return {"cost_eur": 0.05}

    def fake_check(base, mood, **kw):
        v = verdicts[len(calls["chk"])]
        calls["chk"].append(mood)
        return judge.StructureCheck(verdict=v, score=7 if v == "pass" else 3 + len(calls["chk"]), cost_eur=0.004)

    monkeypatch.setattr(gemini, "generate", fake_generate)
    monkeypatch.setattr(judge, "check_structure", fake_check)
    return calls


def test_run_job_retries_until_the_structure_check_passes(tmp_path, ledger, monkeypatch):
    calls = _fake_run(monkeypatch, ["fail", "pass"])
    job = _job(tmp_path, n_ext=0)
    r = gemini.run_job(job, "nb3", "2K", retries=1, attempts_dir=tmp_path / "att", log=lambda *_: None)
    assert r["passed"] and r["attempts"] == 2 and r["published"] == job.out_mood
    assert [p.name for p in calls["gen"]] == ["living_to_kitchen_1.png", "living_to_kitchen_2.png"]
    assert job.out_mood.read_bytes() == calls["gen"][1].read_bytes()
    assert gemini.check_path(job.out_mood).is_file()


def test_run_job_keeps_existing_mood_when_every_attempt_fails(tmp_path, ledger, monkeypatch):
    _fake_run(monkeypatch, ["fail", "fail"])
    job = _job(tmp_path, n_ext=0)
    job.out_mood.parent.mkdir(parents=True)
    Image.new("RGB", (8, 8), "blue").save(job.out_mood)
    before = job.out_mood.read_bytes()
    r = gemini.run_job(job, "nb3", "2K", retries=1, attempts_dir=tmp_path / "att", log=lambda *_: None)
    assert r["passed"] is False and r["published"] is None and r["best"].name == "living_to_kitchen_2.png"
    assert job.out_mood.read_bytes() == before

    _fake_run(monkeypatch, ["fail"])
    r = gemini.run_job(
        job, "nb3", "2K", retries=0, keep_failed=True, attempts_dir=tmp_path / "att", log=lambda *_: None
    )
    assert r["published"] == job.out_mood and job.out_mood.read_bytes() != before


def test_cli_dry_run_counts_retries_and_checks(ledger, monkeypatch, capsys):
    monkeypatch.setattr(gemini, "run_job", lambda *a, **k: pytest.fail("paid call in dry run"))
    assert gemini.main(["optie_1", "--cam", "living_to_kitchen", "--model", "nb3"]) == 0
    out = capsys.readouterr().out
    assert "gemini-nano-banana-3" in out and "up to 2 attempt(s)" in out and "dry run" in out
