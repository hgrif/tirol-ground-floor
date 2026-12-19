"""Shared pytest fixtures for the Tirol 104 test suite."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from tirol.style import gemini
from tirol.style import ledger as style_ledger


@pytest.fixture(autouse=True)
def _no_render_store(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never touch the machine's shared render store (<git common dir>/tirol-renders); tests that need a store point
    TIROL_RENDER_STORE at a tmp dir themselves."""
    monkeypatch.setenv("TIROL_RENDER_STORE", "off")


@pytest.fixture
def ledger(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isolated spend ledger and API key env vars (never touches the main checkout's .tirol/ or .env)."""
    path = tmp_path / "spend.jsonl"
    monkeypatch.setattr(style_ledger, "ledger_path", lambda: path)
    monkeypatch.setattr(style_ledger, "load_dotenv", lambda path=None: {})
    monkeypatch.setattr(gemini, "load_dotenv", lambda path=None: {})
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_BUDGET_EUR", "20")
    return path


@pytest.fixture
def make_mood_job():
    """Factory creating a synthetic ``gemini.MoodJob`` with on-disk base/exterior images inside a directory."""

    def _build(base_dir: Path, n_ext: int = 1) -> gemini.MoodJob:
        base = base_dir / "eye.png"
        Image.new("RGB", (960, 640), (200, 190, 180)).save(base)
        ext: list[Path] = []
        for i in range(n_ext):
            p = base_dir / f"ext{i}.png"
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
            out_mood=base_dir / "mood" / "living_to_kitchen_mood.png",
        )

    return _build
