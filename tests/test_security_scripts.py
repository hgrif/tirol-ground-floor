"""Security & download-hygiene tests for scripts/fetch_assets.py, make_people.py, and build_mood_gallery.py."""

from __future__ import annotations

import hashlib
import importlib.util
import stat
import sys
import zipfile
from pathlib import Path

import pytest

from tirol.plan import ROOT


def _load_script(name: str):
    path = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_script_{name}", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_fetch_assets_safe_subpath_and_atomic_download(tmp_path: Path, monkeypatch):
    fa = _load_script("fetch_assets")

    assert fa._safe_subpath(tmp_path, "textures/albedo.png") == (tmp_path / "textures/albedo.png").resolve()
    with pytest.raises(ValueError, match="unsafe remote path"):
        fa._safe_subpath(tmp_path, "../escape.png")
    with pytest.raises(ValueError, match="unsafe remote path"):
        fa._safe_subpath(tmp_path, "/etc/passwd")

    class _FakeResp:
        def __init__(self, chunks):
            self._chunks = list(chunks)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _n=-1):
            return self._chunks.pop(0) if self._chunks else b""

    payload = b"hello-asset"
    good_md5 = hashlib.md5(payload).hexdigest()
    monkeypatch.setattr(fa.urllib.request, "urlopen", lambda *a, **k: _FakeResp([payload]))
    dest = tmp_path / "out.bin"
    with pytest.raises(SystemExit, match="md5 mismatch"):
        fa.download("https://example.com/out.bin", dest, md5="0" * 32)
    assert not dest.exists()
    assert list(tmp_path.iterdir()) == []

    monkeypatch.setattr(fa.urllib.request, "urlopen", lambda *a, **k: _FakeResp([b"hello-", b"asset"]))
    fa.download("https://example.com/out.bin", dest, md5=good_md5)
    assert dest.read_bytes() == payload
    assert [p.name for p in tmp_path.iterdir()] == ["out.bin"]


def test_fetch_assets_blender_uses_python_exit_code(tmp_path: Path, monkeypatch):
    fa = _load_script("fetch_assets")
    monkeypatch.setattr(fa, "ROOT", tmp_path)
    monkeypatch.setattr(fa, "FURN_DIR", tmp_path / "assets/furniture")

    monkeypatch.setattr(
        fa,
        "get_json",
        lambda _url: {
            "gltf": {
                "1k": {
                    "gltf": {
                        "url": "https://cdn.example/chair.gltf",
                        "include": {"textures/a.png": {"url": "https://cdn.example/a.png"}},
                    }
                }
            }
        },
    )
    monkeypatch.setattr(
        fa,
        "download",
        lambda _url, dest, _md5=None: (dest.parent.mkdir(parents=True, exist_ok=True), dest.write_bytes(b"x")),
    )

    cmds: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        cmds.append(cmd)
        Path(cmd[-1]).write_bytes(b"glb-bytes")

    monkeypatch.setattr(fa.subprocess, "run", fake_run)
    out = fa.fetch_model("chair", "1k", "/usr/bin/blender", force=True)
    assert out.read_bytes() == b"glb-bytes"
    assert "--python-exit-code" in cmds[0]
    idx = cmds[0].index("--python-exit-code")
    assert cmds[0][idx + 1] == "1"


def test_make_people_https_safe_extract_and_exit_code(tmp_path: Path, monkeypatch):
    mp = _load_script("make_people")
    assert mp.ASSETS_ZIP[1].startswith("https://")

    # Good archive extracts cleanly
    good_zip = tmp_path / "good.zip"
    with zipfile.ZipFile(good_zip, "w") as z:
        z.writestr("skins/default.png", b"png")
    target = tmp_path / "extract_ok"
    mp._safe_extract(good_zip, target)
    assert (target / "skins/default.png").read_bytes() == b"png"

    # Traversal archive rejected before writing anything
    bad_zip = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad_zip, "w") as z:
        z.writestr("ok.txt", b"ok")
        z.writestr("../escape.txt", b"nope")
    target_bad = tmp_path / "extract_bad"
    with pytest.raises(ValueError, match="unsafe zip member"):
        mp._safe_extract(bad_zip, target_bad)
    assert not target_bad.exists()

    # Symlink member rejected
    sym_zip = tmp_path / "sym.zip"
    with zipfile.ZipFile(sym_zip, "w") as z:
        info = zipfile.ZipInfo("link")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        z.writestr(info, "/etc/passwd")
    target_sym = tmp_path / "extract_sym"
    with pytest.raises(ValueError, match="refusing symlink"):
        mp._safe_extract(sym_zip, target_sym)
    assert not target_sym.exists()

    # Atomic download removes temp file on sha256 mismatch
    monkeypatch.setattr(mp, "DL", tmp_path / "dl")

    class _FakeResp:
        def __init__(self, data: bytes):
            self._chunks = [data]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _n=-1):
            return self._chunks.pop(0) if self._chunks else b""

    monkeypatch.setattr(mp.urllib.request, "urlopen", lambda *a, **k: _FakeResp(b"bad-bytes"))
    with pytest.raises(SystemExit, match="sha256 mismatch"):
        mp.fetch("test.zip", "https://example.com/test.zip", "0" * 64)
    assert list((tmp_path / "dl").iterdir()) == []

    # Blender invocation passes --python-exit-code 1
    monkeypatch.setattr(mp, "USER_RES", tmp_path / "blender_user")
    monkeypatch.setattr(mp, "MPFB_DATA", tmp_path / "mpfb_data")
    (tmp_path / "blender_user/extensions/user_default/mpfb").mkdir(parents=True)
    (tmp_path / "mpfb_data/skins").mkdir(parents=True)
    monkeypatch.setattr(mp, "find_blender", lambda: "/usr/bin/blender")
    cmds: list[list[str]] = []
    monkeypatch.setattr(mp.subprocess, "run", lambda cmd, **kwargs: cmds.append(cmd))
    monkeypatch.setattr(mp.sys, "argv", ["make_people.py", "woman"])
    mp.main()
    assert "--python-exit-code" in cmds[0]
    assert cmds[0][cmds[0].index("--python-exit-code") + 1] == "1"


def test_build_mood_gallery_escapes_script_json_and_html():
    bmg = _load_script("build_mood_gallery")

    dumped = bmg._js_json({"msg": "</script><script>alert(1)</script>\u2028\u2029"}, ensure_ascii=False)
    assert "</script>" not in dumped
    assert "<\\/script>" in dumped
    assert "\u2028" not in dumped and "\\u2028" in dumped
    assert "\u2029" not in dumped and "\\u2029" in dumped

    page = bmg.render_page(
        "Title <script>x</script>",
        {"o1_living_front_mood": "data:image/jpeg;base64,AA=="},
        {"1_living_front": {"score": 8, "diff": "</script><img onerror=alert(1)>"}},
    )
    assert "Title &lt;script&gt;x&lt;/script&gt;" in page
    assert "const CHECKS=" in page
    # No unescaped </script> inside the JSON blob before the real closing </script>
    script_body = page.split("<script>", 1)[1].rsplit("</script>", 1)[0]
    assert "</script>" not in script_body
    assert "const esc=" in script_body
    assert "${esc(badge(c))}" in script_body
    assert "${safeName}" in script_body
