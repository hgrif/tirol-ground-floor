# Render dressing (decor slot + light fittings)

Owner 2026-12-11: "renders feel empty". The furniture was right; the walls, windows and ceilings were bare. Everything
below is **deterministic**: data in the repo, seeded generators and pinned CC0 models. No AI image step, so the same
inputs always give the same render.

## What dresses a render

| Layer | Where | Drawn by |
|---|---|---|
| Wall art | `wall_art` items with `"art": "tirol_cutouts/<piece>"` | `scripts/blender/wall_art.py` (canvas, 30 mm, textured) |
| Curtains | `curtain` items (library: w = stack width, d = depth off the wall, z0 = hem, `color` = fabric) | `furniture.build_curtain` (pleated linen on a ceiling rail) |
| Plants | `plant` items; optional `"asset": "<model>"` picks `assets/furniture/<model>.glb` | style binding / item asset (Poly Haven CC0) |
| Loose styling | `styling` items with `"prop": {"kind": …}`: cushions, seat pad, vase, candles, bowl, books, small lamp | `scripts/blender/decor_props.py` |
| Light fittings | `model/lighting/<variant>.json` → `geometry.json` `"lighting"` | `scripts/blender/light_fittings.py` ([lighting.md](lighting.md)) |

Art, curtains and plants sit in the optional **`decor` slot** (`model/parts/slots.json`, no zone, last in composition):
`"parts": {..., "decor": "<part>"}`. A recipe without it has no decor. Decor items are soft: they never block floor
clearances, and curtains may reach the ceiling (no "ceiling filler" warning). The usual checks still apply (walls,
rooms, overlap with hard items), so `tirol check-variant` keeps decor honest.

## The art set

`uv run python scripts/make_cutout_art.py` draws `assets/art/tirol_cutouts/*.jpg` + `manifest.json`: playful paper
cut-out prints (leaves, arches, dots, blobs) in the `tirol_main` palette, each from a fixed seed, so re-running gives
identical files. They are made *in the spirit of* the owner's living-room boards (`data/inspiratie/tirol-woonkamer/13,
14, 16`) without copying anyone's artwork. An item using a piece must use its `w_mm` x `h_mm`
(`tests/test_decor.py`). To add a piece: add a line to `PIECES` (new seed), re-run, place it.

## optie_1 (`decor/optie_1_dressed`)

- Art: leaves-and-sun canvas (1200 x 1500) on X_slant beside the dining table; arches (900 x 1200) on W_left between
  the living wall lights; dots-and-wave (1000 x 700) above the toy cabinet. The fourth piece (`kitchen_blob`) did not
  fit beside the tall units and is unused.
- Curtains: dusty-rose sill-length pair at the front window (hem above the chaise); oatmeal floor-length stacks at
  both ends of the garden glazing and on the two solid stretches of the dining bay.
- Plants: tall terracotta-pot plant in the front corner, floor plants in the dining corner and by the garden glazing,
  a small succulent on the toy cabinet.

## optie_3 (`decor/optie_3_garden_seat`)

Owner 2026-12-12, picked from the [decor trials](decor_trials.md) (`coral_dining`, `window_seat`):

- Garden side: six coral linen stacks beside the bay glazing and the dining strip, clear of the garden doors and the light
  switches (owner 2026-12-12: two stacks at the bay doors removed, two moved off the switches); blossom canvas
  (1700 x 1250) on X_slant; vase, candles and fruit bowl on the table. The bay plant moved to the slanted-wall corner.
- Window seat: pad, four cushions, mushroom lamp and books on the front bench `L_bench`, with sill-length oatmeal
  curtains. The owner's hanging plant `L_plant` stays (the trial picture showed a shelf plant instead).

## optie_2, optie_4, optie_5 (decor sets, 2026-12-12)

From the [decor trials](decor_trials.md); the owner left the choice to us.

- **optie_2** `decor/optie_2_warm_stripes`: striped front curtains, canvas pair, five cushions, throw, kidney table;
  sunburst print on X_slant, linen at the garden glazing, candles; flowers and fruit on the island. Replaces the
  colour-block group `L_art_1..9` and its picture light `LF_liv_picture`.
- **optie_4** (monolithic: `DE_*` items in the variant file): fig tree, plant in the bay corner (replaces `V_plant_bay`),
  three framed prints on W_stair, olive cushions and curtains, round red rug, candles, fruit bowl. No library or bench.
- **optie_5** `decor/optie_5_rust_lanterns`: rust front curtains, cushions, lantern column, three floor plants, portrait on
  the party wall, branches and fruit on the table; rust steel frames via `frame_color` on the glass wall's openings.

## Fuller dressing (2026-12-19)

Owner asked for more decor where the renders stayed bare (kitchens, front room, WC, nooks):

- **WC, all options** (`bold_wc` adopted): terracotta tile panels to 1200, marbled paper above and over the koof
  cabinet doors, pebble mirror, orange wall-hung bowl (`color` on `I_wc_toilet_new`; `furniture_sanitary.py` draws a
  coloured ceramic). In the shared part `wc/koof_cabinets_tiles` (optie_1/2/3/5) and as `DE_wc_*` items in optie_4.
  `I_wc_tiles` is gone. Side-wall paper stops 50–70 mm under the ceiling (no "ceiling filler" warning).
- **optie_1**: `play_corner` adopted in the living room (painted hills, pinboard replaces `DE_art_play`, kids' prints,
  striped rug, kidney table, stools, blocks; the stair-wall print and side hills stay out: that wall belongs to the shared
  hall part); kitchen strip: `kitchen_blob` on the party wall + bowl, books, vase on the ledge; reading corner: cushion
  and plant (in `shed/nook_cabinets`).
- **optie_2**: vase and bowl on the sink run, books and plant on the island; nook cushion and plant (`shed/nook_kitchen_wrap`).
- **optie_3**: kitchen strip: new piece `strip_coral` + bowl, vase, books on the bar. The cabinet alcove stays bare (no room).
- **optie_4**: front room: olive sill curtains, olive rug, kidney table with books and vase, cushions, red throw,
  `living_arches` on the hall wall, window-corner plant; rear living: new piece `tv_dots` above the TV, `kitchen_blob`
  on the party wall, table with vase and books, corner plant.
- **optie_5**: kitchen: `kitchen_blob` on the slanted wall between the wall cabinets, herb plant on the run, bowl,
  candles and flowers on the island, floor plant at the garden end; nook throw and cushion (`shed/two_chairs_nook`).

Decor in a shed nook goes in the shed part: the composer keeps the shed zone for shed parts.

Design checks for `styling` items: an opening over the piece's whole height is not wall (a bowl on an island that passes
through the 1985 wall), pieces lying on furniture do not count as overlap, round rugs have a round footprint.

Styling pieces get a thin outline without a label on the 2D plan and are not exported to Pascal.

Edit with `tirol op` like any part. Other variants get a decor part only when the owner asks.

Styled ideas that are not (yet) part of an option: [decor_trials.md](decor_trials.md).
