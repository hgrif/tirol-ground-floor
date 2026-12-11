"""Fillable re-measure sheets for a subset of readings, with a Dutch hint per reading.

    uv run python scripts/remeasure_sheets.py docs/measurement_sessions/<date>/remeasure.json [out.pdf]

The JSON maps reading id -> hint (keys starting with "_" are ignored). Default output: remeasure_sheets.pdf next to it.
"""

import json
import sys
from pathlib import Path

from tirol.measure_sheet import write_blank_pdf
from tirol.measurements import READINGS
from tirol.plan import Plan

src = Path(sys.argv[1])
out = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_name("remeasure_sheets.pdf")
hints = {k: v for k, v in json.loads(src.read_text()).items() if not k.startswith("_")}
unknown = set(hints) - set(READINGS)
if unknown:
    sys.exit(f"unknown reading ids: {sorted(unknown)}")
write_blank_pdf(Plan.load().raw, out, only=set(hints), hints=hints)
print(f"{out}: {len(hints)} readings")
