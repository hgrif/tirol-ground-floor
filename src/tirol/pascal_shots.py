"""Pictures from the *local* Pascal editor at the Blender cameras (`tirol pascal <v> --shots [--only a,b]`).

Drives a browser with Playwright (`uv run --group shots …`; headless Chrome gets WebGPU from the editor), opens the
variant's project `tirol-<name>` in the local editor, switches to Preview, sets the three.js camera through the
react-three-fiber state (src/tirol/pascal_shots.js) and reads the canvas as PNG. Output mirrors the Blender views:
`derived/<name>/views/pascal/{birdseye,eye_level}.png`, `eye/<camera>.png` + `shots.json`.

Cameras are the ones Blender renders (from the shared ``tirol.cameras`` definitions): the variant's ``camera``
(eye_level), its named ``cameras`` + ``EYE_CAMERAS`` (eye/<name>) and the bird's-eye from the footprint.

Conversion: plan mm (x, y, z up) -> Pascal m [x, z, -y]; Blender lens (36 mm sensor, fit to the longer side) ->
the vertical fov of the canvas aspect. Fragile by design (Pascal internals): it refuses to run on a Pascal version
other than pascal_live.CLI_VERSION. See docs/tools/pascal_editor.md#pictures---shots.
"""

from __future__ import annotations

import base64
import json
import os
import re
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from tirol.cameras import (
    BASE_EYE_CAMERAS,
    birdseye_camera,
    camera_spec,
    footprint_bounds_mm,
    variant_eye_camera,
    vertical_fov,
)
from tirol.cameras import (
    BIRDSEYE_CAM as BIRDSEYE_CAM,
)
from tirol.cameras import (
    DEFAULT_EYE_LEVEL as DEFAULT_EYE_LEVEL,
)
from tirol.cameras import (
    EYE_CAMERAS as EYE_CAMERAS,
)
from tirol.cameras import (
    SENSOR_MM as SENSOR_MM,
)
from tirol.pascal import to_pascal_3d
from tirol.paths import outputs
from tirol.plan import ROOT

SHOTS_JS = Path(__file__).with_name("pascal_shots.js")
EYE_RES = (1440, 960)  # 3:2 like Blender's 960x640 eye renders
BIRDSEYE_RES = (1440, 1080)  # 4:3 like Blender's bird's-eye
WAIT_MS = 2000  # per view, for the frame (shadows, lazy GLBs) to settle
# Viewer preferences pinned in the capture browser's localStorage before the editor loads (zustand-persisted store
# `viewer-preferences`; values from Pascal 1.1.6's use-viewer store). The sun still follows today's date.
VIEWER_PREFS = {
    "cameraMode": "perspective",
    "levelMode": "stacked",
    "timeOfDay": "midday",  # dawn | golden | midday | blue | night
    "timeOfDayMinutes": None,
    "skyLive": False,
    "weather": "fair",  # clear | fair | cloudy | overcast
    "shadows": True,
    "textures": True,
    "renderQuality": "high",
}
_VERSION_RE = re.compile(r"Pascal\s+(\d+\.\d+\.\d+)")


@dataclass
class Camera:
    """One Blender camera in plan mm. `name` is the Blender shot key: birdseye, eye_level or eye/<name>."""

    name: str
    location: list[float]
    target: list[float]
    lens: float
    resolution: tuple[int, int] = EYE_RES
    meta: dict = field(default_factory=dict)

    @property
    def file(self) -> str:
        return f"{self.name}.png"

    @property
    def wall_mode(self) -> str:
        """Pascal's walls setting for this shot: cut away for the bird's-eye views (as Blender's WallsCutaway),
        full height for the eye-level ones."""
        return "cutaway" if self.name.startswith("birdseye") else "up"


# --------------------------------------------------------------------------- pure functions (tested)
def to_pascal(p_mm) -> list[float]:
    """Plan mm (x, y, z up) -> Pascal / three.js metres [x, up, -y]."""
    return to_pascal_3d(p_mm)


