# check-variant optie_2: OK

**0 errors, 17 warnings, 27 info**

## Geometry validity

- **info**: openings removed with their wall: ['O_kast_door']

## Items in rooms

- **warning**: K_shed_run (kitchen_run_tall) top at 2120 mm is built to the 2130 mm ceiling of R_kast (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `K_shed_run, R_kast`
- **warning**: K_wall_cab_wrap (wall_cabinets) top at 2340 mm is built to the 2352 mm ceiling of R_dining_o2 (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `K_wall_cab_wrap, R_dining_o2`
- **warning**: S_cab_1 (wardrobe) top at 2350 mm is built to the 2352 mm ceiling of R_dining_o2 (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `S_cab_1, R_dining_o2`
- **warning**: S_cab_2 (wardrobe) top at 2350 mm is built to the 2352 mm ceiling of R_dining_o2 (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `S_cab_2, R_dining_o2`
- **warning**: S_cab_3 (wardrobe) top at 2350 mm is built to the 2352 mm ceiling of R_dining_o2 (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `S_cab_3, R_dining_o2`
- **warning**: K_tall (kitchen_run_tall) top at 2440 mm is built to the 2450 mm ceiling of R_kitchen_o2 (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `K_tall, R_kitchen_o2`
- **warning**: K_wall_cab (wall_cabinets) top at 2440 mm is built to the 2450 mm ceiling of R_kitchen_o2 (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `K_wall_cab, R_kitchen_o2`
- **info**: I_wc_cabinet (wc_wall_cabinet) is built around W_wc_koof on purpose (0.141 m2 of wall inside it) `I_wc_cabinet, W_wc_koof`
- **info**: S_cab_1 (wardrobe) is built around X_slant on purpose (0.030 m2 of wall inside it) `S_cab_1, X_slant`
- **info**: K_run_sink (kitchen_run) is built around W_rear_orig on purpose (0.086 m2 of wall inside it) `K_run_sink, W_rear_orig`
- **info**: K_island (kitchen_island) is built around W_rear_orig on purpose (0.159 m2 of wall inside it) `K_island, W_rear_orig`

## Clearance zones

- **warning**: S_bike_parking_1 (bike_parking): front clearance (900 mm) 67% blocked by S_bike_parking_2 `S_bike_parking_1, S_bike_parking_2`
- **warning**: S_bike_parking_2 (bike_parking): front clearance (900 mm) 15% blocked by X_slant `S_bike_parking_2, X_slant`

## Walkway widths

- **info**: front door -> living: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, R_kast, R_living_o2`
- **info**: front door -> kitchen work zone: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, K_run_wrap, K_run_sink, K_island`
- **info**: front door -> garden door O_dining_doors: narrowest free width 1130 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_dining_doors`
- **info**: front door -> garden door O_kitchen_doors: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_kitchen_doors`
- **info**: front door -> stair foot F_stair: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, F_stair`
- **info**: front door -> door O_toilet (wc/bathroom): narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_toilet`

## Kitchen

- **info**: kitchen programme complete: sink K_run_sink, hob K_island, dishwasher K_run_sink, fridge K_tall, freezer K_tall, oven K_island, oven_compact K_island
- **info**: work triangle OK: sink-hob 1820, hob-fridge 2539, fridge-sink 1800, sum 6159 mm `K_run_sink, K_island, K_tall`
- **info**: K_island <-> K_run_wrap: 1220 mm between facing counters (>= 1200 for two people / open dishwasher, minimum 900) `K_island, K_run_wrap`
- **info**: K_island <-> K_run_sink: 1210 mm between facing counters (>= 1200 for two people / open dishwasher, minimum 900) `K_island, K_run_sink`

## Sanitary

- **warning**: R_toilet: toilet room floor 940 x 1120 mm in front of koof W_wc_koof (940 x 1270 above it) is below 850 x 1200 (Bouwbesluit 2012 / Bbl); accepted for the renovation - verify with the municipality / contractor `R_toilet, W_wc_koof`
- **warning**: I_wc_toilet_new (toilet_bowl_wall_hung): free zone 800 x 600 mm in front is 16% blocked (NEN 1814 / Woonkeur practice) `I_wc_toilet_new`
- **info**: R_toilet: largest free circle D630 mm - wheelchair turning circle D1500 does not fit (Woonkeur, not required) `R_toilet`

## Drains and soil stack

- **info**: I_wc_toilet_new (toilet_bowl_wall_hung): 644 mm to the soil stack (orthogonal run ~818 mm); 110 mm pipe at 1:100-1:50 fall needs 8-16 mm drop `I_wc_toilet_new, W_shaft`
- **info**: I_wc_fontein_walnut (hand_basin): 1189 mm to the soil stack (orthogonal run ~1666 mm); 40 mm pipe at 1:100-1:50 fall needs 17-33 mm drop `I_wc_fontein_walnut, W_shaft`
- **info**: K_run_sink (kitchen_run, sink): 6520 mm to the soil stack (orthogonal run ~8240 mm); 40 mm pipe at 1:100-1:50 fall needs 82-165 mm drop `K_run_sink, W_shaft`
- **info**: K_run_sink (kitchen_run, dishwasher): 7093 mm to the soil stack (orthogonal run ~8840 mm); 50 mm pipe at 1:100-1:50 fall needs 88-177 mm drop `K_run_sink, W_shaft`
- **info**: drains run in the crawl space under the prefab concrete systeemvloer only via existing provisions/sleeves (to be checked on site); core drilling the prefab slab needs a structural engineer `W_shaft`

## Structure

- **warning**: X_berging_kitchen (partition) removed: load-bearing status unknown - needs structural engineer `X_berging_kitchen`
- **warning**: X_dining_kast (partition) removed: load-bearing status unknown - needs structural engineer `X_dining_kast`
- **warning**: X_right (exterior_extension) removed: load-bearing - needs structural engineer `X_right`
- **warning**: O_shed_west_window (added) in possibly load-bearing (unknown) wall X_kast: lintel / structural engineer `O_shed_west_window, X_kast`
- **warning**: O_end_wall_storage (added) in load-bearing wall W_left: lintel / structural engineer `O_end_wall_storage, W_left`
- **info**: K_run_wrap (kitchen_run) is a wet item against W_party: no pipe chases in the party wall (sound insulation/fire) - use a pre-wall (voorzetwand) `K_run_wrap, W_party`
- **info**: K_run_sink (kitchen_run) is a wet item against W_party: no pipe chases in the party wall (sound insulation/fire) - use a pre-wall (voorzetwand) `K_run_sink, W_party`
- **info**: items against load-bearing walls (fixing units to the concrete is fine; no chasing without an engineer): K_run_wrap (W_party, W_rear_orig, W_shed_pillar_s); K_shed_run (W_shed_pillar_s); K_wall_cab_wrap (W_party, W_rear_orig, W_shed_pillar_s); I_wc_cabinet (W_front); I_wc_fontein_walnut (W_front); S_cab_1 (X_slant); S_cab_3 (W_left); S_bike_parking_1 (W_left); K_tall (W_party); K_run_sink (W_party, W_rear_orig, W_shed_pillar_s); K_wall_cab (W_party, W_rear_orig); K_island (W_rear_orig); L_sofa_u (W_left) `K_run_wrap, W_party, W_rear_orig, W_shed_pillar_s, K_shed_run, K_wall_cab_wrap, I_wc_cabinet, W_front, I_wc_fontein_walnut, S_cab_1, X_slant, S_cab_3, W_left, S_bike_parking_1, K_tall, K_run_sink, K_wall_cab, K_island, L_sofa_u`

## Floor build-up / headroom

- **warning**: R_kast: clear height 2130 mm after +0 mm floor (< 2300 in a living space) `R_kast`
- **info**: underfloor heating: system 'milled', +0 mm on the current floor. Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the first riser unchanged.
- **info**: the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be measured on site (floor levels, not only ceilings) before choosing the build-up.
- **info**: Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for renovating an existing building the 'rechtens verkregen niveau' applies (the existing 2.45 / 2.35 m may stay, not get worse without reason).

## Metrics

- Room area: 89.7 m2 (dining 32.7, hall 5.2, kitchen 16.9, living 20.2, stair 2.1, storage 11.2, technical 0.3, wc 1.1)
- Counts: items 69, walls_removed 3, walls_added 5, openings_removed 3, openings_added 4, openings_modified 0, rooms_removed 2, rooms_added 3
- Counter length: 6242 mm
- Work triangle: sink-hob 1820 mm, hob-fridge 2539 mm, fridge-sink 1800 mm, sum 6159 mm

| Route from front door | Narrowest width (mm) |
|---|---:|
| living | 1210 |
| kitchen work zone | 1210 |
| garden door O_dining_doors | 1130 |
| garden door O_kitchen_doors | 1210 |
| stair foot F_stair | 1210 |
| door O_toilet (wc/bathroom) | 1210 |

Soil stack (W_shaft centre) at (2830.5, 1080.0)

| Item | Type | Role | Straight (mm) | Orthogonal (mm) | Pipe | Drop 1:100-1:50 (mm) |
|---|---|---|---:|---:|---:|---:|
| I_wc_toilet_new | toilet_bowl_wall_hung |  | 644 | 818 | 110 | 8-16 |
| I_wc_fontein_walnut | hand_basin |  | 1189 | 1666 | 40 | 17-33 |
| K_run_sink | kitchen_run | sink | 6520 | 8240 | 40 | 82-165 |
| K_run_sink | kitchen_run | dishwasher | 7093 | 8840 | 50 | 88-177 |

| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |
|---|---|---|---:|---:|
| R_toilet | wc | 940 x 1120 | 1.05 | 630 |

- Clear height after floor build-up: R_hall 2471, R_toilet 2471, R_meterkast 2471, R_stair 2450, R_storage 2469, R_kast 2130, R_living_o2 2450, R_kitchen_o2 2450, R_dining_o2 2352
