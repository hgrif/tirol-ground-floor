# Optional 3D Furniture Assets (`.glb`)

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
