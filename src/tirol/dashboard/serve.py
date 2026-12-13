"""Local web server for the dashboard: the status is computed again on every request, so the page cannot go stale.

Binds to 127.0.0.1 only and serves the page, /api/status and the PNGs under derived/; nothing else in the repo.
"""

from __future__ import annotations

import contextlib
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from tirol.dashboard.status import collect, mark_published, to_text
from tirol.plan import ROOT

PAGE = Path(__file__).with_name("index.html")
PORT = 8770


def picture(root: Path, url_path: str) -> Path | None:
    """The PNG under derived/ that a URL asks for, or None (also for `..` tricks)."""
    derived = (root / "derived").resolve()
    f = (root / unquote(url_path).lstrip("/")).resolve()
    return f if f.suffix == ".png" and f.is_relative_to(derived) and f.is_file() else None


def make_handler(root: Path):
    lock = threading.Lock()  # one collection at a time: several open tabs must not pile up

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if path == "/":
                self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif path == "/api/status":
                try:
                    with lock:
                        data, code = collect(root), 200
                except Exception as exc:  # noqa: BLE001 - shown on the page
                    data, code = {"error": f"{type(exc).__name__}: {exc}"}, 500
                self._send(code, json.dumps(data).encode(), "application/json")
            elif f := picture(root, path):
                self._send(200, f.read_bytes(), "image/png")
            else:
                self._send(404, b"not found", "text/plain")

        def log_message(self, *_args) -> None:
            pass

    return Handler


def main(args: list[str]) -> int:
    import argparse

    p = argparse.ArgumentParser(prog="tirol dashboard", description="What is up to date, what is behind?")
    p.add_argument("--text", action="store_true", help="print the status in the terminal instead of serving the page")
    p.add_argument("--port", type=int, default=PORT)
    p.add_argument("--no-open", action="store_true", help="do not open the browser")
    p.add_argument("--root", type=Path, default=ROOT, help="checkout to report on (default: this one)")
    p.add_argument(
        "--mark-published", nargs=2, metavar=("PAGE", "VERSION"), help="record a publish of a claude.ai page"
    )
    a = p.parse_args(args)
    root = a.root.resolve()
    if a.mark_published:
        rec = mark_published(root, *a.mark_published)
        print(f"{a.mark_published[0]}: version {rec['version']} from commit {rec['commit'][:8]}")
        return 0
    if a.text:
        print(to_text(collect(root)))
        return 0
    url = f"http://localhost:{a.port}/"
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(root))
    except OSError as exc:
        print(f"port {a.port} is taken ({exc}); the dashboard may already be running: {url}")
        return 1
    print(f"dashboard: {url} (Ctrl+C stops it)", flush=True)
    if not a.no_open:
        webbrowser.open(url)
    with contextlib.suppress(KeyboardInterrupt):
        srv.serve_forever()
    return 0
