# check-variant optie_4: OK

**0 errors, 8 warnings, 23 info**

## Geometry validity

- **info**: openings removed with their wall: ['O_kast_door']

## Items in rooms

- **info**: K_island (kitchen_island) is built around W_left on purpose (0.000 m2 of wall inside it) `K_island, W_left`
- **info**: K_stool_1 (bar_stool) is built around W_left on purpose (0.000 m2 of wall inside it) `K_stool_1, W_left`
- **info**: V_pendant_island (pendant_light) is built around W_left on purpose (0.000 m2 of wall inside it) `V_pendant_island, W_left`

## Clearance zones

- **warning**: K_island (kitchen_island): left clearance (900 mm) 7% blocked by W_left `K_island, W_left`

## Walkway widths

- **info**: front door -> living: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, R_living_ext, R_living_back`
- **info**: front door -> kitchen work zone: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, K_run, K_island`
- **info**: front door -> garden door O_dining_doors: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_dining_doors`
- **info**: front door -> garden door O_kitchen_doors: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_kitchen_doors`
- **info**: front door -> stair foot F_stair: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, F_stair`
- **info**: front door -> door O_toilet (wc/bathroom): narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_toilet`

## Kitchen

- **info**: work triangle OK: sink-hob 1250, hob-fridge 2550, fridge-sink 1300, sum 5100 mm `K_run, K_tall`
- **info**: K_island <-> K_run: 1212 mm between facing counters (>= 1200 for two people / open dishwasher, minimum 900) `K_island, K_run`
- **info**: K_island <-> K_tall: 1212 mm between facing counters (>= 1200 for two people / open dishwasher, minimum 900) `K_island, K_tall`

## Sanitary

- **warning**: R_toilet: toilet room floor 940 x 1120 mm in front of koof W_wc_koof (940 x 1270 above it) is below 850 x 1200 (Bouwbesluit 2012 / Bbl); accepted for the renovation - verify with the municipality / contractor `R_toilet, W_wc_koof`
- **warning**: I_wc_toilet_new (toilet_bowl_wall_hung): free zone 800 x 600 mm in front is 15% blocked (NEN 1814 / Woonkeur practice) `I_wc_toilet_new`
- **info**: R_toilet: largest free circle D630 mm - wheelchair turning circle D1500 does not fit (Woonkeur, not required) `R_toilet`

## Drains and soil stack

- **info**: I_wc_fontein (hand_basin): 1192 mm to the soil stack (orthogonal run ~1668 mm); 40 mm pipe at 1:100-1:50 fall needs 17-33 mm drop `I_wc_fontein, W_shaft`
- **info**: I_wc_toilet_new (toilet_bowl_wall_hung): 642 mm to the soil stack (orthogonal run ~812 mm); 110 mm pipe at 1:100-1:50 fall needs 8-16 mm drop `I_wc_toilet_new, W_shaft`
- **info**: K_run (kitchen_run, dishwasher): 7687 mm to the soil stack (orthogonal run ~10863 mm); 50 mm pipe at 1:100-1:50 fall needs 109-217 mm drop `K_run, W_shaft`
- **info**: K_run (kitchen_run, sink): 8282 mm to the soil stack (orthogonal run ~11668 mm); 40 mm pipe at 1:100-1:50 fall needs 117-233 mm drop `K_run, W_shaft`
- **info**: drains run in the crawl space under the prefab concrete systeemvloer only via existing provisions/sleeves (to be checked on site); core drilling the prefab slab needs a structural engineer `W_shaft`

## Structure

- **warning**: X_berging_kitchen (partition) removed: load-bearing status unknown - needs structural engineer `X_berging_kitchen`
- **warning**: X_right (exterior_extension) removed: load-bearing - needs structural engineer `X_right`
- **warning**: O_rear_merged (added) extends into the pier x 2600-3230 of W_rear_orig: pier + lintels: structural engineer `O_rear_merged, W_rear_orig`
- **warning**: O_rear_merged (added) in load-bearing wall W_rear_orig: lintel / structural engineer `O_rear_merged, W_rear_orig`
- **warning**: O_endwall_wide (added) in load-bearing wall W_left: lintel / structural engineer `O_endwall_wide, W_left`
- **info**: items against load-bearing walls (fixing units to the concrete is fine; no chasing without an engineer): I_wc_fontein (W_front); K_tall (X_slant); K_run (X_slant); K_wall_cab (X_slant); K_island (W_left); S_desk (W_front) `I_wc_fontein, W_front, K_tall, X_slant, K_run, K_wall_cab, K_island, W_left, S_desk`

## Floor build-up / headroom

- **info**: underfloor heating: system 'milled', +0 mm on the current floor. Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the first riser unchanged.
- **info**: the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be measured on site (floor levels, not only ceilings) before choosing the build-up.
- **info**: Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for renovating an existing building the 'rechtens verkregen niveau' applies (the existing 2.45 / 2.35 m may stay, not get worse without reason).

## Metrics

- Room area: 90.9 m2 (hall 4.5, kitchen_dining 29.8, living 26.7, stair 2.1, storage 8.7, study 17.8, technical 0.3, wc 1.1)
- Counts: items 18, walls_removed 2, walls_added 2, openings_removed 4, openings_added 3, openings_modified 0, rooms_removed 1, rooms_added 3
- Counter length: 5000 mm
- Work triangle: sink-hob 1250 mm, hob-fridge 2550 mm, fridge-sink 1300 mm, sum 5100 mm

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
| I_wc_fontein | hand_basin |  | 1192 | 1668 | 40 | 17-33 |
| I_wc_toilet_new | toilet_bowl_wall_hung |  | 642 | 812 | 110 | 8-16 |
| K_run | kitchen_run | dishwasher | 7687 | 10863 | 50 | 109-217 |
| K_run | kitchen_run | sink | 8282 | 11668 | 40 | 117-233 |

| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |
|---|---|---|---:|---:|
| R_toilet | wc | 940 x 1120 | 1.05 | 630 |

- Clear height after floor build-up: R_living 2450, R_hall 2450, R_toilet 2450, R_meterkast 2450, R_stair 2450, R_storage 2350, R_kast 2120, R_kitchen 2350, R_living_ext 2350, R_living_back 2450
