# Roadmap — Tirol 104 ground-floor redesign

Status as of 2026-12-03 (after merging all side sessions and the first site measurements). Update this file when a step changes status. Context: `CLAUDE.md`, research in `docs/research/`.

Principle: AI does not measure by eye. Every number lives in `model/plan.json` with a `confidence` tag; changes are checked in
code (`uv run tirol all`) and visually (renders) before anything is decided.

| # | Step | Status | Where |
|---|---|---|---|
| 0 | Project setup, conversions, knowledge base, current-situation model | ✅ done | `main` |
| 1 | Site measurements (tape measure, optional iPhone LiDAR) | 🟡 in progress (M01, M04–M08 applied 2026-12-03) | `docs/measurement_plan.md` (M01–M108), A4 sheets in `docs/measurement_sheets/`, `model/measurements.csv` → `uv run tirol apply-measurements`; tracker `docs/validation_todo.md` |
| 2 | Extension (1995) drawings → `plan.json` | ✅ done (v0.2) | `docs/knowledge/extension_documents.md`, `src/tirol/extension_drawing.py`; open items in `docs/validation_todo.md` |
| 3 | Owner's sketches → design variants (as data, checked, rendered) | 🟡 options I–V active (II paused 2026-12-04, active again 2026-12-06; IV paused 2026-12-04, active again 2026-12-10; V new 2026-12-09) | `model/variants/` (optie_1–optie_5 active; history `docs/variant_history/`), `uv run tirol variant-all`, `docs/design_workflow.md`, renders in `derived/` |
| 4 | Structural engineer questions | ⬜ not started | — |
| 5 | Style profile + furnishing + visualisation | ✅ Phase 1 & 2 done (`tirol_main` owner profile + real front/rear exteriors rendered across optie_1–4); 2026-12-08 owner picks in code: Mondo Cubu dining chairs (all `dining_chair` + table chairs), Nous Living Plump armchair (`armchair_plump`, bronze), pink shag rug texture (`assets/textures/rug_shag_pink.jpg`), beige walls `#E3D5BF` (neutral + tirol_main); 2026-12-09 product registry `model/products/` (6 picks, view-tagged photos, attached per camera to mood renders; `tirol products`) | `src/tirol/style/`, `model/styles/tirol_main.json`, `data/inspiratie/`, `data/tuin/`, `docs/style_workflow.md`, `derived/_compare/tirol_main*.png` |
| 3c | Hand editing in Pascal Editor (spike: export → edit kitchen runs / furniture → import) | 🟡 export spike done 2026-12-06 (schema-validated against `@pascal-app/core` 1.1.6); `--open`/`--pull` to the local editor 2026-12-06; own furniture GLBs (Fat Joe, Luca, organic table) as `artifact://` uploads 2026-12-07; variants as recipes of parts + `tirol mix` / `compare-slot`, `tirol op` / `tirol fit` edit commands + check skills 2026-12-07 (`docs/pascal_plan.md` §2, §2b); import `tirol pascal <v> --pull [--apply]` (edits → `tirol op`) 2026-12-07 (§3); finishes painted in Pascal come back through the same pull as `tirol op paint` 2026-12-07 (§4); pictures at the Blender cameras `tirol pascal <v> --shots` (Playwright, headless) 2026-12-08 (§5); tirol_main finishes on floors / kitchen / furniture + accent walls (`walls_paint`, `tirol op paint-wall`, Blender + Pascal + pull) 2026-12-08 | `docs/tools/pascal_editor.md`, `docs/tools/ops.md`, `src/tirol/design/{parts,ops,fit}.py`, `src/tirol/pascal.py`, `src/tirol/pascal_live.py`, `src/tirol/pascal_pull.py`, `src/tirol/pascal_paint.py`, `src/tirol/pascal_shots.py`, `uv run tirol pascal <name> --open` / `--pull --apply` / `--shots` |
| 5b | Lighting & electrical plan (fittings, switching, sockets, circuits) | 🟡 tooling + optie_3 first draft 2026-12-08 (not agreed with the owner) | `model/lighting/optie_3.json`, `src/tirol/lighting/`, `uv run tirol lighting optie_3`, `docs/tools/lighting.md`; next: owner review, other variants, evening render |
| 5c | Cost range per option | 🟡 first version 2026-12-22, guide prices; replace with quotes as they come in | `uv run tirol cost --all`, `model/costs/`, `derived/_compare/costs.md`, `docs/tools/cost.md` |
| 6 | Hand-off package (drawings/DXF/IFC for contractor, installer, engineer) | 🟡 CAD pipeline ready (`tirol cad` / `tirol render-all`) | `docs/tools/cad.md`, `src/tirol/cad/`, `scripts/cad/build_freecad.py` |

