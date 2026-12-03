# data/schetsen — owner sketches (raw input)

Photos or scans of hand sketches of ground-floor ideas. Each sketch becomes a variant in `model/variants/`
following [docs/design_workflow.md](../../docs/design_workflow.md).

- **Naming:** `YYYY-MM-DD_<short-topic>[_n].<ext>`, e.g. `2027-01-14_kitchen-island_1.jpg`. The date is the day
  the sketch was made (not the day it was photographed, if they differ, say so in the variant).
- **Photo:** top-down, whole sheet in frame, even light, no perspective tilt; one sketch per photo. HEIC is fine
  (convert a copy to JPG in `data/converted/` with `magick … -auto-orient`).
- **Originals are immutable:** never edit, crop, rotate or rename a file here after it has been referenced by a
  variant (`source_sketch`). Crops/annotations go to `data/converted/schetsen/`.
- Sketches carry **intent only** (which rooms where, which walls go/stay, wish list). Dimensions written on a
  sketch are never adopted silently: they go to `docs/measurements.md` as a question or a site measurement.
