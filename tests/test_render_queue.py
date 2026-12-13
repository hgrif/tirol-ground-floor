"""Machine-wide render queue + input-hash skip (src/tirol/render_queue.py); no Blender needed."""

from __future__ import annotations

import concurrent.futures
import importlib.util
import json
import multiprocessing as mp
import sys
import threading
import time
from pathlib import Path

import pytest

from tirol import render_queue as rq
from tirol.paths import outputs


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


def test_identity_args_and_stamp_key_canonicalize_order_equals_and_only(tmp_path):
    geo = _tree(tmp_path)
    a = ["--style=tirol_main", "--only=birdseye,top_ortho", "--angles=0", "--exposure", "-0.5", "--glb"]
    b = [
        "--glb",
        "--angles",
        "0",
        "--exposure=-0.5",
        "--only",
        "top_ortho, birdseye, top_ortho",
        "--style",
        "tirol_main",
    ]
    assert rq.identity_args(a) == rq.identity_args(b)
    assert rq.identity_args(a) == [
        "--angles",
        "0",
        "--exposure",
        "-0.5",
        "--glb",
        "--only",
        "birdseye,top_ortho",
        "--style",
        "tirol_main",
    ]
    assert rq.stamp_key(a) == rq.stamp_key(b)
    assert rq.input_key(geo, a, "blender", root=tmp_path) == rq.input_key(geo, b, "blender", root=tmp_path)
    assert rq.stamp_key([]) == "(default)"
    assert rq.identity_args(["(default)"]) == []


def test_input_key_tracks_nested_items_shared_src_and_excludes_non_render_scripts(tmp_path):
    geo = _tree(tmp_path)
    (tmp_path / "scripts/blender/items").mkdir(parents=True)
    rug_py = tmp_path / "scripts/blender/items/rug_shag_pink.py"
    rug_py.write_text("rug v1")
    (tmp_path / "src/tirol/design").mkdir(parents=True)
    cameras_py = tmp_path / "src/tirol/cameras.py"
    stair_py = tmp_path / "src/tirol/stair.py"
    library_py = tmp_path / "src/tirol/design/library.py"
    seating_py = tmp_path / "src/tirol/design/seating.py"
    cameras_py.write_text("cameras v1")
    stair_py.write_text("stair v1")
    library_py.write_text("library v1")
    seating_py.write_text("seating v1")

    args = ["--renders-subdir", "views/neutral"]
    k0 = rq.input_key(geo, args, "blender", root=tmp_path)

    # All non-render scripts are ignored
    for script in ("build_item_glbs.py", "render_catalog.py", "make_people.py", "render_trial.py"):
        (tmp_path / "scripts/blender" / script).write_text(f"{script} changed")
    assert rq.input_key(geo, args, "blender", root=tmp_path) == k0

    # Nested item script IS hashed
    rug_py.write_text("rug v2 changed")
    k1 = rq.input_key(geo, args, "blender", root=tmp_path)
    assert k1 != k0

    # Shared pure-Python geometry / camera / library helpers ARE hashed
    stair_py.write_text("stair v2 changed")
    k2 = rq.input_key(geo, args, "blender", root=tmp_path)
    assert k2 != k1

    seating_py.write_text("seating v2 changed")
    k3 = rq.input_key(geo, args, "blender", root=tmp_path)
    assert k3 != k2

    cameras_py.write_text("cameras v2 changed")
    k4 = rq.input_key(geo, args, "blender", root=tmp_path)
    assert k4 != k3

    library_py.write_text("library v2 changed")
    k5 = rq.input_key(geo, args, "blender", root=tmp_path)
    assert k5 != k4