2026-12-12: eight decor trials from the inspiration boards rendered (`docs/tools/decor_trials.md`, `derived/_trials/overview.jpg`); `coral_dining` and `window_seat` adopted in optie_3 (`decor/optie_3_garden_seat`); decor sets adopted in optie_2, optie_4 (without library and bench) and optie_5 (`docs/tools/decor.md`, `derived/_compare/decor_sets.jpg`); still open: `olive_library`, `play_corner`, `bold_wc`, `tiled_hall`.

2026-12-08: Sweet Home 3D export removed (owner); Pascal Editor (3c) is the hand-editing route.

## To do: model + render later (owner ideas, not yet started)
- **optie_3, dining-corner chairs + storage door (owner 2026-12-21):** "En als we de deur van de berging wel daar laten
  zitten, maar dan helemaal links. En de stoel dan meer in de hoek. Zodat je constructief niet direct iets hoeft te
  wijzigen?" Read as: drop the new end-wall door `O_storage_living` (needs a lintel in the load-bearing `W_left`) and
  keep the storage door in the non-structural storage partition (as the existing `O_berging_kitchen`, x −2300…−1505 in
  `X_berging_kitchen`), but shifted fully to the left (end-wall side); the two Luca chairs + Pilastro side table move
  further into the corner. Part `storage/mudroom_cabinet_strip` (optie_3 only) and the dining/seat items; check with
  `tirol fit` / `clearance-fit` (door swing vs chairs), then render plan view + bird's-eye and the dining cameras.

## 0. Foundation — done
- uv project, `tirol` CLI (validate / rooms / export / render), tests, Blender 5.3 pipeline (`scripts/blender/run.py`).
  Since 2026-12-04 Blender jobs share one machine-wide render queue and skip unchanged inputs (`src/tirol/render_queue.py`,
  `docs/tools/blender.md` "Queue and skip").
  The stair is modelled as an open wooden flight (treads + thin risers on two sloping stringers, open underneath).
- 1985 documents converted + OCR + catalogued (`docs/sources/`, `docs/knowledge/technical_description_1985.md`,
  `original_drawing_dimensions.md`); house context (`docs/knowledge/house_context.md`).
- `model/plan.json` v0.x: original house from the 1985 drawing (inner 5200 × 8400), extension from the calibrated Funda plan,
  L-shaped cupboard = remainder of the 1985 shed, WC/meterkast/shaft measured by the owner; kitchen run, fridge and chimney removed.

- 2026-12-03: scale figures (`person_standing` 1.75 m, `person_child` 1.20 m) in all four variants: drawn in the plan
  PNGs and Blender renders, ignored by the checks and left out of the DXF/FreeCAD hand-off.

## 1. Site measurements — in progress (first readings applied)
Goal: turn every `funda_indicative` / `estimate` value into `measured_on_site`.
- 2026-12-03: first readings applied: M01, M04–M08. M02 (outside storage width) and M03 (front facade thickness, ~300?)
  still open; see the notes in `model/measurements.csv`. M04 + M05 = 1240 vs. 1217 hall width at the front in the model (WC wall).
  M08 hall depth 2755 is 125 mm more than the model (2630): re-check.