def cameras_for(geo: dict) -> list[Camera]:
    """The perspective cameras Blender renders for this geometry.json, in its order:
    variant -> birdseye, eye_level, eye/<named> (+ defaults); base plan -> living_to_garden, birdseye_cutaway,
    eye/<defaults>."""
    bounds = footprint_bounds_mm(geo)
    variant = geo.get("variant")
    cams: list[Camera] = []
    named: dict = {}
    if isinstance(variant, dict):
        be = birdseye_camera(bounds, is_variant=True)
        cams.append(Camera("birdseye", list(be["location"]), list(be["target"]), float(be["lens"]), BIRDSEYE_RES))
        eye = variant_eye_camera(variant)
        cams.append(Camera("eye_level", list(eye["location"]), list(eye["target"]), float(eye["lens"])))
        named = variant.get("cameras") if isinstance(variant.get("cameras"), dict) else {}
        for cname, raw_spec in named.items():
            if not isinstance(raw_spec, dict):
                continue
            spec = camera_spec(geo, f"eye/{cname}")
            if spec is None:
                continue
            res = (EYE_RES[1], EYE_RES[0]) if spec.portrait else EYE_RES
            meta = {"orientation": "portrait"} if spec.portrait else {}
            cams.append(Camera(f"eye/{cname}", list(spec.location_3d), list(spec.target_3d), spec.lens, res, meta))
    else:
        for cname, spec in BASE_EYE_CAMERAS.items():
            cams.append(Camera(cname, list(spec["location"]), list(spec["target"]), float(spec["lens"])))
        be = birdseye_camera(bounds, is_variant=False)
        cams.append(
            Camera("birdseye_cutaway", list(be["location"]), list(be["target"]), float(be["lens"]), BIRDSEYE_RES)
        )
    for cname, spec in EYE_CAMERAS.items():
        if cname not in named:
            cams.append(Camera(f"eye/{cname}", list(spec["location"]), list(spec["target"]), float(spec["lens"])))
    return cams


def select(cams: list[Camera], only: list[str] | None) -> list[Camera]:
    """`--only a,b`: names match with or without the `eye/` prefix. Unknown names -> ValueError listing the choices."""
    if not only:
        return cams
    by = {c.name: c for c in cams} | {c.name.removeprefix("eye/"): c for c in cams}
    bad = [n for n in only if n not in by]
    if bad:
        raise ValueError(f"unknown camera(s) {', '.join(bad)}; choose from {', '.join(c.name for c in cams)}")
    picked = {by[n].name for n in only}
    return [c for c in cams if c.name in picked]


def running_version(status_text: str) -> str | None:
    """`Pascal 1.1.6 is running at …` -> '1.1.6'."""
    m = _VERSION_RE.search(status_text)
    return m.group(1) if m else None


def on_project(url: str, sid: str) -> bool:
    """True when the editor tab shows project `sid` (/scene/<sid> redirects to /project/<sid>)."""
    path = urllib.parse.urlparse(url).path.rstrip("/")
    return path.rsplit("/", 1)[-1] == sid


def _canvas_size(size: object, cam_name: str) -> tuple[int, int]:
    """Validate `[w, h]` returned by `window.__tirolShots.canvasSize()` before computing FOV."""
    from tirol.pascal_live import PascalError

    if (
        not isinstance(size, (list, tuple))
        or len(size) != 2
        or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 for v in size)
    ):
        raise PascalError(f"invalid canvas size {size!r} for {cam_name}; canvas not ready or lost WebGPU context")
    return int(size[0]), int(size[1])


def variant_geometry_for(name: str) -> dict:
    """geometry.json content for a plan, built in-process (what Blender reads); JSON round trip so tuples are lists."""
    if name == "current":
        from tirol.export import export_geometry
        from tirol.plan import Plan

        geo = export_geometry(Plan.load(), out=None)
    else:
        from tirol.design.apply import apply_variant, load_variant, variant_geometry

        geo = variant_geometry(apply_variant(load_variant(name)))
    return json.loads(json.dumps(geo))


