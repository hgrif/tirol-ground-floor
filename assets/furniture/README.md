# 3D Furniture Assets (`.glb`)

## In use
`manifest.json` lists the Poly Haven (CC0) models and HDRI in this repo; `uv run python scripts/fetch_assets.py`
re-downloads them (glTF 1k textures, packed to `.glb` with Blender). Both style profiles bind them under
`furniture_assets`; `sofa_pillows` is also used for the pillows on procedural sofas. Dining chairs are no longer a
Poly Haven model: every `dining_chair` (and every chair around a dining table) is the owner's Mondo Collection 'Cubu'
(2026-12-08), built procedurally (`furniture.build_cubu`). Binding options: `fit_mode` (`exact_bbox` | `fit_aspect` | `fit_footprint`),
`front_axis`, `repeat: "auto"` (row of copies along a long item), `clamp_top_mm` (pendant cord vs ceiling), `yaw_deg`.
The HDRI is set in the style's `lighting.hdri`; it is visible to the camera and reflections only.

`sofa_fat_joe.glb`, `armchair_luca.glb`, `armchair_evani.glb`, `armchair_plump.glb`, `dining_chair_cubu.glb` and
`dining_table_organic.glb` are **our own** models for the Pascal export
only (not used by the renders): built from the styled builders in `scripts/blender/furniture.py` with
`uv run python scripts/build_item_glbs.py` (see `docs/tools/pascal_editor.md`, "Own furniture models").
`tv_wall.glb` (wall-mounted flat-panel TV, Pascal only) is written without Blender by `uv run python -m tirol.glb`
(see `docs/tools/pascal_editor.md`, "Wall and ceiling items").


By default, `scripts/blender/furniture.py` generates detailed procedural 3D meshes strictly sized to the mm
dimensions in `model/variants/<name>.json` and `src/tirol/design/library.py` — so styled renders work completely
offline with zero downloads.

To upgrade specific items (e.g. a designer armchair, bar stool, dining chair, or sculptural pendant) with a real
3D model, drop a CC0 `.glb` file into this folder and bind it in `model/styles/<style>.json`:

```json
"furniture_assets": {
  "armchair": {
    "glb": "assets/furniture/lounge_chair.glb",
    "fit_mode": "fit_aspect",
    "front_axis": "-y",
    "note": "CC0 Poly Haven lounge chair, scaled to fit variant armchair footprint"
  }
}
```

## Dimensional truth rule
- `scripts/blender/furniture.py` always normalizes imported GLB models so their bottom sits at `z = 0`, their front
  faces local `-y`, and their bounding box matches the variant's exact `(w, d, h)` (or fits inside `(w, d, h)`
  preserving aspect ratio when `fit_mode = "fit_aspect"`).
- If `exact_bbox` stretches an asset's aspect ratio by more than 15%, a warning is printed so you can switch to
  `fit_aspect` or pick a better-proportioned asset.

## Recommended CC0 / free sources
- [Poly Haven Models](https://polyhaven.com/models) (CC0, direct glTF/GLB downloads)
- [BlenderKit Free Tier](https://www.blenderkit.com/) (filter by Free, export as `.glb`)
- Manufacturer CAD/BIM downloads (Muuto, HAY, Normann Copenhagen, Vitra, IKEA — convert to `.glb` in Blender)
