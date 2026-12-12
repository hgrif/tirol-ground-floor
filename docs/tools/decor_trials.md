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
| Pictures | `derived/_trials/<name>/<camera>.png`, `derived/_trials/overview.jpg` |

A trial names its `variant` and can hide or modify items, hide lights, add library items (`items`), paint wall faces,
colour opening frames (`frame_colors`), add cameras and place render-only `props` (item frame in mm, see `Prop`).
The fit check reports new design errors, props inside walls, hard items or door openings (these block the render), and
gaps under 600 mm next to floor props (notes). Prop sizes are design assumptions, not products or measurements.

## Trials

| Trial | Option | Idea | More than decor? |
|---|---|---|---|
| `striped_living` | optie_2 | Striped full-length curtains, pair of canvases, cushions, throw | no (replaces the colour-block group here) |
| `tiled_hall` | optie_1 | Patchwork tiles along the stair, sage plaster | finish |
| `coral_dining` (**adopted 2026-12-12**) | optie_3 | Coral linen at the garden glazing, blossom canvas, dressed table | no |
| `window_seat` (**adopted 2026-12-12**) | optie_3 | Seat pad, cushions, lamp and books on the front bench | no |
| `play_corner` | optie_1 | Painted hills, cork board, kids' prints, low table, striped rug | paint + kids' furniture |
| `bold_wc` | optie_1 | Marbled paper over terracotta tiles, orange bowl, pebble mirror | finish + sanitary colour |
| `rust_glass_wall` | optie_5 | Rust-coloured steel frames, floor plants | frame colour |
| `olive_library` | optie_4 | 3.2 m olive built-in library, pink bench | built-in furniture |

To adopt one: move its items into the option's `decor` part (or the owning part); loose props become `styling` items
(`prop` = kind + finishes), other props need a library item first. Then set `"adopted": true` in the trial: it stays as a
record with its pictures, but is no longer checked or rendered.
