"""Shared render store (src/tirol/render_store.py): tmp checkouts + a tmp store, never the real ones; no Blender."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
from pathlib import Path

import pytest

from tirol import render_queue as rq
from tirol import render_store as rs
from tirol.paths import outputs

BLENDER = "blender"  # not a real binary: input_key then hashes only its name
SUB = "views/tirol_main"
ARGS = ["--angles", "0", "--only", "birdseye,top_ortho", "--renders-subdir", SUB, "--style", "tirol_main"]


@pytest.fixture
def store(tmp_path, monkeypatch) -> Path:
    d = tmp_path / "store"
    monkeypatch.setenv("TIROL_RENDER_STORE", str(d))
    monkeypatch.setenv("TIROL_RENDER_QUEUE", "off")
    return d


def checkout(base: Path, name: str, geo: dict | None = None) -> Path:
    root = base / name
    o = outputs("optie_1", derived=root / "derived")
    o.root.mkdir(parents=True, exist_ok=True)
    o.geometry.write_text(json.dumps(geo or {"variant": {"name": "optie_1", "cameras": {}}, "walls": []}))
    return root


def plan(root: Path):
    return outputs("optie_1", derived=root / "derived")


def key(root: Path, args=ARGS) -> str:
    return rq.input_key(plan(root).geometry, args, BLENDER, root=root)


def expected(root: Path, args=ARGS) -> list[Path]:
    o = plan(root)
    return rq.expected_outputs(o.geometry, o.root / SUB, args, o.root)


def fake_render(root: Path, tag: str, args=ARGS) -> list[Path]:
    exp = expected(root, args)
    for p in exp:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(f"{tag}:{p.name}".encode())
    return exp


def publish(root: Path, tag: str, created: float | None = None, monkeypatch=None) -> rs.Entry:
    exp = fake_render(root, tag)
    if created is not None:
        monkeypatch.setattr(rs, "_now", lambda: created)
    e = rs.publish_job("optie_1", plan(root).root, SUB, ARGS, key(root), exp, root=root, log=lambda *a, **k: None)
    assert e is not None
    return e


def content(root: Path, rel: str) -> bytes:
    return (plan(root).root / rel).read_bytes()


def do_sync(root: Path, **kw) -> rs.SyncResult:
    return rs.sync(root=root, blender=BLENDER, quiet=True, log=lambda *a, **k: None, **kw)


def test_publish_fetch_roundtrip(tmp_path, store):
    a, b = checkout(tmp_path, "a"), checkout(tmp_path, "b")
    e = publish(a, "A")
    assert set(e.files) == {"model/model_tirol_main.blend", f"{SUB}/top_ortho.png", f"{SUB}/birdseye.png"}
    blob = rs.Store(store).blob(e.files[f"{SUB}/top_ortho.png"])
    assert blob.is_file() and not os.access(blob, os.W_OK)  # read-only blob

    got = rs.fetch_job("optie_1", plan(b).root, SUB, ARGS, key(b), expected(b), root=b, log=lambda *a, **k: None)
    assert got is not None
    assert content(b, f"{SUB}/top_ortho.png") == b"A:top_ortho.png"
    assert not (plan(b).root / f"{SUB}/top_ortho.png").is_symlink()
    assert rq.is_current(plan(b).root / SUB, ARGS, key(b), expected_outputs=expected(b))
    # a job with other inputs is not served
    assert rs.fetch_job("optie_1", plan(b).root, SUB, ARGS, "other", expected(b), root=b, log=print) is None


def test_matching_key_beats_newer_mismatched_entry(tmp_path, store, monkeypatch):
    a = checkout(tmp_path, "a")
    other = checkout(tmp_path, "other", {"variant": {"name": "optie_1", "cameras": {}}, "walls": ["moved"]})
    publish(a, "MATCH", created=1000.0, monkeypatch=monkeypatch)
    publish(other, "NEWER", created=2000.0, monkeypatch=monkeypatch)
    b = checkout(tmp_path, "b")  # same inputs as a
    do_sync(b)
    assert content(b, f"{SUB}/top_ortho.png") == b"MATCH:top_ortho.png"
    assert json.loads((plan(b).root / SUB / rq.STAMP_NAME).read_text())[rq.stamp_key(ARGS)] == key(b)


def test_newest_fallback_records_the_real_key(tmp_path, store, monkeypatch):
    a = checkout(tmp_path, "a", {"variant": {"name": "optie_1", "cameras": {}}, "walls": [1]})
    a2 = checkout(tmp_path, "a2", {"variant": {"name": "optie_1", "cameras": {}}, "walls": [2]})
    publish(a, "OLD", created=1000.0, monkeypatch=monkeypatch)
    publish(a2, "NEW", created=2000.0, monkeypatch=monkeypatch)
    b = checkout(tmp_path, "b", {"variant": {"name": "optie_1", "cameras": {}}, "walls": [3]})
    r = do_sync(b)
    assert content(b, f"{SUB}/top_ortho.png") == b"NEW:top_ortho.png"
    stamp = json.loads((plan(b).root / SUB / rq.STAMP_NAME).read_text())
    assert stamp[rq.stamp_key(ARGS)] == key(a2) != key(b)  # so run.py still re-renders and the dashboard says behind
    assert not rq.is_current(plan(b).root / SUB, ARGS, key(b), expected_outputs=expected(b))
    assert (plan(b).root / SUB / "top_ortho.png").stat().st_mtime == pytest.approx(2000.0)
    assert len(r.fetched) == 3


def test_keyless_newest_wins(tmp_path, store, monkeypatch):
    a, b = checkout(tmp_path, "a"), checkout(tmp_path, "b")
    shots = plan(a).pascal_shots_dir
    shots.mkdir(parents=True)
    for t, text in ((1000.0, b"first"), (2000.0, b"second")):
        (shots / "birdseye.png").write_bytes(text)
        monkeypatch.setattr(rs, "_now", lambda t=t: t)
        assert rs.publish_keyless("optie_1", plan(a).root, [shots / "birdseye.png"], root=a, log=lambda *a, **k: None)
    do_sync(b)
    assert content(b, "views/pascal/birdseye.png") == b"second"


def test_unpublished_local_file_is_published_not_lost(tmp_path, store, monkeypatch):
    a = checkout(tmp_path, "a")
    b = checkout(tmp_path, "b", {"variant": {"name": "optie_1", "cameras": {}}, "walls": ["b"]})  # other inputs
    publish(a, "STORE", created=time.time() - 3600, monkeypatch=monkeypatch)
    # b has its own, newer render of one file that the store has never seen
    mine = plan(b).root / SUB / "top_ortho.png"
    mine.parent.mkdir(parents=True)
    mine.write_bytes(b"MINE")
    do_sync(b)
    st = rs.Store(store)
    assert st.has(rs._file_sha(mine))
    assert mine.read_bytes() == b"MINE"  # newer than the store's: kept
    assert content(b, f"{SUB}/birdseye.png") == b"STORE:birdseye.png"  # the rest is fetched
    assert any(e.arg_key is None and e.files.get(f"{SUB}/top_ortho.png") for e in st.entries())

    # an older unpublished file is replaced by the newer store render, but its content stays in the store
    c = checkout(tmp_path, "c")
    old = plan(c).root / SUB / "birdseye.png"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"OLD-LOCAL")
    os.utime(old, (1000, 1000))
    sha_old = rs._file_sha(old)
    do_sync(c)
    assert rs.Store(store).has(sha_old)
    assert old.read_bytes() == b"STORE:birdseye.png"


def test_sync_is_a_noop_the_second_time(tmp_path, store):
    a, b = checkout(tmp_path, "a"), checkout(tmp_path, "b")
    publish(a, "A")
    assert do_sync(b).changed
    again = do_sync(b)
    assert not again.changed and again.fetched == []


def test_gc_keeps_newest_and_recent_and_removes_orphans(tmp_path, store, monkeypatch):
    now = time.time()
    a = checkout(tmp_path, "a")
    for i in range(5):  # 5 entries of the same job, 30+ days old
        publish(a, f"V{i}", created=now - (40 - i) * 86400, monkeypatch=monkeypatch)
    publish(a, "RECENT", created=now - 86400, monkeypatch=monkeypatch)
    st = rs.Store(store)
    old = now - 2 * rs.GRACE_S
    orphan = st.blob("ab" + "0" * 62)
    orphan.parent.mkdir(parents=True, exist_ok=True)
    orphan.write_bytes(b"x")
    for p in st.objects.rglob("*"):
        if p.is_file():
            os.utime(p, (old, old))
    young_orphan = st.blob("cd" + "0" * 62)
    young_orphan.parent.mkdir(parents=True, exist_ok=True)
    young_orphan.write_bytes(b"y")
    monkeypatch.setattr(rs, "_now", lambda: now)

    out = rs.gc(keep=3, root=a, log=lambda *a, **k: None)
    left = rs.Store(store).entries()
    assert out["entries_removed"] == 3 and len(left) == 3  # RECENT + the 2 newest old ones (keep=3)
    assert sorted(e.created_ts for e in left) == pytest.approx([now - 37 * 86400, now - 36 * 86400, now - 86400])
    refs = {s for e in left for s in e.files.values()}
    assert all(st.has(s) for s in refs)
    assert not orphan.exists()
    assert young_orphan.exists()  # within the grace period: a publish may still be writing its entry
    assert sum(1 for p in st.objects.rglob("*") if p.is_file()) == len(refs) + 1


def test_store_disabled_by_env(tmp_path, monkeypatch):
    monkeypatch.setenv("TIROL_RENDER_STORE", "off")
    a = checkout(tmp_path, "a")
    exp = fake_render(a, "A")
    assert rs.store_dir(a) is None
    assert rs.publish_job("optie_1", plan(a).root, SUB, ARGS, key(a), exp, root=a, log=print) is None
    assert do_sync(a).store is None


def _load_blender_run():
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("_test_blender_run_store", root / "scripts/blender/run.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_run_job_fetches_from_the_store_instead_of_rendering(tmp_path, store, monkeypatch):
    run_mod = _load_blender_run()
    monkeypatch.setattr(run_mod, "contact_sheet", lambda *a, **k: None)
    extra = ["--style", "tirol_main", "--only", "top_ortho,birdseye", "--angles", "0"]

    def job_for(root: Path):
        o = plan(root)

        class _Job:
            variant = name = "optie_1"
            paths = o
            geometry = o.geometry
            out = o.root

        return _Job()

    a, b = checkout(tmp_path, "a"), checkout(tmp_path, "b")
    calls: list[list[str]] = []
    real_run = run_mod.subprocess.run  # the subprocess module is shared: only Blender calls are faked

    def blender_writes(cmd, **kw):
        if cmd[0] != BLENDER:
            return real_run(cmd, **kw)
        calls.append(cmd)
        args = cmd[cmd.index("--") + 1 :]
        out = Path(cmd[cmd.index("--out") + 1])
        for p in rq.expected_outputs(out / "geometry.json", out / SUB, args, out):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"rendered " + p.name.encode())

        class R:
            returncode = 0

        return R()

    monkeypatch.setattr(run_mod.subprocess, "run", blender_writes)
    assert run_mod.run_job(job_for(a), BLENDER, extra, subdir=SUB, style_name="tirol_main", root=a) == ("optie_1", 0)
    assert len(calls) == 1
    assert rs.Store(store).entries(), "a successful render is published"

    def no_blender(cmd, **kw):
        assert cmd[0] != BLENDER, "Blender ran instead of a fetch"
        return real_run(cmd, **kw)

    monkeypatch.setattr(run_mod.subprocess, "run", no_blender)
    assert run_mod.run_job(job_for(b), BLENDER, extra, subdir=SUB, style_name="tirol_main", root=b) == ("optie_1", 0)
    assert content(b, f"{SUB}/birdseye.png") == b"rendered birdseye.png"
    # --force renders anyway (and publishes again)
    monkeypatch.setattr(run_mod.subprocess, "run", blender_writes)
    run_mod.run_job(job_for(b), BLENDER, [*extra, "--force"], subdir=SUB, style_name="tirol_main", force=True, root=b)
    assert len(calls) == 2


def test_quiet_sync_from_a_hook_never_fails(monkeypatch, capsys):
    from tirol import cli

    def boom(*a, **k):
        raise RuntimeError("store unreadable")

    monkeypatch.setattr(rs, "sync", boom)
    assert cli._cmd_renders(["sync", "--quiet"]) == 0
    assert "warning" in capsys.readouterr().out
    monkeypatch.setenv("PRE_COMMIT_CHECKOUT_TYPE", "0")  # a file checkout: nothing to do
    assert cli._cmd_renders(["sync", "--quiet"]) == 0
