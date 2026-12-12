# Lighting plan: optie_4

Lighting & electrical plan, option IV: first draft (draft)

Checks: 0 errors · 1 warnings · 5 info

## Notes

- First draft (2026-12-11) for discussion, not agreed. Every position is a design proposal; heights are Dutch practice (switch 1050, socket 300, worktop 1100).
- House (x 0-5200, y 0-8400): the ceiling is the concrete 1st-floor slab with cast-in cables at unknown positions (1985 HL p.6/p.40), so surface-mounted fittings and tracks fed from a ceiling point only (front room, living behind the stair, hall, WC, stair). No recessed spots unless a lowered ceiling / koof is accepted.
- Extension (side kitchen/dining x < 0, storage, extension strip y 8677-10847): plasterboard on timber joists (1995 drawing), so recessed downlights and the flush rail are possible. The lichtstraat (x 155-4960, y 8650-9490) has no ceiling to fix to: nothing hangs there; the extension-strip downlights sit garden side of it (y 10200).
- Kitchen fittings (owner 2026-12-11): one coloured rail family (model/products/track_lights_colour_rails.json). In optie_4 the whole kitchen is in the side extension (plasterboard), so only two mountings apply: a black flush rail parallel to the kitchen run over the work aisle, and an orange suspended rail over the island (replaces the island pendant V_pendant_island). No pink surface rail: no kitchen ceiling on the concrete slab in this variant.
- Worktop task light: LED profile under the wall cabinets K_wall_cab (underside 1450) along the full 3.4 m run; the island gets its task light from the orange rail.
- Extractor: no hood position drawn yet (wall cabinets over the run); assumed a venting hob on the perilex circuit, as in optie_3, until the owner picks a hood.
- Stair light: two-way with a switch at the top of the stair on the 1st floor (outside this plan).
- Old shed cabinets (R_kast): one ceiling light with a door/sensor switch on the fitting; ceiling construction of the shed unknown (finding kept as info).
- Wall chasing: in 1985 walls keep 25 cm clear on either side of existing vertical conduits above old sockets/switches (HL p.6). Confirm routes with the installer. Party wall: no chasing without checking the neighbour side. W_left (1985 end wall) is load-bearing: the switches/sockets beside O_endwall_wide need the engineer's OK on chases near the new lintel.
- Socket review 2026-12-12 (owner OK): boxes moved out of doorways, glazing and tall cabinets; added a meter-cupboard double (modem / router), an under-stair double (vacuum) and a dedicated Quooker circuit (a COMBI reservoir draws 2200 W, too much to share with the worktop sockets).
- Still to place, not in the circuits list: a socket for the underfloor-heating manifold (location unknown) and the heat pump's own supply to the roof above the storage (1- or 3-phase: decide before ordering the fuse box). Circuits and RCDs (usually max. 4 circuits per 30 mA RCD): installer to confirm.
- Kept warning (2026-12-12): R_living_ext has 4 socket boxes (aim >= 5); enough, because this 10 m2 strip is open to the living room behind the stair, which has its own.
- Switch review 2026-12-12 (owner OK): moved off doorways, glazing and removed walls: SW_living_stair, SW_kitchen_garden.

## Light per room

| room | zone | m² | lm | lm/m² | target | ~lux |
|---|---|--:|--:|--:|--:|--:|
| R_living Front room: study / flex (TV) room (use open) | study | 17.8 | 5150 | 289 | 300 | 116 |
| R_hall Hall | hall | 4.5 | 1200 | 268 | 100 | 107 |
| R_toilet WC | wc | 1.1 | 600 | 570 | 150 | 228 |
| R_meterkast Meter cupboard | technical | 0.3 | 300 | 1024 | 50 | 410 |
| R_stair Stair + under-stair cupboard | stair | 2.1 | 400 | 192 | 100 | 77 |
| R_storage Storage (shrunk to the garden end of the stair) | storage | 4.7 | 500 | 107 | 75 | 43 |
| R_kast Old shed: L of tall cabinets (open to the living strip, X_right and X_dining_kast removed) | storage | 3.1 | 600 | 197 | 75 | 79 |
| R_kitchen Kitchen + dining (extension, from the shrunk storage to the garden) | kitchen_dining | 29.7 | 9926 | 334 | 250 | 134 |
| R_living_ext Extension strip behind the old rear facade (open, towards the garden) | living | 9.8 | 1500 | 153 | 150 | 61 |
| R_living_back Living (rear half of the original house) | living | 16.9 | 2650 | 157 | 150 | 63 |

