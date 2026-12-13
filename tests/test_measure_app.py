"""Tests for the local Wi-Fi measurement web app (src/tirol/measure_app/)."""

from __future__ import annotations

import io
import json
from email.message import Message

import pytest

from tirol.measure_app import data as md
from tirol.measure_app import serve as ms
from tirol.plan import ROOT


@pytest.fixture
def store(tmp_path):
    """SessionStore pointing at the real plan/CSV in a temp copy so repo files stay untouched."""
    (tmp_path / "model").mkdir()
    (tmp_path / "model/plan.json").write_text((ROOT / "model/plan.json").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "model/measurements.csv").write_text(
        (ROOT / "model/measurements.csv").read_text(encoding="utf-8"), encoding="utf-8"
    )
    rem_dir = tmp_path / "docs/measurement_sessions/2026-12-12"
    rem_dir.mkdir(parents=True)
    rem = rem_dir / "remeasure.json"
    rem.write_text(
        json.dumps(
            {
                "_methods": {"2026-12-10": "laser"},
                "M56": "Langs achtergevel eetkamer",
                "M83": "Diagonaal A naar P2",
                "M112": "Binnenhoek L kast",
            }
        ),
        encoding="utf-8",
    )
    session_path = tmp_path / "docs/measurement_sessions/2026-12-13/session.json"
    return md.SessionStore(root=tmp_path, session_path=session_path, remeasure_path=rem)


def test_state_contains_plan_shortlist_and_dutch_wording(store):
    st = store.state({"lan_url": "http://192.168.1.10:8771/"})
    assert st["remeasure_ids"] == ["M56", "M83", "M112"]
    assert len(st["plan"]["rooms"]) >= 5
    assert len(st["plan"]["walls"]) >= 10
    assert "A" in st["plan"]["kitchen_points"]
    assert st["conventions_nl"]
    by_id = {r["id"]: r for r in st["readings"]}
    assert by_id["M56"]["in_shortlist"] is True
    assert by_id["M56"]["remeasure_hint"] == "Langs achtergevel eetkamer"
    assert by_id["M56"]["wat_nl"]
    assert by_id["M56"]["markers"]
    assert by_id["M51"]["signed"] is True
    assert not store.session_path.exists(), "reading state must not create an empty session file"


def test_save_reading_updates_session_not_csv_and_keeps_history(store):
    csv_before = (store.root / "model/measurements.csv").read_text(encoding="utf-8")
    r1 = store.save_reading("M56", {"value": "4510", "method": "rolmaat", "note": "vrij gemeten"})
    assert r1["entry"]["value"] == 4510.0
    assert r1["entry"]["status"] == "done"
    assert store.session_path.is_file()

    # Second reading updates value and pushes old reading to history
    r2 = store.save_reading("M56", {"value": "4525", "method": "laser", "note": "tweede meting"})
    assert r2["entry"]["value"] == 4525.0
    assert len(r2["entry"]["history"]) == 1
    assert r2["entry"]["history"][0]["value"] == 4510.0

    # model/measurements.csv is strictly untouched
    assert (store.root / "model/measurements.csv").read_text(encoding="utf-8") == csv_before


def test_live_checks_catch_laser_offset_cupboard_sum_and_m83_range(store):
    # M56 model is ~4530 -> laser 4410 (-120 mm) triggers laser-length warning
    res = store.save_reading("M56", {"value": 4410, "method": "laser"})
    msgs = [c["text"] for c in res["checks"]["per_reading"]["M56"]]
    assert any("laserlengte" in m for m in msgs)

    # M112 cupboard check against CSV M69 (835) and M72 (2040): 835 + 1205 = 2040 (ok)
    res_ok = store.save_reading("M112", {"value": 1205, "method": "rolmaat"})
    cup = [c for c in res_ok["checks"]["cross"] if c["id"] == "cupboard_sum"]
    assert cup and cup[0]["level"] == "ok"

    # Impossible M83 (4699) triggers error
    res_bad = store.save_reading("M83", {"value": 4699, "method": "laser"})
    m83_errs = [c for c in res_bad["checks"]["per_reading"]["M83"] if c["level"] == "error"]
    assert m83_errs


def test_notes_and_photos_and_path_traversal_blocked(store):
    n = store.save_note({"title": "Leiding kast", "note": "Afvoer rechtsachter"})
    assert n["id"].startswith("N")

    photo = store.save_photo("M56", b"\xff\xd8\xff\xe0jpegdata", filename="../evil.jpg", content_type="image/jpeg")
    assert "/" not in photo["file"] and ".." not in photo["file"]
    assert photo["file"].startswith("M56_")
    resolved = store.resolve_photo(photo["file"])
    assert resolved is not None and resolved.is_file()

    # Path traversal must always be rejected
    for bad in ("../session.json", "..%2fsession.json", "/etc/passwd", "sub/a.jpg", ""):
        assert store.resolve_photo(bad) is None

    # CSV export includes saved readings and notes
    csv_text = store.export_csv()
    assert "M56" in csv_text
    assert n["id"] in csv_text

    # Delete photo cleans up disk + session
    assert store.delete_photo("M56", photo["file"]) is True
    assert not resolved.exists()


