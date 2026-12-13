"""Machine-wide Blender render queue + input-hash skip, shared by every agent (Claude, Antigravity) and worktree.

Queue: every Blender subprocess launched by scripts/blender/run.py first takes one of N slots, an ``flock`` on
``<git common dir>/tirol-render/slot-<i>.lock``. The git common dir is the same for the main checkout and all its
worktrees, so agents in different worktrees queue behind each other instead of all grabbing every CPU core / the GPU.
The kernel drops the lock when the holder exits (also on a crash or kill), so a stale lock cannot block the queue.

    TIROL_RENDER_SLOTS=N        concurrent Blender jobs on this machine (default 1)
    TIROL_RENDER_LOCK_DIR=path  where the slot files live (default <git common dir>/tirol-render)
    TIROL_RENDER_QUEUE=off      disable the queue (e.g. inside a sandbox without write access)

Skip: ``input_key`` hashes everything a render depends on (geometry.json, scripts/blender/**/*.py except non-render
scripts, shared pure-Python modules ``src/tirol/cameras.py``, ``src/tirol/stair.py``, ``src/tirol/design/library.py``,
and ``src/tirol/design/seating.py``, assets/ except the
Pascal-only GLBs of ``tirol.pascal.OWN_GLBS`` and unrelated style textures/HDRIs, the active style's resolved chain and
referenced exterior backdrop photos/textures/HDRI, canonicalized build_model.py arguments, and the Blender binary).
run.py stores it per argument set in ``views/<style>/render_inputs.json`` (under an ``flock`` + atomic replace) after a
successful render and skips the next render when it still matches and the expected outputs exist. The stamp is committed
with the views, so after a merge `main` knows which renders are current.
"""

from __future__ import annotations

import contextlib
import fcntl
import functools
import hashlib
import json
import os
import subprocess
import tempfile
import time
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STAMP_NAME = "render_inputs.json"
POLL_S = 2.0
REPORT_EVERY_S = 60.0

# build_model.py arguments that only say *where* things go or how fast: not part of the render's identity
_PATH_ARGS = frozenset({"--geometry", "--out", "--passes-dir", "--threads"})
_BOOL_FLAGS = frozenset({"--no-render", "--passes", "--glb", "--no-glb", "--no-blend"})
_NON_RENDER_SCRIPTS = frozenset(
    {
        "scripts/blender/run.py",
        "scripts/blender/build_item_glbs.py",
        "scripts/blender/render_catalog.py",
        "scripts/blender/render_catalog_decor.py",
        "scripts/blender/make_people.py",
        "scripts/blender/render_trial.py",
    }
)
_SHARED_SRC = (
    "src/tirol/cameras.py",
    "src/tirol/stair.py",
    "src/tirol/design/library.py",
    "src/tirol/design/seating.py",
)
_ORBIT_NAMES_4 = ("front_left", "front_right", "rear_right", "rear_left")
_DEFAULT_NAMED_CAMERAS = ("dining_to_shed",)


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
    with Path(path).open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").digest()


