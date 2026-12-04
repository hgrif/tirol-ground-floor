# check-variant optie_2: OK

**0 errors, 13 warnings, 24 info**

## Geometry validity

- **info**: openings removed with their wall: ['O_living_hall', 'O_kast_door']

## Items in rooms

- **warning**: S_cab_1 (wardrobe) top at 2350 mm is built to the 2350 mm ceiling of R_dining_o2 (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `S_cab_1, R_dining_o2`
- **warning**: S_cab_2 (wardrobe) top at 2350 mm is built to the 2350 mm ceiling of R_dining_o2 (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `S_cab_2, R_dining_o2`
- **warning**: S_cab_3 (wardrobe) top at 2350 mm is built to the 2350 mm ceiling of R_dining_o2 (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `S_cab_3, R_dining_o2`
- **warning**: K_shed_tall (kitchen_run_tall) top at 2120 mm is built to the 2130 mm ceiling of R_pantry_o2 (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `K_shed_tall, R_pantry_o2`
- **warning**: S_shed_cab_rear (wardrobe) top at 2120 mm is built to the 2130 mm ceiling of R_pantry_o2 (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `S_shed_cab_rear, R_pantry_o2`
- **info**: K_island (kitchen_island) is built around W_rear_orig on purpose (0.157 m2 of wall inside it) `K_island, W_rear_orig`
- **info**: S_cab_1 (wardrobe) is built around X_slant on purpose (0.030 m2 of wall inside it) `S_cab_1, X_slant`

## Walkway widths

- **info**: front door -> living: narrowest free width 1090 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, R_living_o2`
- **info**: front door -> kitchen work zone: narrowest free width 1090 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, K_run_sink, K_island`
- **info**: front door -> garden door O_dining_doors: narrowest free width 1090 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_dining_doors`
- **info**: front door -> garden door O_kitchen_doors: narrowest free width 1090 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_kitchen_doors`
- **info**: front door -> stair foot F_stair: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, F_stair`
- **info**: front door -> door O_toilet (wc/bathroom): narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_toilet`

## Door swings

- **warning**: door swings of O_stair_kast and O_hall_glass_door collide `O_stair_kast, O_hall_glass_door`

## Kitchen

- **info**: kitchen programme complete: sink K_run_sink, hob K_island, dishwasher K_run_sink, fridge K_tall, freezer K_shed_tall, oven K_tall, oven_compact K_tall
- **info**: work triangle OK: sink-hob 2021, hob-fridge 2608, fridge-sink 1600, sum 6229 mm `K_run_sink, K_island, K_tall`
- **info**: K_island <-> K_run_sink: 1210 mm between facing counters (>= 1200 for two people / open dishwasher, minimum 900) `K_island, K_run_sink`
- **info**: K_island <-> K_shed_tall: 1830 mm between facing counters (>= 1200 for two people / open dishwasher, minimum 900) `K_island, K_shed_tall`

## Sanitary

- **warning**: R_toilet: toilet room floor 940 x 1120 mm in front of koof W_wc_koof (940 x 1270 above it) is below 850 x 1200 (Bouwbesluit 2012 / Bbl); accepted for the renovation - verify with the municipality / contractor `R_toilet, W_wc_koof`
- **warning**: I_wc_toilet_new (toilet_bowl_wall_hung): free zone 800 x 600 mm in front is 15% blocked (NEN 1814 / Woonkeur practice) `I_wc_toilet_new`
- **info**: R_toilet: largest free circle D630 mm - wheelchair turning circle D1500 does not fit (Woonkeur, not required) `R_toilet`

## Drains and soil stack

- **info**: I_wc_fontein (hand_basin): 1192 mm to the soil stack (orthogonal run ~1668 mm); 40 mm pipe at 1:100-1:50 fall needs 17-33 mm drop `I_wc_fontein, W_shaft`
- **info**: I_wc_toilet_new (toilet_bowl_wall_hung): 642 mm to the soil stack (orthogonal run ~812 mm); 110 mm pipe at 1:100-1:50 fall needs 8-16 mm drop `I_wc_toilet_new, W_shaft`
- **info**: K_run_sink (kitchen_run, sink): 6900 mm to the soil stack (orthogonal run ~8634 mm); 40 mm pipe at 1:100-1:50 fall needs 86-173 mm drop `K_run_sink, W_shaft`
- **info**: K_run_sink (kitchen_run, dishwasher): 6329 mm to the soil stack (orthogonal run ~8034 mm); 50 mm pipe at 1:100-1:50 fall needs 80-161 mm drop `K_run_sink, W_shaft`
- **info**: drains run in the crawl space under the prefab concrete systeemvloer only via existing provisions/sleeves (to be checked on site); core drilling the prefab slab needs a structural engineer `W_shaft`

## Structure

- **warning**: X_berging_kitchen (partition) removed: load-bearing status unknown - needs structural engineer `X_berging_kitchen`
- **warning**: X_dining_kast (partition) removed: load-bearing status unknown - needs structural engineer `X_dining_kast`
- **warning**: X_right (exterior_extension) removed: load-bearing - needs structural engineer `X_right`
- **warning**: O_end_wall_storage (added) in load-bearing wall W_left: lintel / structural engineer `O_end_wall_storage, W_left`
- **info**: K_run_sink (kitchen_run) is a wet item against W_party: no pipe chases in the party wall (sound insulation/fire) - use a pre-wall (voorzetwand) `K_run_sink, W_party`
- **info**: items against load-bearing walls (fixing units to the concrete is fine; no chasing without an engineer): I_wc_fontein (W_front); K_tall (W_party); K_run_sink (W_party, W_rear_orig); K_wall_cab (W_party, W_rear_orig); K_island (W_rear_orig); S_cab_1 (X_slant); S_cab_3 (W_left); L_bench (W_front, W_left); L_sofa (W_left); K_shed_tall (W_shed_pillar); S_shed_cab_rear (W_shed_pillar) `I_wc_fontein, W_front, K_tall, W_party, K_run_sink, W_rear_orig, K_wall_cab, K_island, S_cab_1, X_slant, S_cab_3, W_left, L_bench, L_sofa, K_shed_tall, W_shed_pillar, S_shed_cab_rear`

## Floor build-up / headroom

- **warning**: R_pantry_o2: clear height 2130 mm after +0 mm floor (< 2300 in a living space) `R_pantry_o2`
- **info**: underfloor heating: system 'milled', +0 mm on the current floor. Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the first riser unchanged.
- **info**: the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be measured on site (floor levels, not only ceilings) before choosing the build-up.
- **info**: Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for renovating an existing building the 'rechtens verkregen niveau' applies (the existing 2.45 / 2.35 m may stay, not get worse without reason).

## Metrics

- Room area: 89.7 m2 (dining 33.0, hall 7.0, kitchen 19.8, living 15.1, stair 2.1, storage 11.3, technical 0.3, wc 1.1)
- Counts: items 24, walls_removed 4, walls_added 6, openings_removed 3, openings_added 2, openings_modified 1, rooms_removed 3, rooms_added 4
- Counter length: 5220 mm
- Work triangle: sink-hob 2021 mm, hob-fridge 2608 mm, fridge-sink 1600 mm, sum 6229 mm

| Route from front door | Narrowest width (mm) |
|---|---:|
| living | 1090 |
| kitchen work zone | 1090 |
| garden door O_dining_doors | 1090 |
| garden door O_kitchen_doors | 1090 |
| stair foot F_stair | 1210 |
| door O_toilet (wc/bathroom) | 1210 |

Soil stack (W_shaft centre) at (2836.5, 1080.0)

| Item | Type | Role | Straight (mm) | Orthogonal (mm) | Pipe | Drop 1:100-1:50 (mm) |
|---|---|---|---:|---:|---:|---:|
| I_wc_fontein | hand_basin |  | 1192 | 1668 | 40 | 17-33 |
| I_wc_toilet_new | toilet_bowl_wall_hung |  | 642 | 812 | 110 | 8-16 |
| K_run_sink | kitchen_run | sink | 6900 | 8634 | 40 | 86-173 |
| K_run_sink | kitchen_run | dishwasher | 6329 | 8034 | 50 | 80-161 |

| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |
|---|---|---|---:|---:|
| R_toilet | wc | 940 x 1120 | 1.05 | 630 |

- Clear height after floor build-up: R_hall 2450, R_toilet 2450, R_meterkast 2450, R_stair 2450, R_storage 2350, R_living_o2 2450, R_kitchen_o2 2450, R_dining_o2 2350, R_pantry_o2 2130
