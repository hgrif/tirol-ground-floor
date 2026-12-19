# Lighting plan: optie_1

Lighting & electrical plan, option I: first draft (draft)

Checks: 0 errors · 2 warnings · 2 info

## Notes

- First draft (2026-12-11) for discussion, not agreed. Every position is a design proposal; heights are Dutch practice (switch 1050, socket 300, worktop 1100). Started from the optie_3 plan, re-placed for optie_1's own rooms, counter and tall units.
- House (x 0-5200, y 0-8400): the ceiling is the concrete 1st-floor slab with cast-in cables at unknown positions (1985 HL p.6/p.40), so surface-mounted fittings and tracks fed from a ceiling point only. No recessed spots unless a lowered ceiling / koof is accepted.
- Extension: plasterboard on timber joists (1995 drawing), so recessed downlights and flush rails are possible. The lichtstraat (x 155-4960, y 8650-9490) has no ceiling to fix to, and in optie_1 the whole garden half of the counter (hob, sink, dishwasher) sits under it: worktop task light comes from the orange suspended rail just garden side of the lightwell (y 9650, within 400 mm of the counter front) and the pink surface rail on the house side.
- Kitchen fittings (owner 2026-12-11): one coloured rail family (model/products/track_lights_colour_rails.json) in three mountings: pink surface rail on the strip's slab (house side of the counter), orange suspended rail just outside the lichtstraat over the cook's side of the counter, black flush rails in the extension ceiling (garden zone, and along the tall units on X_slant). Everything else uses ordinary fittings.
- Extractor: a ceiling hood is impossible under the lichtstraat. Assumed: a venting hob (hob with built-in extraction) on the perilex circuit.
- Stair light: two-way with a switch at the top of the stair on the 1st floor (outside this plan).
- Wall chasing: in 1985 walls keep 25 cm clear on either side of existing vertical conduits above old sockets/switches (HL p.6). Confirm routes with the installer. Party wall: no chasing without checking the neighbour side. Sockets and switches on W_left / X_slant are on load-bearing walls: surface boxes or engineer's OK.
- Kept warning (2026-12-11): R_kast counts as a living zone (aim >= 5 socket boxes), but it is a 3 m2 storage wall + reading chair; one double socket for the floor lamp / charging is enough.
- Socket review 2026-12-12 (owner OK): boxes moved out of doorways, glazing and tall cabinets; added a meter-cupboard double (modem / router), an under-stair double (vacuum) and a dedicated Quooker circuit (a COMBI reservoir draws 2200 W, too much to share with the worktop sockets).
- Still to place, not in the circuits list: a socket for the underfloor-heating manifold (location unknown) and the heat pump's own supply to the roof above the storage (1- or 3-phase: decide before ordering the fuse box). Circuits and RCDs (usually max. 4 circuits per 30 mA RCD): installer to confirm.
- Kept warning (2026-12-12): K_counter has 2 worktop boxes (aim >= 3); the third double is in the house-side front, because the stretch between sink and hob has no spot clear of both.

## Light per room

| room | zone | m² | lm | lm/m² | target | ~lux |
|---|---|--:|--:|--:|--:|--:|
| R_living Living room | living | 27.7 | 4700 | 170 | 150 | 68 |
| R_hall Hall (1985: cross partition at y 3265) | hall | 5.2 | 1200 | 230 | 100 | 92 |
| R_toilet WC | wc | 1.1 | 600 | 570 | 150 | 228 |
| R_meterkast Meter cupboard | technical | 0.3 | 300 | 1024 | 50 | 410 |
| R_stair Stair + under-stair cupboard | stair | 2.1 | 400 | 192 | 100 | 77 |
| R_storage Storage (reduced by 500 towards the street) | storage | 9.1 | 1200 | 132 | 75 | 53 |
| R_kast Storage wall + reading corner (insulated old shed) | living | 3.0 | 1000 | 335 | 150 | 134 |
| R_kitchen Kitchen (extension: bay in front of the reduced storage + strip behind the 1985 rear wall) | kitchen | 22.0 | 6750 | 307 | 300 | 123 |
| R_kitchen_strip Kitchen strip in the house (open to the living room, up to the 1985 rear wall) | kitchen | 6.4 | 2250 | 350 | 200 | 140 |
| R_dining Dining (rear-left bay) | dining | 12.8 | 3200 | 249 | 200 | 100 |

