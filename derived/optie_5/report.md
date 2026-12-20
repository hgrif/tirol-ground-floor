# check-variant optie_5: OK

**0 errors, 24 warnings, 18 info**

## Geometry validity

- **info**: openings removed with their wall: ['O_berging_kitchen', 'O_kast_door']

## Items in rooms

- **warning**: K_front_o5 (kitchen_run_tall) top at 2350 mm is built to the 2350 mm ceiling of R_kitchen_o5 (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `K_front_o5, R_kitchen_o5`
- **warning**: K_wall_slant_o5 (wall_cabinets) top at 2350 mm is built to the 2350 mm ceiling of R_kitchen_o5 (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `K_wall_slant_o5, R_kitchen_o5`
- **warning**: K_wall_corner_o5 (wall_cabinets) top at 2350 mm is built to the 2350 mm ceiling of R_kitchen_o5 (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `K_wall_corner_o5, R_kitchen_o5`
- **warning**: D_table_o5 (dining_table_8): centre is not in any room `D_table_o5`
- **warning**: P_chair_s and P_floor_lamp: soft item overlaps a hard body (tucked under? check) (0.033 m2) `P_chair_s, P_floor_lamp`
- **info**: I_wc_cabinet (wc_wall_cabinet) is built around W_wc_koof on purpose (0.141 m2 of wall inside it) `I_wc_cabinet, W_wc_koof`
- **info**: D_table_o5 (dining_table_8) is built around W_rear_orig on purpose (0.000 m2 of wall inside it) `D_table_o5, W_rear_orig`

## Clearance zones

- **warning**: P_chair_s (armchair_evani): front clearance (450 mm) 23% blocked by X_kast, W_shed_insul `P_chair_s, X_kast, W_shed_insul`
- **warning**: S_bike_parking_1 (bike_parking): front clearance (900 mm) 67% blocked by S_bike_parking_2 `S_bike_parking_1, S_bike_parking_2`
- **warning**: S_bike_parking_2 (bike_parking): front clearance (900 mm) 15% blocked by X_slant `S_bike_parking_2, X_slant`
- **warning**: K_front_o5 (kitchen_run_tall): front clearance (900 mm) 16% blocked by K_run_o5 `K_front_o5, K_run_o5`
- **warning**: K_island_o5 (kitchen_island): front clearance (1200 mm) 11% blocked by X_rear_kitchen, X_rear_dining `K_island_o5, X_rear_kitchen, X_rear_dining`

## Walkway widths

- **info**: front door -> living: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, R_living, R_kast`
- **info**: front door -> kitchen work zone: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, K_run_o5, K_island_o5`
- **info**: front door -> stair foot F_stair: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, F_stair`
- **info**: front door -> door O_toilet (wc/bathroom): narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_toilet`

## Kitchen

- **warning**: work triangle outside guidance (legs 1200-2700, sum 4000-7900): sink-hob 2467, hob-fridge 4169, fridge-sink 2814, sum 9451 mm `K_island_o5, K_run_o5, K_front_o5`
- **warning**: K_island_o5 <-> K_run_o5: 1200 mm between facing counters (>= 1200 for two people / open dishwasher, minimum 900) `K_island_o5, K_run_o5`
- **info**: kitchen programme complete: sink K_island_o5, hob K_run_o5, dishwasher K_island_o5, fridge K_front_o5, freezer K_front_o5, oven K_front_o5, oven_compact K_front_o5

## Sanitary

- **warning**: R_toilet: toilet room floor 940 x 1120 mm in front of koof W_wc_koof (940 x 1270 above it) is below 850 x 1200 (Bouwbesluit 2012 / Bbl); accepted for the renovation - verify with the municipality / contractor `R_toilet, W_wc_koof`
- **warning**: I_wc_toilet_new (toilet_bowl_wall_hung): free zone 800 x 600 mm in front is 16% blocked (NEN 1814 / Woonkeur practice) `I_wc_toilet_new`
- **info**: R_toilet: largest free circle D630 mm - wheelchair turning circle D1500 does not fit (Woonkeur, not required) `R_toilet`

## Drains and soil stack

- **info**: I_wc_toilet_new (toilet_bowl_wall_hung): 644 mm to the soil stack (orthogonal run ~818 mm); 110 mm pipe at 1:100-1:50 fall needs 8-16 mm drop `I_wc_toilet_new, W_shaft`
- **info**: I_wc_fontein_walnut (hand_basin): 1189 mm to the soil stack (orthogonal run ~1666 mm); 40 mm pipe at 1:100-1:50 fall needs 17-33 mm drop `I_wc_fontein_walnut, W_shaft`
- **info**: K_island_o5 (kitchen_island, dishwasher): 10079 mm to the soil stack (orthogonal run ~13123 mm); 50 mm pipe at 1:100-1:50 fall needs 131-262 mm drop `K_island_o5, W_shaft`
- **info**: K_island_o5 (kitchen_island, sink): 10763 mm to the soil stack (orthogonal run ~13928 mm); 40 mm pipe at 1:100-1:50 fall needs 139-279 mm drop `K_island_o5, W_shaft`
- **info**: drains run in the crawl space under the prefab concrete systeemvloer only via existing provisions/sleeves (to be checked on site); core drilling the prefab slab needs a structural engineer `W_shaft`

## Structure

- **warning**: X_berging_kitchen (partition) removed: load-bearing status unknown - needs structural engineer `X_berging_kitchen`
- **warning**: X_dining_kast (partition) removed: load-bearing status unknown - needs structural engineer `X_dining_kast`
- **warning**: X_right (exterior_extension) removed: load-bearing - needs structural engineer `X_right`
- **warning**: O_storage_living_o5 (added) in load-bearing wall W_left: lintel / structural engineer `O_storage_living_o5, W_left`
- **warning**: O_rear_merged_o5 (added) extends into the pier x 2606-3202 of W_rear_orig: pier + lintels: structural engineer `O_rear_merged_o5, W_rear_orig`
- **warning**: O_rear_merged_o5 (added) in load-bearing wall W_rear_orig: lintel / structural engineer `O_rear_merged_o5, W_rear_orig`
- **warning**: O_dining_slide_o5 (added) in load-bearing wall X_rear_dining: lintel / structural engineer `O_dining_slide_o5, X_rear_dining`
- **warning**: O_shed_window_o5 (added) in possibly load-bearing (unknown) wall X_kast: lintel / structural engineer `O_shed_window_o5, X_kast`
- **warning**: O_kitchen_doors (modified) in load-bearing wall X_rear_kitchen: lintel / structural engineer `O_kitchen_doors, X_rear_kitchen`
- **info**: items against load-bearing walls (fixing units to the concrete is fine; no chasing without an engineer): P_chair_s (W_shed_pillar_s); P_chair_n_o5 (W_shed_pillar_w); I_wc_cabinet (W_front); I_wc_fontein_walnut (W_front); S_bike_parking_1 (W_left); K_front_o5 (W_left, X_slant); K_run_o5 (X_slant); K_wall_slant_o5 (X_slant); K_wall_corner_o5 (X_slant); D_table_o5 (W_rear_orig); L_sofa_u_o5 (W_left) `P_chair_s, W_shed_pillar_s, P_chair_n_o5, W_shed_pillar_w, I_wc_cabinet, W_front, I_wc_fontein_walnut, S_bike_parking_1, W_left, K_front_o5, X_slant, K_run_o5, K_wall_slant_o5, K_wall_corner_o5, D_table_o5, W_rear_orig, L_sofa_u_o5`

## Floor build-up / headroom

- **warning**: R_kast: clear height 2130 mm after +0 mm floor (< 2300 in a living space) `R_kast`
- **info**: underfloor heating: system 'milled', +0 mm on the current floor. Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the first riser unchanged.
- **info**: the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be measured on site (floor levels, not only ceilings) before choosing the build-up.
- **info**: Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for renovating an existing building the 'rechtens verkregen niveau' applies (the existing 2.45 / 2.35 m may stay, not get worse without reason).

## Metrics

- Room area: 89.2 m2 (dining 24.5, hall 16.4, kitchen 20.0, living 24.8, stair 2.1, technical 0.3, wc 1.1)
- Counts: items 54, walls_removed 3, walls_added 6, openings_removed 8, openings_added 9, openings_modified 1, rooms_removed 1, rooms_added 3
- Counter length: 8860 mm
- Work triangle: sink-hob 2467 mm, hob-fridge 4169 mm, fridge-sink 2814 mm, sum 9451 mm

| Route from front door | Narrowest width (mm) |
|---|---:|
| living | 1210 |
| kitchen work zone | 1210 |
| stair foot F_stair | 1210 |
| door O_toilet (wc/bathroom) | 1210 |

Soil stack (W_shaft centre) at (2830.5, 1080.0)

| Item | Type | Role | Straight (mm) | Orthogonal (mm) | Pipe | Drop 1:100-1:50 (mm) |
|---|---|---|---:|---:|---:|---:|
| I_wc_toilet_new | toilet_bowl_wall_hung |  | 644 | 818 | 110 | 8-16 |
| I_wc_fontein_walnut | hand_basin |  | 1189 | 1666 | 40 | 17-33 |
| K_island_o5 | kitchen_island | dishwasher | 10079 | 13123 | 50 | 131-262 |
| K_island_o5 | kitchen_island | sink | 10763 | 13928 | 40 | 139-279 |

| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |
|---|---|---|---:|---:|
| R_toilet | wc | 940 x 1120 | 1.05 | 630 |

- Clear height after floor build-up: R_living 2450, R_hall 2471, R_toilet 2471, R_meterkast 2471, R_stair 2450, R_storage 2469, R_kast 2130, R_dining_o5 2350, R_dining_strip_o5 2450, R_kitchen_o5 2350
