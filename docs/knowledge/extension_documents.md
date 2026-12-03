# Extension (uitbouw, 1995) documents

Status 2026-12-03: processed into `model/plan.json` v0.2 (confidence `extension_drawing`).

## Sheets (all photos of ONE drawing: blad 02)

All five photos in `data/converted/uitbouw_documenten/` show parts of one A1-ish sheet:
**blad 02, "gewijzigde toestand", scale 1:100**, drawing no. 700.840 (?), dated 07.03.1995, revised ("wijz.") 17.03.1995.
Project: "uit te breiden / te verbouwen woningen Tirol 102, 104, 106, 108 en 110, gemeente Utrecht".
Architect: architektenburo Huub van der Zee bv, Houten (BNO). Contractor ("uitvoering"): bouwbedrijf Elberse bv, Houten.
The client names on the title block are private persons and are left out here. (Source: overview.jpg title block, lower right; details_specs.jpg lower right.)

| Photo | Content |
|---|---|
| `overview.jpg` | Whole sheet, rotated 90°: plattegronden (houses 104–110 plus part of 102), voorgevels, achtergevels, zijgevel, doorsnede, situatie 1:1000, room legend, title block |
| `top_view.jpg` | Close-up of the plan of 104 and 106 (front at the bottom, same orientation as plan.json). **Main geometry source.** |
| `details_specs.jpg` | Doorsnede with the spec notes, the right-hand dimension chains, situatie 1:1000, legend, title block |
| `details_side.jpg` | Zijgevel (side elevation). From the 4.9 m extension plus the 6.2 m double shed, this is probably the row end at no. 110, not 104 (?) |
| `details_side_2.jpg` | Doorsnede (section) with the spec notes, sharper than details_specs. It cuts through a 4.9 m deep extension, so probably 108/110 (?) |

## Room legend (details_specs.jpg, lower left)

01 verkeersruimte (circulation/hall) · 02 verblijfsruimte (living/kitchen/dining) · 03 toiletruimte · 04 bergruimte (under-stair) ·
05 meterruimte · 06 bergruimte (104's rear cupboard; the shed behind it is 106's) · 07 bergruimte (side storage, Funda "Berging").

## Written dimensions and levels

- Plan chains (overview.jpg, bottom): 5400 per house (104, 106, 108, 110).
- Right-hand chain (details_specs.jpg, left edge): 8900 house depth; 4900 = 4600 + 300 extension (108/110); 6200 = 3000 + 100 + 3000 + 100 (two stacked sheds, 108/110).
- Section levels (details_side_2.jpg): floor 0.00; **+2800** = top of the extension roof edge; **+2400** = top of the shed/overkapping. Checked in pixels against the 2700 storey height of the house: 2.87 m and 2.45 m.
- There are no written dimensions for the extension of 104 itself. All 104 geometry below is scaled from the drawing.

## Construction specs (details_side_2.jpg, text block right of the section)

- Lichtstraat (roof light strip): "lichtdoorlatende platen dubbelwandig", i.e. twin-wall translucent sheets (polycarbonate). It slopes from the old rear facade, at about +3.5 m, down to the extension roof. It is about 0.83 m wide.
- Flat roof: "bitumineuze dakbedekking; isolatie Opstalan gdp/18/2,5/pg Rc=2,5; balklaag met plafond gipsplaten". So bitumen roofing on insulation with Rc = 2.5, on timber joists, with a plasterboard ceiling.
- Floor: "Haco combinatievloer Rc=2,5", an insulated prefab floor over a crawl space.
- Foundation: "funderingsbalk op palen" (foundation beam on piles).
- Plan symbols: 'hwa' = rainwater downpipe; 'overkapping platen lichtdoorlatend' = translucent roof over the terrace on the 106 side.

## Scaling (code: `src/tirol/extension_drawing.py` → `data/derived/extension_drawing_extract.json`)

Wall faces were read from gridded zoom crops of top_view.jpg (±2 px, about ±25 mm). A homography is fitted on the four inner
corners of the 1985 house (5200 × 8400). Check points: **RMS 47 mm, max 78 mm**. In detail:

