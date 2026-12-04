"""Tests for LibreCAD, FreeCAD, and parallel multi-backend orchestrator (no CAD binaries required)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tirol.cad import freecad, librecad, parallel
from tirol.paths import outputs


def test_librecad_and_pdftoppm_cmd(tmp_path):
    dxf = tmp_path / "plan.dxf"
    pdf = tmp_path / "cad_plan.pdf"
    stem = tmp_path / "cad_plan"

    cmd = librecad.librecad_cmd("/usr/bin/librecad", dxf, pdf, paper="297x420", monochrome=True)
    assert cmd == ["/usr/bin/librecad", "dxf2pdf", "-a", "-p", "297x420", "-o", str(pdf), "-m", str(dxf)]

    pcmd = librecad.pdftoppm_cmd("/opt/homebrew/bin/pdftoppm", pdf, stem, dpi=200)
    assert pcmd == ["/opt/homebrew/bin/pdftoppm", "-png", "-r", "200", "-singlefile", str(pdf), str(stem)]


def test_freecad_cmd_and_missing_binary(tmp_path, monkeypatch):
    geom = tmp_path / "geometry.json"
    geom.write_text("{}")
    assert freecad.freecad_cmd("/usr/bin/freecadcmd", Path("/tmp/build.py")) == ["/usr/bin/freecadcmd", "/tmp/build.py"]

    monkeypatch.setattr(freecad, "find_freecad", lambda: None)
    res = freecad.render_freecad(geom, tmp_path / "cad")
    assert not res.ok and res.skipped
    assert "FreeCAD not found" in res.message


def test_parse_args_defaults_and_filters(monkeypatch):
    monkeypatch.setattr(parallel, "list_variants", lambda: ["optie_1", "optie_2"])

    cfg = parallel.parse_args([])
    assert [t.name for t in cfg.targets] == ["current"]
    assert cfg.backends == list(parallel.ALL_BACKENDS)

    cfg_cad = parallel.parse_args(["--all", "--skip", "freecad"], default_backends=parallel.CAD_BACKENDS)
    assert [t.name for t in cfg_cad.targets] == ["current", "optie_1", "optie_2"]
    assert cfg_cad.backends == ["librecad"]

    cfg_only = parallel.parse_args(["--variant", "optie_1", "--only=librecad,freecad", "--workers", "2"])
    assert [t.name for t in cfg_only.targets] == ["optie_1"]
    assert cfg_only.backends == ["librecad", "freecad"]
    assert cfg_only.workers == 2

    cfg_styled = parallel.parse_args(
        [
            "--variant",
            "optie_1",
            "--only",
            "blender",
            "--style",
            "warm_minimal_playful",
            "--device",
            "gpu",
            "--resolution",
            "960x640",
            "--passes",
            "--no-glb",
        ]
    )
    assert cfg_styled.blender_extra == [
        "--style",
        "warm_minimal_playful",
        "--device",
        "gpu",
        "--resolution",
        "960x640",
        "--passes",
        "--no-glb",
    ]


def test_parse_args_rejects_unknown_backend():
    with pytest.raises(SystemExit):
        parallel.parse_args(["--only", "autocad_98"])


def test_parallel_execute_runs_backends_concurrently_and_handles_skip(tmp_path, monkeypatch):
    target = parallel.RenderTarget(name="current", variant=None, out=outputs(derived=tmp_path))
    target.geometry.parent.mkdir(parents=True)
    target.dxf.parent.mkdir(parents=True)
    target.geometry.write_text("{}")
    target.dxf.write_text("0\nEOF\n")

    monkeypatch.setattr(
        parallel,
        "_run_librecad_job",
        lambda t, allow_fallback: parallel.BackendOutcome(t.name, "librecad", "OK", 0.2, "OK (librecad)"),
    )
    monkeypatch.setattr(
        parallel,
        "_run_freecad_job",
        lambda t: parallel.BackendOutcome(t.name, "freecad", "SKIPPED", 0.0, "FreeCAD not found"),
    )

    cfg = parallel.RunConfig(targets=[target], backends=["librecad", "freecad"], workers=2)
    outcomes = parallel.execute(cfg)
    by_backend = {o.backend: o for o in outcomes}
    assert by_backend["librecad"].status == "OK"
    assert by_backend["freecad"].status == "SKIPPED"
    summary = parallel.format_summary(outcomes)
    assert "librecad" in summary and "freecad" in summary
