---
name: design-variant
description: >-
  Create, update, validate, and render a ground-floor design variant in
  model/variants/<name>.json from an owner sketch or redesign brief. Use when
  translating a sketch into a variant, editing walls/openings/rooms/furniture
  in a variant, or checking clearances, drains, and structural notes.
---

# Design Variant Workflow

Turn an owner sketch or redesign idea into a data-driven variant (`model/variants/<name>.json`), check it in code, and verify it visually in 2D and 3D.

## Required reading

- Full specification and placement cheat sheet: [docs/design_workflow.md](../../../docs/design_workflow.md)
- Variant schema & data model: [src/tirol/design/model.py](../../../src/tirol/design/model.py)
- Furniture/fixture library & clearances: [src/tirol/design/library.py](../../../src/tirol/design/library.py)
- Owner sketch notes & open questions: [docs/knowledge/owner_sketches.md](../../../docs/knowledge/owner_sketches.md)

## Rules

1. **Read intent from sketches, never dimensions.** Every wall/room coordinate comes from `model/plan.json` and every item size from `src/tirol/design/library.py`. Record any conflicting sketch numbers in `assumptions` and `docs/measurements.md`, never in the variant geometry.
2. **Never edit `model/plan.json` for a design idea.** Express changes as removals/additions in `model/variants/<name>.json` (`name` must match filename).
3. **Compute item placements in code** against wall faces (`centre = face_point + inward_normal * (depth/2 + 10)`). Use `encloses` only when intentionally building around an existing wall/pier (e.g. the 1985 rear-wall pier `x 2600..3230`), keeping sinks/hobs off the enclosed section.
4. **Status:** owner designs use `status: "owner_sketch"` or `"draft"`. `status: "example"` (with `"EXAMPLE"` in the title) is reserved for illustrations that are not the owner's design.

## Steps

1. Inspect the sketch (if any) with `read_file` and capture the intent, open questions, and structural items.
2. Create or edit `model/variants/<name>.json` (keep only valid variant JSON files in `model/variants/`, aside from `variant.schema.json`).
3. Run checks and 2D renders:
   ```bash
   MPLCONFIGDIR=/tmp/matplotlib .venv/bin/tirol check-variant <name>
   MPLCONFIGDIR=/tmp/matplotlib .venv/bin/tirol render-variant <name>
   ```
4. Read `derived/<name>/report.md` and resolve every **error**; address or document every **warning** in `assumptions`. Structural findings stay documented for the structural engineer.
5. Visually inspect `derived/<name>/plan/plan.png` and `compare.png` with `read_file`.
6. Build **neutral** 3D renders (`960×640` default) if visual review is needed:
   ```bash
   MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py --variant <name>
   ```
   Inspect `derived/<name>/views/neutral/overview.png` (and `eye_level.png` / `top_ortho.png`) with `read_file`.
   - **Do NOT run CAD** (`tirol cad` / LibreCAD / FreeCAD) unless explicitly asked (and confirm first even on a "full rerun").
   - **Do NOT run stylized Layer-1 (`--style`) or Layer-2 AI mood renders** unless explicitly asked; if existing stylized renders are > 24 h old (check with `.venv/bin/tirol style-status <name>`), confirm with the user first before regenerating.
7. Verify the variant test suite passes:
   ```bash
   MPLCONFIGDIR=/tmp/matplotlib .venv/bin/pytest -q tests/test_variants.py
   ```
8. Update `docs/roadmap.md` if the variant step status changed.
