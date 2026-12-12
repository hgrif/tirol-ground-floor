"""Machine-wide Blender render queue + input-hash skip, shared by every agent (Claude, Antigravity) and worktree.

Queue: every Blender subprocess launched by scripts/blender/run.py first takes one of N slots, an ``flock`` on
``<git common dir>/tirol-render/slot-<i>.lock``. The git common dir is the same for the main checkout and all its
worktrees, so agents in different worktrees queue behind each other instead of all grabbing every CPU core / the GPU.
The kernel drops the lock when the holder exits (also on a crash or kill), so a stale lock cannot block the queue.

    TIROL_RENDER_SLOTS=N        concurrent Blender jobs on this machine (default 1)
    TIROL_RENDER_LOCK_DIR=path  where the slot files live (default <git common dir>/tirol-render)
    TIROL_RENDER_QUEUE=off      disable the queue (e.g. inside a sandbox without write access)

Skip: ``input_key`` hashes everything a render depends on (geometry.json, scripts/blender/*.py except run.py,
build_item_glbs.py and render_catalog_decor.py, assets/ except the Pascal-only GLBs of ``tirol.pascal.OWN_GLBS``,
model/styles/, the build_model.py arguments, the Blender binary). run.py stores it per argument set in
``views/<style>/render_inputs.json`` after a successful render and skips the next render when it still matches
and the outputs exist. The stamp is committed with the views, so after a merge `main` knows which renders are current.
"""

from __future__ import annotations

import contextlib
import fcntl
import functools
import hashlib
import json
import os
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STAMP_NAME = "render_inputs.json"
POLL_S = 2.0
REPORT_EVERY_S = 60.0

# build_model.py arguments that only say *where* things go or how fast: not part of the render's identity
_PATH_ARGS = ("--geometry", "--out", "--passes-dir", "--threads")


# ---------------------------------------------------------------------------------------------------------------
# queue


def slots() -> int:
    try:
        return max(1, int(os.environ.get("TIROL_RENDER_SLOTS", "1")))
    except ValueError:
        return 1


def queue_enabled() -> bool:
    return os.environ.get("TIROL_RENDER_QUEUE", "on").lower() not in ("off", "0", "false", "no")


def lock_dir(root: Path = ROOT) -> Path:
    if env := os.environ.get("TIROL_RENDER_LOCK_DIR"):
        return Path(env)
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=root, capture_output=True, text=True, check=True,
        ).stdout.strip()  # fmt: skip
        return Path(out) / "tirol-render"
    except (OSError, subprocess.CalledProcessError):
        return Path.home() / ".cache/tirol/render"


def _holder(path: Path) -> str:
    try:
        info = json.loads(path.read_text() or "{}")
    except (OSError, ValueError):
        return "unknown"
    if not info:
        return "unknown"
    age = time.time() - info.get("since", time.time())
    return f"{info.get('job', '?')} in {info.get('worktree', '?')} (pid {info.get('pid', '?')}, {age:.0f}s)"


@contextlib.contextmanager
def render_slot(job: str, root: Path = ROOT, log=print) -> Iterator[int | None]:
    """Block until one of the machine-wide render slots is free; yield its index (None if the queue is off)."""
    if not queue_enabled():
        yield None
        return
    d = lock_dir(root)
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        log(f"[queue] cannot create {d} ({e}); rendering without the queue", flush=True)
        yield None
        return
    n = slots()
    paths = [d / f"slot-{i}.lock" for i in range(n)]
    t0 = time.monotonic()
    last_report = -REPORT_EVERY_S
    while True:
        for i, p in enumerate(paths):
            fh = open(p, "a+")  # noqa: SIM115 - held for the slot's lifetime
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                fh.close()
                continue
            waited = time.monotonic() - t0
            if waited >= POLL_S:
                log(f"[queue] got render slot {i} for {job} after {waited:.0f}s", flush=True)
            fh.seek(0)
            fh.truncate()
            fh.write(json.dumps({"pid": os.getpid(), "job": job, "worktree": str(root), "since": time.time()}))
            fh.flush()
            try:
                yield i
            finally:
                fh.seek(0)
                fh.truncate()
                fh.flush()
                fcntl.flock(fh, fcntl.LOCK_UN)
                fh.close()
            return
        now = time.monotonic()
        if now - last_report >= REPORT_EVERY_S:
            held = "; ".join(_holder(p) for p in paths)
            log(f"[queue] {job}: waiting for a render slot ({n} on this machine), held by: {held}", flush=True)
            last_report = now
        time.sleep(POLL_S)


