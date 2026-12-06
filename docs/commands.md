# Command reference

Every command in this repo, what it does, its flags, where the output goes and what to watch out for. Run everything
from the repo root. All outputs are generated into `derived/` (never hand-edit; paths come from `src/tirol/paths.py`).

**Source of truth** is `model/plan.json` (base) and `model/variants/<name>.json` (design variants). Everything
below reads those and writes `derived/`.

## Prerequisites

| Tool | Needed for | Install / note |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | everything (`uv run ...` creates the Python env) | `brew install uv` |
| Blender | 3D renders (`scripts/blender/run.py`, `tirol render-all`) | `brew install --cask blender`, or set `BLENDER_BIN=/path/to/Blender` |
| LibreCAD, FreeCAD | `tirol cad` / `render-all` (opt-in) | see [tools/cad.md](tools/cad.md) |
| Node.js (`npx`) | Pascal Editor (`tirol pascal --open`) | see [tools/pascal_editor.md](tools/pascal_editor.md) |
| Sweet Home 3D | hand-editing exported `.sh3d` | `brew install --cask sweet-home3d`, see [tools/sweet_home_3d.md](tools/sweet_home_3d.md) |
| tesseract (nld) | `scripts/ocr_documents.py` | `brew install tesseract tesseract-lang` |
| `GEMINI_API_KEY` | `tirol mood` only | put it in `.env` of the **main** checkout (worktrees share it) |

Coordinates: millimetres, origin = front-left inner corner of the living room, +x towards the party wall,
+y towards the garden.

## Common workflows

**Changed `model/plan.json` (base plan)**
```bash
uv run tirol all            # validate + room table + export geometry/DXF + plan PNG; then look at derived/current/plan/plan.png
```

**New or edited design variant** (see [design_workflow.md](design_workflow.md))
```bash
uv run tirol check-variant optie_5     # apply + validate + design checks -> derived/optie_5/report.md
uv run tirol render-variant optie_5    # + geometry.json, plan.png, compare.png, plan.dxf (2D only, fast)
```

**Need 3D pictures of a variant** (slow, queued; only when really needed)
```bash
uv run python scripts/blender/run.py --variant optie_5 --only birdseye --angles 0   # one shot; add --engine workbench for layout checks
```

**Before committing**
```bash
uv run tirol ci             # or: pre-commit run --all-files
```

**Site measurement came in**: add it to `model/measurements.csv`, then `uv run tirol apply-measurements --dry-run`,
then without `--dry-run`, then `uv run tirol all` (see [measurements.md](measurements.md)).

Rule of thumb: iterate in 2D (`tirol all`, `tirol render-variant`); use Blender only for what the change needs;
CAD, stylized (`--style`) and AI mood renders only when explicitly wanted.

## 1. Base plan: `uv run tirol <command>`

`tirol` with no argument = `tirol all`.

| Command | What it does | Output |
|---|---|---|
| `all` | `validate` + `rooms` + `export` + `render` | see below |
| `validate` | Check plan.json (geometry, openings, confidence tags); exit 1 on issues | stdout |
| `rooms` | Room table (area, bbox, ceiling height, confidence) + total net area and gross footprint | stdout |
| `export` | Write geometry and DXF | `derived/current/geometry.json`, `derived/current/plan/plan.dxf` |
| `render` | Matplotlib plan PNG | `derived/current/plan/plan.png` |
| `check-derived` | Verify `derived/` geometry, variant reports and schema are in sync with the sources (exit 1 if stale) | stdout |
| `ci` | Full local CI: hygiene, `ruff check`, `ruff format --check`, derived sync, `pytest -q`. Exit 1 on any failure | stdout |

`tirol ci` internals can be run alone via `python -m tirol.ci --hygiene [files]`, `--raw-data-guard` (blocks staged
changes to `data/`) and `--derived`.

## 2. Measurements

Details: [measurements.md](measurements.md), [measurement_plan.md](measurement_plan.md).

