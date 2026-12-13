"""Send exported scenes to the *local* Pascal editor and read edits back (`tirol pascal --open / --pull`).

Talks only to the editor on 127.0.0.1 (started with the `pascal` CLI), through its scene API:
`GET/PUT /api/scenes/<id>`, `POST /api/scenes`. Every plan gets a fixed project id, `tirol-<name>` (`_` -> `-`), so it keeps one
project and one URL (`http://pascal.localhost:<port>/scene/tirol-<name>`).

Our own furniture models (`site.metadata.tirol_export.artifacts`, items with `asset.src = artifact://<sha256>`) are
uploaded first, as raw bytes to the editor's content-addressed store: `PUT /api/artifacts/<sha256>` (skipped when
`HEAD` already finds it).

Overwriting a scene loses what was edited in the editor, so before a push the stored graph is saved to
`derived/<name>/pascal/edited/` when its version differs from the one we pushed last (`pushed.json`). The pushed
graph itself is kept as `pushed_scene.json`: `--pull` diffs the edits against it and prints them as `tirol op`
commands (`--apply` runs them; pascal_pull.py).
See docs/tools/pascal_editor.md.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

from tirol.pascal import PASCAL_CORE_VERSION, slug
from tirol.paths import outputs
from tirol.plan import ROOT

CLI_VERSION = PASCAL_CORE_VERSION
_URL_RE = re.compile(r"https?://(?:\[::1\]|[\w.-]+):(\d+)")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class PascalError(RuntimeError):
    pass


def _validate_local_url(url: str) -> tuple[str, int]:
    """Ensure an editor URL points strictly to a local host with a valid TCP port."""
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in ("http", "https"):
        raise PascalError(f"refusing non-HTTP Pascal editor URL: {url!r}")
    host = (parsed.hostname or "").lower()
    is_local = host in _LOCAL_HOSTS or (
        host.endswith(".localhost") and len(host) > len(".localhost") and not host.startswith(".") and ".." not in host
    )
    if not is_local:
        raise PascalError(f"refusing non-local Pascal editor URL: {url!r}")
    try:
        port = parsed.port
    except ValueError as exc:
        raise PascalError(f"invalid Pascal editor port in URL: {url!r}") from exc
    if port is None or not (1 <= port <= 65535):
        raise PascalError(f"invalid Pascal editor port in URL: {url!r}")
    return f"{parsed.scheme}://{parsed.netloc}", port


def scene_id(name: str) -> str:
    """`optie_1` -> `tirol-optie-1` (the scene API drops `_` from ids, so use only [a-z0-9-])."""
    return f"tirol-{slug(name)}"


def scene_title(name: str) -> str:
    return f"Tirol 104 · {name}"


def _cli() -> list[str]:
    exe = shutil.which("pascal")
    return [exe] if exe else ["npx", "-y", f"@pascal-app/cli@{CLI_VERSION}"]


def _status() -> str:
    r = subprocess.run([*_cli(), "status"], check=False, capture_output=True, text=True, timeout=120)
    return r.stdout + r.stderr


def parse_status(text: str) -> tuple[str, int] | None:
    """`Pascal 1.1.6 is running at http://pascal.localhost:50154` -> (url, port); None when not running."""
    if "running at" not in text:
        return None
    m = _URL_RE.search(text.split("running at", 1)[1])
    if not m:
        return None
    try:
        return _validate_local_url(m.group(0))
    except PascalError:
        return None


def ensure_editor() -> tuple[str, int]:
    """Return (browser base URL, port) of the local editor, starting it (in the background) if needed."""
    found = parse_status(_status())
    if found:
        return found
    print("pascal: starting the local editor (first run downloads its ~126 MiB runtime) …")
    r = subprocess.run([*_cli(), "start"], check=False, capture_output=True, text=True, timeout=600)
    found = parse_status(_status())
    if not found:
        raise PascalError(
            "could not start the local Pascal editor; see docs/tools/pascal_editor.md (Node version)\n"
            + (r.stdout + r.stderr).strip()
        )
    return found


def _request(port: int, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", data=data, method=method, headers={"content-type": "application/json"}
    )
    try:
        with _LOCAL_OPENER.open(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read() or b"{}")
        except ValueError:
            payload = {}
        return e.code, payload
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as e:
        raise PascalError(f"{method} {path} failed: {e}") from e


def _check(status: int, payload: dict, what: str) -> dict:
    if status >= 400:
        raise PascalError(f"{what} failed: HTTP {status} {payload}")
    return payload


def _artifact_request(port: int, method: str, sha: str, data: bytes | None = None) -> int:
    if not _SHA256_RE.fullmatch(sha):
        raise PascalError(f"invalid artifact sha256: {sha!r}")
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/artifacts/{sha}", data=data, method=method,
        headers={"content-type": "model/gltf-binary"} if data is not None else {},
    )  # fmt: skip
    try:
        with _LOCAL_OPENER.open(req, timeout=60) as r:
            r.read()
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise PascalError(f"{method} /api/artifacts/{sha[:12]}... failed: {e}") from e


def scene_artifacts(graph: dict) -> list[dict]:
    """The own-model files a scene references: [{sha256, path}] from its site's metadata.tirol_export.artifacts."""
    out = []
    for rid in graph.get("rootNodeIds", []):
        out += graph["nodes"][rid].get("metadata", {}).get("tirol_export", {}).get("artifacts", [])
    return out


