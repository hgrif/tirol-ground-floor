# Parts, mixes and edit commands (`tirol parts` / `mix` / `compare-slot` / `op` / `fit`)

Plan and reasoning: [../pascal_plan.md](../pascal_plan.md) §2 and §2b. Code: `src/tirol/design/parts.py`
(composition), `src/tirol/mix.py`, `src/tirol/design/ops.py`, `src/tirol/design/fit.py`.

## Variants are recipes of parts

```
model/parts/slots.json                 slots in composition order, each with a zone (or none)
model/parts/<slot>/<part>.json         one choice for one slot (same change lists as a variant)
model/variants/<name>.json             a recipe: "parts": {slot: part}, optional "tweaks" (a delta applied last)
docs/variant_history/<name>.md         the long descriptions and assumptions that used to live in the variant
```

optie_1–3 are recipes; optie_4 is still one monolithic file — both formats load the same way.
`load_variant()` composes a recipe into the flat variant every exporter (Blender, Pascal, CAD, checks) already reads.

| Slot | Zone | What goes in it |
|---|---|---|
| `shed_structure` | old shed, exclusive, structural | X_right / X_dining_kast removal, pillars, insulated lining (engineer) |
| `shed` | old shed, exclusive | the shed's room and fit-out (`sitting_nook`, `tall_cabinets`, …) |
| `wc` | WC, exclusive | koof, toilet (`wall_hung_koof`, `original`) |
| `hall` | hall + stair, exclusive | hall walls, stair enclosure, hall door (`original`, `open_stair`, `extended`) |
| `storage` | berging (+ its cabinet strip) | storage partition, doors, cabinet fronts |
| `layout` | main floor, structural | room split of living / kitchen / dining, glass walls, openings |
| `kitchen`, `dining`, `living` | main floor | furniture and fittings |
| `decor` | main floor, optional | render dressing: wall art, curtains, plants (soft items only; [decor.md](decor.md)) |

**Rules when composing** (errors name both parts):
- an id is owned by one part: added, modified or removed by two parts → error;
- a part may refer to base-plan ids and its own; another part's ids only through `"requires": ["slot:part"]`
  (`"slot"` = any part of that slot). `"conflicts"` lists known bad pairs;
- a zoned slot keeps its new walls / rooms (±60 mm) and item centres inside its zone; main-floor parts may not put
  items in an *exclusive* zone (storage is not exclusive: its extent differs per option);
- the design checks always run on the composed plan, so cross-part problems show up in `report.md`.

```bash
uv run tirol parts [<slot>]                             # slots, parts, which variants use them
uv run tirol mix optie_2 --shed tall_cabinets           # derived/_mix/_mix_optie_2_shed-tall_cabinets/{report.md,plan/plan.png}
uv run tirol mix optie_2 --shed tall_cabinets --save optie_2b   # keep it as model/variants/optie_2b.json (draft)
uv run tirol compare-slot hall --on optie_3             # derived/_compare/slot_hall_on_optie_3.png
uv run tirol pascal --mix optie_2 --shed tall_cabinets --open    # push a mix to the local Pascal editor
```

Mixes (`_mix_…`) live in `derived/_mix/` (gitignored); `tirol check-variant` / `pascal` accept their names too.
Pascal nodes carry `metadata.tirol_part` ("slot/part") next to `tirol_id`, for the pull-back step.

## `tirol op`: edit a variant (the agent's way in)

Each command edits the file that **owns** the node, validates by composing + applying this variant *and every variant
that shares a changed part* (nothing is written if that fails), writes the JSON, re-runs the checks, prints the
findings that appeared / disappeared, and refreshes `derived/<variant>/geometry.json` + `report.md`.
`--dry-run` writes nothing; `--render` also redraws the 2D plan + DXF. Base-plan nodes go to the recipe's `tweaks`
unless `--part <slot>` names the part to take them.

