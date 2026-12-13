"""(Re)generate the MakeHuman scale figures in assets/people/ (man, woman, child .glb).

Downloads the MPFB 2 Blender extension (GPL code) and the MakeHuman CC0 system-asset pack (skins, clothes, hair)
into the git-ignored `.tools/` folder, installs them into a project-local Blender profile (your own Blender
settings are untouched), then runs `scripts/blender/make_people.py` inside Blender.

    uv run python scripts/make_people.py            # all figures
    uv run python scripts/make_people.py woman      # one figure
"""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / ".tools"
DL = TOOLS / "downloads"
USER_RES = TOOLS / "blender_user"
MPFB_DATA = USER_RES / "extensions/.user/user_default/mpfb/data"
UA = {"User-Agent": "tirol-ground-floor-renderer/1.0"}

MPFB_SHA = "c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad"
MPFB_ZIP = (
    "add-on-mpfb-v2.0.18.zip",
    f"https://extensions.blender.org/download/sha256:{MPFB_SHA}/add-on-mpfb-v2.0.18.zip",
    MPFB_SHA,
)
# Upstream MakeHuman Community asset pack does not publish a pinned SHA-256; fetch over HTTPS and validate members.
ASSETS_ZIP = (
    "makehuman_system_assets_cc0.zip",
    "https://files.makehumancommunity.org/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip",
    None,
)

sys.path.insert(0, str(ROOT / "scripts/blender"))
from run import find_blender


def fetch(name: str, url: str, sha256: str | None) -> Path:
    dest = DL / name
    if not dest.exists():
        DL.mkdir(parents=True, exist_ok=True)
        print(f"[people] downloading {name}")
        fd, tmp_name = tempfile.mkstemp(prefix=f".{name}.", suffix=".tmp", dir=DL)
        tmp_path = Path(tmp_name)
        try:
            h = hashlib.sha256()
            with (
                os.fdopen(fd, "wb") as f,
                urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r,
            ):
                while chunk := r.read(65536):
                    f.write(chunk)
                    h.update(chunk)
            if sha256 and h.hexdigest() != sha256:
                raise SystemExit(f"sha256 mismatch for {name}")
            os.replace(tmp_path, dest)
        except BaseException:
            tmp_path.unlink(missing_ok=True)
            raise
    elif sha256 and hashlib.sha256(dest.read_bytes()).hexdigest() != sha256:
        dest.unlink()
        raise SystemExit(f"sha256 mismatch for {name}")
    return dest


def _safe_extract(zip_path: Path, dest_dir: Path) -> None:
    base = dest_dir.resolve()
    with zipfile.ZipFile(zip_path) as z:
        members = z.infolist()
        for info in members:
            mode = (info.external_attr >> 16) & 0o170000
            if mode == stat.S_IFLNK:
                raise ValueError(f"refusing symlink in zip archive: {info.filename!r}")
            member_path = Path(info.filename)
            if member_path.is_absolute() or ".." in member_path.parts:
                raise ValueError(f"refusing unsafe zip member path: {info.filename!r}")
            target = (base / member_path).resolve()
            if not target.is_relative_to(base):
                raise ValueError(f"zip member escapes destination: {info.filename!r}")
        base.mkdir(parents=True, exist_ok=True)
        for info in members:
            target = (base / info.filename).resolve()
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info, "r") as src, target.open("wb") as dst:
                    shutil.copyfileobj(src, dst)


def main() -> None:
    blender = find_blender()
    env = {**os.environ, "BLENDER_USER_RESOURCES": str(USER_RES)}
    if not (USER_RES / "extensions/user_default/mpfb").exists():
        zip_path = fetch(*MPFB_ZIP)
        subprocess.run(
            [blender, "--command", "extension", "install-file", "--repo", "user_default", "--enable", str(zip_path)],
            env=env,
            check=True,
        )
    if not (MPFB_DATA / "skins").exists():
        _safe_extract(fetch(*ASSETS_ZIP), MPFB_DATA)
    script = ROOT / "scripts/blender/make_people.py"
    subprocess.run(
        [blender, "-b", "--python-exit-code", "1", "--python", str(script), "--", *sys.argv[1:]],
        env=env,
        check=True,
    )


if __name__ == "__main__":
    main()
