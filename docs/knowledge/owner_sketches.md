# Owner's sketches — design intent (roadmap step 3)

Sources: `data/schetsen/optie_1.jpg`, `optie_2.jpg`, `optie_3.heic`, `optie_4.heic` (raw, never modify);
auto-oriented JPGs in `data/converted/schetsen/`. Options I–III are labelled "Optie I/II/III — Begane grond — schaal ca. 1:100",
drawn on tracing paper over a tape measure. Option IV is a rougher, unlabelled freehand sketch on pink paper
(rotated upright by the owner on 2026-12-03).

**Use:** these sketches give *intent* (what goes where, which walls change), not dimensions. Every size in a variant comes
from `model/plan.json` and the furniture library (CLAUDE.md core principle). Owner answers of 2026-12-03 are marked
**[owner]**; readings marked *(?)* are still my interpretation (open questions in §6).

## 1. Orientation and notation
- Terms: **1985 rear wall** = rear facade of the original house (y ≈ 8400–8650, `W_rear_orig`), an interior wall between
  house and extension since the extension was built. **Extension rear glazing** = the garden-side glazing of the extension.
- All four sketches use the orientation of the `plan.json` render: street/front facade at the bottom, garden at the top,
  extension with the slanted wall on the left, party wall on the right. Front door ▲ at bottom right (current hall).
- Solid line = wall. Dotted / dash-dot line = open boundary, opening or glazing. The dash-dot line with ticks along the 1985
  rear wall (y ≈ 8400) = the **existing openings in a wall that stays** **[owner]**.
- **X** = tall cabinet **[owner]**. Other kitchen symbols (∷, |||, ‡) are placeholders: the kitchen layout is worked out
  later, when furniture is placed **[owner]**.
- Furniture drawn: oval/round dining table + chairs, L/U sofa, armchair, round rug/plant, bar stools at counters,
  TV (grey strip against the wall next to the WC block) **[owner]**.

## 2. Decisions for all options [owner]
| Element | Decision |
|---|---|
| 1985 rear wall (y ≈ 8400, pier x 2600–3230) | **Kept**, with its existing openings. Option IV removes the middle column = the pier between the two openings **[owner, 2026-12-03]** → structural engineer. |
| Extension rear glazing | Kept; possibly (partly) replaced by a sliding door. |
| Ground-floor bathroom | **Dropped.** |
| Second entrance (existing door at the front of the storage, to the side path) | Kept in **all** options, also where the sketch does not mark it. |
| Stair | Existing stair kept. |
| WC + meterkast | Kept at the front, current position (also in option IV, where they are not drawn). |
| Old shed / cupboard (right rear) | Part of the kitchen (I–III); cabinets in IV **[owner, 2026-12-03]**. |
| Living room | I–III: at the front of the house, large sofa against the end wall (x = 0), facing a TV on the wall next to the WC block. |

## 3. Per option
### Option I
- Kitchen island **parallel** to the 1985 rear wall, 2 stools; **tall cabinets** at both ends **[owner]**. With the wall kept,
  the strip behind it (2170 mm) is too shallow for an island + clearances (≈ 3200 mm), so the island sits just past the end
  of the end wall, over the bay in front of the storage, and people **walk around the end-wall pier** **[owner]**.
  The owner suggested a ~0.5 m smaller storage; checked in code, it is not needed (the end wall, not the storage, limits
  the island; the bay already gives the stools 1000 mm), so the storage keeps its size (variant `optie_1`).
- Old shed: cabinet strips along its rear wall + a tall unit column along its party-wall side.
- Column of **X tall cabinets** along the slanted wall, just garden-side of the storage partition; the **fridge goes in
  these tall units**, not in the shed **[owner, 2026-12-03]**. The column **runs along the slanted wall starting right
  at the (reduced) storage partition**, as drawn **[owner, 2026-12-03]**: `optie_1` has 4 × 600 there, oven in unit 2,
  fridge in unit 3.
