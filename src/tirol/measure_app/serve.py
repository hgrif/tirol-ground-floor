"""Local Wi-Fi web server for on-site measurements (``uv run tirol measure-app``).

Binds to ``0.0.0.0:8771`` by default so a phone on the same Wi-Fi can open ``http://<laptop-ip>:8771/``.
``model/measurements.csv`` is never modified by the server; all values, notes and photos go into the session folder
(default ``docs/measurement_sessions/<YYYY-MM-DD>/session.json`` + ``photos/``).
"""

from __future__ import annotations

import argparse
import json
import socket
import subprocess
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from tirol.measure_app.data import (
    EXT_TO_CTYPE,
    MAX_PHOTO_BYTES,
    SessionStore,
    default_session_path,
    today_iso,
)
from tirol.plan import ROOT

PAGE = Path(__file__).with_name("index.html")
PORT = 8771
MAX_JSON_BYTES = 256 * 1024


def detect_lan_ip() -> str | None:
    """Return this machine's LAN IPv4 address for same-Wi-Fi phone access, or ``None`` if unavailable."""
    # macOS Wi-Fi / Ethernet interfaces first (works even without external internet access)
    for iface in ("en0", "en1", "en2"):
        try:
            ip = subprocess.check_output(
                ["ipconfig", "getifaddr", iface],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=1.5,
            ).strip()
            if ip and not ip.startswith("127.") and ":" not in ip:
                return ip
        except (OSError, subprocess.SubprocessError):
            pass

    # Portable fallback: routing-table lookup via non-transmitting UDP connect
    for target in (("192.0.2.1", 80), ("8.8.8.8", 80)):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(target)
                ip = s.getsockname()[0]
                if ip and not ip.startswith("127."):
                    return ip
        except OSError:
            pass

    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    return None


def make_handler(store: SessionStore, server_info: dict[str, Any] | None = None):
    info = dict(server_info or {})

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, ctype: str, extra_headers: dict[str, str] | None = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra_headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, code: int, data: Any) -> None:
            self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _read_body(self, max_bytes: int) -> bytes:
            raw_len = self.headers.get("Content-Length")
            if raw_len is None:
                raise ValueError("Missing Content-Length header")
            try:
                length = int(raw_len)
            except ValueError as exc:
                raise ValueError("Invalid Content-Length header") from exc
            if length < 0 or length > max_bytes:
                raise OverflowError(f"Body size {length} exceeds limit of {max_bytes} bytes")
            return self.rfile.read(length) if length else b""

        def _read_json(self) -> dict[str, Any]:
            raw = self._read_body(MAX_JSON_BYTES)
            if not raw:
                return {}
            obj = json.loads(raw.decode("utf-8"))
            if not isinstance(obj, dict):
                raise TypeError("JSON body must be an object")
            return obj

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if path == "/":
                self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif path == "/api/state":
                try:
                    self._send_json(200, store.state(info))
                except Exception as exc:  # noqa: BLE001 - reported in UI
                    self._send_json(500, {"error": f"{type(exc).__name__}: {exc}"})
            elif path == "/api/export.csv":
                csv_bytes = store.export_csv().encode("utf-8")
                fname = f"tirol_metingen_{today_iso()}.csv"
                self._send(
                    200,
                    csv_bytes,
                    "text/csv; charset=utf-8",
                    {"Content-Disposition": f'attachment; filename="{fname}"'},
                )
            elif path.startswith("/photos/"):
                fname = unquote(path[len("/photos/") :])
                p = store.resolve_photo(fname)
                if p is None:
                    self._send(404, b"not found", "text/plain")
                else:
                    ctype = EXT_TO_CTYPE.get(p.suffix.lower(), "application/octet-stream")
                    self._send(200, p.read_bytes(), ctype)
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self) -> None:
            path = urlsplit(self.path).path
            try:
                if path.startswith("/api/reading/"):
                    rid = unquote(path[len("/api/reading/") :]).strip()
                    res = store.save_reading(rid, self._read_json())
                    self._send_json(200, res)
                elif path == "/api/note":
                    res = store.save_note(self._read_json())
                    self._send_json(200, res)
                elif path.startswith("/api/photo/"):
                    item_id = unquote(path[len("/api/photo/") :]).strip()
                    raw = self._read_body(MAX_PHOTO_BYTES)
                    fname = unquote(self.headers.get("X-Filename") or "")
                    caption = unquote(self.headers.get("X-Caption") or "")
                    ctype = self.headers.get("Content-Type") or ""
                    meta = store.save_photo(item_id, raw, filename=fname, content_type=ctype, caption=caption)
                    self._send_json(200, {"id": item_id, "photo": meta})
                else:
                    self._send_json(404, {"error": "not found"})
            except OverflowError as exc:
                self._send_json(413, {"error": str(exc)})
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._send_json(400, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001
                self._send_json(500, {"error": f"{type(exc).__name__}: {exc}"})

        def do_DELETE(self) -> None:
            path = urlsplit(self.path).path
            try:
                if path.startswith("/api/reading/"):
                    rid = unquote(path[len("/api/reading/") :]).strip()
                    res = store.delete_reading(rid)
                    self._send_json(200, res)
                elif path.startswith("/api/photo/"):
                    rest = path[len("/api/photo/") :].split("/", 1)
                    if len(rest) != 2:
                        self._send_json(400, {"error": "expected /api/photo/<id>/<filename>"})
                        return
                    item_id, fname = unquote(rest[0]).strip(), unquote(rest[1]).strip()
                    ok = store.delete_photo(item_id, fname)
                    self._send_json(200 if ok else 404, {"removed": ok})
                else:
                    self._send_json(404, {"error": "not found"})
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})

        def log_message(self, *_args) -> None:
            pass

    return Handler


