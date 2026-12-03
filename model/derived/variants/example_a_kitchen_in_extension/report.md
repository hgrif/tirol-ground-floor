# check-variant example_a_kitchen_in_extension: OK

**0 errors, 0 warnings, 17 info**

## Walkway widths

- **info**: front door -> living: narrowest free width 1200 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, R_living`
- **info**: front door -> kitchen work zone: narrowest free width 1010 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, K_run, K_island`
- **info**: front door -> garden door O_dining_doors: narrowest free width 1010 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_dining_doors`
- **info**: front door -> garden door O_kitchen_doors: narrowest free width 1010 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_kitchen_doors`
- **info**: front door -> stair foot F_stair: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, F_stair`
- **info**: front door -> door O_toilet (wc/bathroom): narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_toilet`

## Kitchen

- **info**: work triangle OK: sink-hob 1350, hob-fridge 2600, fridge-sink 1250, sum 5200 mm `K_run, K_tall`
- **info**: K_island <-> K_run: 1200 mm between facing counters (>= 1200 for two people / open dishwasher, minimum 900) `K_island, K_run`

## Drains and soil stack

- **info**: K_run (kitchen_run, sink): 11422 mm to the soil stack (orthogonal run ~15671 mm); 40 mm pipe at 1:100-1:50 fall needs 157-313 mm drop `K_run, W_shaft`
- **info**: K_run (kitchen_run, dishwasher): 12076 mm to the soil stack (orthogonal run ~16477 mm); 50 mm pipe at 1:100-1:50 fall needs 165-330 mm drop `K_run, W_shaft`
- **info**: U_washer (washing_machine): 4151 mm to the soil stack (orthogonal run ~5728 mm); 40 mm pipe at 1:100-1:50 fall needs 57-115 mm drop `U_washer, W_shaft`
- **info**: U_hp (hp_indoor_unit): 4983 mm to the soil stack (orthogonal run ~7048 mm); 40 mm pipe at 1:100-1:50 fall needs 70-141 mm drop `U_hp, W_shaft`
- **info**: drains run in the crawl space under the prefab concrete systeemvloer only via existing provisions/sleeves (to be checked on site); core drilling the prefab slab needs a structural engineer `W_shaft`

## Structure

- **info**: items against load-bearing walls (fixing units to the concrete is fine; no chasing without an engineer): K_tall (X_slant); K_run (X_slant); K_wall_cab (X_slant); L_tv (W_left); L_book_1 (W_left); L_book_2 (W_left); L_book_3 (W_left); U_washer (W_left); U_dryer (W_left); U_hp (W_left); U_manifold (W_left); U_shelf_1 (X_slant); U_shelf_2 (X_slant) `K_tall, X_slant, K_run, K_wall_cab, L_tv, W_left, L_book_1, L_book_2, L_book_3, U_washer, U_dryer, U_hp, U_manifold, U_shelf_1, U_shelf_2`

## Floor build-up / headroom

- **info**: underfloor heating: system 'milled', +0 mm on the current floor. Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the first riser unchanged.
- **info**: the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be measured on site (floor levels, not only ceilings) before choosing the build-up.
- **info**: Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for renovating an existing building the 'rechtens verkregen niveau' applies (the existing 2.45 / 2.35 m may stay, not get worse without reason).

## Metrics

- Room area: 90.4 m2 (dining 9.8, hall 4.3, kitchen 24.1, living 34.8, stair 2.2, storage 3.4, technical 0.3, utility 10.3, wc 1.2)
- Counts: items 18, walls_removed 0, walls_added 0, openings_removed 0, openings_added 0, openings_modified 0, rooms_removed 2, rooms_added 3
- Counter length: 5000 mm
- Work triangle: sink-hob 1350 mm, hob-fridge 2600 mm, fridge-sink 1250 mm, sum 5200 mm

| Route from front door | Narrowest width (mm) |
|---|---:|
| living | 1200 |
| kitchen work zone | 1010 |
| garden door O_dining_doors | 1010 |
| garden door O_kitchen_doors | 1010 |
| stair foot F_stair | 1210 |
| door O_toilet (wc/bathroom) | 1210 |

Soil stack (W_shaft centre) at (2816.5, 1080.0)

| Item | Type | Role | Straight (mm) | Orthogonal (mm) | Pipe | Drop 1:100-1:50 (mm) |
|---|---|---|---:|---:|---:|---:|
| K_run | kitchen_run | sink | 11422 | 15671 | 40 | 157-313 |
| K_run | kitchen_run | dishwasher | 12076 | 16477 | 50 | 165-330 |
| U_washer | washing_machine |  | 4151 | 5728 | 40 | 57-115 |
| U_hp | hp_indoor_unit |  | 4983 | 7048 | 40 | 70-141 |

| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |
|---|---|---|---:|---:|
| R_toilet | wc | 940 x 1270 | 1.19 |  |

- Clear height after floor build-up: R_living 2450, R_hall 2450, R_toilet 2450, R_meterkast 2450, R_stair 2450, R_kast 2120, R_kitchen 2350, R_dining 2350, R_utility 2350
