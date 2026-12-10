# Pascal Editor (hand editing, export spike)

[Pascal](https://github.com/pascalorg/editor) (MIT) is a browser-based 3D building editor with **parametric kitchen
cabinets** (runs of modules with sink / hob / oven / fridge compartments, adjustable heights) and a furniture
catalogue. We use it as a **hand-editing front-end**: export a plan, then
interactively raise kitchen cabinets to the ceiling, move the oven to another module, move the couch. `--pull` reads
the edits back as `tirol op` commands, `--pull --apply` writes them into the variant (see the end of this page).

```bash
uv run tirol pascal                 # base plan     -> derived/current/pascal/scene.json
uv run tirol pascal optie_1         # one variant   -> derived/optie_1/pascal/scene.json
uv run tirol pascal --all           # base + every variant
uv run tirol pascal --all --style=tirol_main   # wall / frame colours from another style profile (default tirol_main)
uv run tirol pascal optie_1 --open  # export + push into the local editor + open it in the browser
uv run tirol pascal optie_1 --pull  # save the editor's graph (your edits) + print them as `tirol op` commands, paint included (dry run)
uv run tirol pascal optie_1 --pull --apply   # ... and apply them (owning part / style, checks, report), then git diff --stat
uv run --group shots tirol pascal optie_1 --shots   # pictures at the Blender cameras -> views/pascal/ (see Pictures)
```

**One command to open a plan: `--open`.** It exports, starts the local editor if it isn't running (`pascal start`),
sends the scene to the editor as project **`tirol-<name>`** (`_` becomes `-`: `tirol-optie-1`, title
"Tirol 104 · optie_1") and opens `http://pascal.localhost:<port>/scene/tirol-<name>`. Each plan keeps one project and
one URL; re-running `--open` overwrites that project with a fresh export. `--no-browser` only prints the URL; with
`--all` every plan is pushed. No Load Build dialog, no file picker.

**Your edits are saved before an overwrite.** `derived/<name>/pascal/pushed.json` records the version we sent. If the
editor's version differs on the next `--open` (you edited, or the project existed already), the stored graph is first
written to `derived/<name>/pascal/edited/tirol-<name>-v<version>.json` and `edited/latest.json`. Just viewing a scene
doesn't change its version. `--pull` writes the same files on demand; `edited/latest.json` is what the import reads.
The graph we pushed is kept as `pushed_scene.json`: the baseline a pull is compared with. Reload the browser tab after an `--open`, so an open tab doesn't keep showing (and saving) the old scene.

How it works (`src/tirol/pascal_live.py`): the local editor's own scene API on `127.0.0.1`, no login: `POST /api/scenes`
`{id, name, graph}` creates, `PUT /api/scenes/<id>` `{graph, expectedVersion}` overwrites, `GET /api/scenes/<id>`
returns `{version, graph, …}`. The `pascal` command is used when installed, else `npx @pascal-app/cli@1.1.6`.

The scene files are derived (gitignored, regenerated in < 1 s, byte-identical for the same input). **`model/plan.json`
and `model/variants/*.json` stay the source of truth**: edits made in Pascal are lost on the next `--open` unless you
`--pull --apply` them first (the graph is backed up either way).

## Run Pascal locally — never the hosted workspace

Use only the **local** editor. Do not open the plan in the hosted workspace at `editor.pascal.app`, and do not use
`pascal architect …`, `pascal agent …` or `pascal viewer deploy`: those upload the plan to Pascal's servers or need an
API key.

1. Node: the CLI needs Node **22.23.4+ (22.x), 24.22.1+ (24.x) or 26.12.1+** (Node 25 is refused). Without changing the
   global Node, e.g. `fnm install 24 && fnm exec --using=24 npx @pascal-app/cli@1.1.6 editor`, or
   `npx -p node@24 -p @pascal-app/cli@1.1.6 pascal editor`.
2. `npx @pascal-app/cli@1.1.6 editor` — the first run downloads the web runtime once (~126 MiB, from the Pascal GitHub
   release, into `~/.pascal/runtime/`), starts the editor on `127.0.0.1` and opens `http://pascal.localhost:<port>`.
   Projects live in `~/.pascal/data/pascal.db`. Note: on an *interactive* first `npx` run the CLI also installs itself
   globally (`npm i -g`); run it once with `--no-open` from a non-interactive shell, or accept that.
   `npx @pascal-app/cli stop` stops it.
3. Load the scene: `uv run tirol pascal <name> --open` (above), or by hand: **Settings panel → Load Build** and pick `derived/<plan>/pascal/scene.json`, or **drag the file onto
   the editor**. The *Ready to import* dialog lists the counts (walls, doors, windows, zones, ceilings, items) and runs
   the same checks as `scripts/pascal/validate_scene.mjs`.
4. To keep a copy of your edits: `uv run tirol pascal <name> --pull` (or the editor's save / download); that JSON has
   the same `{ nodes, rootNodeIds }` shape and is what the import reads.

Furniture models are Pascal's own catalogue GLBs, referenced by their public catalogue URL (Pascal's asset CDN), exactly as
the editor stores an item dropped from its catalogue; fetching them sends no plan data. The exceptions are our own
models (next section), which go only to the local editor.

## Own furniture models

Products we picked get our own model instead of a stretched catalogue one: the same styled builders as the Blender
renders (`scripts/blender/furniture.py`), exported once per library key to `assets/furniture/<key>.glb`:

| Library key | Model | Size (w × h × d) |
|---|---|---|
| `sofa_fat_joe` | Loods 5 Fat Joe L-sofa, ochre tufted velvet, dark plinth (scatter cushions left out) | 1.69 × 0.685 × 3.19 m |
| `armchair_luca` | Bronx71 Luca armless lounge chair, 3 channels, peach chenille | 0.91 × 0.74 × 1.07 m |
| `armchair_evani` | Sklum Evani lounge chair, chrome tube sled frame, tapioca-beige chenille | 0.85 × 0.80 × 0.94 m |
| `armchair_plump` | Nous Living Plump, legless/armless ruched lounge chair, bronze `#7A532E` (2026-12-08) | 0.90 × 0.80 × 0.90 m |
| `dining_chair` | Mondo Collection Cubu, polished-nickel tube frame, cognac leather (2026-12-08); file `dining_chair_cubu.glb`; also every generated chair at a table | 0.45 × 0.77 × 0.61 m |
| `dining_table_organic` | the owner's table (2026-12-10): pebble top (`organic_outline`) with a rounded edge on one oval pedestal + two round legs, grey-blue gloss lacquer `#A1B2B1`; **no chairs** (the Blender table adds them) | 2.40 × 0.75 × 1.10 m |

```bash
uv run python scripts/build_item_glbs.py                 # rebuild all (Blender --background, ~5 s; no render, no queue)
uv run python scripts/build_item_glbs.py sofa_fat_joe    # just one
```

- The GLBs are **committed** (15–80 KB each, reproducible: the same builder gives the same bytes), so the export works
  without Blender. Rebuild after changing a builder in `furniture.py`, and commit the new file. They are not render
  inputs (renders build the furniture procedurally), so the render-skip stamp ignores them and
  `scripts/blender/build_item_glbs.py`.
- Model frame: origin = the item's footprint centre on the floor, rotation 0, glTF +y up, front +z (= Pascal's item
  front); built at the library's default size.
