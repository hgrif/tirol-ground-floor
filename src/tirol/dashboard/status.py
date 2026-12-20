"""Collect the freshness of everything generated from the plans. Read-only: nothing is rendered, built or published.

States (worst first):
    missing   expected, but the file is not there
    broken    a design check or a derived file fails `tirol check-derived`
    behind    made from an older plan: the picture shows a different design than the current geometry.json
    old_look  the plan is the same, but the Blender scripts, furniture, textures or style changed since
    unknown   no record of what it was made from
    ok        made from exactly the current inputs

How a Blender picture is judged: its views folder has a `render_inputs.json` stamp per argument set (render_queue.py). A
picture is `ok` when a stamp that covers its camera equals the key of the inputs on disk now. Otherwise the geometry.json
in the commit that last wrote the picture is compared with today's, only for what that picture can show (`visible`):
equal = `old_look`, different = `behind`.
Moods and 2D sheets have no stamp; for those only the commit comparison is used. Renders are not in git (they are
shared between checkouts by the render store, docs/tools/render_store.md, which `collect` syncs first): without a
commit, a picture's mtime (= when it was rendered) is compared with its geometry.json.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

from tirol import blender_bin, render_queue, render_store
from tirol.paths import BASE_NAME, PASCAL_SHOTS, PlanOutputs, outputs
from tirol.plan import ROOT

STYLE = "tirol_main"  # the style that is kept up to date (owner 2026-12-08); other styles are only listed
PUBLISHED = "docs/tools/published.json"
SEVERITY = ["missing", "broken", "behind", "old_look", "unknown", "ok"]
PLAN_VIEWS = {True: ("top_ortho", "birdseye_cutaway"), False: ("top_ortho", "birdseye")}  # key: base plan?


@dataclass(frozen=True)
class Page:
    key: str
    title: str
    url: str
    sources: tuple[str, ...]  # git pathspecs the page is built from
    build: str


PAGES = [
    Page(
        "mood_gallery",
        "Mood gallery",
        "https://claude.ai/artifact/RjEKHmASipfqpXwXXAkSq5",
        (
            f":(glob)derived/optie_*/views/{STYLE}/mood/*_mood.*",
            f":(glob)derived/optie_*/views/{STYLE}/eye/*.png",
            "scripts/build_mood_gallery.py",
        ),
        "uv run python scripts/build_mood_gallery.py",
    ),
    Page(
        "sketch_pad",
        "Sketch pad",
        "https://claude.ai/artifact/CX8WzH5YSCQitKxPb59uz1",
        (
            ":(glob)derived/current/geometry.json",
            ":(glob)derived/optie_*/geometry.json",
            "src/tirol/sketch_pad",
            "scripts/build_sketch_pad.py",
        ),
        "uv run python scripts/build_sketch_pad.py",
    ),
    Page(
        "furniture_catalog",
        "Furniture catalog",
        "https://claude.ai/artifact/JNzARPEyvbNzRo8bNJX1YH",
        (
            "derived/_compare/furniture_catalog/index.html",
            *(f":(glob)model/{d}/**/*.json" for d in ("products", "trials", "lighting", "parts", "variants")),
            "assets/furniture",
        ),
        "uv run python scripts/build_furniture_catalog.py --no-render",
    ),
]


@dataclass
class Cell:
    """One thing that can be up to date: a group of pictures, a model, a report, a published page."""

    key: str
    label: str
    state: str
    note: str = ""
    total: int = 0
    items: list[dict] = field(default_factory=list)  # {name, state, file, made}
    command: str = ""  # what brings it up to date
    ask: str = ""  # needs the owner's OK first (render / paid / publish)


def worst(states: list[str]) -> str:
    return min(states, key=SEVERITY.index) if states else "missing"


def git_env() -> dict[str, str]:
    """The environment without GIT_DIR, GIT_INDEX_FILE, …: a git hook sets those, and they override `cwd`, so a command
    meant for `root` would act on the repository being committed."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def _git(root: Path, *args: str, stdin: str | None = None) -> str:
    p = subprocess.run(
        ["git", *args], cwd=root, env=git_env(), capture_output=True, text=True, input=stdin, check=False
    )
    return p.stdout if p.returncode == 0 else ""


