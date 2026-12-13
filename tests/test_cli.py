"""CLI dispatch, argparse validation, lazy imports, and pass-through routing (`tirol.cli`)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tirol import cli


@pytest.mark.parametrize("flag", ["-h", "--help", "help"])
def test_help_exits_zero(flag, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([flag])
    assert exc.value.code == 0
    assert "Base plan:" in capsys.readouterr().out


def test_unknown_command_exits_two(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["no-such-command"])
    assert exc.value.code == 2
    assert "unknown command" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv",
    [
        ["variants", "--bogus"],
        ["styles", "--bogus"],
        ["validate", "--bogus"],
        ["measurement-template", "--bogus"],
        ["style-status", "--bogus"],
        ["style-palette", "some_dir", "--bogus"],
        ["style-validate", "tirol_main", "--bogus"],
        ["style-validate"],
        ["check-variant"],
        ["render-variant"],
    ],
)
def test_unknown_flags_and_missing_args_rejected(argv):
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert exc.value.code == 2


def test_variants_and_styles_commands(capsys):
    cli.main(["variants"])
    out_v = capsys.readouterr().out
    assert "optie_1" in out_v and "optie_5" in out_v

    cli.main(["styles"])
    out_s = capsys.readouterr().out
    assert "tirol_main" in out_s


def test_style_validate_command(capsys):
    cli.main(["style-validate", "tirol_main"])
    out = capsys.readouterr().out
    assert "style tirol_main: OK" in out


def test_style_status_parses_flags(monkeypatch, capsys):
    seen: list[tuple] = []

    def fake_status(variant, *, style, max_age_hours):
        seen.append((variant, style, max_age_hours))
        return {
            "status": "fresh",
            "layer1_count": 2,
            "layer1_oldest_age_h": 1.0,
            "mood_count": 0,
            "mood_oldest_age_h": None,
            "action": "ok",
        }

    from tirol.style import mood as style_mood

    monkeypatch.setattr(style_mood, "styled_render_status", fake_status)
    cli.main(["style-status", "optie_1", "optie_2", "--style", "warm_minimal_playful", "--max-age-hours", "12.5"])
    assert seen == [
        ("optie_1", "warm_minimal_playful", 12.5),
        ("optie_2", "warm_minimal_playful", 12.5),
    ]
    out = capsys.readouterr().out
    assert "optie_1" in out and "optie_2" in out and "warm_minimal_playful" in out


def test_style_palette_parses_flags(tmp_path, monkeypatch, capsys):
    seen: list[tuple] = []

    def fake_extract(img_dir, *, name, k_global):
        seen.append((img_dir, name, k_global))
        return {
            "image_count": 2,
            "figure": tmp_path / "pal.png",
            "global_palette": [
                {"hex": "#D8CEC0", "pixel_share": 0.6, "image_count": 2, "role": "base", "name": "sand"}
            ],
        }

    from tirol.style import extract as style_extract

    monkeypatch.setattr(style_extract, "extract_palette", fake_extract)
    cli.main(["style-palette", str(tmp_path), "--name", "custom_set", "--k", "6"])
    assert seen == [(Path(tmp_path), "custom_set", 6)]
    assert "#D8CEC0" in capsys.readouterr().out


def test_passthrough_dispatch_and_exit_codes(monkeypatch):
    calls: list[tuple] = []

    from tirol import ci as ci_mod
    from tirol import lighting as lighting_mod
    from tirol import mix as mix_mod
    from tirol import pascal as pascal_mod
    from tirol import products as products_mod
    from tirol.design import ops as ops_mod
    from tirol.share_view import status as sv_mod
    from tirol.style import gemini as gemini_mod

    monkeypatch.setattr(gemini_mod, "main", lambda a: calls.append(("mood", a)) or 0)
    monkeypatch.setattr(pascal_mod, "main", lambda a: calls.append(("pascal", a)))
    monkeypatch.setattr(mix_mod, "main", lambda c, a: calls.append((c, a)))
    monkeypatch.setattr(ops_mod, "main", lambda c, a: calls.append((c, a)) or 0)
    monkeypatch.setattr(products_mod, "main", lambda a: calls.append(("products", a)) or 0)
    monkeypatch.setattr(lighting_mod, "main", lambda a: calls.append(("lighting", a)) or 0)
    monkeypatch.setattr(ci_mod, "main", lambda a: calls.append(("ci", a)) or 0)
    monkeypatch.setattr(sv_mod, "main", lambda a: calls.append(("share-view-status", a)) or 1)

    cli.main(["mood", "--spend"])
    cli.main(["pascal", "optie_1", "--shots", "--only", "a,b"])
    cli.main(["parts", "kitchen"])
    cli.main(["op", "show", "optie_1"])
    cli.main(["fit", "move-item", "optie_1"])
    cli.main(["products", "optie_1"])
    cli.main(["lighting", "optie_1"])
    cli.main(["check-derived"])
    cli.main(["ci", "--fast"])
    with pytest.raises(SystemExit) as exc:
        cli.main(["share-view-status"])
    assert exc.value.code == 1

    assert calls == [
        ("mood", ["--spend"]),
        ("pascal", ["optie_1", "--shots", "--only=a,b"]),
        ("parts", ["kitchen"]),
        ("op", ["show", "optie_1"]),
        ("fit", ["move-item", "optie_1"]),
        ("products", ["optie_1"]),
        ("lighting", ["optie_1"]),
        ("ci", ["--derived"]),
        ("ci", ["--fast"]),
        ("share-view-status", []),
    ]


def test_cli_import_is_lazy():
    """Importing tirol.cli must not eagerly pull in matplotlib or tirol.design.apply."""
    code = (
        "import sys, tirol.cli; assert 'matplotlib' not in sys.modules; assert 'tirol.design.apply' not in sys.modules"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
