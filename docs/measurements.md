# Ground-floor measurements — Tirol 104 (v0.2, 2026-12-03)

Source of truth: [`model/plan.json`](../model/plan.json). This page explains where each number comes from.
Regenerate tables/plots with `uv run tirol all` → `derived/current/plan/plan.png`.

![plan](../derived/current/plan/plan.png)

## Coordinate system

- Units: **mm**. Origin = inside corner of the **front facade** and the **left (end) wall** of the original house
  (front-left corner of the living room).
- +x → right, towards the party wall/neighbour. +y → rear garden.
- The extension (≈1995) sits at negative x (left, on the slanted plot boundary) and at y > 8650 (rear).
- **True north** (`plan.json` → `site.garden_azimuth_deg`, `original_drawing`): +y (into the garden) bears **≈78°
  (ENE)**, compass degrees clockwise from north; so +x (party wall) ≈168° (SSE), the street (−y) ≈258° (WSW) and the
  end wall (−x) faces ≈348° (N). Scaled (±3°) from the north arrow and block D on the 1985 site plan
  "Complex II sch. 1:1000" (brochure p.7, `data/converted/originele_bouw_documenten/20260901_083728.jpg`); the
  energy label agrees (windowless end facade "Noord", front "West", garden glazing "Oost"/"Zuidoost", no "Zuid"
  facade = the party wall). Used for daylight: Blender sun (`geometry.json` `site`, a style may override) and the
  Pascal export (`site.northRotation` = (360 − bearing) mod 360, clockwise from plan up).

## 1. Original house (1985, Woningtype B) — from the 1:50 drawing (page 16)

| Dimension | Value | Source |
|---|---|---|
| House width (hart/outer, as dimensioned) | **5400** | "540" |
| Inner width (left wall face → party wall face) | **5200** = 3015 + 70 + 2115 | "301⁵ · 7 · 211⁵" |
| Party wall (right) | 200 | "20" |
| Outer depth | **8900** | "890" |
| Front / rear facade thickness | 250 / 250 | "25 … 25" |
| Inner depth (front face → original rear face) | **8400** = 3265 + 70 + 5065 | "326⁵ · 7 · 506⁵" |
| Original partition front zone (old kitchen + hall) | at y = 3265, 70 thick | "7" |
| Original kitchen (front-left) width | 3015 | now merged into the living room |
| Original hall width | 2115 | Funda 2.13 ✓ |
| Floor-to-floor height | 2700 (1st floor +2.70, 2nd floor +5.40, attic +8.05, ridge +9.41) | section, page 15 |
| Handwritten note on drawing | "324" next to the living room right wall | matches Funda "3.24" segment |

## 2. Funda/Maltipo plan — calibrated

The Funda plan is labelled "indicative". Its scale was calibrated from its **own** dimension chains, and the
three independent chains agree:

| Chain | Pixels | px/m |
|---|---|---|
| top 4.00 + 4.49 = 8.49 m | 801 | 94.35 |
| bottom 2.99 + 0.07 + 2.13 = 5.19 m | 490 | 94.4 |
| right 8.40 m | 792 | 94.3 |

**Cross-check against 1985:** the Funda 8.40 m interior depth equals the drawing's 840 cm exactly, and the Funda
width (2.99 + 2.13 + partition ≈ 5.19 m) matches the drawing's 520 cm within 1 cm. So the Funda plan is reliable
at the scale level. Local positions (walls drawn by a draughtsman) have an estimated accuracy of ±5–10 cm.

## 3. Rooms (current situation)

