# Lighting plan: optie_3

Lighting & electrical plan, option III: first draft (draft)

Checks: 0 errors · 2 warnings · 2 info

## Notes

- First draft (2026-12-08) for discussion, not agreed. Every position is a design proposal; heights are Dutch practice (switch 1050, socket 300, worktop 1100).
- House (x 0-5200, y 0-8400): the ceiling is the concrete 1st-floor slab with cast-in cables at unknown positions (1985 HL p.6/p.40), so surface-mounted fittings and tracks fed from a ceiling point only. No recessed spots unless a lowered ceiling / koof is accepted.
- Extension: plasterboard on timber joists (1995 drawing), so recessed downlights are possible. The lichtstraat (x 155-4960, y 8650-9490) has no ceiling to fix to: kitchen task light comes from an LED profile on the 1985 rear wall above the lintels, shining down onto the worktop.
- Extractor: a ceiling hood is impossible under the lichtstraat. Assumed: a venting hob (hob with built-in extraction) on the perilex circuit.
- Stair light: two-way with a switch at the top of the stair on the 1st floor (outside this plan).
- Wall chasing: in 1985 walls keep 25 cm clear on either side of existing vertical conduits above old sockets/switches (HL p.6). Confirm routes with the installer. Party wall: no chasing without checking the neighbour side.
- Kitchen fittings (owner 2026-12-11): one coloured rail family (model/products/track_lights_colour_rails.json) in three mountings: pink surface rail on the strip's slab, orange suspended rail at the lightwell edge, black flush rail in the extension ceiling.
- Socket review 2026-12-12 (owner OK): boxes moved out of doorways, glazing and tall cabinets; added a meter-cupboard double (modem / router), an under-stair double (vacuum) and a dedicated Quooker circuit (a COMBI reservoir draws 2200 W, too much to share with the worktop sockets).
- Still to place, not in the circuits list: a socket for the underfloor-heating manifold (location unknown) and the heat pump's own supply to the roof above the storage (1- or 3-phase: decide before ordering the fuse box). Circuits and RCDs (usually max. 4 circuits per 30 mA RCD): installer to confirm.

## Light per room

| room | zone | m² | lm | lm/m² | target | ~lux |
|---|---|--:|--:|--:|--:|--:|
| R_living Living room | living | 26.8 | 4750 | 177 | 150 | 71 |
| R_hall Hall (1985: cross partition at y 3265) | hall | 5.2 | 1200 | 230 | 100 | 92 |
| R_toilet WC | wc | 1.1 | 600 | 570 | 150 | 228 |
| R_meterkast Meter cupboard | technical | 0.3 | 300 | 1024 | 50 | 410 |
| R_stair Stair + under-stair cupboard | stair | 2.1 | 400 | 192 | 100 | 77 |
| R_storage Storage / mudroom (door to the living room) | hall | 11.2 | 1500 | 134 | 100 | 53 |
| R_kast Old shed (insulated, cabinet alcove) | kitchen | 3.0 | 400 | 134 | 150 | 54 |
| R_kitchen Kitchen (extension strip, counter on the 1985 rear-wall line) | kitchen | 9.9 | 6890 | 698 | 300 | 279 |
| R_dining Dining (kitchen bay of the extension) | dining | 23.1 | 4700 | 203 | 200 | 81 |
| R_kitchen_strip Kitchen strip (open to the living room) | kitchen | 7.3 | 2250 | 307 | 200 | 123 |

## Switching groups

| group | name | fixtures | lm | dim | switched from |
|---|---|--:|--:|---|---|
| G_liv_main | Living: track over sofa + play zone | 1 | 2700 | yes | SW_living |
| G_liv_mood | Living: wall lights, picture light, sofa floor lamp | 4 | 1650 | yes | SW_living |
| G_desk | Desk lamp | 1 | 400 |  | on the fitting |
| G_strip | Kitchen strip: pink surface rail with spots | 1 | 2250 | yes | SW_kitchen_house |
| G_kit_task | Kitchen: worktop LED profile | 1 | 2840 | yes | SW_kitchen_house |
| G_kit_general | Kitchen: black flush rail with spots | 1 | 2250 | yes | SW_kitchen_house, SW_kitchen_garden |
| G_kit_pendant | Kitchen: orange suspended rail over the counter edge | 1 | 1800 | yes | SW_kitchen_house |
| G_din_table | Dining: pendant over the table | 1 | 1200 | yes | SW_dining_garden, SW_dining_strip |
| G_din_general | Dining: downlights | 7 | 3500 | yes | SW_dining_garden, SW_dining_strip |
| G_mud | Mudroom / side entrance | 3 | 1500 |  | SW_mud_front, SW_mud_back |
| G_hall | Hall | 1 | 1200 |  | SW_front, SW_hall_glass |
| G_stair | Stair (two-way, top switch on the 1st floor) | 1 | 400 |  | SW_stair |
| G_wc | WC | 1 | 600 |  | SW_wc |
| G_mk | Meter cupboard | 1 | 300 |  | on the fitting |
| G_nook | Sitting nook: wall light + floor lamp | 1 | 400 |  | on the fitting |
| G_out_front | Outdoor: front door | 1 | 400 |  | SW_front |
| G_out_side | Outdoor: side entrance | 1 | 400 |  | SW_mud_front |
| G_out_garden | Outdoor: garden doors | 2 | 800 |  | SW_kitchen_garden, SW_dining_garden |

## Circuits (groepen)

| circuit | name | kind | points |
|---|---|---|--:|
| C1 | Lighting: living + kitchen strip | lighting | 5 |
| C2 | Lighting: hall, WC, stair, meter cupboard, front outdoor | lighting | 5 |
| C3 | Lighting: kitchen, mudroom, sitting nook, side-entrance outdoor | lighting | 8 |
| C4 | Lighting: dining + garden outdoor | lighting | 10 |
| C5 | Sockets: living | sockets | 8 |
| C6 | Sockets: kitchen worktop | sockets | 3 |
| C7 | Sockets: kitchen strip, dining, fridge, freezer | sockets | 7 |
| C8 | Sockets: hall, mudroom, garden, meter + under-stair cupboard | sockets | 6 |
| C9 | Hob (perilex, venting hob) | dedicated, 2-phase | 1 |
| C10 | Oven | dedicated | 1 |
| C11 | Combi microwave | dedicated | 1 |
| C12 | Dishwasher | dedicated | 1 |
| C13 | Quooker | dedicated | 1 |

## Findings

1. **info** [lighting_ceiling] 5 fittings on the concrete slab (LF_liv_track, LF_strip_track, LF_hall, LF_wc, LF_mk): feed each from an existing ceiling point or a surface cable duct, no new chases in the slab.
2. **info** [lighting_task_light] K_counter: 5090 lm of task light within 400 mm of the worktop (1080 needed for 3.6 m)
3. **warning** [lighting_switches] SW_hall_glass: not on a wall (> 200 mm from any wall face)
4. **warning** [lighting_switches] SW_dining_strip: not on a wall (> 200 mm from any wall face)
