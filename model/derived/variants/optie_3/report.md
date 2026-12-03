# check-variant optie_3: OK

**0 errors, 4 warnings, 18 info**

## Geometry validity

- **info**: openings removed with their wall: ['O_kast_door']

## Items in rooms

- **info**: K_peninsula (kitchen_peninsula) is built around W_rear_orig on purpose (0.157 m2 of wall inside it) `K_peninsula, W_rear_orig`

## Clearance zones

- **warning**: L_sofa_front (sofa_2): front clearance (450 mm) 90% blocked by L_sofa_corner `L_sofa_front, L_sofa_corner`

## Walkway widths

- **info**: front door -> living: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, R_living`
- **info**: front door -> kitchen work zone: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, K_run, K_peninsula`
- **info**: front door -> garden door O_dining_doors: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_dining_doors`
- **info**: front door -> garden door O_kitchen_doors: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_kitchen_doors`
- **info**: front door -> stair foot F_stair: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, F_stair`
- **info**: front door -> door O_toilet (wc/bathroom): narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_toilet`

## Kitchen

- **info**: work triangle OK: sink-hob 1511, hob-fridge 2635, fridge-sink 1313, sum 5460 mm `K_run, K_peninsula, K_tall`

## Drains and soil stack

- **info**: K_run (kitchen_run, sink): 8201 mm to the soil stack (orthogonal run ~10128 mm); 40 mm pipe at 1:100-1:50 fall needs 101-203 mm drop `K_run, W_shaft`
- **info**: K_run (kitchen_run, dishwasher): 8069 mm to the soil stack (orthogonal run ~9578 mm); 50 mm pipe at 1:100-1:50 fall needs 96-192 mm drop `K_run, W_shaft`
- **info**: T_hp (hp_indoor_unit): 10363 mm to the soil stack (orthogonal run ~11950 mm); 40 mm pipe at 1:100-1:50 fall needs 120-239 mm drop `T_hp, W_shaft`
- **info**: drains run in the crawl space under the prefab concrete systeemvloer only via existing provisions/sleeves (to be checked on site); core drilling the prefab slab needs a structural engineer `W_shaft`

## Structure

- **warning**: X_dining_kast (partition) removed: load-bearing status unknown - needs structural engineer `X_dining_kast`
- **warning**: X_right (exterior_extension) removed: load-bearing - needs structural engineer `X_right`
- **info**: K_run (kitchen_run) is a wet item against W_party: no pipe chases in the party wall (sound insulation/fire) - use a pre-wall (voorzetwand) `K_run, W_party`
- **info**: items against load-bearing walls (fixing units to the concrete is fine; no chasing without an engineer): K_run (W_party, W_rear_orig); K_peninsula (W_rear_orig); T_hp (X_rear_dining); L_sofa_front (W_front, W_left); L_sofa_corner (W_left); S_desk (W_party); C_shelves (W_left); M_coats (W_left); M_bench (W_left) `K_run, W_party, W_rear_orig, K_peninsula, T_hp, X_rear_dining, L_sofa_front, W_front, W_left, L_sofa_corner, S_desk, C_shelves, M_coats, M_bench`

## Floor build-up / headroom

- **warning**: R_kast: clear height 2120 mm after +0 mm floor (< 2300 in a living space) `R_kast`
- **info**: underfloor heating: system 'milled', +0 mm on the current floor. Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the first riser unchanged.
- **info**: the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be measured on site (floor levels, not only ceilings) before choosing the build-up.
- **info**: Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for renovating an existing building the 'rechtens verkregen niveau' applies (the existing 2.45 / 2.35 m may stay, not get worse without reason).

## Metrics

- Room area: 91.1 m2 (dining 24.1, hall 14.9, kitchen 13.9, living 34.7, stair 2.1, technical 0.3, wc 1.2)
- Counts: items 16, walls_removed 2, walls_added 0, openings_removed 1, openings_added 0, openings_modified 0, rooms_removed 1, rooms_added 2
- Counter length: 4200 mm
- Work triangle: sink-hob 1511 mm, hob-fridge 2635 mm, fridge-sink 1313 mm, sum 5460 mm

| Route from front door | Narrowest width (mm) |
|---|---:|
| living | 1210 |
| kitchen work zone | 1210 |
| garden door O_dining_doors | 1210 |
| garden door O_kitchen_doors | 1210 |
| stair foot F_stair | 1210 |
| door O_toilet (wc/bathroom) | 1210 |

Soil stack (W_shaft centre) at (2836.5, 1080.0)

| Item | Type | Role | Straight (mm) | Orthogonal (mm) | Pipe | Drop 1:100-1:50 (mm) |
|---|---|---|---:|---:|---:|---:|
| K_run | kitchen_run | sink | 8201 | 10128 | 40 | 101-203 |
| K_run | kitchen_run | dishwasher | 8069 | 9578 | 50 | 96-192 |
| T_hp | hp_indoor_unit |  | 10363 | 11950 | 40 | 120-239 |

| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |
|---|---|---|---:|---:|
| R_toilet | wc | 940 x 1270 | 1.19 |  |

- Clear height after floor build-up: R_living 2450, R_hall 2450, R_toilet 2450, R_meterkast 2450, R_stair 2450, R_storage 2350, R_kast 2120, R_kitchen 2350, R_dining 2350
