"""Tests for local/remote CI checks (hygiene, derived-artifact sync, and venv runner)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from tirol.ci import check_derived, check_hygiene
from tirol.plan import ROOT


def test_repo_hygiene_passes_on_workspace():
    assert check_hygiene(root=ROOT, check_staged=False) == []


def test_repo_derived_is_in_sync():
    assert check_derived(root=ROOT) == []


def test_hygiene_catches_invalid_json_toml_yaml(tmp_path: Path):
    bad_json = tmp_path / "broken.json"
    bad_json.write_text("{not valid json")
    bad_toml = tmp_path / "broken.toml"
    bad_toml.write_text("[broken\nkey = ")
    bad_yaml = tmp_path / "broken.yml"
    bad_yaml.write_text("a: [1, 2\n")

    issues = check_hygiene(paths=[bad_json, bad_toml, bad_yaml], root=tmp_path, check_staged=False)
    joined = "\n".join(issues)
    assert "broken.json: invalid JSON" in joined
    assert "broken.toml: invalid TOML" in joined
    assert "broken.yml: invalid YAML" in joined


def test_hygiene_catches_merge_conflict_markers(tmp_path: Path):
    f = tmp_path / "notes.md"
    f.write_text("before\n<<<<<<< HEAD\na\n=======\nb\n>>>>>>> feat\nafter\n")
    issues = check_hygiene(paths=[f], root=tmp_path, check_staged=False)
    assert len(issues) == 2
    assert "<<<<<<<" in issues[0]
    assert ">>>>>>>" in issues[1]


def test_hygiene_flags_large_files_outside_allowed_dirs(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("tirol.ci.LARGE_FILE_LIMIT_BYTES", 64)
    big = tmp_path / "dump.bin"
    big.write_bytes(b"x" * 128)
    allowed = tmp_path / "data/raw.bin"
    allowed.parent.mkdir(parents=True)
    allowed.write_bytes(b"x" * 128)

    issues = check_hygiene(paths=[big, allowed], root=tmp_path, check_staged=False)
    assert len(issues) == 1
    assert "dump.bin" in issues[0]


def test_check_derived_detects_stale_geometry_and_schema(tmp_path: Path):
    (tmp_path / "derived/current").mkdir(parents=True)
    (tmp_path / "model/variants").mkdir(parents=True)
    shutil.copy2(ROOT / "model/plan.json", tmp_path / "model/plan.json")
    (tmp_path / "derived/current/geometry.json").write_text(json.dumps({"stale": True}))
    (tmp_path / "model/variants/variant.schema.json").write_text(json.dumps({"stale": True}))

    issues = check_derived(root=tmp_path)
    joined = "\n".join(issues)
    assert "derived/current/geometry.json is out of sync" in joined
    assert "model/variants/variant.schema.json is out of sync" in joined
