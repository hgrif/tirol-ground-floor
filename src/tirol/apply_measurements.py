"""Apply site readings from ``model/measurements.csv`` to ``model/plan.json`` — traceably.

``uv run tirol apply-measurements [--csv PATH] [--dry-run] [--force]``

For every reading with a value:
- the spec it belongs to recomputes its target field(s) (see ``tirol.measurements``);
- every element whose fields were set gets ``measured_by`` ({reading id: date}) and a ``source`` suffix
  ``| site: M07 2027-03-14, …``; its ``confidence`` becomes ``measured_on_site`` once *all* fields that the registry
  can measure on that element are measured (otherwise it keeps its old confidence and is listed as partial);
- ``meta.measurement_log`` records per reading the value, date, note and the field changes (old → new);
- rows whose id starts with ``N`` (free notes: radiators, sockets, …) go to ``meta.site_notes``.

Then the plan is validated; plan.json is only written when validation passes (or ``--force``).
"""

from __future__ import annotations

import copy
import csv
import datetime as dt
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from tirol.fields import element, get
from tirol.measurements import (
    READINGS,
    SPECS,
    Check,
    Coord,
    MeasurementError,
    PointFixture,
    RectFixture,
    expected_all,
    readings_in_order,
)
from tirol.plan import PLAN_PATH, ROOT, Plan
from tirol.validate import validate

CSV_PATH = ROOT / "model/measurements.csv"
CSV_COLUMNS = ["id", "description", "value_mm", "measured_on", "note"]
SUSPICIOUS_MM = 150  # reading vs model difference that probably means a misread (or a real Funda error: check!)
MAX_PASSES = 12


@dataclass
class Row:
    id: str
    value: float
    measured_on: str
    note: str = ""
    description: str = ""


@dataclass
class Result:
    raw: dict
    changes: dict[str, tuple] = field(default_factory=dict)  # ref -> (old, new)
    touched: dict[str, set[str]] = field(default_factory=dict)  # spec key -> refs
    checks: list[tuple[str, float, float]] = field(default_factory=list)  # (id, reading, model)
    warnings: list[str] = field(default_factory=list)
    partial: list[str] = field(default_factory=list)
    complete: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------------------------------------------
def write_template(path: Path = CSV_PATH, raw: dict | None = None, force: bool = False) -> bool:
    if path.exists() and not force:
        return False
    raw = raw or Plan.load().raw
    exp = expected_all(raw)
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(CSV_COLUMNS)
        for r, s in readings_in_order():
            model = "" if exp[r.id] is None else f" (model ≈ {exp[r.id]:.0f})"
            unit = "" if r.unit == "mm" else f" [{r.unit}]"
            w.writerow([r.id, f"[{r.zone}/{s.priority}] {r.what}{unit}{model}", "", "", ""])
        w.writerow(["N01", "Free note (radiator / socket / pipe …): describe position in the note column", "", "", ""])
    return True


def read_csv(path: Path = CSV_PATH) -> tuple[dict[str, Row], list[Row]]:
    readings: dict[str, Row] = {}
    notes: list[Row] = []
    today = dt.date.today().isoformat()
    with path.open(newline="") as fh:
        for line in csv.DictReader(fh):
            rid = (line.get("id") or "").strip()
            val = (line.get("value_mm") or "").strip().replace(",", ".")
            note = (line.get("note") or "").strip()
            if not rid or (not val and not (rid.startswith("N") and note)):
                continue
            row = Row(
                rid,
                float(val) if val else float("nan"),
                (line.get("measured_on") or "").strip() or today,
                note,
                (line.get("description") or "").strip(),
            )
            if rid.startswith("N"):
                notes.append(row)
            elif rid not in READINGS:
                raise MeasurementError(f"unknown measurement id {rid!r} in {path.name}")
            else:
                readings[rid] = row
    return readings, notes


# ---------------------------------------------------------------------------------------------------------------
def run_specs(raw: dict, vals: dict[str, float]) -> tuple[dict[str, set[str]], list[str]]:
    """Apply all specs repeatedly until the plan stops changing (resolves chains between specs)."""
    for _ in range(MAX_PASSES):
        before = json.dumps(raw, sort_keys=True)
        touched: dict[str, set[str]] = {}
        warnings: list[str] = []
        for s in SPECS:
            r = s.apply(raw, vals)
            if r.touched:
                touched[s.key] = r.touched
            if r.warnings:
                warnings.extend(r.warnings)
        if json.dumps(raw, sort_keys=True) == before:
            return touched, warnings
    raise MeasurementError("measurements did not converge — conflicting readings?")