## Switching groups

| group | name | fixtures | lm | dim | switched from |
|---|---|--:|--:|---|---|
| G_liv_main | Living: track over the sofa + ceiling light at the play end | 2 | 3050 | yes | SW_living |
| G_liv_mood | Living: wall lights, picture light, sofa floor lamp | 4 | 1650 | yes | SW_living |
| G_strip | Kitchen strip: pink surface rail with spots | 1 | 2250 | yes | SW_kitchen_party, SW_kitchen_store |
| G_kit_pendant | Kitchen: orange suspended rail at the cook's side of the counter | 1 | 2250 | yes | SW_kitchen_party, SW_kitchen_store |
| G_kit_general | Kitchen: black flush rail, garden zone | 1 | 2700 | yes | SW_kitchen_party, SW_kitchen_store, SW_kitchen_garden |
| G_kit_column | Kitchen: black flush rail along the tall units | 1 | 1800 | yes | SW_kitchen_party, SW_kitchen_store |
| G_din_table | Dining: pendant over the table | 1 | 1200 | yes | SW_dining_garden, SW_dining_slant |
| G_din_general | Dining: downlights | 4 | 2000 | yes | SW_dining_garden, SW_dining_slant |
| G_store | Storage / side entrance | 2 | 1200 |  | SW_store_front, SW_store_back |
| G_hall | Hall | 1 | 1200 |  | SW_front, SW_hall_glass |
| G_stair | Stair (two-way, top switch on the 1st floor) | 1 | 400 |  | SW_stair |
| G_wc | WC | 1 | 600 |  | SW_wc |
| G_mk | Meter cupboard | 1 | 300 |  | on the fitting |
| G_nook | Sitting nook: wall light + floor lamp | 2 | 1000 |  | on the fitting |
| G_out_front | Outdoor: front door | 1 | 400 |  | SW_front |
| G_out_side | Outdoor: side entrance | 1 | 400 |  | SW_store_front |
| G_out_garden | Outdoor: garden doors | 2 | 800 |  | SW_kitchen_garden, SW_dining_garden |

## Circuits (groepen)

| circuit | name | kind | points |
|---|---|---|--:|
| C1 | Lighting: living | lighting | 5 |
| C2 | Lighting: hall, WC, stair, meter cupboard, front outdoor | lighting | 5 |
| C3 | Lighting: kitchen rails + strip | lighting | 4 |
| C4 | Lighting: dining + garden outdoor | lighting | 7 |
| C5 | Sockets: living | sockets | 6 |
| C6 | Sockets: kitchen worktop | sockets | 3 |
| C7 | Sockets: kitchen strip, dining, fridge, freezer | sockets | 6 |
| C8 | Sockets: hall, storage, nook, garden, meter + under-stair cupboard | sockets | 7 |
| C9 | Hob (perilex, venting hob) | dedicated, 2-phase | 1 |
| C10 | Oven | dedicated | 1 |
| C11 | Combi microwave | dedicated | 1 |
| C12 | Dishwasher | dedicated | 1 |
| C13 | Lighting: storage, sitting nook, side-entrance outdoor | lighting | 4 |
| C14 | Quooker | dedicated | 1 |

## Findings

1. **info** [lighting_ceiling] 6 fittings on the concrete slab (LF_liv_track, LF_liv_ceiling, LF_strip_track, LF_hall, LF_wc, LF_mk): feed each from an existing ceiling point or a surface cable duct, no new chases in the slab.
2. **info** [lighting_task_light] K_counter: 4277 lm of task light within 400 mm of the worktop (1119 needed for 3.7 m)
3. **warning** [lighting_sockets] R_kast: 1 socket boxes (aim >= 5)
4. **warning** [lighting_sockets] K_counter: 2 worktop socket boxes (aim >= 3)
