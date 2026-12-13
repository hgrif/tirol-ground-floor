"""Shared Gemini spend ledger, locked budget reservations, .env loader, and secret redaction.

Every paid call (mood generation, masked/text edits, structure judge) reserves its worst-case EUR estimate under an
exclusive file lock on the main checkout's ``.tirol/gemini_spend.jsonl`` so parallel worktrees and subagents cannot
overshoot ``GEMINI_BUDGET_EUR``.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from tirol.paths import ROOT

DEFAULT_BUDGET_EUR = 20.0
RESERVATION_TTL_S = 600.0  # > HTTP_OPTIONS timeout (300s); prunes orphaned entries after a hard crash

# v1beta: the SDK sends interactions to v1 by default, masks are documented for v1beta. One attempt: a silent
# retry could be billed twice while the ledger sees one call.
HTTP_OPTIONS = {"api_version": "v1beta", "timeout": 300_000, "retry_options": {"attempts": 1}}


class BudgetExceeded(RuntimeError):
    pass


def main_checkout_root() -> Path:
    """Root of the main checkout (so worktrees share one .env and one spend ledger)."""
    try:
        common = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        return Path(common).parent
    except (OSError, subprocess.CalledProcessError):
        return ROOT


def _parse_dotenv_value(raw: str) -> str:
    """Parse a `.env` value: strip matching outer quotes and any inline `# comment` outside quotes."""
    val = raw.strip()
    if not val:
        return ""
    if val[0] in ("'", '"'):
        quote = val[0]
        i = 1
        chars: list[str] = []
        while i < len(val):
            ch = val[i]
            if quote == '"' and ch == "\\" and i + 1 < len(val) and val[i + 1] in ('"', "\\"):
                chars.append(val[i + 1])
                i += 2
                continue
            if ch == quote:
                rest = val[i + 1 :].strip()
                if not rest or rest.startswith("#"):
                    return "".join(chars)
                break
            chars.append(ch)
            i += 1
        # Unmatched/mismatched quotes (e.g. `"abc'`): keep quotes intact, still strip trailing ` # comment`.
        if " #" in val:
            val = val.split(" #", 1)[0].rstrip()
        return val
    if "#" in val:
        val = val.split("#", 1)[0].rstrip()
    return val


def load_dotenv(path: Path | None = None) -> dict[str, str]:
    """Minimal KEY=VALUE .env reader; values already in os.environ win."""
    path = path or (main_checkout_root() / ".env")
    found: dict[str, str] = {}
    if path.is_file():
        for raw in path.read_text().splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export") and len(line) > 6 and line[6].isspace():
                line = line[6:].lstrip()
            key, _, val = line.partition("=")
            key = key.strip()
            if not key:
                continue
            found[key] = _parse_dotenv_value(val)
    for k, v in found.items():
        os.environ.setdefault(k, v)
    return found


def scrub_secret(text: str, secret: str | None = None) -> str:
    """Redact API key values and `key=...` query params before persisting error messages."""
    out = text
    if secret:
        out = out.replace(secret, "[REDACTED]")
    out = re.sub(r"(?i)([?&]key=)[^&\s\"'<>]+", r"\1[REDACTED]", out)
    out = re.sub(r"(?i)(\bkey=)[^&\s\"'<>]+", r"\1[REDACTED]", out)
    return out


def ledger_path() -> Path:
    return main_checkout_root() / ".tirol" / "gemini_spend.jsonl"


def _ledger_lock_path(lp: Path) -> Path:
    return lp.with_name(lp.name + ".lock")


def _reservations_path(lp: Path) -> Path:
    return lp.with_name(lp.name + ".reservations.json")


@contextlib.contextmanager
def _ledger_lock(path: Path | None = None):
    lp = path or ledger_path()
    lp.parent.mkdir(parents=True, exist_ok=True)
    with _ledger_lock_path(lp).open("a+") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            yield lp
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _save_reservations_unlocked(lp: Path, reservations: dict[str, dict]) -> None:
    rp = _reservations_path(lp)
    if not reservations:
        rp.unlink(missing_ok=True)
        return
    rp.parent.mkdir(parents=True, exist_ok=True)
    tmp = rp.with_name(f".{rp.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    tmp.write_text(json.dumps(reservations))
    os.replace(tmp, rp)


def _load_reservations_unlocked(lp: Path) -> dict[str, dict]:
    rp = _reservations_path(lp)
    if not rp.is_file():
        return {}
    try:
        raw = json.loads(rp.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        print(f"warning: resetting corrupt reservations file {rp}: {exc}", file=sys.stderr)
        return {}
    if not isinstance(raw, dict):
        return {}
    now = time.time()
    live: dict[str, dict] = {}
    pruned = False
    for token, info in raw.items():
        if not isinstance(info, dict):
            pruned = True
            continue
        pid = info.get("pid")
        ts = info.get("time", 0.0)
        try:
            age = now - float(ts)
            pid_ok = isinstance(pid, int) and _pid_alive(pid)
        except (TypeError, ValueError):
            pruned = True
            continue
        if pid_ok and age <= RESERVATION_TTL_S:
            live[token] = info
        else:
            pruned = True
    if pruned:
        _save_reservations_unlocked(lp, live)
    return live


def _append_ledger_unlocked(entry: dict, lp: Path) -> None:
    lp.parent.mkdir(parents=True, exist_ok=True)
    with lp.open("a") as f:
        f.write(json.dumps(entry) + "\n")
        f.flush()


def read_ledger(path: Path | None = None) -> list[dict]:
    path = path or ledger_path()
    if not path.is_file():
        return []
    entries: list[dict] = []
    for lineno, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError as exc:
            print(f"warning: skipping corrupt ledger line {lineno} in {path}: {exc}", file=sys.stderr)
            continue
        if not isinstance(obj, dict):
            print(f"warning: skipping non-object ledger line {lineno} in {path}", file=sys.stderr)
            continue
        entries.append(obj)
    return entries


def spent_eur(path: Path | None = None) -> float:
    return round(sum(float(e.get("cost_eur") or 0.0) for e in read_ledger(path)), 4)


def reserved_eur(path: Path | None = None) -> float:
    lp = path or ledger_path()
    if not _reservations_path(lp).is_file():
        return 0.0
    with _ledger_lock(lp):
        reservations = _load_reservations_unlocked(lp)
        return round(sum(float(r.get("estimate_eur") or 0.0) for r in reservations.values()), 4)


def append_ledger(entry: dict, path: Path | None = None) -> None:
    with _ledger_lock(path) as lp:
        _append_ledger_unlocked(entry, lp)


def budget_eur() -> float:
    return float(os.environ.get("GEMINI_BUDGET_EUR", DEFAULT_BUDGET_EUR))


@dataclass
class BudgetReservation:
    """An active locked budget reservation reconciled atomically when committed or released on exit."""

    token: str
    estimate_eur: float
    cap_eur: float
    ledger: Path
    _settled: bool = False

    def commit(self, entry: dict) -> None:
        if self._settled:
            return
        with _ledger_lock(self.ledger) as lp:
            _append_ledger_unlocked(entry, lp)
            reservations = _load_reservations_unlocked(lp)
            if self.token in reservations:
                del reservations[self.token]
                _save_reservations_unlocked(lp, reservations)
            self._settled = True


@contextlib.contextmanager
def reserve_budget(
    estimate: float,
    *,
    budget: float | None = None,
    path: Path | None = None,
):
    """Reserve `estimate` EUR under an exclusive file lock before a paid API call.

    Releases the file lock while the network call runs, then atomically reconciles the ledger entry on `commit()`
    or cleans up the reservation in `finally` if the call aborts before committing.
    """
    cap = budget_eur() if budget is None else budget
    token = uuid.uuid4().hex
    with _ledger_lock(path) as lp:
        spent = spent_eur(lp)
        reservations = _load_reservations_unlocked(lp)
        reserved = round(sum(float(r.get("estimate_eur") or 0.0) for r in reservations.values()), 4)
        if spent + reserved + estimate > cap:
            res_note = f" + reserved €{reserved:.2f}" if reserved > 0 else ""
            raise BudgetExceeded(f"budget: spent €{spent:.2f}{res_note} + estimate €{estimate:.2f} > cap €{cap:.2f}")
        reservations[token] = {
            "pid": os.getpid(),
            "estimate_eur": round(float(estimate), 4),
            "time": time.time(),
        }
        _save_reservations_unlocked(lp, reservations)
    reservation = BudgetReservation(token=token, estimate_eur=estimate, cap_eur=cap, ledger=lp)
    try:
        yield reservation
    finally:
        if not reservation._settled:
            with _ledger_lock(lp):
                reservations = _load_reservations_unlocked(lp)
                if token in reservations:
                    del reservations[token]
                    _save_reservations_unlocked(lp, reservations)


def print_spend(path: Path | None = None) -> None:
    lp = path or ledger_path()
    entries = read_ledger(lp)
    cap, spent = budget_eur(), spent_eur(lp)
    print(f"ledger: {lp}")
    for e in entries[-15:]:
        flag = "ok " if e.get("ok") else "ERR"
        print(
            f"  {e.get('time', '?')}  {flag} {e.get('model', '?')!s:<24} {e.get('image_size', '')!s:<3} "
            f"{e.get('variant', '?')}/{e.get('camera', '?')!s:<18} €{float(e.get('cost_eur') or 0.0):.3f}"
        )
    print(f"spent €{spent:.2f} of €{cap:.2f} cap ({len(entries)} calls) — remaining €{cap - spent:.2f} (conservative)")
