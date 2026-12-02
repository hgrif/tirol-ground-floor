# Ground-floor measurements — Tirol 104 (v0.1, 2026-12-02)

Source of truth: [`model/plan.json`](../model/plan.json). This page explains where each number comes from.
Regenerate tables/plots with `uv run tirol all` → `model/derived/ground_floor_plan.png`.

![plan](../model/derived/ground_floor_plan.png)

## Coordinate system

- Units: **mm**. Origin = inside corner of the **front facade** and the **left (end) wall** of the original house
  (front-left corner of the living room).
- +x → right, towards the party wall/neighbour. +y → rear garden.
- The extension (≈1995) sits at negative x (left, on the slanted plot boundary) and at y > 8650 (rear).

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
| Cupboard = remainder of 1985 shed (L-shaped) | 3.4 | 2.02 × 3.03 | 2.12 | 1985 p19 + Funda (estimate) |
| **Total net** | **89.3** | | | |
| Gross footprint incl. walls | ≈ 107.8 | | | |

Plausibility: the installer briefing gives the extension's flat roof as "~40 m²". Kitchen + dining (33.9) plus
storage (10.4) plus walls is ≈ 50 m², which fits if "~40" referred to the kitchen/dining roof only. **Verify.**

## 4. Extension (aanbouw, ~1995) — Funda-derived key dimensions

| Element | Value | Notes |
|---|---|---|
| Dining zone interior width (x 650 → 5180) | ≈ 4530 | Funda "4.49 m" |
| Dining zone depth (old rear face 8650 → rear glazing 10820) | ≈ 2170 | |
| Kitchen max depth (y 7674 → 14450) | ≈ 6.8 m | |
| Slanted left wall | ≈ 10° off the house axis, ≈ 12.4 m long (inner face), collinear for storage + kitchen | Funda outer chain 5.19 + 6.75 m |
| Storage front width | ≈ 1620 | Funda "1.61 m" |
| Fireplace / chimney breast | 668 × 1304, on the end wall at y 4070–5374 | structural/flue constraint |
| Openings in the original rear facade | 220–2600 and 3230–4830 (pier 2600–3230) | pier is probably structural |

## 5. Discrepancies and open questions ("Funda klopt niet helemaal")

1. **Hall/partition position.** 1985: the old kitchen/hall partition is at y = 3265. Funda: the hall closes at
   y ≈ 2650–2700, and the stair cupboard has its door from the living room. Either the layout was changed or
   Funda is wrong. → measure.
2. **Wall thicknesses.** Funda draws the end wall at ≈ 0.37 m and the old rear facade at ≈ 0.30 m. The drawing
   says 25 cm for the facades. The end wall thickness is unknown (assumed 371).
3. **Rear cupboard = remainder of the 1985 shed — RESOLVED in v0.2 (estimate).** The 1985 shed drawing (p19) puts each
   shed against the rear facade, straddling the party wall (~2.2 × 3.15 m outer). Its outer right side (x≈6430) and rear
   (y≈11807) match Funda exactly. The extension absorbed the left half into the dining room; what remains is an L-shape:
   a leg along the neighbour side (x 5405–6280) plus a ~0.69 m deep leg behind the dining room's solid rear wall
   (x 4260–5405). Funda missed that second leg. → measure the leg depth and its left end.
4. **WC / meterkast / shaft — measured (owner, 2026-12-02); matches the 1985 arrangement.** WC 1.27 m (door → far wall) ×
   0.94 m, toilet sideways, door from the hall. Meterkast directly behind (≈0.355 m deep, door to hall). The block reaches
   1.435 m from the front wall in the hall. The 'thick wall' in the living room (41.7 cm × 1.15 m) is the pipe shaft plus the
   remainder of the 1985 's.k.' column (p16, manual p46). The real sizes are 12–19 cm larger than scaled from the 1985 drawing.
5. **Ceiling heights.** 2.45 m (house) vs 2.35 m (extension) per Funda. Check for a level difference in the floor
   (relevant for underfloor heating screed thickness).
6. **Load-bearing.** Assumed: party wall and end wall bear the floors. The pier in the old rear facade and the
   lintels over its openings must be checked by a structural engineer before any change.

## 6. Site-measurement checklist (laser, mm)

Priority A (defines the model):
- [ ] Living room inner width at front, middle and rear (expect 5200)
- [ ] Living room inner depth along both side walls (expect 8400)
- [ ] Old rear facade thickness, both openings (width, height) and pier width
- [ ] Dining zone: depth at left and right, width (expect ~2170 × 4530)
- [ ] Kitchen: depth along the slanted wall, the 3 rear glazing segments (lengths + angles; measure the diagonals!)
- [ ] Slanted wall: two offsets from a reference line parallel to the living room (at the storage front and the kitchen rear)
- [ ] Ceiling heights in the living room, dining and kitchen; floor level step between house and extension

Priority B:
- [ ] Hall: partition positions, door widths, front door
- [ ] Stair: start position, width, number of steps, cupboard
- [ ] Fireplace: width, depth, position
- [ ] Window sills/heights, radiator positions, sockets, meter cupboard, sewer/stack positions

Enter measured values in `plan.json` with `"confidence": "measured_on_site"`, then run `uv run tirol all`.
