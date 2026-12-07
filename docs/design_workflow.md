# Design workflow: from a sketch photo to a checked variant

A **variant** (`model/variants/<name>.json`) describes a redesign of the ground floor as *changes* to
`model/plan.json` (walls/openings/rooms removed, added or modified, plus furniture and fixtures from the library).
The base plan is never copied and never modified. Format: `src/tirol/design/model.py`; library:
`src/tirol/design/library.py`; checks: `src/tirol/design/checks*.py`.

The rule from the research (docs/research/): **AI reads intent from a sketch, it never measures it.** Every
dimension comes from `plan.json` (wall/room ids and coordinates) and from the library (item sizes and
clearances). Positions are computed in code, then validated and rendered.

## 1. The sketch photo

- Put it in `data/schetsen/` as `YYYY-MM-DD_<topic>[_n].jpg` (see `data/schetsen/README.md`). Top-down, whole
  sheet, even light. **Never modify originals**; crops/annotations go to `data/converted/schetsen/`.

## 2. Read the INTENT (never the dimensions)

Write down, in words, in the variant's `description`:

1. **Which function goes where:** kitchen, dining, living, wet room, utility, study… in terms of the existing
   rooms (`R_living`, `R_kitchen_dining`, `R_storage`, …) and landmarks (front window, garden doors, stair, shaft).
2. **Which walls go / stay / are new:** by plan.json id (`W_entree`, `X_berging_kitchen`, …). New walls: where
   they run relative to existing faces ("in line with the shaft face", "halfway the storage").
3. **Kitchen layout type:** single run, L, U, galley, island, peninsula; where sink / hob / fridge sit.
4. **Wet room:** location, which fixtures (shower, bath, toilet, basin), door side.
5. **Furniture wish list:** sofa size, table seats, bookcases, desk, washer/dryer, heat-pump indoor unit …
6. **Open questions:** anything ambiguous on the sketch. Ask the owner instead of guessing.

