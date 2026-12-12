# Sketch pad (claude.ai artifact)

A private claude.ai page for drawing ideas over the exact-mm plan of the current situation and every design variant:
<https://claude.ai/artifact/CX8WzH5YSCQitKxPb59uz1> (slug `5d49788c-61e5-44fe-9764-57fd5b97d3fa`).

- Tabs: Current + one per `model/variants/*.json` (Option I…). Tools: pen, line (length readout, snaps to 15° and wall
  corners), rectangle (w × d readout), text label, eraser, pan/zoom (wheel, pinch, space-drag), undo/redo.
- Several named sketches per plan, each with a free-text "note for Claude".
- "All sketches" (every plan): **Copy all as JSON** (`{frame, sketches:[…]}` to paste into chat) and **Delete all**
  (tap twice; also removes them from the database, no undo).
- The local preview (`python3 -m http.server -d site_sketch`) has no database: sketches drawn there stay in that browser's local storage only. Draw on the claude.ai link.
- Storage: the artifact database, collection `sketches`, one document per sketch:
  `{id, plan, name, note, strokes:[{t: pen|line|rect|text, c: red|blue|green|pencil, w: mm, p: [[x,y],…], s?}], created, updated}`.
  Coordinates are **plan mm** (same frame as `plan.json`; rect `p` = two opposite corners). Claude reads them with the
  artifact `db_list` / `db_get` tools. Without a database connection the page falls back to the browser's local storage
  plus "Copy all as JSON".
- Each browser keeps a local copy and remembers which sketches it has seen in the database. A sketch drawn offline is
  uploaded on the next connect; one deleted elsewhere (in another browser or with `db_write`) is dropped from the local
  copy instead of being re-uploaded.
- Sketch lengths are read off a drawing: treat them as intent (`docs/design_workflow.md`), never as measurements.

## Rebuild after the plan or a variant changes

```bash
uv run tirol all && uv run tirol variant-all          # refresh derived/**/geometry.json
uv run python scripts/build_sketch_pad.py             # -> site_sketch/{index.html,plans.json}
```

Then republish `site_sketch/index.html` + `plans.json` to the same artifact (patch mode, keep the slug) and record it:
`uv run tirol dashboard --mark-published sketch_pad <new artifact version>` (commit `docs/tools/published.json`). The page source
is `src/tirol/sketch_pad/index.html`; existing sketches are kept (they live in the database, not in the page).
