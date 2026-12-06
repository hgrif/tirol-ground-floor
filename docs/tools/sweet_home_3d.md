# Sweet Home 3D (hand editing, export step)

[Sweet Home 3D](https://www.sweethome3d.com) is a free, open-source, Floorplanner-like editor (drag walls, furniture
and doors in 2D, live 3D view). We use it as a **hand-editing front-end** for the plans: export a plan to `.sh3d`,
move things around in Sweet Home 3D, then (planned, step 2) read the changes back into the variant JSON.

```bash
uv run tirol sh3d                 # base plan      -> derived/current/model/current.sh3d
uv run tirol sh3d optie_2         # one variant    -> derived/optie_2/model/optie_2.sh3d
uv run tirol sh3d --all           # base + every variant
```

The `.sh3d` files are derived (gitignored, regenerated in < 1 s). **`model/plan.json` and `model/variants/*.json` stay
the source of truth**: edits made in Sweet Home 3D are lost on the next export until the import step exists.
Install: `brew install --cask sweet-home3d` (or the download on the website).

## What gets exported (`src/tirol/sh3d.py`)

| Plan | Sweet Home 3D | Notes |
|---|---|---|
| walls (face path + thickness + grow side) | one wall per path segment, on the centreline, segments joined | heights = `height` (2700 for house walls) |
| openings (door, door pair, window, opening) | `doorOrWindow` frame that cuts its wall | windows: sill + centre mullion, no glass (a thin pane flickers in 3D); no door leaves |
| rooms | floor polygons with names | ceiling heights are not shown (SH3D uses one level height) |
| items (furniture, kitchen runs, sanitary) | coloured boxes: footprint, height, elevation, rotation | L-sofas are their bounding box; people left out |
| kitchen-run features (oven, sink, ...) | text labels at their position | |
| fixtures (stair) | stepped block | not movable |

- Every object is named `<id> · <name>` (e.g. `K_tall · Tall kitchen units`) and carries a `tirol_id` property: keep
  the id in the name when you duplicate or replace something, so the import can match it.
- Coordinates: SH3D works in cm with y pointing down on screen, so plan `(x, y)` mm → `(x/10, -y/10)` cm. The plan
  looks the same as our plan PNGs (street at the bottom, garden at the top, not mirrored); the SH3D rulers show
  negative y values. Item angles flip sign for the same reason.
- To see where things really are in our coordinates: x(mm) = SH3D x × 10, y(mm) = −SH3D y × 10.
