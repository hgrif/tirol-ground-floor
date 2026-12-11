"""Fillable re-measure sheets for a subset of readings, with a Dutch hint per reading and the earlier readings
prefilled in the (editable) notitie box.

    uv run python scripts/remeasure_sheets.py docs/measurement_sessions/<date>/remeasure.json [out.pdf]

The JSON maps reading id -> hint; keys starting with "_" are settings: ``_methods`` = {date: instrument} (default
"rolmaat"). Earlier readings come from every committed version of model/measurements.csv plus the working copy.
Default output: remeasure_sheets.pdf next to the JSON.
"""

import csv
import io
import json
import subprocess
import sys
from pathlib import Path

from tirol.measure_sheet import write_blank_pdf
from tirol.measurements import READINGS
from tirol.plan import ROOT, Plan

CSV_REL = "model/measurements.csv"


def csv_versions() -> list[str]:
    """Text of every committed version of the CSV (oldest first) and the working copy."""
    shas = subprocess.check_output(["git", "log", "--format=%H", "--", CSV_REL], cwd=ROOT, text=True).split()
    texts = [subprocess.check_output(["git", "show", f"{s}:{CSV_REL}"], cwd=ROOT, text=True) for s in reversed(shas)]
    return [*texts, (ROOT / CSV_REL).read_text()]


def earlier_readings(methods: dict[str, str]) -> dict[str, str]:
    seen: dict[str, list[tuple[str, str]]] = {}
    for text in csv_versions():
        for row in csv.DictReader(io.StringIO(text)):
            val, date = (row.get("value_mm") or "").strip(), (row.get("measured_on") or "").strip()
            if val and (val, date) not in seen.setdefault(row["id"], []):
                seen[row["id"]].append((val, date))
    out = {}
    for rid, vals in seen.items():
        parts = []
        for val, date in sorted(vals, key=lambda vd: vd[1]):
            d = f" {int(date[8:10])}-{int(date[5:7])}" if len(date) == 10 else ""
            parts.append(f"{val} {methods.get(date, 'rolmaat')}{d}")
        out[rid] = "eerder: " + " · ".join(parts)
    return out


src = Path(sys.argv[1])
out = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_name("remeasure_sheets.pdf")
data = json.loads(src.read_text())
hints = {k: v for k, v in data.items() if not k.startswith("_")}
unknown = set(hints) - set(READINGS)
if unknown:
    sys.exit(f"unknown reading ids: {sorted(unknown)}")
notes = {k: v for k, v in earlier_readings(data.get("_methods", {})).items() if k in hints}
write_blank_pdf(Plan.load().raw, out, only=set(hints), hints=hints, notes=notes)
print(f"{out}: {len(hints)} readings, {len(notes)} with earlier readings in the notitie box")
