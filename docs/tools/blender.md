# Blender pipeline: plan.json → 3D model, glTF and renders

`model/plan.json` is the only source of truth. The Blender model is a derived product: rebuild it, never edit it
by hand and copy changes back.

```
model/plan.json ──uv run tirol all──▶ derived/current/geometry.json ──blender -b -P build_model.py──▶
    derived/current/model/model.blend   (scene, collections, materials, cameras)
    derived/current/model/model.glb     (glTF 2.0 for web viewers)
    derived/current/views/neutral/top_ortho.png, living_to_garden.png, birdseye_cutaway.png
```

1. `uv run tirol all` validates `plan.json` and writes `geometry.json` (see `src/tirol/export.py`): walls as
   2D polygons in mm plus height and type, rooms as polygons plus `ceiling_height`, openings as cutter boxes
   `{center, length, depth, angle_rad, z0, z1, kind}`, fixtures as polygons, and the footprint.
2. `scripts/blender/build_model.py` runs inside Blender (bpy and stdlib only, no project dependencies) and is
   idempotent. It resets the scene to factory settings on every run.

## Installation

Blender was installed with Homebrew: `brew install --cask blender` (Blender 5.3.0, December 2026).

- App: `/Applications/Blender.app`, binary `/Applications/Blender.app/Contents/MacOS/Blender`
- CLI wrapper on PATH: `/opt/homebrew/bin/blender`
- Override with `BLENDER_BIN=/path/to/Blender`

## Commands

```sh
uv run python scripts/blender/run.py                 # build + glb + neutral renders at 960x640 (~8 s)
uv run python scripts/blender/run.py --refresh       # first `tirol all`, then build
uv run python scripts/blender/run.py --no-render     # .blend + .glb only
uv run python scripts/blender/run.py --engine workbench   # fallback if EEVEE fails headless
uv run python scripts/blender/run.py --samples 64    # smoother EEVEE/Cycles renders
uv run python scripts/blender/run.py --engine cycles --samples 64 --exposure 0.6   # realistic interiors, as bright as the decor trials
uv run python scripts/blender/run.py --resolution 1280x854  # override default 960x640 for high-res finals
uv run python scripts/blender/run.py --engine cycles               # GPU (Metal) by default, CPU fallback; --device cpu forces CPU
uv run python scripts/blender/run.py --all-variants --workers 2     # parallel only with TIROL_RENDER_SLOTS >= 2
uv run python scripts/blender/run.py --force          # render even when inputs are unchanged (see "Queue and skip")
uv run python scripts/blender/run.py --variant <name>   # a design variant, see "Variants" below
```

`run.py` looks for Blender in this order: `$BLENDER_BIN`, `blender` on PATH, then `/Applications/Blender.app`. It
runs Blender with `--factory-startup` and `--python-exit-code 1`, so a Python error gives a non-zero exit code.
Cycles uses persistent BVH/shader data across camera shots, adaptive sampling with tuned interior bounces, thin
shadow-transparent architectural glass, and fast 0-bounce depth/edge passes (`--device gpu|auto|cpu`, defaulting to
`gpu` since 2026-12-19: Metal on this Mac, ~4–7 s per 1200×800 64-sample eye view; CPU when no GPU is found. Headless
Blender 5.3.0 Cycles Metal once stalled at kernel init: if a run hangs there, pass `--device cpu`; EEVEE uses Metal directly and renders a full
styled variant in ~20–30 s). Eye-level renders default to `960×640` (`960×720` bird's-eye/orbit, `1440` px tall
`top_ortho`; pass `--resolution WxH` to override). When `--only` is passed alongside `--passes`, conditioning passes
are rendered only for the selected cameras. Styled runs (`--style`) skip the heavy `.glb` re-export by default (pass
`--glb` to force it, or `--no-glb` to skip `.glb` in any mode).

### Queue and skip

Several agents (Claude Code, Antigravity) and worktrees render on one machine, so `run.py` coordinates through
`src/tirol/render_queue.py`:

- **Queue:** each Blender job takes one of `TIROL_RENDER_SLOTS` (default 1) slots: an `flock` on
  `<git common dir>/tirol-render/slot-<i>.lock`, shared by the main checkout and all its worktrees. Others wait and log
  `[queue] … waiting for a render slot …, held by: <job> in <worktree> (pid …)`. The lock goes when the process exits
  (also on a crash or kill). With 2+ slots each job gets `cpu_count / slots` threads. `TIROL_RENDER_LOCK_DIR` moves the
  lock files; `TIROL_RENDER_QUEUE=off` disables the queue.
