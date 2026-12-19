"""Shared render store: one store per machine that every checkout publishes renders to and fetches them from.

Design + usage: docs/tools/render_store.md. In short:

    <store>/objects/<aa>/<sha256>        content-addressed blobs, written once (tmp + rename), read-only
    <store>/entries/<group>/<id>.json    one entry per published render job / keyless picture set (atomic write)
    <store>/local/<checkout>.json        size + mtime -> sha256 cache of a checkout's files (makes a no-op sync fast)
    <store>/store.lock                   flock for gc

    TIROL_RENDER_STORE=path   where the store lives (default <git common dir>/tirol-renders, else ~/.cache/tirol/renders)
    TIROL_RENDER_STORE=off    disable the store (sandbox, tests)

A *group* is ``<plan>/<subdir>`` (``optie_1/views/tirol_main``, ``optie_1/model/model_tirol_main``,
``_trials/<trial>``). Entry ``files`` are relative to the plan's output root (``derived/<plan>/``, or
``derived/_trials/`` for trials). Keyed entries carry the render stamp's arg key + input key
(src/tirol/render_queue.py); keyless entries (Pascal shots, decor trials, legacy files) have neither.

Files are copied into a checkout (APFS clonefile when possible, else a plain copy), never linked: Blender and PIL
overwrite PNGs in place, which would write through a link into the blob.
"""

from __future__ import annotations

import contextlib
import ctypes
import datetime as dt
import fcntl
import functools
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from tirol import render_queue
from tirol.paths import ROOT, outputs, trials_dir

TRIALS = "_trials"
OVERVIEW = "overview.png"
MODEL_SUFFIXES = (".blend", ".glb")
KEEP = 3  # gc: newest entries kept per (group, arg key)
KEEP_DAYS = 14  # gc: entries younger than this are always kept
GRACE_S = 3600  # gc: blobs/tmp files younger than this are never deleted (a publish may be writing its entry)
_OFF = ("off", "0", "false", "no")

Log = Callable[..., None]


def _quiet(*_a, **_k) -> None:
    pass


# ---------------------------------------------------------------------------------------------------------------
# location


