# Lighting plan: optie_5

Lighting & electrical plan, option V: first draft (draft)

Checks: 0 errors · 1 warnings · 3 info

## Notes

- First draft (2026-12-11) for discussion, not agreed. Every position is a design proposal; heights are Dutch practice (switch 1050, socket 300, worktop 1100).
- House (x 0-5200, y 0-8400): the ceiling is the concrete 1st-floor slab with cast-in cables at unknown positions (1985 HL p.6/p.40), so surface-mounted fittings and tracks fed from a ceiling point only. No recessed spots unless a lowered ceiling / koof is accepted.
- Extension: plasterboard on timber joists (1995 drawing), so recessed downlights and flush rails are possible. The lichtstraat (x 155-4960, y 8650-9490) has no ceiling to fix to: nothing hangs under it; the 2.40 m table runs under it, so it gets two pendants, one on the slab at the house end and one just garden side of the lightwell edge.
- Kitchen fittings (owner 2026-12-11): one coloured rail family (model/products/track_lights_colour_rails.json). In option V the whole kitchen is in the extension bay (plasterboard), so only two mountings apply: a black flush rail along the front of the run on the slanted wall, and an orange suspended rail over the island (where a pendant would go). No pink surface rail: no kitchen ceiling on the concrete slab here. The lichtstraat is not over the kitchen.
- Extractor: no hood assumed over the slanted-wall run (wall cabinets beside the hob); assumed a venting hob on the perilex circuit, as in option III. Confirm with the kitchen supplier.
- Island: no wall, so the dishwasher, Quooker and pop-up sockets are fed through the floor (milled underfloor heating: route the conduits before the UFH loops are milled).
- Stair light: two-way with a switch at the top of the stair on the 1st floor (outside this plan).
- Wall chasing: in 1985 walls keep 25 cm clear on either side of existing vertical conduits above old sockets/switches (HL p.6). Confirm routes with the installer. Party wall: no chasing without checking the neighbour side. The glass wall (y 6050-6150) takes no switches: they sit on the party wall and the end wall beside it.
- Kept warning (2026-12-11): R_kast (sitting nook, zone 'living') asks for 5 socket boxes like a living room; a 3 m2 nook with two chairs and a floor lamp gets 3 (SK_nook_1, SK_nook_2 and SK_din_2 on the shed pillar, counted to the nook).
- Socket review 2026-12-12 (owner OK): boxes moved out of doorways, glazing and tall cabinets; added a meter-cupboard double (modem / router), an under-stair double (vacuum) and a dedicated Quooker circuit (a COMBI reservoir draws 2200 W, too much to share with the worktop sockets).
- Still to place, not in the circuits list: a socket for the underfloor-heating manifold (location unknown) and the heat pump's own supply to the roof above the storage (1- or 3-phase: decide before ordering the fuse box). Circuits and RCDs (usually max. 4 circuits per 30 mA RCD): installer to confirm.
- Switch review 2026-12-12 (owner OK): moved off doorways, glazing and removed walls: SW_kitchen_garden.

## Light per room

| room | zone | m² | lm | lm/m² | target | ~lux |
|---|---|--:|--:|--:|--:|--:|
| R_living Living room | living | 21.8 | 4350 | 199 | 150 | 80 |
| R_hall Hall (1985: cross partition at y 3265) | hall | 5.2 | 1200 | 230 | 100 | 92 |
| R_toilet WC | wc | 1.1 | 600 | 570 | 150 | 228 |
| R_meterkast Meter cupboard | technical | 0.3 | 300 | 1024 | 50 | 410 |
| R_stair Stair + under-stair cupboard | stair | 2.1 | 400 | 192 | 100 | 77 |
| R_storage Storage / mudroom (door to the dining strip) | hall | 11.2 | 1500 | 134 | 100 | 53 |
| R_kast Sitting nook (insulated old shed) | living | 3.0 | 1000 | 335 | 150 | 134 |
| R_dining_o5 Dining (strip behind the glass wall + extension strip behind the 1985 rear wall) | dining | 12.7 | 3000 | 236 | 200 | 94 |
| R_dining_strip_o5 Dining strip in the house (behind the glass wall) | dining | 11.8 | 2800 | 238 | 200 | 95 |
| R_kitchen_o5 Kitchen (extension bay along the slanted wall) | kitchen | 20.0 | 7322 | 366 | 300 | 146 |

