# check-variant optie_1: OK

**0 errors, 9 warnings, 14 info**

## Geometry validity

- **info**: openings removed with their wall: ['O_stair_kast', 'O_kast_door']

## Clearance zones

- **warning**: K_island (kitchen_island): back clearance (1000 mm) 24% blocked by W_left, W_rear_orig `K_island, W_left, W_rear_orig`
- **warning**: L_sofa_front (sofa_2): front clearance (450 mm) 50% blocked by L_sofa `L_sofa_front, L_sofa`

## Walkway widths

- **info**: front door -> living: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, R_living`
- **info**: front door -> kitchen work zone: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, K_island`
- **info**: front door -> garden door O_dining_doors: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_dining_doors`
- **info**: front door -> garden door O_kitchen_doors: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_kitchen_doors`
- **info**: front door -> stair foot F_stair: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, F_stair`
- **info**: front door -> door O_toilet (wc/bathroom): narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_toilet`

## Door swings

- **info**: O_berging_kitchen_new: swing not specified (cannot check the leaf) `O_berging_kitchen_new`
- **info**: O_glass_door: swing not specified (cannot check the leaf) `O_glass_door`
- **info**: O_living_hall_new: swing not specified (cannot check the leaf) `O_living_hall_new`

## Kitchen

- **warning**: work triangle outside guidance (legs 1200-2700, sum 4000-7900): sink-hob 1450, hob-fridge 1867, fridge-sink 3294, sum 6611 mm `K_island, K_tall_col`

## Structure

- **warning**: X_berging_kitchen (partition) removed: load-bearing status unknown - needs structural engineer `X_berging_kitchen`
- **warning**: X_dining_kast (partition) removed: load-bearing status unknown - needs structural engineer `X_dining_kast`
- **warning**: X_right (exterior_extension) removed: load-bearing - needs structural engineer `X_right`
- **warning**: O_berging_kitchen_new (added) in possibly load-bearing (unknown) wall X_berging_kitchen_new: lintel / structural engineer `O_berging_kitchen_new, X_berging_kitchen_new`
- **warning**: O_endwall_corner (added) in load-bearing wall W_left: lintel / structural engineer `O_endwall_corner, W_left`
- **info**: items against load-bearing walls (fixing units to the concrete is fine; no chasing without an engineer): K_tall_col (X_slant); L_sofa_front (W_front, W_left); L_sofa (W_left); S_desk (W_party) `K_tall_col, X_slant, L_sofa_front, W_front, W_left, L_sofa, S_desk, W_party`

## Floor build-up / headroom

- **warning**: R_kast: clear height 2120 mm after +0 mm floor (< 2300 in a living space) `R_kast`
- **info**: underfloor heating: system 'milled', +0 mm on the current floor. Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the first riser unchanged.
- **info**: the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be measured on site (floor levels, not only ceilings) before choosing the build-up.
- **info**: Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for renovating an existing building the 'rechtens verkregen niveau' applies (the existing 2.45 / 2.35 m may stay, not get worse without reason).

## Metrics

- Room area: 90.6 m2 (dining 13.2, hall 4.5, kitchen 32.4, living 27.8, stair 2.1, storage 9.2, technical 0.3, wc 1.2)
- Counts: items 12, walls_removed 4, walls_added 2, openings_removed 4, openings_added 6, openings_modified 0, rooms_removed 1, rooms_added 3
- Counter length: 3000 mm
- Work triangle: sink-hob 1450 mm, hob-fridge 1867 mm, fridge-sink 3294 mm, sum 6611 mm

| Route from front door | Narrowest width (mm) |
|---|---:|
| living | 1210 |
| kitchen work zone | 1210 |
| garden door O_dining_doors | 1210 |
| garden door O_kitchen_doors | 1210 |
| stair foot F_stair | 1210 |
| door O_toilet (wc/bathroom) | 1210 |

| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |
|---|---|---|---:|---:|
| R_toilet | wc | 940 x 1270 | 1.19 |  |

- Clear height after floor build-up: R_living 2450, R_hall 2450, R_toilet 2450, R_meterkast 2450, R_stair 2450, R_storage 2350, R_kast 2120, R_kitchen 2350, R_kitchen_strip 2450, R_dining 2350