def _git_env() -> dict[str, str]:
    """Without GIT_DIR & co: a git hook sets them, and they would override `cwd`."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


@functools.lru_cache(maxsize=16)
def _git_common_dir(root: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=root, env=_git_env(), capture_output=True, text=True, check=True,
        ).stdout.strip()  # fmt: skip
    except (OSError, subprocess.CalledProcessError):
        return None
    return out or None


def store_dir(root: Path = ROOT) -> Path | None:
    """The store folder, or None when the store is disabled (TIROL_RENDER_STORE=off)."""
    env = os.environ.get("TIROL_RENDER_STORE")
    if env:
        return None if env.strip().lower() in _OFF else Path(env).expanduser()
    common = _git_common_dir(str(root))
    return Path(common) / "tirol-renders" if common else Path.home() / ".cache/tirol/renders"


def enabled(root: Path = ROOT) -> bool:
    return store_dir(root) is not None


# ---------------------------------------------------------------------------------------------------------------
# files


def _file_sha(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


@functools.cache
def _clonefile_fn():
    if sys.platform != "darwin":
        return None
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        fn = libc.clonefile
    except (OSError, AttributeError):
        return None
    fn.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32]
    fn.restype = ctypes.c_int
    return fn


def _clone_or_copy(src: Path, dst: Path) -> None:
    """Copy `src` to the new path `dst`: an APFS clone (no extra disk) when possible, else a plain copy."""
    fn = _clonefile_fn()
    if fn is not None and fn(os.fsencode(src), os.fsencode(dst), 0) == 0:
        return
    with contextlib.suppress(FileNotFoundError):
        dst.unlink()  # a failed clone may leave nothing or a partial file
    shutil.copy2(src, dst)


def _atomic_json(path: Path, data: dict) -> None:
    render_queue._atomic_write_text(path, json.dumps(data, indent=1, sort_keys=True) + "\n")


class _Hashes:
    """sha256 of local files, cached by (size, mtime_ns) in the store so a no-op sync reads no file contents."""

    def __init__(self, store: Path | None, derived: Path):
        self.path = (
            store / "local" / f"{hashlib.sha1(str(derived.resolve()).encode()).hexdigest()[:16]}.json"
            if store
            else None
        )
        self.data: dict[str, list] = {}
        if self.path and self.path.is_file():
            with contextlib.suppress(OSError, ValueError):
                self.data = json.loads(self.path.read_text()).get("files", {})
        self.dirty = False

    def sha(self, f: Path) -> str:
        st = f.stat()
        rec = self.data.get(str(f))
        if rec and rec[0] == st.st_size and rec[1] == st.st_mtime_ns:
            return rec[2]
        h = _file_sha(f)
        self.note(f, h, st)
        return h

    def note(self, f: Path, sha: str, st: os.stat_result | None = None) -> None:
        st = st or f.stat()
        self.data[str(f)] = [st.st_size, st.st_mtime_ns, sha]
        self.dirty = True

    def save(self) -> None:
        if not self.path or not self.dirty:
            return
        data = {k: v for k, v in self.data.items() if os.path.exists(k)}
        with contextlib.suppress(OSError):
            _atomic_json(self.path, {"files": data})
        self.dirty = False


# ---------------------------------------------------------------------------------------------------------------
# entries


@dataclass
class Entry:
    data: dict
    path: Path | None = None

    def __getattr__(self, name: str):
        if name in ("data", "path"):
            raise AttributeError(name)
        return self.data.get(name)

    @property
    def created_ts(self) -> float:
        ts = self.data.get("created_ts")
        if isinstance(ts, (int, float)):
            return float(ts)
        try:
            return dt.datetime.fromisoformat(self.data["created"]).timestamp()
        except (KeyError, ValueError, TypeError):
            return 0.0

    @property
    def files(self) -> dict[str, str]:
        return self.data.get("files") or {}

    @property
    def expected(self) -> list[str]:
        return self.data.get("expected") or [r for r in self.files if Path(r).name != OVERVIEW]

    @property
    def id(self) -> str:
        return self.path.stem if self.path else ""

    def origin(self) -> str:
        src = self.data.get("source") or {}
        bits = src.get("checkout") or "?"
        if src.get("branch") or src.get("commit"):
            bits += f" ({src.get('branch') or '?'}@{src.get('commit') or '?'})"
        return f"{bits}, {self.data.get('created', '?')}"


class Store:
    def __init__(self, path: Path):
        self.path = path
        self.objects = path / "objects"
        self.entries_dir = path / "entries"
        self._entries: list[Entry] | None = None

    def blob(self, sha: str) -> Path:
        return self.objects / sha[:2] / sha

    def has(self, sha: str) -> bool:
        return self.blob(sha).is_file()

    def put(self, f: Path, known_sha: str | None = None) -> str:
        """Store the content of `f`; returns its sha256 (of what was really stored)."""
        if known_sha and self.has(known_sha):
            return known_sha
        self.objects.mkdir(parents=True, exist_ok=True)
        tmp = self.objects / f".tmp-{uuid.uuid4().hex}"
        try:
            _clone_or_copy(f, tmp)
            sha = _file_sha(tmp)
            dst = self.blob(sha)
            if dst.is_file():
                tmp.unlink()
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                os.chmod(tmp, 0o444)
                os.utime(tmp)  # gc grace counts from the moment the blob entered the store
                os.replace(tmp, dst)
        finally:
            with contextlib.suppress(FileNotFoundError):
                tmp.unlink()
        return sha

    def write_entry(self, data: dict) -> Entry:
        stamp = dt.datetime.fromtimestamp(data["created_ts"]).strftime("%Y%m%dT%H%M%S")
        path = self.entries_dir / data["group"] / f"{stamp}-{uuid.uuid4().hex[:8]}.json"
        _atomic_json(path, data)
        e = Entry(data, path)
        if self._entries is not None:
            self._entries.append(e)
        return e

    def entries(self) -> list[Entry]:
        if self._entries is None:
            out = []
            if self.entries_dir.is_dir():
                for p in self.entries_dir.rglob("*.json"):
                    try:
                        data = json.loads(p.read_text())
                    except (OSError, ValueError):
                        continue
                    if isinstance(data, dict) and isinstance(data.get("files"), dict) and data.get("group"):
                        out.append(Entry(data, p))
            self._entries = out
        return self._entries

    def complete(self, e: Entry) -> bool:
        return all(self.has(s) for s in e.files.values())


def open_store(root: Path = ROOT) -> Store | None:
    d = store_dir(root)
    return Store(d) if d else None


@functools.lru_cache(maxsize=16)
def _source(root: str) -> dict:
    def git(*args: str) -> str:
        try:
            p = subprocess.run(["git", *args], cwd=root, env=_git_env(), capture_output=True, text=True, check=False)
        except OSError:
            return ""
        return p.stdout.strip() if p.returncode == 0 else ""

    return {
        "checkout": Path(root).name,
        "branch": git("rev-parse", "--abbrev-ref", "HEAD") or None,
        "commit": git("rev-parse", "--short", "HEAD") or None,
    }


def _now() -> float:
    return time.time()


def _iso(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


# ---------------------------------------------------------------------------------------------------------------
# what is in scope locally


def plan_root(plan: str, derived: Path) -> Path:
    return trials_dir(derived=derived) if plan == TRIALS else outputs(plan, derived=derived).root


def _in_scope_name(name: str) -> bool:
    return not (name.startswith(".") or name == render_queue.STAMP_NAME or name.endswith((".tmp", ".lock")))


def local_files(plan: str, proot: Path) -> dict[str, Path]:
    """The plan's files that belong in the store: views/** (minus mood/ and stamps), model/*.blend|.glb; for
    _trials the trial PNGs."""
    out: dict[str, Path] = {}
    if plan == TRIALS:
        if proot.is_dir():
            for t in sorted(proot.iterdir()):
                if t.is_dir() and not t.name.startswith((".", "_")):
                    for f in t.glob("*.png"):
                        if f.is_file():
                            out[f"{t.name}/{f.name}"] = f
        return out
    views = proot / "views"
    for dirpath, dirnames, filenames in os.walk(views):
        dirnames[:] = [d for d in dirnames if d != "mood" and not d.startswith(".")]
        rel_dir = Path(dirpath).relative_to(proot).as_posix()
        for n in filenames:
            if _in_scope_name(n):
                out[f"{rel_dir}/{n}"] = Path(dirpath) / n
    model = proot / "model"
    if model.is_dir():
        for f in model.iterdir():
            if f.suffix in MODEL_SUFFIXES and f.is_file():
                out[f"model/{f.name}"] = f
    return out


def valid_rel(plan: str, rel: str, proot: Path) -> bool:
    """May an entry's file be written here? (no escaping paths, only store-scope paths, trials only when local)"""
    parts = rel.split("/")
    if not rel or rel.startswith("/") or any(p in ("", ".", "..") for p in parts):
        return False
    if plan == TRIALS:
        return len(parts) == 2 and parts[1].endswith(".png") and (proot / parts[0]).is_dir()
    if parts[0] == "views":
        return len(parts) >= 3 and "mood" not in parts[2:-1] and _in_scope_name(parts[-1])
    return len(parts) == 2 and parts[0] == "model" and Path(parts[1]).suffix in MODEL_SUFFIXES