# ---------------------------------------------------------------------------------------------------------------
# input-hash skip


@functools.lru_cache(maxsize=4096)
def _sha(path: str, size: int, mtime_ns: int) -> bytes:
    """Content hash, cached while size and mtime stay the same (the dashboard computes many keys in one process)."""
    return hashlib.sha256(Path(path).read_bytes()).digest()


def _hash_files(h, files: list[Path], root: Path) -> None:
    for f in sorted(files):
        if f.is_file():
            st = f.stat()
            h.update(f.relative_to(root).as_posix().encode() + b"\0")
            h.update(_sha(str(f), st.st_size, st.st_mtime_ns))


def identity_args(build_args: list[str]) -> list[str]:
    """The build_model.py args minus path/thread args (which differ per worktree but don't change the pixels)."""
    out: list[str] = []
    i = 0
    while i < len(build_args):
        a = build_args[i]
        if a in _PATH_ARGS:
            i += 2
            continue
        if any(a.startswith(p + "=") for p in _PATH_ARGS):
            i += 1
            continue
        out.append(a)
        i += 1
    return out


def input_key(geometry: Path, build_args: list[str], blender: str, root: Path = ROOT) -> str:
    h = hashlib.sha256()
    h.update(b"v1\0")
    h.update(Path(blender).name.encode() + b"\0")
    with contextlib.suppress(OSError):  # a Blender update changes the binary's mtime/size
        st = Path(blender).resolve().stat()
        h.update(f"{st.st_size}:{int(st.st_mtime)}".encode() + b"\0")
    h.update(json.dumps(identity_args(build_args)).encode() + b"\0")
    h.update(hashlib.sha256(geometry.read_bytes()).digest())
    from tirol.pascal import OWN_GLBS  # Pascal-only models (built from furniture.py, never loaded by a render)

    # runners and the catalog's decor studio: no variant render loads them
    runners = ("run.py", "build_item_glbs.py", "render_catalog_decor.py")
    skip = {*(f"scripts/blender/{n}" for n in runners), *(g["path"] for g in OWN_GLBS.values())}
    scripts = [p for p in (root / "scripts/blender").glob("*.py") if p.relative_to(root).as_posix() not in skip]
    _hash_files(h, scripts, root)
    assets = [p for p in (root / "assets").rglob("*") if p.name != ".DS_Store"]
    _hash_files(h, [p for p in assets if p.relative_to(root).as_posix() not in skip], root)
    _hash_files(h, list((root / "model/styles").rglob("*")), root)
    return h.hexdigest()


def stamp_key(build_args: list[str]) -> str:
    return " ".join(identity_args(build_args)) or "(default)"


def is_current(views: Path, build_args: list[str], key: str) -> bool:
    stamp = views / STAMP_NAME
    if not stamp.is_file() or not any(views.glob("*.png")):
        return False
    try:
        return json.loads(stamp.read_text()).get(stamp_key(build_args)) == key
    except (OSError, ValueError):
        return False


def glb_args(style: str | None) -> list[str]:
    """The stamp identity of a .glb export: the model depends on the style, not on cameras or render settings."""
    return ["--glb", *(["--style", style] if style else [])]


def glb_stamp(glb: Path) -> Path:
    return glb.with_suffix(".inputs.json")


def glb_is_current(glb: Path, key: str) -> bool:
    try:
        return glb.is_file() and json.loads(glb_stamp(glb).read_text()).get("key") == key
    except (OSError, ValueError):
        return False


def record_glb(glb: Path, key: str) -> None:
    glb_stamp(glb).write_text(json.dumps({"key": key}) + "\n")


def record(views: Path, build_args: list[str], key: str) -> None:
    stamp = views / STAMP_NAME
    try:
        data = json.loads(stamp.read_text()) if stamp.is_file() else {}
    except (OSError, ValueError):
        data = {}
    data[stamp_key(build_args)] = key
    views.mkdir(parents=True, exist_ok=True)
    stamp.write_text(json.dumps(dict(sorted(data.items())), indent=2) + "\n")
