"""Data loading, SVG plan geometry, session persistence, photo storage, and live sanity checks.

Keeps ``model/measurements.csv`` strictly read-only: every value, note and photo entered on the phone is saved
atomically into a session folder (default ``docs/measurement_sessions/<YYYY-MM-DD>/session.json`` + ``photos/``)
so readings can be reviewed before merging into ``model/measurements.csv``.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import math
import os
import re
import secrets
import subprocess
import threading
from pathlib import Path
from typing import Any

from tirol.apply_measurements import SUSPICIOUS_MM
from tirol.export import opening_boxes
from tirol.measure_sheet import Recorded, kitchen_points, read_recorded, tip_short
from tirol.measurements import READINGS, ZONE_VIEW, expected_all, readings_in_order
from tirol.measurements_nl import CONVENTIES, ROOM_NL, TIP, WALL_NL, WAT, ZONES_NL
from tirol.plan import Plan, room_polygon, wall_solid

CSV_REL = "model/measurements.csv"
SIGNED_IDS = frozenset({"M51", "M111"})
ALLOWED_METHODS = ("rolmaat", "laser", "waterpas", "telling", "anders", "")
ALLOWED_STATUSES = ("done", "skipped", "")
ALLOWED_PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
CTYPE_TO_EXT = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "image/heif": ".heif",
}
EXT_TO_CTYPE = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".heic": "image/heic",
    ".heif": "image/heif",
}
MAX_PHOTO_BYTES = 20 * 1024 * 1024
NOTE_ID_RE = re.compile(r"^N\d{2,3}$")
SAFE_PHOTO_RE = re.compile(r"^[A-Za-z0-9_.-]+$")

KITCHEN_TRIANGLES = (
    ("M77", "M78", "M79", "A–P5–P4"),
    ("M79", "M80", "M81", "A–P4–P3"),
    ("M81", "M82", "M83", "A–P3–P2"),
    ("M83", "M84", "M85", "A–P2–P1"),
    ("M85", "M86", "M87", "A–P1–P0"),
)


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def today_iso() -> str:
    return dt.date.today().isoformat()


def default_session_path(root: Path) -> Path:
    return root / "docs" / "measurement_sessions" / today_iso() / "session.json"


def find_latest_remeasure(root: Path) -> Path | None:
    """Return the newest ``docs/measurement_sessions/*/remeasure.json`` if present."""
    sessions_dir = root / "docs" / "measurement_sessions"
    if not sessions_dir.is_dir():
        return None
    candidates = sorted(
        (p for p in sessions_dir.glob("*/remeasure.json") if p.is_file()),
        key=lambda p: p.parent.name,
        reverse=True,
    )
    return candidates[0] if candidates else None


def load_remeasure(path: Path | None) -> tuple[list[str], dict[str, str], dict[str, str]]:
    """Return ``(ordered_ids, hints, methods)`` from a remeasure.json file."""
    if path is None or not path.is_file():
        return [], {}, {}
    data = json.loads(path.read_text(encoding="utf-8"))
    methods = {str(k): str(v) for k, v in data.get("_methods", {}).items()}
    ordered: list[str] = []
    hints: dict[str, str] = {}
    for k, v in data.items():
        if k.startswith("_") or k not in READINGS:
            continue
        ordered.append(k)
        hints[k] = str(v)
    return ordered, hints, methods


def _git_csv_versions(root: Path) -> list[str]:
    """Return text of committed versions of model/measurements.csv (oldest first) + working copy."""
    csv_path = root / CSV_REL
    texts: list[str] = []
    try:
        shas = subprocess.check_output(
            ["git", "log", "--format=%H", "--", CSV_REL],
            cwd=root,
            text=True,
            stderr=subprocess.DEVNULL,
        ).split()
        for sha in reversed(shas):
            texts.append(
                subprocess.check_output(
                    ["git", "show", f"{sha}:{CSV_REL}"],
                    cwd=root,
                    text=True,
                    stderr=subprocess.DEVNULL,
                )
            )
    except (OSError, subprocess.CalledProcessError):
        pass
    if csv_path.is_file():
        texts.append(csv_path.read_text(encoding="utf-8"))
    return texts


