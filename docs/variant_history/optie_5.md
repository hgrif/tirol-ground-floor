# optie_5: design history

## 2026-12-09: first version from the owner's sketch

Source: `data/schetsen/2026-12-09_optie_5.jpg`, a tracing-paper sketch at about 1:100 (ruler in the photo: 1 cm ≈ 60 px)
with pink paper cut-outs. Intent was read from the sketch and every position was computed from plan.json wall faces and
library sizes (`docs/design_workflow.md`). The sketch was traced over the plan, so the positions match it to about ±0.2 m.

Recipe: `shed_structure/two_pillars`, `shed/two_chairs_nook` (new), `wc/wall_hung_koof`, `hall/original_1985`,
`storage/door_behind_glass_wall` (new), `layout/glass_wall_pier_removed` (new), `kitchen/run_on_slant_island` (new),
`dining/table_240_behind_rear_wall` (new), `living/u_couch_end_wall` (new).

What the owner said / drew:
- Kitchen cabinets on the top-left wall (the slanted extension wall `X_slant`) with a kitchen island next to it.
- The storage door has moved. The arrow on the sketch lands behind the U-couch. The owner chose (2026-12-09) to put it
  in the end wall `W_left` on the **kitchen/dining side of the glass wall**: `O_storage_living_o5`, y 6450–7380, which is
  a new opening in a load-bearing wall.
- Two chairs in the old shed, as in the other options: two Evani chairs, one in the main leg and one in the rear leg.
- The 1985 rear-wall pier (x 2600–3230) is removed so the 1 × 2.40 m dining table fits right behind the old wall line.
  `O_rear_1` + `O_rear_2` become `O_rear_merged_o5` (x 220–4830). The house-side chairs stand in the opening.
- A glass wall and a U-couch in the living room. The glass wall `G_living_o5` runs the full width at y 6050–6150, as
  drawn. The owner said "move the glass wall if needed"; it did not need to move, because the storage door fits behind it.

Assumptions (not on the sketch; to confirm with the owner):
- Kitchen programme: an 1800 tall column at the storage end (freezer, oven + compact oven, fridge) and a 4000 base run
  (dishwasher 400, sink 1000, hob 2350 from its street end), both along the slant. The island is plain worktop.
  Work triangle 1.35 / 2.65 / 1.30 m, sum 5.3 m.
- Island 3200 × 1000 (library depth; the sketch shows ~1.2 m), parallel to the slant with a 1200 aisle.
- New library type `dining_table_8`: a rectangular 2400 × 1000 table with 8 chairs (3 per side + 1 per end).
- Glass door `O_glass_door_o5` (x 3200–4100) on the hall/stair side of the glass wall, because the sketch shows no door.
- U-couch: `sofa_l` 2500 × 4000 (leg along the front window, back 150 off the facade; run along `W_left`) plus a
  `sofa_1_5` short leg at the garden end.
- The sink sits far from the soil stack (~11.9 m straight line). The drain route needs checking, as for every kitchen
  in the extension bay.

Structural (engineer): pier removal in `W_rear_orig`, the new door in `W_left`, and the opened shed (as optie_3).

## 2026-12-09: owner follow-up

- Hob moved from the island to the wall run (`K_run_o5`, offset 2350; at 2800 the hob-fridge leg was 3.1 m).
- TV `L_tv_o5` wall-mounted on the hall wall `W_entree` (y 2243), facing the U-couch's open side, ~2.0 m viewing distance.
- Rug `L_rug_o5` 2 × 2 m inside the U (x 750–2750, y 1200–3200).

## 2026-12-09: owner sketch-pad annotations (5 sketches on the Option V tab)

Read from the sketch pad (`sketches` collection) and confirmed with the owner in chat:
- **Kitchen → L.** The tall column on the slant is gone ("run replaces column"). A 2500 bank of tall units to the
  ceiling, `K_front_o5`, stands along the storage partition `X_berging_kitchen_o5`. It holds the fridge (at the corner),
  the freezer, the oven + compact oven, and a pantry at the `W_left` end. Reading the red run + blue hatching as tall
  units keeps the owner's rule "fridge + freezer in tall cabinets"; the unit placement is an assumption.
  `K_run_o5` is now 5660 long, from that corner into the rear corner. The "corner cabinet" is its garden end, 16 mm off
  `X_rear_kitchen`. The dishwasher, sink and hob keep their positions. Wall cabinets go up to the ceiling (z0 1450 + 900)
  over the start of the slant run (`K_wall_slant_o5`, 1200) and in the rear corner (`K_wall_corner_o5`, 1400).
  Work triangle 1.35 / 3.90 / 2.55 m, sum 7.8 m (the hob-fridge leg is over the 2.7 m guidance).
- **Chairs** turned 45° to face each other: `P_chair_n_o5` rot 45 at (5000, 10860), `P_chair_s` rot 225 at (5440, 9440).
  The floor lamp moved to the north-east corner (5860, 11280).
