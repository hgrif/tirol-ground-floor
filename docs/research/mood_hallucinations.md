# AI mood hallucinations: catalogue, causes and fixes (2026-12-10)

Question from the owner: all 15 tirol_main moods (`optie_1–5` × `backroom_to_street`, `living_to_kitchen`,
`dining_to_living`) pass the structure judge, but they still show things that are not in the Blender base. Why, and
how can we cut that down cheaply? Study budget: €1.00 of Gemini spend. **Spent: €0.845** (ledger €9.90 → €10.745):
21 judge calls (€0.12) and 7 NB3 2K images (€0.69, €0.09–0.12 each).

## 1. Catalogue (by eye, base vs published mood)

Severity: **bad** = invented furniture/built-ins/structure that changes how the design reads; **medium** = invented
lamps/art/decor or a clear colour swap; **mild** = small decor, exterior. "Old judge" = the published `.check.json`
(all pass). "Strict judge" = the first version of the new judge (§3, fix 5) run on the same published image; its
additions are listed, its extra false alarms (skirting, switches, taps, spots) are left out here. "Gen" = the model that actually
made the published image, from the spend ledger (call time vs file time).

| mood | gen | invented / changed (where) | kind | sev. | strict judge |
|---|---|---|---|---|---|
| optie_1 backroom_to_street | Pro | 6-frame gallery wall + 2 sconces (left wall), frames by the window, throw; shelf alcove → staircase (left); door glass → reeded white door | wall art, lighting, structure | bad | fail (gallery, sconces) |
| optie_1 living_to_kitchen | ? | pendant + plant (left), wide skylight; tall units right are real (plan: built-in cabinets, base renders them as wall) | lighting, plant | medium | fail (pendant, plant) |
| optie_1 dining_to_living | NB3 | blue lacquer table → oak; 2 pendants; table styling | colour, lighting | medium | fail (pendants) |
| optie_2 backroom_to_street | NB3 | shelf alcove → staircase; trailing plant dropped (panels kept) | structure | medium | only false alarms |
| optie_2 living_to_kitchen | Pro | Togo-style lounge chair in the empty dining bay, 2 pendants + sconce, 3 framed pictures, open shelf, plants, flowers; sliding doors → French doors; travertine backsplash | furniture, lighting, wall art, window | **bad** | fail |
| optie_2 dining_to_living | ? | bistro table + chair in the courtyard, table styling (the wardrobe wall on the right is real: PAX in plan) | exterior, decor | mild | fail (sofa = in plan, false alarm) |
| optie_3 backroom_to_street | Pro | olive accent wall + TV console (back wall), shelf alcove → staircase | furniture, paint, structure | bad | fail (console, accent wall) |
| optie_3 living_to_kitchen | Pro | wider skylights, otherwise faithful | — | ok | only false alarms; refined: **pass** |
| optie_3 dining_to_living | ? | blue table → oak | colour | mild | only false alarms; refined: **pass** |
| optie_4 backroom_to_street | NB3 | shelf alcove → staircase | structure | mild | only false alarms; refined: **pass** (misses the stairs) |
| optie_4 living_to_kitchen | Pro | counter with sink/tap filled into the gap left of the pier; extra terrace set outside | built-in | medium | fail (peninsula) |
| optie_4 dining_to_living | NB3 | **round dining table + 2 chairs** (right foreground), side table, TV on the back wall | furniture | **bad** | fail (table, chairs, TV) |
| optie_5 backroom_to_street | Pro | brown sofa → dusty-rose; glass door → solid door | colour, door | medium | only a false alarm (glow) |
| optie_5 living_to_kitchen | Pro | rectangular oak table → oval table on blue legs, other chairs, large painting (left), pendant, vases | furniture, wall art, lighting | **bad** | fail (art, pendant) |
| optie_5 dining_to_living | Pro | pendant, floor lamp; front window/door glass shows the garden | lighting | medium | fail (pendant, floor lamp) |

Patterns:
- **Walls and ceilings that are empty in the base get decorated**: gallery walls (3×), pendants (8 moods), sconces,
  plants, accent paint. Nearly every published mood has some; they are exactly the items the style prose asks for.
- **The shelf alcove in `backroom_to_street` becomes a staircase in all 5 options** (white shelving reads as treads).
- **Furniture invented where a product photo or the prompt announces it** (optie_4 round table, optie_2 Togo chair,
  optie_5 oval table + painting = the scene of the organic-table product photo).