| Command | Example |
|---|---|
| `show [items\|walls\|openings\|rooms]` | `tirol op show optie_2 items` — table with the owning part per node |
| `move-item` | `tirol op move-item optie_2 K_island --dy 100` (`--x/--y`, `--dx/--dy`, `--rot/--drot`, `--z0/--dz` = mounting height, stored as the item's `z0`, overriding the library's) |
| `place` | `tirol op place optie_2 armchair --x 1200 --y 4200 --rot 0` (slot by zone, then by category; `--w/--d/--h`, `--z0`, `--label`, `--color`, `--note`; wall_art: `--art colour_block/peach` = which artwork, from `assets/art/<set>/manifest.json`, made by `scripts/make_wall_art.py`) |
| `remove-item` | `tirol op remove-item optie_3 L_ottoman` |
| `add-appliance` | `tirol op add-appliance optie_1 K_island dishwasher --offset 350` |
| `move-appliance` | `tirol op move-appliance optie_2 K_run_sink sink --by 300` (`--offset`, `--remove`) |
| `resize-run` | `tirol op resize-run optie_2 K_run_sink --w 1800 --anchor left` (features follow the anchor) |
| `move-wall` | `tirol op move-wall optie_2 X_berging_kitchen_o2 --dy -200` |
| `add-wall` | `tirol op add-wall optie_3 --id W_x --path "1000,5000 2000,5000" --grow left` |
| `add-opening` / `move-opening` | `tirol op add-opening optie_3 --id O_x --wall W_x --kind door --x-range 1200,2000 --swing left:start` |
| `paint` | `tirol op paint optie_3 L_sofa "#336699"`; `tirol op paint optie_3 --style tirol_main walls "#eeeeee"` |
| `paint-wall` | accent colour on one face of a wall (variant `walls_paint`, Blender styled renders + Pascal): `tirol op paint-wall optie_2 G_hall "#737E4B" --room R_living_o2` (or `--side left\|right` of the path direction); `none` removes it |
| `fork` | `tirol op fork optie_1 optie_1b` (new draft recipe, same parts) |
| `fork-part` | `tirol op fork-part shed sitting_nook my_nook --in optie_1` (copy, and optie_1 uses the copy) |

Details:
- **Shared parts**: an edit to a part reaches every variant that uses it; the op says which. `fork-part … --in`
  first to keep a change local.
- **move-wall**: a base wall gets a `walls_modify` entry (new in the variant format). Openings in the wall keep their
  place along it; room corners on the wall's faces move with it; wall ends and room corners that sit on a *crossing*
  wall (e.g. the slanted `X_slant`) slide along that wall's face. Walls whose ends touched the old position are listed
  as joints to check — they are not moved.
- **Appliances** follow the shared kitchen model: modules at the same offset stack (oven + compact oven, hob over
  oven); a module the run layout would push more than 150 mm aside, or squeeze, is refused.
- **Base items** (the WC fontein) are copied into the target file with `items_remove` for the original.
- **paint** sets an item's `color`, or with `--style` a material colour in `model/styles/<style>.json` (shared by
  every variant rendered in that style).

## `tirol fit`: does it fit?

`tirol fit <op command …>` evaluates any op in memory (never writes); `tirol fit item <variant> <id>` judges an item
as it stands. Verdict + one next action; exit code 0 fits, 1 does not fit, 3 insufficient evidence.

- Margins are measured from the item's body and clearance zones to every wall within 300 mm.
- A wall's uncertainty follows its `confidence`: measured ±15, original drawing ±50, extension drawing ±75,
  Funda ±100, estimate ±200 mm. A wall a variant adds takes the worst base wall it stands against.
- A body within 15 mm of a wall **stands against it** (moves with it): its uncertainty is added to the gaps on the
  other sides instead of counting itself. Walls in `encloses` are skipped.
- **insufficient evidence** = a gap (or overlap) smaller than that uncertainty; the next action is the first
  unmeasured reading (M…) in the measurement registry that pins the wall down.

The check skills `.claude/skills/kitchen-fit`, `clearance-fit` and `place-appliance` wrap these commands.
