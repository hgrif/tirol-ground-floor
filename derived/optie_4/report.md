# check-variant optie_4: OK

**0 errors, 12 warnings, 22 info**

## Geometry validity

- **info**: openings removed with their wall: ['O_kast_door']

## Items in rooms

- **info**: I_wc_cabinet (wc_wall_cabinet) is built around W_wc_koof on purpose (0.141 m2 of wall inside it) `I_wc_cabinet, W_wc_koof`
- **info**: L_sofa (sofa_l_rose_velvet) is built around W_rear_orig on purpose (0.000 m2 of wall inside it) `L_sofa, W_rear_orig`

## Clearance zones

- **warning**: K_island (kitchen_island): front clearance (1200 mm) 10% blocked by K_run `K_island, K_run`
- **warning**: K_island (kitchen_island): back clearance (1000 mm) 46% blocked by W_left, W_rear_orig `K_island, W_left, W_rear_orig`
- **warning**: P_cab_rear (kitchen_run_tall): front clearance (900 mm) 35% blocked by P_cab_outer `P_cab_rear, P_cab_outer`

## Walkway widths

- **info**: front door -> living: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, R_living_ext, R_living_back`
- **info**: front door -> kitchen work zone: narrowest free width 920 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, K_run, K_island`
- **info**: front door -> garden door O_dining_doors: narrowest free width 920 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_dining_doors`
- **info**: front door -> garden door O_kitchen_doors: narrowest free width 920 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_kitchen_doors`
- **info**: front door -> stair foot F_stair: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, F_stair`
- **info**: front door -> door O_toilet (wc/bathroom): narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_toilet`

## Door swings

- **info**: O_living_hall: swing not specified (cannot check the leaf) `O_living_hall`

## Kitchen

- **warning**: K_island <-> K_run: 937 mm between facing counters (>= 1200 for two people / open dishwasher, minimum 900) `K_island, K_run`
- **info**: kitchen programme complete: sink K_run, hob K_run, dishwasher K_run, fridge K_tall, freezer K_tall, oven K_tall, oven_compact K_tall
- **info**: work triangle OK: sink-hob 1400, hob-fridge 1250, fridge-sink 2650, sum 5300 mm `K_run, K_tall`

## Sanitary

- **warning**: R_toilet: toilet room floor 940 x 1120 mm in front of koof W_wc_koof (940 x 1270 above it) is below 850 x 1200 (Bouwbesluit 2012 / Bbl); accepted for the renovation - verify with the municipality / contractor `R_toilet, W_wc_koof`
- **warning**: I_wc_toilet_new (toilet_bowl_wall_hung): free zone 800 x 600 mm in front is 16% blocked (NEN 1814 / Woonkeur practice) `I_wc_toilet_new`
- **info**: R_toilet: largest free circle D621 mm - wheelchair turning circle D1500 does not fit (Woonkeur, not required) `R_toilet`

## Drains and soil stack

- **info**: I_wc_toilet_new (toilet_bowl_wall_hung): 647 mm to the soil stack (orthogonal run ~826 mm); 110 mm pipe at 1:100-1:50 fall needs 8-17 mm drop `I_wc_toilet_new, W_shaft`
- **info**: I_wc_fontein_walnut (hand_basin): 1189 mm to the soil stack (orthogonal run ~1666 mm); 40 mm pipe at 1:100-1:50 fall needs 17-33 mm drop `I_wc_fontein_walnut, W_shaft`
- **info**: K_run (kitchen_run, sink): 10006 mm to the soil stack (orthogonal run ~13905 mm); 40 mm pipe at 1:100-1:50 fall needs 139-278 mm drop `K_run, W_shaft`
- **info**: K_run (kitchen_run, dishwasher): 10645 mm to the soil stack (orthogonal run ~14710 mm); 50 mm pipe at 1:100-1:50 fall needs 147-294 mm drop `K_run, W_shaft`
- **info**: drains run in the crawl space under the prefab concrete systeemvloer only via existing provisions/sleeves (to be checked on site); core drilling the prefab slab needs a structural engineer `W_shaft`

