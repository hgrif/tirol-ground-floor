# Furniture catalog

One page with every furniture model we built ourselves (`tirol.pascal.OWN_GLBS`, `assets/furniture/<key>.glb`):
each model rendered on its own, next to the shop's photos, the listed vs modelled size and a link to the shop page.
It is published as a claude.ai artifact (private to the owner until shared).

```bash
uv run python scripts/build_furniture_catalog.py               # render (queued; skipped when GLBs are unchanged) + page
uv run python scripts/build_furniture_catalog.py --no-render   # page only
uv run python scripts/build_furniture_catalog.py --force       # render even when the inputs are unchanged
```

- **Output:** `derived/_compare/furniture_catalog/`: `index.html`, `renders/` (`<key>_three_quarter.jpg`,
  `<key>_front.png`, `render_inputs.json` stamp) and `photos/` (product photos as resized JPEGs).
- **Renders:** `scripts/blender/render_catalog.py`, Cycles 64 samples, studio floor, 960 × 720. The three-quarter
  view is framed per item; the front view is orthographic at one scale for all items (`PX_PER_M`), so the page's
  line-up shows every piece at true relative size. Uses the shared render queue (`tirol.render_queue`), like
  `scripts/blender/run.py`. This is a render: ask the owner before running it (CLAUDE.md render rule).
- **Data:** product files `model/products/*.json` (matched by `library_keys`: name, brand, `url`, price, listed
  sizes, colour, photos). Model sizes come from the `.glb` bounding box (`tirol.pascal.glb_info`); a footprint
  modelled with w/d swapped (Fat Joe) is turned before comparing. Own models without a product (organic dining
  table) are described in `OWN_DESIGN` in the script. Material products (the Kubus floor) are listed at the bottom
  with their sample and render texture.
- **Page template:** `scripts/furniture_catalog.html` (the script fills in `/*DATA*/null`).
- **Adding a piece:** add its builder + `OWN_GLBS` entry (`docs/tools/pascal_editor.md#own-furniture-models`), build
  the GLB (`scripts/build_item_glbs.py <key>`), add it to `SHORT` in the script, rerun, republish.
- **Republish:** `publish_files` with the artifact slug from `derived/_compare/furniture_catalog/ARTIFACT` (one line:
  slug), `index.html` only. The page carries its images inline as data: URIs (~2.5 MB): the claude.ai viewer did not
  load the artifact's own image files by relative path (2026-12-10). `renders/` and `photos/` stay on disk as sources.
