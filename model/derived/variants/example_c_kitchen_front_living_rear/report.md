# check-variant example_c_kitchen_front_living_rear: OK

**0 errors, 1 warnings, 20 info**

## Walkway widths

- **info**: front door -> living: narrowest free width 1200 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, R_living_ext`
- **info**: front door -> kitchen work zone: narrowest free width 1200 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, K_run_front, K_run_side`
- **info**: front door -> garden door O_dining_doors: narrowest free width 1200 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_dining_doors`
- **info**: front door -> garden door O_kitchen_doors: narrowest free width 1200 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_kitchen_doors`
- **info**: front door -> stair foot F_stair: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, F_stair`
- **info**: front door -> door O_toilet (wc/bathroom): narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_toilet`
- **info**: front door -> door O_bath_door (wc/bathroom): narrowest free width 1130 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_bath_door`

## Kitchen

- **info**: work triangle OK: sink-hob 1536, hob-fridge 1200, fridge-sink 2594, sum 5329 mm `K_run_front, K_run_side, K_tall`

## Sanitary

- **info**: R_bathroom: largest free circle D1363 mm - wheelchair turning circle D1500 does not fit (Woonkeur, not required) `R_bathroom`

## Drains and soil stack

- **warning**: B_toilet (toilet_wall_hung): 4501 mm to the soil stack (orthogonal run ~6338 mm); 110 mm pipe at 1:100-1:50 fall needs 63-127 mm drop - toilet > 4 m from the stack: long 110 mm run in the crawl space, or a separate stack + vent, or a pump `B_toilet, W_shaft`
- **info**: K_run_front (kitchen_run, sink): 1738 mm to the soil stack (orthogonal run ~2324 mm); 40 mm pipe at 1:100-1:50 fall needs 23-46 mm drop `K_run_front, W_shaft`
- **info**: K_run_front (kitchen_run, dishwasher): 1227 mm to the soil stack (orthogonal run ~1724 mm); 50 mm pipe at 1:100-1:50 fall needs 17-34 mm drop `K_run_front, W_shaft`
- **info**: B_shower (shower): 4099 mm to the soil stack (orthogonal run ~5518 mm); 50 mm pipe at 1:100-1:50 fall needs 55-110 mm drop `B_shower, W_shaft`
- **info**: B_basin (washbasin): 4899 mm to the soil stack (orthogonal run ~6928 mm); 40 mm pipe at 1:100-1:50 fall needs 69-139 mm drop `B_basin, W_shaft`
- **info**: U_washer (washing_machine): 5604 mm to the soil stack (orthogonal run ~7878 mm); 40 mm pipe at 1:100-1:50 fall needs 79-158 mm drop `U_washer, W_shaft`
- **info**: U_hp (hp_indoor_unit): 6680 mm to the soil stack (orthogonal run ~9208 mm); 40 mm pipe at 1:100-1:50 fall needs 92-184 mm drop `U_hp, W_shaft`
- **info**: drains run in the crawl space under the prefab concrete systeemvloer only via existing provisions/sleeves (to be checked on site); core drilling the prefab slab needs a structural engineer `W_shaft`

## Structure

- **info**: items against load-bearing walls (fixing units to the concrete is fine; no chasing without an engineer): K_run_front (W_front, W_left); K_run_side (W_left); K_tall (W_left); H_book_1 (W_left); H_book_2 (W_left); L_tv (X_slant); B_shower (W_left, X_berging_front); B_toilet (W_left); B_basin (W_left); U_washer (W_left); U_dryer (W_left); U_hp (W_left); U_shelf (X_slant) `K_run_front, W_front, W_left, K_run_side, K_tall, H_book_1, H_book_2, L_tv, X_slant, B_shower, X_berging_front, B_toilet, B_basin, U_washer, U_dryer, U_hp, U_shelf`

## Floor build-up / headroom

- **info**: underfloor heating: system 'milled', +0 mm on the current floor. Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the first riser unchanged.
- **info**: the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be measured on site (floor levels, not only ceilings) before choosing the build-up.
- **info**: Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for renovating an existing building the 'rechtens verkregen niveau' applies (the existing 2.45 / 2.35 m may stay, not get worse without reason).

## Metrics

- Room area: 90.2 m2 (bathroom 4.5, hall 4.3, kitchen_dining 34.8, living 33.9, stair 2.2, storage 3.4, technical 0.3, utility 5.7, wc 1.2)
- Counts: items 19, walls_removed 0, walls_added 1, openings_removed 1, openings_added 1, openings_modified 0, rooms_removed 3, rooms_added 4
- Counter length: 4343 mm
- Work triangle: sink-hob 1536 mm, hob-fridge 1200 mm, fridge-sink 2594 mm, sum 5329 mm

| Route from front door | Narrowest width (mm) |
|---|---:|
| living | 1200 |
| kitchen work zone | 1200 |
| garden door O_dining_doors | 1200 |
| garden door O_kitchen_doors | 1200 |
| stair foot F_stair | 1210 |
| door O_toilet (wc/bathroom) | 1210 |
| door O_bath_door (wc/bathroom) | 1130 |

Soil stack (W_shaft centre) at (2816.5, 1080.0)

| Item | Type | Role | Straight (mm) | Orthogonal (mm) | Pipe | Drop 1:100-1:50 (mm) |
|---|---|---|---:|---:|---:|---:|
| K_run_front | kitchen_run | sink | 1738 | 2324 | 40 | 23-46 |
| K_run_front | kitchen_run | dishwasher | 1227 | 1724 | 50 | 17-34 |
| B_shower | shower |  | 4099 | 5518 | 50 | 55-110 |
| B_toilet | toilet_wall_hung |  | 4501 | 6338 | 110 | 63-127 |
| B_basin | washbasin |  | 4899 | 6928 | 40 | 69-139 |
| U_washer | washing_machine |  | 5604 | 7878 | 40 | 79-158 |
| U_hp | hp_indoor_unit |  | 6680 | 9208 | 40 | 92-184 |

| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |
|---|---|---|---:|---:|
| R_toilet | wc | 940 x 1270 | 1.19 |  |
| R_bathroom | bathroom | 2031 x 2459 | 4.49 | 1363 |

- Clear height after floor build-up: R_hall 2450, R_toilet 2450, R_meterkast 2450, R_stair 2450, R_kast 2120, R_kitchen_dining_front 2450, R_living_ext 2350, R_bathroom 2350, R_utility 2350
