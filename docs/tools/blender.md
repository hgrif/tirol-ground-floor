# Blender pipeline: plan.json → 3D model, glTF and renders

`model/plan.json` is the only source of truth. The Blender model is a derived product: rebuild it, never edit it
by hand and copy changes back.

```
model/plan.json ──uv run tirol all──▶ model/derived/geometry.json ──blender -b -P build_model.py──▶
    model/derived/ground_floor.blend   (scene, collections, materials, cameras)
    model/derived/ground_floor.glb     (glTF 2.0 for web viewers)
    model/derived/renders/top_ortho.png, living_to_garden.png, birdseye_cutaway.png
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
uv run python scripts/blender/run.py                 # build + glb + 3 renders (~10 s)
uv run python scripts/blender/run.py --refresh       # first `tirol all`, then build
uv run python scripts/blender/run.py --no-render     # .blend + .glb only
uv run python scripts/blender/run.py --engine workbench   # fallback if EEVEE fails headless
uv run python scripts/blender/run.py --samples 64    # smoother EEVEE renders

# the same without the wrapper
blender -b --python-exit-code 1 -P scripts/blender/build_model.py -- \
    --geometry model/derived/geometry.json --out model/derived
```

`run.py` looks for Blender in this order: `$BLENDER_BIN`, `blender` on PATH, then `/Applications/Blender.app`. It
runs Blender with `--factory-startup` and `--python-exit-code 1`, so a Python error gives a non-zero exit code.

## What the script builds

| Collection     | Contents |
|----------------|----------|
| `Walls`        | One mesh per wall: the polygon extruded from z = 0 to `height`. Material by wall `type`: original house in cool greys (`exterior_cavity`, `party_wall`, `solid_block`), `former_exterior` in a sand colour, `exterior_extension` in a warm terracotta, `partition` in off-white. Openings are cut with an EXACT boolean DIFFERENCE, and the modifier is applied. A cutter cuts every wall its mesh really intersects (BVH overlap test), not only its own wall. |
| `Openings`     | The cutter boxes (hidden, wireframe, not rendered or exported; press Alt+H in the viewport to show them) and a 20 mm glass pane for every `window`. Each cutter has a custom property `kind`. |
| `Floors`       | A 20 mm slab per room (top at z = 0) with its own pale material. Custom properties: `room_name`, `ceiling_height_m`. |
| `Ceilings`     | A 20 mm slab per room at `ceiling_height`. Used only for the interior render, and excluded from the view layer otherwise. |
| `Fixtures`     | Grey blocks with a diagonal hatch shader: counter 0.9 m, tall cabinet/fridge 1.9 m, chimney breast up to the adjacent ceiling, anything else 1.1 m. A fixture whose `kind` contains "stair" becomes a flight of steps (going 220 mm, riser 190 mm) rising towards +y. |
| `Labels`       | A text object per room ("name + area m²"), placed at an interior point of the polygon. |
| `WallsPlanCut` | Copies of the walls cut at 1.2 m with the section capped, for the top view (the architectural plan convention, so openings show as gaps). |
| `WallsCutaway` | Copies of the walls cut at 2.0 m, for the bird's-eye cut-away. |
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
- `birdseye_cutaway.png`: perspective from the front-left and above, with walls cut at 2.0 m, no ceilings and glass
  hidden.

## Optional: inspect interactively through a Blender MCP server

Use the headless script for building, and MCP only for inspection: screenshots, asking for dimensions, trying a
camera. Then put any real change back into `plan.json` or `build_model.py`. Both MCP servers below run
LLM-generated Python inside Blender without guards, so open a **copy** of `ground_floor.blend`. The file can be
regenerated at any time, but other `.blend` files you have open are at risk.

These are manual steps. This repo does not change any Claude/MCP configuration.

### Official Blender Lab MCP server (needs Blender 5.1+; 5.3 is installed)

1. Install the add-on from the Blender Lab extension repository: Edit → Preferences → Get Extensions. Add the
   Blender Lab repository (drag its link into Blender, as the Blender Lab page describes) and install
   "MCP Server".
2. Enable the add-on and start the server from its panel. It listens on `localhost:9876`.
3. In Claude: use the official "Blender" connector (Claude for Creative Work), or register the server in
   Claude Code with the command from the Blender Lab page (`claude mcp add ...`).
4. Open a copy: `cp model/derived/ground_floor.blend /tmp/inspect.blend && open -a Blender /tmp/inspect.blend`.

Tools include `execute_blender_code`, scene/object summaries, viewport screenshots and renders, and search in the
bundled bpy API docs.

### Community `mcp-for-blender` (formerly `blender-mcp`, ahujasid)

```sh
uvx mcp-for-blender setup                    # installs/updates the Blender add-on
claude mcp add blender uvx mcp-for-blender   # registers the MCP server with Claude Code (run it yourself)
```

In Blender, open the sidebar (N) → BlenderMCP tab → "Connect to Claude". It works with Blender 3.0+ and has extra
asset integrations (Poly Haven and others) that this project does not need. Use one of the two servers, not both:
both default to port 9876.

### Useful checks over MCP

- `bpy.data.objects["R_living_floor"].dimensions` gives room extents in metres. Compare them with
  `uv run tirol rooms`.
- Render `Cam_top_ortho` and overlay it on the scan of the 1985 drawing. Any difference of more than a few cm
  goes back into `plan.json`.