- Storage kept as a closed room with **nothing extra in it** (no seat or desk) **[owner, 2026-12-03]**.
- Old shed: **both walls towards the kitchen removed** (`X_right`, `X_dining_kast`) **[owner, 2026-12-03]** → structural engineer.
- The dashed circle in the living room is **a plant** **[owner, 2026-12-03]**.
- The **top-left corner of the original house becomes a pier** (left of the existing pier x 2600–3230), with an opening
  in the end wall below it so you can walk to the storage and the island is no longer in the way **[owner, 2026-12-03]**.
  The dark block at the island's left end on the sketch is this pier. The storage is **reduced** for it **[owner]**:
  variant `optie_1` moves the partition 500 mm towards the street (the owner's earlier ~0.5 m; exact amount to confirm)
  and adds a 900 mm opening in the end wall (y 7174–8074) with the pier as a placeholder up to the 1985 rear wall
  → structural engineer.
- The dash-dot line across the house (street side of the island) is **not** the 1985 rear wall but a **new glass wall
  that closes off the living room** (end wall to party wall) **[owner, 2026-12-03]**: **in line with the reduced storage
  partition**, **fixed glass with a door in the middle** as drawn **[owner]**. Modelled in `optie_1` as `G_living`
  (y 7074–7174, 930 door centred). Whether the dash-dot lines in II and III are glass walls too is still open.
- **Under-stair cupboard removed** **[owner]**; desk with chair on the party-wall side between the stair and the 1985 rear
  wall **[owner]**.
- Living: L-sofa + armchair + round rug.
- **Sketch-pad review of `optie_1`, 2026-12-04** **[owner]** (8 circled notes; the loops only mark *where*, all sizes
  computed from `plan.json` + library):
  1. *"Fill this gap: cabinets should touch the wall"*: the tall-unit column `K_tall_col` on the slanted wall now touches
     the storage partition (front corner on its face y 7174; the end panel is scribed to the 9.4° angle on site, so the
     item lists `X_berging_kitchen_new` in `encloses`).
  2. *"Remove this box"*: the plant `V_plant_bay` in the dining bay is removed.
  3. *"Gap at the top of the door"* (glass wall `G_living`): the glass wall now closes up to the ceiling: a glass
     transom over the door, the fixed glass runs to the wall top, and a closed glass leaf is drawn. The light slot that
     showed above every wall between two rooms' ceilings is closed too (walls run up through the ceiling slab). Builder
     change → all variants.
  4. *"This needs an actual chair"*: the desk gets a real desk chair `S_desk_chair` (new library item `desk_chair`,
     swivel chair on castors in 3D); the `desk` no longer implies a chair (`optie_4` got its own `S_desk_chair`).
  5. *Stairs "stop before the next floor"; "the side is closed upward, space underneath, can't look inside"*: the stair
     now reaches the first floor at +2700 (14 risers ≈ 193, 1985 drawing p.15) with a stairwell in the ceiling; the
     flight is closed (risers + soffit) and its sides are closed from the stringer up to the first floor, while the
     triangle under the flight stays open (under-stair cupboard removed). Builder change → all variants. *(Reading of
     the note to confirm: closed side above the stringer + open space below.)*
  6. *"Make 1 L-shape couch out of this"*: one L sofa `L_sofa` (new library item `sofa_l`, true L footprint, legs 950)
     replaces `sofa_2` + `sofa_3`, same outline (along the front facade x 10–1910 and the end wall y 10–3260).
  7. *"Gap between the stairs and the hallway"*: with `W_stair` removed, an 80 mm slot was left between the end of the
     hall wall `W_entree` (x 4200) and the stair (x 4280). Closed with `X_hall_stair_stub` (variant wall, gypsum 70);
     `R_living` now runs up to the stair's open side. Not a base-plan gap (`W_stair` closes it there).
  8. *"Add a normal front door to all variants"*: every exterior single door (front door `O_front_door`, storage street
     door) is drawn in 3D as a frame + closed panelled leaf with lever handles and a letter plate (builder → base and
     all variants); the openings were already in `plan.json`.

### Option II
- Kitchen island **perpendicular** to the 1985 rear wall (along y), 2 stools; **the pier is inside the island** **[owner]**:
  the island runs through the wall line, the openings on both sides stay walkable.
- Old shed becomes a **walk-in pantry** (U of shelves, open towards the kitchen).
- **Kitchen run along the party wall from the pantry to the stair** **[owner]**, with X tall cabinets.
- Storage partition rebuilt as a **cabinet wall** facing the kitchen; **wider opening from the living room into the storage
  through the end wall (x = 0)** **[owner]** → **structural engineer**.
- Living: L-sofa on a large rug; 8-seat dining table + round plant/side table in the far corner.
- Owner answers 2026-12-03 (variant `optie_2`):
  - The dash-dot line B is a **glass wall** between living and kitchen, as in Option I **[owner]** (`G_living`, stair-wall
    line y 5060–5160; the 930 door in it is an assumption).
  - The run goes **all the way from the stair to the pantry**; the **hob is on the island, across the sink**; the sink is
    the small square with a line in it (near the rear-wall end of the run) **[owner]**.
  - The end-wall connection to the storage is a **standard door** **[owner]** (900).
  - The solid line next to the sofa is a **TV** unit; the round object in the dining corner is a **plant** **[owner]**.
  - Stools were on the wrong side → moved to the garden end of the island; table more central (towards the street and the
    party wall); sofa closer to the sketched L **[owner]**.
  - The **hall is extended alongside the stair**: a glass wall between the extended hall and the living room, and a
    **glass door from the hall into the kitchen** at its garden-side end **[owner]**.
  - The **cabinet wall is extended towards the garden, in line with the 1985 rear wall** **[owner]**; modelled by moving the
    storage partition ~370 mm towards the garden (to confirm vs deeper cabinets).
- **Sketch-pad review of `optie_2`, 2026-12-04** **[owner]** (9 circled notes; the loops only mark *where*, all sizes
  computed from `plan.json` + library):
  1. *"Should be 1 L couch (fix this for other variants as well)"*: one L sofa `L_sofa` (library `sofa_l`, legs 950)
     replaces `L_sofa_front` (sofa_2) + `L_sofa` (sofa_3) in `optie_2` and `optie_3` (same outline as in `optie_1`:
     along the front facade x 10–1910 and the end wall y 10–3260), and replaces bounding-box `sofa_corner` in `optie_4`
     (2800 × 1700, true L footprint).
  2. *"This door should be a wall (there's a door on the garden side)"*: the hall door to the living room
     `O_living_hall` (hall wall `W_entree_o2`, y 1450–2120) is closed into wall; the extended hall reaches the house
     through its glass door `O_hall_glass_door` at the garden-side end.
  3. *"Delete these boxes"*: both plants in the dining bay (`V_plant_bay`, `D_plant`) removed.
  4. *"Fill the gap with the wall"*: the first cabinet of the storage cabinet wall `S_cab_1` is widened (842 → 953) so its
     front corner touches the slanted wall `X_slant`; the end panel is scribed to the 9.4° angle on site (`encloses`).
  5. *"Extend the island a bit like this"*: island `K_island` 400 longer at its street end (2800 → 3200, y 6620–9820);
     the hob stays at y ~7720 across the sink; aisles unchanged (1210).
  6. *"This cabinet should be taller"*: the stair-end unit of the party-wall run `K_run_stair` is a tall unit (2200), so
     tall units run from the stair to the dishwasher.
  7. *"Add a window that almost stretches the length of the full wall"*: NEW window `O_nook_window` in the old shed's
     garden-facing side wall (`X_kast` segment 3, x 4110–4260, y 11090–11600, 510 wide, clear of `X_rear_dining`, sill
     800, top 2000) → **structural engineer**.
  8. *"Just have 1 couch (at the left side) and a small table or cabinet or a plant"*: the sitting nook keeps only the
     sofa `P_sofa` (left end of the shed's rear wall); the armchair is replaced by a low sideboard `P_sideboard` against
     the outer wall in the narrow part. *(Reading of "left side" = the existing sofa position, to confirm.)*
  9. *"Cabinets seem to be taller than the wall"*: the cabinets are lower than the ceiling (tall units 2200, wardrobes
     2010 vs 2450/2350); the bird's-eye/angle renders cut the walls at 2.0 m, so taller units stuck out above the cut.
     Cut-away height raised to 2.25 m in the Blender builder (all variants).

### Option III
- Long **peninsula counter** from the shed westwards, 2 stools on the house side; **the pier is inside the counter**
  **[owner]**: the counter sits on the 1985 rear-wall line; the house reaches the kitchen through the left opening.
- Old shed: **tall cabinets** (box + X X column), forming an L with the peninsula; **dead space behind them** **[owner]**.
- Storage: cabinet strip towards the kitchen like II; second entrance (as in all options).
- **Under-stair cupboard removed** **[owner]**; desk with chair on the party-wall side between the stair and the 1985 rear
  wall **[owner]**.
- Living: **U-sofa** in the front-left.
- **Sketch-pad review of `optie_3`, 2026-12-04** **[owner]** (5 circled notes; the loops only mark *where*, all sizes
  computed from `plan.json` + library):
  1. *"Add a couch + space to sit here (similar to option 2)"* (old shed): the shed becomes a **sitting nook** as in
     `optie_2`: 2.5-seat sofa `P_sofa` against the shed's rear wall, facing the kitchen, + plant `P_plant`; the
     cupboard `C_shed_cabinet` is removed.
  2. *"Remove these cabinets from the mudroom"* (two loops): **not applied, to confirm**. The loops hold no cabinets:
     the mudroom loop holds only the two bike places `M_bike_1/2` (the sketch pad draws every item as a plain box),
     the other loop only the desk `S_desk` + chair `S_chair` in the living room. Both were earlier owner requests,
     so they are kept until the owner says which should go.
  3. *"Fix the L-coach"*: one L-shaped sofa `L_sofa` (library `sofa_l`, as option I) replaces `sofa_2` + `sofa_3`,
     inside the room along the front facade and the end wall.
  4. *"Cabinets should connect"* (shed): overlaps note 1. With the rear of the shed now the nook, the tall-unit column
     is reduced to one fridge-freezer column `K_tall` placed directly against the shed counter (one continuous L, no
     gap); the oven moves under the hob, the larder is dropped. *(To confirm: a second tall unit for the oven would
     end ~260 mm in front of the sofa's east seat.)*
  5. *"These cabinets should align with the wall. Door is part of the cabinet and opens like this"*: the cabinet
     strip's fronts are flush with the 1985 rear wall's garden face (y 8650), from the slanted wall to the end wall;
     the storage partition moves ~370 mm towards the garden (`X_berging_kitchen_o3`, as in option II). The storage
     door `O_strip_door` is in the strip's front plane, hinged on the slanted-wall side, opening into the kitchen
     towards the garden; a frameless passage `O_strip_passage` behind it. *(Open, as in II: move the partition vs
     deeper cabinets.)*

### Option IV (rough — more to fill in)
- The horizontal line across the sketch (line A) is **not** the 1985 rear wall but an **indicative line from the shrunk
  storage to the end of the stair**; everything moves towards the street **[owner, 2026-12-03]**.
- **Living area behind the stair** (rear half of the original house): L-sofa on the party-wall side, facing a TV / low
  unit on line A.
- **Kitchen ("K") as a long run against the slanted extension wall** (garden side of the storage) + a **kitchen island**
  **[owner]** between the run and the sofa. The island stands **at the place of the end wall**: the end wall gets an
  opening **from line A to the corner pier**, which stays **[owner, 2026-12-03]** → structural engineer.
- Round dining table (≈ 6 seats) in the rear-left corner of the extension. The curved line is a walking route: ignore it
  **[owner]**.
- 1985 rear wall kept; **the middle column (pier x 2600–3230) is removed**, both openings merge **[owner, 2026-12-03]** (variant `optie_4`).
- Storage **kept**, **shrunk** to line A (garden end of the stair) **[owner, 2026-12-03]**.
- Old shed: **cabinets** **[owner, 2026-12-03]**.
- Front part of the house (old living room): cabinet wall with ||| fronts beside the stair; against the front facade a
  **desk**, or a low cabinet or a couch; the space could also be a **kids' play room** **[owner]**.
- WC + meterkast: draw them in at their current position **[owner]**.
- **Sketch-pad review of `optie_4`, 2026-12-04** **[owner]** (4 notes; the loops only mark *where*, all sizes computed
  from `plan.json` + library; two red test marks in Sketch 1 — a line at y 7085 and a rectangle — were not the owner's
  and are ignored):
  1. *"Wall should be here (red), kitchen island in blue"*: the red loop runs along the end-wall line from y ≈ 6550 to the
     corner pier. Rather than a new partition, the existing load-bearing end wall `W_left` simply **stays** there: the
     end-wall opening `O_endwall_wide` is shortened from y 5160–8400 to **y 5160–6550** (1390 clear) → less structural
     work (engineer still needed for that lintel). The island `K_island` moves to the blue loop: against the kitchen face
     of that wall, running along y (1520 × 800, y 7100–8620). The aisle to the slanted run tapers from 928 to ~1170 mm
     (≥ 900 minimum, below the 1200 guidance at the street end — a 650–700 deep counter would widen it). No stools any
     more (`K_stool_1/2` removed); the pendant follows. The TV `L_tv` moves onto the wall's living face (x 0).
  2. *"Couch more like this (but a bit from the walls)"*: `L_sofa` (`sofa_l`) moves into the **corner of the extension
     strip**: main run 120 mm off the garden wall (x 2300–3930), long leg x 2980–3930 from y 8770. Two deviations from
     the drawing, to confirm: the owner drew the long leg from y ≈ 7000, i.e. across the 1985 rear wall line (a sofa can't
     straddle that wall/threshold; floor levels may differ), and with its back on the party-wall/shed line, which would
     close off the shed cabinets of note 3. With the back at x 3930 a 900 route runs from the merged opening behind the
     sofa to the cabinets. The sofa partly stands in front of the garden door pair `O_dining_doors` (open). The rug moves
     in front of it.
  3. *"Cabinets like this (similar to other options)"*: the shed gets the **continuous L of tall cabinets as in
     `optie_1`**: `P_cab_outer` (outer wall, y 8627–11037) + `P_cab_rear` (rear wall, x 4260–6280), replacing the wardrobe
     run `P_cabinets`. For the rear leg the partition `X_dining_kast` is removed as well (with `X_right`) → engineer.
     Conflict with note 2 resolved as above: the cabinets stay in the old shed, the sofa in the living strip, with a 900
     route between them.
  4. *"Do something creative with the front room"* — **proposal for the owner to react to: "library snug + guest
     room"**: a 3-seat sofa-bed `S_sofabed` with its back to the end wall, framed by two bookcases `S_books_1/2` (one
     built-in joinery niche, possibly with a shelf over the sofa); the desk `S_desk` + chair stay under the front window,
     with a reading chair `S_armchair` + floor lamp `S_lamp` in the window corner; a round rug `S_rug` keeps the middle
     free as a play floor. One room that works as study, reading room, guest room (the bed unfolds ~2 m into the room) and
     kids' den; the cabinet wall on the stair and the open line A to the rear are kept.

## 4. Comparison
| | I | II | III | IV |
|---|---|---|---|---|
| Kitchen | island ∥ 1985 rear wall | island ⟂ + party-wall run | peninsula from shed | run on slanted wall + island |
| Old shed | cabinets + tall unit | walk-in pantry | tall cabinets (dead space behind) | cabinets |
| Storage | kept; seat or desk | cabinet wall + opening from living | cabinet wall | shrunk to the stair end |
| End-wall opening | no | **yes (wide)** | no | **yes (line A to corner pier, island across it)** |
| 1985 rear wall | kept | kept | kept | kept, middle pier removed |
| Under-stair cupboard | **removed** | kept | **removed** | open |
| Living position | front | front | front | **rear half of the house, behind the stair** |

## 5. Implications for step 3 (variant checks)
- Option II: wide opening in the end wall → structural engineer (step 4). Kitchen run on the party wall → check walkway
  between run and island (≥ 900–1000 mm) and at the stair; water/drain path to the soil stack.
- Option IV: removing a column in the 1985 rear wall → structural engineer.
- Option I/III: island/peninsula ≈ 4.4–4.5 m long → check walkways to the 1985-rear-wall openings and the dining zone.
- All: walking routes through the existing openings in the 1985 rear wall (their widths from `plan.json`).
- Underfloor heating: counters/islands fixed to the floor need pipe-free zones.

## 6. Still open
Figure: `docs/figures/question_hall_wall_and_pier.png` (current plan + the same spots in each sketch).
1. **Hall wall** (`W_entree`, x ≈ 2990, y ≈ 1150–2700: between the living room and the hall, with the living-room door):
   kept as it is, or changed? In the sketches the line next to the WC block (where the TV is) seems to continue further
   towards the garden *(?)*.
2. ~~Column / pier in option IV~~ — answered **[owner, 2026-12-03]**: the middle one (pier x 2600–3230) is removed
   (→ structural engineer); measure the pier on site (M30–M33). Still open for IV: the front room (desk, low cabinet,
   couch or kids' playroom?).
3. **Under-stair cupboard:** removed in I and III, kept in II, open in IV; a free choice that can be changed for all options
   **[owner]**.
4. Kitchen symbols (∷, |||, ‡) and the kitchen layout: later, with furniture **[owner]**.