def group_of(plan: str, rel: str) -> str:
    parts = rel.split("/")
    if plan == TRIALS:
        return f"{TRIALS}/{parts[0]}"
    if parts[0] == "views" and len(parts) >= 3:
        return f"{plan}/views/{parts[1]}"
    return f"{plan}/{parts[0]}"


def local_plans(derived: Path) -> list[str]:
    """Plans that exist in this checkout (a geometry.json), plus _trials when it exists."""
    if not derived.is_dir():
        return []
    plans = sorted(
        p.name
        for p in derived.iterdir()
        if p.is_dir() and not p.name.startswith("_") and (p / "geometry.json").is_file()
    )
    if trials_dir(derived=derived).is_dir():
        plans.append(TRIALS)
    return plans


def _tracked(root: Path, derived: Path) -> set[Path]:
    """Files under derived/ that git tracks: sync never writes over them (transition safety)."""
    try:
        p = subprocess.run(
            ["git", "ls-files", "-z", "--", str(derived)],
            cwd=root, env=_git_env(), capture_output=True, check=False,
        )  # fmt: skip
    except OSError:
        return set()
    if p.returncode != 0:
        return set()
    return {(root / s).resolve() for s in p.stdout.decode().split("\0") if s}


# ---------------------------------------------------------------------------------------------------------------
# publish


def _rel(path: Path, proot: Path) -> str:
    try:
        return path.relative_to(proot).as_posix()
    except ValueError:
        return path.resolve().relative_to(proot.resolve()).as_posix()


def _publish(
    store: Store,
    hashes: _Hashes | None,
    *,
    plan: str,
    proot: Path,
    group: str,
    files: Iterable[Path],
    root: Path,
    arg_key: str | None = None,
    input_key: str | None = None,
    kind: str = "keyless",
    expected: Sequence[Path] | None = None,
    glb: Path | None = None,
    glb_key: str | None = None,
    glb_arg_key: str | None = None,
    created: float | None = None,
) -> Entry | None:
    shas: dict[str, str] = {}
    for f in files:
        if not f.is_file():
            continue
        known = hashes.sha(f) if hashes else None
        sha = store.put(f, known)
        if hashes and sha != known:
            hashes.note(f, sha)
        shas[_rel(f, proot)] = sha
    if not shas:
        return None
    ts = created if created is not None else _now()
    data = {
        "group": group,
        "plan": plan,
        "subdir": group.split("/", 1)[1] if "/" in group else "",
        "kind": kind,
        "arg_key": arg_key,
        "input_key": input_key,
        "created": _iso(ts),
        "created_ts": ts,
        "source": _source(str(root)),
        "files": dict(sorted(shas.items())),
    }
    if expected is not None:
        data["expected"] = sorted(_rel(p, proot) for p in expected)
    if glb is not None and glb_key:
        data.update(glb=_rel(glb, proot), glb_key=glb_key, glb_arg_key=glb_arg_key)
    return store.write_entry(data)