- **Skip:** a SHA-256 over `geometry.json`, `scripts/blender/*.py` (not `run.py`), `assets/`, `model/styles/`, the
  build arguments (without paths/threads) and the Blender binary is stored per argument set in
  `views/<style>/render_inputs.json` (local, like the PNGs: renders are not tracked in git since 2026-12-19). A matching stamp plus existing PNGs skips Blender.
  `--no-render` and `--passes` runs are never skipped; `--force` renders anyway (also needed for a fresh `.blend` in a
  worktree whose renders are current).

## What the script builds

| Collection     | Contents |
|----------------|----------|
| `Walls`        | One mesh per wall: the polygon extruded from z = 0 to `height`. Every wall face is warm beige `#E3D5BF` (owner 2026-12-08; neutral and `tirol_main` alike; styled accent faces from `walls_paint` keep their colour). The stair's underside, riser backs and open side edges get the wall finish too (only treads, nosings and riser fronts are aubergine). Openings are cut with an EXACT boolean DIFFERENCE, and the modifier is applied. A cutter cuts every wall its mesh really intersects (BVH overlap test), not only its own wall. |
| `Openings`     | The cutter boxes (hidden, wireframe, not rendered or exported; press Alt+H in the viewport to show them) and a 20 mm glass pane for every `window`. Every exterior single door (depth ≥ 200) gets a frame + closed panelled leaf with handles and a letter plate. In a glass wall (interior partition with a floor-level window) every opening runs to the wall top: fixed glass to the ceiling, a glass transom over the door and a closed glass leaf. Each cutter has a custom property `kind`. Full-height walls run up through the 80 mm ceiling slab, so no light slot shows between two rooms' ceilings. |
| `Floors`       | A 20 mm slab per room (top at z = 0) with its own pale material. Custom properties: `room_name`, `ceiling_height_m`. |
| `Ceilings`     | A 20 mm slab per room at `ceiling_height`. Used only for the interior render, and excluded from the view layer otherwise. |
| `Fixtures`     | Grey blocks with a diagonal hatch shader: counter 0.9 m, tall cabinet/fridge 1.9 m, chimney breast up to the adjacent ceiling, anything else 1.1 m. A fixture whose `kind` contains "stair" becomes a closed wooden flight rising towards +y up to the first floor (`levels.first_floor_finish` in geometry.json, 2700: 13 risers of 207.7 (M22), the last 5 as a left-turning winder; layout from `src/tirol/stair.py` via `fixtures[].stair` in geometry.json, shared with the Pascal export): a tread slab + riser plate per step (folded plate, open underneath and at the sides). The ceilings over the stair are cut away; a stairwell lining, landing and cap (in `Ceilings`, eye-level views only) close it above. |
| `Labels`       | A text object per room ("name + area m²"), placed at an interior point of the polygon. |
| `WallsPlanCut` | Copies of the walls cut at 1.2 m with the section capped, for the top view (the architectural plan convention, so openings show as gaps). |
| `WallsCutaway` | Copies of the walls cut at 2.25 m, for the bird's-eye cut-away. |
| `Cameras`      | `Cam_top_ortho`, `Cam_living_to_garden`, `Cam_birdseye_cutaway` |
| `Lights`       | A sun and four soft point lights for the interiors. |

Units are metric, and the script converts mm to m. Axes follow `plan.json`: +x = right / towards the party wall,
+y = towards the rear garden, the front facade is at y = 0, z is up. In the top render the front facade is at the
bottom and the garden at the top. The glTF export uses glTF's Y-up convention, which viewers convert automatically.

Renders use EEVEE with the AgX view transform. `--engine workbench` is a fallback; EEVEE works headless on this Mac
(Metal).

- `top_ortho.png`: orthographic plan view, with walls cut at 1.2 m and labels lifted above all geometry.
- `living_to_garden.png`: eye height (1.6 m) in the front-left corner of the living room (0.3, 0.3), looking towards the
  rear openings and the garden. Shown with ceilings.
- `birdseye_cutaway.png`: perspective from the front-left and above, with walls cut at 2.25 m, no ceilings and glass
  hidden.

Which views a run makes is decided in `scripts/blender/shots.py`. Every variant run, styled or neutral, includes
`top_ortho` and `birdseye`. An `--only` name that does not exist in the run prints a warning; if none of the names
exist the run fails, so it is never recorded as rendered.

## Variants

A design variant (`model/variants/<name>.json`, see `src/tirol/design/`) is built with the same script.
`tirol render-variant` writes `derived/<name>/geometry.json`: the base shape plus
`walls[].status`, `removed_walls`, `rooms[].zone`, `items` and `variant`. `build_model.py` switches to variant mode
when the geometry has a `variant` key.

