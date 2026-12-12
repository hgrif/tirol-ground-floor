# Lighting plan: optie_2

Lighting & electrical plan, option II: first draft (draft)

Checks: 0 errors · 1 warnings · 4 info

## Notes

- First draft (2026-12-11) for discussion, not agreed. Every position is a design proposal; heights are Dutch practice (switch 1050, socket 300, worktop 1100).
- House (x 0-5200, y 0-8400): the ceiling is the concrete 1st-floor slab with cast-in cables at unknown positions (1985 HL p.6/p.40), so surface-mounted fittings, tracks and suspended rails fed from a ceiling point only. No recessed spots unless a lowered ceiling / koof is accepted.
- Extension: plasterboard on timber joists (1995 drawing), so recessed downlights and a flush rail are possible. The lichtstraat (x 155-4960, y 8650-9490) has no ceiling to fix to: no ceiling fitting over the island's middle section or the wrap run; that stretch is lit by the rails on either side and the under-cabinet LED profile of the wrap run.
- Kitchen in the rear half of the house (optie_2): the island (x 2160-3360, y 6620-9820) runs perpendicular to the 1985 rear wall, through the lichtstraat into the extension; the run with sink and dishwasher and the fridge/freezer column stand on the party wall.
- Kitchen ceiling fittings (owner 2026-12-11): one coloured rail family (model/products/track_lights_colour_rails.json) in three mountings: pink surface rail on the slab over the aisle between island and party-wall run; orange suspended rail over the house part of the island (instead of a pendant), stopped at y 8250 before the 1985 rear wall so it never hangs under the lichtstraat; black flush rail in the extension's plasterboard ceiling just garden side of the lightwell, over the island's garden end. All other rooms get ordinary fittings.
- Extractor: the hob sits on the island under the concrete slab; a ceiling hood would need a duct along the slab to the facade. Assumed: a venting hob (hob with built-in extraction) on the perilex circuit; the suspended rail leaves room for a hood if one is chosen later.
- Stair light: two-way with a switch at the top of the stair on the 1st floor (outside this plan).
- Wall chasing: in 1985 walls keep 25 cm clear on either side of existing vertical conduits above old sockets/switches (HL p.6). Confirm routes with the installer. Party wall (kitchen run, fridge column, stair): no chasing without checking the neighbour side; surface ducts behind the units where possible.
- Kept warning: R_kast (the 3 m² sitting nook in the old shed) is zoned 'living', so the check aims for 5 socket boxes; two double boxes (SK_nook, SK_nook_2) are plenty for a reading chair.
- Socket review 2026-12-12 (owner OK): boxes moved out of doorways, glazing and tall cabinets; added a meter-cupboard double (modem / router), an under-stair double (vacuum) and a dedicated Quooker circuit (a COMBI reservoir draws 2200 W, too much to share with the worktop sockets).
- Still to place, not in the circuits list: a socket for the underfloor-heating manifold (location unknown) and the heat pump's own supply to the roof above the storage (1- or 3-phase: decide before ordering the fuse box). Circuits and RCDs (usually max. 4 circuits per 30 mA RCD): installer to confirm.
- Switch review 2026-12-12 (owner OK): moved off doorways, glazing and removed walls: SW_kitchen_stair.

## Light per room

| room | zone | m² | lm | lm/m² | target | ~lux |
|---|---|--:|--:|--:|--:|--:|
| R_hall Hall (1985: cross partition at y 3265) | hall | 5.2 | 1200 | 230 | 100 | 92 |
| R_toilet WC | wc | 1.1 | 600 | 570 | 150 | 228 |
| R_meterkast Meter cupboard | technical | 0.3 | 300 | 1024 | 50 | 410 |
| R_stair Stair + under-stair cupboard | stair | 2.1 | 400 | 192 | 100 | 77 |
| R_storage Storage (extension) | storage | 11.2 | 1500 | 134 | 75 | 53 |
| R_kast Sitting nook (insulated old shed) | living | 3.0 | 400 | 134 | 150 | 54 |
| R_living_o2 Living (front of the house) | living | 17.2 | 3900 | 227 | 150 | 91 |
| R_kitchen_o2 Kitchen (rear half of the house) | kitchen | 16.9 | 6084 | 360 | 300 | 144 |
| R_dining_o2 Dining + extension strip (behind the 1985 rear wall) | dining | 33.0 | 7510 | 228 | 200 | 91 |

