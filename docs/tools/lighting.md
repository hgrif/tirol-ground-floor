# Lighting & electrical plan

A lighting plan per design variant: light fittings, switching groups, switches, sockets and meter-cupboard
circuits (groepen), checked against the variant and drawn as an installer's sheet.

```bash
uv run tirol lighting optie_3          # checks -> derived/optie_3/lighting/{report.md, lighting.png, lighting.dxf}
uv run tirol lighting --all            # every plan in model/lighting/
uv run tirol lighting --schema         # rewrite model/lighting/lighting.schema.json after a model change
```

## Where it lives and why

- `model/lighting/<variant>.json` is the source of truth (format: `src/tirol/lighting/model.py`).
- It sits **next to** the variant, not in a parts slot. Lights are not furniture: the furniture checks and Pascal
  never see them. The Blender build does (2026-12-11): `tirol render-variant` writes the resolved fittings into
  `derived/<variant>/geometry.json` (`"lighting"`, `fixtures_geometry()`: spot points, ceiling height, wall facing) and
  `scripts/blender/light_fittings.py` draws them, so a lighting edit needs `tirol render-variant <name>`
  (`check-derived` says so) and invalidates that variant's render stamp. Optional `color` / `accent` (sRGB hex) give a
  fitting its rail/shade and spot colour in the model.
- It reads the composed variant for rooms, walls, doors and furniture. A fitting can be the variant's own pendant or
  floor lamp (`"item": "V_pendant_dining"`); it then takes that item's position. Its `z` is the *planned* hang
  height, and the check notes when the item is modelled at a different height.
- `tirol check-derived` re-runs every lighting plan: moved furniture or a changed variant makes
  `derived/<v>/lighting/report.md` stale, so CI asks you to re-run `tirol lighting <v>`.

## Model

| list | what | key fields |
|---|---|---|
| `circuits` | groepen in the meter cupboard | `kind`: lighting / sockets / dedicated, `phases` |
| `groups` | switching groups (one switch gang each) | `dimmable`, `control`: switch / local (switch on the fitting) |
| `fixtures` | light fittings | `type` (below), `group`, `circuit`, `x,y` or `path` (track / LED), `z`, `lumens`, `item`, `product` (a `model/products/<id>.json` of kind `lighting`) |
| `switches` | switch boxes | `controls`: group ids, `kind`: switch / dimmer / sensor, `z` (1050) |
| `sockets` | socket boxes | `gangs`, `kind` (wall / worktop / floor / under_counter / outdoor / perilex / data), `circuit`, `appliance`, `switched_by` |
| `targets` | per-room lm/m² override | room id → lm/m² |

Fitting types (`LIGHT_TYPES`, typical LED output; override with `lumens`): `downlight` (recessed 500),
`surface_spot` 450, `ceiling_light` 1200, `pendant` 800, `track` (450 per spot, `count` spots on a `path`),
`led_strip` (800 lm/m), `wall_light` 400, `picture_light` 250, `floor_lamp` / `desk_lamp` (plug-in), `outdoor_wall` 400.

## Checks (`src/tirol/lighting/checks.py`)

All rules of thumb, so findings are warnings or info. Errors only for broken references (unknown group / circuit /
item, duplicate ids).

- **Ceiling construction.** House x 0–5200, y 0–8400: a concrete slab with cast-in cables at unknown positions
  (1985 HL p.6/p.40). Recessed there → warning; surface fittings → one info (feed from an existing point or a surface
  duct). Lichtstraat (`roof_features`): any ceiling fitting → warning. Old shed: info (construction unknown).
  Extension: plasterboard on joists, recessed OK.
- **Light per room**: lm/m² against a zone target (living 150, kitchen 300, dining 200, hall/stair 100, WC 150, …;
  `targets` overrides). Average lux ≈ lm/m² × 0.4. Below 60 % → warning; below 85 % → info.
- **Pendants**: underside 550–800 above a table, 650–850 above a worktop, ≥ 2000 over open floor.
- **Worktop task light**: ≥ 300 lm per metre of counter from fittings within 400 mm of it.
- **Switches**: every group with wall switching is on a switch; every room with switched light has a switch for it
  within 1000 mm; every exterior door has a switch for the room it opens into; switches sit on a wall.
- **Circuits**: ≤ 10 points per general circuit (Dutch practice; a box = 1 point); a dedicated circuit has exactly
  one point; hob, oven, combi-microwave and dishwasher (from the variant's kitchen features) need a socket on a
  dedicated circuit within 2.5 m; fridge/freezer a socket marked for them.
- **Sockets**: minimum boxes per room (living 5, dining 2, hall 1, study 3) and ≥ 3 worktop sockets per counter
  with appliances.

## Sheet and DXF

- `lighting.png`: the variant greyed out, ceiling zones hatched, fittings coloured by switching group (codes L1…),
  dashed arcs from switch to fitting, dotted chains between fittings of one group, sockets, data, and a side panel
  with symbols, groups (lm), circuits, light per room and numbered findings. Symbols follow NEN 5152 loosely.
- `lighting.dxf`: the variant's architectural drawing (from `tirol.cad.dxf`) plus layers `E-LIGHT`, `E-SWITCH`,
  `E-WIRE` (schematic, not cable routes), `E-SOCKET`, `E-DATA`, `E-ZONE`, `E-TEXT`. Ids match the JSON.

## Not yet

- Fittings are in Blender as **objects only** (rails + spots, pendant domes, ceiling discs, downlights, picture bars,
  pebble sconces, floor lamps; lenses glow faintly but light nothing; ceiling-hung ones only in views with ceilings;
  fittings linked to an `item` and outdoor ones are not drawn, except a pendant linked to an item *with* a `product`:
  then the fitting is drawn and the item is skipped, `replaces_item` in geometry.json). A pendant with a `product`
  gets that product's shape (`scripts/blender/light_fittings.py` `_pendant`: sized domes, pink petal shade, arched
  rods with oxblood domes turned to the table below it via `rotation_deg`, capiz chandelier); others a plain dome. Making them real lights for an evening render is the
  next step (asks first, like every render). LED strips are not drawn yet. Separately: the owner's pebble wall lights (`wall_light` items, `model/products/wall_light_pebble_opal.json`)
  are furniture items, three on the pier in the 1985 rear wall in optie_1–3 (2026-12-11), with a practical light each.
- optie_1–5 each have a first-draft plan (optie_3 2026-12-08, the others 2026-12-11), none agreed. Socket positions reviewed in all five on 2026-12-12 (owner OK on the socket changes). Kitchen ceiling
  lights use the owner's coloured rail family (`model/products/track_lights_colour_rails.json`); other rooms ordinary fittings.
- No cable routes and no fuse-box sizing: that's the installer's job. The plan gives them points, groups and
  circuits.