- **Furniture colour pulled towards the style prose**: tables to oak (“honey oak dining table”), sofa to dusty rose.
- Some "hallucinations" are the base's fault: built-in cabinets that Blender renders as flat wall (optie_1
  living_to_kitchen, optie_2 dining_to_living) are drawn as cabinets, correctly.

## 2. Causes (verified)

1. **Stale outputs (the biggest one): 10 of the 15 published moods were made by Gemini 3 Pro at 15:59–16:25**, before
   the NB3 + edges-pass + judge pipeline existed, and were only *judged* later with `--check-only`. The ledger shows it
   (`gemini-3-pro-image`, 3.5–5k prompt tokens, i.e. no edges pass) and the file times match. Ablation: the *old*
   prompt with NB3 and a fresh edges pass already removes most invented objects in optie_2 living_to_kitchen
   (figure 6, middle).
2. **The edges pass was silently skipped** whenever any Blender run had rewritten `geometry.json` after the pass
   (mtime check). The dry run printed a note, the paid run went ahead anyway. None of the published views had a
   current pass in the main checkout.
3. **The prompt asks for decor.** The style prose lists *“colourful framed gallery wall art, warm ochre ceramics and
   desk-nook accents, sculptural warm-glow pendant lamps, and lush indoor plants”*, the motifs line adds “colourful
   framed gallery wall … sculptural pendants”, the lighting line asks for “pendant and accent lighting” and an
   “overhead lichtstraat”, and the negative prompt says to avoid “sterile minimalism” and an “all-beige hotel look”
   (= please add colour and things). The reference board (`ref_kitchen_dining.png`) is nine photos full of pendants,
   open shelves, gallery walls and plants; “only for colours” does not stop the copying.
4. **The visibility check had no vertical framing.** For optie_4 dining_to_living the round table stands under the
   camera (600 mm away, below the frame), but the plan-view check called it visible, so the prompt listed it and the
   chair photo was captioned “the chairs around the Round dining table D140”; NB3 drew a table.
5. **Product photos carry their scene** (the organic-table photo has a large painting, a pendant and a banquette) and
   photos of hidden items (optie_2 Plump armchair behind the island) were sent as if prominent.
6. **The garden text leaks indoors**: “small round bistro table and terracotta-red wire patio chairs” ended up in the
   optie_2/optie_4 courtyard and dining bay views.
7. **The judge was told to ignore it**: “IGNORE … plants, art, lamps, rugs, small decor, and the exact model of loose
   furniture”, and it checks built-ins only in the kitchen. So everything above passed.

Not causes: 2K size (the strict 2K images are clean), the site photo (front.avif) as such.

## 3. Fixes (all free at run time; in `src/tirol/style/`)

1. **Strict prompt, now the default** (`build_mood_prompt(..., strict=True, visible=...)`, `tirol mood --loose` for
   the old one): decor and loose-furniture clauses are dropped from the style prose (`strip_decor`), no motifs line,
   materials only for fixed finishes, no “minimalism / hotel look” negatives, a lighting line without pendants and
   skylights, a **closed inventory** of the plan items the camera sees, and a final binding **NOTHING ADDED** block.
   No reference boards. The garden text is left out of `dining_to_living` (it only glimpses the courtyard).
2. **Product photos**: “copy only the product itself, never the room, art, lamps … around it; where image 1 shows
   only part of it, or none, show only that part”.
3. **Visibility with vertical framing** (`visibility.in_vertical_frame`: camera height and pitch from the target
   height, item z0..z0+h). optie_4 dining_to_living no longer “sees” the round table.
4. **Paid runs stop without a current edges pass** (exit 4 with the Blender command; `--no-passes` to override).
5. **Strict judge** (`judge.judge_prompt`): also lists objects *added* in image 2 (region by region, with a `kind`)
   and gets the plan items in view (so faint built-ins are not additions). It fails on added furniture, built-ins,
   lighting, wall art, plants or structure; accessories do not count. Calibration: the first version, run on all 15
   published moods, found every invented item of the catalogue (except the stairs) but also failed all 15 on
   skirting boards, switches, taps and spots; with those excluded, a re-run on 4 moods passes the three clean ones
   (optie_3 living_to_kitchen, optie_3 dining_to_living, optie_4 backroom_to_street) and still fails optie_1
   backroom_to_street on its gallery wall and sconces. Not re-run on all 15 (budget). Blind spot: the
   alcove-to-stairs swap. It still fails on skylight strips and backsplashes, which may be stricter than the owner
   wants. ~€0.006 per check (was €0.005).
