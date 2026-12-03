"""scripts/blender/run.py argument handling (pure Python, no Blender needed)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def run():
    spec = importlib.util.spec_from_file_location("blender_run", ROOT / "scripts/blender/run.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclasses look the module up while the class is created
    spec.loader.exec_module(mod)
    return mod


def test_no_args_builds_the_base(run):
    refresh, jobs, extra = run.parse([])
    assert not refresh and extra == []
    assert len(jobs) == 1 and jobs[0].variant is None
    assert jobs[0].geometry == ROOT / "model/derived/geometry.json"
    assert jobs[0].out == ROOT / "model/derived"
    cmd = run.blender_cmd("blender", jobs[0], extra)
    assert "--blend-name" not in cmd  # base keeps ground_floor.blend/.glb


def test_passthrough_args_and_refresh(run):
    refresh, jobs, extra = run.parse(["--refresh", "--engine", "workbench", "--no-render"])
    assert refresh and jobs[0].variant is None
    assert extra == ["--engine", "workbench", "--no-render"]


@pytest.mark.parametrize("argv", [["--variant", "my_variant"], ["--variant=my_variant"]])
def test_variant(run, argv):
    _, jobs, extra = run.parse([*argv, "--engine", "workbench"])
    (job,) = jobs
    assert job.name == "my_variant"
    assert job.geometry == ROOT / "model/derived/variants/my_variant/geometry.json"
    assert job.out == ROOT / "model/derived/variants/my_variant"
    cmd = run.blender_cmd("blender", job, extra)
    assert cmd[cmd.index("--out") + 1] == str(job.out)
    assert cmd[cmd.index("--blend-name") + 1] == "my_variant"
    assert "workbench" in cmd


def test_variant_given_as_json_path(run):
    _, (job,), _ = run.parse(["--variant", "/tmp/somewhere/other.json"])
    assert job.name == "other" and job.variant == "/tmp/somewhere/other.json"


def test_all_variants(run, monkeypatch):
    monkeypatch.setattr(run, "list_variants", lambda: ["a", "b"])
    _, jobs, _ = run.parse(["--all-variants", "--variant", "b"])
    assert [j.name for j in jobs] == ["b", "a"]


def test_variant_needs_a_name(run):
    with pytest.raises(SystemExit):
        run.parse(["--variant"])
