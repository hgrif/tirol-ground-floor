# check-variant optie_1: OK

**0 errors, 6 warnings, 11 info**

## Geometry validity

- **info**: openings removed with their wall: ['O_rear_1', 'O_rear_2', 'O_kast_door']

## Walkway widths

- **info**: front door -> living: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, R_living`
- **info**: front door -> kitchen work zone: narrowest free width 920 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, K_island`
- **info**: front door -> garden door O_dining_doors: narrowest free width 920 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_dining_doors`
- **info**: front door -> garden door O_kitchen_doors: narrowest free width 920 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_kitchen_doors`
- **info**: front door -> stair foot F_stair: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, F_stair`
- **info**: front door -> door O_toilet (wc/bathroom): narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_toilet`

## Kitchen

- **warning**: work triangle outside guidance (legs 1200-2700, sum 4000-7900): sink-hob 1450, hob-fridge 5133, fridge-sink 3731, sum 10314 mm `K_island, P_tall_fridge`

## Structure

- **warning**: W_rear_orig removed: the old rear facade carries the facade above; pier + lintels: structural engineer `W_rear_orig`
- **warning**: W_rear_orig (former_exterior) removed: load-bearing - needs structural engineer `W_rear_orig`
- **warning**: X_dining_kast (partition) removed: load-bearing status unknown - needs structural engineer `X_dining_kast`
- **warning**: X_right (exterior_extension) removed: load-bearing - needs structural engineer `X_right`
- **info**: items against load-bearing walls (fixing units to the concrete is fine; no chasing without an engineer): K_tall_col (X_slant); L_sofa (W_left); S_desk (W_party) `K_tall_col, X_slant, L_sofa, W_left, S_desk, W_party`

## Floor build-up / headroom

- **warning**: R_kast: clear height 2120 mm after +0 mm floor (< 2300 in a living space) `R_kast`
- **info**: underfloor heating: system 'milled', +0 mm on the current floor. Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the first riser unchanged.
- **info**: the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be measured on site (floor levels, not only ceilings) before choosing the build-up.
- **info**: Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for renovating an existing building the 'rechtens verkregen niveau' applies (the existing 2.45 / 2.35 m may stay, not get worse without reason).

## Metrics

- Room area: 92.4 m2 (dining 13.2, hall 4.5, kitchen 26.1, living 34.7, stair 2.1, storage 10.4, technical 0.3, wc 1.2)
- Counts: items 12, walls_removed 3, walls_added 0, openings_removed 3, openings_added 0, openings_modified 0, rooms_removed 1, rooms_added 2
- Counter length: 3000 mm
- Work triangle: sink-hob 1450 mm, hob-fridge 5133 mm, fridge-sink 3731 mm, sum 10314 mm

| Route from front door | Narrowest width (mm) |
|---|---:|
| living | 1210 |
| kitchen work zone | 920 |
| garden door O_dining_doors | 920 |
| garden door O_kitchen_doors | 920 |
| stair foot F_stair | 1210 |
| door O_toilet (wc/bathroom) | 1210 |

| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |
|---|---|---|---:|---:|
| R_toilet | wc | 940 x 1270 | 1.19 |  |

- Clear height after floor build-up: R_living 2450, R_hall 2450, R_toilet 2450, R_meterkast 2450, R_stair 2450, R_storage 2350, R_kast 2120, R_kitchen 2350, R_dining 2350