def publish_job(
    plan: str,
    proot: Path,
    subdir: str,
    build_args: list[str],
    input_key: str,
    expected: Sequence[Path],
    *,
    extra: Sequence[Path] = (),
    glb: Path | None = None,
    glb_key: str | None = None,
    style: str | None = None,
    root: Path = ROOT,
    log: Log = print,
) -> Entry | None:
    """Publish one finished render job (its expected outputs + `extra`, e.g. overview.png) as a keyed entry."""
    try:
        store = open_store(root)
        if store is None:
            return None
        hashes = _Hashes(store.path, proot.parent)
        e = _publish(
            store, hashes, plan=plan, proot=proot, group=f"{plan}/{subdir}", files=[*expected, *extra], root=root,
            arg_key=render_queue.stamp_key(build_args), input_key=input_key, kind="render", expected=expected,
            glb=glb if glb is not None and glb in expected else None, glb_key=glb_key,
            glb_arg_key=render_queue.stamp_key(render_queue.glb_args(style)),
        )  # fmt: skip
        hashes.save()
        if e:
            log(f"[store] {plan} [{subdir}]: published {len(e.files)} file(s)", flush=True)
        return e
    except Exception as exc:  # noqa: BLE001 - the store must never fail a render
        log(f"[store] {plan} [{subdir}]: publish failed ({type(exc).__name__}: {exc})", flush=True)
        return None


def publish_glb(
    plan: str,
    proot: Path,
    glb: Path,
    glb_key: str,
    files: Sequence[Path],
    *,
    style: str | None = None,
    root: Path = ROOT,
    log: Log = print,
) -> Entry | None:
    """Publish a model export without renders (`--glb --no-render`), keyed by the GLB stamp."""
    try:
        store = open_store(root)
        if store is None:
            return None
        hashes = _Hashes(store.path, proot.parent)
        arg = render_queue.stamp_key(render_queue.glb_args(style))
        e = _publish(
            store, hashes, plan=plan, proot=proot, group=f"{plan}/model/{glb.stem}", files=files, root=root,
            arg_key=arg, input_key=glb_key, kind="glb", expected=[f for f in files if f.is_file()],
            glb=glb, glb_key=glb_key, glb_arg_key=arg,
        )  # fmt: skip
        hashes.save()
        if e:
            log(f"[store] {plan} [model]: published {len(e.files)} file(s)", flush=True)
        return e
    except Exception as exc:  # noqa: BLE001
        log(f"[store] {plan} [model]: publish failed ({type(exc).__name__}: {exc})", flush=True)
        return None


def publish_keyless(
    plan: str, proot: Path, files: Iterable[Path], *, root: Path = ROOT, log: Log = print
) -> list[Entry]:
    """Publish pictures without a render stamp (Pascal shots, decor trials): one keyless entry per group."""
    out: list[Entry] = []
    try:
        store = open_store(root)
        if store is None:
            return out
        hashes = _Hashes(store.path, proot.parent)
        by_group: dict[str, list[Path]] = defaultdict(list)
        for f in files:
            if f.is_file():
                by_group[group_of(plan, _rel(f, proot))].append(f)
        for group, fs in sorted(by_group.items()):
            if e := _publish(store, hashes, plan=plan, proot=proot, group=group, files=fs, root=root):
                out.append(e)
                log(f"[store] {group}: published {len(e.files)} file(s)", flush=True)
        hashes.save()
    except Exception as exc:  # noqa: BLE001 - the store must never fail the writer
        log(f"[store] {plan}: publish failed ({type(exc).__name__}: {exc})", flush=True)
    return out


# ---------------------------------------------------------------------------------------------------------------
# install (copy blobs into a checkout)


def _install_file(store: Store, sha: str, dst: Path, created: float) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.parent / f".{dst.name}.{uuid.uuid4().hex[:8]}.store.tmp"
    try:
        _clone_or_copy(store.blob(sha), tmp)
        os.chmod(tmp, 0o644)
        os.utime(tmp, (created, created))  # mtime = when it was rendered (the dashboard compares mtimes)
        os.replace(tmp, dst)
    finally:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()


