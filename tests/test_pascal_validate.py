"""Unit tests for tirol.pascal_validate (timeouts, formatting, root propagation)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tirol import pascal_validate
from tirol.pascal import PASCAL_CORE_VERSION
from tirol.plan import ROOT


def test_validate_files_sets_timeout_and_wraps_timeout_expired(monkeypatch, tmp_path: Path):
    seen: dict[str, object] = {}

    def fake_run(cmd, **kwargs):
        seen["cmd"] = cmd
        seen["kwargs"] = kwargs
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=kwargs["timeout"])

    monkeypatch.setattr(pascal_validate.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="timed out after 60s"):
        pascal_validate.validate_files([tmp_path / "a.json"], tmp_path / "core")
    assert seen["kwargs"]["timeout"] == 60


def test_validate_files_invalid_json_raises_runtime_error(monkeypatch, tmp_path: Path):
    fake_proc = subprocess.CompletedProcess(["node"], returncode=1, stdout="not json", stderr="boom")
    monkeypatch.setattr(pascal_validate.subprocess, "run", lambda *a, **k: fake_proc)
    with pytest.raises(RuntimeError, match="validate_scene.mjs failed"):
        pascal_validate.validate_files([tmp_path / "a.json"], tmp_path / "core")


def test_scene_problems_formats_issues():
    report = {
        "files": {
            "/tmp/ok.json": {"ok": True, "nodeIssues": [], "loadBuild": {"errors": []}},
            "/tmp/bad.json": {
                "ok": False,
                "nodeIssues": [{"id": "w1", "type": "wall", "path": "start", "message": "invalid"}],
                "loadBuild": {"errors": [{"message": "broken link"}]},
            },
        }
    }
    problems = pascal_validate.scene_problems(report)
    assert problems == [
        "bad: node w1 (wall) start: invalid",
        "bad: Load Build: broken link",
    ]


def test_check_scenes_uses_passed_root(monkeypatch, tmp_path: Path):
    (tmp_path / "model").mkdir()
    shutil.copy2(ROOT / "model/plan.json", tmp_path / "model/plan.json")
    core = tmp_path / "core"
    core.mkdir()
    (core / "package.json").write_text(json.dumps({"version": PASCAL_CORE_VERSION}), encoding="utf-8")

    validated_names: list[str] = []

    def fake_validate(files, core_arg):
        assert core_arg == core
        validated_names.extend(p.stem for p in files)
        return {"files": {str(p): {"ok": True, "nodeIssues": [], "loadBuild": {"errors": []}} for p in files}}

    monkeypatch.setattr(pascal_validate, "skip_reason", lambda: None)
    monkeypatch.setattr(pascal_validate, "core_dir", lambda: core)
    monkeypatch.setattr(pascal_validate, "validate_files", fake_validate)

    assert pascal_validate.check_scenes(root=tmp_path) == []
    assert validated_names == ["current"]
