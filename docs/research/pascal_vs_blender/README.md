# Pascal Editor vs Blender: optie_2 side by side (2026-12-07)

This is an honest comparison of the **local** Pascal editor (CLI/runtime 1.1.6, project `tirol-optie-2`) and our
existing Blender renders of `optie_2`. No Blender, CAD, styled or AI renders were run for this page. The Blender images
are the ones already in `derived/optie_2/views/`.

## How the Pascal pictures were made

1. `uv run tirol pascal optie_2 --open --no-browser` pushed the scene as project v11. It first backed up v10's edits to
   `derived/optie_2/pascal/edited/tirol-optie-2-v10.json`.
2. **The local MCP `view_scene` failed.** `pascal mcp connect` (stdio) works and all 89 tools list. `load_scene` and
   `get_zones` work, and so do `paint`, `set_zone_intent` and `save_scene`. But `view_scene` always returns
   `view_unavailable` ("This Pascal server has no editor to render with"). This happened even with the editor tab open in
   front. In 1.1.6 the local service is built without a scene renderer: `createPascalMcpServer({bridge, store,
   geometryScripts})` gets no `sceneViews`. The tool description says pictures come from "an editor on its servers
   (each view it renders costs credits)". That is the hosted path, and we did not use it. The failed attempt is logged
   in [`mcp_view_scene_attempt.json`](mcp_view_scene_attempt.json).
3. **What worked: the local editor in the built-in browser, driven by page JavaScript.** The steps were:
   - Preview mode, viewport 1440×960 (aspect 1.5, the same as the 960×640 Blender eye renders).
   - Find the react-three-fiber state through the React fiber tree.
   - Set `camera.fov` and call `controls.setLookAt(...)` (camera-controls) with the Blender camera converted to Pascal
     coordinates. Positions use plan mm → `[x, z, −y]` m. The Blender lens (36 mm sensor, horizontal fit) becomes a
     vertical fov.
   - Hide the UI overlays with CSS.
   - `canvas.toDataURL()` → POST to a localhost receiver → PNG at the full 1440×960.

   Scripts are in [`scripts/`](scripts/): `capture_helpers.js`, `receiver.py`, `client.py` (stdio MCP client),
   `render.py` (the failed `view_scene` route), and `paint.py` / `paint3.py` (the finishes).
   Each view takes about 2 s. The whole set takes under a minute once the helpers are in.
4. Sky: midday (11:50) with Fair, Clear and Overcast, set in the editor's *Time and weather* panel.

> Caveat on the Blender side: the `neutral/eye/*` renders date from **2026-12-04** (commit 4974bcf). They predate the
> 2026-12-06 optie_2 changes: island wrapped around the pier, bar stools removed, rear-leg larder removed, sitting nook.
> So they still show bar stools and the old shed cabinets. `neutral/birdseye.png` and `neutral/eye_level.png` are from
> 2026-12-06 (ec3e5ef). `tirol_main` (styled) is from 2026-12-04. The Pascal scene is the current variant, so some
> differences below are Blender being stale, not Pascal being wrong.

## Views

### kitchen_to_dining (lens 21)

| Pascal (midday, fair) | Blender neutral | Blender tirol_main (styled) |
|---|---|---|
| ![](pascal/kitchen_to_dining_midday_fair.jpg) | ![](../../../derived/optie_2/views/neutral/eye/kitchen_to_dining.png) | ![](../../../derived/optie_2/views/tirol_main/eye/kitchen_to_dining.png) |
| Pascal clear: ![](pascal/kitchen_to_dining_midday_clear.jpg) | Pascal overcast: ![](pascal/kitchen_to_dining_midday_overcast.jpg) | Pascal + finishes: ![](pascal/kitchen_to_dining_painted_midday_clear.jpg) |

### living_to_kitchen (lens 20)