## Structure

- **warning**: X_berging_kitchen (partition) removed: load-bearing status unknown - needs structural engineer `X_berging_kitchen`
- **warning**: X_dining_kast (partition) removed: load-bearing status unknown - needs structural engineer `X_dining_kast`
- **warning**: X_right (exterior_extension) removed: load-bearing - needs structural engineer `X_right`
- **warning**: O_rear_merged (added) extends into the pier x 2606-3202 of W_rear_orig: pier + lintels: structural engineer `O_rear_merged, W_rear_orig`
- **warning**: O_rear_merged (added) in load-bearing wall W_rear_orig: lintel / structural engineer `O_rear_merged, W_rear_orig`
- **warning**: O_endwall_wide (added) in load-bearing wall W_left: lintel / structural engineer `O_endwall_wide, W_left`
- **info**: items against load-bearing walls (fixing units to the concrete is fine; no chasing without an engineer): I_wc_cabinet (W_front); I_wc_fontein_walnut (W_front); K_tall (X_slant); K_run (X_slant); K_wall_cab (X_slant); K_island (W_left); S_sofabed (W_left); S_armchair (W_front); L_sofa (W_rear_orig); S_bike_parking_1 (W_left, X_berging_front) `I_wc_cabinet, W_front, I_wc_fontein_walnut, K_tall, X_slant, K_run, K_wall_cab, K_island, W_left, S_sofabed, S_armchair, L_sofa, W_rear_orig, S_bike_parking_1, X_berging_front`

## Floor build-up / headroom

- **info**: underfloor heating: system 'milled', +0 mm on the current floor. Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the first riser unchanged.
- **info**: the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be measured on site (floor levels, not only ceilings) before choosing the build-up.
- **info**: Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for renovating an existing building the 'rechtens verkregen niveau' applies (the existing 2.45 / 2.35 m may stay, not get worse without reason).

## Metrics

- Room area: 89.7 m2 (hall 4.5, kitchen_dining 29.4, living 26.8, stair 2.1, storage 7.7, study 17.8, technical 0.3, wc 1.1)
- Counts: items 69, walls_removed 3, walls_added 3, openings_removed 4, openings_added 3, openings_modified 1, rooms_removed 1, rooms_added 3
- Counter length: 4920 mm
- Work triangle: sink-hob 1400 mm, hob-fridge 1250 mm, fridge-sink 2650 mm, sum 5300 mm

| Route from front door | Narrowest width (mm) |
|---|---:|
| living | 1210 |
| kitchen work zone | 920 |
| garden door O_dining_doors | 920 |
| garden door O_kitchen_doors | 920 |
| stair foot F_stair | 1210 |
| door O_toilet (wc/bathroom) | 1210 |

Soil stack (W_shaft centre) at (2830.5, 1080.0)

| Item | Type | Role | Straight (mm) | Orthogonal (mm) | Pipe | Drop 1:100-1:50 (mm) |
|---|---|---|---:|---:|---:|---:|
| I_wc_toilet_new | toilet_bowl_wall_hung |  | 647 | 826 | 110 | 8-17 |
| I_wc_fontein_walnut | hand_basin |  | 1189 | 1666 | 40 | 17-33 |
| K_run | kitchen_run | sink | 10006 | 13905 | 40 | 139-278 |
| K_run | kitchen_run | dishwasher | 10645 | 14710 | 50 | 147-294 |

| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |
|---|---|---|---:|---:|
| R_toilet | wc | 940 x 1120 | 1.05 | 621 |

- Clear height after floor build-up: R_living 2450, R_hall 2471, R_toilet 2471, R_meterkast 2471, R_stair 2450, R_storage 2469, R_kast 2130, R_kitchen 2350, R_living_ext 2350, R_living_back 2450