def _rel(path: Path) -> Path:
    return path.relative_to(ROOT) if path.is_relative_to(ROOT) else path


# --------------------------------------------------------------------------- live capture
def _prefs_script(prefs: dict) -> str:
    """Init script: merge `prefs` into the editor's persisted viewer preferences and turn "Follow Pascal" off (another
    MCP session could otherwise switch the tab to its own project), before the page's own scripts run."""
    return (
        "(() => { try {"
        " const k = 'viewer-preferences';"
        " const cur = JSON.parse(localStorage.getItem(k) || '{}');"
        f" const state = Object.assign({{}}, cur.state || {{}}, {json.dumps(prefs)});"
        " localStorage.setItem(k, JSON.stringify({state, version: cur.version || 0}));"
        " localStorage.setItem('pascal-follow-pascal', JSON.stringify({state: {on: false}, version: 0}));"
        " } catch (e) {} })();"
    )


def _launch(pw, headless: bool):
    """System Chrome first (no browser download), then Playwright's own Chromium."""
    want = os.environ.get("TIROL_SHOTS_BROWSER", "chrome")
    errors = []
    for channel in dict.fromkeys([want, "chrome", "chromium"]):
        try:
            kw = {} if channel == "chromium" else {"channel": channel}
            return pw.chromium.launch(headless=headless, args=["--enable-unsafe-webgpu"], **kw), channel
        except Exception as e:  # noqa: BLE001 - try the next browser, report all
            errors.append(f"{channel}: {str(e).splitlines()[0]}")
    from tirol.pascal_live import PascalError

    raise PascalError(
        "no browser for Playwright; install Google Chrome or run `uv run --group shots playwright install chromium`\n  "
        + "\n  ".join(errors)
    )