| Pascal (midday, clear) | Blender neutral | Blender tirol_main (styled) |
|---|---|---|
| ![](pascal/living_to_kitchen_midday_clear.jpg) | ![](../../../derived/optie_2/views/neutral/eye/living_to_kitchen.png) | ![](../../../derived/optie_2/views/tirol_main/eye/living_to_kitchen.png) |
| Pascal fair: ![](pascal/living_to_kitchen_midday_fair.jpg) | Pascal overcast: ![](pascal/living_to_kitchen_midday_overcast.jpg) | Pascal + finishes (green island end, soft-white walls): ![](pascal/living_to_kitchen_painted_midday_clear.jpg) |

### dining_to_shed (lens 34, default camera from `build_model.py`)

| Pascal (midday, clear) | Pascal (midday, overcast) | Blender neutral (stale, 12-04) |
|---|---|---|
| ![](pascal/dining_to_shed_midday_clear.jpg) | ![](pascal/dining_to_shed_midday_overcast.jpg) | ![](../../../derived/optie_2/views/neutral/eye/dining_to_shed.png) |

### eye_level (variant `camera`, lens 18)

| Pascal (midday, clear) | Pascal (midday, overcast) | Blender neutral (12-06) |
|---|---|---|
| ![](pascal/eye_level_midday_clear.jpg) | ![](pascal/eye_level_midday_overcast.jpg) | ![](../../../derived/optie_2/views/neutral/eye_level.png) |

### Bird's-eye (lens 38, from front-left)

| Pascal, walls *Cutaway* | Pascal, walls *Low* | Blender neutral (wall cutaway) |
|---|---|---|
| ![](pascal/birdseye_midday_fair.jpg) | ![](pascal/birdseye_walls_low_midday_fair.jpg) | ![](../../../derived/optie_2/views/neutral/birdseye.png) |

The Pascal bird's-eye is 3:2 and Blender's is 4:3, with the same horizontal fov, so the Pascal frame shows a little less
height.

## Assessment

**Geometry fidelity.** Walls, rooms, openings and ceilings line up with the Blender views at the same camera. The
framing matches almost one to one, which confirms the coordinate and lens transform. Where Pascal is good:
- the 1985 rear wall with its two openings and the pier;
- the island around the pier, with drawer fronts, the hob, and back rows with their own worktop;
- the sink run with tap and dishwasher, the wall cabinets and the tall run;
- the faceted extension glazing;
- the roof light, which shows as a bright hole in the ceiling.

Kitchen cabinets look *better* than Blender neutral: real fronts and handles instead of boxes.

Missing or swapped in Pascal:
- **Missing entirely:**
  - the dining chairs (no chairs in the export);
  - the pendants and wall art;
  - the stair and the WC ceiling box;
  - the scale figures (all listed in `site.metadata.tirol_export.skipped`).
- **Swapped for catalogue items:**
  - The organic 8-seat table is a plain rectangular plank table.
  - The **Fat Joe** corner sofa is two straight catalogue sofas.
  - The **Luca** lounge chairs are generic boxy armchairs.
  - The wall-mounted 65" TV renders as a TV on a foot or bar, not flat on the wall.
- **Problems in the editor:**
  - 4 wall ends are reported "not joined" (known: the in-line walls).
  - No floor slab is exported, so the floor is the site ground (light blue-grey). It takes no floor finish (see below).
  - Doors and window frames render in a glowing cream default.

**Light and daylight.** Pascal is a real-time WebGPU renderer with one sun, sky and soft shadows. A clear midday gives
crisp sun patches through the windows. Overcast flattens everything to an even grey-white. It reads as a plausible
"time of day" impression, but it has no global illumination or bounce light. The floor goes bluish from the sky tint,
and interiors far from glass stay dull. Blender neutral is a flat diagnostic look with a fixed sun and fill lights.
Blender `tirol_main` (Cycles, HDRI garden, parquet, pendants with practical lights) is in a different league for mood.
Sun direction is **not real in either tool yet**:
- **Pascal:** `get_site` reports `northDeg: 0` ("north: plan up"), so Pascal assumes the **garden (+y) is north**. Our
  export sets no north.
- **Blender:** styles default to `garden_azimuth_deg: 90` (garden east). The real bearing is still open (roadmap).