def visible(geometry: str, view: str) -> str | None:
    """The part of a geometry.json that `view` can show, normalised for comparison. `view` is a camera name, or
    'plan' (2D sheet: no lamps) / 'top' (plan view and bird's-eye): moving another camera changes none of them."""
    try:
        geo = json.loads(geometry)
    except ValueError:
        return None
    variant = geo.get("variant")
    if isinstance(variant, dict):
        cams = variant.get("cameras") or {}
        geo["variant"] = {"camera": cams.get(view)}  # title, description and the other cameras are not in the picture
    if view == "plan":
        geo.pop("lighting", None)
    return json.dumps(geo, sort_keys=True)


SECTIONS = {"walls": "wall", "rooms": "room", "openings": "opening", "items": "furniture item", "lighting": "lamp",
            "fixtures": "fixture", "removed_walls": "removed wall"}  # fmt: skip


def changes(old: str, new: str) -> str:
    """What differs between two `visible` geometries in a few words: '2 walls (height); 3 lamps added'."""
    a, b = json.loads(old), json.loads(new)
    out = []
    for key in sorted(a.keys() | b.keys(), key=lambda k: (list(SECTIONS).index(k) if k in SECTIONS else 99, k)):
        x, y = a.get(key), b.get(key)
        if x == y:
            continue
        rows = [*(x or []), *(y or [])] if isinstance(x or [], list) and isinstance(y or [], list) else [None]
        if key not in SECTIONS or not all(isinstance(r, dict) and "id" in r for r in rows):
            out.append("camera moved" if key == "variant" else key.replace("_", " "))
            continue
        before, after = {r["id"]: r for r in x or []}, {r["id"]: r for r in y or []}
        both = [i for i in before if i in after and before[i] != after[i]]
        fields = sorted(
            {f for i in both for f in before[i].keys() | after[i].keys() if before[i].get(f) != after[i].get(f)}
        )
        more = ", …" if len(fields) > 3 else ""
        for n, what in (
            (len(both), f" ({', '.join(fields[:3])}{more})"),
            (len(after.keys() - before.keys()), " added"),
            (len(before.keys() - after.keys()), " removed"),
        ):
            if n:
                out.append(f"{n} {SECTIONS[key]}{'s' if n > 1 else ''}{what}")
    return "; ".join(out)


class History:
    """Which commit last wrote a file, and what the geometry.json next to it said in that commit."""

    def __init__(self, root: Path):
        self.root = root
        self.commit: dict[str, str] = {}
        cur = ""
        # --diff-merges=first-parent: a merge commit that regenerates derived/ files (e.g. after a conflict) counts
        # as their writer; plain `log --name-only` lists no files for merges and credits the branch commit instead
        log = _git(
            root,
            "-c",
            "core.quotepath=off",
            "log",
            "--format=@%H",
            "--name-only",
            "--diff-merges=first-parent",
            "--",
            "derived",
        )
        for line in log.splitlines():
            if line.startswith("@"):
                cur = line[1:]
            elif line:
                self.commit.setdefault(line, cur)
        changed = _git(root, "-c", "core.quotepath=off", "status", "--porcelain", "-uall", "--", "derived")
        self.dirty = {line[3:] for line in changed.splitlines()}
        self._cache: dict[tuple[str, ...], str | None] = {}

    def _rel(self, p: Path) -> str:
        return p.relative_to(self.root).as_posix()

    def _memo(self, key: tuple[str, ...], make) -> str | None:
        if key not in self._cache:
            self._cache[key] = make()
        return self._cache[key]

    def _clock(self, made: Path, source: Path) -> bool | None:
        """For files git has no commit of: newer than the source = made from it."""
        rel = self._rel(made)
        if rel in self.dirty or rel not in self.commit:
            return made.stat().st_mtime >= source.stat().st_mtime
        return None

    def same_plan(self, made: Path, geometry: Path, view: str) -> bool | None:
        """Does `made` show today's plan, as far as `view` can see it? None when git cannot tell."""
        if not geometry.is_file():
            return None
        if (by_clock := self._clock(made, geometry)) is not None:
            return by_clock
        old, now = self._then_now(self.commit[self._rel(made)], geometry, view)
        return None if old is None else old == now

    def _then_now(self, commit: str, geometry: Path, view: str) -> tuple[str | None, str | None]:
        rel = self._rel(geometry)
        spec = f"{commit}:{rel}"
        text = self._memo(("text", spec), lambda: _git(self.root, "show", spec))
        old = self._memo(("then", spec, view), lambda: visible(text or "", view))
        return old, self._memo(("now", rel, view), lambda: visible(geometry.read_text(), view))

    def why(self, made: Path, geometry: Path, view: str) -> str:
        """What changed in the plan since `made`, for the reader of the page ('' when git cannot tell)."""
        commit = self.commit.get(self._rel(made))
        if commit is None or self._rel(made) in self.dirty:
            return ""
        old, now = self._then_now(commit, geometry, view)
        return changes(old, now) if old and now else ""

    def plan_since(self, when: float, geometry: Path) -> str | None:
        """What changed in the committed plan since a moment in time ('' = nothing), for files git does not keep."""
        commit = _git(
            self.root, "log", "-1", f"--before=@{int(when)}", "--format=%H", "--", self._rel(geometry)
        ).strip()
        old, now = self._then_now(commit, geometry, "top") if commit else (None, None)
        return None if old is None or now is None else changes(old, now)

    def same_file(self, made: Path, source: Path) -> bool | None:
        """Is `source` still the file it was in the commit that wrote `made`?"""
        if not source.is_file():
            return None
        if (by_clock := self._clock(made, source)) is not None:
            return by_clock
        rel = self._rel(source)
        spec = f"{self.commit[self._rel(made)]}:{rel}"
        old = self._memo(("blob", spec), lambda: _git(self.root, "rev-parse", "--verify", "-q", spec).strip())
        return old == self._memo(("blob-now", rel), lambda: _git(self.root, "hash-object", "--", rel).strip())