| Command | What it does |
|---|---|
| `apply-measurements [--csv PATH] [--dry-run] [--force]` | Apply `model/measurements.csv` (default) to `plan.json`: sets `confidence: measured_on_site`, `measured_by`, writes a log. `--dry-run` previews only. |
| `measurement-template [--force]` | Write an empty `measurements.csv`. Refuses if it exists; **`--force` wipes entered values**. |
| `measure-docs` | Regenerate measurement tables, the mapping and the A4 sheets (`docs/measurement_sheets/`). |

## 3. Design variants

Variants live in `model/variants/<name>.json` (format: `src/tirol/design/model.py`, checks: `checks*.py`).
Each gets its own folder `derived/<name>/`.

| Command | What it does | Output |
|---|---|---|
| `variants` | List `model/variants/*.json` | stdout |
| `check-variant <name>` | Apply the variant, validate, run design checks; exit 1 on errors | `derived/<name>/report.md` |
| `render-variant <name>` | `check-variant` + geometry, DXF and plan PNGs (2D, fast) | `derived/<name>/geometry.json`, `plan/{plan.png,compare.png,plan.dxf}`, `report.md` |
| `variant-all` | `render-variant` for every variant; prints OK/ERRORS per variant, exit 1 if any failed | as above |
| `variant-schema` | Rewrite `model/variants/variant.schema.json` | schema file |

Names `current` and anything starting with `_` are reserved (`current` = base plan, `_compare` = cross-variant sheets).
A variant name may also be a path to the `.json` (its stem is used).

## 4. Blender renders: `scripts/blender/run.py`

```bash
uv run python scripts/blender/run.py [run flags] [build flags]
```

Builds the 3D model and renders pictures from `geometry.json`. Needs Blender (looked up in `$BLENDER_BIN`, `blender` on
PATH, `/Applications/Blender.app`). Reference: [tools/blender.md](tools/blender.md).

**Outputs** (per plan, `derived/<name>/`, `<name>` = `current` or the variant):

| Path | Content |
|---|---|
| `model/model.blend`, `model/model.glb` | 3D model (gitignored) |
| `views/<style>/*.png` | main views (`birdseye`, `top_ortho`, `eye_level`, ...); `<style>` = `neutral` without `--style` |
| `views/<style>/eye/` | eye-level shots (e.g. `living_front`, `dining_to_shed`) |
| `views/<style>/angles/` | cut-away views around the floor (`--angles N`) |
| `views/<style>/overview.png` | contact sheet of all of the above, rebuilt after each successful render |
| `views/<style>/render_inputs.json` | input stamp used for skipping unchanged jobs |
| `_work/passes/<style>/` | conditioning passes (gitignored) |

**Run flags** (handled by `run.py`):

| Flag | Meaning |
|---|---|
| `--variant <name>` (repeatable) | First `tirol render-variant <name>`, then build + render into `derived/<name>/`. Without it: the base plan. |
| `--all-variants` | Same for every variant |
| `--refresh` | Run `tirol all` first (re-export base geometry) |
| `--skip-export` | Do not re-export geometry first (used by `render-all`) |
| `--force` | Render even if the input stamp says nothing changed |
| `--compare` | Also build a cross-style comparison sheet (`derived/_compare/`) |
| `--workers N` | Concurrent jobs (default 1; still limited by the render slots below) |

**Build flags** (passed through to `build_model.py`):

