# Furniture catalog

One page with every furniture model we built ourselves (`tirol.pascal.OWN_GLBS`, `assets/furniture/<key>.glb`):
each model rendered on its own, next to the shop's photos, the listed vs modelled size and a link to the shop page.
A **Decor** section below it shows every artwork, curtain, cushion, lamp, plant and small piece of the options and the
[decor trials](decor_trials.md), as compact cards. It is published as a claude.ai artifact (private to the owner until shared).

```bash
uv run python scripts/build_furniture_catalog.py               # render (queued; skipped when GLBs are unchanged) + page
uv run python scripts/build_furniture_catalog.py --no-render   # page only
uv run python scripts/build_furniture_catalog.py --decor       # after a trial / option change: new or changed decor pictures + page
uv run python scripts/build_furniture_catalog.py --force       # render even when the inputs are unchanged
```

- **Output:** `derived/_compare/furniture_catalog/`: `index.html`, `renders/` (`<key>_three_quarter.jpg`,
  `<key>_front.png`, `render_inputs.json` stamp), `decor/` (one `.jpg` per decor card + its own stamp file) and `photos/` (product photos as resized JPEGs).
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
- **Adding a furniture piece:** add its builder + `OWN_GLBS` entry (`docs/tools/pascal_editor.md#own-furniture-models`), build
  the GLB (`scripts/build_item_glbs.py <key>`), add it to `SHORT` in the script, rerun, republish.
## Decor section

- **Derived from data, nothing typed by hand:** the script scans the options (items + `model/lighting/*.json` for the floor
  lamp and the wall light) and all `model/trials/*.json`. Same builder + same finish (colours within 8 RGB steps) =
  one card; a size range means the piece is used in several sizes. Sizes are design assumptions.
- **Usage labels:** "In option n" (an adopted trial counts as its option), "Trial for option n", "Not used yet", and
  "Tried for option n, not kept" for a piece of an adopted trial that the option itself does not have. A builder nobody
  uses shows through `SAMPLES` in the script (round rug, shaggy runner).
- **Art:** one card per piece in `assets/art/*/manifest.json` (its own jpg), also when it hangs in a `framed` prop; the
  colour-block panels are one card, laid out as they hang.
- **What it is:** "Owner's pick" when `model/products/` has an `owner_pick` for the item type (with the shop link if the
  file has a `url`), "CC0 model" for the plants in `assets/furniture/manifest.json`, else "Own design".
- **Pictures:** `scripts/blender/render_catalog_decor.py` calls the same builders as the plan renders. Cycles 56 samples,
  640 x 480, in batches of 12 through the render queue. Each picture has its own stamp (job + studio script + the source
  of the functions its builder reaches + its textures), so only new or changed pieces render. Pictures of pieces that
  no longer exist are deleted.
- **New things:** a new prop `kind` gets a card by itself under "Other new pieces"; give it a name, group and stage in
  `KINDS`. The build stops on a kind without a builder, a trial item type it does not know, or an unknown artwork. A
  piece without a picture (`--no-render`) shows "Picture not rendered yet" and prints a warning.
- **Left out:** wall paint and coloured frames of trials (`walls_paint`, `frame_colors`), pendants and track lights.
- **Test:** `tests/test_furniture_catalog.py` (no Blender).

## Publishing

- **Republish:** `publish_files` with the artifact slug from `derived/_compare/furniture_catalog/ARTIFACT` (one line:
  slug), `index.html` only. The page carries its images inline as data: URIs (~6 MB; decor pictures and artworks at 480 px): the claude.ai viewer did not
  load the artifact's own image files by relative path (2026-12-10). `renders/` and `photos/` stay on disk as sources.
- **Record it:** `uv run tirol dashboard --mark-published furniture_catalog <new artifact version>` after committing the
  sources, then commit `docs/tools/published.json` ([dashboard.md](dashboard.md)).