def covers(stamp_key: str, view: str) -> bool:
    """Does the run recorded under this stamp key make `view` ('birdseye', 'eye/dining_wide')?"""
    args = stamp_key.split(" ")
    if "workbench" in args:  # layout check, not a real picture
        return False
    if "--only" not in args:
        return True
    only = args[args.index("--only") + 1].split(",")
    return view in only or view.split("/")[-1] in only


def current_keys(views: Path, geometry: Path, blender: str | None, root: Path) -> list[str]:
    stamp = views / render_queue.STAMP_NAME
    if blender is None or not stamp.is_file() or not geometry.is_file():
        return []
    try:
        data = json.loads(stamp.read_text())
    except ValueError:
        return []
    return [k for k, v in data.items() if render_queue.input_key(geometry, k.split(" "), blender, root=root) == v]


def find_blender() -> str | None:
    """Same lookup as scripts/blender/run.py, without giving up when Blender is absent."""
    return blender_bin.locate()


def _item(root: Path, name: str, state: str, file: Path, why: str = "") -> dict:
    there = file.is_file()
    return {
        "name": name.split("/")[-1],
        "state": state,
        "why": why,
        "file": file.relative_to(root).as_posix() if there else None,
        "made": int(file.stat().st_mtime) if there else None,
    }


def _run_cmd(plan: str, only: list[str]) -> str:
    variant = "" if plan == BASE_NAME else f"--variant {plan} "
    return (
        f"uv run python scripts/blender/run.py {variant}--style {STYLE} "
        f"--only {','.join(o.split('/')[-1] for o in only)} --angles 0"
    )


def pictures(root: Path, o: PlanOutputs, style: str, names: list[str], keys: list[str], hist: History) -> list[dict]:
    out = []
    for n in names:
        f = o.view_dir(style) / f"{n}.png"
        view = n.split("/")[-1] if "/" in n else "top"
        if not f.is_file():
            state = "missing"
        elif any(covers(k, n) for k in keys):
            state = "ok"
        else:
            state = {True: "old_look", False: "behind", None: "unknown"}[hist.same_plan(f, o.geometry, view)]
        out.append(_item(root, n, state, f, hist.why(f, o.geometry, view) if state == "behind" else ""))
    return out


def _cell(key: str, label: str, items: list[dict], **kw) -> Cell:
    return Cell(key, label, worst([i["state"] for i in items]), total=len(items), items=items, **kw)


def _stale(items: list[dict]) -> list[str]:
    return [i["name"] for i in items if i["state"] != "ok"]


def variant_cameras(root: Path, plan: str) -> list[str]:
    f = root / "model/variants" / f"{plan}.json"
    return list(json.loads(f.read_text()).get("cameras") or {}) if f.is_file() else []