def _install(
    store: Store,
    hashes: _Hashes,
    plan: str,
    proot: Path,
    want: dict[str, tuple[str, float]],
    root: Path,
    *,
    tracked: set[Path] = frozenset(),  # type: ignore[assignment]
    dry_run: bool = False,
) -> tuple[list[str], list[str]]:
    """Copy `want` {rel: (sha, created)} into the plan root. A local file whose content is not in the store is
    published (keyless) first, never lost. Returns (written, skipped_tracked)."""
    todo: list[tuple[str, Path, str, float]] = []
    unpublished: list[Path] = []
    skipped: list[str] = []
    for rel, (sha, created) in sorted(want.items()):
        dst = proot / rel
        if dst.is_file():
            local = hashes.sha(dst)
            if local == sha:
                continue
            if tracked and dst.resolve() in tracked:
                skipped.append(rel)
                continue
            if not store.has(local):
                unpublished.append(dst)
        todo.append((rel, dst, sha, created))
    if dry_run:
        return [t[0] for t in todo], skipped
    if unpublished:
        by_group: dict[str, list[Path]] = defaultdict(list)
        for f in unpublished:
            by_group[group_of(plan, _rel(f, proot))].append(f)
        for group, fs in by_group.items():
            _publish(store, hashes, plan=plan, proot=proot, group=group, files=fs, root=root,
                     created=max(f.stat().st_mtime for f in fs))  # fmt: skip
    for _, dst, sha, created in todo:
        _install_file(store, sha, dst, created)
        hashes.note(dst, sha)
    return [t[0] for t in todo], skipped


def _write_render_stamp(proot: Path, e: Entry) -> None:
    render_queue.record(proot / e.subdir, e.arg_key.split(" "), e.input_key)


def _glb_stamp_value(glb: Path) -> str | None:
    try:
        return json.loads(render_queue.glb_stamp(glb).read_text()).get("key")
    except (OSError, ValueError, AttributeError):
        return None


def fetch_job(
    plan: str,
    proot: Path,
    subdir: str,
    build_args: list[str],
    input_key: str,
    expected: Sequence[Path],
    *,
    root: Path = ROOT,
    log: Log = print,
) -> Entry | None:
    """Copy in the newest store entry for exactly this job (arg key + input key) that has every expected output;
    write its render stamp (+ GLB stamp). Returns the entry, or None when the store has no such render."""
    try:
        store = open_store(root)
        if store is None or not expected:
            return None
        group, arg = f"{plan}/{subdir}", render_queue.stamp_key(build_args)
        need = {_rel(p, proot) for p in expected}
        cands = [
            e for e in store.entries()
            if e.group == group and e.arg_key == arg and e.input_key == input_key and need <= e.files.keys()
            and store.complete(e)
        ]  # fmt: skip
        if not cands:
            return None
        e = max(cands, key=lambda x: x.created_ts)
        hashes = _Hashes(store.path, proot.parent)
        want = {r: (s, e.created_ts) for r, s in e.files.items() if valid_rel(plan, r, proot)}
        written, _ = _install(store, hashes, plan, proot, want, root)
        _write_render_stamp(proot, e)
        if e.glb and e.glb_key and (proot / e.glb).is_file():
            render_queue.record_glb(proot / e.glb, e.glb_key)
        hashes.save()
        log(
            f"[store] {plan} [{subdir}]: fetched from {e.origin()} ({len(written)} file(s) copied); skipping Blender",
            flush=True,
        )
        return e
    except Exception as exc:  # noqa: BLE001 - fall back to rendering
        log(f"[store] {plan} [{subdir}]: fetch failed ({type(exc).__name__}: {exc}); rendering", flush=True)
        return None


# ---------------------------------------------------------------------------------------------------------------
# sync


@dataclass
class GroupState:
    group: str
    files: int = 0
    unpublished: int = 0
    to_fetch: int = 0
    keys_current: int = 0
    keys_total: int = 0
    newest: str = ""

    @property
    def state(self) -> str:
        if self.unpublished:
            return "unpublished"
        if not self.files and self.to_fetch:
            return "missing"
        if self.to_fetch:
            return "fetchable"
        if self.keys_total and self.keys_current < self.keys_total:
            return "behind"
        return "current"


@dataclass
class SyncResult:
    store: Path | None = None
    published: int = 0  # entries
    published_files: int = 0
    fetched: list[str] = field(default_factory=list)  # plan-relative paths written
    stamps: int = 0
    skipped_tracked: int = 0
    groups: dict[str, GroupState] = field(default_factory=dict)
    seconds: float = 0.0
    error: str = ""

    def summary(self) -> str:
        if self.store is None:
            return "[store] disabled (TIROL_RENDER_STORE=off)"
        bits = [f"fetched {len(self.fetched)} file(s)", f"published {self.published_files} file(s)"]
        if self.stamps:
            bits.append(f"{self.stamps} stamp(s) written")
        if self.skipped_tracked:
            bits.append(f"{self.skipped_tracked} git-tracked file(s) left alone")
        return f"[store] {', '.join(bits)} in {self.seconds:.2f}s ({self.store})"

    @property
    def changed(self) -> bool:
        return bool(self.fetched or self.published or self.stamps)