## Switching groups

| group | name | fixtures | lm | dim | switched from |
|---|---|--:|--:|---|---|
| G_liv_main | Living: track over sofa + play zone | 1 | 2250 | yes | SW_living |
| G_liv_mood | Living: wall light, picture light, sofa floor lamp | 4 | 1650 | yes | SW_living |
| G_kit_general | Kitchen: pink surface rail over the aisle | 1 | 2700 | yes | SW_kitchen_stair, SW_kitchen_rear |
| G_kit_island | Kitchen: orange suspended rail over the island | 1 | 1800 | yes | SW_kitchen_stair, SW_kitchen_rear |
| G_kit_ext | Kitchen / extension: black flush rail at the island's garden end | 1 | 2250 | yes | SW_kitchen_rear, SW_dining_garden |
| G_kit_task | Kitchen: under-cabinet LED profiles | 2 | 2144 | yes | SW_kitchen_stair, SW_kitchen_rear |
| G_din_table | Dining: pendant over the table | 1 | 1200 | yes | SW_dining_doors |
| G_din_general | Dining: downlights | 7 | 3500 | yes | SW_dining_garden, SW_dining_doors |
| G_mud | Storage / side entrance | 3 | 1500 |  | SW_mud_front, SW_mud_back |
| G_hall | Hall | 1 | 1200 |  | SW_front, SW_hall_living |
| G_stair | Stair (two-way, top switch on the 1st floor) | 1 | 400 |  | SW_stair |
| G_wc | WC | 1 | 600 |  | SW_wc |
| G_mk | Meter cupboard | 1 | 300 |  | on the fitting |
| G_nook | Sitting nook: wall light | 1 | 400 |  | on the fitting |
| G_out_front | Outdoor: front door | 1 | 400 |  | SW_front |
| G_out_side | Outdoor: side entrance | 1 | 400 |  | SW_mud_front |
| G_out_garden | Outdoor: garden doors | 2 | 800 |  | SW_dining_garden, SW_dining_doors |

## Circuits (groepen)

| circuit | name | kind | points |
|---|---|---|--:|
| C1 | Lighting: living + sitting nook | lighting | 5 |
| C2 | Lighting: hall, WC, stair, meter cupboard, front outdoor | lighting | 5 |
| C3 | Lighting: kitchen, storage, side-entrance outdoor | lighting | 9 |
| C4 | Lighting: dining + garden outdoor | lighting | 10 |
| C5 | Sockets: living | sockets | 6 |
| C6 | Sockets: kitchen worktop | sockets | 6 |
| C7 | Sockets: kitchen, fridge, freezer, dining | sockets | 7 |
| C8 | Sockets: hall, storage, nook, garden, meter + under-stair cupboard | sockets | 8 |
| C9 | Hob (perilex, venting hob) | dedicated, 2-phase | 1 |
| C10 | Oven | dedicated | 1 |
| C11 | Combi microwave | dedicated | 1 |
| C12 | Dishwasher | dedicated | 1 |
| C13 | Quooker | dedicated | 1 |

## Findings

1. **info** [lighting_ceiling] 6 fittings on the concrete slab (LF_liv_track, LF_kit_track_surface, LF_kit_track_susp, LF_hall, LF_wc, LF_mk): feed each from an existing ceiling point or a surface cable duct, no new chases in the slab.
2. **info** [lighting_task_light] K_run_wrap: 642 lm of task light within 400 mm of the worktop (224 needed for 0.7 m)
3. **info** [lighting_task_light] K_run_sink: 3835 lm of task light within 400 mm of the worktop (688 needed for 2.3 m)
4. **info** [lighting_task_light] K_island: 3235 lm of task light within 400 mm of the worktop (960 needed for 3.2 m)
5. **warning** [lighting_sockets] R_kast: 2 socket boxes (aim >= 5)
