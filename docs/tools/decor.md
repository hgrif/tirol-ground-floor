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

- Garden side: eight coral linen stacks along the bay, the garden doors and the dining strip; blossom canvas
  (1700 x 1250) on X_slant; vase, candles and fruit bowl on the table. The bay plant moved to the slanted-wall corner.
- Window seat: pad, four cushions, mushroom lamp and books on the front bench `L_bench`, with sill-length oatmeal
  curtains. The owner's hanging plant `L_plant` stays (the trial picture showed a shelf plant instead).

Styling pieces get a thin outline without a label on the 2D plan and are not exported to Pascal.

Edit with `tirol op` like any part. Other variants get a decor part only when the owner asks.

Styled ideas that are not (yet) part of an option: [decor_trials.md](decor_trials.md).