## Switching groups

| group | name | fixtures | lm | dim | switched from |
|---|---|--:|--:|---|---|
| G_front_main | Front room: surface track + ceiling light | 2 | 3900 | yes | SW_front_room, SW_living_stair |
| G_front_mood | Front room: picture light, wall light, floor lamp | 3 | 1250 | yes | SW_front_room |
| G_back_main | Living behind the stair: surface track over the sofa | 1 | 2250 | yes | SW_living_stair, SW_living_back |
| G_back_mood | Living behind the stair: wall light | 1 | 400 | yes | SW_living_back |
| G_ext | Extension strip: downlights | 3 | 1500 | yes | SW_ext_living, SW_ext_garden |
| G_kit_general | Kitchen: black flush rail with spots | 1 | 2700 | yes | SW_kitchen_living, SW_kitchen_store |
| G_kit_task | Kitchen: LED profile under the wall cabinets | 1 | 2676 | yes | SW_kitchen_living, SW_kitchen_store |
| G_kit_island | Kitchen: orange suspended rail over the island | 1 | 1350 | yes | SW_kitchen_living |
| G_din_table | Dining: pendant over the table | 1 | 1200 | yes | SW_kitchen_living, SW_kitchen_garden |
| G_din_general | Dining: downlights | 4 | 2000 | yes | SW_kitchen_living, SW_kitchen_garden |
| G_store | Storage / side entrance | 1 | 500 |  | SW_store_side, SW_store_kitchen |
| G_hall | Hall | 1 | 1200 |  | SW_front, SW_hall_living |
| G_stair | Stair (two-way, top switch on the 1st floor) | 1 | 400 |  | SW_stair |
| G_wc | WC | 1 | 600 |  | SW_wc |
| G_mk | Meter cupboard | 1 | 300 |  | on the fitting |
| G_kast | Shed cabinets (door / sensor switch on the fitting) | 1 | 600 |  | on the fitting |
| G_out_front | Outdoor: front door | 1 | 400 |  | SW_front |
| G_out_side | Outdoor: side entrance | 1 | 400 |  | SW_store_side |
| G_out_garden | Outdoor: garden doors | 2 | 800 |  | SW_ext_garden, SW_kitchen_garden |

## Circuits (groepen)

| circuit | name | kind | points |
|---|---|---|--:|
| C1 | Lighting: front room + living behind the stair | lighting | 6 |
| C2 | Lighting: hall, WC, stair, meter cupboard, storage, front + side outdoor | lighting | 7 |
| C3 | Lighting: kitchen rails + worktop profile, shed cabinets | lighting | 4 |
| C4 | Lighting: dining, extension strip, garden outdoor | lighting | 10 |
| C5 | Sockets: front room + living behind the stair | sockets | 10 |
| C6 | Sockets: kitchen worktop, island | sockets | 4 |
| C7 | Sockets: fridge, freezer, dining, kitchen | sockets | 6 |
| C8 | Sockets: extension strip, hall, storage, garden, shed cabinets, meter + under-stair cupboard | sockets | 10 |
| C9 | Hob (perilex, venting hob) | dedicated, 2-phase | 1 |
| C10 | Oven | dedicated | 1 |
| C11 | Combi microwave | dedicated | 1 |
| C12 | Dishwasher | dedicated | 1 |
| C13 | Quooker | dedicated | 1 |

## Findings

1. **info** [lighting_ceiling] LF_kast: ceiling construction of the old shed unknown (measure / open up).
2. **info** [lighting_ceiling] 6 fittings on the concrete slab (LF_front_track, LF_front_ceiling, LF_back_track, LF_hall, LF_wc, LF_mk): feed each from an existing ceiling point or a surface cable duct, no new chases in the slab.
3. **info** [lighting_pendants] LF_din_pendant: planned underside 1450, but item V_pendant_dining is modelled at 1820 (library default): the renders show it at that height.
4. **info** [lighting_task_light] K_run: 2676 lm of task light within 400 mm of the worktop (1020 needed for 3.4 m)
5. **info** [lighting_task_light] K_island: 1350 lm of task light within 400 mm of the worktop (456 needed for 1.5 m)
6. **warning** [lighting_sockets] R_living_ext: 4 socket boxes (aim >= 5)