def _probe_vals(raw: dict) -> dict[str, float]:
    vals = {k: (v if v is not None else 1.0) for k, v in expected_all(raw).items()}
    vals.update({k: 600.0 for k in ("M17", "M18", "M19", "M20")})
    vals.update({"M48": 2800.0, "M49": 70.0, "M50": 110.0})
    return vals


def _probe(raw: dict) -> tuple[dict, dict[str, set[str]]]:
    """Dry run with the model's own expected readings (placeholders where the model has no value yet)."""
    probe = copy.deepcopy(raw)
    vals = _probe_vals(probe)
    touched, _ = run_specs(probe, vals)
    return probe, touched


def _coverage_from(touched: dict[str, set[str]]) -> dict[str, set[str]]:
    by_el: dict[str, set[str]] = {}
    for refs in touched.values():
        for ref in refs:
            by_el.setdefault(ref.split(":")[0], set()).add(ref)
    return by_el


def coverage(raw: dict) -> dict[str, set[str]]:
    """Per element: every field the registry can measure."""
    return _coverage_from(_probe(raw)[1])


def mapping(raw: dict) -> dict[str, list[str]]:
    """Measurement spec key → plan.json fields it determines (for docs/measurement_mapping.md)."""
    touched = _probe(raw)[1]
    return {s.key: sorted(touched.get(s.key, set())) for s in SPECS}


def _flatten(raw: dict, refs: set[str]) -> dict[str, object]:
    return {r: copy.deepcopy(get(raw, r, None)) for r in refs}


def apply(raw: dict, rows: dict[str, Row], notes: list[Row] | None = None) -> Result:
    raw = copy.deepcopy(raw)
    res = Result(raw)
    vals = {k: r.value for k, r in rows.items()}

    # 1. plausibility against the current model
    exp = expected_all(raw)
    for rid, v in vals.items():
        e = exp.get(rid)
        if e is not None and READINGS[rid][0].unit == "mm" and abs(v - e) > SUSPICIOUS_MM:
            res.warnings.append(f"{rid}: reading {v:.0f} differs {v - e:+.0f} mm from the model ({e:.0f}) — misread?")

    probe_vals = _probe_vals(raw)
    probe_touched, _ = run_specs(copy.deepcopy(raw), probe_vals)
    cover = _coverage_from(probe_touched)
    before = copy.deepcopy(raw)

    # 2. geometry
    touched, spec_warnings = run_specs(raw, vals)
    res.touched = touched
    res.warnings.extend(spec_warnings)
    all_refs = set().union(*touched.values()) if touched else set()
    old, new = _flatten(before, all_refs), _flatten(raw, all_refs)
    res.changes = {r: (old[r], new[r]) for r in sorted(all_refs) if old[r] != new[r]}

    # 3. traceability per element
    spec_of = {s.key: s for s in SPECS}
    per_el: dict[str, dict[str, str]] = {}
    per_ref: dict[str, dict[str, str]] = {}
    fields_el: dict[str, set[str]] = {}
    for key, refs in touched.items():
        used = [i for i in spec_of[key].ids if i in rows]
        for ref in refs:
            eid = ref.split(":")[0]
            fields_el.setdefault(eid, set()).add(ref)
            for i in used:
                per_el.setdefault(eid, {})[i] = rows[i].measured_on
                per_ref.setdefault(ref, {})[i] = rows[i].measured_on
    for eid, ids in per_el.items():
        el = element(raw, eid)
        if eid in ("levels", "meta"):
            for ref in sorted(fields_el.get(eid, set())):
                field_name = ref.split(":", 1)[1]
                r_ids = per_ref.get(ref, ids)
                el[f"{field_name}_source"] = "site: " + ", ".join(f"{i} {d}" for i, d in sorted(r_ids.items()))
            continue
        mb = dict(el.get("measured_by", {}))
        mb.update(ids)
        el["measured_by"] = dict(sorted(mb.items(), key=lambda kv: int("".join(c for c in kv[0] if c.isdigit()))))
        base = re.sub(r"(^| \| )site: .*$", "", el.get("source") or "")
        el["source"] = (
            (base + " | " if base else "") + "site: " + ", ".join(f"{i} {d}" for i, d in el["measured_by"].items())
        )
        # Union of fields covered in this pass + fields covered by prior sessions in el["measured_by"].
        covered_el = set(fields_el.get(eid, set()))
        seen_specs: set[str] = set()
        for rid in el["measured_by"]:
            if rid not in READINGS:
                continue
            spec = READINGS[rid][1]
            if spec.key in seen_specs:
                continue
            seen_specs.add(spec.key)
            if isinstance(spec, Coord):
                spec_refs = probe_touched.get(spec.key, set())
            elif isinstance(spec, (RectFixture, PointFixture)):
                spec_refs = (
                    probe_touched.get(spec.key, set()) if all(i in el["measured_by"] for i in spec.ids) else set()
                )
            else:
                sub_vals = {i: probe_vals[i] for i in el["measured_by"] if i in probe_vals}
                spec_refs = spec.apply(copy.deepcopy(before), sub_vals).touched if sub_vals else set()
            covered_el |= {ref for ref in spec_refs if ref.split(":")[0] == eid}
        prior = el.get("confidence_before_site", el.get("confidence", ""))
        if (cover.get(eid, set()) - covered_el) and el.get("confidence") != "measured_on_site":
            el["confidence_before_site"] = prior
            res.partial.append(eid)
        else:
            if prior and prior != "measured_on_site":
                el["confidence_before_site"] = prior
            el["confidence"] = "measured_on_site"
            res.complete.append(eid)

    # 4. checks (diagonals)
    exp_after = expected_all(raw)
    for s in SPECS:
        if isinstance(s, Check) and s.key in vals:
            res.checks.append((s.key, vals[s.key], exp_after[s.key]))

    # 5. log
    meta = raw.setdefault("meta", {})
    log = {e["id"]: e for e in meta.get("measurement_log", [])}
    for key, refs in touched.items():
        for i in spec_of[key].ids:
            if i in rows:
                prev = log.get(i)
                new_fields = {r: list(res.changes[r]) for r in sorted(refs) if r in res.changes}
                if (
                    not new_fields
                    and prev is not None
                    and prev.get("value_mm") == rows[i].value
                    and prev.get("measured_on") == rows[i].measured_on
                    and "fields" in prev
                ):
                    new_fields = prev["fields"]
                log[i] = {
                    "id": i,
                    "value_mm": rows[i].value,
                    "measured_on": rows[i].measured_on,
                    "note": rows[i].note,
                    "fields": new_fields,
                }
    for c in res.checks:
        r = rows[c[0]]
        log[c[0]] = {
            "id": c[0],
            "value_mm": r.value,
            "measured_on": r.measured_on,
            "note": r.note,
            "check_model_mm": round(c[2], 1),
            "residual_mm": round(c[1] - c[2], 1),
        }
    if log:
        meta["measurement_log"] = sorted(log.values(), key=lambda e: int("".join(ch for ch in e["id"] if ch.isdigit())))
    if notes:
        sn = {n["id"]: n for n in meta.get("site_notes", [])}
        for n in notes:
            sn[n.id] = {
                "id": n.id,
                "description": n.description,
                "value_mm": None if n.value != n.value else n.value,
                "measured_on": n.measured_on,
                "note": n.note,
            }
        meta["site_notes"] = list(sn.values())
    return res