class _Keys:
    """This checkout's render input key per (plan, arg key), computed only when a choice depends on it."""

    def __init__(self, derived: Path, root: Path, blender: str | None):
        self.derived, self.root, self.blender = derived, root, blender
        self._memo: dict[tuple[str, str], str | None] = {}

    def get(self, plan: str, arg_key: str) -> str | None:
        if self.blender is None or plan == TRIALS:
            return None
        k = (plan, arg_key)
        if k not in self._memo:
            geo = outputs(plan, derived=self.derived).geometry
            try:
                self._memo[k] = (
                    render_queue.input_key(geo, arg_key.split(" "), self.blender, root=self.root)
                    if geo.is_file()
                    else None
                )
            except (OSError, ValueError):
                self._memo[k] = None
        return self._memo[k]

    def matches(self, plan: str, e: Entry) -> bool:
        return bool(e.arg_key and e.input_key and self.get(plan, e.arg_key) == e.input_key)


_UNSET = object()


def _choose(plan: str, proot: Path, entries: list[Entry], keys: _Keys) -> tuple[dict[str, Entry], list[Entry]]:
    """{rel: entry that provides it} and the chosen keyed entries, for one plan."""
    keyed: dict[tuple[str, str], list[Entry]] = defaultdict(list)
    keyless: list[Entry] = []
    for e in entries:
        (keyed[(e.group, e.arg_key)] if e.arg_key and e.input_key else keyless).append(e)
    chosen: list[Entry] = []
    for (_g, arg), es in keyed.items():
        es.sort(key=lambda x: x.created_ts, reverse=True)
        pick = es[0]
        if len({e.input_key for e in es}) > 1 and (mine := keys.get(plan, arg)):
            pick = next((e for e in es if e.input_key == mine), pick)
        chosen.append(pick)
    cands: dict[str, list[Entry]] = defaultdict(list)
    for e in [*chosen, *keyless]:
        for rel in e.files:
            if valid_rel(plan, rel, proot):
                cands[rel].append(e)
    best: dict[str, Entry] = {}
    for rel, es in cands.items():
        if len({e.files[rel] for e in es}) == 1:
            best[rel] = max(es, key=lambda x: x.created_ts)
        else:
            best[rel] = max(es, key=lambda x: (keys.matches(plan, x), x.created_ts))
    return best, chosen


def _plan_entries(store: Store, plan: str) -> list[Entry]:
    return [e for e in store.entries() if (e.plan or e.group.split("/", 1)[0]) == plan and store.complete(e)]


def _publish_unpublished(
    store: Store,
    hashes: _Hashes,
    plan: str,
    proot: Path,
    local: dict[str, Path],
    keys: _Keys,
    root: Path,
    *,
    attribute_all: bool = False,
) -> list[Entry]:
    """Publish local files whose content is not in the store: keyed when a current stamp attributes them, else as
    keyless legacy entries. With `attribute_all`, also publish keyed entries for every current stamp the store lacks."""
    unpub = {rel for rel, f in local.items() if not store.has(hashes.sha(f))}
    if not unpub and not attribute_all:
        return []
    out: list[Entry] = []
    covered: set[str] = set()
    if plan != TRIALS:
        o = outputs(plan, derived=proot.parent)
        views_dirs = sorted({"/".join(r.split("/")[:2]) for r in local if r.startswith("views/")})
        for vd in views_dirs:
            stamp = proot / vd / render_queue.STAMP_NAME
            try:
                data = json.loads(stamp.read_text()) if stamp.is_file() else {}
            except (OSError, ValueError):
                data = {}
            for arg, value in sorted(data.items()) if isinstance(data, dict) else []:
                args = arg.split(" ")
                canon = render_queue.stamp_key(args)
                exp = render_queue.expected_outputs(o.geometry, proot / vd, args, proot)
                rels = {_rel(p, proot) for p in exp}
                if not exp or not all(p.is_file() for p in exp):
                    continue
                if not (rels & unpub) and not attribute_all:
                    continue
                if value != keys.get(plan, canon):
                    continue  # stale stamp: cannot tell what the files were rendered with
                if not (rels & unpub) and any(
                    e.group == f"{plan}/{vd}" and e.arg_key == canon and e.input_key == value for e in store.entries()
                ):
                    continue
                overview = proot / vd / OVERVIEW
                glb = next((p for p in exp if p.suffix == ".glb"), None)
                style = next((args[i + 1] for i, a in enumerate(args[:-1]) if a == "--style"), None)
                style = Path(style).stem if style else None
                e = _publish(
                    store, hashes, plan=plan, proot=proot, group=f"{plan}/{vd}",
                    files=[*exp, *([overview] if overview.is_file() else [])], root=root, arg_key=canon,
                    input_key=value, kind="render", expected=exp, glb=glb,
                    glb_key=_glb_stamp_value(glb) if glb else None,
                    glb_arg_key=render_queue.stamp_key(render_queue.glb_args(style)),
                    created=max(p.stat().st_mtime for p in exp),
                )  # fmt: skip
                if e:
                    out.append(e)
                    covered |= set(e.files)
    rest = sorted(unpub - covered)
    by_group: dict[str, list[Path]] = defaultdict(list)
    for rel in rest:
        if not store.has(hashes.sha(local[rel])):
            by_group[group_of(plan, rel)].append(local[rel])
    for group, fs in sorted(by_group.items()):
        e = _publish(store, hashes, plan=plan, proot=proot, group=group, files=fs, root=root,
                     created=max(f.stat().st_mtime for f in fs))  # fmt: skip
        if e:
            out.append(e)
    return out


