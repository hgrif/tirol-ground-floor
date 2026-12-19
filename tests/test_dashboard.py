"""Dashboard status (src/tirol/dashboard/): what counts as up to date, old look or behind. No Blender needed."""

from __future__ import annotations

import json
import subprocess

import pytest

from tirol import render_queue
from tirol.dashboard import serve
from tirol.dashboard import status as ds
from tirol.paths import outputs


def _geo(wall: int = 1, cams: dict | None = None, lamps: int = 1) -> str:
    return json.dumps({"walls": [wall], "lighting": [lamps], "variant": {"title": "t", "cameras": cams or {}}})


@pytest.fixture
def repo(tmp_path):
    def git(*a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *a], cwd=tmp_path, env=ds.git_env(), check=True, capture_output=True)  # fmt: skip

    git("init", "-q", "-b", "main")
    o = outputs("optie_1", derived=tmp_path / "derived")
    eye = o.view_dir(ds.STYLE) / "eye"
    eye.mkdir(parents=True)
    o.geometry.write_text(_geo(cams={"a": 1, "b": 1}))
    for n in "ab":
        (eye / f"{n}.png").write_bytes(n.encode())

    def commit(msg="c"):
        git("add", "-A")
        git("commit", "-q", "-m", msg)

    commit()
    return tmp_path, o, commit


def _states(root, o, keys=()):
    items = ds.pictures(root, o, ds.STYLE, ["eye/a", "eye/b", "eye/c"], list(keys), ds.History(root))
    return [i["state"] for i in items]


def test_same_plan_without_a_stamp_is_old_look_and_absent_is_missing(repo):
    root, o, _ = repo
    assert _states(root, o) == ["old_look", "old_look", "missing"]


def test_stamp_makes_only_its_own_cameras_current(repo):
    root, o, _ = repo
    assert _states(root, o, ["--style x --only a --angles 0"]) == ["ok", "old_look", "missing"]


def test_changed_wall_is_behind_also_before_the_commit(repo):
    root, o, commit = repo
    o.geometry.write_text(_geo(wall=2, cams={"a": 1, "b": 1}))
    assert _states(root, o)[:2] == ["behind", "behind"]
    commit()
    assert _states(root, o)[:2] == ["behind", "behind"]


def test_moving_one_camera_only_touches_its_own_picture(repo):
    root, o, commit = repo
    o.geometry.write_text(_geo(cams={"a": 2, "b": 1}))
    commit()
    assert _states(root, o)[:2] == ["behind", "old_look"]


def test_2d_plan_ignores_lamps_but_renders_do_not():
    assert ds.visible(_geo(lamps=1), "plan") == ds.visible(_geo(lamps=2), "plan")
    assert ds.visible(_geo(lamps=1), "top") != ds.visible(_geo(lamps=2), "top")


def test_git_hook_variables_do_not_redirect_to_another_repo(repo, monkeypatch, tmp_path_factory):
    root, o, _ = repo
    monkeypatch.setenv("GIT_DIR", str(tmp_path_factory.mktemp("other") / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", "nope")
    assert _states(root, o) == ["old_look", "old_look", "missing"]


def test_changes_says_what_moved():
    def geo(walls, lamps):
        return json.dumps({"walls": walls, "lighting": lamps})

    old = geo([{"id": "a", "height": 2450}, {"id": "b", "height": 2450}], [])
    new = geo([{"id": "a", "height": 2471}, {"id": "b", "height": 2471}], [{"id": "l"}])
    assert ds.changes(old, new) == "2 walls (height); 1 lamp added"
    assert ds.changes(old, old) == ""


def test_covers():
    assert ds.covers("--style s --angles 0", "eye/dining_wide")
    assert ds.covers("--only top_ortho,dining_wide --angles 0", "eye/dining_wide")
    assert not ds.covers("--only top_ortho --angles 0", "birdseye")
    assert not ds.covers("--engine workbench --angles 0", "birdseye")


def test_published_page_is_behind_after_a_source_change(repo, monkeypatch):
    root, o, _ = repo
    page = ds.Page("p", "P", "u", ("derived/optie_1/geometry.json",), "build")
    monkeypatch.setattr(ds, "PAGES", [page])
    assert ds.page_cells(root)[0]["state"] == "unknown"
    (root / "docs/tools").mkdir(parents=True)
    ds.mark_published(root, "p", "v1")
    assert ds.page_cells(root)[0]["state"] == "ok"
    o.geometry.write_text(_geo(wall=3))
    assert ds.page_cells(root)[0]["changed"] == ["derived/optie_1/geometry.json"]
    with pytest.raises(SystemExit, match="uncommitted"):
        ds.mark_published(root, "p", "v2")


def test_untracked_render_newer_than_the_publish_makes_a_page_behind(repo, monkeypatch):
    """Renders are not in git (render store): a page built from them is judged by their mtime."""
    import os

    root, o, commit = repo
    spec = f":(glob)derived/optie_*/views/{ds.STYLE}/eye/*.png"
    monkeypatch.setattr(ds, "PAGES", [ds.Page("p", "P", "u", (spec,), "build")])
    monkeypatch.setattr(ds, "_in_gallery", lambda root, rel: True)
    (root / "docs/tools").mkdir(parents=True)
    ds.mark_published(root, "p", "v1")
    assert ds.page_cells(root)[0]["state"] == "ok"  # tracked renders: unchanged in git
    new = o.view_dir(ds.STYLE) / "eye/c.png"
    new.write_bytes(b"c")
    (root / ".gitignore").write_text("*.png\n")  # untracked + ignored, like renders after the store change
    os.utime(new, (1, 1))
    assert ds.page_cells(root)[0]["state"] == "ok"  # rendered before the publish
    os.utime(new, None)
    when = int(ds._git(root, "show", "-s", "--format=%ct", "HEAD").strip())
    os.utime(new, (when + 5, when + 5))
    assert ds.page_cells(root)[0]["changed"] == [f"derived/optie_1/views/{ds.STYLE}/eye/c.png"]


def test_glb_stamp(tmp_path):
    glb = tmp_path / "model_x.glb"
    assert not render_queue.glb_is_current(glb, "k")
    glb.write_bytes(b"g")
    render_queue.record_glb(glb, "k")
    assert render_queue.glb_is_current(glb, "k")
    assert not render_queue.glb_is_current(glb, "other")


def test_server_only_hands_out_pictures_in_derived(tmp_path):
    (tmp_path / "derived").mkdir()
    (tmp_path / "derived/a.png").write_bytes(b"x")
    (tmp_path / "secret.png").write_bytes(b"x")
    (tmp_path / "derived/geometry.json").write_text("{}")
    assert serve.picture(tmp_path, "/derived/a.png")
    for bad in (
        "/secret.png",
        "/derived/../secret.png",
        "/derived/%2e%2e/secret.png",
        "/derived/geometry.json",
        "/.env",
    ):
        assert serve.picture(tmp_path, bad) is None