6. **Free local diff map** (`tirol mood <v> --cam … --diff`, `tirol.style.diffmask`): edges of the mood far from any
   base edge, clustered and boxed, garden/sky ignored → `_work/mood_diff/<style>/<cam>.jpg`. Ranks the worst moods
   first (optie_4 dining_to_living 17.8 % flagged area, optie_2 living_to_kitchen 12.5 %, optie_5 living_to_kitchen
   10.4 %; cleanest 1.7–2.3 %); misses low-contrast changes (accent paint) and thin ones (door seams). Triage, not a gate.
7. **Honest cost estimate**: NB3 2K produced 2.6–4.3k output tokens (€0.09–0.15); the estimate now assumes 4.5k
   (€0.16 per image) so the budget guard cannot be overrun.

## 4. Results (NB3 2K, edges pass, strict prompt, one attempt each)

| view | before | after (strict) | judge | cost |
|---|---|---|---|---|
| optie_1 backroom_to_street | gallery wall, sconces, other door | plain walls, the real door; alcove still hints at stairs | pass | €0.106 |
| optie_2 living_to_kitchen | chair, pendants, art, plants, French doors | none of those; travertine backsplash and skylight strip remain | fail (backsplash, skylight) | €0.099 |
| optie_3 backroom_to_street | accent wall, TV console | gone; alcove still stairs | pass | €0.102 |
| optie_4 dining_to_living | round table + chairs, TV | gone (attempt 1 still had a bistro set in the courtyard → garden text dropped; attempt 2 clean) | pass | €0.096 + €0.126 |
| optie_5 living_to_kitchen | oval blue table, painting, pendant | the real rectangular oak table; glass partition frame turned dark steel (prompt says “stalen pui”, base is white) | fail (skylight) | €0.103 |
| ablation optie_2 living_to_kitchen, old prompt + edges | | most additions gone too, backsplash remains | fail (skylight) | €0.103 |

**Replaced in `derived/`** (clearly better than before, with their strict `.check.json`, two of which record a
failed strict check for the minor leftovers): optie_1 backroom_to_street, optie_2 living_to_kitchen, optie_3
backroom_to_street, optie_4 dining_to_living, optie_5 living_to_kitchen.

Figures (`docs/figures/mood_hallucinations/`): base | before | after for each replaced view, the ablation, and a
diff-map example.

![optie_2 living_to_kitchen](../figures/mood_hallucinations/optie_2_living_to_kitchen.jpg)
![optie_4 dining_to_living](../figures/mood_hallucinations/optie_4_dining_to_living.jpg)
![optie_1 backroom_to_street](../figures/mood_hallucinations/optie_1_backroom_to_street.jpg)
![optie_5 living_to_kitchen](../figures/mood_hallucinations/optie_5_living_to_kitchen.jpg)
![optie_3 backroom_to_street](../figures/mood_hallucinations/optie_3_backroom_to_street.jpg)
![ablation](../figures/mood_hallucinations/ablation_optie_2_living_to_kitchen.jpg)
![diff map](../figures/mood_hallucinations/diffmask_example_optie_2_living_to_kitchen.jpg)

## 5. Recommendation

1. **Regenerate the other Pro-era moods** with the new defaults (render their edges passes first, free):
   optie_1 living_to_kitchen?, optie_2 dining_to_living?, optie_3 living_to_kitchen, optie_3 dining_to_living?,
   optie_4 living_to_kitchen, optie_5 backroom_to_street, optie_5 dining_to_living (+ re-check the NB3 ones with the
   strict judge: optie_1 dining_to_living, optie_2 backroom_to_street, optie_4 backroom_to_street). About €0.12
   each incl. check, ≈ €1.2 for all 10. `?` = the ledger cannot tell Pro from NB3 for that file.
2. Before generating, run `tirol mood <v> --cam … --diff` on the result (free) and look at the boxes.
3. Fix the style data, not only the prompt: the prose still says “Versailles parquet 60 x 60” while the floor is
   kubus, and `has_glass_walls` says “dark-steel” while the Blender frames are white. Pick one and make both agree.
4. Open question for the owner: is the `backroom_to_street` alcove shelving or the under-stair space? All 5 moods
   read it as stairs, even with the strict prompt. If it is shelving, give the Blender shelves darker edges or
   items on them; if it is the stair, the moods are right.