def _resolve_blender(blender) -> str | None:
    if blender is not _UNSET:
        return blender
    from tirol.blender_bin import locate

    return locate()


def sync(
    plans: Sequence[str] | None = None,
    *,
    root: Path = ROOT,
    derived: Path | None = None,
    dry_run: bool = False,
    publish_only: bool = False,
    attribute_all: bool = False,
    quiet: bool = False,
    blender=_UNSET,
    log: Log = print,
) -> SyncResult:
    """Publish unpublished local renders, then copy in the best version of every render (docs/tools/render_store.md).

    `plans`: plan names (`current`, `optie_1`, `_trials`); default every plan of this checkout."""
    t0 = time.monotonic()
    derived = derived if derived is not None else root / "derived"
    res = SyncResult(store=store_dir(root))
    say = _quiet if quiet else log
    if res.store is None:
        return res
    store = Store(res.store)
    hashes = _Hashes(store.path, derived)
    keys = _Keys(derived, root, _resolve_blender(blender))
    tracked = _tracked(root, derived)
    have = local_plans(derived)
    todo = [p for p in (plans if plans is not None else have) if p in have]
    for plan in todo:
        proot = plan_root(plan, derived)
        local = local_files(plan, proot)
        for rel in local:
            g = res.groups.setdefault(group_of(plan, rel), GroupState(group_of(plan, rel)))
            g.files += 1
        if dry_run:
            for rel, f in local.items():
                if not store.has(hashes.sha(f)):
                    res.groups[group_of(plan, rel)].unpublished += 1
        else:
            for e in _publish_unpublished(store, hashes, plan, proot, local, keys, root, attribute_all=attribute_all):
                res.published += 1
                res.published_files += len(e.files)
                say(f"[store] published {e.group}: {len(e.files)} file(s)" + (f" [{e.arg_key}]" if e.arg_key else ""))
        if publish_only:
            continue
        best, chosen = _choose(plan, proot, _plan_entries(store, plan), keys)
        want = {rel: (e.files[rel], e.created_ts) for rel, e in best.items()}
        written, skipped = _install(store, hashes, plan, proot, want, root, tracked=tracked, dry_run=dry_run)
        res.fetched += [f"{plan}/{r}" for r in written]
        res.skipped_tracked += len(skipped)
        for rel in written:
            g = res.groups.setdefault(group_of(plan, rel), GroupState(group_of(plan, rel)))
            g.to_fetch += 1
            if not dry_run:
                say(f"[store] {plan}/{rel} <- {best[rel].origin()}")
        # stamps: a chosen keyed entry whose expected files are all its own content locally
        skipped_set = set(skipped)
        for e in chosen:
            g = res.groups.setdefault(e.group, GroupState(e.group))
            g.newest = max(g.newest, e.data.get("created", ""))
            if e.kind == "render" and dry_run:  # status only: computing every key costs time
                g.keys_total += 1
                if keys.matches(plan, e) or keys.blender is None:
                    g.keys_current += 1
            own = all(
                rel in best and best[rel].files[rel] == e.files.get(rel) and rel not in skipped_set
                for rel in e.expected
            )
            if not own or dry_run:
                continue
            if e.kind == "render" and _maybe_stamp(proot, e, keys, plan):
                res.stamps += 1
            if e.glb and e.glb_key and (proot / e.glb).is_file():
                now = _glb_stamp_value(proot / e.glb)
                if now != e.glb_key and _may_overwrite(now, keys, plan, e.glb_arg_key):
                    render_queue.record_glb(proot / e.glb, e.glb_key)
                    res.stamps += 1
    hashes.save()
    res.seconds = time.monotonic() - t0
    if not quiet or res.changed:
        log(res.summary() if not dry_run else res.summary().replace("[store]", "[store] dry run:"))
    return res


