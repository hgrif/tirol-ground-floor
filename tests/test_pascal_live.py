"""`tirol pascal --open / --pull`: push/backup logic against a fake in-memory editor (no Pascal, no network)."""

from __future__ import annotations

import hashlib
import json

import pytest

from tirol import pascal_live
from tirol.paths import outputs


class FakeEditor:
    """Mimics /api/scenes: POST creates (409-ish 400 if the id exists), PUT overwrites, every save bumps version."""

    def __init__(self):
        self.scenes: dict[str, dict] = {}

    def __call__(self, port, method, path, body=None):
        if method == "POST":
            if body["id"] in self.scenes:
                return 400, {"error": "invalid"}
            self.scenes[body["id"]] = {"id": body["id"], "name": body["name"], "graph": body["graph"], "version": 1}
            return 201, {k: v for k, v in self.scenes[body["id"]].items() if k != "graph"}
        sid = path.rsplit("/", 1)[1]
        if sid not in self.scenes:
            return 404, {"error": "not_found"}
        s = self.scenes[sid]
        if method == "GET":
            return 200, dict(s)
        if method == "PUT":
            if body.get("expectedVersion") not in (None, s["version"]):
                return 409, {"error": "version_conflict"}
            s.update(graph=body["graph"], version=s["version"] + 1)
            return 200, {k: v for k, v in s.items() if k != "graph"}
        raise AssertionError(method)

    def edit(self, sid, graph):  # the user editing in the browser
        self.scenes[sid].update(graph=graph, version=self.scenes[sid]["version"] + 1)


@pytest.fixture
def editor(monkeypatch, tmp_path):
    fake = FakeEditor()
    monkeypatch.setattr(pascal_live, "_request", fake)
    monkeypatch.setattr(pascal_live, "outputs", lambda name: outputs(name, derived=tmp_path))
    return fake


def test_scene_id():
    assert pascal_live.scene_id("optie_1") == "tirol-optie-1"
    assert pascal_live.scene_id("current") == "tirol-current"


def test_parse_status():
    assert pascal_live.parse_status("Pascal 1.1.6 is running at http://pascal.localhost:50154\nMCP is ready") == (
        "http://pascal.localhost:50154",
        50154,
    )
    assert pascal_live.parse_status("Pascal is not running") is None


def test_first_push_creates_project(editor):
    meta, backup = pascal_live.push("optie_1", {"nodes": {"a": 1}, "rootNodeIds": []}, 1)
    assert backup is None and meta["version"] == 1
    s = editor.scenes["tirol-optie-1"]
    assert s["name"] == "Tirol 104 · optie_1" and s["graph"]["nodes"] == {"a": 1}
    # the pushed graph is kept as the baseline `--pull` diffs against (pascal_pull.py)
    pushed = pascal_live.outputs("optie_1").pascal_pushed_scene
    assert json.loads(pushed.read_text())["nodes"] == {"a": 1}


def test_repush_without_edits_keeps_no_backup(editor):
    pascal_live.push("optie_1", {"nodes": {"a": 1}}, 1)
    meta, backup = pascal_live.push("optie_1", {"nodes": {"a": 2}}, 1)
    assert backup is None and meta["version"] == 2
    assert editor.scenes["tirol-optie-1"]["graph"] == {"nodes": {"a": 2}}


def test_repush_after_edit_backs_up_first(editor, tmp_path):
    pascal_live.push("optie_1", {"nodes": {"a": 1}}, 1)
    editor.edit("tirol-optie-1", {"nodes": {"a": "moved sofa"}})
    _, backup = pascal_live.push("optie_1", {"nodes": {"a": 3}}, 1)
    assert backup is not None and backup.name == "tirol-optie-1-v2.json"
    assert json.loads(backup.read_text()) == {"nodes": {"a": "moved sofa"}}
    assert json.loads((backup.parent / "latest.json").read_text()) == {"nodes": {"a": "moved sofa"}}
    assert editor.scenes["tirol-optie-1"]["graph"] == {"nodes": {"a": 3}}


def test_unknown_existing_scene_is_backed_up(editor):
    editor.scenes["tirol-current"] = {"id": "tirol-current", "name": "x", "graph": {"nodes": {"old": 1}}, "version": 4}
    _, backup = pascal_live.push("current", {"nodes": {}}, 1)
    assert backup is not None and json.loads(backup.read_text()) == {"nodes": {"old": 1}}


def test_pull(editor, monkeypatch):
    monkeypatch.setattr(pascal_live, "ensure_editor", lambda: ("http://pascal.localhost:1", 1))
    with pytest.raises(pascal_live.PascalError):
        pascal_live.pull("optie_2")
    pascal_live.push("optie_2", {"nodes": {"b": 1}}, 1)
    path = pascal_live.pull("optie_2")
    assert json.loads(path.read_text()) == {"nodes": {"b": 1}}


# ---------------------------------------------------------------- own models: /api/artifacts/<sha256>


def _graph_with_artifact(sha: str, path: str) -> dict:
    meta = {"tirol_export": {"artifacts": [{"sha256": sha, "path": path}]}}
    return {"nodes": {"site_x": {"id": "site_x", "metadata": meta}}, "rootNodeIds": ["site_x"]}


def test_push_uploads_artifacts_once_before_the_scene(editor, monkeypatch, tmp_path):
    data = b"glTF fake model bytes"
    sha = hashlib.sha256(data).hexdigest()
    (tmp_path / "m.glb").write_bytes(data)
    store: dict[str, bytes] = {}
    calls = []

    def fake_artifact(port, method, sha_, body=None):
        calls.append(method)
        if method == "HEAD":
            return 200 if sha_ in store else 404
        assert method == "PUT" and not editor.scenes  # artifacts go up before the scene
        store[sha_] = body
        return 201

    monkeypatch.setattr(pascal_live, "_artifact_request", fake_artifact)
    monkeypatch.setattr(pascal_live, "ROOT", tmp_path)
    graph = _graph_with_artifact(sha, "m.glb")
    pascal_live.push("optie_1", graph, 1)
    assert store == {sha: data} and calls == ["HEAD", "PUT"]
    pascal_live.push("optie_1", graph, 1)  # already in the editor: HEAD only
    assert calls == ["HEAD", "PUT", "HEAD"]


def test_upload_refuses_a_changed_file(monkeypatch, tmp_path):
    (tmp_path / "m.glb").write_bytes(b"rebuilt")
    monkeypatch.setattr(pascal_live, "_artifact_request", lambda *a, **k: 404)
    with pytest.raises(pascal_live.PascalError, match="changed since the export"):
        pascal_live.upload_artifacts(1, _graph_with_artifact("0" * 64, "m.glb"), root=tmp_path)
