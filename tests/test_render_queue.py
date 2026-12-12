"""Machine-wide render queue + input-hash skip (src/tirol/render_queue.py); no Blender needed."""

from __future__ import annotations

import multiprocessing as mp
import time
from pathlib import Path

import pytest

from tirol import render_queue as rq


@pytest.fixture
def lockdir(tmp_path, monkeypatch):
    d = tmp_path / "locks"
    monkeypatch.setenv("TIROL_RENDER_LOCK_DIR", str(d))
    monkeypatch.setenv("TIROL_RENDER_QUEUE", "on")
    monkeypatch.setenv("TIROL_RENDER_SLOTS", "1")
    return d


def _hold(lock_dir: str, seconds: float, ready) -> None:
    import os

    os.environ["TIROL_RENDER_LOCK_DIR"] = lock_dir
    os.environ["TIROL_RENDER_SLOTS"] = "1"
    with rq.render_slot("other", log=lambda *a, **k: None):
        ready.set()
        time.sleep(seconds)


def test_second_process_waits_for_the_slot(lockdir, monkeypatch):
    monkeypatch.setattr(rq, "POLL_S", 0.05)
    ctx = mp.get_context("spawn")
    ready = ctx.Event()
    p = ctx.Process(target=_hold, args=(str(lockdir), 1.0, ready))
    p.start()
    try:
        assert ready.wait(20)
        msgs: list[str] = []
        t0 = time.monotonic()
        with rq.render_slot("me", log=lambda m, **k: msgs.append(m)) as slot:
            waited = time.monotonic() - t0
        assert slot == 0
        assert waited > 0.3
        assert any("held by: other" in m for m in msgs)
    finally:
        p.join(10)


def test_slot_is_free_again_after_release(lockdir):
    with rq.render_slot("a", log=lambda *a, **k: None) as s1:
        assert s1 == 0
    with rq.render_slot("b", log=lambda *a, **k: None) as s2:
        assert s2 == 0


def test_queue_off(monkeypatch):
    monkeypatch.setenv("TIROL_RENDER_QUEUE", "off")
    with rq.render_slot("x") as slot:
        assert slot is None


def test_identity_args_drop_paths_and_threads():
    args = ["--geometry", "/a/g.json", "--out", "/a/out", "--engine", "cycles", "--threads=4", "--passes-dir", "/p"]
    assert rq.identity_args(args) == ["--engine", "cycles"]


def _tree(root: Path) -> Path:
    (root / "scripts/blender").mkdir(parents=True)
    (root / "scripts/blender/build_model.py").write_text("v1")
    (root / "scripts/blender/run.py").write_text("runner")
    (root / "assets").mkdir()
    (root / "assets/a.glb").write_bytes(b"glb")
    (root / "model/styles").mkdir(parents=True)
    geo = root / "geometry.json"
    geo.write_text("{}")
    return geo


def test_input_key_tracks_inputs_but_not_paths_or_runner(tmp_path):
    geo = _tree(tmp_path)
    args = ["--geometry", str(geo), "--renders-subdir", "views/neutral"]
    k = rq.input_key(geo, args, "blender", root=tmp_path)
    moved = ["--geometry", "/elsewhere/geometry.json", "--renders-subdir", "views/neutral", "--threads", "6"]
    assert rq.input_key(geo, moved, "blender", root=tmp_path) == k
    (tmp_path / "scripts/blender/run.py").write_text("runner v2")
    assert rq.input_key(geo, args, "blender", root=tmp_path) == k
    (tmp_path / "scripts/blender/render_catalog_decor.py").write_text("catalog studio")  # no variant render loads it
    assert rq.input_key(geo, args, "blender", root=tmp_path) == k
    (tmp_path / "scripts/blender/build_model.py").write_text("v2")
    k2 = rq.input_key(geo, args, "blender", root=tmp_path)
    assert k2 != k
    geo.write_text('{"x": 1}')
    assert rq.input_key(geo, args, "blender", root=tmp_path) != k2
    assert rq.input_key(geo, [*args, "--engine", "cycles"], "blender", root=tmp_path) != k2


def test_stamp_roundtrip_per_argument_set(tmp_path):
    views = tmp_path / "views/neutral"
    full = ["--renders-subdir", "views/neutral"]
    only = [*full, "--only", "living_front"]
    assert not rq.is_current(views, full, "k1")
    rq.record(views, full, "k1")
    assert not rq.is_current(views, full, "k1")  # no PNGs yet
    (views / "top_ortho.png").write_bytes(b"png")
    assert rq.is_current(views, full, "k1")
    assert not rq.is_current(views, full, "k2")
    assert not rq.is_current(views, only, "k1")
    rq.record(views, only, "k1")
    assert rq.is_current(views, full, "k1") and rq.is_current(views, only, "k1")