def _may_overwrite(now: str | None, keys: _Keys, plan: str, arg_key: str | None) -> bool:
    """Never replace a stamp value that is current for this checkout; without Blender only fill an empty one."""
    if now is None:
        return True
    if keys.blender is None or not arg_key:
        return False
    return keys.get(plan, arg_key) != now


def _maybe_stamp(proot: Path, e: Entry, keys: _Keys, plan: str) -> bool:
    stamp = proot / e.subdir / render_queue.STAMP_NAME
    try:
        data = json.loads(stamp.read_text()) if stamp.is_file() else {}
    except (OSError, ValueError):
        data = {}
    now = data.get(e.arg_key) if isinstance(data, dict) else None
    if now == e.input_key or not _may_overwrite(now, keys, plan, e.arg_key):
        return False
    _write_render_stamp(proot, e)
    return True


def sync_quietly(plans: Sequence[str] | None = None, *, root: Path = ROOT) -> SyncResult | None:
    """For readers: sync what they read, print one line only when something changed, never raise."""
    try:
        return sync(plans, root=root, quiet=True)
    except Exception as exc:  # noqa: BLE001 - a reader must work without the store
        print(f"[store] warning: sync failed ({type(exc).__name__}: {exc})", file=sys.stderr)
        return None


def status(plans: Sequence[str] | None = None, *, root: Path = ROOT, derived: Path | None = None) -> SyncResult:
    return sync(plans, root=root, derived=derived, dry_run=True, quiet=True)


# ---------------------------------------------------------------------------------------------------------------
# gc


def gc(
    keep: int = KEEP, days: float = KEEP_DAYS, *, dry_run: bool = False, root: Path = ROOT, log: Log = print
) -> dict:
    """Keep the newest `keep` entries per (group, arg key), every entry younger than `days`, and every keyless entry
    that is still the newest source of one of its files; delete the rest and every unreferenced blob."""
    store = open_store(root)
    if store is None or not store.path.is_dir():
        return {"entries_removed": 0, "blobs_removed": 0, "bytes_freed": 0}
    store.path.mkdir(parents=True, exist_ok=True)
    with open(store.path / "store.lock", "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            now = _now()
            groups: dict[tuple[str, str | None], list[Entry]] = defaultdict(list)
            for e in store.entries():
                groups[(e.group, e.arg_key if e.input_key else None)].append(e)
            kept: set[int] = set()
            for (_g, arg), es in groups.items():
                es.sort(key=lambda x: x.created_ts, reverse=True)
                seen: set[str] = set()
                for i, e in enumerate(es):
                    if i < keep or now - e.created_ts < days * 86400:
                        kept.add(id(e))
                    if arg is None and any(r not in seen for r in e.files):
                        kept.add(id(e))
                    seen |= set(e.files)
            drop = [e for e in store.entries() if id(e) not in kept]
            refs = {s for e in store.entries() if id(e) in kept for s in e.files.values()}
            blobs_removed = freed = 0
            if not dry_run:
                for e in drop:
                    with contextlib.suppress(OSError):
                        e.path.unlink()
            if store.objects.is_dir():
                for sub in store.objects.iterdir():
                    if not sub.is_dir():
                        continue
                    for b in sub.iterdir():
                        st = b.stat()
                        if b.name in refs or now - st.st_mtime < GRACE_S:
                            continue
                        blobs_removed += 1
                        freed += st.st_size
                        if not dry_run:
                            with contextlib.suppress(OSError):
                                b.unlink()
                for t in store.objects.glob(".tmp-*"):
                    with contextlib.suppress(OSError):
                        if now - t.stat().st_mtime >= GRACE_S and not dry_run:
                            t.unlink()
            if not dry_run and store.entries_dir.is_dir():
                for d in sorted((p for p in store.entries_dir.rglob("*") if p.is_dir()), reverse=True):
                    with contextlib.suppress(OSError):
                        d.rmdir()  # only empty ones
            store._entries = None
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
    out = {
        "entries_removed": len(drop),
        "entries_kept": len(kept),
        "blobs_removed": blobs_removed,
        "bytes_freed": freed,
    }
    log(
        ("[store] gc dry run: would remove " if dry_run else "[store] gc: removed ")
        + f"{len(drop)} entr{'y' if len(drop) == 1 else 'ies'} and {blobs_removed} blob(s) "
        f"({freed / 1e6:.1f} MB); kept {len(kept)} entries"
    )
    return out