def plan_cells(root: Path, plan: str, hist: History, blender: str | None, issues: list[str], share: dict) -> list[Cell]:
    o = outputs(plan, derived=root / "derived")
    base = plan == BASE_NAME
    cells: list[Cell] = []

    # design + 2D: check-derived compares geometry.json and the reports with the model, exactly
    tags = (
        ("model/plan.json", "derived/current/") if base else (f"variant {plan}:", f"derived/{plan}/", f"/{plan}.json")
    )
    mine = [i for i in issues if any(t in i for t in tags)]
    sheet = _item(root, "plan", "missing", o.plan_png)
    if o.plan_png.is_file():
        # one run writes both files; a redrawn but identical PNG gets no new commit, the DXF (with its timestamp) does
        fresh = any(f.is_file() and hist.same_plan(f, o.geometry, "plan") for f in (o.plan_png, o.dxf))
        sheet["state"] = "ok" if fresh else "behind"
        sheet["why"] = "" if fresh else hist.why(o.plan_png, o.geometry, "plan")
    design = _cell("design", "Checks + 2D plan", [sheet], note="; ".join(mine))
    if mine:
        design.state = "broken"
    if design.state != "ok":
        design.command = "uv run tirol all" if base else f"uv run tirol render-variant {plan}"
    cells.append(design)

    keys = current_keys(o.view_dir(STYLE), o.geometry, blender, root)
    top = pictures(root, o, STYLE, list(PLAN_VIEWS[base]), keys, hist)
    cells.append(_cell("plan_views", "Plan view + bird's-eye", top, command=_run_cmd(plan, _stale(top))))

    eye_dir = o.view_dir(STYLE) / "eye"
    have = [p.stem for p in sorted(eye_dir.glob("*.png"))]
    eyes = have + [c for c in variant_cameras(root, plan) if c not in have]
    names = [f"eye/{e}" for e in eyes] + (["living_to_garden"] if base else [])
    eye = pictures(root, o, STYLE, names, keys, hist)
    cells.append(_cell("eye", "Eye-level renders", eye, command=_run_cmd(plan, _stale(eye)), ask="render"))

    if not base:
        moods = []
        for f in sorted((o.view_dir(STYLE) / "mood").glob("*_mood.png")):
            cam = f.stem.removesuffix("_mood")
            same = hist.same_plan(f, o.geometry, cam)
            render = eye_dir / f"{cam}.png"
            state = {True: "ok", False: "behind", None: "unknown"}[same]
            if state == "ok" and hist.same_file(f, render) is False:
                state = "old_look"
            moods.append(_item(root, cam, state, f, hist.why(f, o.geometry, cam) if state == "behind" else ""))
        # paid: only redo pictures that show an older design, not the ones whose base render merely got a new look
        stale = [m["name"] for m in moods if m["state"] == "behind"] or _stale(moods)
        cells.append(
            _cell(
                "mood",
                "AI mood pictures",
                moods,
                command=f"uv run tirol mood {plan} --cam {','.join(stale)}",
                ask="paid",
            )
        )

    glb = o.model_dir / f"{o.MODEL_STEM}_{STYLE}.glb"
    since = hist.plan_since(glb.stat().st_mtime, o.geometry) if glb.is_file() and o.geometry.is_file() else None
    if not glb.is_file():
        state = "missing"
    elif not render_queue.glb_stamp(glb).is_file() or blender is None or not o.geometry.is_file():
        state = "behind" if since else "unknown"  # built before builds were recorded: only the plan can be compared
    else:
        key = render_queue.input_key(o.geometry, render_queue.glb_args(STYLE), blender, root=root)
        state = "ok" if render_queue.glb_is_current(glb, key) else "behind"
    variant = "" if base else f"--variant {plan} "
    cells.append(
        _cell(
            "model",
            "3D model",
            [{**_item(root, glb.name, state, glb, (since or "") if state == "behind" else ""), "file": None}],
            command=f"uv run python scripts/blender/run.py {variant}--style {STYLE} --glb --no-render",
            ask="render",
        )
    )

    s = {"current": "ok", "stale": "behind", "unpublished": "missing", "no model": "unknown"}[
        share.get(plan, "no model")
    ]
    if s == "ok" and state != "ok":  # the page equals the local model, so it is as old as that one
        s = "unknown" if state == "unknown" else "behind"
    cells.append(
        Cell(
            "share", "Online 3D viewer", s, total=1, command="uv run python scripts/build_share_view.py", ask="publish"
        )
    )
    return cells


