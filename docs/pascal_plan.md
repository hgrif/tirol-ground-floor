# Plan: moving day-to-day design work into Pascal

Status: phases 1, 2, 2b, 3, 4 (2026-12-07) and 5 (2026-12-08) done. Background:
- [research/pascal_vs_blender/README.md](research/pascal_vs_blender/README.md) (side-by-side test of `optie_2`);
- [tools/pascal_editor.md](tools/pascal_editor.md) (current export and push);
- the architecture review of 2026-12-07 (step B is done: one shared kitchen model in `src/tirol/design/kitchen.py`).

## Why

Making a new variant costs many tokens: the agent reads and rewrites variant JSON files of 750–1070 lines. "Add a
fridge" or "move a wall" is not obvious. The local Pascal editor lets the owner do those edits by dragging,
painting and looking in 3D, at no token cost. On a fixed camera its geometry matches Blender (see the research page).

## What stays where

| Concern | Lives in | Why |
|---|---|---|
| Measured base: walls, openings, rooms, heights, each with a `confidence` tag and source | `model/plan.json` + `model/measurements.csv` | Pascal has no confidence or source per value. Site measurements are applied here (`tirol apply-measurements`). |
| Design variants: what changes per option | `model/variants/<name>.json` (git) | Readable diffs, can be replayed on a corrected base, reviewed per commit. Pascal stores scenes in a local SQLite file. |
| Design checks: walkways, clearances, work triangle, drains, structure, underfloor heating | `src/tirol/design/checks*.py` → `report.md` | Pascal's own checks (collisions, `verify_scene`) are far narrower. |
| Kitchen layout: modules, appliances, back rows | `src/tirol/design/kitchen.py` → `geometry.json` | One model that every exporter draws from. |
| **Hand editing**: moving furniture, a wall, a cabinet; trying a layout | **Pascal (local)** | Interactive, instant, no tokens. |
| **Quick looks**: layout and sightlines, rough light and mood | **Pascal (local)** | Real-time 3D with a sun and sky. Good enough to judge a layout. |
| **Finishes**: wall colours, floor, cabinet fronts | **Pascal (paint)**, pulled back into `model/styles/` | Painting is far quicker than editing style JSON. |
| Own furniture (Fat Joe sofa, Luca chairs, organic table) | `assets/furniture/<key>.glb`, built by a Blender script | One model that Blender renders and Pascal shows (uploaded to the local editor's file store). |
| Realistic daylight renders, fixed cameras for comparing variants | Blender (on request only) | Pascal draws in real time with no bounce light. Its Sky settings live in the browser, so they can't be scripted. |
| Hand-off to engineer and contractor | IFC export (later) | Pascal can export IFC4 too. Decide at step 6 of the roadmap. |

**Rule: one way in per editor.** The owner edits in Pascal. The agent edits through `tirol op …` commands. Both end
up as variant JSON changes in git, and the checks run on every change. Nothing is edited in Pascal *and* in the JSON
at the same time.

## The loop

```
plan.json + variant.json ──tirol pascal <v> --open──▶ local Pascal (tirol-<v>)
        ▲                                                │  owner drags / paints
        │                                                ▼
   git commit ◀── review diff + report.md ◀── tirol pascal <v> --pull --apply
                                                (edits → tirol op commands → variant.json; checks run)
```

## Phases

### 1. Export completeness (done 2026-12-07)
Make the Pascal scene show what the variant contains, so what you edit is what you get.
- [x] Kitchen runs and islands from the shared kitchen model (step B).
- [x] Own furniture GLBs uploaded on `--open` (Fat Joe sofa, Luca chairs, organic table).
- [x] Floor slabs per room, so floors show and can be painted.
- [x] Garden bearing in `plan.json` (78°, 1985 site plan) → Pascal north and Blender's sun default.
- [x] Pendants (catalogue ceiling lamp, child of the room's ceiling), wall art (catalogue picture, child of the wall
  behind it) and the wall-mounted TV (own flat-panel GLB on the wall, no foot): hosted items, 2026-12-07; see
  [tools/pascal_editor.md](tools/pascal_editor.md#wall-and-ceiling-items).
- [x] Dining chairs around every dining table and the native Pascal stair (earlier commits, 2026-12-07).
- [x] "Wall ends not joined" warnings fixed (every loose wall end joined; `test_wall_ends_are_joined`).

Done when a pushed variant shows everything in its `report.md` item list, with no editor warnings.
`tests/test_pascal_completeness.py` guards this for current + optie_1–3. Still left out on purpose: the WC ceiling
koof box (`F_wc_ceiling_koof`), the slatted screen (optie_3), bike parking and the scale figures.

### 2. Edit commands (`tirol op`) (done 2026-12-07)
The agent's way in, and the target format for Pascal imports. Reference: [tools/ops.md](tools/ops.md).

Built: `src/tirol/design/ops.py` with every command below (+ `--remove`/`--by` on `move-appliance`, `fork-part`),
`walls_modify` in the variant format, `tirol fit` (`src/tirol/design/fit.py`) and the three skills.
Decisions: a base-plan node goes to the recipe's `tweaks` unless `--part` names a slot; wall ends / room corners on a
crossing wall (the slanted `X_slant`) slide along it; appliance rules follow `kitchen.layout_modules` (stacking
allowed, a push of more than 150 mm refused); a wall a cabinet stands against adds its uncertainty to the other gaps.
Tests: `tests/test_ops.py`.

The original brief:
- `ops.py`: `move-item`, `place`, `remove-item`, `add-appliance` / `move-appliance` / `resize-run`, `move-wall`
  (also updates the openings and rooms that refer to the wall; needs `walls_modify` in the variant model),
  `add-wall`, `add-opening` / `move-opening`, `paint` (finishes into the variant's style), `show` (a compact table),
  `fork`.
- Each command validates, writes the variant JSON, runs the checks and prints a short summary.
- Check skills in the furniture-fit style (`.claude/skills/kitchen-fit`, `clearance-fit`, `place-appliance`). Each
  returns *fits / does not fit / insufficient evidence* plus one next action. "Insufficient evidence" is driven by
  the `confidence` of the dimensions involved, e.g. "measure M23".

### 2b. Mix and match: variants built from parts (done 2026-12-07)
Reference: [tools/ops.md](tools/ops.md). optie_1–3 are recipes (~40 lines each); optie_4 is still monolithic (it was paused during the migration; active again since 2026-12-10).
The composed geometry is semantically unchanged (only list order and free text moved; the check reports differ only
in the order of names inside two summary lines). Tests: `tests/test_parts.py`.

What differs from the brief below:
- **Slots**: `layout` (main-floor room split, glass walls; structural) was added, because the rooms decide where
  living, kitchen and dining are and must stay consistent; kitchen parts `require` their layout.
- **Zones**: fixed zones only where the extent is the same in every option (`shed`, `shed_structure`, `wc`,
  `hall` = *exclusive*); `storage` has a zone but is not exclusive (optie_1 shrinks it for the kitchen);
  kitchen / dining / living / layout have none.
- **Near-duplicates unified** (owner, 2026-12-07): the three shed structures had the same footprint, drawn three
  ways — now one `shed_structure/two_pillars` for optie_1–3. optie_1 and optie_2 share `shed/sitting_nook` (chairs
  10 mm off the lining at x 5545, lamp in the rear corner; the shed keeps the base id `R_kast`, zone living, so
  optie_2's `R_pantry_o2` is gone and 2.9 m² moves from kitchen to living in its area totals).
- The hall was already the same in optie_2 and optie_3 (both `W_entree_solid` / `G_hall`): one part
  `hall/extended`. `hall/original` and `wc/original` (empty = the base plan) were added for comparisons.
- `shed/tall_cabinets` revives optie_1's pre-2026-12-06 larder run, refitted to today's lining.
- History: the full descriptions + assumptions moved verbatim to `docs/variant_history/<name>.md`.

The original brief:
The owner wants to combine choices freely, e.g. "optie_2, but with cabinets in the old shed instead of the couch",
or "try the three hallway versions on optie_3". Today each variant is one 750–1070 line delta file. Pieces that
should be shared are copied by hand: `W_shed_insul`, `W_shed_pillar_s/w` and `W_wc_koof` appear word for word in
optie_1–3, and the extended hall is written twice with different ids (`W_entree_o2`/`G_hall_end` in optie_2,
`W_entree_solid`/`G_hall` in optie_3).

- **Parts per slot**: `model/parts/<slot>/<part>.json`, using the same delta format as a variant (walls/openings/rooms
  add/remove/modify, items) plus a one-line description. Slots (first cut): `shed_structure`, `shed`, `hall`,
  `living`, `kitchen`, `dining`, `storage`, `wc`. Examples: `shed/sofa_nook`, `shed/tall_cabinets`,
  `hall/original`, `hall/extended_glass`, `hall/extended_solid`.
- **A variant is a recipe**: `"parts": {"shed": "sofa_nook", "hall": "extended_glass", …}` plus optional `tweaks`
  (a normal delta applied last). `parts` is optional, so the current monolithic variants keep working during the
  migration.
- **Structure separate from fit-out**: walls, beams and pillars that need the structural engineer go in their own
  slots (`shed_structure`), so a fit-out part can be swapped without touching the structure.
- **Rules for combining**:
  - Each slot has a zone polygon. A part's items and new walls must stay inside it, so parts in different slots
    can't collide.
  - A part may refer to base-plan ids. It may refer to another part's ids only through a declared
    `requires: ["shed_structure:beams_two_pillars"]`. `conflicts` covers known bad pairs.
  - Composition fails on duplicate ids and on unmet `requires`, with a message naming both parts.
  - The design checks always run on the composed plan, so cross-zone problems (a hall that eats into the kitchen
    aisle) still show up in `report.md`.
- **Commands**:
  - `tirol mix <variant> --<slot> <part> …` composes a throwaway `_mix_…` variant, runs the checks and renders
    the 2D plan. `--save <name>` keeps it as a recipe.
  - `tirol compare-slot <slot> --on <variant>` puts every part of one slot side by side in a `_compare/` sheet.
  - `tirol pascal --mix … --open` pushes a mix to the local editor as its own project.
- **Tie-in with ops and pull**:
  - `tirol op` writes into the part that owns the node. A change to a shared part therefore reaches every variant
    that uses it; `op fork-part <slot> <part> <new>` makes a copy instead.
  - Pascal nodes carry `metadata.tirol_part` next to `tirol_id`, so phase 3 knows which file an edit belongs to.
- **History out of the data**: the long dated "SUPERSEDED …" variant descriptions move to git history or a
  changelog. A part keeps a short description, so the agent reads ~40 lines instead of ~1000 (see *Why*).
- **Migration, one slot at a time**: shed + shed_structure first (shared by optie_1–3), then wc and hall, then
  living, kitchen, dining and storage. After each step, `tirol check-derived` must show unchanged `geometry.json`
  for every variant, so the refactor provably changes nothing. optie_4 stays paused, so migrate it last or leave
  it monolithic.

Done when optie_1–3 are recipes of parts, and `tirol mix optie_2 --shed tall_cabinets` and
`tirol compare-slot hall --on optie_3` work.

### 3. Pull edits back (`tirol pascal <v> --pull --apply`) (done 2026-12-07)
Reference: [tools/pascal_editor.md](tools/pascal_editor.md#import-back---pull---apply-done-2026-12-07).

Built: `src/tirol/pascal_pull.py` (diff → op list → `tirol op`), `--pull` now prints the ops (dry run), `--apply`
runs them and prints `git diff --stat model/`, `--no-fetch` diffs the last saved pull without the editor. `--open`
keeps the pushed graph as `pascal/pushed_scene.json`. Tests: `tests/test_pascal_pull.py` (graphs built in-process;
an apply round trip on a throwaway mix with `derived/` in a tmp dir and `model/` restored).
Decisions:
- **Baseline = the pushed graph**, not a fresh export: the edits started from it. Scenes pushed before this existed
  fall back to `scene.json` (with a warning). After `--apply` the edited graph becomes the baseline, so a second pull
  does not apply the same edits again; `--open` then re-pushes the variant.
- **Relative ops** (`--dx/--dy/--drot`, `--by`), so a variant changed since the push is not overwritten.
- **Match on the Pascal node id** (stable, made from `tirol_id`), grouped by `tirol_id`: an island's runs, an L sofa's
  legs and the generated dining chairs are one item; the front run / main leg is the reference and the rest must
  follow rigidly (else a note). A copied node (new id, old `tirol_id`) is a new item → `place` its `tirol_type`.
- **Module positions come from the geometry**, not the export metadata (stale once the edited graph is the baseline).
  After a run resize, a module shift shared by every module is the run re-flowing, not an appliance move.
- **A swap** (several modules moved in one run) becomes `--remove` + `add-appliance`, because one-by-one moves collide
  in `_check_features` (the extra feature fields, e.g. `depth`, are reset: flagged).
- **Walls** only as a whole: every segment by the same vector → `move-wall`, always flagged structural. One end
  dragged, deleted walls, freehand walls → unmapped.
- **Paint** is phase 4's: material fields are stripped before the geometry comparison, and `diff()` adds
  `tirol.pascal_paint.paint_ops`, so both come back through the same pull.
- **Mixes**: `--mix … --pull` reuses the existing mix (re-composing would drop the applied tweaks).
Limits: Pascal's own behaviour on a run resize (do modules re-flow or keep their places?) and on wall drags (do joined
walls follow?) is not yet observed in the live editor; both cases are handled conservatively (note, not op). Room /
slab / ceiling edits, opening resizes and furniture scaling have no op yet.

The original brief:
- Read `edited/latest.json` (already saved by `--pull`). Match nodes on `metadata.tirol_id` and compare with the
  pushed version (`pushed.json`).
- Turn the differences into ops:
  - an item moved or rotated → `move-item`;
  - a cabinet module resized or swapped → `resize-run` / `move-appliance`;
  - a wall moved → `move-wall`;
  - a node deleted → `remove-item`;
  - a new catalogue item → `place` with the nearest library type, flagged for review;
  - paint → `paint`.
- Print the ops for review (dry run by default), then apply, re-run the checks and show the git diff.
- Unknown edits (new walls drawn freehand, Pascal-only features) are listed, not applied silently.
- Test: push, then pull with no edits, gives an empty op list. Moving one cabinet and one wall gives exactly
  those ops.

### 4. Finishes from Pascal (done 2026-12-07)
Reference: [tools/pascal_editor.md](tools/pascal_editor.md#painting-finishes-back-into-the-variant--style).
Built: `src/tirol/pascal_paint.py` — `paint_ops(pushed, edited, variant) -> (op argv lists, notes)`, which phase 3
calls, so paint comes back through the same `tirol pascal <v> --pull [--apply]` as the geometry (dry run by default; the `--paint` flag of the first cut was folded into it at the merge). Tests: `tests/test_pascal_paint.py`.

Decisions:
- **Uniform → style, local → item.** A paint that covers *every* surface of one style material in one colour becomes
  `paint <v> <material> <hex> --style <style>`: interior wall faces → `walls`, floor slabs (not the storage /
  technical / utility rooms, which Blender floors with its fixed `terrace`) → `floor`, ceilings → `ceiling`, door /
  window frames, casings, sills, leaves → `window_frames`, the stair → `stair`. Cabinets (every module front of a
  run, island or box cabinet) and furniture items become the item's `color` with `--part <slot>` of the owning part
  (base items go to the tweaks), which Blender's styled build already prefers over the style material.
- **No format change.** Per-wall, per-room, per-module and exterior-face finishes have no target that Blender draws
  (one wall material, one floor material, one front colour per item, no facade material); they are printed as notes,
  never silently dropped. Worktop / carcass / plinth, generated dining chairs, two colours on one item and paint
  reset to the default are notes too.
- **Values**: plain hex, `library:<id>` (mapped to its preview colour; `src/tirol/pascal_materials.json`, 138
  materials of Pascal 1.1.6, `scripts/pascal_material_library.py`; textured ones flagged) and `scene:<id>` (exact-hex
  paint, the graph's `materials`). A zone's `floor.finish` counts as its slabs' paint.
- **Baseline**: the same as phase 3 — `pushed_scene.json` (the graph `--open` sent, moved on by `--pull --apply`),
  else the last export `scene.json`. Only paint fields are compared, so a geometry change since does not matter.
- Exporter: slabs carry `metadata.zone`, so a floor paint knows `floor` vs `terrace`.

Limits, investigated:
- "Named wall face for 12 of 34 walls" is the MCP `paint role:"interior"` refusing (`side_unknown`) walls whose face is
  only partly inside a room; the brush paints a face directly and the pull reads `slots.a` / `slots.b`, so hand
  painting is not limited. Not fixable in the export (it depends on Pascal's room coverage); scripts must name `a` /
  `b`, which the export's `frontSide` / `backSide` + interior `slots` make clear.
- Cabinet fronts paint per module (a run's `front` only paints end / back panels): the pull maps a run only when all
  its modules carry one front colour.

### 5. Pictures from Pascal (done 2026-12-08)
Reference: [tools/pascal_editor.md](tools/pascal_editor.md#pictures---shots).

Built: `src/tirol/pascal_shots.py` + `pascal_shots.js` (the research capture helpers as a package file):
`uv run --group shots tirol pascal <v> [--open] --shots [--only a,b]` → `derived/<v>/views/pascal/{birdseye,eye_level}.png`,
`eye/<camera>.png` + `shots.json`. Playwright (optional `shots` dependency group) drives the installed Chrome headless;
PNGs come straight back through Playwright (no localhost receiver). Tests: `tests/test_pascal_shots.py` (conversion,
fov, camera list for optie_2 / base, guards; one live view with `TIROL_PASCAL_LIVE=1`).
Decisions:
- **Headless**: headless Chrome gets WebGPU from the editor, so no window opens (`TIROL_SHOTS_HEADED=1` to watch).
- **No push by default**: `--shots` shoots the project as the editor holds it (hand edits included; a note and
  `edited_since_push` when it is not the version last pushed); `--open --shots` exports and pushes first, without
  opening the system browser.
- **Cameras = Blender's**: the variant's `camera` + `cameras` + `DEFAULT_NAMED_CAMERAS` + the footprint bird's-eye
  (base plan: `living_to_garden`, `birdseye_cutaway`). `build_model.py` imports `bpy` and is part of the render
  stamp, so it was not refactored: its camera tables are read with `ast`, and a test pins the bird's-eye formula to it.
- **Viewer settings pinned** in the capture browser's own localStorage before load (`viewer-preferences`: midday,
  fair, quality high; walls cut away for the bird's-eye, full height for eye views; "Follow Pascal" off). This makes the
  Sky reproducible except for the date, which the editor takes from the clock.
- **Cut-away walls drop their items** (2026-12-08): Pascal lowers a cut wall but not the pictures / TV on it, so in the
  bird's-eye they floated; the capture hides items below walls with `userData.wallHidden`, and their copies in Pascal's `item-batch`
  BatchedMeshes (counts in `shots.json`).
- **Guards**: refuses a Pascal version other than `CLI_VERSION`; clear error when the r3f state is missing (it is
  polled for up to 15 s, since *Preview* remounts the canvas); the tab URL is checked before and after every view.
- **Output** sits next to the Blender views (committed like them, not gitignored).
Limits: the sun follows today's date; Pascal's catalogue stand-ins and missing items still apply; ~2 s per view plus
~6 s per page load (one load per wall mode). Live run 2026-12-08 on optie_2 (pushed as a mix project, so
`tirol-optie-2` was left alone): all 11 views in 46 s (2.1 s per eye view, 3.1–3.3 s after a resize); framing matches
the Blender neutral renders and the manual research capture.

The original brief:
- Keep the browser camera capture (`docs/research/pascal_vs_blender/scripts/`) as an optional
  `tirol pascal <v> --shots`. It uses the variant's cameras, at about 2 s per view.
- It is fragile: it reaches into Pascal internals. Pin the CLI version and keep a smoke test.
- Revisit when local `view_scene` gets a renderer (in 1.1.6 it returns `view_unavailable`).
- Blender renders become the exception: final daylight shots per variant, on request.

## Risks and how we handle them

- **Pascal changes quickly.** Pin `@pascal-app/cli@1.1.6`, validate the exported scenes (current + active variants)
  against Pascal's own schemas with `validate_scene.mjs` — the `pascal schema` step of `tirol ci`, which needs
  `@pascal-app/core` at the pinned version installed outside the repo and prints SKIPPED with the install command
  when it is not — and upgrade deliberately with the tests as the gate.
- **Edits made only in Pascal are lost on the next `--open`.** `--open` already backs up the stored graph first.
  Phase 3 makes pulling routine: `--pull --apply` before pushing again.
- **Two sources of truth creep in.** Hold the rule above: the variant JSON is what is committed. A Pascal project is
  a view of it, re-creatable at any time.
- **Credits or uploads by accident.** Local editor only. Never `editor.pascal.app`, `pascal architect`,
  `pascal agent` or `viewer deploy`.
- **The sun is not reproducible.** The Sky panel's time and weather live in the browser and follow today's date.
  For decisions about light, use Blender with the recorded garden bearing.

## Order and size

| # | Work | Size | Depends on |
|---|---|---|---|
| 1 | Export completeness (GLBs, slabs, bearing, then remaining items) | M | — |
| 2 | `tirol op` + check skills (done) | L | step B (done) |
| 2b | Parts + recipes, `tirol mix`, `compare-slot` (done) | M–L | best before 2's `op` writes land, so ops target parts from the start |
| 3 | Pull → ops (done) | M | 2 (and 2b for `tirol_part`) |
| 4 | Finishes from Pascal (done) | S–M | 3 |
| 5 | `--shots` capture (done) | S | 1 |

Merge each phase to `main` when its checks pass. The full neutral Blender refresh happens once, on `main`, and only
when the owner asks for renders.
