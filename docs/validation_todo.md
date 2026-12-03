# Validation to-do: extension (uitbouw)

Open questions and site measurements from processing the 1995 extension drawing (`docs/knowledge/extension_documents.md`).
Validate them later. Enter results in `model/plan.json` with `confidence: measured_on_site` and the date. Then run `uv run tirol all`.

## Answered

- [x] **The lichtstraat is still there** (owner, 2026-12-03). It is recorded in `plan.json` → `roof_features.RF_lichtstraat`.
- [x] **The garden shed behind the rear cupboard belongs to the neighbours at 106** (owner, 2026-12-03). It is recorded under `neighbours.N106_shed`, for context only.

## Questions

- [ ] Is the lichtstraat still the original twin-wall translucent sheeting? What condition is it in (leaks, condensation, yellowing)?
- [ ] The downpipe on the outside of the slanted wall at y ≈ 9.4 m: is it ours or no. 102's? (`drainage.HWA_slant_mid`)
- [ ] Where are the downpipes today? The drawing has one outside the kitchen's rear-left corner and one on the slanted wall.

## Site measurements (laser, mm)

The drawing and Funda disagree on these. Funda is kept in the model for now.

| # | Measure | Model (Funda) | Drawing 1995 | Element |
|---|---|---|---|---|
| 1 | Kitchen rear-left inner corner: offset from the line of the end wall's outer face (x) and from the old rear facade (y) | (−3953, 14287) | (−4213, 14511) | `X_slant`, `X_rear_kitchen` |
| 2 | Slanted wall angle: two offsets from a reference line parallel to the living room, at the storage front and at the kitchen rear | 9.4° | 10.4° | `X_slant` |
| 3 | Kitchen double doors: position of both jambs along the faceted wall, and the facet lengths (measure the diagonals) | doors −1640…30 | doors −1990…−359 | `X_rear_kitchen`, `O_kitchen_doors` |
| 4 | Dining depth: from the old rear facade (outer face) to the inside of the rear glazing, at the left and right ends | 2170 | ≈2300–2360 | `X_rear_dining` |
| 5 | Storage front wall: distance of its inner face from the front facade line, and its thickness | 2490 | 2644 (wall ≈0.4 m?) | `X_berging_front` |
| 6 | Storage exterior door: its position along the front wall | x −1820…−1110 | x −1495…−495 | `O_berging_front` |
| 7 | Rear cupboard (06): depth of the leg behind the dining wall, and the x of its left end | 0.69 m, x 4260 | 0.43 m, x ≈4150 | `X_kast`, `R_kast` |
| 8 | End wall thickness (kopgevel), e.g. at the storage door | 371 (estimate) | ≈415–425 | `W_left` |
| 9 | Lichtstraat: width (facade → roof edge), length, and height at the facade | 840 × 4805 | 0.83–0.84 m wide, ≈ +3.5 m at the facade | `RF_lichtstraat` |
| 10 | Extension ceiling height and roof edge height outside | 2350 / — | roof edge +2800 | rooms, `RF_flat_roof` |