A number written on the sketch is a *claim*, not a dimension. If it disagrees with plan.json (e.g. "living 5.40
wide" vs 5200 in plan.json), do **not** adopt it: note it in the variant's `assumptions` and add it to
`docs/measurements.md` §5 (discrepancies) / §6 (site-measurement checklist). Only a site measurement
(`confidence: measured_on_site`, with date) changes plan.json — and that change is made in plan.json, not in the
variant.

## 3. Build the variant (step by step)

> optie_1–3 are **recipes of parts** (`model/parts/<slot>/<part>.json`, [tools/ops.md](tools/ops.md)). To change one,
> use `uv run tirol op …` (it edits the right part file and re-runs the checks) or swap a slot with `tirol mix`. A new
> option is usually `tirol op fork <variant> <new>` plus a few new parts. The steps below describe the change lists
> themselves; they are the same inside a part.


1. Copy the closest existing variant (or the minimal template below) to `model/variants/<name>.json`; `name` must equal
   the file name.
2. Set `status: "owner_sketch"` (or `"draft"` for your own exploration) and `source_sketch:
   "data/schetsen/<file>"`. (`status: "example"` is reserved for illustrations,
   whose title must contain "EXAMPLE"; the validator enforces it. There are none at the moment.)
3. List removals by id: `walls_remove`, `openings_remove`, `rooms_remove`. Removing a wall removes its openings.
4. List additions: `walls_add` (face `path` + `thickness` + `grow` side, like plan.json), `openings_add` (on a
   wall id, positioned with `x_range` / `y_range` on an axis-aligned segment, or `segment` index), with a
   **`swing` on every door**, `rooms_add` (zone polygons; a room you change must be removed and re-added — rooms
   must not overlap each other or any wall).
5. Place items with **computed** coordinates: write a small script that reads the wall faces from plan.json and
   puts each item's back 10 mm off a face (`centre = face point + inward normal * (depth/2 + 10)`), with the
   rotation from the inward normal (see the cheat sheet). Use library sizes only (`w` only for resizable types,
   within `min_w..max_w`). For runs/islands, give `features` (sink/hob/fridge/dishwasher/oven offsets from the
   item's local left end). An item built around part of a wall on purpose (an island around the pier of the 1985 rear
   wall) lists that wall in `encloses`: the overlap is then info, and the wall's floor-level openings count as floor
   for its clearances. Keep sinks/hobs off the enclosed part (the pier runs up to the ceiling).
6. Optional: `camera` (`location`/`target` in mm, eye height ~1600, `lens` 16–18) for the Blender eye-level view,
   and `floor_buildup` if the UFH is not milled into the existing screed.
7. `uv run tirol check-variant <name>` — fix every **error**; read every warning.
8. `uv run tirol render-variant <name>` → `derived/<name>/plan/plan.png`, `report.md`,
   `geometry.json`. Look at the PNG.
9. 3D: `uv run python scripts/blender/run.py --variant <name>` (renders into `derived/<name>/`).
10. Iterate; record open questions and owner decisions in `docs/variant_history/<name>.md` (or `assumptions` of a monolithic variant), structural items in `structural_notes`.
11. `uv run pytest -q tests/test_variants.py` (every file in `model/variants/` must load and apply).

### Minimal template

```json
{
 "$schema": "variant.schema.json",
 "name": "2027-01-14_kitchen_island",
 "title": "Owner sketch 14 Jan 2027 - kitchen island in the extension",
 "status": "owner_sketch",
 "source_sketch": "data/schetsen/2027-01-14_kitchen-island_1.jpg",
 "description": "Intent read from the sketch, in words.",
 "assumptions": ["Things not on the sketch that I had to assume.", "Open question: ..."],
 "structural_notes": [],
 "walls_remove": [],
 "walls_add": [],
 "openings_remove": [],
 "openings_add": [],
 "openings_modify": [],
 "rooms_remove": [],
 "rooms_add": [],
 "items": [
  {"id": "K_run", "type": "kitchen_run", "x": -3151.6, "y": 11415.9, "rotation": 99.43, "w": 3000,
   "features": [{"role": "sink", "offset": 950}, {"role": "hob", "offset": 2300}]}
 ],
 "camera": {"location": [2600, 6200, 1600], "target": [-1500, 11500, 1100], "lens": 18}
}
```

Existing loose fittings live in the base `plan.json` under `"items"` (same format as variant items; currently the
WC toilet `I_wc_toilet` and fontein `I_wc_fontein`). Every variant inherits them; drop one with
`"items_remove": ["I_wc_fontein"]` and place its replacement in `"items"`. An opening may carry `"leaf": "closed"`
to draw a shut door leaf in 3D (used for the meterkast door `O_meterkast`). All variants replace the floor-standing
toilet by a wall-hung bowl (`toilet_bowl_wall_hung`) on a koof modelled as a 1.2 m high wall (`W_wc_koof`).

`"$schema"` is accepted (editor completion against `model/variants/variant.schema.json`, regenerate with
`uv run tirol variant-schema`). Do not leave a non-variant JSON file in `model/variants/`: the tests load every
`*.json` there except `*.schema.json`.

## 4. Reading the report

`report.md` groups findings by check; the plan PNG shows numbered markers.

- **error** — the variant is physically impossible or breaks a hard rule: item outside the rooms or inside a
  wall, overlapping hard items, a door leaf sweeping into an item, a blocked main route (< 800), a toilet room or
  bathroom below the Bouwbesluit minimum, an item taller than the ceiling, removing the party/end wall. Fix all.
- **warning** — guidance not met (clearance zone partly blocked, work-triangle legs outside 1200–2700, hob
  landing < 300, counter < 2400, toilet > 4 m from the stack, …). Either fix it or explain it in `assumptions`
  (e.g. "L-kitchen corner", "long drain run accepted").
- **info** — metrics and reminders (walkway widths, drain distances, items against load-bearing walls, floor
  build-up).
- **Structural** findings (removed walls, openings in the 1985 rear wall, pier x 2600–3230, lintels,
  core-drilling the prefab floor) always go to the **structural engineer**; they are never "fixed" in the model.
- **Drains:** the soil stack is the centre of `W_shaft` (≈ 2817, 1080). The report gives straight and
  orthogonal (pipe-route) distances and the fall a pipe needs (1:100–1:50). Toilet > ~4 m from the stack means a
  long 110 mm run in the crawl space (the extension may have none — Keuring p52), a second stack, or a pump.
- **UFH / headroom:** milled-in UFH adds 0 mm. Any build-up on top reduces ceilings (2450 house, 2350
  extension, 2120 cupboard), raises thresholds and changes the first stair riser — the report lists these.

## 5. Placement cheat sheet

Coordinates in mm; origin = front-left inner corner of the living room; +x towards the party wall; +y towards
the garden.

- `x, y` = **centre** of the item's footprint. `w` along the item's local x, `d` along local y.
- The item's **front** (the side you use it from; where its clearance zone is) is local **-y**.
- `rotation` is counter-clockwise in degrees; front direction = (sin r, −cos r); local +x = (cos r, sin r).

| rotation | front faces | back against | local +x (feature offsets run) |
|---:|---|---|---|
| 0 | −y (street) | a wall face on its +y side | +x |
| 90 | +x (party wall) | a face at smaller x (e.g. W_left x = 0) | +y |
| 180 | +y (garden) | a face at smaller y (e.g. W_front y = 0) | −x |
| 270 | −x (end wall / extension) | a face at larger x (e.g. W_left outer face x = −371) | −y |
| 99.43 | inward from the slanted wall X_slant | X_slant face | along the slant towards the garden |

- Back against a face: `centre = face point + n_in · (d/2 + 10)`, rotation = `atan2(n_in.x, −n_in.y)`.
- Clearances (`front/back/left/right`) are free-floor boxes on those sides of the item, in its own frame.
  `soft` items (rugs, chairs, coffee tables, stools) may stand in other items' clearance zones.
- **Wall `grow`**: the face is the `path`; the thickness grows to the left or right of the path direction
  (left of direction (dx, dy) is (−dy, dx)). The free side of a face is the opposite side.
- **Door `swing`**: `into` = side of the wall path direction the leaf opens into (`left`/`right`), `hinge` =
  which end of the opening range carries the hinges (`start` = lower x/y value, `end` = higher).
  Example: on `W_wet_rear` with path (830,2630)→(2990,2630) (direction +x), `into: "left"` opens towards +y.

## 6. Useful coordinates (from plan.json, v0.2)

| What | Value | Notes |
|---|---|---|
| Living room inner box | x 0..5200, y 0..8400 | 1985 drawing |
| W_front inner face | y = 0 (wall y −250..0) | front window x 190–2570 (sill 900), front door x 4000–4900 |
| W_left (end wall) | inner face x = 0, outer face x = −371 (storage/kitchen side) | load-bearing, thickness estimate |
| W_party face | x = 5200 (wall 5200..5400) | load-bearing; no pipes in it |
| W_rear_orig (1985 rear wall) | y 8400..8650 | openings x 220–2600 and 3230–4830; **pier x 2600–3230** (engineer) |
| WC block | WC inside x 2643..3913, y 0..940; W_wc_living face x = 2573 (y 0..940) | measured 2026-12-02 |
| Pipe shaft W_shaft | x 2573..3060, y 1010..1150; living-room face y = 1150 (x 2573..2990) | **soil stack ≈ (2817, 1080)** |
| Meterkast | x 3060..3913, y 1010..1365 | sewer leaves at the street side mid-width (1985 p42) |
| W_entree (hall partition) | x 2990..3060 for y 1150..2700, then y 2630..2700 for x 2990..4200 | current hall door y 1450–2120 |
| Stair (F_stair / R_stair) | x 4280..5200, y 2700..5080; W_stair face x = 4200 (y 2700..5160) | cupboard door y 4240–5030 |
| Storage (R_storage) | y 2491..7557; east face x = −371; front width 1620, rear 2464 | street door x −1820..−1110 |
| Storage / kitchen wall | y 7557..7674, door x −2300..−1505 | |
| Slanted wall X_slant | inner face from (−1940, 2170) to (−4005, 14600); x(y) = −1940 − 0.16613·(y − 2170) | inward normal (0.9865, 0.1639), rotation 99.43 |
| Dining strip | x 650..5180, y 8650..10820 (2170 deep) | garden doors x 1830–3300 at y 10820 |
| Kitchen bay rear facade | (−3950,14290) → (−2600,14450) → (−1640,14340) → (30,13320) → (610,11530) → (650,10820) | kitchen garden doors on segment (−1640,14340)–(30,13320) |
| X_right (to rear cupboard) | face x = 5180, y 8650..10970 | cupboard door y 9640–10600 |
| Ceilings | house 2450, extension 2350, rear cupboard 2120 | Funda, indicative |

All funda_indicative positions are ±5–10 cm: re-run the checks after site measurements land in plan.json.
