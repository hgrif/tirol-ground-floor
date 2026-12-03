# check-variant optie_3: OK

**0 errors, 7 warnings, 15 info**

## Geometry validity

- **info**: openings removed with their wall: ['O_rear_1', 'O_rear_2', 'O_kast_door']

## Clearance zones

- **warning**: L_sofa_front (sofa_2): front clearance (450 mm) 90% blocked by L_sofa_corner `L_sofa_front, L_sofa_corner`

## Walkway widths

- **info**: front door -> living: narrowest free width 1200 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, R_living`
- **info**: front door -> kitchen work zone: narrowest free width 1190 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, K_run, K_peninsula`
- **info**: front door -> garden door O_dining_doors: narrowest free width 1190 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_dining_doors`
- **info**: front door -> garden door O_kitchen_doors: narrowest free width 1190 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_kitchen_doors`
- **info**: front door -> stair foot F_stair: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, F_stair`
- **info**: front door -> door O_toilet (wc/bathroom): narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_toilet`

## Kitchen

- **warning**: work triangle outside guidance (legs 1200-2700, sum 4000-7900): sink-hob 1263, hob-fridge 2779, fridge-sink 1549, sum 5591 mm `K_run, K_peninsula, K_tall`

## Drains and soil stack

- **info**: K_run (kitchen_run, dishwasher): 8540 mm to the soil stack (orthogonal run ~10508 mm); 50 mm pipe at 1:100-1:50 fall needs 105-210 mm drop `K_run, W_shaft`
- **info**: K_run (kitchen_run, sink): 8410 mm to the soil stack (orthogonal run ~9958 mm); 40 mm pipe at 1:100-1:50 fall needs 100-199 mm drop `K_run, W_shaft`
- **info**: T_hp (hp_indoor_unit): 10366 mm to the soil stack (orthogonal run ~11970 mm); 40 mm pipe at 1:100-1:50 fall needs 120-239 mm drop `T_hp, W_shaft`
- **info**: drains run in the crawl space under the prefab concrete systeemvloer only via existing provisions/sleeves (to be checked on site); core drilling the prefab slab needs a structural engineer `W_shaft`

## Structure

- **warning**: W_rear_orig removed: the old rear facade carries the facade above; pier + lintels: structural engineer `W_rear_orig`
- **warning**: W_rear_orig (former_exterior) removed: load-bearing - needs structural engineer `W_rear_orig`
- **warning**: X_dining_kast (partition) removed: load-bearing status unknown - needs structural engineer `X_dining_kast`
- **warning**: X_right (exterior_extension) removed: load-bearing - needs structural engineer `X_right`
- **info**: items against load-bearing walls (fixing units to the concrete is fine; no chasing without an engineer): T_hp (X_rear_dining); L_sofa_front (W_front, W_left); L_sofa_corner (W_left); S_desk (W_party); C_shelves (W_left); M_coats (W_left); M_bench (W_left) `T_hp, X_rear_dining, L_sofa_front, W_front, W_left, L_sofa_corner, S_desk, W_party, C_shelves, M_coats, M_bench`

## Floor build-up / headroom

- **warning**: R_kast: clear height 2120 mm after +0 mm floor (< 2300 in a living space) `R_kast`
- **info**: underfloor heating: system 'milled', +0 mm on the current floor. Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the first riser unchanged.
- **info**: the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be measured on site (floor levels, not only ceilings) before choosing the build-up.
- **info**: Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for renovating an existing building the 'rechtens verkregen niveau' applies (the existing 2.45 / 2.35 m may stay, not get worse without reason).

## Metrics

- Room area: 92.3 m2 (dining 24.1, hall 14.6, kitchen 15.2, living 34.8, stair 2.2, technical 0.3, wc 1.2)
- Counts: items 16, walls_removed 3, walls_added 0, openings_removed 3, openings_added 0, openings_modified 0, rooms_removed 1, rooms_added 2
- Counter length: 4200 mm
- Work triangle: sink-hob 1263 mm, hob-fridge 2779 mm, fridge-sink 1549 mm, sum 5591 mm

| Route from front door | Narrowest width (mm) |
|---|---:|
| living | 1200 |
| kitchen work zone | 1190 |
| garden door O_dining_doors | 1190 |
| garden door O_kitchen_doors | 1190 |
| stair foot F_stair | 1210 |
| door O_toilet (wc/bathroom) | 1210 |

Soil stack (W_shaft centre) at (2816.5, 1080.0)

| Item | Type | Role | Straight (mm) | Orthogonal (mm) | Pipe | Drop 1:100-1:50 (mm) |
|---|---|---|---:|---:|---:|---:|
| K_run | kitchen_run | dishwasher | 8540 | 10508 | 50 | 105-210 |
| K_run | kitchen_run | sink | 8410 | 9958 | 40 | 100-199 |
| T_hp | hp_indoor_unit |  | 10366 | 11970 | 40 | 120-239 |

| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |
|---|---|---|---:|---:|
| R_toilet | wc | 940 x 1270 | 1.19 |  |

- Clear height after floor build-up: R_living 2450, R_hall 2450, R_toilet 2450, R_meterkast 2450, R_stair 2450, R_storage 2350, R_kast 2120, R_kitchen 2350, R_dining 2350