- party wall face +36/+42
- outer face of the rear facade +53
- pier −30/−78 against Funda

The extension lies well outside the four control corners, up to 6 m away. Expect errors of 0.1–0.25 m at the far rear-left corner, which is also beyond a fold in the paper.

## Comparison with plan.json v0.1 and decisions taken in v0.2

| Element | Current plan.json (Funda) | Drawing 1995 (scaled) | Diff | Draft decision |
|---|---|---|---|---|
| Slanted wall, inner face at the storage front | x −2019 @ y 2644 | x −2045 | −26 | agree; keep |
| Slanted wall, inner face at the rear corner | (−3953, 14287) | (−4213, 14511) | −260 / +224 | conflict; **measure** (extrapolation error likely) |
| Slanted wall angle | 9.4° | 10.4° | +1° | measure |
| Kitchen double doors | −1640 … 30 | −1990 … −359 | ≈ −350 | conflict; measure |
| Steep glazed facet end / dining start | (610, 11530) / x 650 | (187, 11551) / x 188–542 | ≈ −400 | conflict; measure |
| Dining inner rear face | y 10820 | y 10948–11010 | +130–190 | conflict; measure |
| Storage / kitchen wall | y 7557 | y 7591 | +34 | agree |
| Storage front, inner face | y 2490 | y 2644 | +154 | conflict; measure |
| Cupboard 06 (lower) | L-shape x 4260–6280, leg 0.69 m | L-shape x 4150–6270; leg y 11305–11736 (0.43 m); main part x 5460–6250 | ≈ ±100 | the drawing confirms the L-shape |
| Shed 06 (upper) | missing | inner ≈ 2.1 × 2.9 m (x 4120–6280, y 11880–14810); door to the garden at x 5300–6200 | — | **belongs to the neighbours (106)** (owner, 2026-12-03): kept as context in `neighbours.N106_shed`, not a room of 104 |
| Lichtstraat | missing | x 155–4960, y 8715–9553 (0.84 m) | — | add to `roof_features` |
| Downpipes (hwa) | missing | (−4157, 14888) rear-left corner; (−3650, 9383) slanted wall (or 102's?); (6540, 13972) on the neighbours' shed | — | add the first two to `drainage`; the shed's downpipe goes under `neighbours` |
| End wall thickness | 371 (estimate) | ≈ 414–424 | +50 | the drawing supports a thick cavity wall |

Summary: the drawing confirms the topology: the storage, the L-shaped cupboard, the faceted kitchen facade with double doors, and the dining glazing (fixed / double doors / fixed). It also adds the **lichtstraat** and the downpipes. The separate garden shed (06) behind the cupboard is the neighbours' (106). Away from the house its positions differ from Funda by 0.15–0.4 m. The drawing is a 1995 permit design, scaled from a photo far outside its control points. So it does **not** outrank Funda (which Maltipo probably drew from on-site measurements) for positions. Rank it between `original_drawing` and `funda_indicative` for topology and construction, and use it for positions only where Funda has nothing.

## What went into plan.json v0.2

- `meta.confidence_levels.extension_drawing`, ranked after `original_drawing`; for positions it ranks below `funda_indicative`.
- New lists:
  - `roof_features`: `RF_lichtstraat`, `RF_flat_roof`
  - `drainage`: 2 × hwa
  - `neighbours` (context only, no. 106): `N106_shed` (3000 deep, directly behind the cupboard, top +2400), its downpipe, `N106_overkapping`
- New block `construction_extension` (floor, foundation, roof edge +2800).
- Funda positions kept for the conflicting rows above. Each extension wall's `source` now records the drawing value and the conflict.

## Open questions for the owner

1. Is the lichtstraat still there? Is it the original twin-wall polycarbonate?
2. Laser-measure the kitchen rear-left corner, the dining depth and the storage front. These settle the 0.15–0.4 m conflicts.
3. Downpipe on the slanted wall at ~9.4 m: is it ours or no. 102's?