```sh
uv run python scripts/blender/run.py --variant <name>            # render-variant <name>, then build + render
uv run python scripts/blender/run.py --variant path/to/x.json    # a variant file outside model/variants/
uv run python scripts/blender/run.py --all-variants              # every model/variants/*.json
uv run python scripts/blender/run.py --variant <name> --engine workbench   # other args pass through
```

A non-zero exit of `render-variant` (design-check errors) only prints a note: the 3D build still runs as long
as `geometry.json` was written. Outputs in `derived/<name>/`:

- `model/model.blend`, `model/model.glb` (gitignored)
- `views/neutral/top_ortho.png`: plan cut at 1.2 m with room labels (placed in free floor, away from furniture;
  short name + area, without the "(…)" or ": …" explanation in the room's name).
- `views/neutral/birdseye.png`: bird's-eye cut-away (walls at 2.25 m) with the furniture, no labels.
- `views/neutral/eye_level.png`: 1.6 m eye height from the living room towards the kitchen/dining extension. Override
  per variant with an optional `variant.camera = {"location": [x, y, z], "target": [x, y, z], "lens": mm}`
  (mm, z may be omitted: 1600 / 1000), read defensively.

Extra collections and materials in variant mode:

| Collection / material | Contents |
|-----------------------|----------|
| `Items`        | Low-poly furniture per item, rotated by `rotation_deg` around its centre (width along local x, depth along local y, front at local -y). Kitchen counters and islands get a dark worktop slab; sofas are seat + back + arms; dining tables are top + legs with their chairs (the Mondo Cubu, `furniture.build_cubu`; none when the variant has its own `dining_chair` items within the table's ring, `seating.has_own_chairs`); every `dining_chair` item is the Cubu; `armchair_evani` / `armchair_plump` use their product builders; toilets, basins, baths in white; the shower is a tray plus a glass screen; beds have a mattress and headboard. Anything else is a block in its category colour (kitchen blue-grey, appliance light grey, sanitary white, living green, dining wood, storage sand, technical orange, bedroom lilac, study blue). Custom properties: `item_id`, `item_type`, `category`. |
| `RemovedWalls` | Translucent red 0.3 m high ghosts of the walls the variant removes. |
| Floors         | Coloured by room `zone` (fixed palette, the same in every variant); rooms without a zone use the base palette. |

## Optional: inspect interactively through a Blender MCP server

Use the headless script for building, and MCP only for inspection: screenshots, asking for dimensions, trying a
camera. Then put any real change back into `plan.json` or `build_model.py`. Both MCP servers below run
LLM-generated Python inside Blender without guards, so open a **copy** of `model/model.blend`. The file can be
regenerated at any time, but other `.blend` files you have open are at risk.

These are manual steps. This repo does not change any Claude/Antigravity MCP configuration.

### Official Blender Lab MCP server (needs Blender 5.1+; 5.3 is installed)

1. Install the add-on from the Blender Lab extension repository: Edit → Preferences → Get Extensions. Add the
   Blender Lab repository (drag its link into Blender, as the Blender Lab page describes) and install
   "MCP Server".
2. Enable the add-on and start the server from its panel. It listens on `localhost:9876`.
3. Register the server in your client:
   - **Claude**: use the official "Blender" connector (Claude for Creative Work), or register it in Claude Code with
     the command from the Blender Lab page (`claude mcp add ...`).
   - **Antigravity**: add the Blender Lab Streamable HTTP endpoint (or stdio command from the Blender Lab page) under
     `mcpServers` in `~/.gemini/config/mcp_config.json`.
4. Open a copy: `cp derived/current/model/model.blend /tmp/inspect.blend && open -a Blender /tmp/inspect.blend`.

Tools include `execute_blender_code`, scene/object summaries, viewport screenshots and renders, and search in the
bundled bpy API docs.

### Community `mcp-for-blender` (formerly `blender-mcp`, ahujasid)

```sh
uvx mcp-for-blender setup                    # installs/updates the Blender add-on
claude mcp add blender uvx mcp-for-blender   # registers the MCP server with Claude Code (run it yourself)
```

For **Antigravity**, add the same stdio server to `~/.gemini/config/mcp_config.json`:

```json
{
  "mcpServers": {
    "blender": {
      "command": "uvx",
      "args": ["mcp-for-blender"]
    }
  }
}
```

In Blender, open the sidebar (N) → BlenderMCP tab → "Connect to Claude". It works with Blender 3.0+ and has extra
asset integrations (Poly Haven and others) that this project does not need. Use one of the two servers, not both:
both default to port 9876.

### Useful checks over MCP

- `bpy.data.objects["R_living_floor"].dimensions` gives room extents in metres. Compare them with
  `uv run tirol rooms`.
- Render `Cam_top_ortho` and overlay it on the scan of the 1985 drawing. Any difference of more than a few cm
  goes back into `plan.json`.
