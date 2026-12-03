# Owner's sketches — design intent (roadmap step 3)

Sources: `data/schetsen/optie_1.jpg`, `optie_2.jpg`, `optie_3.heic`, `optie_4.heic` (raw, never modify);
auto-oriented JPGs in `data/converted/schetsen/`. Options I–III are labelled "Optie I/II/III — Begane grond — schaal ca. 1:100",
drawn on tracing paper over a tape measure. Option IV is an unlabelled freehand sketch on pink paper.

**Use:** these sketches give *intent* (what goes where, which walls go), not dimensions. Every size in a variant comes
from `model/plan.json` and the furniture library (CLAUDE.md core principle). Readings marked *(?)* are my interpretation
and need the owner to confirm (see §6).

## 1. Orientation and notation (options I–III)
- Same orientation as the `plan.json` render: street/front facade at the bottom, garden at the top, extension with the
  slanted wall on the left, party wall on the right. Front door ▲ at bottom right (current hall).
- Solid line = wall that stays or is new. Dotted / dash-dot line = removed wall, open boundary or glazing.
  Dash-dot with small ticks across the old rear facade *(?)* = wall removed, beam/lintel above.
- Furniture is drawn: oval dining table + chairs, L/U sofa, armchair, round rug/plant, bar stools at counters.
- Kitchen symbols *(?)*: box with **X** = tall cabinet / built-in appliance column; **∷** = hob; **⊓/⊐ with a tap** = sink;
  **|||** ticks in a strip = shelving/cabinet fronts.

## 2. Common to options I–III
| Element | Sketch intent |
|---|---|
| Old rear facade (y ≈ 8400, pier x 2600–3230) | Removed over (almost) the full width: living room, kitchen and dining become one space. **Structural engineer** (step 4). |
| Extension rear (angled glazing) | Kept as the glazed rear; dining table in the rear-left corner of the extension, facing the garden. |
| Old shed / cupboard (right rear) | Becomes part of the kitchen; its wall towards the kitchen is opened. |
| Living room (front-left of the house) | Large sofa (L or U) against the end wall (x = 0), facing into the room; living stays at the street side. |
| Stair | Existing stair kept (party-wall side, y ≈ 2700–5100). |
| WC + meterkast | Kept at the front, next to the hall (≈ current position: WC x 2600–4000); thick wall stub on its left. |
| Hall | Hall wall towards the living room (x ≈ 3000) shown dotted / with a sliding door or wardrobe strip *(?)*; hall becomes more open to the living room. |
| Ground-floor bathroom (budgeted) | **Not shown** in I–III. |

## 3. Per option
### Option I
- Kitchen island **parallel** to the old rear facade, in the extension just behind it (≈ y 9400–10000, x ≈ 0–4400), hob + sink
  on it, 2 stools on the living-room side, tall end blocks.
- Old shed: two **|||** cabinet strips along its rear wall + a tall unit/fridge column along its party-wall side.
- Column of **X** tall cabinets along the slanted wall, just garden-side of the storage partition (y ≈ 7600–8900).
- Storage (extension front) **kept** as a closed room; wall to the living room stays; front side dash-dot = door/opening
  to the side path *(?)*; partition to the kitchen mostly dotted *(?)*.
- Party-wall side between stair and old rear facade: small **desk with chair** (≈ y 6000–7200).
- Living: L-sofa + armchair + round rug.

### Option II
- Kitchen island **perpendicular** to the rear facade (along y, ≈ x 2700–3300, y 8600–10800), hob at the house end, 2 stools.
- Old shed becomes a **walk-in pantry** (U of shelves, open towards the kitchen).
- **Kitchen run along the party wall** from the shed down into the house (≈ y 5500–8400): hob/oven, 2 × X tall units,
  sink *(?)*, ending at the stair.
- Storage partition moved/rebuilt as a **cabinet wall** (3 compartments) facing the kitchen; **new door from the living room
  into the storage** through the end wall (x = 0, ≈ y 6500–7300) → **end-wall opening, structural engineer**.
- Living: L-sofa on a large rug; 8-seat dining table + round plant/side table in the far corner.

### Option III
- Long **peninsula counter** from the shed westwards (≈ x 700–5200, y 9400–10000), 2 stools on the house side.
- Old shed: small technical/utility corner *(?)* (box with a symbol) + **X X** tall-unit column on its kitchen side,
  forming an L with the peninsula.
- Storage: cabinet strip (2 compartments) towards the kitchen like II, but **second entrance ▲ at the storage front**
  (from the side path): storage becomes entrance/mudroom/bike storage *(?)*.
- Party-wall side between stair and old rear facade: **desk with chair** (like I).
- Living: **U-sofa** in the front-left; round rug in front of the desk.

### Option IV (freehand, rotated)
Rotated ~90° clockwise relative to I–III *(?)*: street on the left, garden on the right, extension along the top, party wall
at the bottom. Reading with low confidence:
- **Living moves to the rear** of the house (L-sofa in the garden-side half), with a long **kitchen run against the slanted
  extension wall** and an island/bench on the line of the old rear facade; round dining table (6 seats) in the far
  extension corner; a curved walking route from living to table.
- **Front half split in two** by a cabinet wall (with **|||** fronts): one room with a large rectangle + chair (bed or desk:
  **study / guest room / bedroom** *(?)*), and the other with the stair.
- Storage at the front of the extension drawn dash-dot (removed / merged *(?)*).
- This is the only option that may make room for a **ground-floor bedroom/bathroom**. Needs the owner's explanation before
  it can be modelled.

## 4. Comparison
| | I | II | III | IV |
|---|---|---|---|---|
| Kitchen | island ∥ rear facade | island ⟂ + party-wall run | peninsula from shed | run on slanted wall |
| Old shed | cabinets + tall unit | walk-in pantry | tall units + utility | ? |
| Storage | kept, closed | cabinets + door from living | cabinets + own front door | removed? |
| End-wall opening | no | **yes** | no | ? |
| Old rear facade removed | yes | yes | yes | yes |
| Desk | party wall | — | party wall | front room |
| Living position | front | front | front | **rear** |

## 5. Implications for step 3 (variant checks)
- All options: wide opening in the old rear facade → engineer question (pier x 2600–3230, lintels).
- Option II: kitchen run on the party wall → check walkway between run and island (≥ 900–1000 mm) and between run and stair;
  water/drain path to the soil stack.
- Option I/III: island/peninsula ≈ 4.4–4.5 m long → check walkway to the old-rear-facade line and to the dining zone.
- Option III: second entrance → check the storage front opening against the extension drawings (step 2) and permits.
- Underfloor heating: counters/islands fixed to the floor need pipe-free zones.

## 6. Questions for the owner
1. Meaning of **X**, **∷**, **|||** and **‡** in the kitchen runs (tall unit? hob? shelves? sink?).
2. Old rear facade: fully removed, or keep the pier (x 2600–3230)?
3. Hall: is the x ≈ 3000 hall wall removed, replaced by a sliding door, or a wardrobe?
4. Option I storage: what happens at its front (door to the side path?) and towards the kitchen?
5. Option III: is the ▲ at the storage front a new front entrance?
6. Option IV: orientation correct? Is the front room a bedroom (with the budgeted bathroom), a study, or a guest room?
7. Where does the budgeted ground-floor bathroom go in options I–III, or is it dropped?