def earlier_readings(root: Path, methods: dict[str, str]) -> dict[str, str]:
    """Summarize earlier recorded values across git history + working copy of ``model/measurements.csv``."""
    seen: dict[str, list[tuple[str, str]]] = {}
    for text in _git_csv_versions(root):
        for row in csv.DictReader(io.StringIO(text)):
            rid = (row.get("id") or "").strip()
            val = (row.get("value_mm") or "").strip()
            date = (row.get("measured_on") or "").strip()
            if rid and val and (val, date) not in seen.setdefault(rid, []):
                seen[rid].append((val, date))
    out: dict[str, str] = {}
    for rid, vals in seen.items():
        parts = []
        for val, date in sorted(vals, key=lambda vd: vd[1]):
            d = f" {int(date[8:10])}-{int(date[5:7])}" if len(date) == 10 else ""
            parts.append(f"{val} {methods.get(date, 'rolmaat')}{d}")
        out[rid] = "eerder: " + " · ".join(parts)
    return out


def read_csv_notes(csv_path: Path) -> list[dict[str, str]]:
    """Read free-note template rows (``N01``, ``N02``, ...) from ``model/measurements.csv``."""
    if not csv_path.is_file():
        return []
    out: list[dict[str, str]] = []
    with csv_path.open(newline="", encoding="utf-8") as fh:
        for line in csv.DictReader(fh):
            rid = (line.get("id") or "").strip()
            if not rid or not rid.startswith("N"):
                continue
            out.append(
                {
                    "id": rid,
                    "description": (line.get("description") or "").strip(),
                    "csv_note": (line.get("note") or "").strip(),
                }
            )
    return out


def _round_pt(pt: tuple[float, float] | list[float]) -> list[float]:
    return [round(float(pt[0]), 1), round(float(pt[1]), 1)]


def plan_geometry(raw: dict) -> dict[str, Any]:
    """Extract lightweight 2D polygons and Dutch labels from ``plan.json`` for the interactive SVG map."""
    plan = Plan(raw)
    rooms = []
    xs: list[float] = []
    ys: list[float] = []
    for r in plan.rooms:
        poly = [_round_pt(p) for p in r["polygon"]]
        for x, y in poly:
            xs.append(x)
            ys.append(y)
        rep = room_polygon(r).representative_point()
        rooms.append(
            {
                "id": r["id"],
                "name_nl": ROOM_NL.get(r["id"], r.get("name_en", r["id"])),
                "polygon": poly,
                "label": _round_pt((rep.x, rep.y)),
            }
        )
    walls = []
    for w in plan.walls:
        poly = [_round_pt(p) for p in wall_solid(w).exterior.coords]
        for x, y in poly:
            xs.append(x)
            ys.append(y)
        walls.append(
            {
                "id": w["id"],
                "name_nl": WALL_NL.get(w["id"], ""),
                "polygon": poly,
            }
        )
    openings = []
    for b in opening_boxes(plan):
        ca, sa = math.cos(b["angle_rad"]), math.sin(b["angle_rad"])
        hl, hd = b["length"] / 2, b["depth"] / 2
        cx, cy = b["center"]
        pts = [
            _round_pt((cx + ca * u - sa * v, cy + sa * u + ca * v))
            for u, v in [(-hl, -hd), (hl, -hd), (hl, hd), (-hl, hd)]
        ]
        openings.append({"id": b["id"], "kind": b["kind"], "polygon": pts})
    fixtures = [
        {
            "id": f["id"],
            "polygon": [_round_pt(p) for p in f["polygon"]],
            "elevated": f.get("z0", 0) >= 1500,
        }
        for f in plan.fixtures
    ]
    kpts = {k: _round_pt(v) for k, v in kitchen_points(raw).items()}
    pad = 600.0
    bounds = [min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad] if xs else [-4000, -500, 6500, 14500]
    return {
        "bounds": [round(v, 1) for v in bounds],
        "zone_views": {k: list(v) for k, v in ZONE_VIEW.items()},
        "rooms": rooms,
        "walls": walls,
        "openings": openings,
        "fixtures": fixtures,
        "kitchen_points": kpts,
    }