def upload_artifacts(port: int, graph: dict, root: Path | None = None) -> list[str]:
    """Upload every own GLB the scene references (content-addressed, so a re-upload is harmless). Returns the sha256s
    actually sent; those the editor already has (HEAD 200) are skipped."""
    base = (root or ROOT).resolve()
    sent = []
    for a in scene_artifacts(graph):
        sha = str(a.get("sha256", ""))
        if not _SHA256_RE.fullmatch(sha):
            raise PascalError(f"invalid artifact sha256: {sha!r}")
        rel_path = a.get("path")
        if not isinstance(rel_path, str) or not rel_path:
            raise PascalError(f"invalid artifact path: {rel_path!r}")
        target = (base / rel_path).resolve()
        if not target.is_relative_to(base):
            raise PascalError(f"artifact path escapes workspace root: {rel_path!r}")
        if target.suffix.lower() != ".glb":
            raise PascalError(f"artifact must be a .glb file: {rel_path!r}")
        if _artifact_request(port, "HEAD", sha) == 200:
            continue
        if not target.is_file():
            raise PascalError(f"artifact file not found: {rel_path!r}")
        data = target.read_bytes()
        if hashlib.sha256(data).hexdigest() != sha:
            raise PascalError(f"{rel_path} changed since the export (sha256 differs): re-export the scene")
        status = _artifact_request(port, "PUT", sha, data)
        if status >= 400:
            raise PascalError(f"upload of {rel_path} (artifact {sha[:12]}...) failed: HTTP {status}")
        sent.append(sha)
    return sent


def get_scene(port: int, sid: str) -> dict | None:
    status, payload = _request(port, "GET", f"/api/scenes/{sid}")
    if status == 404:
        return None
    return _check(status, payload, f"GET {sid}")


def save_edited(name: str, stored: dict) -> Path:
    """Write the editor's graph to derived/<name>/pascal/edited/<id>-v<version>.json (+ latest.json)."""
    d = outputs(name).pascal_edited_dir
    d.mkdir(parents=True, exist_ok=True)
    raw_id = str(stored.get("id") or scene_id(name))
    safe_id = re.sub(r"[^a-zA-Z0-9_-]+", "-", raw_id).strip("-") or scene_id(name)
    raw_version = stored.get("version")
    if isinstance(raw_version, bool):
        raise PascalError(f"invalid scene version in editor response: {raw_version!r}")
    if isinstance(raw_version, int) and raw_version >= 0:
        version = raw_version
    elif isinstance(raw_version, str) and raw_version.isdigit():
        version = int(raw_version)
    else:
        raise PascalError(f"invalid scene version in editor response: {raw_version!r}")
    text = json.dumps(stored["graph"], indent=1, ensure_ascii=False) + "\n"
    path = (d / f"{safe_id}-v{version}.json").resolve()
    if not path.is_relative_to(d.resolve()):
        raise PascalError(f"refusing unsafe edited scene path: {path}")
    path.write_text(text, encoding="utf-8")
    (d / "latest.json").write_text(text, encoding="utf-8")
    return path


def _last_pushed(name: str) -> dict | None:
    p = outputs(name).pascal_push_state
    return json.loads(p.read_text()) if p.exists() else None


def push(name: str, graph: dict, port: int) -> tuple[dict, Path | None]:
    """Create or overwrite project tirol-<name>; back up the stored graph first if it was edited since our last push.

    Returns (scene metadata, backup path or None).
    """
    sid = scene_id(name)
    for sha in upload_artifacts(port, graph):
        print(f"pascal: uploaded model artifact://{sha[:12]}...")
    stored = get_scene(port, sid)
    backup = None
    if stored is None:
        body = {"id": sid, "name": scene_title(name), "graph": graph}
        meta = _check(*_request(port, "POST", "/api/scenes", body), f"create {sid}")
    else:
        last = _last_pushed(name)
        if not last or last.get("version") != stored["version"] or last.get("id") != sid:
            backup = save_edited(name, stored)
        body = {"graph": graph, "expectedVersion": stored["version"]}
        meta = _check(*_request(port, "PUT", f"/api/scenes/{sid}", body), f"update {sid}")
    state = outputs(name).pascal_push_state
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps({"id": sid, "version": meta["version"]}) + "\n")
    # the baseline `--pull` compares the editor's graph with (pascal_pull.py)
    outputs(name).pascal_pushed_scene.write_text(
        json.dumps(graph, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return meta, backup


def open_scene(name: str, scene_file: Path, browser: bool = True) -> str:
    url, port = ensure_editor()
    url, url_port = _validate_local_url(url)
    if not (1 <= port <= 65535) or port != url_port:
        raise PascalError(f"invalid Pascal editor port: {port}")
    graph = json.loads(scene_file.read_text(encoding="utf-8"))
    meta, backup = push(name, graph, port)
    if backup:
        print(f"pascal: the editor's version had edits; saved to {backup}")
    link = f"{url}/scene/{scene_id(name)}"
    print(f"pascal: {scene_title(name)} (v{meta['version']}) -> {link}")
    if browser:
        webbrowser.open(link)
    return link


def pull(name: str) -> Path:
    _, port = ensure_editor()
    stored = get_scene(port, scene_id(name))
    if stored is None:
        raise PascalError(f"no project {scene_id(name)} in the local editor; run `tirol pascal {name} --open` first")
    path = save_edited(name, stored)
    print(f"pascal: {scene_id(name)} v{stored['version']} -> {path}")
    return path