def shoot(name: str, only: list[str] | None = None, headless: bool | None = None, wait_ms: int = WAIT_MS) -> Path:
    """Capture the cameras of plan `name` from its project in the local editor. Returns the shots.json path."""
    from tirol.pascal_live import CLI_VERSION, PascalError, _last_pushed, _status, ensure_editor, get_scene, scene_id

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise PascalError("--shots needs Playwright: run with `uv run --group shots tirol pascal … --shots`") from None
    if headless is None:
        headless = os.environ.get("TIROL_SHOTS_HEADED", "") in ("", "0")

    cams = select(cameras_for(variant_geometry_for(name)), only)
    url, port = ensure_editor()
    version = running_version(_status())
    if version != CLI_VERSION:
        raise PascalError(
            f"--shots is pinned to Pascal {CLI_VERSION} (it reaches into the editor's internals) but {version or '?'} "
            "is running; check the capture on the new version, then bump pascal_live.CLI_VERSION"
        )
    sid = scene_id(name)
    stored = get_scene(port, sid)
    if stored is None:
        raise PascalError(f"no project {sid} in the local editor; run `tirol pascal {name} --open --shots`")
    last = _last_pushed(name) or {}
    edited = last.get("version") != stored["version"]
    if edited:
        print(
            f"pascal: note: {sid} v{stored['version']} is not the version last pushed from here "
            f"(v{last.get('version', '?')}); the pictures show the editor's state, not necessarily the variant"
        )

    out = outputs(name).pascal_shots_dir
    meta_path = outputs(name).pascal_shots_meta
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    shots = meta.get("shots", {}) if meta.get("scene_id") == sid else {}
    js = SHOTS_JS.read_text(encoding="utf-8")
    link = f"{url}/scene/{sid}"

    groups: dict[str, list[Camera]] = {}
    for cam in cams:  # one page load per wall mode (a viewer preference, read when the editor starts)
        groups.setdefault(cam.wall_mode, []).append(cam)
    with sync_playwright() as pw:
        browser, channel = _launch(pw, headless)
        try:
            for wall_mode, group in groups.items():
                prefs = {**VIEWER_PREFS, "wallMode": wall_mode}
                page = browser.new_page(viewport={"width": EYE_RES[0], "height": EYE_RES[1]})
                page.add_init_script(script=_prefs_script(prefs))
                page.goto(link, wait_until="load")
                page.wait_for_selector("canvas", timeout=60_000)
                page.wait_for_timeout(3000)
                page.evaluate(js)
                st = page.evaluate("window.__tirolShots.init()")
                if not st.get("ok"):
                    raise PascalError(
                        f"could not find the editor's react-three-fiber camera state ({st}); Pascal internals "
                        "changed? see docs/tools/pascal_editor.md#pictures---shots"
                    )
                page.evaluate("window.__tirolShots.hideUI(true)")
                res = None
                for cam in group:
                    t0 = time.time()
                    extra = 0
                    if cam.resolution != res:
                        res = cam.resolution
                        page.set_viewport_size({"width": res[0], "height": res[1]})
                        try:  # the canvas follows the viewport a few frames later; the fov needs its final aspect
                            page.wait_for_function(
                                "([w, h]) => { const s = window.__tirolShots.canvasSize();"
                                " return s && s[0] === w && s[1] === h; }",
                                arg=list(res),
                                timeout=10_000,
                            )
                        except Exception:  # noqa: BLE001 - shoot at the size it has; the fov uses the real aspect
                            print(f"pascal: note: canvas did not reach {res[0]}x{res[1]} for {cam.name}")
                        extra = 1000
                    if not on_project(page.url, sid):
                        raise PascalError(f"the editor tab switched to {page.url} (expected project {sid}); stopped")
                    w, h = _canvas_size(page.evaluate("window.__tirolShots.canvasSize()"), cam.name)
                    vfov = vertical_fov(cam.lens, w, h)
                    pos, tgt = to_pascal(cam.location), to_pascal(cam.target)
                    page.evaluate("([p, t, f]) => window.__tirolShots.setCam(p, t, f)", [pos, tgt, vfov])
                    cut = wall_mode == "cutaway"
                    data_url = page.evaluate(
                        "([ms, cut]) => window.__tirolShots.capture(ms, cut)", [wait_ms + extra, cut]
                    )
                    hidden = page.evaluate("[window.__tirolShots.lastHidden, window.__tirolShots.lastHiddenInstances]")
                    if not on_project(page.url, sid):
                        raise PascalError(f"the editor tab switched to {page.url} during {cam.name}; discarded")
                    png = base64.b64decode(data_url.split(",", 1)[1])
                    path = out / cam.file
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(png)
                    dt = round(time.time() - t0, 1)
                    shots[cam.name] = {
                        "file": cam.file,
                        "location_mm": cam.location,
                        "target_mm": cam.target,
                        "lens_mm": cam.lens,
                        "pascal_position_m": pos,
                        "pascal_target_m": tgt,
                        "vfov_deg": round(vfov, 3),
                        "canvas_px": [w, h],
                        "wall_mode": wall_mode,
                        "hidden_cut_wall_items": hidden[0],
                        "hidden_batch_instances": hidden[1],
                        "seconds": dt,
                        **cam.meta,
                    }
                    print(f"pascal: {cam.name:<24} {w}x{h}  {dt:.1f} s -> {_rel(path)}")
                page.close()
        finally:
            browser.close()

    meta = {
        "variant": name,
        "scene_id": sid,
        "scene_version": stored["version"],
        "pushed_version": last.get("version"),
        "edited_since_push": edited,
        "pascal_cli_version": CLI_VERSION,
        "captured_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "browser": channel,
        "headless": headless,
        "viewer_preferences": VIEWER_PREFS,
        "conversion": "plan mm (x, y, z) -> Pascal m [x, z, -y]; Blender lens (36 mm sensor, longer side) -> vfov",
        "shots": dict(sorted(shots.items())),
    }
    meta_path.write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    from tirol import render_store  # share the pictures with other checkouts (docs/tools/render_store.md)

    render_store.publish_keyless(name, outputs(name).root, sorted(p for p in out.rglob("*") if p.is_file()))
    return meta_path