| Flag | Default | Meaning |
|---|---|---|
| `--only a,b` | all | Render only these shots (e.g. `eye/living_front,birdseye`) |
| `--angles N` | 4 | Cut-away angle views around the floor; `0` = none |
| `--engine eevee\|cycles\|workbench` | eevee | `workbench` = fast layout check; `cycles` = photoreal, slow |
| `--samples N` | 32 | EEVEE/Cycles samples |
| `--resolution WxH` | **960x640** | Eye-level resolution; bird's-eye/top scale proportionally. Keep the default unless asked. |
| `--device cpu\|auto\|gpu` | cpu | Cycles device |
| `--threads N` | 0 (auto) | CPU threads |
| `--no-render` | | Build and save `.blend`/`.glb` only (never skipped) |
| `--glb` / `--no-glb` | | Force / skip the `.glb` export |
| `--style <name\|path>` | none | Layer-1 stylized render, see section 5 |
| `--lighting morning\|afternoon\|overcast\|evening` | style's own | Override the style's lighting preset |
| `--passes` | | Also export pixel-aligned clay/depth/edge passes per eye camera (input for Layer 2; never skipped) |
| `--renders-subdir`, `--passes-dir`, `--blend-name`, `--model-subdir`, `--geometry`, `--out` | derived defaults | Output location overrides; rarely needed |

Examples:
```bash
uv run python scripts/blender/run.py --variant optie_2 --only eye/living_front --angles 0 --engine workbench
uv run python scripts/blender/run.py --no-render --engine workbench     # just rebuild .blend/.glb
```

### The shared render queue (important)

Renders are shared by Claude, Antigravity and every worktree on the machine:

- Every Blender job waits for a **machine-wide render slot**. `TIROL_RENDER_SLOTS=N` sets concurrent jobs (default 1);
  `TIROL_RENDER_LOCK_DIR` moves the slot files (default `<git common dir>/tirol-render/`, i.e. `.git/tirol-render/`).
  A waiting job prints `[queue] ... held by ...` naming the holder. **Never delete the slot files.**
- A job is **skipped** when its inputs (geometry.json, Blender scripts, assets, styles, arguments) match the
  `render_inputs.json` stamp in its views folder. `--force` overrides.
- Run Blender in the background, never start a second render to "speed it up", and don't re-render all variants
  from a worktree "to be safe". The full neutral refresh runs once on `main` after a merge.

## 5. Style rendering (two opt-in layers)

Full workflow: [style_workflow.md](style_workflow.md). Style profiles are `model/styles/<name>.json`
(`tirol_main`, `warm_minimal_playful`, `warm_oak_playful`, `eighties_eclectic`).
**Both layers are opt-in and costly; do not run them unless asked.**

| | Layer 1: stylized Blender render | Layer 2: AI mood render |
|---|---|---|
| Command | `scripts/blender/run.py --variant <v> --style <name>` | `uv run tirol mood <v>` |
| Engine | Blender (EEVEE/Cycles) with materials, palette, GLB furniture | Gemini image API ("Nano Banana") |
| Cost | local time, shared render queue | **paid**, hard cap |
| Input | geometry + style profile | the Layer-1 render `views/<style>/eye/<cam>.png` (geometry lock), reference boards, material samples, site photos |
| Output | `derived/<v>/views/<style>/` (+ `eye/`, `angles/`, `overview.png`) | `derived/<v>/views/<style>/mood/<cam>_mood.png` |

### Layer 1: `--style`

```bash
uv run python scripts/blender/run.py --variant optie_2 --style tirol_main                  # styled render
uv run python scripts/blender/run.py --variant optie_2 --style tirol_main --passes --only eye/living_to_kitchen   # prep for Layer 2
```
Optional CC0 furniture and HDRI (`uv run python scripts/fetch_assets.py`) make styled renders use real GLB meshes;
without them, procedural meshes are used.

### Layer 2: `tirol mood` (Gemini)

```bash
uv run tirol mood optie_2                         # dry run: lists jobs + estimated cost, generates nothing
uv run tirol mood optie_2 --cam living_front --yes   # actually call the paid API
uv run tirol mood --spend                         # show the spend ledger vs. the cap
```

| Flag | Default | Meaning |
|---|---|---|
| `<variant>` | | Variant name (required unless `--spend`) |
| `--cam a,b` | hero shots: `living_to_kitchen,living_front,dining_wide,dining_to_living` | Cameras |
| `--style <name>` | `tirol_main` | Style profile |
| `--model pro\|flash` | `pro` | Nano Banana Pro or Flash |
| `--size 1K\|2K\|4K` | `2K` | Output size |
| `--max-images N` | 4 | Refuse runs with more paid calls |
| `--yes` | off | **Required to spend money.** Without it, it is a dry run. |
| `--spend` | | Print the ledger and exit |