def _rel_label(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        try:
            return path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            return path.resolve().as_posix()


def _hash_files(h, files: Iterable[Path], root: Path, seen: set[Path] | None = None) -> None:
    dedup: list[tuple[str, Path]] = []
    for f in files:
        if not f.is_file():
            continue
        if seen is not None:
            resolved = f.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
        dedup.append((_rel_label(f, root), f))
    for label, f in sorted(dedup, key=lambda item: item[0]):
        st = f.stat()
        h.update(label.encode() + b"\0")
        h.update(_sha(str(f), st.st_size, st.st_mtime_ns))


def _parse_identity_pairs(build_args: list[str]) -> tuple[dict[str, str | None], list[str]]:
    """Parse build_model.py args (minus path/thread args) into canonical flag->value pairs and bare tokens."""
    by_flag: dict[str, str | None] = {}
    bare: list[str] = []
    i = 0
    while i < len(build_args):
        a = build_args[i]
        if a == "(default)":
            i += 1
            continue
        if a.startswith("--") and "=" in a:
            flag, val = a.split("=", 1)
            i += 1
            if flag in _PATH_ARGS:
                continue
            if flag == "--only":
                val = ",".join(sorted({x.strip() for x in val.split(",") if x.strip()}))
            by_flag[flag] = val
            continue
        if a in _PATH_ARGS:
            i += 2
            continue
        if a in _BOOL_FLAGS:
            by_flag[a] = None
            i += 1
            continue
        if a.startswith("--"):
            if i + 1 < len(build_args) and not build_args[i + 1].startswith("--"):
                val = build_args[i + 1]
                if a == "--only":
                    val = ",".join(sorted({x.strip() for x in val.split(",") if x.strip()}))
                by_flag[a] = val
                i += 2
            else:
                by_flag[a] = None
                i += 1
            continue
        bare.append(a)
        i += 1
    return by_flag, bare


def _raw_arg_value(build_args: list[str], flag: str) -> str | None:
    """Read a flag's value from raw build_args (including path args like --out)."""
    val: str | None = None
    i = 0
    while i < len(build_args):
        a = build_args[i]
        if a == flag and i + 1 < len(build_args):
            val = build_args[i + 1]
            i += 2
            continue
        if a.startswith(flag + "="):
            val = a.split("=", 1)[1]
        i += 1
    return val


def identity_args(build_args: list[str]) -> list[str]:
    """Canonical build_model.py args minus path/thread args (which differ per worktree but don't change the pixels)."""
    by_flag, bare = _parse_identity_pairs(build_args)
    out: list[str] = []
    for flag in sorted(by_flag):
        val = by_flag[flag]
        out.append(flag)
        if val is not None:
            out.append(val)
    out.extend(sorted(bare))
    return out


def _find_style_file(style_arg: str, root: Path) -> Path | None:
    p = Path(style_arg)
    if p.is_absolute():
        if p.is_file():
            return p
    else:
        cand = root / p
        if cand.is_file():
            return cand
    cand = root / "model/styles" / f"{p.stem}.json"
    if cand.is_file():
        return cand
    return None


def _resolve_style_chain(style_arg: str, root: Path, _seen: frozenset[Path] = frozenset()) -> tuple[list[Path], dict]:
    """Return ``(chain_files, merged_dict)`` for ``style_arg`` following its ``extends`` chain."""
    path = _find_style_file(style_arg, root)
    if path is None:
        return [], {}
    resolved = path.resolve()
    if resolved in _seen:
        return [], {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [path], {}
    if not isinstance(raw, dict):
        return [path], {}
    parent_name = raw.get("extends")
    if isinstance(parent_name, str) and parent_name:
        parent_files, parent = _resolve_style_chain(parent_name, root, _seen | {resolved})
        merged = {**parent, **raw}
        for key in ("materials", "furniture_assets", "reference_boards"):
            p_val = parent.get(key) if isinstance(parent.get(key), dict) else {}
            c_val = raw.get(key) if isinstance(raw.get(key), dict) else {}
            merged[key] = {**p_val, **c_val}
        return [*parent_files, path], merged
    return [path], raw


def _resolve_rel_file(raw_path: object, root: Path) -> Path | None:
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    p = Path(raw_path)
    cand = p if p.is_absolute() else root / p
    return cand if cand.is_file() else None


def _style_inputs(style_arg: str, root: Path) -> list[Path]:
    """Files that an active style contributes to a Blender render: its extends chain, backdrops, textures, and HDRI."""
    chain_files, merged = _resolve_style_chain(style_arg, root)
    files: list[Path] = list(chain_files)

    exterior = merged.get("exterior")
    if isinstance(exterior, dict):
        for k, v in exterior.items():
            if (k.endswith("_backdrop") or k in ("rear_view_backdrop", "front_view_backdrop")) and (
                f := _resolve_rel_file(v, root)
            ):
                files.append(f)

    materials = merged.get("materials")
    if isinstance(materials, dict):
        for spec in materials.values():
            if isinstance(spec, dict) and (f := _resolve_rel_file(spec.get("texture"), root)):
                files.append(f)

    lighting = merged.get("lighting")
    if isinstance(lighting, dict) and (f := _resolve_rel_file(lighting.get("hdri"), root)):
        files.append(f)

    furniture_assets = merged.get("furniture_assets")
    if isinstance(furniture_assets, dict):
        for spec in furniture_assets.values():
            if isinstance(spec, dict) and (f := _resolve_rel_file(spec.get("glb"), root)):
                files.append(f)

    return files


def input_key(geometry: Path, build_args: list[str], blender: str, root: Path = ROOT) -> str:
    h = hashlib.sha256()
    h.update(b"v2\0")
    h.update(Path(blender).name.encode() + b"\0")
    with contextlib.suppress(OSError):  # a Blender update changes the binary's mtime/size
        st = Path(blender).resolve().stat()
        h.update(f"{st.st_size}:{int(st.st_mtime)}".encode() + b"\0")
    by_flag, _ = _parse_identity_pairs(build_args)
    h.update(json.dumps(identity_args(build_args)).encode() + b"\0")
    with geometry.open("rb") as fh:
        h.update(hashlib.file_digest(fh, "sha256").digest())
    from tirol.pascal import OWN_GLBS  # Pascal-only models (built from furniture.py, never loaded by a render)

    skip = {*_NON_RENDER_SCRIPTS, *(g["path"] for g in OWN_GLBS.values())}
    seen: set[Path] = set()

    blender_dir = root / "scripts/blender"
    scripts = (
        [p for p in blender_dir.rglob("*.py") if p.relative_to(root).as_posix() not in skip]
        if blender_dir.is_dir()
        else []
    )
    _hash_files(h, scripts, root, seen)
    _hash_files(h, [root / rel for rel in _SHARED_SRC], root, seen)

    assets_dir = root / "assets"
    if assets_dir.is_dir():
        assets: list[Path] = []
        for p in assets_dir.rglob("*"):
            if not p.is_file() or p.name == ".DS_Store":
                continue
            rel = p.relative_to(root).as_posix()
            # Style textures and HDRIs are hashed only when referenced by the active style
            if rel in skip or rel.startswith(("assets/textures/", "assets/hdri/")):
                continue
            assets.append(p)
        _hash_files(h, assets, root, seen)

    style_arg = by_flag.get("--style")
    if style_arg:
        _hash_files(h, _style_inputs(style_arg, root), root, seen)

    return h.hexdigest()


def stamp_key(build_args: list[str]) -> str:
    return " ".join(identity_args(build_args)) or "(default)"


def expected_outputs(
    geometry: Path,
    views: Path,
    build_args: list[str],
    out_dir: Path | None = None,
) -> list[Path]:
    """Compute the exact output files (.blend, optional .glb, and view PNGs) a build_model.py run produces."""
    by_flag, _ = _parse_identity_pairs(build_args)
    style_arg = by_flag.get("--style")
    style_name = Path(style_arg).stem if style_arg else None
    raw_out = _raw_arg_value(build_args, "--out")
    out_root = out_dir if out_dir is not None else (Path(raw_out) if raw_out else views.parent.parent)

    model_subdir = by_flag.get("--model-subdir") or "model"
    blend_name = by_flag.get("--blend-name") or "model"
    stem = f"{blend_name}_{style_name}" if style_name else blend_name
    model_dir = out_root / model_subdir

    expected: list[Path] = []
    if "--no-blend" not in by_flag:
        expected.append(model_dir / f"{stem}.blend")
    do_glb = ("--glb" in by_flag) or (style_name is None and "--no-glb" not in by_flag)
    if do_glb:
        expected.append(model_dir / f"{stem}.glb")

    if "--no-render" in by_flag:
        return expected

    try:
        geo = json.loads(geometry.read_text(encoding="utf-8")) if geometry.is_file() else {}
    except (OSError, ValueError):
        geo = {}
    variant = geo.get("variant") if isinstance(geo, dict) and isinstance(geo.get("variant"), dict) else None
    is_variant = variant is not None

    named_cams: set[str] = set()
    if is_variant and isinstance(variant.get("cameras"), dict):
        for cname, cspec in variant["cameras"].items():
            if (
                isinstance(cspec, dict)
                and isinstance(cspec.get("location"), (list, tuple))
                and isinstance(cspec.get("target"), (list, tuple))
                and len(cspec["location"]) >= 2
                and len(cspec["target"]) >= 2
            ):
                named_cams.add(cname)
    named_eye_names = sorted(named_cams | set(_DEFAULT_NAMED_CAMERAS))

    angles_raw = by_flag.get("--angles")
    try:
        angles = int(angles_raw) if angles_raw is not None else 4
    except ValueError:
        angles = 4
    if angles <= 0:
        orbit_names: list[str] = []
    elif angles == 4:
        orbit_names = list(_ORBIT_NAMES_4)
    else:
        orbit_names = [f"angle_{round(i * 360 / angles):03d}" for i in range(angles)]

    styled = style_name is not None
    only_raw = by_flag.get("--only")
    only = {x.strip() for x in only_raw.split(",") if x.strip()} if only_raw else None

    if is_variant:
        shots = ["top_ortho", "birdseye"]
        if styled and named_eye_names:
            shots += [f"eye/{c}" for c in named_eye_names]
        else:
            shots.append("eye_level")
            if only:
                shots += [f"eye/{c}" for c in named_eye_names]
    else:
        shots = ["top_ortho", "living_to_garden", "birdseye_cutaway"]
        if only:
            shots += [f"eye/{c}" for c in named_eye_names]
    if not styled:
        shots += [f"angles/{n}" for n in orbit_names]

    if only:
        picked = [k for k in shots if k in only or k.split("/")[-1] in only]
        shots = picked if picked else sorted(only)

    expected.extend(views / f"{k}.png" for k in shots)
    return expected


def is_current(
    views: Path,
    build_args: list[str],
    key: str,
    *,
    expected_outputs: Sequence[Path] | None = None,
) -> bool:
    stamp = views / STAMP_NAME
    if not stamp.is_file():
        return False
    try:
        if json.loads(stamp.read_text()).get(stamp_key(build_args)) != key:
            return False
    except (OSError, ValueError):
        return False
    if expected_outputs is not None:
        return bool(expected_outputs) and all(p.is_file() for p in expected_outputs)
    return any(p.name != "overview.png" for p in views.glob("*.png")) or any(views.glob("*/*.png"))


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


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def record_glb(glb: Path, key: str) -> None:
    _atomic_write_text(glb_stamp(glb), json.dumps({"key": key}) + "\n")


def record(views: Path, build_args: list[str], key: str) -> None:
    views.mkdir(parents=True, exist_ok=True)
    stamp = views / STAMP_NAME
    lock_path = views / f".{STAMP_NAME}.lock"
    with open(lock_path, "a+", encoding="utf-8") as lock_fh:
        fcntl.flock(lock_fh, fcntl.LOCK_EX)
        try:
            try:
                data = json.loads(stamp.read_text()) if stamp.is_file() else {}
            except (OSError, ValueError):
                data = {}
            if not isinstance(data, dict):
                data = {}
            data[stamp_key(build_args)] = key
            _atomic_write_text(stamp, json.dumps(dict(sorted(data.items())), indent=2) + "\n")
        finally:
            fcntl.flock(lock_fh, fcntl.LOCK_UN)
