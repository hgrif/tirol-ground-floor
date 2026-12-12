# Tirol 104 — Codebase & Implementation Review

*Date: 2026-12-12*

**Scope reviewed:** ~38,600 LOC across `src/tirol/` (50 modules), `scripts/` (35 scripts incl. Blender & FreeCAD), `tests/` (36 test files), `model/`, `pyproject.toml`, `.pre-commit-config.yaml`, and `.github/workflows/ci.yml`.  
**Baseline health:** Local CI (`tirol ci`) passes (`504 passed, 6 skipped`, `ruff check`, `ruff format`, repo hygiene, derived sync, and Pascal schema validation all green).

> [!NOTE]
> The codebase has a strong engineering foundation: data-driven geometry (`model/plan.json` + Pydantic variant/part/lighting/style schemas), clean output centralization (`paths.py`), deterministic 2D/3D verification, a machine-wide render queue, and a fast 504-test suite. The improvements below target **verified live bugs**, **cost/concurrency/security gaps**, **multi-backend drift**, and **architectural bottlenecks** that will compound as variants, measurements, and renders evolve.

---

## Priority Overview

| Priority | Theme | Key Impact |
|---|---|---|
| **P0** | Live correctness, data-integrity & check bugs | Wrong outputs in `optie_5` drains, `model/plan.json` log/heights, walkway/structure/`fit` checks, broken `tirol mix --save`, silent edit loss on `--pull --apply` |
| **P1** | Cost, concurrency, cache & security hazards | Gemini budget-cap bypass & race, stale/racy Blender render cache, FreeCAD/Matplotlib parallel races, silent Blender script failures, XSS / path-traversal edges |
| **P1/P2** | Blender, CAD & lighting implementation drift | Broken GLB backsplash UVs, un-restored `.blend` visibility, dead PBR bump nodes, wrong CAD symbols on active items, lighting check/render bugs |
| **P2** | Architecture & single-source-of-truth refactors | 6 monoliths (1,000–2,800 LOC each), shotgun surgery around `library.py`, AST/regex scraping of `build_model.py`, 13 private cross-package imports |
| **P2/P3** | Tests, dependencies & CI hygiene | Live `model/` mutation in tests, large untested modules, unused/undeclared deps, narrow Ruff lint rules |

---

## P0 — Live Correctness, Geometry & Data-Integrity Bugs