Caveats:
- **Budget cap**: `GEMINI_BUDGET_EUR` (default **EUR 20**). A call is refused if spent + worst-case estimate would
  exceed it. The ledger is `.tirol/gemini_spend.jsonl` in the **main** checkout (shared by all worktrees) and
  deliberately over-counts; check the real bill in Google AI Studio.
- Needs `GEMINI_API_KEY` in the main checkout's `.env`.
- Needs the Layer-1 render of that camera to exist first.

### Staleness check

```bash
uv run tirol style-status [<variant> ...] [--style <name>] [--max-age-hours 24]
```
Per variant: number and oldest age of Layer-1 and mood images and a recommended action. Run it before rerunning
any styled/mood render; if older than 24 h, still confirm before regenerating.

### Style helpers

| Command | What it does |
|---|---|
| `styles` | List `model/styles/*.json` |
| `style-validate <name>` | Validate a profile and warn about missing GLB assets |
| `style-palette <image_dir> [--name N] [--k 10]` | Extract a Lab pixel palette + moodboard PNG from inspiration images |
| `style-schema` | Rewrite `model/styles/style.schema.json` |

## 6. CAD and parallel renders (opt-in)

Reference: [tools/cad.md](tools/cad.md). **Do not run unless asked** (confirm first even for a full rerun).

```bash
uv run tirol cad [options]          # LibreCAD 2D (PDF/PNG/SVG) + FreeCAD 3D/BIM (.FCStd/.step/.ifc) in parallel
uv run tirol render-all [options]   # Matplotlib + DXF + Blender + LibreCAD + FreeCAD in parallel
uv run python scripts/render_all.py [options]   # same as render-all
```

| Option | Meaning |
|---|---|
| `current` / `base` | Include the base plan (default when nothing else is named) |
| `--variant <name>` (repeatable), `--all-variants`, `--all` | Targets: variants, every variant, base + every variant |
| `--only mpl,blender,librecad,freecad` / `--skip ...` | Select backends (`cad` defaults to librecad+freecad, `render-all` to all four) |
| `--workers N`, `--blender-workers N` | Parallelism (Blender stays 1 by default) |
| `--refresh` | Re-export geometry/DXF first |
| `--no-fallback`, `--strict` | Fail instead of falling back / fail on any backend problem |
| `--engine --angles --samples --style --lighting --device --threads --resolution --no-render --passes --glb --no-glb` | Passed on to Blender |

Outputs: `derived/<name>/plan/` (`cad_plan.pdf/png`, `freecad_plan.svg`, `plan.dxf`), `derived/<name>/model/`
(`.FCStd`, `.step`, `freecad_iso.svg`).

## 7. Hand-editing front-ends

### Sweet Home 3D: `tirol sh3d`
```bash
uv run tirol sh3d                 # base plan -> derived/current/model/current.sh3d
uv run tirol sh3d optie_2         # one variant -> derived/optie_2/model/optie_2.sh3d
uv run tirol sh3d --all           # base + every variant
```
Edits made in Sweet Home 3D are **not** read back (yet): they are lost on the next export. Details:
[tools/sweet_home_3d.md](tools/sweet_home_3d.md).

### Pascal Editor: `tirol pascal`
```bash
uv run tirol pascal [<variant> ...] [--all] [--open [--no-browser] | --pull]
```