- Export (`OWN_GLBS` in `src/tirol/pascal.py`): when the file exists, the item becomes **one** `item` node with
  `asset.src = "artifact://<sha256 of the file>"`, `source: "mine"`, `dimensions` = the GLB's bounding box (read from
  its glTF JSON chunk), scale 1 (stretched by item / library size only if a variant resizes the item), at the item's
  footprint centre and rotation, with the usual `metadata` (`tirol_id`, `tirol_type`, `footprint_mm`, `model`). The
  L-sofa is then one item, not the two-sofa split. Without the file the catalogue mapping below is used.
- The scene lists the files in `site.metadata.tirol_export.artifacts` (`[{sha256, path}]`). `--open` uploads each one
  before the scene: `HEAD /api/artifacts/<sha256>`, and when missing `PUT` the raw bytes (content-addressed, no login;
  a re-upload is harmless). A plain export (no `--open`) still writes the `artifact://` refs: **the model only appears
  in an editor after `--open`** (loading `scene.json` by hand into an editor that never received the file shows a
  missing model). A rebuilt GLB has a new sha256, so re-export (`--open`) after a rebuild.
- `data:` URIs are refused by the scene schema (`AssetUrl` allows `artifact://<64 hex>`, `https://`, …), hence the
  artifact store.

## Validation

Every export is checked against Pascal's own zod schemas, outside the repo:

```bash
mkdir -p "$TMPDIR/pascal-validate" && cd "$TMPDIR/pascal-validate" && npm init -y && npm i @pascal-app/core@1.1.6
cd -   # back in the repo
PASCAL_CORE_DIR="$TMPDIR/pascal-validate/node_modules/@pascal-app/core" \
  node scripts/pascal/validate_scene.mjs derived/current/pascal/scene.json derived/optie_1/pascal/scene.json
uv run tirol ci          # step "pascal schema": exports current + active variants to a temp dir and validates them
```

`tirol ci` (step `pascal schema`, `src/tirol/pascal_validate.py`) and `tests/test_pascal.py` find the core through
`PASCAL_CORE_DIR`, else the `$TMPDIR/pascal-validate` folder above. Without Node or the core the step prints
`SKIPPED: …` with the install command (it does not fail); a core at another version than `PASCAL_CORE_VERSION` fails.

The script parses every node with `AnyNode`, flags fields the schema would silently drop (typos), and runs
`validateBuildJson` — the pre-flight of the editor's Load Build dialog (envelope, parent/child links, openings inside
their wall). 2026-12-06, `@pascal-app/core` 1.1.6: all nodes of `current` (67) and `optie_1` (101) pass, no Load
Build errors or warnings. The pytest suite additionally checks the coordinate mapping, wall handedness (Pascal's own
wall-body formula vs `wall_solid`), opening and item positions, and the cabinet-run rules of
`packages/nodes/src/cabinet/validation.ts` (tier match, modules contiguous, no overlap).

## Coordinates

Pascal works in metres, y up, floor plane `[x, z]`; its top view shows +x to the right and +z downwards. Plan mm
`(x, y)` → Pascal `[x / 1000, −y / 1000]`, heights → `y / 1000`. The plan therefore looks like our plan PNGs (street at
the bottom, garden at the top, party wall on the right), **not mirrored**. Because one axis flips:

- walls: our wall is a *face* path + thickness grown `left`/`right`. Each path segment becomes one centred Pascal
  wall (no `justification`) on the wall's **centreline** (the face shifted half the thickness to the grow side, mitred at
  bends), so the faces still land where plan.json has them. Pascal joins walls by
  these lines (ends within 8 cm, or an end on another wall's line), while ours meet face to face; so every free end
  that touches another wall (or crosses it, or meets it diagonally at an L corner) is moved along its own line to
  that wall's centreline (`wall_lines`). L corners then share one point and tees end on the through wall's line.
  Door/window positions follow the moved start. Ends Pascal would still see as loose (its mitering joins only ends
  on one 1 mm grid point or within 1 mm of another wall) are then closed by `_close_loose_ends`: a wall whose free
  end the loose end continues in line is lengthened to it (e.g. the WC side wall up to the pipe shaft, the 1985 rear
  wall onto the party-wall line, the rear cupboard leg onto the dining facade), else it welds onto a loose end within
  3 cm, else it is lengthened up to 10 cm (face to face) onto the wall ahead. Short load-bearing pillars
  (`is_pillar`, e.g. `W_shed_pillar_*`) are exported as plain rectangular `column` nodes, not walls. The only ends
  left loose are free-standing ones with no wall within 30 cm (against the stair or a cabinet, which are not walls
  in Pascal): the hall stair stub in `optie_1`, the stair wall's front end in `optie_2`, the cabinet-strip door
  panel in `optie_3`. `test_wall_ends_are_joined` checks this with Pascal's own rule;
- rotations: our rotation `r` (deg, counter-clockwise, front = local −y) → Pascal yaw `+r` in radians (three.js
  `rotation.y`, front = local +z). Same number, because the flip of y and of the front axis cancel;
- to read a Pascal position back: plan x = X × 1000, plan y = −Z × 1000;
- north: plan up (+y, Pascal −z) points at compass bearing `A` = `site.garden_azimuth_deg` (≈78°, see
  `docs/measurements.md`). Pascal's `northRotation` is true north measured clockwise from plan up, so
  `northRotation = radians((360 − A) mod 360)` (`north_rotation` in `pascal.py`). Check: A = 90 (garden east) → north
  270° clockwise = 90° to the left of plan up, as on a map turned with east at the top.

## What maps to what (`src/tirol/pascal.py`)

| Plan | Pascal | Notes |
|---|---|---|
| — | `site` → `building` → `level` | level height = floor-to-floor (2.70 m, `levels`) |
| `site.garden_azimuth_deg` (compass bearing of +y) | `site.northRotation` (rad) | true north clockwise from plan up = (360 − bearing) mod 360: 78° → 282° (the editor's `northDeg`); drives the editor's sun and floor-plan compass |
| wall (face path, thickness, grow) | one centred `wall` per segment on the centreline, free ends snapped to the wall they meet | height from plan.json; see the coordinate notes; colours under [Finishes](#finishes-style-and-glass-doors) |
| opening `door` / `door_pair` / `sliding_door` | `door` child of its wall segment: hinged / `french` 2 leaves / `sliding` | `position` = centre, wall-local metres from the segment start; swing not mapped (kept in `metadata.swing`); `leaf: "glass"` → glazed leaves |
| opening `opening` (passage) | `door` with `openingKind: 'opening'` | frameless hole, no leaf |
| opening `window` | `window` (`fixed`), centre height = sill + h/2 | glazing to the floor = sill 0 |
| room | `zone` (polygon, name, `ceilingHeight`, `spaceRole: room`) + `ceiling` at the room's height | 2.45 house, 2.35 extension, 2.12/2.13 rear cupboard |
| fixture `F_stair` (risers, `turn`, `turn_steps`) | native `stair` (+ `stair-segment` children): straight flight + square winder | see [Stair](#stair) |
| room floor | `slab` (`slab_<room>`, `zoneIds` = its zone), top `elevation` 0 = finished floor (+ the variant's `floor_buildup.added_height_mm`), `thickness` 0.25 (estimate: system floor + screed) | one per room; overlapping rooms (stair in the living room) are cut, smallest room first, so each spot has one slab top (no z-fighting). Gives a real floor surface to paint; `metadata.zone` = the room's zone (decides `floor` vs `terrace` when paint is pulled back) |
| `kitchen_run`, `kitchen_island`, `kitchen_peninsula`, `kitchen_counter_through_wall` | `cabinet` run, `runTier: base`, worktop | islands: 600 modules at the front + worktop overhang behind (`countertopBackOverhang`), finished back/ends |
| `kitchen_run_tall` | `cabinet` run, `runTier: tall` | carcass = h − 100 plinth |
| `wall_cabinets`, `tall_wall_cabinet`, `ufh_manifold` | `cabinet` run, `runTier: wall`, hung at `z0` | |
| run `features` | `cabinet-module` children | sink 800 (door + `sink`), hob 800 (drawers + `cooktop-induction`), dishwasher 600, oven / compact oven 600 (oven tower: drawers + `oven` + `microwave` + door), fridge / freezer 600 (`fridge-single`); the rest is ~600 drawer bases (base) or larder doors (tall) |
| single units (`sink_unit`, `hob_unit`, `dishwasher`, `oven_column`, `fridge_tall`) | one-module run | |
| furniture, sanitary | catalogue `item` scaled to our w × h × d | sofa → `sofa`, armchair → `livingroom-chair`, tables → `dining-table` / `coffee-table`, desk → `office-table`, wardrobe → `closet`, TV unit → `tv-stand`, toilet / basin / shower / bath / washing machine … |
| `sofa_fat_joe`, `armchair_luca`, `dining_table_organic` | one `item` with our own model (`artifact://<sha256>`) | see [Own furniture models](#own-furniture-models) |
| `dining_table_*` | the table (catalogue `dining-table` or own model) + one chair per seat (our own Cubu model when `dining_chair_cubu.glb` is built, else the catalogue `dining-chair`), all in one collection | seat positions and yaw come from `src/tirol/design/seating.py` (`dining_chair_slots`), the same helper the Blender builders use (styled and neutral): organic 3 + 3 + 1 + 1 = 8, `_4` 4, `_6` 6 (+2 ends when w >= 2.0), oval 8, round 4 (6 for D140); rotated with the table, facing it. Not generated when the variant has an explicit `dining_chair` item within the table's ring (half length + 0.6 m; `seating.has_own_chairs`, the same rule in both Blender paths) |
| `plant_hanging` | catalogue `indoor-plant` shrunk (0.8 x footprint wide, 0.6 m tall) and lifted: `position` y = `z0 + h - 0.35` m (pot bottom, just under the bracket) | no hanging model in the catalogue; the bracket and trailing strands are not shown (Blender has them) |
| `pendant_light` | catalogue `ceiling-lamp` (`attachTo: ceiling`, with its light) as a **child of the room's `ceiling`** | see [Wall and ceiling items](#wall-and-ceiling-items): hangs from the ceiling of the (smallest) room its centre is in, top on the ceiling, bottom at the library `z0` (1.82 m) |
| `wall_art` | catalogue `picture` (`attachTo: wall-side`) as a **child of the wall segment** behind it | on the face towards the room, bottom at `z0`; the variant's `color` is not mapped (Pascal's picture print) |
| `tv_wall` | our own flat-panel model `assets/furniture/tv_wall.glb` (`attachTo: wall-side`) on the wall segment behind it | no foot (the catalogue `television` stands on one; it is only the fallback when the GLB is missing) |
| `sofa_l`, `sofa_chaise_l` (L) | two `sofa` items (main run + return leg) in one collection | together they cover the L footprint exactly |
| built-in storage without a catalogue match (`bench_cabinet`, `coat_cabinet`, `hp_indoor_unit`, …) | one-module `cabinet` run | a parametric box you can resize |

- Every node is named `<id> · <name>` (e.g. `K_island · Kitchen island`, modules `K_island · 3 Induction hob`) and
  carries `metadata.tirol_id` (+ `confidence`, `source`, item `tirol_type`, module `roles`, the original
  `footprint_mm`). Keep the id in the name when you duplicate or replace something, so the import can match it.
- Ids are stable: `<type>_<slug of our id>` (`wall_w-front`, `wall_x-rear-kitchen-s2`, `cabinet_k-island`,
  `cabinet-module_k-island-m3`, `item_l-sofa-main`).
- `site.metadata.tirol_export` records the plan name, the Pascal version and what was left out.

## Wall and ceiling items

Pascal 1.1.6 hosts an item on a wall or a ceiling through its asset's `attachTo` (`wall`, `wall-side`, `ceiling`;
`@pascal-app/core` `schema/nodes/item.js`) and the node's **parent**: the item is a child of the wall or ceiling node
and its `position` is in that host's frame (the same frames the core's `place_items` writes,
`agent-operations/place-items.js`). The catalogue has `ceiling-lamp` (pendant, with a light effect), `recessed-light`,
`picture`, `round-mirror`, `shelf` …; its only TV (`television`) stands on a foot.

- **Ceiling** (`pendant_light`, `add_ceiling_item`): parent = `ceiling_<room>` of the room whose polygon holds the
  item centre (the smallest when rooms overlap); `position` = [plan x, y, plan z] with x / z in level metres and y
  relative to the ceiling plane. It hangs with its top on the ceiling, its bottom at the library `z0`, so the
  catalogue lamp (0.55 × 0.86 × 0.55, cord + shade) is scaled to w × (ceiling − z0) × d: 0.53 m drop under the
  2.35 m extension ceiling, 0.63 m under 2.45 m; `position` y = −drop. `metadata.host` = the room id,
  `drop_mm` = the drop. A pendant under no room is skipped.
- **Wall** (`wall_art`, `tv_wall`, `add_wall_item`): the host is the exported wall segment whose body is nearest to
  the item's back centre (`WALL_REACH` 0.3 m; a wall the item centre does not project onto loses to one it does).
  `position` = wall-local [along = projection of the item centre from the segment `start`, bottom = `z0`, face =
  ±thickness / 2], plus `wallId`, `wallT` = along / length and `side`: the wall's local +z (its left from `start` to
  `end`) is its `front`; an item on the other face gets `side: back` and rotation π, so it always faces the room it
  stands in. The centre stays on the segment; a wide item may overhang the segment end where the wall continues
  (the optie_3 TV spans `G_hall_s0` and the collinear `W_entree_solid`). `metadata.host` = the wall id,
  `host_side` = the face. No wall within reach: skipped.
- **TV** (`tv_wall`): our own model, because the catalogue TV has a foot and a wall-side catalogue item would keep
  it. `src/tirol/glb.py` writes it with the standard library (no Blender): a charcoal body w × h × (d − 4 mm) and a
  glossy black screen inset 8 mm on its front, origin at the bottom centre of the **back** (= the wall face), front
  +z, at the library size 1.45 × 0.83 × 0.06 m. `uv run python -m tirol.glb` rewrites it; the file is committed and
  a test checks it matches the generator. It is uploaded on `--open` like the other own models (`WALL_GLBS` in
  `pascal.py`; listed in `tirol_export.artifacts`).

## Stair

Pascal 1.1.6 has a native `stair` node (straight / curved / spiral, `stair-segment` children with an optional `winder`
quarter turn), so `F_stair` is exported as one, from the same layout Blender builds (`src/tirol/stair.py`,
`stair_layout`; Blender reads it from `geometry.json` → `fixtures[].stair`). Data in `model/plan.json` → `F_stair`:
`polygon` (footprint box 920 × 2255, rises towards the rear), `risers` 13 (M22), `turn` `left`, `turn_steps` 5 (M22: "turns
left with the last 5 steps"); storey = `levels.first_floor_finish` (2700), so every riser = 2700 / 13 = 207.7 mm.

- Straight flight = 8 steps over the box length minus the width (going 167 mm), then a `width × width` winder at the rear
  with 5 treads fanned from the turn-side corner (`innerGap` 0, walking line at half width, equal going). The last tread
  is level with the first floor; the flight exits through the living-room side (plan −x).
- The `stair` node sits at the front-edge centre (`position` = [4.74, 0, −2.825]), `rotation` π so local +z (travel) is
  plan +y; `totalRise` 2.7. Pascal's `left` winder turns towards local −x = plan +x here, so the physical left turn is
  exported as `turn: right`. The footprints match Pascal's own `stairSegmentFootprints` / `resolveStairWinder` to the mm
  (checked in Node, 2026-12-07). Every variant carries the fixture, so all plans export it.
- Blender (`build_stair` in `scripts/blender/build_model.py`): a tread slab + a riser plate per step from the same
  polygons and elevations; the stairwell lining leaves the turn side open and puts the first-floor landing there.

## Finishes (style and glass doors)

Colours come from a style profile, `--style=<name>` (default `tirol_main`, `model/styles/tirol_main.json`), the same
values the styled Blender renders use; `site.metadata.tirol_export.style` records them:

- walls: `materials.walls.color` (#E8E3DA, warm putty-chalk plaster) in the wall's `slots.a` / `slots.b` (plain
  `#rrggbb` slot values are literal colours in Pascal 1.1.6) on every **interior** face. `frontSide` / `backSide`
  are set too: a face is `interior` when the space 10 cm beyond it lies inside the house footprint, else `exterior`
  (garden / street side of the facades, the neighbour's side of the party wall), which keeps Pascal's exterior finish;
- windows and doors: `materials.window_frames.color` (#E9E2D4, off-white / warm light beige, "gebroken wit") in
  `slots.frame`, `casing-a`, `casing-b` (+ `sill` on windows, `panel` = the door leaf on doors), instead of Pascal's
  dark default frame;
- accent walls: a variant's `walls_paint` entry (`{wall, side: left|right, color}`, `tirol op paint-wall`) paints
  that face of every segment of the wall (Pascal face `a` = the right of the plan path direction, `b` = the left),
  interior or exterior, and is recorded in the wall's `metadata.accent`. Blender's styled build gives the same faces
  the style's wall finish in that colour (`paint_faces` in `scripts/blender/build_model.py`). Starter accents
  (2026-12-08): terracotta `#C26450` on the WC side of `W_toilet` (optie_1–3), olive moss `#737E4B` on the TV wall
  `G_hall` (optie_2, optie_3) and on the living side of `W_entree` (optie_1);
- floors, ceilings, kitchen and furniture (`paint_scene`, same mapping as `scripts/blender/furniture.py`): floor slabs
  get the Pascal library parquet nearest to `materials.floor` (`flooring-woodparquet76`; textured, so it reads like
  the Versailles oak far better than a flat colour), storage / technical / utility rooms Blender's terrace grey;
  ceilings `ceiling`; cabinet runs + modules `front` / `carcass` = `kitchen_fronts` (islands, peninsulas, the
  through-wall counter: `kitchen_island_fronts`; box cabinets: `storage_fronts`), `countertop` = `kitchen_worktop` /
  `kitchen_island_worktop`, `plinth` = `metal_hardware`; metallic style materials (the RVS island) become scene
  materials (`materials`, `scene:mat_tirol_*`) with the style's roughness / metalness; catalogue sofas and armchairs
  `sofa_fabric` (pillows `accent_primary` / `accent_secondary`), rugs `rug` + its secondary colour, dining chairs
  `dining_chairs` (accent seats `accent_primary`), stools `dining_wood`. An item's own `color` wins, as in Blender.
  Catalogue surfaces are the models' glTF material names (`slot_body`, `slot_cushion`, ...). Own models
  (`source: mine`, e.g. the Fat Joe) keep the materials baked into their GLB;
- glass doors: an opening with `leaf: "glass"` in plan.json / the variant gets `segments` = one full-height `glass`
  segment per leaf and slim stiles (`contentPadding` 0.07 m). Set in the data: the garden doors `O_dining_doors` and
  `O_kitchen_doors` (plan.json, every plan) and the hall door (`O_living_hall_new` + `O_glass_door` in optie_1,
  `O_hall_glass_door` in optie_2 / optie_3, `O_living_hall` via `openings_modify` in optie_4). The Blender build reads
  the same `leaf` (neutral: a glass pane; styled: frame + glazing), so both show the same doors as glass;
  `test_doors_in_glass_walls_are_glass_in_the_data` keeps doors in glass partitions marked.

## Doing the three edits

- **Raise kitchen cabinets to the ceiling**: select a module (or the run) and raise *Carcass height* (max 2.40 m), or
  add a top cabinet / trim (`topFinish`). Pascal's "to the ceiling" helpers measure against the **level height**
  (2.70 m floor-to-floor), not our room ceiling: in the extension (2.35 m) set the carcass to 2.35 − 0.10 plinth =
  2.25 m by hand. The ceiling nodes show where the ceiling is.
- **Move the oven**: in the tall run (`K_tall_col` in optie_1) the oven tower is its own module; swap compartments
  between modules or drag the module along the run.
- **Move the couch**: drag the sofa item; the Fat Joe is one item (own model); a catalogue L-sofa (`sofa_l`) is two
  items grouped in a collection, move both.

## Painting: finishes back into the variant / style

Paint in the editor (the brush, or a node's *Finish* field), then `tirol pascal <v> --pull`. It compares the
pulled graph (`edited/latest.json`) with what we pushed (`pushed_scene.json`, else `scene.json`; only paint is compared, so moving things
since the push does not matter) and prints `tirol op paint` commands next to the geometry ops (see *Import back*); `--apply` runs them (each one re-runs the
checks, like any op). `src/tirol/pascal_paint.py` (`paint_ops(pushed, edited, variant)`), tests
`tests/test_pascal_paint.py`. Phase 3's `--pull --apply` calls the same function.

**What Pascal stores.** Paint lands in the node's `slots.<role>`: walls `a` / `b` (+ skirting / crown / chair rail),
slabs and ceilings `surface`, cabinet runs *and* each module `front` / `carcass` / `countertop` / `plinth` / ...,
doors and windows `frame` / `panel` / `casing-a` / `casing-b` / `sill`, items their model's surface names. A value
is `#rrggbb` (what we export), `library:<id>` (a library material: colour = its preview colour from
`src/tirol/pascal_materials.json`, regenerated by `scripts/pascal_material_library.py`; textured ones such as
parquet are flagged as approximated) or `scene:<id>` (an exact-hex paint: the graph's
`materials[<id>].material.properties.color`). `set_zone_intent`'s zone `floor.finish` counts as paint on that room's
slabs.

**Where it goes** (what Blender's styled renders read):

| Painted in Pascal | Becomes |
|---|---|
| every interior wall face, one colour | style material `walls` (`tirol op paint <v> walls #… --style tirol_main`) |
| every segment of one wall face (interior or exterior), one colour other than the plaster | accent `tirol op paint-wall <v> <wall> #… --side left\|right`; painting an accent face back to the plaster colour removes it (`none`) |
| every floor slab except the storage / technical / utility rooms (Blender's fixed `terrace` floor), one colour | style `floor` |
| every ceiling, one colour | style `ceiling` |
| every door / window frame, casing, sill and door leaf, one colour | style `window_frames` |
| the stair (treads / body) | style `stair` |
| every module front of one cabinet run / island / box cabinet, one colour | that item's `color` (`--part <slot>` of its part) |
| a furniture item, one colour | that item's `color` (`--part <slot>`) |

The style is the one the scene was exported with (`site.metadata.tirol_export.style`); a style op changes every
variant rendered in that style. **Printed as notes, not applied** (the format has no place for them yet; Blender
draws every floor with `floor`): part of a wall face (some segments only), some rooms only, a single module's front (an item has one front colour: paint all its modules, back runs of an
island included), worktop / carcass / plinth, generated dining chairs (style `dining_chairs`), two colours on one
item, unknown values and paint reset to the editor's default.

**The "12 of 34 walls" limit** (research, 2026-12-07) is the MCP `paint` tool's `role: "interior"`: Pascal refuses
(`side_unknown`) a wall whose face lies in a room for part of its length only, whatever its stored sides. The brush
in the editor paints a face directly, and the pull reads `slots.a` / `slots.b` whatever wrote them, so it is not a
limit for painting by hand. A script must name the face (`a` / `b`); the export marks each face `interior` /
`exterior` (`frontSide` / `backSide`) and paints the interior ones, so `slots` shows which face is which. Cabinet
fronts are per module (`paint role:"front"` on a run only paints its end and back panels): paint the modules.

## Known gaps (spike)

- Not exported: the WC ceiling box (fixture `F_wc_ceiling_koof`), the slatted screen, bike parking, scale figures.
  They are listed in `site.metadata.tirol_export.skipped`. (Pendants, wall art and the wall TV are exported since
  2026-12-07: [Wall and ceiling items](#wall-and-ceiling-items).)
- A pendant over a long island is the round catalogue lamp stretched to the island pendant's width (no linear
  pendant in the catalogue); the wall art shows Pascal's own picture, not our colour.
- Door swing / hinge side is not mapped (Pascal defaults); our swing is in `metadata.swing`.
- Catalogue models are scaled non-uniformly to our sizes, so arms / legs stretch; a round table is a scaled
  rectangular table; a catalogue L-sofa is two straight sofas (our own models avoid this for the picked products).
- Freezer columns use `fridge-single` (Pascal has no freezer-only compartment); the compact combi-microwave is
  Pascal's `microwave` compartment.
- Pascal may rebuild room zones / floors from the walls on load; the zone polygons are ours.
- 2026-12-06: `current` and `optie_1` pushed with `--open` and opened in the local editor (1.1.6): walls, rooms and
  furniture load; the editor reports a few wall ends as not joined (the in-line walls listed under Coordinates).
- 2026-12-07: floor slabs + `northRotation` added; all exports pass `validate_scene.mjs` (1.1.6). `optie_3` pushed
  with `--open`: the stored scene has its 10 slabs and `northRotation` 4.9218 (282°); floors render inside the rooms.
- 2026-12-07: wall ends closed (`_close_loose_ends`) and pillars as columns. Pushed `current` (no "wall end isn't
  joined" warning) and `optie_1` (one warning: the hall stair stub's end against the stair, by design).
- 2026-12-07: hosted items (pendants on ceilings, wall art and the wall TV on walls). `optie_1`–`optie_3` pass
  `validate_scene.mjs` with no warnings; `optie_2` pushed to a scratch project (`tirol-zz-hosted-check`, so the
  `tirol-optie-2` project was left alone): both pictures hang on the living-room side of `W_left` above the sofa, the
  TV hangs flat on the living-room face of the entrance wall (no foot), the island pendant hangs from the kitchen
  ceiling; no console errors.

## Mixes and part tags

`uv run tirol pascal --mix optie_2 --shed tall_cabinets --open` pushes a mix-and-match variant as its own project
(`tirol-_mix_optie_2_shed-tall_cabinets`). Every node a part owns carries `metadata.tirol_part` ("slot/part", or
"tweaks") next to `tirol_id`, so the import knows which file an edit belongs to ([ops.md](ops.md)).
Pull a mix with `--mix … --pull [--apply]` or its `_mix_…` name: with `--pull`, `--mix` reuses the existing mix
instead of re-composing it (that would drop the tweaks a pull applied). `--mix … --open` *does* re-compose, so push an
edited mix again by its `_mix_…` name. A pulled edit to a node a part owns lands in that (shared) part file, as with
any `tirol op`.

## Import back (`--pull [--apply]`, done 2026-12-07)

```bash
uv run tirol pascal optie_2 --pull             # fetch the editor's graph, print the edits as `tirol op` commands
uv run tirol pascal optie_2 --pull --no-fetch  # the same from the last saved edited/latest.json (no editor needed)
uv run tirol pascal optie_2 --pull --apply     # run them: each op edits its owning part, re-runs the checks
```

`src/tirol/pascal_pull.py` compares the graph we pushed (`pascal/pushed_scene.json`; the last export `scene.json` if
the scene was pushed before this existed) with `edited/latest.json`, node by node (Pascal ids are stable, derived from
`metadata.tirol_id`), in plan mm: item `x, y` = (X × 1000, −Z × 1000), rotation = yaw in degrees. Differences under
5 mm / 0.5° are float noise. Each op prints as a runnable command with the reason, and `--part <slot>` from
`metadata.tirol_part` (none for base-plan nodes: they go to the recipe's tweaks).

| Edit in Pascal | Op |
|---|---|
| item or cabinet run moved / turned / raised | `move-item <id> --dx --dy --drot --dz` (`--dz` = bottom height change, e.g. a wall-hung TV; relative, so a variant edited since the push is not clobbered) |
| run width changed | `resize-run <id> --w --anchor left\|right\|centre` (the end that stayed put) + `move-item` for any rest |
| one appliance module moved / resized | `move-appliance <run> <role> --by [--w]` |
| several modules moved (a swap) | `move-appliance … --remove` for each, then `add-appliance … --offset` (one by one they would collide) |
| appliance module deleted | `move-appliance <run> <role> --remove` |
| wall moved (every segment by the same vector) | `move-wall <id> --dx --dy` — flagged: may be structural, joints are listed, not moved |
| door / window slid along its wall | `move-opening <id> --dx --dy` |
| item / run deleted | `remove-item <id>` |
| new catalogue item, or a copy of one of ours | `place <type> --x --y --rot [--w --d]` — flagged: nearest library type (same catalogue model, closest w × d) |
| new cabinet run | `place kitchen_run\|kitchen_run_tall\|wall_cabinets … --w` — flagged: appliances are not copied |

**Listed as unmapped, never applied:** walls drawn freehand (with their centreline in mm, for `op add-wall`), a wall
end dragged on its own, deleted walls / openings / pillars, opening width / height / sill, a wall's thickness or
height, resized furniture (scale), run depth / carcass height, a module's compartments (drawer → sink …), back runs of
an island and L-sofa legs or generated dining chairs moved on their own, rooms / slabs / ceilings, stairs and every
other Pascal-only field. Fields the editor adds that were not in the push are ignored.

**Paint is separate.** Material / colour fields (`slots`, `material(s)`, `color`, …) are never compared here; phase 4
(`tirol.pascal_paint.paint_ops`, when present) appends the `paint` ops, so the two never double-report.

`--apply` runs the ops in order (walls, openings, resizes, moves, appliances, removals, placements) through
`tirol op`; a rejected op is printed for running by hand, the others still apply. Afterwards the edited graph becomes
the baseline, so pulling again does not apply the same edits twice; `--open` then pushes the updated variant back.
Review `git diff --stat model/` (printed) and `report.md` before committing.

## Pictures (`--shots`)

Pictures from the local editor at the **same cameras Blender renders**, in about 2–3 s per view, no render queue:

```bash
uv run --group shots tirol pascal optie_2 --shots                 # what the editor's project tirol-optie-2 holds now
uv run --group shots tirol pascal optie_2 --open --shots          # export + push first (no system browser), then shoot
uv run --group shots tirol pascal optie_2 --shots --only eye_level,kitchen_to_dining,birdseye
uv run --group shots tirol pascal --mix optie_2 --shed tall_cabinets --open --shots   # a mix, as its own project
```

Output mirrors `views/neutral/`: `derived/<name>/views/pascal/birdseye.png`, `eye_level.png`, `eye/<camera>.png`, and
`shots.json` (per shot: plan-mm camera, lens, Pascal position / target, vertical fov, canvas size, wall mode, seconds;
plus the scene id and version, the version last pushed from here, the Pascal CLI version, browser and the pinned viewer
preferences). Re-running with `--only` updates only those shots in `shots.json`.

- **Setup**: Playwright lives in the optional `shots` dependency group (`uv run --group shots …`). It drives the
  installed **Google Chrome** (`channel="chrome"`, no browser download); without Chrome it falls back to Playwright's
  own Chromium (`uv run --group shots playwright install chromium`). `TIROL_SHOTS_BROWSER=msedge|chromium` picks
  another one.
- **Headless works**: headless Chrome gets WebGPU from the editor (checked on 1.1.6, macOS). `TIROL_SHOTS_HEADED=1`
  shows the window, for debugging.
- **Push or not**: `--shots` alone does not export or push; it shoots the project as the editor holds it, so it shows
  unpulled hand edits too, and prints a note when the stored version differs from the one last pushed from this
  checkout (`edited_since_push` in `shots.json`). Add `--open` to shoot the variant as committed (that overwrites the
  project, after backing up its edits, like any `--open`).
- **Cameras** (`cameras_for`): a variant gets `birdseye` (from the footprint: `(cx − 8, miny − 8, 14)` m →
  `(cx, cy − 0.3, 0)`, lens 38), `eye_level` (the variant's `camera`, else Blender's `DEFAULT_EYE_LEVEL`) and
  `eye/<name>` for its `cameras` plus Blender's `DEFAULT_NAMED_CAMERAS` (`dining_to_shed`); the base plan gets
  `living_to_garden`, `birdseye_cutaway` and `eye/dining_to_shed`. The two camera tables are read from
  `scripts/blender/build_model.py` itself (with `ast`; it imports `bpy`), and a test pins the bird's-eye formula to its
  source, so the two cannot drift silently.
- **Frame**: eye views 1440 × 960 (3:2, Blender's 960 × 640), the bird's-eye 1440 × 1080 (4:3), portrait cameras
  (`orientation: portrait`) 960 × 1440. Plan mm (x, y, z up) → Pascal m `[x, z, −y]`; the Blender lens (36 mm sensor,
  fitted to the longer side) → the vertical fov of the actual canvas.
- **Viewer settings are pinned** in the capture browser's own profile (localStorage `viewer-preferences`, written
  before the editor loads): midday, *fair* weather, shadows and textures on, quality *high*, walls **cut away** for the
  bird's-eye (as Blender's) and **full height** for the eye views (one page load per wall mode); "Follow Pascal" is
  turned off, so another MCP session cannot switch the tab to its own project. The sun still follows **today's date**
  (Pascal has no date setting), so light differs by season. Your own browser's settings are not touched.
- **Items on cut-away walls are hidden** in the bird's-eye shots. Pascal's cut-away lowers a wall but leaves what
  hangs on it (pictures, the wall TV) at full height, floating and mostly seen from behind (optie_2: `L_art_1/2` above
  the sofa, `L_tv`). The capture hides the item groups below every wall mesh with `userData.wallHidden` just before it
  reads the canvas. Catalogue models are *also* drawn through Pascal's shared `item-batch` meshes (three.js
  `BatchedMesh`), so the batch instances with the same world matrix as a hidden item's meshes are hidden too
  (`setVisibleAt`); hiding only the group left the two pictures standing behind the sofa. `shots.json` records both
  counts per shot (`hidden_cut_wall_items`, `hidden_batch_instances`). Eye views hide nothing.
- **How** (`src/tirol/pascal_shots.py` + `pascal_shots.js`): open `http://pascal.localhost:<port>/scene/tirol-<name>`,
  click *Preview*, find the react-three-fiber state by walking the React fiber tree, set `camera.fov` and
  `controls.setLookAt(...)` (camera-controls), hide the overlays with CSS, wait 2 s (3 s after a resize), read
  `canvas.toDataURL()` and pass the PNG straight back through Playwright. The tab's URL is checked before and after
  every view (another session could have switched it).
- **Fragile by design**: it reaches into Pascal internals. It refuses to run when the running editor is not
  `pascal_live.CLI_VERSION` (1.1.6) and fails with a clear message when the r3f camera state is not found. Smoke test:
  `TIROL_PASCAL_LIVE=1 uv run --group shots pytest tests/test_pascal_shots.py` captures one view (needs the editor and a
  `tirol-optie-2` project); the other tests (conversion, fov, camera list) always run.
- Not a replacement for Blender: no bounce light, Pascal's catalogue stand-ins, missing items (see
  [Known gaps](#known-gaps-spike)). The local MCP `view_scene` returns `view_unavailable` in 1.1.6; revisit when it gets
  a local renderer ([research](../research/pascal_vs_blender/README.md)).
