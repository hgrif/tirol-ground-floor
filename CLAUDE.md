# Tirol 104 — ground-floor redesign

Redesigning the ground floor (begane grond) of Tirol 104, Utrecht: a 1985 end-of-terrace house ("Woningtype B",
52 Premiekoop B woningen, Complex II, block D, Lunetten) with a ~1995 single-storey side/rear extension on a
slanted plot boundary. The renovation (incl. underfloor heating, heat pump) is planned for spring 2027.

**Language: English** for all docs, code, comments and chat, even if the user opens in Dutch (sources are Dutch; quote Dutch terms where useful).
**Exception:** on-site measurement instructions are **Dutch** (owner's request, less ambiguity): the A4 sheets, the
zone-table wording and §1–3 of `docs/measurement_plan.md` (text in `src/tirol/measurements_nl.py`).

## Roadmap
Steps, status and open branches: `docs/roadmap.md` — keep it updated when a step changes.

## Core principle
AI does **not** measure by eye. Every dimension lives in `model/plan.json` with a `confidence` tag and a source:
`measured_on_site` > `original_drawing` > `funda_indicative` (±5–10 cm) > `estimate`. Measure in code
(pixels, shapely), validate in code, render to check. See `docs/measurements.md`.

## Layout
- `model/products/<id>.json` — real products picked by the owner (source URL/article, listed vs estimated dims,
  3D model, view-tagged photos); mood renders attach the in-frame products' photos. `docs/tools/products.md`.
- `model/plan.json` — **source of truth** (mm; origin = front-left inner corner of the living room; +x towards the
  party wall, +y towards the garden). Walls are *face* paths + thickness + `grow` side (left/right of path direction).
- `derived/` — everything generated; don't hand-edit. One folder per plan: `current/` (base `plan.json`) and
  `<variant>/` (mirrors `model/variants/<variant>.json`), each with `geometry.json`, `report.md`, `plan/` (2D: plan.png,
  compare.png, plan.dxf, CAD PDF/SVG), `model/` (3D: .blend/.glb/.FCStd/.step, gitignored), `views/<style>/`
  (renders; `neutral` = unstyled) and `_work/` (render passes, gitignored); `_compare/` = cross-variant sheets.
  Paths come only from `src/tirol/paths.py`; variant names `current` and `_*` are reserved.
- `src/tirol/` — `plan.py` (load + geometry), `validate.py`, `export.py`, `render.py`, `funda.py` (pixel extraction from the Funda plan), `cli.py`,
  `pascal.py` (Pascal Editor export), `pascal_live.py` (push to / pull from the local editor), `pascal_pull.py` (pulled edits → `tirol op` commands), `pascal_shots.py` (+ `.js`: pictures from the local editor at the Blender cameras), `measurements.py` (site-measurement registry M01…), `apply_measurements.py`, `measure_sheet.py`, `measure_doc.py`, `fields.py`.
- `scripts/` — `ocr_documents.py` (tesseract nld), `blender/` (bpy build + render).
- `data/` — raw inputs (never modify): `originele_bouw_documenten/*.heic` (49 photos of the 1985 brochure/drawings),
  `funda_ground_floor.webp`, `uitbouw_documenten/` (1995 extension drawings, 5 sheets), `context/` (inspection, energy report, tracker, earlier sketches).
  `data/converted/` = JPG/PNG conversions, OCR text, extracted text of the context docs; `data/extracted/` = pixel/scale extractions (Funda, extension drawing).
- `docs/` — `roadmap.md`, `measurements.md`, `knowledge/` (structured facts with page citations), `sources/` (document catalogue), `research/`, `tools/`.

## Commands
Full user reference (every command and flag, Blender and style renders): `docs/commands.md`.
```bash
uv run tirol all          # validate + room table + export (geometry.json, DXF) + render PNG
uv run tirol validate
uv run tirol check-derived     # verify derived/ geometry, variant reports & schema are in sync
uv run tirol ci                # full local CI: hygiene, ruff lint/format, derived sync, pytest
pre-commit run --all-files     # run all pre-commit hooks (install once with `pre-commit install`)
uv run tirol apply-measurements [--dry-run]   # model/measurements.csv → plan.json (docs/measurement_plan.md)
uv run tirol measure-app [--status]           # local Wi-Fi web app for phone measurements -> docs/measurement_sessions/<date>/ (docs/tools/measure_app.md)
uv run tirol measure-docs      # regenerate measurement tables, mapping, A4 sheets (docs/measurement_sheets/)
uv run pytest -q
uv run python -m tirol.funda   # re-extract polygons from the Funda plan
uv run python scripts/blender/run.py   # build model/model.blend/.glb + views/neutral/ renders (needs Blender); also angles/
                                       # (4 cut-away views around the floor, --angles N, 0 = off) and overview.png (contact sheet)
uv run python scripts/fetch_assets.py  # (re)download CC0 furniture .glb + HDRI listed in assets/furniture/manifest.json
uv run python scripts/make_people.py   # (re)generate MakeHuman scale figures assets/people/*.glb (downloads MPFB into .tools/)
uv run tirol check-variant <name>      # design variant: apply + checks -> report.md
uv run tirol render-variant <name>     # + geometry.json, plan/{plan.png,compare.png,plan.dxf}
uv run tirol variant-all               # all variants in model/variants/
uv run tirol op show <name> | op <command> <name> …   # edit a variant / its parts by command (docs/tools/ops.md)
uv run tirol fit <op command …>        # fits / does not fit / insufficient evidence (+ next action)
uv run tirol lighting <name> | --all   # lighting & electrical plan model/lighting/<name>.json -> derived/<name>/lighting/ (docs/tools/lighting.md)
uv run tirol cost <name> | --all | --prices   # cost range per option: quantities x sourced prices in model/costs/ (docs/tools/cost.md)
uv run tirol parts | mix <v> --<slot> <part> | compare-slot <slot> --on <v>   # mix and match parts
uv run python scripts/blender/run.py --variant <name>   # Blender top/bird's-eye/eye-level renders of a variant
uv run python scripts/variant_discussion.py [name]      # sketch | render discussion sheets (docs/figures/variant_discussion/)
uv run tirol mood <name> [--cam a,b] [--yes]   # Layer-2 AI mood via Gemini (Pro 2K): dry run unless --yes;
                                                                   # €20 cap (GEMINI_BUDGET_EUR), `tirol mood --spend` = ledger
uv run tirol mood <name> --cam <c> --fix "…" | --add "…" [--box x0,y0,x1,y1|diff:N] [--ref photo|base] [--yes]   # repair one mood area / add decor (paid)
uv run tirol products [<name> | angles <id> | add-photo <id> <file|url> --view V]   # product registry model/products/ (docs/tools/products.md)
uv run tirol style-status [<name>]                     # check age (>24h) of styled & AI mood renders before rerunning
uv run tirol cad [--variant <name> | --all-variants | --all]        # LibreCAD 2D (PDF/PNG) + FreeCAD 3D/BIM in parallel (opt-in)
uv run tirol render-all [--variant <name> | --all-variants | --all] # Matplotlib + DXF + Blender + LibreCAD + FreeCAD in parallel
uv run python scripts/build_sketch_pad.py                           # sketch-pad artifact bundle: draw over any plan (docs/tools/sketch_pad.md)
uv run python scripts/build_share_view.py                          # site_share/: read-only 3D viewer + compressed GLBs of current/optie_1–3 (docs/tools/share_view.md)
uv run python scripts/build_mood_gallery.py                        # site_mood/: mood-render gallery page for the claude.ai artifact (docs/tools/mood_gallery.md)
uv run tirol renders sync|status|publish|gc   # shared render store: renders are local, shared between checkouts (docs/tools/render_store.md)
uv run tirol dashboard [--text]           # live page (localhost:8770): which renders, moods, models, published pages are current or behind
                                          # after publishing a page: --mark-published mood_gallery|sketch_pad|furniture_catalog <version> (docs/tools/dashboard.md)
uv run tirol share-view-status            # is the published 3D viewer behind the Blender models? (--mark-published <v> after a publish)
uv run tirol pascal [<variant> ... | --all] [--open | --pull]      # Pascal Editor scene JSON; --open = push + open in the local editor (docs/tools/pascal_editor.md)
uv run tirol pascal <variant> --pull [--apply]                    # editor edits -> `tirol op` commands (dry run); --apply runs them
uv run --group shots tirol pascal <variant> [--open] --shots [--only a,b]   # Playwright pictures from the local editor -> views/pascal/
```

## Design variants
`model/variants/<name>.json` = base plan.json + changes as data (walls/openings/rooms removed/added/modified,
furniture from `src/tirol/design/library.py`). Format: `src/tirol/design/model.py`; checks: `checks*.py`.
optie_1–3 are **recipes**: `"parts": {slot: part}` picking `model/parts/<slot>/<part>.json` (+ optional `tweaks`);
history in `docs/variant_history/`. Edit them with `uv run tirol op …` (edits the owning part, re-runs the checks;
a shared part reaches every variant using it) rather than by hand; judge placements with `uv run tirol fit …`
(skills `kitchen-fit`, `clearance-fit`, `place-appliance`). Reference: `docs/tools/ops.md`.
Sketch → variant workflow: `docs/design_workflow.md` (read intent from sketches, never dimensions).
Lighting & electrical plans live **next to** a variant in `model/lighting/<variant>.json` (fittings, switching groups,
switches, sockets, circuits; not a furniture slot; Pascal ignores them, Blender draws the fittings); `tirol lighting <name>` checks them
and draws `derived/<name>/lighting/`. Reference: `docs/tools/lighting.md`.
Render dressing (art, curtains, plants) is the optional `decor` slot; the lighting plan's fittings are drawn in Blender
from geometry.json. Deterministic, no AI: `docs/tools/decor.md`. **Decor trials** (`model/trials/`, `scripts/blender/render_trial.py`,
`derived/_trials/`) try a board idea on top of an option without changing it: `docs/tools/decor_trials.md`.

## Key facts
- Original house: inner 5200 × 8400 mm, facades 250, party wall 200, floor-to-floor 2700 (1985 drawing, p.16/p.15).
- Funda plan calibrated at 94.35 px/m and consistent with the 1985 drawing at the scale level; local positions indicative.
- Ceiling heights (Funda): house 2.45 m, extension 2.35 m, rear cupboard 2.12 m.
- Terms: **1985 rear wall** (`W_rear_orig`, y 8400–8650) = the original house's rear facade, an interior wall since the
  extension; two openings + pier x 2600–3230. Not the **extension rear glazing** (garden side, slanted/faceted).
- Open discrepancies + site-measurement checklist: `docs/measurements.md` §5–6.

## Working rules
- Change geometry only in `plan.json`, then run `uv run tirol all` and look at the PNG.
- Site measurements go into `model/measurements.csv` and are applied with `uv run tirol apply-measurements` (sets
  `measured_on_site`, `measured_by`, log). Hand edits: set `confidence: measured_on_site` and note the date.
- Structural changes (end wall, party wall, pier in the 1985 rear wall, lintels) need a structural engineer.
- Original photos have EXIF orientation: use `magick … -auto-orient` when cropping.
- **Render rule (owner, 2026-12-08):** after a change to a plan/variant, **always** render its plan view and bird's-eye
  in Blender, without asking: `uv run python scripts/blender/run.py --variant <name> --only top_ortho,birdseye --angles 0`
  (base plan: `scripts/blender/run.py --only top_ortho,birdseye --angles 0`), in the background, only for the plans
  whose inputs changed (unchanged inputs are skipped anyway). **Every other render asks first**: eye-level cameras, angles,
  full refreshes, other variants, CAD, styled and AI mood renders.
- Render limits: Blender defaults to `960×640`; do not run CAD (`tirol cad`/LibreCAD/FreeCAD) unless asked (confirm first even on a full rerun); do not run stylized Layer-1 (`--style`) or Layer-2 AI mood renders unless asked (if `tirol style-status` shows > 24 h old, still confirm with the user first).
  **Renders after a change = `--style tirol_main`** (owner 2026-12-08), not neutral: `scripts/blender/run.py --variant <v> --style tirol_main --only <cams> --angles 0`; other styles still only when asked. The share view uses the tirol_main GLBs (`--style tirol_main --glb --no-render`, `docs/tools/share_view.md`).
- **Renders are not in git** (owner 2026-12-19: the history had grown to 6 GB and broke pushes): `derived/*/views/**` and
  `derived/_trials/*/*.png` are gitignored and were removed from the history. Never commit them (no `git add -f`).
  AI mood renders (`views/<style>/mood/`, paid) stay tracked. 2D plan output (`plan/`, `geometry.json`, `report.md`) too.
  Every checkout shares renders via one store per machine (`<git common dir>/tirol-renders/`): `run.py` copies a
  matching render in instead of rendering and publishes new ones; readers and the dashboard sync first. Get the
  others' renders with `uv run tirol renders sync` (hooks do it on checkout/merge after `pre-commit install`).
  Details: `docs/tools/render_store.md`.
- **Renders are shared and queued** (Claude, Antigravity and every worktree): `scripts/blender/run.py` waits for a
  machine-wide render slot (`TIROL_RENDER_SLOTS`, default 1) and skips a job whose inputs match the
  `render_inputs.json` stamp in its views folder (`--force` renders anyway). So:
  - While iterating in a worktree, check with 2D first (`tirol all` / `tirol render-variant <name>` → plan PNG). Only
    render in Blender what the change needs: one variant, `--only <cam,…>`, `--angles 0`; `--engine workbench` for
    pure layout checks.
  - Don't re-render all variants/cameras from a worktree "to be safe"; the full neutral refresh runs once, on `main`
    after the merge (unchanged inputs are skipped anyway), and only when the user asked for renders (the plan view +
    bird's-eye of changed plans are the standing exception above).
  - Run Blender in the background (it may sit in the queue; `[queue] … held by …` names the other job) and do other
    work meanwhile; never start a second render to "speed it up". Never delete the slot files in `.git/tirol-render/`.
- Do implementation work in git worktrees (not directly on `main` in the main checkout) and merge back when done.
- **Subagents: standing explicit request, weighed against token cost.** The user explicitly authorises, in every session,
  using the Agent tool (subagents) without a per-message request, *when it pays off*. Each subagent starts cold and
  re-reads context, so weigh complexity vs. tokens:
  - **Spawn** when there are ≥2 independent, sizeable pieces (e.g. transcribing several documents, Blender renders or
    `check-variant` across several variants, summarising multiple context docs, a codebase-wide search whose file dumps
    you don't need), or when a long-running job should run in the background while you continue.
  - **Stay inline** for small or sequential work: a single variant edit → `tirol all` → look at the PNG, one-file fixes,
    anything a handful of tool calls settles, or steps that depend on each other's results.
  - Prefer cheaper models (`model: "sonnet"`/`"haiku"`) for mechanical subagent work (transcription, search, summaries);
    keep the main model for design judgement. Give subagents a tight brief so they don't re-derive known context.
  - Multi-agent Workflow runs still need an explicit ask in the message ("use a workflow" / "ultracode").