def test_input_key_scopes_styles_backdrops_and_style_textures(tmp_path):
    geo = _tree(tmp_path)
    (tmp_path / "assets/textures").mkdir(parents=True)
    (tmp_path / "assets/hdri").mkdir(parents=True)
    (tmp_path / "data/converted/tuin").mkdir(parents=True)

    used_tex = tmp_path / "assets/textures/used_floor.jpg"
    unused_tex = tmp_path / "assets/textures/unused_floor.jpg"
    hdri = tmp_path / "assets/hdri/sky.hdr"
    backdrop = tmp_path / "data/converted/tuin/rear_garden_backdrop.png"
    used_tex.write_bytes(b"tex1")
    unused_tex.write_bytes(b"unused1")
    hdri.write_bytes(b"hdri1")
    backdrop.write_bytes(b"garden1")

    parent_style = tmp_path / "model/styles/parent.json"
    child_style = tmp_path / "model/styles/child.json"
    other_style = tmp_path / "model/styles/other.json"
    parent_style.write_text(
        json.dumps(
            {
                "name": "parent",
                "exterior": {"rear_view_backdrop": "data/converted/tuin/rear_garden_backdrop.png"},
                "lighting": {"hdri": "assets/hdri/sky.hdr"},
                "materials": {"floor": {"texture": "assets/textures/used_floor.jpg"}},
            }
        )
    )
    child_style.write_text(json.dumps({"name": "child", "extends": "parent", "materials": {}}))
    other_style.write_text(json.dumps({"name": "other"}))

    # Neutral mode ignores all styles, style textures, HDRIs, and exterior backdrops
    neutral_args = ["--renders-subdir", "views/neutral"]
    kn0 = rq.input_key(geo, neutral_args, "blender", root=tmp_path)
    other_style.write_text(json.dumps({"name": "other", "v": 2}))
    used_tex.write_bytes(b"tex2-different-len")
    hdri.write_bytes(b"hdri2-different-len")
    backdrop.write_bytes(b"garden2-different-len")
    assert rq.input_key(geo, neutral_args, "blender", root=tmp_path) == kn0

    # Styled mode tracks child, its extends parent, its textures/HDRI, and its exterior backdrops — not unrelated files
    styled_args = ["--style", "child", "--renders-subdir", "views/child"]
    ks0 = rq.input_key(geo, styled_args, "blender", root=tmp_path)

    # Unrelated style & unrelated texture do not affect child
    other_style.write_text(json.dumps({"name": "other", "v": 3}))
    unused_tex.write_bytes(b"unused2-changed")
    assert rq.input_key(geo, styled_args, "blender", root=tmp_path) == ks0

    # Inherited exterior backdrop DOES affect child
    backdrop.write_bytes(b"garden3-updated-backdrop")
    ks1 = rq.input_key(geo, styled_args, "blender", root=tmp_path)
    assert ks1 != ks0

    # Referenced texture DOES affect child
    used_tex.write_bytes(b"tex3-updated-floor")
    ks2 = rq.input_key(geo, styled_args, "blender", root=tmp_path)
    assert ks2 != ks1

    # Parent style in extends chain DOES affect child
    parent_style.write_text(
        json.dumps(
            {
                "name": "parent",
                "title": "updated",
                "exterior": {"rear_view_backdrop": "data/converted/tuin/rear_garden_backdrop.png"},
                "lighting": {"hdri": "assets/hdri/sky.hdr"},
                "materials": {"floor": {"texture": "assets/textures/used_floor.jpg"}},
            }
        )
    )
    ks3 = rq.input_key(geo, styled_args, "blender", root=tmp_path)
    assert ks3 != ks2


def test_is_current_checks_expected_outputs_and_rejects_overview_only(tmp_path):
    out = tmp_path / "derived/optie_1"
    views = out / "views/tirol_main"
    model = out / "model"
    geo = out / "geometry.json"
    out.mkdir(parents=True)
    geo.write_text(
        json.dumps(
            {
                "variant": {
                    "name": "optie_1",
                    "cameras": {"living_front": {"location": [0, 0, 1500], "target": [1000, 1000, 1000]}},
                }
            }
        )
    )

    args = ["--style", "tirol_main", "--only", "top_ortho,birdseye", "--angles", "0"]
    rq.record(views, args, "k1")

    # Fallback mode rejects overview.png-only directory
    (views / "overview.png").write_bytes(b"sheet")
    assert not rq.is_current(views, args, "k1")

    exp = rq.expected_outputs(geo, views, args, out)
    assert exp == [model / "model_tirol_main.blend", views / "top_ortho.png", views / "birdseye.png"]

    # Missing birdseye.png or .blend -> not current
    (views / "top_ortho.png").write_bytes(b"png")
    assert not rq.is_current(views, args, "k1", expected_outputs=exp)
    (views / "birdseye.png").write_bytes(b"png")
    assert not rq.is_current(views, args, "k1", expected_outputs=exp)
    model.mkdir(parents=True)
    (model / "model_tirol_main.blend").write_bytes(b"blend")
    assert rq.is_current(views, args, "k1", expected_outputs=exp)

    # --only living_front maps to views/eye/living_front.png; --glb also requires .glb
    eye_args = ["--style", "tirol_main", "--only", "living_front", "--glb", "--angles", "0"]
    exp_eye = rq.expected_outputs(geo, views, eye_args, out)
    assert exp_eye == [
        model / "model_tirol_main.blend",
        model / "model_tirol_main.glb",
        views / "eye/living_front.png",
    ]
    rq.record(views, eye_args, "k2")
    assert not rq.is_current(views, eye_args, "k2", expected_outputs=exp_eye)
    (views / "eye").mkdir(parents=True)
    (views / "eye/living_front.png").write_bytes(b"png")
    assert not rq.is_current(views, eye_args, "k2", expected_outputs=exp_eye)  # missing .glb
    (model / "model_tirol_main.glb").write_bytes(b"glb")
    assert rq.is_current(views, eye_args, "k2", expected_outputs=exp_eye)

    # Base plan uses birdseye_cutaway + living_to_garden and exports model.glb by default
    base_out = tmp_path / "derived/current"
    base_geo = base_out / "geometry.json"
    base_out.mkdir(parents=True)
    base_geo.write_text(json.dumps({"walls": []}))
    base_exp = rq.expected_outputs(base_geo, base_out / "views/neutral", ["--angles", "0"], base_out)
    assert base_exp == [
        base_out / "model/model.blend",
        base_out / "model/model.glb",
        base_out / "views/neutral/top_ortho.png",
        base_out / "views/neutral/living_to_garden.png",
        base_out / "views/neutral/birdseye_cutaway.png",
    ]


