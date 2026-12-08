# Share view (read-only 3D viewer, claude.ai artifact)

Published (private to the owner, share it from claude.ai): <https://claude.ai/artifact/FYYaQnCS8GEmXN89xSNGCY> (slug `75c77520-d74c-4d16-abb3-5a8bd6695d71`).

A calm, read-only 3D page for a builder or partner: tabs for Current and Option 1–3, orbit / pan / zoom, preset views
(plan view from above, bird's-eye, reset), load progress, light and dark theme, phone-friendly. Routes on the URL hash
(`#current`, `#optie-1`, `#optie-2`, `#optie-3`). optie_4 is paused and not included.

- Page source: `src/tirol/share_view/index.html` (three.js 0.170.0 from jsdelivr via an importmap, meshopt decoder; fetches
  only its own `plans.json` and `models/*.json`, so it fits the artifact host's CSP).
- Input: `derived/<plan>/model/model.glb` (gitignored; built by `scripts/blender/run.py`). The script never renders.
- Compression: `@gltf-transform/cli@4.5.1 optimize --compress meshopt --texture-compress webp --texture-size 1024`
  (~24 MB -> ~2 MB per variant). Needs Node (`npx`); without it the GLBs are copied uncompressed with a warning.

## Rebuild after a plan or variant changes

```bash
# (re-run the Blender build for the plans that changed first, if the GLBs are stale)
uv run python scripts/build_share_view.py [--src <repo root with derived/>] [--out site_share]
python3 -m http.server -d site_share 8765      # local check: http://localhost:8765/#optie-1
```

`site_share/` (gitignored) = `index.html`, `plans.json` (name, label, title, file, bytes) and `models/<plan>.json` (glTF with the binary embedded as base64: the artifact host does not serve `.glb`).
Then republish those files to the artifact in patch mode, keeping the slug. Nothing here publishes anything.