def _serialize_markers(prims: list[tuple]) -> tuple[list[dict[str, Any]], list[float] | None]:
    markers: list[dict[str, Any]] = []
    xs: list[float] = []
    ys: list[float] = []
    for prim in prims:
        kind = prim[0]
        if kind in ("dim", "diag"):
            p1, p2 = _round_pt(prim[1]), _round_pt(prim[2])
            markers.append({"kind": kind, "p1": p1, "p2": p2})
            xs.extend((p1[0], p2[0]))
            ys.extend((p1[1], p2[1]))
        elif kind == "pt":
            p = _round_pt(prim[1])
            markers.append({"kind": "pt", "p": p})
            xs.append(p[0])
            ys.append(p[1])
    bbox = [min(xs), min(ys), max(xs), max(ys)] if xs else None
    return markers, bbox


def compute_checks(
    expected_map: dict[str, float | None],
    csv_recorded: dict[str, Recorded],
    session_readings: dict[str, dict[str, Any]],
) -> tuple[dict[str, list[dict[str, str]]], list[dict[str, Any]]]:
    """Run live sanity checks on session readings (vs model, laser offset hint, and geometric cross-checks)."""
    per_reading: dict[str, list[dict[str, str]]] = {}

    def _add(rid: str, level: str, text: str) -> None:
        per_reading.setdefault(rid, []).append({"level": level, "text": text})

    effective: dict[str, float] = {}
    for rid, rec in csv_recorded.items():
        if rec.value is not None:
            effective[rid] = float(rec.value)
    for rid, entry in session_readings.items():
        val = entry.get("value")
        if isinstance(val, (int, float)) and not math.isnan(val):
            effective[rid] = float(val)

    for rid, entry in session_readings.items():
        val = entry.get("value")
        if not isinstance(val, (int, float)) or math.isnan(val):
            continue
        method = str(entry.get("method") or "")
        reading_pair = READINGS.get(rid)
        if reading_pair is None:
            continue
        reading_obj = reading_pair[0]
        if rid in SIGNED_IDS:
            if abs(val) > 80:
                _add(
                    rid,
                    "warn",
                    f"Groot vloerverschil ({val:+.0f} mm) — controleer of het in millimeters staat en of +/− klopt.",
                )
            else:
                _add(rid, "ok", f"Vloerverschil {val:+.0f} mm genoteerd.")
            continue
        if reading_obj.unit != "mm":
            _add(rid, "ok", f"{val:g} {reading_obj.unit} genoteerd.")
            continue
        if val <= 0:
            _add(rid, "error", "Waarde moet groter dan 0 mm zijn.")
            continue
        exp = expected_map.get(rid)
        if exp is not None:
            diff = val - exp
            if method == "laser" and -145 <= diff <= -95:
                _add(
                    rid,
                    "warn",
                    f"{diff:+.0f} mm t.o.v. model ({exp:.0f} mm) — lijkt op ~120 mm laserlengte! Meet vanaf de achterkant van de laser of check met rolmaat.",
                )
            elif abs(diff) > SUSPICIOUS_MM:
                _add(
                    rid,
                    "warn",
                    f"Groot verschil met model: {diff:+.0f} mm (model ≈ {exp:.0f} mm) — controleer referentiepunten.",
                )
            elif abs(diff) <= 30:
                _add(rid, "ok", f"Sluit nauw aan op model ({diff:+.0f} mm; model ≈ {exp:.0f} mm).")
            else:
                _add(rid, "info", f"{diff:+.0f} mm t.o.v. model (model ≈ {exp:.0f} mm).")

    cross: list[dict[str, Any]] = []

    def _has_session(*ids: str) -> bool:
        return any(isinstance(session_readings.get(i, {}).get("value"), (int, float)) for i in ids)

    # 1. Cupboard check: M69 + M112 ≈ M72
    if all(i in effective for i in ("M69", "M112", "M72")) and _has_session("M69", "M112", "M72"):
        m69, m112, m72 = effective["M69"], effective["M112"], effective["M72"]
        err = (m69 + m112) - m72
        level = "ok" if abs(err) <= 35 else "warn"
        msg = (
            f"Kastcontrole: M69 ({m69:.0f}) + M112 ({m112:.0f}) = {m69 + m112:.0f} mm "
            f"vs M72 ({m72:.0f} mm) → verschil {err:+.0f} mm."
        )
        cross.append({"id": "cupboard_sum", "ids": ["M69", "M112", "M72"], "level": level, "text": msg})
        for rid in ("M69", "M112", "M72"):
            if rid in session_readings:
                _add(rid, level, msg)

    # 2. Roof step: M113 - M114
    if all(i in effective for i in ("M113", "M114")) and _has_session("M113", "M114"):
        step = effective["M113"] - effective["M114"]
        level = "ok" if 100 <= step <= 800 else "warn"
        msg = f"Dakstap M113 − M114 = {step:+.0f} mm (verwacht ±400 mm)."
        cross.append({"id": "roof_step", "ids": ["M113", "M114"], "level": level, "text": msg})
        for rid in ("M113", "M114"):
            if rid in session_readings:
                _add(rid, level, msg)

    # 3. Dining vs kitchen ceiling: M74 vs M76
    if all(i in effective for i in ("M74", "M76")) and _has_session("M74", "M76"):
        diff = effective["M74"] - effective["M76"]
        level = "ok" if abs(diff) <= 30 else "warn"
        msg = f"Plafondhoogte eetkamer vs keuken: M74 ({effective['M74']:.0f}) vs M76 ({effective['M76']:.0f}) → {diff:+.0f} mm."
        cross.append({"id": "ext_ceiling", "ids": ["M74", "M76"], "level": level, "text": msg})

    # 4. Kitchen facet triangle inequalities
    for d1, seg, d2, label in KITCHEN_TRIANGLES:
        if all(i in effective for i in (d1, seg, d2)) and _has_session(d1, seg, d2):
            a, b, c = effective[d1], effective[seg], effective[d2]
            if a + b <= c or a + c <= b or b + c <= a:
                msg = (
                    f"Keukendriehoek {label} ({d1}={a:.0f}, {seg}={b:.0f}, {d2}={c:.0f}) "
                    "schendt de driehoeksongelijkheid — meet opnieuw!"
                )
                cross.append({"id": f"tri_{d1}_{d2}", "ids": [d1, seg, d2], "level": "error", "text": msg})
                for rid in (d1, seg, d2):
                    if rid in session_readings:
                        _add(rid, "error", msg)
            else:
                msg = f"Keukendriehoek {label} ({d1}/{seg}/{d2}) is geometrisch geldig."
                cross.append({"id": f"tri_{d1}_{d2}", "ids": [d1, seg, d2], "level": "ok", "text": msg})

    # Special M83 sanity range even before M81/M82/M84/M85 are re-entered in the session
    if "M83" in session_readings and isinstance(session_readings["M83"].get("value"), (int, float)):
        m83 = float(session_readings["M83"]["value"])
        if not all(i in effective for i in ("M81", "M82")) and not (5186 < m83 < 6605):
            msg = (
                f"M83 ({m83:.0f} mm) valt buiten het verwachte geometrische bereik (~5200–6600 mm "
                "t.o.v. de eerdere buurmetingen M81/M82 en M84/M85) — controleer mikpunt P2!"
            )
            _add("M83", "error", msg)
            cross.append({"id": "m83_range", "ids": ["M83"], "level": "error", "text": msg})

    return per_reading, cross


