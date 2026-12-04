# Validation tracker — Tirol 104 ground floor

This page is the **single list** of every owner answer, open question and site measurement for the ground-floor model.
When something is answered or measured:
1. Tick it here and add the date.
2. Change `model/plan.json` (measurements get `confidence: measured_on_site` and the date).
3. Run `uv run tirol all`.

Background: `docs/measurements.md` (discrepancies §5), `docs/knowledge/extension_documents.md` (1995 extension drawing),
`docs/knowledge/technical_description_1985.md`, `docs/knowledge/original_drawing_dimensions.md`.

## A. Answered (Q&A log)

| Date | Question | Answer (owner) | Where recorded |
|---|---|---|---|
| 2026-12-02 | WC / meterkast / pipe shaft sizes | Measured: WC 1.27 × 0.94 m, door from the hall. Meterkast ≈0.355 m deep behind it. The block reaches 1.435 m into the hall. The shaft in the living room is 41.7 cm × 1.15 m | `plan.json` W_toilet, W_mk, W_shaft, W_wc_living (measured_on_site); measurements.md §5.4 |
| 2026-12-02 | Was the hall altered after 1985? | Yes. The living→hall door and the under-stair cupboard door were moved. Use Funda/site positions, not 1985 | `plan.json` meta.notes, O_living_hall, O_stair_kast |
| 2026-12-02 | Kitchen run, fridge cabinet, chimney breast | Removed from the model (to be demolished / not relevant) | `plan.json` meta.notes |
| 2026-12-02 | Is the rear cupboard an L-shape (remainder of the 1985 shed)? | Yes, confirmed (and the 1995 drawing agrees) | `plan.json` X_kast, R_kast |
| 2026-12-03 | Does the lichtstraat (roof light strip) still exist? | **Yes**, it is still there | `plan.json` roof_features.RF_lichtstraat |
| 2026-12-03 | Whose is the garden shed (06) behind the rear cupboard? | **The neighbours' (106)** | `plan.json` neighbours.N106_shed (context only) |
| 2026-12-04 | Where on the extension roof do the heat pump & A/C outdoor units sit? | **Above the side storage (room 07, `R_storage`) against the house end wall** — so their weight is not on the dining/cupboard corner | `docs/knowledge/house_context.md` §4/§6 |

## B. Open questions (owner)

- [ ] **HIGH PRIO — Rear cupboard (`R_kast`, 1985 shed) full inspection (Z4: `M65`–`M73`, `M75`, `M111`–`M114`, notes `N02`–`N07`):**
  - [ ] Wall construction: are `X_right` and `X_dining_kast` ~300–360 mm cavity walls (`M68`, `M55+M70+M71`)? Is a lintel visible above `O_kast_door`? Is `X_kast` bare single-leaf Moduna brick or lined/insulated?
  - [ ] Rear-leg depth (`M71`): ~0.43 m (1995 drawing) or ~0.69 m (model)? Checks sofa feasibility in Options II/III after ~100–150 mm interior insulation.
  - [ ] Ceiling (`M73`) & joists: finish, height in both legs, joist span direction (if visible).
  - [ ] Floor (`M111`): level step dining ↔ cupboard, floor finish, coldness/dampness, threshold/expansion joint.
  - [ ] Roof step & neighbour 106 (`M113`, `M114`, `N05`): outside heights of extension (+2.80 m) vs shed (+2.40 m) roof edges, roof covering, drainage, and junction with neighbour 106's shed/canopy (`N106_overkapping`).
  - [ ] Services & door (`N06`): cold/musty feel, door swing & type (interior vs insulated exterior), any pipes/electrics/ducts inside.
- [ ] Is the lichtstraat still the original twin-wall translucent sheeting? What condition is it in (leaks, condensation, yellowing)?
- [ ] The downpipe on the outside of the slanted wall at y ≈ 9.4 m: is it ours or no. 102's? (`drainage.HWA_slant_mid`)
- [ ] Is the downpipe at the kitchen's rear-left corner still there? (`drainage.HWA_rear_left`)
- [ ] Does the end wall (kopgevel) have a window? By the 1985 design block D has none (TO p.4/p.15).
- [ ] The crawl-space hatch in the hall: where is it, and can the crawl space under the extension (Haco floor) be reached from it?
- [ ] Is there a floor level step between the house and the extension? (Ceilings: 2.45 m in the house vs 2.35 m in the extension.)
- [ ] Is anything known about the 1995 permit file (other sheets: blad 01, structural calculations)? Do you have the as-built?
- [ ] Hall / old partition: the 1985 partition was at y = 3265; Funda closes the hall at y ≈ 2650–2700. Was the layout changed? (measurements.md §5.1)