- **Dining table** moved ~550 towards the living room to (2465, 8655), straddling the old rear-wall line, and made 1.25 m deep.
- **Garden doors.** The dining window + door pair + window became one ~3.08 m glazed sliding door `O_dining_slide_o5`
  (x 1030–4110, one big panel). The slanted kitchen door pair `O_kitchen_doors` became fixed glass (a window), so the
  only garden door is the dining slider.
- **Shed window** `O_shed_window_o5` (+ the lining `O_shed_window_lin_o5`): ~340 wide in the shed's garden-side west wall,
  next to the north chair, y 11160–11500, sill 300, head 2100. The size is an assumption: there is only room between
  the north wall and the pillar.
- Structural (engineer): the sliding door in `X_rear_dining` and the shed window in `X_kast` need lintels.

## 2026-12-09 — sketch pad 'Tap' + chaise longue

- Sketch pad 'Tap' (pasted as JSON; the sketch pad database was empty): **blue** = tap here → the sink (with tap)
  moves from the slanted run to the island, offset 1380 (≈ (-1280, 11080)). **Green** = fridge and freezer here →
  freezer and fridge now sit in the middle of the tall bank along the storage partition; the two ovens move to the
  slanted-wall end, pantry at the W_left end.
- Chat: "the garden side of the couch should be a chaise longue" → the 1.5-seat short leg is replaced by a 900 × 1700
  chaise longue (`sofa_chaise_end`, new library item) at the garden end of the end-wall run; the L's return is shortened
  to y 3260.
- Owner (chat, 2026-12-09): dishwasher moved to the island, next to the sink on the house side (offset 680); the slanted
  run now holds only the hob.
- Open: the work triangle grew to 9.5 m (guidance ≤ 7.9). The island sink needs a floor drain run; the drain check doesn't
  cover island sinks yet.

## 2026-12-10 — dining table rotated

- Owner (chat, 2026-12-10): dining table `D_table_o5` rotated 90° (`tirol op move-item optie_5 D_table_o5 --rot 90`).
  Centre unchanged (2465, 8655); the 2.40 m side now runs house → garden (y ~7455–9855) through the merged opening,
  1.25 m wide (x ~1840–3090). `tirol fit`: fits; checks 0 errors / 21 warnings (unchanged).

## 2026-12-10 — Fat Joe U-couch from the catalog

Owner: "Option 2 and 5: use a couch from the catalog". The generic U-couch (sofa_l 2500 x 3100 + sofa_chaise_end) is replaced by the catalog Fat Joe U (`sofa_fat_joe_u`, 3200 x 1700, a backless chaise at each end; our own design from the Loods 5 Fat Joe parts). Rotation 90: backed run on W_left (x 10-1010), chaises to x 1710, y 643-3843 centred on the wall TV (y 2243); the rug is re-centred on the open side (x 900-2900, y 1243-3243). The Blender variant build now draws the U (and the chaise-right Fat Joe) instead of a plain L.

## 2026-12-12 — decor set

Owner: "you choose", after "the place of the rug doesn't make sense" (the runner under the portrait was dropped). New part `decor/optie_5_rust_lanterns`; the glass wall's openings get `frame_color` #B4532A. Cameras `living_lanterns` and `living_through_glass` added. Checks: 0 errors, 22 warnings (unchanged).

## 2026-12-19 — sketch pad 'Couch option 5': bigger U-couch

Source: `docs/sketch_exports/2026-12-19/optie_5-mxudcmmc.json` (5 red pen strokes, no note). Read together, the
strokes trace one closed outline over the current Fat Joe U: a U-couch with its run along the end wall `W_left`, a
window leg starting close to the front facade, and a garden leg. The outline is clearly bigger than the Fat Joe U
(~4 m along `W_left` instead of 3.2 m, legs reaching ~2 m into the room instead of 1.7 m, a seating well ~2 m long
instead of 1.2 m). Intent read: **a bigger U-couch on the end wall, from the window corner**. Sizes are library and
clearance choices, not taken from the strokes.

- Kept the catalog Fat Joe U (owner choice 2026-12-10) and lengthened it: `sofa_fat_joe_u` became resizable
  (3200-4400, extra seat modules between the two chaises) the same day for optie_2. `L_sofa_u_o5` is now w 4000,
  centre (860, 2360), rot 90: backed run on `W_left` y 360-4360, chaises at both ends reaching x 1710 (1.7 m, not
  the sketched ~2 m). A first attempt with generic library pieces (`sofa_l` + `sofa_chaise_end`) was dropped because
  it undid the catalog choice.
- TV (y 2243), rug and wall art stay (couch centre moved ~120 mm towards the garden).
- Checks: 0 errors / 22 warnings (unchanged, none about the couch).
- Open for the owner: legs stay 1.7 m deep (Fat Joe chaise); the sketch suggests ~2 m.
