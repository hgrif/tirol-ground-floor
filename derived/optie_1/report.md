# check-variant optie_1: OK

**0 errors, 16 warnings, 21 info**

## Geometry validity

- **info**: openings removed with their wall: ['O_kast_door']

## Items in rooms

- **warning**: S_shed_cab_n_main (wardrobe) top at 2120 mm is built to the 2130 mm ceiling of R_kast (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `S_shed_cab_n_main, R_kast`
- **warning**: S_shed_cab_n_rear (wardrobe) top at 2120 mm is built to the 2130 mm ceiling of R_kast (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `S_shed_cab_n_rear, R_kast`
- **warning**: K_tall_col (kitchen_run_tall) top at 2340 mm is built to the 2350 mm ceiling of R_kitchen (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `K_tall_col, R_kitchen`
- **info**: I_wc_cabinet (wc_wall_cabinet) is built around W_wc_koof on purpose (0.141 m2 of wall inside it) `I_wc_cabinet, W_wc_koof`
- **info**: K_tall_col (kitchen_run_tall) is built around X_berging_kitchen_new on purpose (0.031 m2 of wall inside it) `K_tall_col, X_berging_kitchen_new`
- **info**: K_counter (kitchen_counter_through_wall) is built around W_left, W_rear_orig on purpose (0.323 m2 of wall inside it) `K_counter, W_left, W_rear_orig`

## Clearance zones

- **warning**: S_shed_cab_n_main (wardrobe): front clearance (900 mm) 4% blocked by P_chair_s `S_shed_cab_n_main, P_chair_s`
- **warning**: S_shed_cab_n_rear (wardrobe): front clearance (900 mm) 4% blocked by P_chair_s `S_shed_cab_n_rear, P_chair_s`
- **warning**: S_bike_parking_1 (bike_parking): front clearance (900 mm) 67% blocked by S_bike_parking_2 `S_bike_parking_1, S_bike_parking_2`
- **warning**: S_bike_parking_2 (bike_parking): front clearance (900 mm) 15% blocked by X_slant `S_bike_parking_2, X_slant`

## Walkway widths

- **info**: front door -> living: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, R_living, R_kast`
- **info**: front door -> kitchen work zone: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, K_counter`
- **info**: front door -> garden door O_dining_doors: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_dining_doors`
- **info**: front door -> garden door O_kitchen_doors: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_kitchen_doors`
- **info**: front door -> stair foot F_stair: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, F_stair`
- **info**: front door -> door O_toilet (wc/bathroom): narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_toilet`

## Kitchen

- **warning**: work triangle outside guidance (legs 1200-2700, sum 4000-7900): sink-hob 1575, hob-fridge 4965, fridge-sink 3392, sum 9932 mm `K_counter, K_tall_col`
- **info**: kitchen programme complete: sink K_counter, hob K_counter, dishwasher K_counter, fridge K_tall_col, freezer K_tall_col, oven K_tall_col, oven_compact K_tall_col

## Sanitary

- **warning**: R_toilet: toilet room floor 940 x 1120 mm in front of koof W_wc_koof (940 x 1270 above it) is below 850 x 1200 (Bouwbesluit 2012 / Bbl); accepted for the renovation - verify with the municipality / contractor `R_toilet, W_wc_koof`
- **warning**: I_wc_toilet_new (toilet_bowl_wall_hung): free zone 800 x 600 mm in front is 16% blocked (NEN 1814 / Woonkeur practice) `I_wc_toilet_new`
- **info**: R_toilet: largest free circle D630 mm - wheelchair turning circle D1500 does not fit (Woonkeur, not required) `R_toilet`

## Drains and soil stack

- **info**: I_wc_toilet_new (toilet_bowl_wall_hung): 644 mm to the soil stack (orthogonal run ~818 mm); 110 mm pipe at 1:100-1:50 fall needs 8-16 mm drop `I_wc_toilet_new, W_shaft`
- **info**: I_wc_fontein_walnut (hand_basin): 1189 mm to the soil stack (orthogonal run ~1666 mm); 40 mm pipe at 1:100-1:50 fall needs 17-33 mm drop `I_wc_fontein_walnut, W_shaft`
- **info**: K_counter (kitchen_counter_through_wall, dishwasher): 8044 mm to the soil stack (orthogonal run ~9436 mm); 50 mm pipe at 1:100-1:50 fall needs 94-189 mm drop `K_counter, W_shaft`
- **info**: K_counter (kitchen_counter_through_wall, sink): 8207 mm to the soil stack (orthogonal run ~10136 mm); 40 mm pipe at 1:100-1:50 fall needs 101-203 mm drop `K_counter, W_shaft`
- **info**: drains run in the crawl space under the prefab concrete systeemvloer only via existing provisions/sleeves (to be checked on site); core drilling the prefab slab needs a structural engineer `W_shaft`

## Structure

- **warning**: X_berging_kitchen (partition) removed: load-bearing status unknown - needs structural engineer `X_berging_kitchen`
- **warning**: X_dining_kast (partition) removed: load-bearing status unknown - needs structural engineer `X_dining_kast`
- **warning**: X_right (exterior_extension) removed: load-bearing - needs structural engineer `X_right`
- **warning**: O_berging_kitchen_new (added) in possibly load-bearing (unknown) wall X_berging_kitchen_new: lintel / structural engineer `O_berging_kitchen_new, X_berging_kitchen_new`
- **warning**: O_endwall_corner (added) in load-bearing wall W_left: lintel / structural engineer `O_endwall_corner, W_left`
- **info**: items against load-bearing walls (fixing units to the concrete is fine; no chasing without an engineer): S_shed_cab_n_rear (W_shed_pillar_w); I_wc_cabinet (W_front); I_wc_fontein_walnut (W_front); S_bike_parking_1 (W_left); K_tall_col (X_slant); K_counter (W_left, W_rear_orig); L_sofa (W_left); L_play_cabinet (W_party); L_plump (W_party) `S_shed_cab_n_rear, W_shed_pillar_w, I_wc_cabinet, W_front, I_wc_fontein_walnut, S_bike_parking_1, W_left, K_tall_col, X_slant, K_counter, W_rear_orig, L_sofa, L_play_cabinet, W_party, L_plump`

## Floor build-up / headroom

- **warning**: R_kast: clear height 2130 mm after +0 mm floor (< 2300 in a living space) `R_kast`
- **info**: underfloor heating: system 'milled', +0 mm on the current floor. Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the first riser unchanged.
- **info**: the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be measured on site (floor levels, not only ceilings) before choosing the build-up.
- **info**: Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for renovating an existing building the 'rechtens verkregen niveau' applies (the existing 2.45 / 2.35 m may stay, not get worse without reason).

## Metrics

- Room area: 89.7 m2 (dining 12.8, hall 5.2, kitchen 28.4, living 30.7, stair 2.1, storage 9.1, technical 0.3, wc 1.1)
- Counts: items 75, walls_removed 3, walls_added 5, openings_removed 3, openings_added 3, openings_modified 0, rooms_removed 1, rooms_added 3
- Counter length: 3730 mm
- Work triangle: sink-hob 1575 mm, hob-fridge 4965 mm, fridge-sink 3392 mm, sum 9932 mm

| Route from front door | Narrowest width (mm) |
|---|---:|
| living | 1210 |
| kitchen work zone | 1210 |
| garden door O_dining_doors | 1210 |
| garden door O_kitchen_doors | 1210 |
| stair foot F_stair | 1210 |
| door O_toilet (wc/bathroom) | 1210 |

Soil stack (W_shaft centre) at (2830.5, 1080.0)

| Item | Type | Role | Straight (mm) | Orthogonal (mm) | Pipe | Drop 1:100-1:50 (mm) |
|---|---|---|---:|---:|---:|---:|
| I_wc_toilet_new | toilet_bowl_wall_hung |  | 644 | 818 | 110 | 8-16 |
| I_wc_fontein_walnut | hand_basin |  | 1189 | 1666 | 40 | 17-33 |
| K_counter | kitchen_counter_through_wall | dishwasher | 8044 | 9436 | 50 | 94-189 |
| K_counter | kitchen_counter_through_wall | sink | 8207 | 10136 | 40 | 101-203 |

| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |
|---|---|---|---:|---:|
| R_toilet | wc | 940 x 1120 | 1.05 | 630 |

- Clear height after floor build-up: R_living 2450, R_hall 2471, R_toilet 2471, R_meterkast 2471, R_stair 2450, R_storage 2469, R_kast 2130, R_kitchen 2350, R_kitchen_strip 2450, R_dining 2350
