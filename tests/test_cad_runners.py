"""Tests for LibreCAD, FreeCAD, and parallel multi-backend orchestrator (no CAD binaries required)."""

from __future__ import annotations

import concurrent.futures
import importlib.util
import sys
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import ezdxf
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


def test_freecad_uses_isolated_temp_home_and_cleans_up(tmp_path, monkeypatch):
    geom = tmp_path / "geometry.json"
    geom.write_text("{}")
    monkeypatch.delenv("FREECAD_USER_HOME", raising=False)
    monkeypatch.delenv("FREECAD_USER_DATA", raising=False)
    monkeypatch.delenv("FREECAD_USER_TEMP", raising=False)
    monkeypatch.setattr(freecad, "find_freecad", lambda: "/usr/bin/freecadcmd")

    seen_homes: list[Path] = []

    def _fake_run(cmd, *, env, **kwargs):
        home = Path(env["FREECAD_USER_HOME"])
        assert home.is_dir()
        assert env["FREECAD_USER_DATA"] == str(home)
        assert env["FREECAD_USER_TEMP"] == str(home)
        seen_homes.append(home)
        out_dir = Path(env["TIROL_FC_OUT"])
        (out_dir / f"{env['TIROL_FC_NAME']}.FCStd").write_bytes(b"fc")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(freecad.subprocess, "run", _fake_run)

    r1 = freecad.render_freecad(geom, tmp_path / "out1")
    r2 = freecad.render_freecad(geom, tmp_path / "out2")
    assert r1.ok and r2.ok
    assert len(seen_homes) == 2
    assert seen_homes[0] != seen_homes[1]
    assert all(p.name.startswith("tirol_freecad_") for p in seen_homes)
    assert all(not p.exists() for p in seen_homes)

    # Explicit FREECAD_USER_HOME is respected and not deleted
    explicit = tmp_path / "my_fc_home"
    monkeypatch.setenv("FREECAD_USER_HOME", str(explicit))
    r3 = freecad.render_freecad(geom, tmp_path / "out3")
    assert r3.ok
    assert seen_homes[2] == explicit
    assert explicit.is_dir()


def test_librecad_ezdxf_fallback_is_thread_safe(tmp_path):
    dxf_paths: list[Path] = []
    for i in range(4):
        doc = ezdxf.new("R2010")
        msp = doc.modelspace()
        msp.add_line((0, 0), (1000 + i * 100, 0))
        msp.add_line((0, 0), (0, 800))
        p = tmp_path / f"plan_{i}.dxf"
        doc.saveas(p)
        dxf_paths.append(p)

    def _render(i: int) -> librecad.LibreCADResult:
        return librecad.render_dxf_ezdxf(dxf_paths[i], tmp_path / f"out_{i}", dpi=72)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_render, range(4)))

    for res in results:
        assert res.ok
        assert res.pdf is not None and res.pdf.is_file() and res.pdf.stat().st_size > 0
        assert res.png is not None and res.png.is_file() and res.png.stat().st_size > 0


def test_librecad_surfaces_pdftoppm_failure(tmp_path, monkeypatch):
    dxf = tmp_path / "plan.dxf"
    dxf.write_text("0\nEOF\n")
    out_dir = tmp_path / "out"

    monkeypatch.setattr(librecad, "find_librecad", lambda: "/usr/bin/librecad")
    monkeypatch.setattr(librecad, "find_pdftoppm", lambda: "/usr/bin/pdftoppm")

    def _fake_run(cmd, **kwargs):
        if cmd[0] == "/usr/bin/librecad":
            pdf = Path(cmd[cmd.index("-o") + 1])
            pdf.write_bytes(b"%PDF-1.4\n")
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        return types.SimpleNamespace(returncode=2, stdout="", stderr="Syntax Error: corrupt PDF")

    monkeypatch.setattr(librecad.subprocess, "run", _fake_run)

    res = librecad.render_librecad(dxf, out_dir, allow_fallback=False)
    assert not res.ok
    assert res.renderer == "librecad"
    assert res.pdf == out_dir / "cad_plan.pdf"
    assert res.png is None
    assert "pdftoppm failed (rc=2)" in res.message
    assert "corrupt PDF" in res.message


def test_parallel_parse_args_equals_forms_and_styled_overview(tmp_path, monkeypatch):
    cfg = parallel.parse_args(
        [
            "--variant=optie_1",
            "--only=blender",
            "--blender-workers=2",
            "--engine=cycles",
            "--style=tirol_main",
            "--samples=32",
            "--resolution=960x640",
            "--angles=0",
        ]
    )
    assert cfg.blender_workers == 2
    assert cfg.backends == ["blender"]
    assert cfg.blender_extra == [
        "--engine",
        "cycles",
        "--style",
        "tirol_main",
        "--samples",
        "32",
        "--resolution",
        "960x640",
        "--angles",
        "0",
    ]

    target = parallel.RenderTarget(name="optie_1", variant="optie_1", out=outputs("optie_1", derived=tmp_path))
    styled_overview = target.out.view_dir("tirol_main") / "overview.png"
    styled_overview.parent.mkdir(parents=True)
    styled_overview.write_bytes(b"png")
    target.out.model_dir.mkdir(parents=True)
    styled_blend = target.out.model_dir / "model_tirol_main.blend"
    styled_blend.write_bytes(b"blend")

    monkeypatch.setattr(
        parallel.subprocess,
        "run",
        lambda *a, **k: types.SimpleNamespace(returncode=0, stdout="", stderr=""),
    )

    import threading

    out = parallel._run_blender_job(target, ["--style", "tirol_main"], threading.Semaphore(1))
    assert out.status == "OK"
    assert styled_overview in out.outputs
    assert styled_blend in out.outputs


def test_build_freecad_wrap_hlr_svg_escapes_title(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.setitem(sys.modules, "FreeCAD", types.ModuleType("FreeCAD"))
    monkeypatch.setitem(sys.modules, "Part", types.ModuleType("Part"))
    spec = importlib.util.spec_from_file_location("_test_build_freecad", root / "scripts/cad/build_freecad.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    svg = mod._wrap_hlr_svg('<path d="M 0 0 L 100 100"/>', 'Plan <A & B> "test"')
    assert "<title>Plan &lt;A &amp; B&gt; &quot;test&quot;</title>" in svg
    parsed = ET.fromstring(svg)
    title_el = parsed.find("{http://www.w3.org/2000/svg}title")
    assert title_el is not None and title_el.text == 'Plan <A & B> "test"'