## Switching groups

| group | name | fixtures | lm | dim | switched from |
|---|---|--:|--:|---|---|
| G_liv_main | Living: track over the U-couch and rug | 1 | 2700 | yes | SW_living, SW_living_glass |
| G_liv_mood | Living: wall lights, picture light, sofa floor lamp | 4 | 1650 | yes | SW_living, SW_living_glass |
| G_kit_flush | Kitchen: black flush rail along the run | 1 | 3150 | yes | SW_kitchen, SW_kitchen_garden |
| G_kit_island | Kitchen: orange suspended rail over the island | 1 | 2250 | yes | SW_kitchen |
| G_kit_task | Kitchen: LED profiles under the wall cabinets | 2 | 1922 | yes | SW_kitchen |
| G_din_table | Dining table: two pendants | 2 | 2000 | yes | SW_strip_party, SW_strip_storage, SW_dining_garden |
| G_strip_general | Dining strip: surface track | 1 | 1800 | yes | SW_strip_party, SW_strip_storage |
| G_din_general | Dining (extension): downlights | 4 | 2000 | yes | SW_kitchen, SW_dining_garden |
| G_mud | Mudroom / side entrance | 3 | 1500 |  | SW_mud_back, SW_mud_front |
| G_hall | Hall | 1 | 1200 |  | SW_front, SW_hall |
| G_stair | Stair (two-way, top switch on the 1st floor) | 1 | 400 |  | SW_stair |
| G_wc | WC | 1 | 600 |  | SW_wc |
| G_mk | Meter cupboard | 1 | 300 |  | on the fitting |
| G_nook | Sitting nook: wall light + floor lamp | 2 | 1000 |  | on the fitting |
| G_out_front | Outdoor: front door | 1 | 400 |  | SW_front |
| G_out_side | Outdoor: side entrance | 1 | 400 |  | SW_mud_front |
| G_out_garden | Outdoor: garden doors | 2 | 800 |  | SW_kitchen_garden, SW_dining_garden |

## Circuits (groepen)

| circuit | name | kind | points |
|---|---|---|--:|
| C1 | Lighting: living | lighting | 4 |
| C2 | Lighting: hall, WC, stair, meter cupboard, front outdoor | lighting | 5 |
| C3 | Lighting: kitchen, mudroom, sitting nook, side-entrance outdoor | lighting | 9 |
| C4 | Lighting: dining, dining strip, garden outdoor | lighting | 9 |
| C5 | Sockets: living | sockets | 5 |
| C6 | Sockets: kitchen worktop | sockets | 6 |
| C7 | Sockets: fridge, freezer, dining, dining strip | sockets | 7 |
| C8 | Sockets: hall, mudroom, nook, garden, meter + under-stair cupboard | sockets | 8 |
| C9 | Hob (perilex, venting hob) | dedicated, 2-phase | 1 |
| C10 | Oven | dedicated | 1 |
| C11 | Combi microwave | dedicated | 1 |
| C12 | Dishwasher | dedicated | 1 |
| C13 | Quooker | dedicated | 1 |

## Findings

1. **info** [lighting_ceiling] 6 fittings on the concrete slab (LF_liv_track, LF_din_pendant_house, LF_strip_track, LF_hall, LF_wc, LF_mk): feed each from an existing ceiling point or a surface cable duct, no new chases in the slab.
2. **info** [lighting_task_light] K_run_o5: 5072 lm of task light within 400 mm of the worktop (1698 needed for 5.7 m)
3. **info** [lighting_task_light] K_island_o5: 2250 lm of task light within 400 mm of the worktop (960 needed for 3.2 m)
4. **warning** [lighting_sockets] R_kast: 3 socket boxes (aim >= 5)