def _dispatch(handler_cls, method: str, path: str, body: bytes = b"", headers: dict[str, str] | None = None):
    """Exercise the HTTP handler in-process (no sockets needed, works inside offline sandboxes)."""
    h = handler_cls.__new__(handler_cls)
    h.path = path
    h.command = method
    h.request_version = "HTTP/1.1"
    h.headers = Message()
    for k, v in (headers or {}).items():
        h.headers[k] = v
    if body or method in ("POST", "PUT"):
        h.headers["Content-Length"] = str(len(body))
    h.rfile = io.BytesIO(body)
    h.wfile = io.BytesIO()
    status_box: dict[str, int] = {}
    resp_headers: dict[str, str] = {}

    def _send_response(code: int, _msg: str | None = None) -> None:
        status_box["code"] = code

    def _send_header(key: str, val: str) -> None:
        resp_headers[key.lower()] = val

    h.send_response = _send_response
    h.send_header = _send_header
    h.end_headers = lambda: None
    getattr(h, f"do_{method}")()
    return status_box["code"], resp_headers, h.wfile.getvalue()


def test_http_endpoints_end_to_end(store):
    handler_cls = ms.make_handler(store, {"lan_url": "http://10.0.0.5:8771/"})

    # GET /
    code, hdrs, body = _dispatch(handler_cls, "GET", "/")
    assert code == 200 and "text/html" in hdrs["content-type"] and "Tirol 104" in body.decode("utf-8")

    # GET /api/state
    code, _hdrs, body = _dispatch(handler_cls, "GET", "/api/state")
    assert code == 200
    st = json.loads(body.decode("utf-8"))
    assert st["remeasure_ids"] == ["M56", "M83", "M112"]

    # POST /api/reading/M56
    code, _hdrs, body = _dispatch(
        handler_cls,
        "POST",
        "/api/reading/M56",
        json.dumps({"value": 4520, "method": "rolmaat", "note": "test"}).encode("utf-8"),
        {"Content-Type": "application/json"},
    )
    assert code == 200
    saved = json.loads(body.decode("utf-8"))
    assert saved["entry"]["value"] == 4520.0

    # POST /api/photo/M56 + GET /photos/<name>
    code, _hdrs, body = _dispatch(
        handler_cls,
        "POST",
        "/api/photo/M56",
        b"\x89PNG\r\n\x1a\nfake",
        {"Content-Type": "image/png", "X-Filename": "snap.png"},
    )
    assert code == 200
    pmeta = json.loads(body.decode("utf-8"))["photo"]

    code, hdrs, body = _dispatch(handler_cls, "GET", f"/photos/{pmeta['file']}")
    assert code == 200 and hdrs["content-type"] == "image/png" and body.startswith(b"\x89PNG")

    # GET /api/export.csv
    code, hdrs, body = _dispatch(handler_cls, "GET", "/api/export.csv")
    assert code == 200 and "text/csv" in hdrs["content-type"] and "4520" in body.decode("utf-8")

    # Invalid reading id returns 400
    code, _hdrs, _body = _dispatch(
        handler_cls, "POST", "/api/reading/NOPE", b"{}", {"Content-Type": "application/json"}
    )
    assert code == 400

    # Non-object JSON returns 400
    code, _hdrs, _body = _dispatch(handler_cls, "POST", "/api/reading/M56", b"[]", {"Content-Type": "application/json"})
    assert code == 400

    # Traversal on /photos/ returns 404
    code, _hdrs, _body = _dispatch(handler_cls, "GET", "/photos/%2e%2e/session.json")
    assert code == 404

    # DELETE /api/photo/M56/<file>
    code, _hdrs, body = _dispatch(handler_cls, "DELETE", f"/api/photo/M56/{pmeta['file']}")
    assert code == 200 and json.loads(body.decode("utf-8"))["removed"] is True

    # DELETE /api/reading/M56
    code, _hdrs, _body = _dispatch(handler_cls, "DELETE", "/api/reading/M56")
    assert code == 200

    # Status text works
    store.save_reading("M56", {"value": 4520, "method": "rolmaat"})
    status_txt = ms.format_status(store)
    assert "M56" in status_txt and "4520" in status_txt
