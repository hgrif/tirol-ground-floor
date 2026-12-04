# Sketch pad (claude.ai artifact)

A private claude.ai page for drawing ideas over the exact-mm plan of the current situation and every design variant:
<https://claude.ai/artifact/SA2ad1GZvEUSyAXS282noj> (slug `cbb72249-9050-44da-9265-b6cf23c90162`).

- Tabs: Current + one per `model/variants/*.json` (Option I…). Tools: pen, line (length readout, snaps to 15° and wall
  corners), rectangle (w × d readout), text label, eraser, pan/zoom (wheel, pinch, space-drag), undo/redo.
- Several named sketches per plan, each with a free-text "note for Claude".
- The local preview (`python3 -m http.server -d site_sketch`) has no database: sketches drawn there stay in that browser's local storage only. Draw on the claude.ai link.
- Storage: the artifact database, collection `sketches`, one document per sketch:
  `{id, plan, name, note, strokes:[{t: pen|line|rect|text, c: red|blue|green|pencil, w: mm, p: [[x,y],…], s?}], created, updated}`.
  Coordinates are **plan mm** (same frame as `plan.json`; rect `p` = two opposite corners). Claude reads them with the
  artifact `db_list` / `db_get` tools. Without a database connection the page falls back to the browser's local storage
  plus "Copy as JSON".
- Sketch lengths are read off a drawing: treat them as intent (`docs/design_workflow.md`), never as measurements.

## Rebuild after the plan or a variant changes

```bash
uv run tirol all && uv run tirol variant-all          # refresh model/derived/**/geometry.json
uv run python scripts/build_sketch_pad.py             # -> site_sketch/{index.html,plans.json}
```

Then republish `site_sketch/index.html` + `plans.json` to the same artifact (patch mode, keep the slug). The page source
is `src/tirol/sketch_pad/index.html`; existing sketches are kept (they live in the database, not in the page).
