---
name: apply-measurements
description: >-
  Record on-site measurements (M01-M108) into model/measurements.csv, apply
  them to model/plan.json, regenerate derived geometry/plans/measurement sheets,
  and update discrepancy trackers. Use whenever the user provides new tape or
  LiDAR site readings for Tirol 104.
---

# Apply Site Measurements Workflow

Promote `funda_indicative` / `estimate` dimensions in `model/plan.json` to `measured_on_site` through the registry pipeline.

## References

- Measurement plan & IDs (`M01`–`M108`): [docs/measurement_plan.md](../../../docs/measurement_plan.md)
- Measurement mapping to `plan.json`: [docs/measurement_mapping.md](../../../docs/measurement_mapping.md)
- Discrepancies & open questions: [docs/measurements.md](../../../docs/measurements.md) and [docs/validation_todo.md](../../../docs/validation_todo.md)
- Registry & applier code: [src/tirol/measurements.py](../../../src/tirol/measurements.py), [src/tirol/apply_measurements.py](../../../src/tirol/apply_measurements.py)

## Steps

1. Enter new readings (in mm) into `model/measurements.csv` with date, `measured_by`, and any notes on anomalies or diagonal cross-checks.
2. Dry-run first to inspect what will change in `model/plan.json` and check for discrepancies:
   ```bash
   MPLCONFIGDIR=/tmp/matplotlib .venv/bin/tirol apply-measurements --dry-run
   ```
3. Apply the measurements and rebuild all derived outputs:
   ```bash
   MPLCONFIGDIR=/tmp/matplotlib .venv/bin/tirol apply-measurements
   MPLCONFIGDIR=/tmp/matplotlib .venv/bin/tirol all
   MPLCONFIGDIR=/tmp/matplotlib .venv/bin/tirol measure-docs
   ```
4. Re-check all design variants against the updated base plan:
   ```bash
   MPLCONFIGDIR=/tmp/matplotlib .venv/bin/tirol variant-all
   ```
5. Visually inspect `model/derived/ground_floor_plan.png` with `read_file` to verify geometry and labels.
6. Run the full test suite:
   ```bash
   MPLCONFIGDIR=/tmp/matplotlib .venv/bin/pytest -q
   ```
7. Update `docs/measurements.md`, `docs/validation_todo.md`, and `docs/roadmap.md` with newly resolved items and any newly uncovered discrepancies (if a hand edit to `plan.json` is unavoidable, set `confidence: "measured_on_site"` and note the date).