def test_record_is_safe_under_concurrent_writers(tmp_path):
    views = tmp_path / "views/tirol_main"

    def _write(i: int) -> None:
        rq.record(views, ["--style", "tirol_main", "--only", f"cam_{i}"], f"key_{i}")

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(_write, range(24)))

    data = json.loads((views / rq.STAMP_NAME).read_text())
    assert len(data) == 24
    for i in range(24):
        assert data[rq.stamp_key(["--style", "tirol_main", "--only", f"cam_{i}"])] == f"key_{i}"


def _load_blender_run():
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("_test_blender_run", root / "scripts/blender/run.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_run_job_rechecks_in_slot_and_records_before_release(tmp_path, lockdir, monkeypatch):
    run_mod = _load_blender_run()
    monkeypatch.setattr(rq, "POLL_S", 0.02)

    _tree(tmp_path)
    plan_out = outputs("optie_1", derived=tmp_path / "derived")
    plan_out.geometry.parent.mkdir(parents=True, exist_ok=True)
    plan_out.geometry.write_text(json.dumps({"variant": {"name": "optie_1", "cameras": {}}}))

    class _FakeJob:
        variant = "optie_1"
        name = "optie_1"
        paths = plan_out
        geometry = plan_out.geometry
        out = plan_out.root

    calls = 0
    in_slot = {"held": False}
    recorded_while_held: list[bool] = []
    started = threading.Event()
    proceed = threading.Event()

    real_render_slot = rq.render_slot
    real_record = rq.record

    from contextlib import contextmanager

    @contextmanager
    def _tracked_slot(job: str, root: Path = rq.ROOT, log=print):
        with real_render_slot(job, root=root, log=lambda *a, **k: None) as slot:
            in_slot["held"] = True
            try:
                yield slot
            finally:
                in_slot["held"] = False

    def _tracked_record(views: Path, build_args: list[str], key: str) -> None:
        recorded_while_held.append(in_slot["held"])
        real_record(views, build_args, key)

    def _fake_subprocess_run(cmd, **kwargs):
        nonlocal calls
        calls += 1
        started.set()
        proceed.wait(timeout=5)
        # Simulate Blender writing the expected outputs
        rdir = plan_out.root / "views/neutral"
        rdir.mkdir(parents=True, exist_ok=True)
        plan_out.model_dir.mkdir(parents=True, exist_ok=True)
        (rdir / "top_ortho.png").write_bytes(b"png")
        (plan_out.model_dir / "model.blend").write_bytes(b"blend")
        (plan_out.model_dir / "model.glb").write_bytes(b"glb")

        class _Res:
            returncode = 0

        return _Res()

    monkeypatch.setattr(run_mod.render_queue, "render_slot", _tracked_slot)
    monkeypatch.setattr(run_mod.render_queue, "record", _tracked_record)
    monkeypatch.setattr(run_mod.subprocess, "run", _fake_subprocess_run)
    monkeypatch.setattr(run_mod, "contact_sheet", lambda *a, **k: None)

    extra = ["--only", "top_ortho", "--angles", "0"]

    def _invoke():
        return run_mod.run_job(_FakeJob(), "blender", extra, subdir="views/neutral", style_name=None, root=tmp_path)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_invoke)
        assert started.wait(timeout=5)
        # Second identical job starts while first is inside render_slot (before outputs or stamp exist)
        f2 = pool.submit(_invoke)
        time.sleep(0.1)
        proceed.set()
        assert f1.result() == ("optie_1", 0)
        assert f2.result() == ("optie_1", 0)

    assert calls == 1
    assert recorded_while_held == [True]
