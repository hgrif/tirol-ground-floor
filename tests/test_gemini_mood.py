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
        usage_metadata=SimpleNamespace(prompt_token_count=3000, candidates_token_count=1120, thoughts_token_count=0),
        candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]), finish_reason="STOP")],
    )

    class Models:
        def generate_content(self, **kw):
            calls.append(kw)
            return resp

    class Client:
        def __init__(self, api_key):
            assert api_key == "test-key"
            self.models = Models()

    return Client


def test_estimates_are_conservative_and_ordered():
    flash = gemini.estimate_cost("flash", "1K", 4, 6000)
    pro = gemini.estimate_cost("pro", "2K", 4, 6000)
    assert 0.11 < flash < 0.20  # measured: €0.105 for a Flash 1K shot (2026-12-04)
    assert 0.20 < pro < 0.35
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
    assert entry["ok"] and entry["cost_eur"] == gemini.usage_cost("flash", 3000, 1120)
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
    assert job.samples[0][1].name == "floor_versailles_oak_600.jpg"
    text = gemini.full_instruction(job)
    assert "floor material sample" in text
    assert job.images[0] == job.base_render and len(job.images) == job.n_images


def test_cli_defaults_to_pro_2k(ledger, monkeypatch, capsys):
    gemini.main(["optie_1", "--cam", "living_to_kitchen"])
    assert "gemini-3-pro-image @ 2K" in capsys.readouterr().out
