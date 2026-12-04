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
    assert jobs[0].name == "current"
    assert jobs[0].geometry == ROOT / "derived/current/geometry.json"
    assert jobs[0].out == ROOT / "derived/current"
    cmd = run.blender_cmd("blender", jobs[0], extra)
    assert "--blend-name" not in cmd  # model/model.blend/.glb for every plan
    assert cmd[cmd.index("--renders-subdir") + 1] == "views/neutral"
    assert cmd[cmd.index("--passes-dir") + 1] == str(ROOT / "derived/current/_work/passes/neutral")


def test_passthrough_args_and_refresh(run):
    refresh, jobs, extra = run.parse(["--refresh", "--engine", "workbench", "--no-render"])
    assert refresh and jobs[0].variant is None
    assert extra == ["--engine", "workbench", "--no-render"]


@pytest.mark.parametrize("argv", [["--variant", "my_variant"], ["--variant=my_variant"]])
def test_variant(run, argv):
    _, jobs, extra = run.parse([*argv, "--engine", "workbench"])
    (job,) = jobs
    assert job.name == "my_variant"
    assert job.geometry == ROOT / "derived/my_variant/geometry.json"
    assert job.out == ROOT / "derived/my_variant"
    cmd = run.blender_cmd("blender", job, extra)
    assert cmd[cmd.index("--out") + 1] == str(job.out)
    assert "--blend-name" not in cmd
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


def test_contact_sheet(run, tmp_path):
    from PIL import Image

    renders = tmp_path / "renders"
    (renders / "angles").mkdir(parents=True)
    shots = [("top_ortho", (600, 1000)), ("birdseye", (1920, 1440)), ("angles/rear_left", (1440, 1080)),
             ("angles/front_left", (1440, 1080))]  # fmt: skip
    for name, size in shots:
        Image.new("RGB", size, "gray").save(renders / f"{name}.png")
    Image.new("RGB", (10, 10)).save(renders / "overview.png")  # an earlier sheet is not put on the new one
    assert [f.relative_to(renders).as_posix() for f in run.overview_sources(renders)] == [
        "birdseye.png", "top_ortho.png", "angles/front_left.png", "angles/rear_left.png",
    ]  # fmt: skip
    out = run.contact_sheet(renders, cols=2, cell_w=200, title="t")
    assert out == renders / "overview.png"
    with Image.open(out) as im:
        assert im.width == 12 + 2 * (200 + 12)


def test_contact_sheet_without_renders(run, tmp_path):
    assert run.contact_sheet(tmp_path / "missing") is None


def test_workers_skip_export_and_auto_threads(run):
    _, jobs, extra = run.parse(
        ["--variant", "optie_1", "--workers", "2", "--skip-export", "--device", "auto", "--no-glb"]
    )
    assert run.extract_workers(extra) == 2
    cmd = run.blender_cmd("blender", jobs[0], extra, auto_threads=6)
    assert "--workers" not in cmd
    assert "--skip-export" not in cmd
    assert "--device" in cmd and "auto" in cmd
    assert "--no-glb" in cmd
    assert cmd[cmd.index("--threads") + 1] == "6"

    # Explicit --threads takes precedence over auto_threads
    cmd_explicit = run.blender_cmd(
        "blender", jobs[0], [*extra, "--threads", "4", "--resolution", "1280x854"], auto_threads=6
    )
    assert cmd_explicit[cmd_explicit.index("--threads") + 1] == "4"
    assert cmd_explicit[cmd_explicit.index("--resolution") + 1] == "1280x854"


def test_tall_cabinet_seam_offsets(monkeypatch):
    import types

    for name in ("bmesh", "bpy", "mathutils"):
        stub = types.ModuleType(name)
        if name == "mathutils":
            stub.Euler = stub.Matrix = stub.Vector = object
        monkeypatch.setitem(sys.modules, name, stub)
    spec = importlib.util.spec_from_file_location("blender_furniture", ROOT / "scripts/blender/furniture.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    # optie_3 K_shed_tall: 350 larder + 600 stacked oven/combi + 600 fridge
    seams = mod._tall_cabinet_seam_offsets(
        1.55,
        [
            {"role": "fridge", "offset": 1250.0},
            {"role": "oven", "offset": 650.0},
            {"role": "oven_compact", "offset": 650.0},
        ],
    )
    assert seams == pytest.approx([0.35, 0.95])

    # optie_3 S_shed_cab_rear: 600 freezer + 150 pull-out
    assert mod._tall_cabinet_seam_offsets(0.75, [{"role": "freezer", "offset": 300.0}]) == pytest.approx([0.60])

    # optie_2 K_shed_tall: 1430 (2 equal doors) + 600 freezer
    assert mod._tall_cabinet_seam_offsets(2.03, [{"role": "freezer", "offset": 1730.0}]) == pytest.approx([0.715, 1.43])

    # optie_1 K_tall_col: 4 x 600
    assert mod._tall_cabinet_seam_offsets(
        2.40,
        [
            {"role": "freezer", "offset": 300.0},
            {"role": "oven", "offset": 900.0},
            {"role": "oven_compact", "offset": 900.0},
            {"role": "fridge", "offset": 1500.0},
        ],
    ) == pytest.approx([0.60, 1.20, 1.80])

    # No appliance features: equal ~600 mm modules
    assert mod._tall_cabinet_seam_offsets(1.80, []) == pytest.approx([0.60, 1.20])