- Done: WC corner (WC 1.27 × 0.94 m, block 1.435 m, living-room protrusion 41.7 cm × 1.15 m).
- 2026-12-04: WC fitted out in the model (floor-standing toilet sideways + fontein, base `plan.json` "items",
  inherited by all variants) and the meterkast door drawn as a closed leaf opening into the hall. Positions and the
  meterkast door width/hinge side are estimates: measure them.
  Renovation (owner 2026-12-04): wall-hung toilet on a koof (Geberit Duofix UP320, koof ~150 mm × 1.2 m) — in all
  four variants as `W_wc_koof` + `I_wc_toilet_new` (compact 490 bowl, ~630 mm free in front). The WC floor in front
  of the koof (1.12 × 0.94 m) is below the Bouwbesluit/Bbl 0.85 × 1.2 m minimum: accepted by the owner (2026-12-04),
  reported as a warning (koof ≤ 1.5 m high). To verify with the municipality / contractor.
- Tools: steel tape (5–8 m) with two people, diagonals for non-square spaces (slanted wall, kitchen glazing); optional iPhone
  LiDAR scan (Polycam/RoomPlan) as a cross-check; photo + reference object for details.
- Tooling (merged): `docs/measurement_plan.md` (M01–M108, A/B priority), A4 sheets in `docs/measurement_sheets/`,
  `model/measurements.csv` → `uv run tirol apply-measurements` + tests.
- Priority A items: 1985 rear-wall openings + pier, dining depth/width, kitchen glazing segments + diagonals, slanted wall
  offsets, ceiling heights + floor step house/extension, cupboard leg behind the dining room, WC width, meterkast depth.
- Done when: priority-A items measured and applied, `tirol all` passes, renders checked.

## 2. Extension drawings → plan.json — done (v0.2 merged)
Inputs: `data/uitbouw_documenten/` (5 sheets; plan of 104 + 106 incl. lichtstraat, hwa, room 06 = cupboard/shed).
- Branch has: draft `docs/knowledge/extension_documents.md`, `src/tirol/extension_drawing.py` (homography scaling),
  `data/extracted/extension_drawing_extract.json`, comparison table. Uncommitted `plan.json`/render edits in its worktree are unreviewed.
- To do: finish the transcription (all dimensions, specs, roof build-up), decide per element (current vs drawing),
  update `plan.json` with `confidence: extension_drawing`, add roof features (lichtstraat, downpipes, overkapping),
  update `docs/measurements.md` + `docs/sources/`, rebuild + check renders, merge into `main`.

## 3. Sketches → design variants — first variants for options I–IV done
- Done: 4 sketches in `data/schetsen/` (Optie I–III at ca. 1:100, Optie IV freehand/rotated); JPGs in `data/converted/schetsen/`;
  intent per option + open owner questions in `docs/knowledge/owner_sketches.md`.
- Owner answered most questions (2026-12-03): 1985 rear wall kept (option IV may remove a column), ground-floor bathroom
  dropped, second entrance in the storage kept in all options, WC/meterkast stay. Still open: `owner_sketches.md` §6.
- Variants I–III updated to keep the 1985 rear wall (2026-12-03): II and III build the pier into the island/counter
  (item field `encloses`), I moves the island past the end of the end wall (storage keeps its size); all 0 errors.
- Option IV variant `optie_4` (2026-12-03, owner answers): living (L-sofa) in the extension strip, kitchen run on the slanted
  wall + island, round table D140 for 6 (new library item `dining_table_round_d140`); the **pier x 2600–3230 is removed**
  (one ~4.6 m opening) and the **old shed holds tall cabinets** (shed wall `X_right` removed) — both → structural engineer.
  0 errors, 4 structural warnings. Still open: use of the front room (desk / low cabinet / couch / playroom), TV position,
  garden doors behind the sofa, bigger footprint as in `Tirol 104 nieuw - optie 4.png`.
  **Paused (2026-12-04, owner):** no further work on option IV and no re-renders of `optie_4` (Blender, styled,
  CAD, compare sheets) until the owner asks; existing renders stay as they are.
  **Active again (2026-12-10, owner):** option IV is unpaused; treat it like the other options (edits, checks, renders).