def other_styles(root: Path, plans: list[str], hist: History, blender: str | None) -> list[dict]:
    """Styles that are not refreshed after every change; listed so nobody mistakes them for current."""
    out = []
    for plan in plans:
        o = outputs(plan, derived=root / "derived")
        for d in sorted(p for p in o.views_dir.glob("*") if p.is_dir() and p.name not in (STYLE, PASCAL_SHOTS)):
            files = [p for p in sorted([*d.glob("*.png"), *d.glob("eye/*.png")]) if p.stem != "overview"]
            if not files:
                continue
            keys = current_keys(d, o.geometry, blender, root)
            names = [p.relative_to(d).with_suffix("").as_posix() for p in files]
            items = pictures(root, o, d.name, names, keys, hist)
            made = max(i["made"] for i in items)
            out.append({"plan": plan, "style": d.name, "state": worst([i["state"] for i in items]), "total": len(items), "made": made})  # fmt: skip
    return out


def load_published(root: Path) -> dict:
    f = root / PUBLISHED
    return json.loads(f.read_text()) if f.is_file() else {}


def _in_gallery(root: Path, rel: str) -> bool:
    """The gallery shows a Blender picture only next to its mood; other changed files always count."""
    f = root / rel
    return f.parent.name != "eye" or (f.parent.parent / "mood" / f"{f.stem}_mood.png").is_file()


def is_render_source(spec: str) -> bool:
    """A page source that is a render (local-only, shared via the render store, not in git): judged by mtime."""
    return "/views/" in spec and "/mood/" not in spec


def renders_since(root: Path, specs: list[str], since: float) -> list[str]:
    """Render files matching `specs` that git does not track and that were made after `since` (their mtime is the
    moment they were rendered, also when the render store copied them in)."""
    files = sorted({f for s in specs for f in root.glob(s.removeprefix(":(glob)")) if f.is_file()})
    rels = [f.relative_to(root).as_posix() for f in files]
    tracked = set(_git(root, "ls-files", "--", *rels).splitlines()) if rels else set()
    return [r for r, f in zip(rels, files, strict=True) if r not in tracked and f.stat().st_mtime > since]


def page_cells(root: Path) -> list[dict]:
    """Published claude.ai pages vs the files they are built from, since the commit recorded at the last publish.
    Tracked sources are compared with git; renders (untracked, see docs/tools/render_store.md) by their mtime."""
    records = load_published(root)
    out = []
    for p in PAGES:
        rec = records.get(p.key)
        changed: list[str] = []
        if not rec or not _git(root, "rev-parse", "--verify", "-q", f"{rec['commit']}^{{commit}}").strip():
            state = "unknown"
        else:
            changed = _git(root, "diff", "--name-only", rec["commit"], "--", *p.sources).splitlines()
            new = _git(root, "ls-files", "--others", "--exclude-standard", "--", *p.sources).splitlines()
            renders = [s for s in p.sources if is_render_source(s)]
            if renders:
                when = float(_git(root, "show", "-s", "--format=%ct", rec["commit"]).strip() or 0)
                new += renders_since(root, renders, when)
            changed = [c for c in dict.fromkeys(changed + new) if _in_gallery(root, c)]
            state = "behind" if changed else "ok"
        out.append(
            {"key": p.key, "title": p.title, "url": p.url, "state": state, "published": (rec or {}).get("published"),
             "changed": changed, "command": p.build}
        )  # fmt: skip
    return out


def mark_published(root: Path, key: str, version: str) -> dict:
    """Record that the page was published from the files as committed in HEAD."""
    page = next((p for p in PAGES if p.key == key), None)
    if page is None:
        raise SystemExit(f"unknown page {key!r}; one of: {', '.join(p.key for p in PAGES)}")
    if _git(root, "status", "--porcelain", "--", *page.sources).strip():
        raise SystemExit(
            f"{key}: its source files have uncommitted changes; commit them first, then record the publish"
        )
    data = load_published(root)
    data[key] = {
        "commit": _git(root, "rev-parse", "HEAD").strip(),
        "version": version,
        "published": dt.date.today().isoformat(),
    }
    (root / PUBLISHED).write_text(json.dumps(data, indent=1) + "\n")
    return data[key]