**Sky settings: scriptable?** Only partly.
- The Sky panel (time on a sun path with Dawn / Midday / Golden hour / Blue hour / Night presets, cloud cover
  0/45/70/90 %, "Use my location", compass) stores its values as **viewer preferences in the browser's localStorage**
  (`viewer-preferences`: `timeOfDay`, `timeOfDayMinutes`, `weather`, `deviceLocation`), not in the scene graph.
- It "follows your local clock". Today's date is implied: sunrise 7:55, sunset 15:50 on 2026-12-07, and the panel says
  the sun position is approximate.
- So time, date and location cannot be pinned through the scene or the local MCP. They live in the browser profile.
- **North** is in the scene: the site's `northRotation` (read by `get_site`). Whether the editor's sun uses it was not
  verified.
- `view_scene` takes `lighting: current|day|overcast|sunset|dusk|night`. The 1.1.6 schema has no custom lighting object
  (and it cannot render locally anyway).

**Materials and styling control.** The library is large and searchable (`search_materials`: woods, parquets, tiles,
colours). `paint` works locally through MCP and can be scripted. What worked here:
- Soft-white interior walls: 22 of 34 walls. The other 12 were refused with `side_unknown` because a face is partly
  outside; those need face `a`/`b` named.
- A green, exact-hex finish on the island ends.
- A wood island worktop.

What did not:
- The `front` role on a cabinet run painted only its end and back panels. The drawer fronts are per-module and would
  need painting module by module.
- The parquet floor finish (`set_zone_intent`) was accepted but is **invisible**, because there is no slab.

Every MCP edit auto-saves a new project version: v11 → v44 during this test.

**Camera control and reproducibility.** The editor has no camera input. You can orbit, walkthrough/drone, top view
and "Align to north", but you cannot type a position, target or lens. Exact cameras only worked by reaching into the
page's three.js state. That works, but it relies on internals that a Pascal update can break. Within that hack it is
precise and repeatable: position, target, vertical fov and viewport aspect. The documented route (`view_scene camera
{position, target, fov, aspect}`) would be ideal, but it is hosted-only.

Sky and walls modes are UI state. One more trap: the editor's **"Follow Pascal: On"** let another MCP session switch
this tab to its own project (`tirol-sofa-test`) mid-run. One capture batch was of the wrong project and was discarded.
Turn it off before capturing.

**Speed and effort.**
- Pascal: about 2 s a view, live and interactive. Edits apply instantly; a paint or move shows up straight away.
- Blender: eye renders take minutes each in the shared render queue, plus the build step.
- Pascal's setup cost is the one-off camera and capture harness.

**Automation (headless?).**
- Scene edits: yes. The local stdio MCP and REST (`/api/scenes`) are scriptable and need no browser.
- Pictures: no. They need a real editor tab (WebGPU) in front. There is no headless render CLI, and local `view_scene`
  is unavailable.
- Blender is fully headless and stamped (`render_inputs.json`, queue).

**Cost.** Local editor, MCP and REST cost nothing. The only paid path is hosted rendering through `view_scene` (credits),
which we did not use. The catalogue GLBs come from Pascal's CDN and send no plan data.

## Verdict

1. Pascal can replace Blender **neutral** for quick checks: layout, sightlines and a time-of-day impression, live, in
   seconds, with better kitchen detail (fronts, hob, sink, tap).
2. It is also the better **hand-editing** surface: move furniture, change cabinets, try a finish, then `--pull`.
3. It cannot yet show our **owner furniture** faithfully. The organic table, Fat Joe, Luca chairs and the flat TV are
   swapped, and dining chairs, pendants and stair are missing. With no slab, floor finishes are lost.
4. Blender uniquely adds headless, stamped, exactly reproducible cameras, and path-traced daylight with bounce, HDRI
   garden views and practical lights (`tirol_main`). It also renders our own furniture models and scale figures.
5. Neither tool has the real sun bearing. Fix north once (Pascal site `northRotation`, Blender `garden_azimuth_deg`)
   before judging daylight in either.