| Room | Net area m² | Bounding w × d (m) | Ceiling (m) | Confidence |
|---|---|---|---|---|
| Living room (incl. former front kitchen, excl. fireplace/stair/hall) | 33.9 | 5.20 × 8.40 | 2.45 | 1985 + Funda |
| Hall (entree) | 4.7 | 2.12 × 2.61 | 2.45 | Funda |
| WC | 0.8 | 0.88 × 0.89 | 2.45 | Funda |
| Stair + under-stair cupboard | 2.2 | 0.92 × 2.38 | 2.45 | Funda |
| Kitchen + dining (extension) | 33.9 | 9.13 × 6.78 | 2.35 | Funda |
| Storage / berging (extension) | 10.4 | 2.46 × 5.07 | 2.35 | Funda |
| Cupboard = remainder of 1985 shed (L-shaped, room 06) | 3.4 | 2.02 × 3.03 | 2.12 | 1985 p19 + Funda (estimate); L-shape confirmed by the 1995 drawing |
| **Total net** | **90.4** | | | |
| Gross footprint incl. walls | ≈ 107.9 | | | |

The garden shed directly behind the cupboard (room 06 in the 1995 drawing, ≈2.0 × 3.0 m) belongs to the **neighbours at 106**
(owner, 2026-12-03). It is kept in `plan.json` → `neighbours` as context only and is not part of the rooms above.

Plausibility: the installer briefing gives the extension's flat roof as "~40 m²". Kitchen + dining (33.9) plus
storage (10.4) plus walls is ≈ 50 m², which fits if "~40" referred to the kitchen/dining roof only. **Verify.**

## 4. Extension (aanbouw, ~1995) — Funda-derived key dimensions

| Element | Value | Notes |
|---|---|---|
| Dining zone interior width (x 650 → 5180) | ≈ 4530 | Funda "4.49 m" |
| Dining zone depth (1985 rear wall face 8650 → rear glazing 10820) | ≈ 2170 | |
| Kitchen max depth (y 7674 → 14450) | ≈ 6.8 m | |
| Slanted left wall | ≈ 10° off the house axis, ≈ 12.4 m long (inner face), collinear for storage + kitchen | Funda outer chain 5.19 + 6.75 m |
| Storage front width | ≈ 1620 | Funda "1.61 m" |
| Fireplace / chimney breast | 668 × 1304, on the end wall at y 4070–5374 | structural/flue constraint |
| Openings in the original rear facade | 220–2600 and 3230–4830 (pier 2600–3230) | pier is probably structural |

## 4b. Extension drawing 1995 (blad 02, 1:100) — see `docs/knowledge/extension_documents.md`

Permit drawing by architektenburo Huub van der Zee (07/17-03-1995) for Tirol 102–110. It is scaled into plan coordinates by
`uv run python -m tirol.extension_drawing`: a homography on the 1985 house corners, check RMS 47 mm (max 78 mm). The extension
lies up to 6 m outside those corners, so expect 0.1–0.25 m error at the far rear-left. Confidence level `extension_drawing` ranks
below `funda_indicative` for positions and is used where Funda has nothing.

- **Confirmed:**
  - storage/kitchen partition (within 4–6 cm)
  - slanted wall at the storage front (3 cm)
  - L-shaped cupboard
  - faceted kitchen facade (solid corner, fixed glazing, double doors, steep glazed facet, corner pier)
  - dining glazing (fixed / double doors / fixed / solid)
  - cavity walls
- **Added:**
  - lichtstraat (`roof_features.RF_lichtstraat`, 0.84 m deep along the 1985 rear wall, twin-wall translucent sheets)
  - flat-roof build-up (Opstalan, Rc 2.5, roof edge +2.80)
  - Haco combination floor (Rc 2.5) on a foundation beam on piles
  - two downpipes (`drainage`)
  - the neighbours' (106) garden shed, canopy and downpipe, under `neighbours` as context
- **Conflicts with Funda (Funda kept):**
  - kitchen rear-left corner 0.26 m further out
  - kitchen doors/facets 0.35–0.4 m towards −x
  - dining rear face 0.13–0.19 m deeper
  - storage front 0.15 m further back
  - cupboard leg 0.43 m (model 0.69)

## 5. Discrepancies and open questions ("Funda klopt niet helemaal")