- Living-room sub-variants `optie_2_living`, `optie_3_living` (2026-12-04, owner: "living room always feels small; lots of couch for 5";
  only for options II and III): parent option unchanged except the sofa. The L-sofa leaves the 2.57 m front alcove: 3000 main run on the end
  wall facing the owner's TV on the solid hall wall (1.65 m viewing distance; ~2.0 m if wall-mounted), return at the garden end as a
  divider towards the open kitchen; built-in window bench 2540 x 450 under the front window. Both 0 errors, no living findings; 2D only.
  Before/after: `docs/figures/living_rotated/optie_2_3_before_after.png`. (An `optie_1_living` draft was dropped: owner wants II/III only.)
  Rework 2026-12-04 (owner: "L couches fill the living room too much"): new library items `sofa_chaise_l` (L with an
  open-ended chaise longue on the main run, low relaxed build: seat ~400, back ~700) and `ottoman` (movable, soft), and a
  per-item finish `color` (hex) used by both Blender builders. Both variants: chaise on the end-wall side, wall-coloured
  fabric #DAD3C8, two offset frames on the end wall, rug no longer traces the L. II: chaise stops 1.24 m from the window
  bench (was 0.84). III: sofa shifted ~1.0 m towards the garden (1.84 m to the bench), round D2000 rug, 700x700 ottoman;
  a 2 m shift would put the seats beyond the solid TV wall (ends y 2825, glass beyond) - only with the TV moved.
  Follow-up 2026-12-04 (owner): III's glass hall wall next to the TV is solid (O_hall_glass removed; less daylight in
  the hall), TV moved to y 3000 opposite the chaise seats (~2.1 m viewing distance). Both: new library item
  `tall_wall_cabinet` (floating z 350-2150, oak #9C7A55) on the end wall; owner moved it to the window end of the chaise,
  300 wide (a hanging plant is the alternative).
  Then swapped for a trailing plant (`plant_hanging`) on a wall bracket at the same spot (owner 2026-12-04); cabinet version in git (9d6093a).
  III: the hall -> living door is a glass door (`O_hall_glass_door`, closed glass leaf; II already had one). Doors with
  'glass' in their id now get a glass leaf in Blender even in a solid wall.
  Return leg of the sofa shortened to 1700 in both (owner: 'can't really walk past it'): ~1.3 m past its end.
  TV cabinet removed in both: TV wall-mounted (new library item `tv_wall`, 65", screen centre ~1.17 m); viewing distance ~2.5 m.
  **Promoted 2026-12-04 (owner prefers them):** `optie_2_living` / `optie_3_living` replaced `optie_2` / `optie_3`; the
  `_living` variants no longer exist. Old-sofa versions: in git before this commit.
- Option II variant `optie_2`:
  Paused 2026-12-04; **active again 2026-12-06 (owner: "option 2 should not be paused")**: treat like optie_1 / optie_3.
  2026-12-07 (owner: "use the hallway of option 3 for option 2"): optie_3's hall ported (W_entree_solid, G_hall + glass
  hall door, open lower stair half, trapkast W_stair_kast_o3); living/kitchen line stays at y 5160, TV back to y 3000.
- Build: variant format `model/variants/<name>.json` (changes vs base plan + furniture as data), furniture/fixture library with
  clearances, `uv run tirol check-variant` (walkways ≥ 80–90 cm, door swings, kitchen triangle, wet-room distance to the soil
  stack, load-bearing/pier warnings, underfloor-heating headroom), 2D + Blender renders per variant, `docs/design_workflow.md`.
- Discussion sheets (2026-12-03): sketch next to the top-down render with matching numbered markers and a legend, per variant
  incl. option IV: `docs/figures/variant_discussion/<name>.png`, markers in `markers.json`, build with
  `uv run python scripts/variant_discussion.py`.
- Kitchen appliance programme (owner 2026-12-04, all options): large fridge + large freezer each in a tall unit, dishwasher, 2 ovens (60 cm + 45 cm compact combi-microwave), induction hob, sink. New feature roles `freezer`, `oven_compact`; `check_kitchen` errors if one is missing and warns if fridge/freezer is not in a tall unit. I: freezer | oven+compact | fridge | larder on the slant, dishwasher in the island. II: freezer in the stair unit, compact oven stacked over the oven. III: tall block 1200 (fridge + freezer, touches the nook sofa's legroom by ~190), compact oven under the worktop beside the oven. IV: tall block 1800 (ovens, freezer, fridge), run shifted 600 and 3400 long (hob, sink, dishwasher past the island).
- Share view (2026-12-08): read-only 3D viewer (orbit/preset views, tab per plan) of current + optie_1–3 for a builder/partner; `uv run python scripts/build_share_view.py` → `site_share/`, see `docs/tools/share_view.md`. Not yet published.
- Then: one variant per sketch (intent from the sketch, dimensions from `plan.json`), 2–3 alternatives, compare.
- Open design questions: kitchen position; keep/move the WC + shaft;
  what to do with the storage and the cupboard; lichtstraat.

## 4. Structural engineer — not started
Prepare a question list + drawings (from `plan.json`/DXF) for an engineer:
- pier (x 2600–3230) and lintels in the 1985 rear wall; can openings be widened?
- confirm floors span side-to-side (party wall / end wall, 20 cm concrete) and that 7 cm gypsum partitions are free to remove;
- extension foundation, flat-roof capacity for heat-pump/air-con outdoor units;
- any opening in the end wall (kopgevel).
Also: asbestos inventory (1985 build, never investigated) before demolition; locate CV pipes cast into the floors before
milling for underfloor heating; permit check for any footprint change.

## 5. Style + furnishing + visualisation — in progress (Phase 1 done)
- Done (Phase 1, 2026-12-03):
  - Pixel-based CIE Lab palette extractor (`tirol style-palette`, `src/tirol/style/extract.py`), `StyleProfile` schema
    (`model/styles/style.schema.json`, `tirol style-validate`), starter profiles `warm_minimal_playful` (microcement)
    , `warm_oak_playful` (oak herringbone) and `eighties_eclectic` (rose marble + Memphis pastels) (all three removed
    2026-12-13, with their renders; `tirol_main` is the only style), and workflow guide (`docs/style_workflow.md`).
  - Multi-camera support (`cameras` in `Variant`) + decor/lighting library items (`dining_table_oval`, `rug_round`,
    `pendant_light`, `floor_lamp`, `plant`, `wall_art`); added 4 consistent eye-level views + pendants/plant to
    `optie_1`, `optie_2`, `optie_3` (all 0 errors).
  - Upgraded Blender pipeline (`scripts/blender/materials.py`, `furniture.py`, `build_model.py`, `run.py`): procedural
    PBR materials, dimension-locked enriched furniture (sinks/Quooker taps/hobs/ovens from exact `features` offsets) +
    optional CC0 `.glb` asset loader (`assets/furniture/`), mullions/skylight cutout/garden backdrop, Cycles & EEVEE
    support, Utrecht sun lighting, and pixel-aligned `clay`/`depth`/`edges`/`prompt.txt` conditioning passes.
  - Generated styled Cycles renders, conditioning passes, Layer-2 AI mood renders, and side-by-side comparison matrices
    across `optie_1`–`optie_4` (`derived/_compare/warm_minimal_playful*.png`, removed 2026-12-13); updated for owner feedback,
    steel glass partitions, Poly Haven furniture, round D140 table, through-wall counter, and `optie_4` multi-camera set.
  - Realistic furniture (2026-12-03): 8 Poly Haven CC0 models in `assets/furniture/` (dining chair, bar stool,
    pendant, plant, TV cabinet/sideboard, armchair, coffee table, throw pillows) bound in both styles; the GLB loader
    caches models, reuses the chair asset around dining tables, repeats a model along long items (twin pendants) and
    clamps pendant cords at the ceiling; HDRI sky (`assets/hdri/`) seen by camera/reflections only, so the interior
    keeps the warm fill light; true-size rounded edges for procedural cushions. `scripts/fetch_assets.py` rebuilds the
    assets from `assets/furniture/manifest.json`. Before/after: `docs/figures/realistic_furniture/optie_3_before_after.jpg`.
    Gaps: Poly Haven has no modern sofa (sofas stay procedural), kitchen/wardrobes stay procedural (exact sizes).
  - Realistic people (2026-12-04): MakeHuman (MPFB 2, CC0 assets) man 1.80 / woman 1.70 / child 1.20 m in
    `assets/people/` replace the procedural mannequins in plain and styled renders (`scripts/make_people.py`
    regenerates them; MPFB + asset pack live in git-ignored `.tools/`). optie_4 now also has styled renders.
  - Owner material choices (2026-12-04, `tirol_main`, all options): brushed stainless (RVS) island body + top (new
    `kitchen_island_worktop` material; also the optie_3 through-wall counter and peninsulas), 600 x 600 oak Versailles
    parquet floor (new `image_tile` pattern: real-size tile texture `assets/textures/floor_versailles_oak_600.jpg`),
    khaki-sand cabinet fronts and dusty-rose velvet sofa (colours pixel-measured from the two `tirol-woonkamer` pins).
    Styled renders not yet refreshed.
  - Kitchen look changed (owner, 2026-12-11, `tirol_main`, all options; pin `tirol-keuken/05_…338.jpg`): handleless
    walnut-veneer wall units, matte greige base/tall fronts (replace the khaki-sand of 2026-12-04) on a near-black plinth,
    thin matte greige worktop, bronze tap, and a fluted cream tile backsplash with an olive/caramel ikat blot
    (`scripts/make_ikat_tile_texture.py`, ~150 mm tiles read from the photo). New optional style slots
    `kitchen_wall_fronts`, `kitchen_backsplash`, `kitchen_tap`, `kitchen_plinth`; styles can `extends` a parent.
    The island stays RVS. Pin has wall units to the ceiling; the options' wall units are still 900–990 mm high.
  - Floor changed (owner, 2026-12-08, `tirol_main`, all options): natural oak "kubus" (tumbling-blocks) parquet,
    Dutz Floors Kubusvloer, rhombus side ~140 mm (owner, indicative), cube edges along the front-to-garden axis.
    Seamless tile `assets/textures/floor_kubus_oak_140.jpg` built from the real rhombi of
    `data/inspiratie/floor_cubic.png` by `scripts/make_kubus_floor_texture.py`; `image_tile` now takes a
    non-square repeat (`tile_size_y_mm`). Plan view + bird's-eye re-rendered for optie_1–3; eye-level not yet.
  - Owner feedback 2026-12-08 (global code/style, all options): (1) dining chairs = Mondo Collection 'Cubu' (library
    `dining_chair` now 460 x 610 x 770, seat 480; procedural `furniture.build_cubu` for every `dining_chair` item and
    every chair around a table, styled + neutral; own Pascal model `assets/furniture/dining_chair_cubu.glb`; the Poly
    Haven `dining_chair_02` is gone); tables with their own `dining_chair` items within the chair ring get no automatic
    chairs in Blender either (`seating.has_own_chairs`, as the Pascal export). (2) new `armchair_plump` (Nous Living
    'Plump', 900 x 900 x 800, bronze `#7A532E`, `furniture.build_plump`, `armchair_plump.glb`; not yet placed).
    (3) every `tirol_main` rug = the pink shag of `data/inspiratie/tirol-meubels/rug_pattern_pinterest.jpg`
    (seamless tile `assets/textures/rug_shag_pink.jpg` by `scripts/make_rug_texture.py`; new `image_tile` option
    `mapping: object` tiles it in each rug's own frame, a round rug clips it to its circle). (4) all walls beige
    `#E3D5BF` in neutral and `tirol_main` (accent `walls_paint` faces kept); the stair's underside and open side
    edges take the wall finish. Product photos in `data/inspiratie/tirol-meubels/`. Renders not yet refreshed.
- Done (Phase 2, 2026-12-04):
  - Extracted pixel-verified CIE Lab palettes across all 6 Pinterest inspiration boards in `data/inspiratie/` (196 pins:
    `tirol-keuken`, `tirol-woonkamer`, `tirol-hal`, `tirol-speelruimte`, `tirol-tuin`, `tirol-wc-beneden` + combined
    `tirol_main`), added recursive multi-board & AVIF support in `src/tirol/style/extract.py`, and built curated
    high-res reference collages (`data/converted/inspiratie/tirol_main/ref_{kitchen_dining,living_play}.png`).
  - Added `exterior` context (`ExteriorContext` in `StyleProfile` + `style.schema.json`) wired to the actual site photos
    in `data/tuin/` (`front.avif` street view, `back.avif` / `back_2.avif` wooded back garden): mounted as non-shadow-casting
    photo backdrops in Layer-1 Blender styled renders (`scripts/blender/build_model.py`) and injected camera-specifically
    into `prompt.txt` (`src/tirol/style/mood.py`).
  - Created owner profile `model/styles/tirol_main.json` and rendered updated Layer-1 Cycles + conditioning passes +
    Layer-2 AI mood renders for both rear (`living_to_kitchen`, real back garden) and front (`living_front`, real front
    street) across `optie_1`–`optie_4` (`derived/_compare/tirol_main*.png`).
  - 2026-12-04: Layer-2 generator via the Gemini API (`uv run tirol mood`, `src/tirol/style/gemini.py`): dry run by
    default, Flash/Pro models, spend ledger with a hard €20 cap (`GEMINI_BUDGET_EUR`). See `docs/style_workflow.md` §5.
- Next (Phase 2 polish, optional):
  - Incorporate any kept/specific furniture pieces and render additional mood angles (`kitchen_to_dining`,
    `dining_to_living`) for the shortlisted option(s).
  - 2026-12-07: garden compass orientation is data: `plan.json` `site.garden_azimuth_deg` = 78° (ENE, scaled from the
    1985 site plan's north arrow, ±3°; `docs/measurements.md`) → `geometry.json` `site` → Blender sun (styles no longer
    hard-code 90°, they may override) and Pascal `site.northRotation`. The Pascal export also has floor slabs now.
    Styled/neutral renders made before this used 90° (east).
  - Added `dining_wide` and `dining_to_living` to the default mood hero cameras (`HERO_CAMERAS`, max 4 shots/round;
    both use the `kitchen_dining` reference board) (2026-12-04). `dining_wide`: just inside the garden doors of the
    dining bay (between the slanted left wall and the bay's corner pier), a wide view over the dining table towards
    the (old) storage door; `dining_to_living`: from the dining bay looking back past the kitchen island/peninsula
    into the living room. Dropped the `mood/<cam>_compare.png` strips (unused).
  - Removed the static web viewer (`tirol build-web`, `src/tirol/web/`, `site/`) (2026-12-04).
  - 2026-12-10: mood **structure lock**: the Blender edges pass is sent as input, at most 1 site photo, and a
    structure judge (`src/tirol/style/judge.py`, Gemini 3.8 Flash, ~€0.005) gates every attempt with 1 retry.
    Models `nb3` (Nano Banana 3) and `nb21` added. Pilot on the 3 views that drifted twice (optie_1
    living_to_kitchen, optie_2/3 dining_to_living): NB3 3/3 structurally right (1 after a retry, ~€0.10–0.15 each);
    Pro 1/3, and that one was a false pass by the judge (camera pulled back). NB3 moods published. Owner made nb3
    the default (2026-12-10). Open: the judge can still miss a reframed camera.
  - 2026-12-10: mood **hallucination study** ([research](research/mood_hallucinations.md), €0.85): 10 of the 15
    published moods were still Gemini 3 Pro outputs made without an edges pass; the prompt itself asked for gallery
    walls, pendants and plants; a visibility bug announced optie_4's round table; the judge ignored decor. Now: strict
    prompt by default (`--loose` = old), vertical framing in the visibility check, paid runs stop without a current
    edges pass, the judge fails on added objects, free `--diff` map. 5 moods replaced (optie_1/3 backroom_to_street,
    optie_2/5 living_to_kitchen, optie_4 dining_to_living). Open: regenerate the other Pro-era moods (~€1.2);
    the backroom alcove still reads as stairs; style prose says Versailles/dark-steel where Blender has kubus/white.
  - 2026-12-12: **mood edits** (`tirol mood --fix / --add`, docs/style_workflow.md §5): repair one area or add a decor
    item instead of regenerating the picture, with a mask, local paste-back and the judge. Ledger prices corrected
    (thinking tokens). First paid repair the same day: the missing wall print in optie_1 dining_to_living (€0.054 incl.
    judge, one attempt, judge 7/10); masks need the Interactions API. Not tried yet: `--add`, and edits without `--box`.
  - Added the portrait eye camera `hall_to_toilet` for optie_1-3 (`orientation` field on `CameraSpec`; hall/toilet lights in the Blender build) (2026-12-04); Layer-1 renders in `views/tirol_main/eye/hall_to_toilet.png`.
  - Owner product picks (2026-12-06) in optie_1, optie_2 and optie_3: living sofa = Loods 5 Fat Joe corner sofa, chaise left
    (`sofa_fat_joe`, 320 x 170, ochre velvet, tufted), shed nook = Bronx71 Luca armless chenille chair in peach
    (`armchair_luca`, 92 x 107; a pair in optie_1, one in optie_3, where a pair does not fit beside the counter), dining =
    organic pebble-shaped table for 8 (`dining_table_organic`, 240 x 110, footprint from `tirol.design.shapes`).
    optie_2: two Luca chairs (as optie_1); TV moved to y 3500 to face the sofa's backed run.
    2D plans updated; Blender builders added (neutral + styled), not yet rendered.
  - 2026-12-07: Luca chair rebuilt as a shared model (`build_luca`: three plump chenille channels, neutral + styled +
    Pascal GLB); neighbour 106's garden shed (`plan.json` `neighbours`, now in geometry.json) drawn behind the old shed in
    perspective renders. Full neutral refresh still to run.

  - 2026-12-11: **render dressing** (owner: "renders feel empty"), deterministic, no AI: optional `decor` slot
    (`model/parts/decor/optie_1_dressed.json`: 3 generated cut-out prints `assets/art/tirol_cutouts`, 6 linen curtains
    (new library type `curtain`), 4 CC0 plants via the new per-item `asset`), and the lighting plan's fittings drawn
    in Blender (`scripts/blender/light_fittings.py`). optie_1 only so far; living_front + dining_wide rendered.
    Next: evening render with the fittings as real lights. [tools/decor.md](tools/decor.md)

## 6. Hand-off — not started
- Per chosen variant: dimensioned plan (PNG/PDF), DXF, optionally IFC (Bonsai/ifcopenshell), wall demolition/new-build plan,
  wet-room and services positions; inputs for kitchen supplier, installer (underfloor heating, heat pump) and contractor.

## Merged branches
All side-session branches were merged into `main` on 2026-12-03: `claude/extension-docs-ab764c`, `claude/measurement-plan-9838e8`, `claude/design-variants-b86bc3`. After the merge: 79 tests pass, all six variants check with 0 errors against plan.json v0.2, measurement specs resolve against v0.2.
