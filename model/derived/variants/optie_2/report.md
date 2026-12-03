# check-variant optie_2: OK

**0 errors, 5 warnings, 19 info**

## Geometry validity

- **info**: openings removed with their wall: ['O_rear_1', 'O_rear_2', 'O_kast_door']

## Walkway widths

- **info**: front door -> living: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, R_living_o2`
- **info**: front door -> kitchen work zone: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, K_run_sink, K_run_garden, K_island`
- **info**: front door -> garden door O_dining_doors: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_dining_doors`
- **info**: front door -> garden door O_kitchen_doors: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_kitchen_doors`
- **info**: front door -> stair foot F_stair: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, F_stair`
- **info**: front door -> door O_toilet (wc/bathroom): narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_toilet`

## Kitchen

- **info**: work triangle OK: sink-hob 2458, hob-fridge 2026, fridge-sink 1250, sum 5733 mm `K_run_sink, K_island, K_tall`
- **info**: K_island <-> K_run_garden: 1210 mm between facing counters (>= 1200 for two people / open dishwasher, minimum 900) `K_island, K_run_garden`
- **info**: K_island <-> K_tall: 1210 mm between facing counters (>= 1200 for two people / open dishwasher, minimum 900) `K_island, K_tall`

## Drains and soil stack

- **info**: K_run_sink (kitchen_run, sink): 5624 mm to the soil stack (orthogonal run ~7284 mm); 40 mm pipe at 1:100-1:50 fall needs 73-146 mm drop `K_run_sink, W_shaft`
- **info**: K_run_sink (kitchen_run, dishwasher): 4933 mm to the soil stack (orthogonal run ~6534 mm); 50 mm pipe at 1:100-1:50 fall needs 65-131 mm drop `K_run_sink, W_shaft`
- **info**: drains run in the crawl space under the prefab concrete systeemvloer only via existing provisions/sleeves (to be checked on site); core drilling the prefab slab needs a structural engineer `W_shaft`

## Structure

- **warning**: W_rear_orig removed: the old rear facade carries the facade above; pier + lintels: structural engineer `W_rear_orig`
- **warning**: W_rear_orig (former_exterior) removed: load-bearing - needs structural engineer `W_rear_orig`
- **warning**: X_dining_kast (partition) removed: load-bearing status unknown - needs structural engineer `X_dining_kast`
- **warning**: X_right (exterior_extension) removed: load-bearing - needs structural engineer `X_right`
- **warning**: O_end_wall_storage (added) in load-bearing wall W_left: lintel / structural engineer `O_end_wall_storage, W_left`
- **info**: K_run_sink (kitchen_run) is a wet item against W_party: no pipe chases in the party wall (sound insulation/fire) - use a pre-wall (voorzetwand) `K_run_sink, W_party`
- **info**: K_run_garden (kitchen_run) is a wet item against W_party: no pipe chases in the party wall (sound insulation/fire) - use a pre-wall (voorzetwand) `K_run_garden, W_party`
- **info**: items against load-bearing walls (fixing units to the concrete is fine; no chasing without an engineer): K_run_sink (W_party); K_tall (W_party); K_run_garden (W_party); K_wall_cab (W_party); P_shelf_front (W_party); S_cab_3 (W_left); L_sofa (W_left) `K_run_sink, W_party, K_tall, K_run_garden, K_wall_cab, P_shelf_front, S_cab_3, W_left, L_sofa`

## Floor build-up / headroom

- **info**: underfloor heating: system 'milled', +0 mm on the current floor. Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the first riser unchanged.
- **info**: the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be measured on site (floor levels, not only ceilings) before choosing the build-up.
- **info**: Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for renovating an existing building the 'rechtens verkregen niveau' applies (the existing 2.45 / 2.35 m may stay, not get worse without reason).

## Metrics

- Room area: 92.4 m2 (dining 24.1, hall 4.5, kitchen 28.0, living 17.8, stair 2.1, storage 14.5, technical 0.3, wc 1.2)
- Counts: items 17, walls_removed 3, walls_added 0, openings_removed 4, openings_added 1, openings_modified 0, rooms_removed 3, rooms_added 4
- Counter length: 5070 mm
- Work triangle: sink-hob 2458 mm, hob-fridge 2026 mm, fridge-sink 1250 mm, sum 5733 mm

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
| K_run_sink | kitchen_run | sink | 5624 | 7284 | 40 | 73-146 |
| K_run_sink | kitchen_run | dishwasher | 4933 | 6534 | 50 | 65-131 |

| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |
|---|---|---|---:|---:|
| R_toilet | wc | 940 x 1270 | 1.19 |  |

- Clear height after floor build-up: R_hall 2450, R_toilet 2450, R_meterkast 2450, R_stair 2450, R_storage 2350, R_living_o2 2450, R_kitchen_o2 2450, R_dining_o2 2350, R_pantry_o2 2120