1. **Hall/partition position.** 1985: the old kitchen/hall partition is at y = 3265. Funda: the hall closes at
   y ≈ 2650–2700, and the stair cupboard has its door from the living room. Either the layout was changed or
   Funda is wrong. → measure.
2. **Wall thicknesses.** Funda draws the end wall at ≈ 0.37 m and the 1985 rear wall at ≈ 0.30 m. The drawing
   says 25 cm for the facades. The end wall thickness is unknown (assumed 371).
3. **Rear cupboard = remainder of the 1985 shed — RESOLVED in v0.2 (estimate).** The 1985 shed drawing (p19) puts each
   shed against the rear facade, straddling the party wall (~2.2 × 3.15 m outer). Its outer right side (x≈6430) and rear
   (y≈11807) match Funda exactly. The extension absorbed the left half into the dining room; what remains is an L-shape:
   a leg along the neighbour side (x 5405–6280) plus a ~0.69 m deep leg behind the dining room's solid rear wall
   (x 4260–5405). Funda missed that second leg. **The 1995 drawing confirms the L-shape** (leg ≈0.43 m). The 3.0 m deep garden
   shed directly behind it belongs to the neighbours at 106. → measure the leg depth and its left end.
4. **WC / meterkast / shaft — measured (owner, 2026-12-02); matches the 1985 arrangement.** WC 1.27 m (door → far wall) ×
   0.94 m, toilet sideways, door from the hall. Meterkast directly behind (≈0.355 m deep, door to hall). The block reaches
   1.435 m from the front wall in the hall. The 'thick wall' in the living room (41.7 cm × 1.15 m) is the pipe shaft plus the
   remainder of the 1985 's.k.' column (p16, manual p46). The real sizes are 12–19 cm larger than scaled from the 1985 drawing.
   An overhead ceiling koof (`F_wc_ceiling_koof`) comes out from the back wall of the WC (estimated 400 mm deep, 300 mm down
   from the 2.45 m ceiling; measure on site: M109, M110).
5. **Ceiling heights.** 2.45 m (house) vs 2.35 m (extension) per Funda. Check for a level difference in the floor
   (relevant for underfloor heating screed thickness).
6. **Load-bearing.** Assumed: party wall and end wall bear the floors. The pier in the 1985 rear wall and the
   lintels over its openings must be checked by a structural engineer before any change.
7. **1995 drawing vs Funda in the extension** (§4b): 0.15–0.4 m differences at the kitchen facade, the dining depth and the
   storage front. Probably scaling error from extrapolating, or design vs as-built. → site measurements D1 settle it.

## 6. Site measurements and open questions

- **How to measure:** [`docs/measurement_plan.md`](measurement_plan.md) — 114 tape readings (M01…) in walking order over 6 zones,
  priorities A (geometry) / B (details), each with the model's current value, why it matters and tips (diagonals/triangulation
  for the slanted wall and kitchen facets, floor-level step, L-shaped cupboard leg, optional LiDAR cross-check).
  Printable A4 sheets: [`docs/measurement_sheets/measurement_sheets.pdf`](measurement_sheets/measurement_sheets.pdf).
- **Entering readings:** fill `model/measurements.csv`, then `uv run tirol apply-measurements` (`--dry-run` first). It sets
  `confidence: measured_on_site`, records the IDs in `measured_by` / `source` / `meta.measurement_log`, and re-validates.
  Mapping ID → fields: [`docs/measurement_mapping.md`](measurement_mapping.md). Regenerate tables/sheets/mapping after
  changing plan.json or the registry: `uv run tirol measure-docs`.
- **Garden bearing (optional check):** `site.garden_azimuth_deg` = 78° is scaled from a photo of the 1:1000 site plan
  (±3°). If wanted, check with a phone compass along the party wall (looking into the garden, +y) or on a map, and
  update `site` in `plan.json` (`confidence: measured_on_site`).
- **Tracking open questions and answers:** [`validation_todo.md`](validation_todo.md) is the single tracker (Q&A log,
  open questions, which measurements are done). Tick items there after applying readings.