def rendering_now(root: Path) -> list[str]:
    """Jobs holding a render slot. Reads the slot files only (never takes the lock); a dead pid is ignored."""
    jobs = []
    for f in sorted(render_queue.lock_dir(root).glob("slot-*.lock")):
        try:
            info = json.loads(f.read_text() or "{}")
            os.kill(int(info["pid"]), 0)
        except (OSError, ValueError, KeyError):
            continue
        jobs.append(info.get("job", "?"))
    return jobs


def store_state(root: Path) -> dict:
    """Sync the shared render store (docs/tools/render_store.md) and say what it did."""
    res = render_store.sync_quietly(root=root)
    if res is None:
        return {"enabled": render_store.enabled(root), "error": "sync failed"}
    return {"enabled": res.store is not None, "dir": str(res.store or ""), "fetched": len(res.fetched),
            "published": res.published_files, "seconds": round(res.seconds, 2)}  # fmt: skip


def git_state(root: Path) -> dict:
    fmt = "%(refname:short)%09%(committerdate:short)%09%(subject)"
    rows = _git(root, "branch", "--no-merged", "main", f"--format={fmt}").splitlines()
    return {
        "branch": _git(root, "rev-parse", "--abbrev-ref", "HEAD").strip(),
        "commit": _git(root, "log", "-1", "--format=%h %s").strip(),
        "uncommitted": len(_git(root, "status", "--porcelain").splitlines()),
        "unmerged": [dict(zip(("name", "date", "subject"), r.split("\t", 2), strict=False)) for r in rows],
    }


def collect(root: Path = ROOT) -> dict:
    from tirol.ci import check_derived
    from tirol.share_view import status as share_view

    store = store_state(root)  # first: copy in renders other checkouts published, so the page judges the newest
    plans = [BASE_NAME] + sorted(
        p.stem for p in (root / "model/variants").glob("*.json") if not p.name.endswith(".schema.json")
    )
    try:
        issues = check_derived(root)
    except Exception as exc:  # noqa: BLE001 - a broken plan.json must show up on the page, not take it down
        issues = [f"model/plan.json: check failed ({exc})"]
    hist = History(root)
    blender = find_blender()
    share = dict(share_view.status(root, root / share_view.STAMP.relative_to(share_view.ROOT)))
    rows = []
    for plan in plans:
        cells = plan_cells(root, plan, hist, blender, issues, share)
        thumb = next(
            (i["file"] for c in cells if c.key == "plan_views" for i in c.items if "birdseye" in i["name"]), None
        )
        label = "Current house" if plan == BASE_NAME else plan.replace("optie_", "Option ")
        rows.append({"plan": plan, "label": label, "thumb": thumb, "cells": [asdict(c) for c in cells]})
    claimed = {i for r in rows for c in r["cells"] for i in issues if c["key"] == "design" and i in c["note"]}
    stamp = share_view.load_stamp(root / share_view.STAMP.relative_to(share_view.ROOT))
    return {
        "generated": int(dt.datetime.now().timestamp()),
        "root": str(root),
        "blender": blender is not None,
        "plans": rows,
        "issues": [i for i in issues if i not in claimed],
        "share": {"url": share_view.URL, "published": stamp.get("published")},
        "pages": page_cells(root),
        "other_styles": other_styles(root, plans, hist, blender),
        "rendering": rendering_now(root),
        "git": git_state(root),
        "store": store,
    }


WORDS = {"ok": "up to date", "old_look": "old look", "behind": "behind", "missing": "missing", "broken": "check fails",
         "unknown": "unknown"}  # fmt: skip


def to_text(d: dict) -> str:
    lines = []
    for r in d["plans"]:
        lines.append(r["label"])
        for c in r["cells"]:
            n = sum(i["state"] == c["state"] for i in c["items"])
            count = f" ({n} of {c['total']})" if c["total"] > 1 and c["state"] != "ok" else ""
            lines.append(f"  {c['label']:<24} {WORDS[c['state']]}{count}" + (f"  {c['note']}" if c["note"] else ""))
    lines.append("Published pages")
    lines += [f"  {p['title']:<24} {WORDS[p['state']]} (published {p['published']})" for p in d["pages"]]
    lines += [f"! {i}" for i in d["issues"]]
    st = d.get("store") or {}
    if st.get("enabled"):
        lines.append(
            f"Render store: fetched {st.get('fetched', 0)}, published {st.get('published', 0)} ({st.get('dir')})"
        )
    return "\n".join(lines)