def save_plan(raw: dict, path: Path = PLAN_PATH) -> None:
    Path(path).write_text(json.dumps(raw, indent=1, ensure_ascii=False))


def main(argv: list[str]) -> None:
    csv_path = CSV_PATH
    if "--csv" in argv:
        csv_path = Path(argv[argv.index("--csv") + 1])
    dry, force = "--dry-run" in argv, "--force" in argv
    rows, notes = read_csv(csv_path)
    if not rows and not notes:
        print(f"apply-measurements: no values in {csv_path} — nothing to do")
        return
    plan = Plan.load()
    res = apply(plan.raw, rows, notes)
    print(f"apply-measurements: {len(rows)} readings, {len(notes)} notes, {len(res.changes)} field changes")
    for ref, (o, n) in res.changes.items():
        print(f"  {ref}: {o} → {n}")
    for rid, v, m in res.checks:
        flag = "  <-- check!" if abs(v - m) > 15 else ""
        print(f"  check {rid}: measured {v:.0f}, model {m:.0f}, residual {v - m:+.0f} mm{flag}")
    for w in res.warnings:
        print(f"  WARNING {w}")
    if res.complete:
        print("  fully measured:", ", ".join(sorted(set(res.complete))))
    if res.partial:
        print("  partly measured:", ", ".join(sorted(set(res.partial))))
    issues = validate(Plan(res.raw))
    print("validate:", "OK" if not issues else "\n  " + "\n  ".join(issues))
    if dry:
        print("dry run: plan.json not written")
        return
    if issues and not force:
        print("plan.json NOT written (validation failed; fix readings or use --force)")
        raise SystemExit(1)
    save_plan(res.raw)
    print("plan.json updated — now run `uv run tirol all` and look at the PNG")


if __name__ == "__main__":
    main(sys.argv[1:])
