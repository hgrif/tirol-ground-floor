# Decor trials

One styled idea from the owner's boards (`data/inspiratie/`), tried on top of a design option **without changing that
option** (owner 2026-12-12: "all eight" proposals). Deterministic Blender renders in `tirol_main`, no AI image step.

```bash
uv run python scripts/blender/render_trial.py --all --check      # fit check only
uv run python scripts/blender/render_trial.py <name> [...]       # render (Cycles, 1200x800, 64 samples)
uv run python scripts/make_trial_textures.py                     # redraw the prints and surfaces (seeded)
```

| What | Where |
|---|---|
| Trial definition | `model/trials/<name>.json` (model: `src/tirol/trials.py`) |
| Props (cushions, striped curtains, tiles, library, play table …) | `scripts/blender/decor_props.py` |
| Own prints and surfaces | `assets/art/trial_prints/`, `assets/textures/trials/` |
| Pictures | `derived/_trials/<name>/<camera>.png`, `derived/_trials/overview.jpg`; the three sets side by side: `derived/_compare/decor_sets.jpg` |

A trial names its `variant` and can hide or modify items, hide lights, add library items (`items`), paint wall faces,
colour opening frames (`frame_colors`), add cameras and place render-only `props` (item frame in mm, see `Prop`).
The fit check reports new design errors, props inside walls, hard items or door openings (these block the render), and
gaps under 600 mm next to floor props (notes). It also refuses (owner 2026-12-12, "placement is off"):
- art, mirrors and frames without solid wall behind them (door, window, wall end), or hanging over each other;
- rugs that overlap (`rug_round` counts as a circle, not as its bounding square).

**Not checked, look yourself:** curtains or props in front of switches and sockets (`model/lighting/<option>.json`),
curtains over door openings, plants under wall lights, rugs in a door's swing. Gaps are measured in plan, so hanging
pieces (`lanterns`) also get notes about things behind a wall. Prop sizes are design assumptions, not products or measurements.

## Trials

| Trial | Option | Idea | More than decor? |
|---|---|---|---|
| `striped_living` (**adopted 2026-12-12**) | optie_2 | Striped full-length curtains, pair of canvases, cushions, throw | no (replaces the colour-block group here) |
| `tiled_hall` | optie_1 | Patchwork tiles along the stair, sage plaster | finish |
| `coral_dining` (**adopted 2026-12-12**) | optie_3 | Coral linen at the garden glazing, blossom canvas, dressed table | no |
| `window_seat` (**adopted 2026-12-12**) | optie_3 | Seat pad, cushions, lamp and books on the front bench | no |
| `play_corner` (**adopted 2026-12-19**) | optie_1 | Painted hills, cork board, kids' prints, low table, striped rug | paint + kids' furniture |
| `bold_wc` (**adopted 2026-12-19**, all options) | optie_1 | Marbled paper over terracotta tiles, orange bowl, pebble mirror | finish + sanitary colour |
| `rust_glass_wall` (**adopted 2026-12-12**) | optie_5 | Rust-coloured steel frames, floor plants | frame colour |
| `olive_library` | optie_4 | 3.2 m olive built-in library, pink bench | built-in furniture |

Full sets, one per option. Adopted 2026-12-12 (the owner left the choice to us): options 2 and 5 completely, option 4
**without** the library, its trailing plants, the bench and its books (built-in furniture that covers two planned
sockets; still open as `olive_library`). `striped_living` and `rust_glass_wall` are part of these sets.

| Set | Option | What | More than decor? |
|---|---|---|---|
| `optie_2_warm_stripes` | optie_2 | `striped_living` + sunburst print, linen at the garden glazing, flowers and fruit on the island, candles | no (replaces the colour-block group and its picture light) |
| `optie_4_olive_leafy` | optie_4 | `olive_library` + fig tree, three small frames, olive cushions and curtains, round red rug, candles and fruit | library (covers planned sockets `SK_back_party_1`, `_2`); hides `V_plant_bay`, `LF_back_wall` |
| `optie_5_rust_lanterns` | optie_5 | `rust_glass_wall` + lantern column, portrait (the shaggy runner under it was removed: owner, "the place of the rug doesn't make sense"), rust curtains, cushions, branches and fruit | frame colour |

Prop kinds added for the sets: `framed` (small framed print), `shag_rug` (texture 1:3, keep d = 3 x w), `rug_round`,
`fig_tree`, `lanterns`, `branches`; prints `sunburst`, `portrait`, `vintage_*`.

To adopt one: move its items into the option's `decor` part (or the owning part); loose props become `styling` items
(`prop` = kind + finishes), a frame colour goes on the opening (`frame_color`), other props need a library item first. Then set `"adopted": true` in the trial: it stays as a
record with its pictures, but is no longer checked or rendered.
