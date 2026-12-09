# check-variant optie_5: OK

**0 errors, 13 warnings, 20 info**

## Geometry validity

- **info**: openings removed with their wall: ['O_berging_kitchen', 'O_kast_door']

## Clearance zones

- **warning**: P_chair_n_o5 (armchair_evani): front clearance (450 mm) 6% blocked by P_chair_s `P_chair_n_o5, P_chair_s`
- **warning**: K_island_o5 (kitchen_island): front clearance (1200 mm) 5% blocked by X_rear_kitchen, X_rear_dining `K_island_o5, X_rear_kitchen, X_rear_dining`
- **warning**: L_sofa_u_o5 (sofa_l): front clearance (450 mm) 20% blocked by L_sofa_u_arm_o5 `L_sofa_u_o5, L_sofa_u_arm_o5`

## Walkway widths

- **info**: front door -> living: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, R_living, R_kast`
- **info**: front door -> kitchen work zone: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, K_run_o5, K_island_o5`
- **info**: front door -> garden door O_dining_doors: narrowest free width 1120 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_dining_doors`
- **info**: front door -> garden door O_kitchen_doors: narrowest free width 1140 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_kitchen_doors`
- **info**: front door -> stair foot F_stair: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, F_stair`
- **info**: front door -> door O_toilet (wc/bathroom): narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_toilet`

## Kitchen

- **warning**: K_island_o5 <-> K_tall_o5: 1200 mm between facing counters (>= 1200 for two people / open dishwasher, minimum 900) `K_island_o5, K_tall_o5`
- **info**: kitchen programme complete: sink K_run_o5, hob K_island_o5, dishwasher K_run_o5, fridge K_tall_o5, freezer K_tall_o5, oven K_tall_o5, oven_compact K_tall_o5
- **info**: work triangle OK: sink-hob 2032, hob-fridge 2569, fridge-sink 1300, sum 5902 mm `K_run_o5, K_island_o5, K_tall_o5`
- **info**: K_island_o5 <-> K_run_o5: 1200 mm between facing counters (>= 1200 for two people / open dishwasher, minimum 900) `K_island_o5, K_run_o5`

## Sanitary

- **warning**: R_toilet: toilet room floor 940 x 1120 mm in front of koof W_wc_koof (940 x 1270 above it) is below 850 x 1200 (Bouwbesluit 2012 / Bbl); accepted for the renovation - verify with the municipality / contractor `R_toilet, W_wc_koof`
- **warning**: I_wc_toilet_new (toilet_bowl_wall_hung): free zone 800 x 600 mm in front is 15% blocked (NEN 1814 / Woonkeur practice) `I_wc_toilet_new`
- **info**: R_toilet: largest free circle D630 mm - wheelchair turning circle D1500 does not fit (Woonkeur, not required) `R_toilet`

## Drains and soil stack

- **info**: I_wc_fontein (hand_basin): 1192 mm to the soil stack (orthogonal run ~1668 mm); 40 mm pipe at 1:100-1:50 fall needs 17-33 mm drop `I_wc_fontein, W_shaft`
- **info**: I_wc_toilet_new (toilet_bowl_wall_hung): 642 mm to the soil stack (orthogonal run ~812 mm); 110 mm pipe at 1:100-1:50 fall needs 8-16 mm drop `I_wc_toilet_new, W_shaft`
- **info**: K_run_o5 (kitchen_run, dishwasher): 10869 mm to the soil stack (orthogonal run ~14993 mm); 50 mm pipe at 1:100-1:50 fall needs 150-300 mm drop `K_run_o5, W_shaft`
- **info**: K_run_o5 (kitchen_run, sink): 11425 mm to the soil stack (orthogonal run ~15683 mm); 40 mm pipe at 1:100-1:50 fall needs 157-314 mm drop `K_run_o5, W_shaft`
- **info**: drains run in the crawl space under the prefab concrete systeemvloer only via existing provisions/sleeves (to be checked on site); core drilling the prefab slab needs a structural engineer `W_shaft`

## Structure

- **warning**: X_berging_kitchen (partition) removed: load-bearing status unknown - needs structural engineer `X_berging_kitchen`
- **warning**: X_dining_kast (partition) removed: load-bearing status unknown - needs structural engineer `X_dining_kast`
- **warning**: X_right (exterior_extension) removed: load-bearing - needs structural engineer `X_right`
- **warning**: O_storage_living_o5 (added) in load-bearing wall W_left: lintel / structural engineer `O_storage_living_o5, W_left`
- **warning**: O_rear_merged_o5 (added) extends into the pier x 2600-3230 of W_rear_orig: pier + lintels: structural engineer `O_rear_merged_o5, W_rear_orig`
- **warning**: O_rear_merged_o5 (added) in load-bearing wall W_rear_orig: lintel / structural engineer `O_rear_merged_o5, W_rear_orig`
- **info**: items against load-bearing walls (fixing units to the concrete is fine; no chasing without an engineer): I_wc_fontein (W_front); P_chair_n_o5 (W_shed_pillar_w); K_tall_o5 (X_slant); K_run_o5 (X_slant); L_sofa_u_o5 (W_left) `I_wc_fontein, W_front, P_chair_n_o5, W_shed_pillar_w, K_tall_o5, X_slant, K_run_o5, L_sofa_u_o5, W_left`

## Floor build-up / headroom

- **warning**: R_kast: clear height 2130 mm after +0 mm floor (< 2300 in a living space) `R_kast`
- **info**: underfloor heating: system 'milled', +0 mm on the current floor. Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the first riser unchanged.
- **info**: the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be measured on site (floor levels, not only ceilings) before choosing the build-up.
- **info**: Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for renovating an existing building the 'rechtens verkregen niveau' applies (the existing 2.45 / 2.35 m may stay, not get worse without reason).

## Metrics

- Room area: 89.4 m2 (dining 24.5, hall 16.5, kitchen 20.2, living 24.9, stair 2.1, technical 0.3, wc 1.1)
- Counts: items 11, walls_removed 3, walls_added 6, openings_removed 5, openings_added 6, openings_modified 0, rooms_removed 1, rooms_added 3
- Counter length: 7200 mm
- Work triangle: sink-hob 2032 mm, hob-fridge 2569 mm, fridge-sink 1300 mm, sum 5902 mm

| Route from front door | Narrowest width (mm) |
|---|---:|
| living | 1210 |
| kitchen work zone | 1210 |
| garden door O_dining_doors | 1120 |
| garden door O_kitchen_doors | 1140 |
| stair foot F_stair | 1210 |
| door O_toilet (wc/bathroom) | 1210 |

Soil stack (W_shaft centre) at (2836.5, 1080.0)

| Item | Type | Role | Straight (mm) | Orthogonal (mm) | Pipe | Drop 1:100-1:50 (mm) |
|---|---|---|---:|---:|---:|---:|
| I_wc_fontein | hand_basin |  | 1192 | 1668 | 40 | 17-33 |
| I_wc_toilet_new | toilet_bowl_wall_hung |  | 642 | 812 | 110 | 8-16 |
| K_run_o5 | kitchen_run | dishwasher | 10869 | 14993 | 50 | 150-300 |
| K_run_o5 | kitchen_run | sink | 11425 | 15683 | 40 | 157-314 |

| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |
|---|---|---|---:|---:|
| R_toilet | wc | 940 x 1120 | 1.05 | 630 |

- Clear height after floor build-up: R_living 2450, R_hall 2450, R_toilet 2450, R_meterkast 2450, R_stair 2450, R_storage 2350, R_kast 2130, R_dining_o5 2350, R_dining_strip_o5 2450, R_kitchen_o5 2350