def format_status(store: SessionStore) -> str:
    """Plain-text summary of the current session for terminal review."""
    st = store.state()
    sess = st["session"]
    readings = sess.get("readings", {})
    notes = sess.get("notes", {})
    shortlist = st["remeasure_ids"]
    shortlist_done = sum(1 for rid in shortlist if readings.get(rid, {}).get("value") is not None)
    lines = [
        f"Session:   {st['session_path']}",
        f"Shortlist: {shortlist_done}/{len(shortlist)} measured",
        f"Total:     {len(readings)} reading entries, {len(notes)} note entries",
    ]
    if readings:
        lines.append("")
        lines.append("Readings:")
        for rid, entry in readings.items():
            val = entry.get("value")
            val_s = "-" if val is None else f"{val:g}"
            m = entry.get("method") or "-"
            n = f" — {entry['note']}" if entry.get("note") else ""
            p = f" [{len(entry.get('photos', []))} photo(s)]" if entry.get("photos") else ""
            lines.append(f"  {rid:<5} {val_s:>7}  ({m}){p}{n}")
    cross = st["checks"]["cross"]
    if cross:
        lines.append("")
        lines.append("Cross-checks:")
        for c in cross:
            lines.append(f"  [{c['level'].upper()}] {c['text']}")
    if notes:
        lines.append("")
        lines.append("Notes:")
        for nid, entry in sorted(notes.items()):
            title = f"{entry['title']}: " if entry.get("title") else ""
            lines.append(f"  {nid}: {title}{entry.get('note', '')}")
    return "\n".join(lines)


def main(args: list[str]) -> int:
    p = argparse.ArgumentParser(
        prog="tirol measure-app",
        description="Local Wi-Fi web app for entering on-site measurements from a phone or laptop.",
    )
    p.add_argument("--host", default="0.0.0.0", help="bind address (default: 0.0.0.0 for same-Wi-Fi phone access)")
    p.add_argument("--port", type=int, default=PORT, help=f"TCP port (default: {PORT})")
    p.add_argument(
        "--session",
        type=Path,
        default=None,
        help="session JSON path (default: docs/measurement_sessions/<today>/session.json)",
    )
    p.add_argument(
        "--remeasure",
        type=Path,
        default=None,
        help="remeasure.json shortlist path (default: latest under docs/measurement_sessions/)",
    )
    p.add_argument("--root", type=Path, default=ROOT, help="repo checkout root (default: this one)")
    p.add_argument("--no-open", action="store_true", help="do not open the page in the laptop browser")
    p.add_argument("--status", action="store_true", help="print session summary in the terminal and exit")
    a = p.parse_args(args)

    root = a.root.resolve()
    session_path = (
        (a.session if a.session.is_absolute() else root / a.session) if a.session else default_session_path(root)
    )
    remeasure_path = (a.remeasure if a.remeasure.is_absolute() else root / a.remeasure) if a.remeasure else None
    store = SessionStore(root=root, session_path=session_path, remeasure_path=remeasure_path)

    if a.status:
        print(format_status(store))
        return 0

    lan_ip = detect_lan_ip()
    local_url = f"http://localhost:{a.port}/"
    lan_url = f"http://{lan_ip}:{a.port}/" if lan_ip else None
    server_info = {
        "local_url": local_url,
        "lan_url": lan_url,
        "host": a.host,
        "port": a.port,
    }

    try:
        srv = ThreadingHTTPServer((a.host, a.port), make_handler(store, server_info))
    except OSError as exc:
        print(f"port {a.port} is taken ({exc}); another measure-app may already be running: {local_url}")
        return 1

    print("Tirol 104 — measurement web app", flush=True)
    if lan_url and a.host != "127.0.0.1":
        print(f"  Phone (same Wi-Fi): {lan_url}", flush=True)
    elif a.host != "127.0.0.1":
        print(f"  Phone (same Wi-Fi): http://<laptop-wifi-ip>:{a.port}/  (could not auto-detect LAN IP)", flush=True)
    print(f"  Laptop:             {local_url}", flush=True)
    print(f"  Saves to:           {store.session_path}", flush=True)
    if store.remeasure_path:
        print(f"  Shortlist:          {store.remeasure_path}", flush=True)
    print("  (model/measurements.csv is read-only; Ctrl+C stops the server)", flush=True)

    if not a.no_open:
        webbrowser.open(local_url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0
