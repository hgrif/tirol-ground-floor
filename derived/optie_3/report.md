# check-variant optie_3: OK

**0 errors, 13 warnings, 21 info**

## Geometry validity

- **info**: openings removed with their wall: ['O_living_hall', 'O_stair_kast', 'O_berging_kitchen', 'O_kast_door']

## Items in rooms

- **warning**: S_shed_cab_rear (kitchen_run_tall) top at 2120 mm is built to the 2130 mm ceiling of R_kast (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `S_shed_cab_rear, R_kast`
- **warning**: C_strip_w (wardrobe) top at 2350 mm is built to the 2350 mm ceiling of R_dining (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `C_strip_w, R_dining`
- **warning**: C_strip_e (kitchen_run_tall) top at 2350 mm is built to the 2350 mm ceiling of R_dining (< 50 mm margin; custom/scribed ceiling filler needed, verify site ceiling height) `C_strip_e, R_dining`
- **info**: K_counter (kitchen_counter_through_wall) is built around W_rear_orig on purpose (0.262 m2 of wall inside it) `K_counter, W_rear_orig`
- **info**: K_slats (slat_screen) is built around W_rear_orig on purpose (0.000 m2 of wall inside it) `K_slats, W_rear_orig`

## Clearance zones

- **warning**: S_shed_cab_rear (kitchen_run_tall): front clearance (900 mm) 20% blocked by P_chair `S_shed_cab_rear, P_chair`
- **warning**: K_counter (kitchen_counter_through_wall): front clearance (1200 mm) 5% blocked by P_chair `K_counter, P_chair`

## Walkway widths

- **info**: front door -> living: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, R_living`
- **info**: front door -> kitchen work zone: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, K_counter`
- **info**: front door -> garden door O_dining_doors: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_dining_doors`
- **info**: front door -> garden door O_kitchen_doors: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_kitchen_doors`
- **info**: front door -> stair foot F_stair: narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, F_stair`
- **info**: front door -> door O_toilet (wc/bathroom): narrowest free width 1210 mm (guidance >= 900, minimum 800; doorways excluded) `O_front_door, O_toilet`

## Kitchen

- **warning**: work triangle outside guidance (legs 1200-2700, sum 4000-7900): sink-hob 1485, hob-fridge 3092, fridge-sink 2530, sum 7107 mm `K_counter, S_shed_cab_rear`
- **info**: kitchen programme complete: sink K_counter, hob K_counter, dishwasher K_counter, fridge S_shed_cab_rear, freezer C_strip_e, oven C_strip_e, oven_compact C_strip_e

## Sanitary

- **warning**: R_toilet: toilet room floor 940 x 1120 mm in front of koof W_wc_koof (940 x 1270 above it) is below 850 x 1200 (Bouwbesluit 2012 / Bbl); accepted for the renovation - verify with the municipality / contractor `R_toilet, W_wc_koof`
- **warning**: I_wc_toilet_new (toilet_bowl_wall_hung): free zone 800 x 600 mm in front is 15% blocked (NEN 1814 / Woonkeur practice) `I_wc_toilet_new`
- **info**: R_toilet: largest free circle D630 mm - wheelchair turning circle D1500 does not fit (Woonkeur, not required) `R_toilet`

## Drains and soil stack

- **info**: I_wc_fontein (hand_basin): 1192 mm to the soil stack (orthogonal run ~1668 mm); 40 mm pipe at 1:100-1:50 fall needs 17-33 mm drop `I_wc_fontein, W_shaft`
- **info**: I_wc_toilet_new (toilet_bowl_wall_hung): 642 mm to the soil stack (orthogonal run ~812 mm); 110 mm pipe at 1:100-1:50 fall needs 8-16 mm drop `I_wc_toilet_new, W_shaft`
- **info**: K_counter (kitchen_counter_through_wall, sink): 7705 mm to the soil stack (orthogonal run ~9108 mm); 40 mm pipe at 1:100-1:50 fall needs 91-182 mm drop `K_counter, W_shaft`
- **info**: K_counter (kitchen_counter_through_wall, dishwasher): 7606 mm to the soil stack (orthogonal run ~8508 mm); 50 mm pipe at 1:100-1:50 fall needs 85-170 mm drop `K_counter, W_shaft`
- **info**: drains run in the crawl space under the prefab concrete systeemvloer only via existing provisions/sleeves (to be checked on site); core drilling the prefab slab needs a structural engineer `W_shaft`

## Structure

- **warning**: X_berging_kitchen (partition) removed: load-bearing status unknown - needs structural engineer `X_berging_kitchen`
- **warning**: X_dining_kast (partition) removed: load-bearing status unknown - needs structural engineer `X_dining_kast`
- **warning**: X_right (exterior_extension) removed: load-bearing - needs structural engineer `X_right`
- **warning**: O_strip_passage (added) in possibly load-bearing (unknown) wall X_berging_kitchen_o3: lintel / structural engineer `O_strip_passage, X_berging_kitchen_o3`
- **info**: K_counter (kitchen_counter_through_wall) is a wet item against W_party: no pipe chases in the party wall (sound insulation/fire) - use a pre-wall (voorzetwand) `K_counter, W_party`
- **info**: items against load-bearing walls (fixing units to the concrete is fine; no chasing without an engineer): I_wc_fontein (W_front); C_strip_w (X_slant); C_strip_e (W_left); K_counter (W_party, W_rear_orig, W_shed_pillar_s); K_slats (W_rear_orig); L_lounge (X_rear_kitchen); S_desk (W_party); L_bench (W_front, W_left); L_sofa (W_left) `I_wc_fontein, W_front, C_strip_w, X_slant, C_strip_e, W_left, K_counter, W_party, W_rear_orig, W_shed_pillar_s, K_slats, L_lounge, X_rear_kitchen, S_desk, L_bench, L_sofa`

## Floor build-up / headroom

- **warning**: R_kast: clear height 2130 mm after +0 mm floor (< 2300 in a living space) `R_kast`
- **info**: underfloor heating: system 'milled', +0 mm on the current floor. Milled-in UFH (pipes milled into the existing screed) keeps all floor levels, thresholds and the first riser unchanged.
- **info**: the level difference between house (ceiling 2.45 m) and extension (2.35 m) must be measured on site (floor levels, not only ceilings) before choosing the build-up.
- **info**: Bouwbesluit/Bbl clear height for new habitable space is 2600 mm, but for renovating an existing building the 'rechtens verkregen niveau' applies (the existing 2.45 / 2.35 m may stay, not get worse without reason).

## Metrics

- Room area: 90.0 m2 (dining 23.1, hall 17.2, kitchen 20.1, living 26.1, stair 2.1, technical 0.3, wc 1.1)
- Counts: items 27, walls_removed 5, walls_added 9, openings_removed 4, openings_added 4, openings_modified 0, rooms_removed 1, rooms_added 3
- Counter length: 3600 mm
- Work triangle: sink-hob 1485 mm, hob-fridge 3092 mm, fridge-sink 2530 mm, sum 7107 mm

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
| K_counter | kitchen_counter_through_wall | sink | 7705 | 9108 | 40 | 91-182 |
| K_counter | kitchen_counter_through_wall | dishwasher | 7606 | 8508 | 50 | 85-170 |

| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |
|---|---|---|---:|---:|
| R_toilet | wc | 940 x 1120 | 1.05 | 630 |

- Clear height after floor build-up: R_living 2450, R_hall 2450, R_toilet 2450, R_meterkast 2450, R_stair 2450, R_storage 2350, R_kast 2130, R_kitchen 2350, R_dining 2350, R_kitchen_strip 2450