### 1. Design Checks & Placement (`tirol.design`)
- **Islands/peninsulas silently skipped by drain checks (live in `optie_5`)** — [`apply.py`](../src/tirol/design/apply.py#L69-L76), [`library.py`](../src/tirol/design/library.py#L62-L67)  
  `PlacedItem.has_drain` checks `if not self.lib.drain: return False` *before* checking counter features, and `kitchen_island`/`kitchen_peninsula` default to `drain=False`. As a result, `K_island_o5` (`dishwasher` + `sink`) is omitted from `derived/optie_5/report.md` and `plan.png`. Also unify drain roles (`("sink", "dishwasher", "tap")`) across `apply.py:75`, `checks_rooms.py:302`, and `render_plan.py:135`.
- **Walkway graph teleports across narrow/blocked openings (live in `optie_1`, `optie_4`)** — [`checks_space.py`](../src/tirol/design/checks_space.py#L173-L209), [`checks_common.py`](../src/tirol/design/checks_common.py#L264-L265)  
  `_RouteGraph.__init__` bridges *every* `d in ctx.passable`, including `d.kind == "opening"` (even though `_walk_free` explicitly says openings should be measured by erosion, not bridged). Also `ctx.passable` omits `sill <= 0` (treating serving hatches as walkable doors), and `depth = r + 400` lets routes jump over a shallow cabinet blocking a doorway.
- **`tirol fit` reports `FITS` (exit 0) for 90–100% blocked clearances** — [`fit.py`](../src/tirol/design/fit.py#L41-L151), [`checks_space.py`](../src/tirol/design/checks_space.py#L161)  
  `fit.py` puts `"clearances"` in `HARD_CHECKS` and checks `severity == "error"`, but `check_clearances` only ever emits `"warning"`. Severe clearance violations (`margin < -u`) should return `does not fit`.
- **`check_structure` ignores `walls_modify` and uses a stale hardcoded pier range** — [`checks_rooms.py`](../src/tirol/design/checks_rooms.py#L332-L399)  
  1. Moving or thinning load-bearing walls via `walls_modify` (`tirol op move-wall`) emits zero structural warnings.  
  2. Removing `W_rear_orig` emits two duplicate warnings (missing `elif`/`continue` at lines 341–353).  
  3. Hardcoded `PIER = (2600.0, 3230.0)` disagrees with site-measured `plan.json` (`2606..3202`, off by 28 mm); derive it from `av.base`.
- **Decor trial collision & support bugs** — [`trials.py`](../src/tirol/trials.py#L133-L200)  
  `wall_support()` filters `height > it.z0` instead of `height >= it.z0 + it.h` (art sticking above a half-wall reads 100% supported); `check_trial()` checks `fp.intersection(g)` against a *global* `solid` union, creating cross-wall false positives in doorways and ignoring window openings (`z0 > 0`).

### 2. Measurements & `model/plan.json` Integrity
- **Re-running `apply-measurements` wipes historical `fields` diffs (already manifested in `plan.json`)** — [`apply_measurements.py`](../src/tirol/apply_measurements.py#L173-L237)  
  Unchanged cumulative CSV readings produce empty `res.changes` and overwrite `meta.measurement_log[id]["fields"]` with `{}` — **40 of 42** non-check entries in `model/plan.json` have already lost their diffs. Additionally, `complete` vs `partial` status ignores fields measured in prior sessions (`measured_by`).
- **Global mutable `SlantWall.residuals` leaks `_probe()` state** — [`measurements.py`](../src/tirol/measurements.py#L311-L318), [`apply_measurements.py`](../src/tirol/apply_measurements.py#L165-L223)  
  `SPECS` is a module singleton; `_probe()` mutates `SlantWall.residuals` and a subsequent `apply()` with `< 2` slant-wall readings never clears it, leaking stale warnings. Return diagnostics from `apply()` instead of mutating `self`.
- **Openings exceed wall heights in live `model/plan.json`** — [`measurements.py`](../src/tirol/measurements.py#L938-L953), [`validate.py`](../src/tirol/validate.py#L39-L50)  
  `M21` updates `R_toilet`/`R_meterkast` ceiling height (2471 mm) but leaves `W_toilet`/`W_mk` at 2450 mm (`M47`), while `O_toilet` (`z1=2453`) and `O_meterkast` (`z1=2464`) exceed wall height unchecked. Link those walls to `M21` and validate `0 <= sill`, `height > 0`, and `sill + height <= wall["height"]` in `validate.py`.
- **`render.py` stamps hardcoded stale v0.2 dimensions on `derived/current/plan/plan.png`** — [`render.py`](../src/tirol/render.py#L40-L101)  
  Five `_dim(...)` calls hardcode `5200`, `8400`, `≈2170`, `≈4530`, `≈1620`, and `"v0.2"` despite site-measured values in `plan.json` (`5202`, `8414`, etc.). Derive labels dynamically from `plan`.

### 3. CLI, Edit Ops & Pascal Pull
- **`tirol mix … --save <name>` and `tirol pascal --mix … --<flag> <val>` are broken** — [`mix.py`](../src/tirol/mix.py#L27-L42), [`mix.py`](../src/tirol/mix.py#L90-L106)  
  `parse_choices()` treats any non-slot flag's argument (e.g. `my_variant` after `--save`) as a second positional variant name and raises `SystemExit`. `cmd_mix()` also skips `is_reserved(save)` / path-traversal checks before writing `VARIANTS_DIR / f"{save}.json"`.
- **Unconditional baseline overwrite on failed `tirol pascal --pull --apply` loses edits** — [`pascal_pull.py`](../src/tirol/pascal_pull.py#L775-L780)  
  `pushed_scene.json` is overwritten with `edited` even when `apply(d)` returns failed ops or `d.unmapped` is non-empty, silently dropping rejected/unmapped edits from subsequent diffs.  
  Related verified bugs in `pascal_pull.py`:
  - Deleted parent of a wall-hosted item falls through to world-coordinate `move-item` ([L327-L364](../src/tirol/pascal_pull.py#L327-L364)).
  - Multi-appliance deletions emit ascending `--nth` indices (index shift breaks the second op) and swaps omit `--nth` / `--allow-second` ([L505-L557](../src/tirol/pascal_pull.py#L505-L557)).
  - `leftovers()` uses `ka.keys() & kb.keys()` instead of union `|`, silently ignoring newly added/removed Pascal fields ([L642-L648](../src/tirol/pascal_pull.py#L642-L648)).
- **Six verified bugs in `tirol op`** — [`ops.py`](../src/tirol/design/ops.py)  
  1. Writes modified JSON to disk *before* checking lighting `"item"` references, crashing mid-refresh with `KeyError` on `remove-item` ([L944-L978](../src/tirol/design/ops.py#L944-L978)).  
  2. `_check_features()` always matches the *first* feature of a role, breaking `add-appliance --allow-second` ([L264-L274](../src/tirol/design/ops.py#L264-L274)).  
  3. `_slide()` snaps wall endpoints to *infinite* face lines of unrelated walls across the house (`seg_ok = w["thickness"] > 0` placeholder at [L470-L471](../src/tirol/design/ops.py#L470-L471)).  
  4. `op_move_wall()` writes no-op `{"id": ...}` entries into `openings_modify` on perpendicular moves ([L508-L516](../src/tirol/design/ops.py#L508-L516)).  
  5. `op_resize_run()` can write inverted `back_cabinets` (`start > end`) when shrinking ([L412-L413](../src/tirol/design/ops.py#L412-L413)).  
  6. Bare `op fork-part` (without `--in`) writes files inside read-only `prepare()` and exits with code **1** on success ([L907-L920](../src/tirol/design/ops.py#L907-L920)).
- **Paint pull edge cases** — [`pascal_paint.py`](../src/tirol/pascal_paint.py#L52-L60), [L221-L322](../src/tirol/pascal_paint.py#L221-L322)  
  Repainting all walls including an accented wall freezes the accent instead of emitting `paint-wall ... none`; empty population makes `all(...)` vacuously `True` (L315); `_hex()` accepts signs/underscores (`#-12345`); unused `run()` (L403–425) is dead code.

---

## P1 — Cost Control, Concurrency, Cache & Security Hazards

### 1. Gemini AI Mood Spend & Reliability (`tirol.style`)
- **Unlocked budget TOCTOU race & fragile JSONL ledger** — [`gemini.py`](../src/tirol/style/gemini.py#L152-L168), [L490-L520](../src/tirol/style/gemini.py#L490-L520)  
  The shared `.tirol/gemini_spend.jsonl` ledger has no `fcntl.flock` reservation across worktrees/subagents, so concurrent runs can both pass `spent + estimate <= cap` and overshoot `GEMINI_BUDGET_EUR`. One truncated/corrupt JSONL line breaks `read_ledger()` for all future calls.
- **Budget guard bypass & missing timeout/retry controls in `judge.py`** — [`judge.py`](../src/tirol/style/judge.py#L167-L174), [`gemini.py`](../src/tirol/style/gemini.py#L602-L645)  
  `check_structure()` enforces no budget cap itself, `run_job()` checks `spent_eur() + JUDGE_EST_EUR > cap` *omitting* generation cost, and `judge.py:174` creates `genai.Client()` without `HTTP_OPTIONS` (no timeout, default SDK retries can silently bill multiple times for 1 logged entry).
- **Error-handling & prompt/image accuracy gaps** — [`gemini.py`](../src/tirol/style/gemini.py#L287-L348), [L468-L524](../src/tirol/style/gemini.py#L468-L524), [L820](../src/tirol/style/gemini.py#L820), [`edit.py`](../src/tirol/style/edit.py#L159-L229)  
  - Empty-string image payload logs `ok=True` before crashing in `Image.open()`; `gemini.main()` doesn't catch `APIError` (aborting batches instead of continuing like `edit.py:390`).  
  - `edges_pass()` compares mtime against `geometry.json` instead of `base_render`; `dining_to_living` promises both front and rear site photos in its prompt while `MAX_SITE_PHOTOS = 1` drops the rear photo; `_tier()` in `edit.py` caps at `"2K"`, underestimating/downscaling 4K edits.  
  - Scrub any API-key substring before writing `str(exc)[:300]` into the ledger, and handle inline `#` comments in `load_dotenv()`.

### 2. Render Cache & Parallel CAD Concurrency
- **Render cache has both false hits and false misses** — [`render_queue.py`](../src/tirol/render_queue.py#L139-L200), [`run.py`](../scripts/blender/run.py#L350-L362)  
  - *Missed inputs (stale renders wrongly skipped):* site backdrop photos in `data/converted/tuin/*.png`, imported `src/tirol/stair.py` and `src/tirol/design/seating.py`, and `scripts/blender/items/*.py` (non-recursive `glob("*.py")`).  
  - *Broken existence check:* `is_current()` only checks `any(views.glob("*.png"))` — if `overview.png` exists, missing `birdseye.png`, `eye/*.png`, or gitignored `.blend`/`.glb` files are silently skipped.  
  - *Concurrency races:* `is_current()` runs *before* `render_slot()` (TOCTOU double-render), and `record()` does an unlocked non-atomic read-modify-write *after* releasing `render_slot()`.  
  - *Over-hashing:* reads ~60–70 MB of `assets/` + unrelated styles/catalog scripts into RAM on every check, and `stamp_key()` doesn't canonicalize flag order or `--only a,b` vs `b,a`.
- **Parallel CAD races & silent failure** — [`freecad.py`](../src/tirol/cad/freecad.py#L78-L83), [`librecad.py`](../src/tirol/cad/librecad.py#L80-L187), [`parallel.py`](../src/tirol/cad/parallel.py#L282-L378)  
  - Parallel FreeCAD workers share `/tmp/tirol_freecad_home` (use per-run `TemporaryDirectory`).  
  - `librecad.py`'s `ezdxf` fallback calls non-thread-safe `matplotlib.pyplot` inside `ThreadPoolExecutor` (switch to OO `Figure` + `FigureCanvasAgg`), and silently ignores non-zero `pdftoppm` exits.  
  - `parallel.py:282` always checks `views/neutral/overview.png` even when `--style` is passed.

### 3. Security, Subprocess & Download Hygiene
- **Silent Blender errors & unsafe downloads in asset scripts** — [`fetch_assets.py`](../scripts/fetch_assets.py#L52-L74), [`make_people.py`](../scripts/make_people.py#L34-L71)  
  Neither passes `--python-exit-code 1` to Blender (Python exceptions exit 0, bypassing `check=True`); `make_people.py` fetches `ASSETS_ZIP` over plaintext `http://` with `sha256=None` and unvalidated `z.extractall()`; `fetch_assets.py` trusts remote relative paths without `is_relative_to(tmpd)`; both write non-atomically directly to final paths.
- **Localhost & artifact validation in `pascal_live.py`** — [`pascal_live.py`](../src/tirol/pascal_live.py#L34-L206)  
  Artifact upload reads `ROOT / a["path"]` without `is_relative_to` or `.glb` check (L135); `save_edited` trusts remote `stored['id']` in filenames (L157); `parse_status` accepts non-localhost URLs opened by `webbrowser.open`/Playwright (L34, L203); `_request` doesn't catch `URLError`/`TimeoutError`/`JSONDecodeError` or bypass `HTTP_PROXY` for `127.0.0.1`; `pascal_validate.py:51` lacks a subprocess timeout.
- **Unescaped HTML/JS/XML injection in builders** — [`build_mood_gallery.py`](../scripts/build_mood_gallery.py#L230-L307), [`build_freecad.py`](../scripts/cad/build_freecad.py#L284)  
  `build_mood_gallery.py` embeds raw JSON in `<script>` without `.replace("</", "<\\/")` and interpolates strings into `sec.innerHTML` without escaping; `build_freecad.py` injects `title` into SVG `<title>` without `html.escape()`.
- **Product photo overwrite & silent schema dropping** — [`products.py`](../src/tirol/products.py#L106-L116), [L355-L398](../src/tirol/products.py#L355-L398)  
  `load_product()` silently drops unknown/typo'd keys (migrate to Pydantic `extra="forbid"`); `add_photo()` computes `n = len(iterdir()) + 1` (can overwrite existing photos) and downloads non-atomically; `_print_variant()` crashes with `TypeError` on empty variants.

---

## P1/P2 — Rendering, CAD & Lighting Accuracy Drift

### 1. Blender Pipeline (`scripts/blender/`)
- **Dead PBR bump nodes & leaked glass material** — [`materials.py`](../scripts/blender/materials.py#L41-L82), [L195-L325](../scripts/blender/materials.py#L195-L325)  
  `_add_bump()` returns early when `strength <= 0.05`, silently dropping all bump on `brushed_metal` (`0.03`), `veined_stone` (`0.03`), `terrazzo` (`0.024`), and `solid` while leaving orphan `Noise` nodes. `pattern == "glass"` creates a throwaway material before calling `architectural_glass()`.
- **GLB export breaks vertical-wall tiles (`kitchen_backsplash`)** — [`build_model.py`](../scripts/blender/build_model.py#L2571-L2606)  
  `_world_xy_uvs_for_export()` replaces `Position` with 2D `(x, y)` UVs on *all* materials, zeroing `Z` on `mapping == "wall"` tiles (collapsing backsplashes into horizontal streaks in share-view GLBs).
- **Visibility state corrupted in saved `.blend` + uncleared datablock caches** — [`build_model.py`](../scripts/blender/build_model.py#L2346-L2565)  
  `render_all()` and `render_conditioning_passes()` hide `Openings` glass/frames/doors, `interior_fill` lights, and `ScaleFigures` without restoring them in `try/finally` before saving `model.blend`. Also clear `_ITEM_MATS`, `_PERSON_MATS`, and `_GLB_CACHE` in `reset_scene()`.
- **Active furniture & decor builder bugs** — [`furniture.py`](../scripts/blender/furniture.py#L1947-L2403), [`decor_props.py`](../scripts/blender/decor_props.py#L25-L223)  
  - `wall_tiles` shares one cache key `"wc_tiles_grid_50"` regardless of hex colour (L2390).  
  - `wc_wall_cabinet` draws 4 uneven doors when `w > 1.2` (missing `else`, L2400).  
  - `toilet_floor` renders as wall-hung (L2386); `sofa_corner` has coplanar z-fighting (L2088); `kitchen_run` worktop exceeds `w x d` by 5 mm/side (L1947).  
  - `decor_props.shag_rug()` appends duplicate `ShaderNodeTexImage` nodes on reuse, and `mat()` keys only by `kw.values()[:60]` (omitting kwarg names).
- **Catalog & image script issues** — [`build_furniture_catalog.py`](../scripts/build_furniture_catalog.py#L108-L120), [`render_catalog_decor.py`](../scripts/blender/render_catalog_decor.py#L100), [`make_wall_art.py`](../scripts/make_wall_art.py#L95-L101)  
  In-place `Image.open(p).save(p)` without `im.load()`; palette rebuilt per part instead of once per scene; `make_wall_art.measure()` omits `ImageOps.exif_transpose()` while `crop()` uses `-auto-orient`.

### 2. CAD Hand-Off Drift (`src/tirol/cad/dxf.py` & `scripts/cad/build_freecad.py`)
- **Active items drawn wrongly in DXF** — [`dxf.py`](../src/tirol/cad/dxf.py#L300-L498)  
  `dining_table_round_d140` and `dining_table_organic` draw as bare squares/rectangles without chairs; `kitchen_counter_through_wall` draws zero sink/hob/dishwasher symbols; `sofa_fat_joe_u` draws an L-backrest across the open right chaise; `dining_table_8` gets 6 chairs instead of 8; house dimensions `5200` / `8400` are hardcoded.
- **Stair geometry & coarse wall cuts** — [`build_freecad.py`](../scripts/cad/build_freecad.py#L128-L369)  
  Both DXF and FreeCAD ignore `geometry.json["stair"]` (drawing straight 220 mm flights instead of the 13-riser winder); FreeCAD cuts walls by axis-aligned bbox overlap because `geometry.json` openings omit `"wall"`. Include `"wall"` on exported openings so FreeCAD/Blender/DXF cut only the host wall.

### 3. Lighting & Electrical Plan (`src/tirol/lighting/`)
- **Missing filename/variant check** — [`lighting/model.py`](../src/tirol/lighting/model.py#L174-L178)  
  `load_lighting()` never checks `lp.variant == path.stem` (a copied file silently overwrites another variant's outputs).
- **Check & render accuracy** — [`lighting/checks.py`](../src/tirol/lighting/checks.py#L185-L363), [`lighting/render.py`](../src/tirol/lighting/render.py#L167), [`lighting/model.py`](../src/tirol/lighting/model.py#L294-L299)  
  - Exterior door room selection picks `rids[0]` (depends on room JSON order, can pick `R_toilet` for `O_front_door`).  
  - Linear track checks only warn if the *entire* track is inside a wall and credit 100% of lumens to the anchor room.  
  - Pendant height check ignores `it.z0`; sockets have **zero** placement checks (wall proximity, inside building, out of doorways/glazing); `lighting/render.py:167` colours general-circuit fridge/freezer sockets red as *"dedicated"*; wall lights placed directly on a wall face lose `rotation_deg`.

---

## P2 — Architecture, Modularity & Single-Source-of-Truth Refactors

### 1. Break Shotgun Surgery Around `library.py`
Adding a single furniture item currently requires manual edits across 7+ places (`library.py`, `checks_rooms.py`, `kitchen.py`, `pascal.py`, `dxf.py`, `scripts/blender/{build_model,furniture,build_item_glbs}.py`, `build_furniture_catalog.py`). This has already caused drift:
- `curtain`, `wall_tiles`, and `wc_wall_cabinet` fall through into parametric kitchen cabinet boxes in `pascal.py:1465` (`armchair_mani`, `rug_shag_pink`, `sofa_fat_joe_u` lack `ITEM_MAP` fallbacks too).
- Round/oval tables (`dining_table_round_d140`, `dining_table_oval`) get square collision boxes in `apply.py:145-188` (wasting ~290 mm at each corner).
- Neutral vs styled Blender modes support different subsets of items (`furniture.py` falls back to boxes for `shower`, `bathtub`, `bed_double`, `washer_dryer_stack`, while `build_model.py` skips tall kitchen units, `pendant_light`, `bookcase`, etc.).
- `kitchen_counter_through_wall`, `fridge_american`, and `oven_column` are missing from `checks_rooms.py` aisle/crossing lists.

**Improvement:** Consolidate the 9 append blocks in [`library.py`](../src/tirol/design/library.py) into one declarative registry with `Category = Literal[...]` and semantic traits (`shape`, `kitchen_tier`, `freestanding`, `sanitary_kind`, `tall_unit`), enforce duplicate-key checks, and add a CI test asserting every `LIBRARY` key is handled explicitly in Pascal, DXF, and Blender.

### 2. Decompose the 6 Largest Monoliths

| File | LOC | Recommended Decomposition |
|---|---:|---|
| [`build_model.py`](../scripts/blender/build_model.py) | 2,809 | Extract `_common.py` (shared sRGB/lathe/constants/cache reset), `openings.py`, `stair.py`, `lighting.py`, `glb_export.py`, `passes.py`; unify neutral/styled item dispatch |
| [`furniture.py`](../scripts/blender/furniture.py) | 2,451 | Split by domain (`kitchen.py`, `seating.py`, `sanitary.py`, `storage.py`, `people.py`) and read dimensions from `LIBRARY` |
| [`measurements.py`](../src/tirol/measurements.py) | 2,016 | Split into `tirol/measurements/{engine,solvers,markers,zones}.py` and co-locate `group`/`probe_default` metadata instead of synchronizing 5 files |
| [`pascal.py`](../src/tirol/pascal.py) | 1,820 | Split into `tirol/pascal/{coords,walls,cabinets,catalog,export,paint,pull,live,shots,validate}.py`; move GLB parser (`glb_info`/`_gltf_bbox`) into [`glb.py`](../src/tirol/glb.py); share `PASCAL_CORE_VERSION` |
| [`measure_sheet.py`](../src/tirol/measure_sheet.py) | 1,023 | Reuse shared CSV reader and 2D plan drawing primitives; fix `_greedy([])` (`[[]]`), non-contiguous `"M06–M107"` labels, and `with fitz.open(...)` cleanup |
| [`ops.py`](../src/tirol/design/ops.py) | 1,018 | Split into `tirol/design/ops/{workspace,geometry,commands,cli}.py`; remove `# type: ignore[attr-defined]` monkey-patched fields and honour `Workspace.root` everywhere |

### 3. Eliminate Duplicated Core Primitives & Private Cross-Imports
- **Shared `tirol.cameras` module:** Eliminates AST scraping in [`pascal_shots.py`](../src/tirol/pascal_shots.py#L85-L156) and brittle regex scraping (`#` in strings breaks it, plus partial `variant.camera` override bug) in [`visibility.py`](../src/tirol/style/visibility.py#L27-L56).
- **Typed `plan.json` schema + unified geometry helpers:** Replace raw `dict` plan access with Pydantic models (eliminating `ceiling_height` 2400 vs 2350 and opening `height` 2300 vs 2100 default drift, checking `grow in ("left", "right")`, `segment` bounds, and `join_style="mitre"` in `footprint()`). Expose one `opening_polygon()`, one `DoorGeom` swing builder (fixing hinge-ordering disagreement between `checks_common.py:251` and `render_plan.py:200`), and reuse `load_bearing_state()` in `render_plan.py` (fixing `W_front`/`W_rear_orig` colour mismatch and banner logic at `render_plan.py:524`).
- **Remove private cross-package imports:** Extract public `tirol.render_common` (replacing 5 private `_` imports from `design.render_plan` in `lighting/render.py` and 2 in `render.py`), expose public base-plan DXF draw helpers (replacing 8 private `_` calls in `lighting/dxf.py`), extract `ceiling_zones(av)` once in `lighting/model.py` (deriving `HOUSE_SLAB` from `av.base`), and extract `tirol.style.ledger` + `tirol.style.imaging` (breaking circular imports and 4 private `_` imports in `edit.py`).
- **Standardize `cli.py` dispatch:** Replace the 195-line manual `if/elif` + hand-rolled flag loops in [`cli.py`](../src/tirol/cli.py#L117-L310) (which silently ignore unknown flags in `style-palette`, treat typos as variant names in `style-status`, and exit 1 on `--help`) with a dispatch table + per-command `argparse` parsers keeping lazy imports. Also centralize `ROOT` (currently redefined in 6 files) and `paths.py` (bypassed by `trials.py:26` and `share_view/status.py:34`).
- **Avoid mutating `raw` on read in `fields.py`:** Stop `element()` ([`fields.py`](../src/tirol/fields.py#L27-L33)) from calling `raw.setdefault(...)` during read-only `get()`/`has_element()` lookups.

---

## P2/P3 — Test Suite, Dependencies & CI Improvements

### 1. Test Suite Safety, Coverage & Hygiene
- **High-priority fix — stop mutating real `model/` in tests:** [`test_pascal_pull.py`](../tests/test_pascal_pull.py#L209-L230) writes directly into live `model/**/*.json` files and restores bytes in teardown. An interrupted run or parallel execution corrupts the working tree. Copy `model/` into `tmp_path` instead.
- **Remove stale allowlist masking regressions:** [`test_pascal_completeness.py`](../tests/test_pascal_completeness.py#L19-L21) still lists `pendant_light` and `wall_art` in `EXPECTED_SKIPS` even though both are now exported.
- **High-value coverage gaps to close:**
  - `style/judge.py` (`check_structure()` is mocked in every test — 0% coverage of client call, pricing, ledger write, error path).
  - `pascal_pull.py` (`openings()`, `leftovers()`, cabinet anchor/depth/carcass/back-runs, multi-appliance deletes/swaps, partial `apply()` failure).
  - `pascal_paint.py` (ceiling/frames/stair/unset/end-panels), `pascal_live.py` (`_request`, `ensure_editor`, `open_scene`), `pascal_validate.py` (0 unit tests), `cli.py` (0 test files), `design/ops.py` (12 tests for 1,018 LOC), `design/checks_*.py` (branch coverage for 1,236 LOC).
- **Speed & decoupling:** Convert module-import-time `PLANS`/`SCENES` builders in [`test_pascal.py`](../tests/test_pascal.py#L55) and [`test_pascal_completeness.py`](../tests/test_pascal_completeness.py#L37) into session-scoped pytest fixtures; move shared mood fixtures from `test_gemini_mood.py` into `tests/conftest.py` (removing `# noqa: F811` cross-imports in `test_mood_edit.py`); decouple `test_pascal_shots.py:35-41` from source-code string matching and unit tests from live `derived/` PNGs.

### 2. Dependencies, Linting & CI (`pyproject.toml`, `ci.py`)
- **Clean up dependencies** — [`pyproject.toml`](../pyproject.toml#L6-L26)  
  Remove unused `openpyxl` and `python-docx` (zero imports repo-wide); explicitly declare `pyyaml` (imported in `ci.py:22` only via transitive `pymupdf` — without it YAML hygiene silently skips).
- **Tighten static checks** — [`pyproject.toml`](../pyproject.toml#L41-L44)  
  `[tool.ruff]` currently only runs default `E4/E7/E9/F` (leaving `# noqa: BLE001`/`SIM115` comments for disabled rules). Enable `[tool.ruff.lint] select = ["E", "F", "I", "B", "UP", "SIM"]` and add incremental `pyright` or `mypy` on `src/tirol/`.
- **Harden `ci.py`** — [`ci.py`](../src/tirol/ci.py#L94-L332)  
  - Change raw-data guard from `--diff-filter=MD` to `--diff-filter=MDRT --no-renames` so `git mv` in `data/` cannot bypass it.
  - Guard all `json.loads()` in `check_derived()` so one corrupt file reports cleanly instead of crashing CI; pass `root` through to `check_pascal_schema(root)`.
  - Extend `check_derived()` to validate `model/products/` (`products.check_all`), `model/styles/style.schema.json`, `model/trials/`, and `lp.variant == lf.stem`.

---

## Suggested Execution Roadmap

1. **Batch 1 — High-Impact Bugfixes (small, surgical, highest ROI):**  
   Fix `has_drain` (`optie_5`), `_RouteGraph` opening bridging, `fit.evaluate` clearance verdicts, `check_structure` (`walls_modify` + derived `PIER`), `mix.py --save`, `apply_measurements` log preservation + `SlantWall.residuals`, `M21` wall heights + `validate.py` height bounds, `ops.py` 6 bugs, `pascal_pull.py` baseline/leftovers/`--nth` fixes, and `test_pascal_pull.py` `tmp_path` isolation.
2. **Batch 2 — Cost, Concurrency & Security Hardening:**  
   Add `flock` reservation + `judge.py` `HTTP_OPTIONS`/budget check in `style/`, fix `render_queue.py` stamp/hash/races, isolate FreeCAD temp homes & make `librecad.py` fallback thread-safe, add `--python-exit-code 1` + safe downloads in `fetch_assets.py`/`make_people.py`, harden `pascal_live.py` & `build_mood_gallery.py`, clean up `pyproject.toml` + `ci.py`.
3. **Batch 3 — Rendering, CAD & Lighting Accuracy:**  
   Fix `materials.py` bump/glass, `build_model.py` wall-tile GLB UVs & `try/finally` visibility restore, `furniture.py`/`decor_props.py` active item bugs, `dxf.py`/`build_freecad.py` symbols + winder stair + opening `"wall"` IDs, and `lighting/` checks/render fixes.
4. **Batch 4 — Architectural Cleanup (incremental, as subsystems are touched):**  
   Capability-driven `LibraryItem` registry + cross-backend completeness test, shared `tirol.cameras` & `tirol.render_common` & `tirol.style.ledger`, Pydantic `plan.json` model, `argparse`-based `cli.py`, and decomposing the 6 monoliths (`build_model.py`, `furniture.py`, `measurements.py`, `pascal.py`, `measure_sheet.py`, `ops.py`).
