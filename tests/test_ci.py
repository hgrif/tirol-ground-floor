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


def test_hygiene_reports_when_pyyaml_missing(tmp_path: Path, monkeypatch):
    yml = tmp_path / "config.yml"
    yml.write_text("a: 1\n", encoding="utf-8")
    monkeypatch.setattr("tirol.ci.yaml", None)
    issues = check_hygiene(paths=[yml], root=tmp_path, check_staged=False)
    assert len(issues) == 1
    assert "PyYAML is not installed" in issues[0]


def test_staged_raw_data_guard_catches_git_mv(tmp_path: Path, monkeypatch):
    import os
    import subprocess

    from tirol.ci import check_staged_raw_data

    # Strip GIT_* vars inherited when pytest runs inside a git pre-commit hook.
    for var in list(os.environ):
        if var.startswith("GIT_"):
            monkeypatch.delenv(var, raising=False)

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init")
    git("config", "user.email", "test@example.com")
    git("config", "user.name", "Test")
    (tmp_path / "data/converted").mkdir(parents=True)
    (tmp_path / "data/raw.txt").write_text("raw", encoding="utf-8")
    (tmp_path / "data/converted/ok.txt").write_text("ok", encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "init")

    git("mv", "data/raw.txt", "data/moved.txt")
    (tmp_path / "data/converted/ok.txt").write_text("updated", encoding="utf-8")
    git("add", "data/converted/ok.txt")

    issues = check_staged_raw_data(root=tmp_path)
    assert any("data/raw.txt" in issue for issue in issues)
    assert not any("data/converted/ok.txt" in issue for issue in issues)


def test_check_derived_handles_corrupt_json_and_validates_extended_models(tmp_path: Path):
    (tmp_path / "derived/current").mkdir(parents=True)
    (tmp_path / "model/variants").mkdir(parents=True)
    (tmp_path / "model/lighting").mkdir(parents=True)
    (tmp_path / "model/products").mkdir(parents=True)
    (tmp_path / "model/styles").mkdir(parents=True)
    (tmp_path / "model/trials").mkdir(parents=True)
    shutil.copy2(ROOT / "model/plan.json", tmp_path / "model/plan.json")

    (tmp_path / "derived/current/geometry.json").write_text("{corrupt", encoding="utf-8")
    (tmp_path / "model/variants/variant.schema.json").write_text("{corrupt", encoding="utf-8")
    (tmp_path / "model/lighting/lighting.schema.json").write_text("{corrupt", encoding="utf-8")
    (tmp_path / "model/lighting/wrong_name.json").write_text(
        json.dumps({"variant": "optie_1"}),
        encoding="utf-8",
    )
    (tmp_path / "model/products/bad_prod.json").write_text(
        json.dumps({"id": "bad_prod", "name": "Bad", "unknown_key": 1}),
        encoding="utf-8",
    )
    (tmp_path / "model/styles/style.schema.json").write_text(json.dumps({"stale": True}), encoding="utf-8")
    (tmp_path / "model/trials/bad_trial.json").write_text(
        json.dumps(
            {
                "name": "other_name",
                "title": "T",
                "variant": "optie_1",
                "inspiration": ["x.jpg"],
                "render": ["living_front"],
            }
        ),
        encoding="utf-8",
    )

    issues = check_derived(root=tmp_path)
    joined = "\n".join(issues)
    assert "derived/current/geometry.json: invalid or unreadable JSON" in joined
    assert "model/variants/variant.schema.json: invalid or unreadable JSON" in joined
    assert "model/lighting/lighting.schema.json: invalid or unreadable JSON" in joined
    assert "model/lighting/wrong_name.json: lighting variant 'optie_1' must equal its file name 'wrong_name'" in joined
    assert "model/products/bad_prod.json: invalid product" in joined
    assert "model/styles/style.schema.json is out of sync" in joined
    assert "model/trials/bad_trial.json: trial name 'other_name' must equal its file name 'bad_trial'" in joined


def test_check_pascal_schema_forwards_root(tmp_path: Path, monkeypatch):
    from tirol import ci, pascal_validate

    seen: list[Path] = []
    monkeypatch.setattr(pascal_validate, "check_scenes", lambda root=ROOT: seen.append(root) or [])
    assert ci.check_pascal_schema(root=tmp_path) == []
    assert seen == [tmp_path]