class SessionStore:
    """Thread-safe, atomic JSON + photo store for one measurement session."""

    def __init__(self, root: Path, session_path: Path, remeasure_path: Path | None = None) -> None:
        self.root = root.resolve()
        self.session_path = session_path.resolve()
        self.photos_dir = self.session_path.parent / "photos"
        self.remeasure_path = remeasure_path.resolve() if remeasure_path else find_latest_remeasure(self.root)
        self._lock = threading.Lock()
        self._earlier_cache: dict[str, str] | None = None

    def _empty_session(self) -> dict[str, Any]:
        ts = now_iso()
        rem_rel = ""
        if self.remeasure_path and self.remeasure_path.is_file():
            try:
                rem_rel = self.remeasure_path.relative_to(self.root).as_posix()
            except ValueError:
                rem_rel = str(self.remeasure_path)
        return {
            "schema_version": 1,
            "created_at": ts,
            "updated_at": ts,
            "remeasure_source": rem_rel,
            "measurer": "",
            "readings": {},
            "notes": {},
        }

    def load_session(self) -> dict[str, Any]:
        if not self.session_path.is_file():
            return self._empty_session()
        data = json.loads(self.session_path.read_text(encoding="utf-8"))
        data.setdefault("schema_version", 1)
        data.setdefault("readings", {})
        data.setdefault("notes", {})
        data.setdefault("measurer", "")
        return data

    def _write_session_unlocked(self, data: dict[str, Any]) -> None:
        data["updated_at"] = now_iso()
        self.session_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.session_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, self.session_path)

    def _get_earlier(self, methods: dict[str, str]) -> dict[str, str]:
        if self._earlier_cache is None:
            self._earlier_cache = earlier_readings(self.root, methods)
        return self._earlier_cache

    def _plan_raw(self) -> dict:
        return Plan.load(self.root / "model/plan.json").raw

    def state(self, server_info: dict[str, Any] | None = None) -> dict[str, Any]:
        """Build the full JSON state for the web UI."""
        with self._lock:
            session = self.load_session()
        raw = self._plan_raw()
        csv_path = self.root / CSV_REL
        csv_rec = read_recorded(csv_path)
        exp = expected_all(raw)
        shortlist_ids, hints, methods = load_remeasure(self.remeasure_path)
        shortlist_index = {rid: idx for idx, rid in enumerate(shortlist_ids)}
        earlier = self._get_earlier(methods)

        readings_out = []
        for r, s in readings_in_order():
            rec = csv_rec.get(r.id)
            markers, bbox = _serialize_markers(r.marker(raw))
            csv_measured = rec.is_measured if rec else False
            csv_skipped = rec.skipped if rec else False
            csv_needs_attention = rec.needs_attention if rec else False
            readings_out.append(
                {
                    "id": r.id,
                    "zone": r.zone,
                    "zone_nl": ZONES_NL[r.zone],
                    "priority": s.priority,
                    "unit": r.unit,
                    "signed": r.id in SIGNED_IDS,
                    "wat_nl": WAT[r.id],
                    "tip_nl": TIP.get(r.id, ""),
                    "tip_short_nl": tip_short(r.id),
                    "remeasure_hint": hints.get(r.id, ""),
                    "in_shortlist": r.id in shortlist_index,
                    "shortlist_order": shortlist_index.get(r.id),
                    "model_mm": round(exp[r.id], 1) if exp[r.id] is not None else None,
                    "csv_value": rec.value if rec else None,
                    "csv_date": rec.measured_on if rec else "",
                    "csv_note": rec.note if rec else "",
                    "csv_measured": csv_measured,
                    "csv_skipped": csv_skipped,
                    "csv_needs_attention": csv_needs_attention,
                    "needs_attention": (
                        r.id in shortlist_index
                        or csv_needs_attention
                        or (s.priority == "A" and not csv_measured and not csv_skipped)
                    ),
                    "earlier": earlier.get(r.id, ""),
                    "markers": markers,
                    "bbox": bbox,
                }
            )

        per_checks, cross_checks = compute_checks(exp, csv_rec, session.get("readings", {}))
        try:
            session_rel = self.session_path.relative_to(self.root).as_posix()
        except ValueError:
            session_rel = str(self.session_path)
        return {
            "server": server_info or {},
            "session_path": session_rel,
            "remeasure_ids": shortlist_ids,
            "zones": [{"id": z, "name_nl": ZONES_NL[z]} for z in ZONES_NL],
            "conventions_nl": CONVENTIES,
            "plan": plan_geometry(raw),
            "readings": readings_out,
            "csv_notes": read_csv_notes(csv_path),
            "session": session,
            "checks": {
                "per_reading": per_checks,
                "cross": cross_checks,
            },
        }

    def save_reading(self, rid: str, payload: dict[str, Any]) -> dict[str, Any]:
        if rid not in READINGS:
            raise ValueError(f"Unknown reading id: {rid}")
        raw_val = payload.get("value")
        value: float | None
        if raw_val is None or (isinstance(raw_val, str) and not raw_val.strip()):
            value = None
        else:
            try:
                value = float(str(raw_val).strip().replace(",", "."))
            except ValueError as exc:
                raise ValueError(f"Invalid number for {rid}: {raw_val!r}") from exc
            if math.isnan(value) or math.isinf(value):
                raise ValueError(f"Invalid number for {rid}: {raw_val!r}")

        method = str(payload.get("method") or "").strip().lower()
        if method not in ALLOWED_METHODS:
            raise ValueError(f"Unsupported method: {method!r}")
        note = str(payload.get("note") or "").strip()
        status = str(payload.get("status") or "").strip().lower()
        if status not in ALLOWED_STATUSES:
            raise ValueError(f"Unsupported status: {status!r}")
        if not status and value is not None:
            status = "done"

        with self._lock:
            session = self.load_session()
            if "measurer" in payload:
                session["measurer"] = str(payload.get("measurer") or "").strip()
            existing = session["readings"].get(rid, {})
            photos = list(existing.get("photos", []))
            history = list(existing.get("history", []))
            prev_val = existing.get("value")
            if prev_val is not None and prev_val != value:
                history.append(
                    {
                        "value": prev_val,
                        "method": existing.get("method", ""),
                        "note": existing.get("note", ""),
                        "updated_at": existing.get("updated_at", ""),
                    }
                )
            entry = {
                "value": value,
                "method": method,
                "note": note,
                "status": status,
                "photos": photos,
                "updated_at": now_iso(),
                "history": history[-10:],
            }
            session["readings"][rid] = entry
            self._write_session_unlocked(session)
            all_readings = dict(session["readings"])

        raw = self._plan_raw()
        per_checks, cross_checks = compute_checks(expected_all(raw), read_recorded(self.root / CSV_REL), all_readings)
        return {
            "id": rid,
            "entry": entry,
            "checks": {"per_reading": per_checks, "cross": cross_checks},
        }

    def delete_reading(self, rid: str) -> dict[str, Any]:
        if rid not in READINGS:
            raise ValueError(f"Unknown reading id: {rid}")
        with self._lock:
            session = self.load_session()
            session["readings"].pop(rid, None)
            self._write_session_unlocked(session)
            all_readings = dict(session["readings"])
        raw = self._plan_raw()
        per_checks, cross_checks = compute_checks(expected_all(raw), read_recorded(self.root / CSV_REL), all_readings)
        return {"id": rid, "checks": {"per_reading": per_checks, "cross": cross_checks}}

    def save_note(self, payload: dict[str, Any]) -> dict[str, Any]:
        nid = str(payload.get("id") or "").strip().upper()
        note = str(payload.get("note") or "").strip()
        title = str(payload.get("title") or "").strip()
        with self._lock:
            session = self.load_session()
            if not nid:
                # Auto-assign next free N-id above both CSV notes and session notes
                existing_nums = [
                    int(n["id"][1:]) for n in read_csv_notes(self.root / CSV_REL) if NOTE_ID_RE.match(n["id"])
                ]
                existing_nums += [int(k[1:]) for k in session["notes"] if NOTE_ID_RE.match(k)]
                nxt = max(existing_nums, default=0) + 1
                nid = f"N{nxt:02d}"
            elif not NOTE_ID_RE.match(nid):
                raise ValueError(f"Invalid note id: {nid!r}")
            existing = session["notes"].get(nid, {})
            entry = {
                "id": nid,
                "title": title or existing.get("title", ""),
                "note": note,
                "photos": list(existing.get("photos", [])),
                "updated_at": now_iso(),
            }
            session["notes"][nid] = entry
            self._write_session_unlocked(session)
        return entry

    def save_photo(
        self,
        item_id: str,
        raw_bytes: bytes,
        filename: str = "",
        content_type: str = "",
        caption: str = "",
    ) -> dict[str, Any]:
        is_reading = item_id in READINGS
        is_note = bool(NOTE_ID_RE.match(item_id))
        if not (is_reading or is_note):
            raise ValueError(f"Unknown item id for photo: {item_id!r}")
        if not raw_bytes:
            raise ValueError("Empty photo upload")
        if len(raw_bytes) > MAX_PHOTO_BYTES:
            raise ValueError(f"Photo exceeds {MAX_PHOTO_BYTES // (1024 * 1024)} MB limit")

        ext = Path(filename).suffix.lower() if filename else ""
        if ext not in ALLOWED_PHOTO_EXTS:
            base_ctype = content_type.split(";", 1)[0].strip().lower()
            ext = CTYPE_TO_EXT.get(base_ctype, "")
        if ext not in ALLOWED_PHOTO_EXTS:
            raise ValueError(f"Unsupported image type ({filename or content_type})")

        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_name = f"{item_id}_{stamp}_{secrets.token_hex(3)}{ext}"
        self.photos_dir.mkdir(parents=True, exist_ok=True)
        dest = (self.photos_dir / safe_name).resolve()
        if not dest.is_relative_to(self.photos_dir.resolve()):
            raise ValueError("Invalid photo destination")
        dest.write_bytes(raw_bytes)

        meta = {"file": safe_name, "caption": caption.strip(), "saved_at": now_iso()}
        with self._lock:
            session = self.load_session()
            bucket = session["readings"] if is_reading else session["notes"]
            entry = bucket.setdefault(
                item_id,
                {
                    "value": None,
                    "method": "",
                    "note": "",
                    "status": "",
                    "photos": [],
                    "updated_at": now_iso(),
                    "history": [],
                }
                if is_reading
                else {"id": item_id, "title": "", "note": "", "photos": [], "updated_at": now_iso()},
            )
            entry.setdefault("photos", []).append(meta)
            entry["updated_at"] = now_iso()
            self._write_session_unlocked(session)
        return meta

    def delete_photo(self, item_id: str, filename: str) -> bool:
        path = self.resolve_photo(filename)
        with self._lock:
            session = self.load_session()
            bucket = session["readings"] if item_id in READINGS else session["notes"]
            entry = bucket.get(item_id)
            if not entry:
                return False
            before = len(entry.get("photos", []))
            entry["photos"] = [p for p in entry.get("photos", []) if p.get("file") != filename]
            removed = len(entry["photos"]) < before
            if removed:
                entry["updated_at"] = now_iso()
                self._write_session_unlocked(session)
        if removed and path and path.is_file():
            path.unlink()
        return removed

    def resolve_photo(self, filename: str) -> Path | None:
        if not filename or "/" in filename or "\\" in filename or ".." in filename or not SAFE_PHOTO_RE.match(filename):
            return None
        if not self.photos_dir.is_dir():
            return None
        base = self.photos_dir.resolve()
        candidate = (base / filename).resolve()
        if candidate.is_relative_to(base) and candidate.suffix.lower() in ALLOWED_PHOTO_EXTS and candidate.is_file():
            return candidate
        return None

    def export_csv(self) -> str:
        """Render session readings and notes as a CSV ready to review against ``model/measurements.csv``."""
        with self._lock:
            session = self.load_session()
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "value_mm", "measured_on", "method", "status", "note", "photos"])
        for r, _s in readings_in_order():
            entry = session.get("readings", {}).get(r.id)
            if not entry:
                continue
            val = entry.get("value")
            val_str = "" if val is None else f"{val:g}"
            date_str = str(entry.get("updated_at") or "")[:10] or today_iso()
            photos_str = ";".join(p["file"] for p in entry.get("photos", []))
            w.writerow(
                [
                    r.id,
                    val_str,
                    date_str,
                    entry.get("method", ""),
                    entry.get("status", ""),
                    entry.get("note", ""),
                    photos_str,
                ]
            )
        for nid, entry in sorted(session.get("notes", {}).items()):
            date_str = str(entry.get("updated_at") or "")[:10] or today_iso()
            photos_str = ";".join(p["file"] for p in entry.get("photos", []))
            note_text = f"{entry.get('title')}: {entry.get('note')}".strip(": ")
            w.writerow([nid, "", date_str, "", "note", note_text, photos_str])
        return buf.getvalue()
