# Share view (read-only 3D viewer, claude.ai artifact)

Published (public link): <https://claude.ai/artifact/FYYaQnCS8GEmXN89xSNGCY> (slug `75c77520-d74c-4d16-abb3-5a8bd6695d71`).

A calm, read-only 3D page for a builder or partner, **in Dutch** (owner 2026-12-09): tabs Huidig and Optie 1–5, orbit / pan / zoom, preset views
(Bovenaanzicht, Vogelvlucht), load progress, light and dark theme, phone-friendly. Opens on Optie 1 **in the top-down view, framed on the house only** (owner 2026-12-09; `plans.json` carries each plan's wall bounds as `house`, so the garden/street backdrops stay out of frame); switching plans keeps the camera.
Tab tooltips are Dutch translations of the variant titles (`TITLES_NL` in `scripts/build_share_view.py`); when a variant title changes the build warns and falls back to English, so update the translation. Routes on the URL hash
(`#current`, `#optie-1`, `#optie-2`, `#optie-3`, `#optie-4`, `#optie-5`). optie_5 added 2026-12-09; optie_4 shown again 2026-12-09 and active as a design again since 2026-12-10.

- Page source: `src/tirol/share_view/index.html` (three.js 0.170.0 from jsdelivr via an importmap; no WebAssembly decoders; fetches
  only its own `plans.json` and `models/*.json`, so it fits the artifact host's CSP).
- Input: `derived/<plan>/model/model_tirol_main.glb`, the **tirol_main**-styled model (owner 2026-12-08; `STYLE` in
  `src/tirol/share_view/status.py`), gitignored. Styled Blender runs skip the GLB unless `--glb` is passed, so build them
  with `uv run python scripts/blender/run.py [--variant <v>] --style tirol_main --glb --no-render --angles 0` (no renders).
  The script never renders.
- Procedural colours: glTF cannot hold Blender's procedural textures (noise / wave / brick / Voronoi in
  `scripts/blender/materials.py`), so `export_glb` gives each such material a flat base colour for the export only (mean
  of the style colours in its node chain; owner 2026-12-09, they drew white before). Lighting is the viewer's own, not Cycles (see *Lighting* below).
- Compression: `@gltf-transform/cli@4.5.1 optimize --compress quantize --texture-compress webp --texture-size 1024`
  (model_tirol_main.glb ~50 MB -> 12–18 MB per variant `.json` as published 2026-12-13, incl. ~33 % base64; images are
  most of it). Needs Node (`npx`); without it the GLBs are copied uncompressed with a warning.

## Lighting (2026-12-19)

The page lights the model itself (no baked light): a procedural studio environment (`RoomEnvironment` via PMREM,
`scene.environmentIntensity` 0.25) for soft light and reflections, a weak hemisphere + fill light, and one sun
(from the front left, ~37° high) with soft shadow maps fitted to the house box on every plan switch. **Kwaliteit**
button: *hoog* (default on large screens with a mouse) adds GTAO ambient occlusion through an EffectComposer and a
2048 shadow map; *laag* (default on phones/tablets) renders straight to the canvas with a 1024 map, pixel ratio ≤ 1.5.
Measured 2026-12-19: ~35 fps on *hoog* at 2× DPR (M2 Max, optie_1). All of it is plain three.js addons: no WebAssembly,
no extra downloads, so the CSP below still holds.
- Shadow casting is decided per mesh name, because `gltf-transform optimize` merges materials into `PaletteMaterial`s
  that all carry an emissive texture: backdrops are `Ext_*_photo` (no cast/receive, no environment), light fittings
  `LF_*`/`RF_*` cast none (they hang under a ceiling the cut-away model has not got), transparent/transmissive
  palettes (glass, opal) cast none.
- Local check with the CSP and screenshots: a static server sending the CSP header below plus a Playwright script
  (`uv run --group shots …`, Chromium with `--use-angle=swiftshader`); software GL is slow, so judge looks there
  and frame rate in a real browser.

## Rebuild after a plan or variant changes

```bash
# (first rebuild the styled GLBs of the plans that changed: run.py [--variant <v>] --style tirol_main --glb --no-render --angles 0)
uv run python scripts/build_share_view.py [--src <repo root with derived/>] [--out site_share]
python3 -m http.server -d site_share 8765      # local check: http://localhost:8765/#optie-1
```

`site_share/` (gitignored) = `index.html`, `plans.json` (name, label, title, file, bytes) and `models/<plan>.json` (glTF with the binary embedded as base64: the artifact host does not serve `.glb`).
Then republish those files to the artifact in patch mode, keeping the slug. Nothing here publishes anything.

## Artifact host CSP (learned the hard way)

The page must not `fetch()` `data:` or `blob:` URLs and cannot instantiate WebAssembly. So: the model's binary is
base64 inside the `.json` but the page decodes it itself and rebuilds an in-memory GLB (`toGlb`); textures load via
`<img>` (`THREE.TextureLoader`), not `ImageBitmapLoader`; geometry is only quantized (no meshopt/draco decoder).
Test locally with that policy: `python3 <scratch>/csp_server.py site_share` style server sending
`connect-src 'self'; img-src 'self' data: blob:; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net`.
- Firefox (Android) stalled on the `blob:` image URLs GLTFLoader makes for embedded textures (opaque-origin sandboxed
  frame), so the page decodes them with `createImageBitmap(Blob)` (15 s timeout per texture, then it is skipped).
  Other plans are preloaded one at a time on large screens only. Load errors are shown on the page (no dev tools on a
  phone). Playwright's Firefox does not start on this macOS, so Firefox is only checked on the device itself.

## Is the published page behind? (staleness check)

```bash
uv run tirol share-view-status        # per plan: current | stale | unpublished | no model; exit 1 when behind
```

The page only changes when a styled Blender model (`derived/<plan>/model/model_tirol_main.glb`) changes, so after every Blender run
`scripts/blender/run.py` prints a `[share view] … is behind for …` line when that happened. The publish record is
the committed `docs/tools/share_view_published.json` (artifact version + sha256 of each source GLB).

To refresh: `uv run python scripts/build_share_view.py` (also writes `site_share/source.json`), republish the changed
files to the artifact (slug above; republished as a new private artifact 2026-12-10 after the old one went missing: pass `shared_live` with its current read value, e.g. "public" once the owner shares it), then record it:
`uv run tirol share-view-status --mark-published <new artifact version>` and commit the stamp.