| Form | What it does |
|---|---|
| `tirol pascal` | Export the base plan to `derived/current/pascal/scene.json` |
| `tirol pascal optie_1 optie_2` | Export those variants to `derived/<name>/pascal/scene.json` |
| `tirol pascal --all` | Base plan + every variant |
| `--open` | Export, start the local editor if it is not running, push the scene to it as project `tirol-<name>` (`_` becomes `-`, e.g. `tirol-optie-1`) through its scene API, and open `http://pascal.localhost:<port>/scene/tirol-<name>`. If the scene in the editor changed since the last push, the stored graph is first saved to `derived/<name>/pascal/edited/tirol-<name>-v<version>.json` (+ `latest.json`) so hand edits are not lost. Reload an already open tab afterwards. |
| `--open --no-browser` | Same, but do not open the browser |
| `--pull` | Save the editor's current graph of `tirol-<name>` to `derived/<name>/pascal/edited/` (+ `latest.json`) without exporting or pushing |

Caveats: `--open` and `--pull` need the `pascal` CLI or Node for `npx` (see the Node versions in the Pascal doc); the scene file can also be loaded by hand through the editor's
*Load Build* dialog. Edits are not yet imported back into variant JSON. Scene validation against Pascal's schemas:
`PASCAL_CORE_DIR=<dir>/node_modules/@pascal-app/core node scripts/pascal/validate_scene.mjs <scene.json>`.
Details: [tools/pascal_editor.md](tools/pascal_editor.md).

### Sketch pad: `scripts/build_sketch_pad.py`
```bash
uv run python scripts/build_sketch_pad.py [--out site_sketch]
```
Bundles the base plan and every variant (from `derived/*/geometry.json`) into an artifact folder (`plans.json` +
`index.html`) to publish as a claude.ai artifact, where you draw over a plan. Sketches are stored in plan mm.
Details: [tools/sketch_pad.md](tools/sketch_pad.md). Run `tirol all` / `variant-all` first so geometry is current.

## 8. Other scripts and tools

| Command | What it does | Notes |
|---|---|---|
| `uv run python scripts/fetch_assets.py [--force]` | Download the CC0 (Poly Haven) furniture models + HDRI listed in `assets/furniture/manifest.json` and pack them to `.glb` | Needs Blender and network; skips existing files; `--force` re-downloads |
| `uv run python scripts/make_people.py [man\|woman\|child]` | Regenerate MakeHuman scale figures `assets/people/*.glb` | Needs Blender and network; downloads MPFB + asset pack into git-ignored `.tools/` first time; no argument = all |
| `uv run python scripts/variant_discussion.py [name]` | Discussion sheets: owner sketch next to the Blender top-down render with matching numbered markers | Input `docs/figures/variant_discussion/markers.json` + `derived/<name>/views/neutral/top_ortho.png` (run Blender for the variant first); output `docs/figures/variant_discussion/<name>.png` |
| `uv run python scripts/ocr_documents.py` | OCR the 1985 document photos in Dutch (tesseract) | Reads `data/converted/originele_bouw_documenten/`, writes `data/converted/ocr/` (one markdown per page + combined) |
| `uv run python -m tirol.funda` | Re-extract room polygons from the Funda plan by colour segmentation | Funda plan is indicative only (about 94.35 px/m); output in `data/extracted/` |
| `python3 scripts/run_in_venv.py <tool> [args]` | Run a tool from the right `.venv`, also inside git worktrees (sets `PYTHONPATH` to this checkout) | e.g. `python3 scripts/run_in_venv.py ruff check src` |
| `uv run pytest -q` | Unit tests | also part of `tirol ci` |
| `pre-commit run --all-files` | All hooks: repo hygiene, raw-data guard, ruff lint + format, `tirol validate`, `tirol check-derived`, pytest | install once with `pre-commit install` |

## Where things end up

```
derived/
  current/            base plan (from model/plan.json)
  <variant>/          one folder per model/variants/<variant>.json
    geometry.json  report.md (variants)
    plan/             plan.png, compare.png, plan.dxf, cad_plan.pdf/png, freecad_plan.svg
    model/            model.blend/.glb, .FCStd/.step, <name>.sh3d   (3D files gitignored)
    pascal/           scene.json (+ edited/ with hand-edited graphs pulled from the editor)
    views/<style>/    renders; neutral = unstyled; <style>/mood/ = AI mood renders
    _work/            render passes (gitignored)
  _compare/           cross-variant sheets
```