## C. Structural (for the structural engineer, not the owner)

- [ ] **HIGH PRIO — Opening the 1985 shed (`R_kast`):** removing both `X_right` (1995 cavity wall) and `X_dining_kast` removes the corner supporting the +2.80 m extension roof step above the +2.40 m shed roof. Confirm roof joist span direction, required steel corner beam/portal/column, headroom loss below 2.12 m, and whether opening only `X_right` (keeping the corner + `X_dining_kast`) avoids a corner portal.
- [ ] Is the pier in the 1985 rear wall (x ≈ 2600–3230) load-bearing? Lintels over both openings.
- [ ] Party wall and end wall bear the floors (assumed, 1985 TO). Confirm before any opening.
- [ ] CV pipes are cast into the floors (1985 TO p.27): locate them before milling for underfloor heating.

## D. Site measurements (laser, mm)

### D1. Extension: the 1995 drawing and Funda disagree (Funda is kept in the model for now)

| # | Measure | Model (Funda) | Drawing 1995 | Element |
|---|---|---|---|---|
| D1.1 | Kitchen rear-left inner corner: offset from the line of the end wall's outer face (x) and from the 1985 rear wall (y) | (−3953, 14287) | (−4213, 14511) | `X_slant`, `X_rear_kitchen` |
| D1.2 | Slanted wall angle: two offsets from a reference line parallel to the living room, at the storage front and at the kitchen rear | 9.4° | 10.4° | `X_slant` |
| D1.3 | Kitchen faceted rear wall: the jambs of the double doors and the length of every facet (measure the diagonals) | doors −1640…30 | doors −1990…−359 | `X_rear_kitchen`, `O_kitchen_*` |
| D1.4 | Dining depth: from the 1985 rear wall (outer face) to the inside of the rear glazing, at the left and right ends | 2170 | ≈2300–2360 | `X_rear_dining` |
| D1.5 | Dining width, and the glazing / door widths in the dining rear wall | 4530 | — | `X_rear_dining`, `O_dining_*` |
| D1.6 | Storage front wall: distance of its inner face from the front facade line, and its thickness | 2490 | 2644 (wall ≈0.4 m?) | `X_berging_front` |
| D1.7 | Storage exterior door: position along the front wall, and width | x −1820…−1110 | x −1495…−495 | `O_berging_front` |
| D1.8 | Storage/kitchen partition: position and door | y 7557 | y 7591 (agrees) | `X_berging_kitchen` |
| D1.9 | Rear cupboard (06): depth of the leg behind the dining wall, x of its left end, door position | 0.69 m, x 4260 | 0.43 m, x ≈4150 | `X_kast`, `R_kast`, `O_kast_door` |
| D1.10 | Lichtstraat: width (facade → roof edge), length, height at the facade | 840 × 4805 | 0.83–0.84 m, ≈ +3.5 m | `RF_lichtstraat` |
| D1.11 | Extension ceiling heights (dining, kitchen, storage), and the roof edge height outside | 2350 / — | roof edge +2800 | rooms, `RF_flat_roof` |
| D1.12 | Downpipe positions | — | (−4157, 14888), (−3650, 9383) | `drainage` |

### D2. Original house (priority A: defines the model)

- [ ] D2.1 Living room inner width at the front, middle and rear (expect 5200)
- [ ] D2.2 Living room inner depth along both side walls (expect 8400)
- [ ] D2.3 End wall thickness, e.g. at the storage door (model 371 estimate; drawing 1995 ≈415–425)
- [ ] D2.4 1985 rear wall: thickness, both openings (width, height), pier width (model: openings 220–2600 and 3230–4830)
- [ ] D2.5 Ceiling heights in the living room; floor level step between the house and the extension

### D3. Original house (priority B)

- [ ] D3.1 Hall: partition positions, door widths, front door
- [ ] D3.2 Stair: start position, width, number of risers, cupboard
- [ ] D3.3 Fireplace / chimney (haard): width, depth, position (if relevant after demolition)
- [ ] D3.4 Window sills and heights, radiator positions, sockets, sewer/stack positions

Related: the measurement-plan session keeps a field protocol (`docs/measurement_plan.md`, `model/measurements.csv`) on its
own branch. When both branches are merged, the items above should map onto that CSV.
