# Commands

Run from the repo root. You edit `model/plan.json` (the current house) or a design option: `model/variants/<name>.json` (a recipe)
and the parts it picks in `model/parts/` (best through `tirol op`, [tools/ops.md](tools/ops.md)); everything else is generated into `derived/`. Only [uv](https://docs.astral.sh/uv/) is needed for the basics
(`brew install uv`).

## The four you actually use

```bash
uv run tirol all                       # after editing plan.json → look at derived/current/plan/plan.png
uv run tirol render-variant optie_2    # after editing a variant → look at derived/optie_2/plan/plan.png
uv run tirol apply-measurements        # after adding site measurements to model/measurements.csv
uv run tirol ci                        # before committing
```

That's it for day-to-day work. `uv run tirol --help` lists every other `tirol` command.

## 3D pictures (Blender, slow)

```bash
uv run python scripts/blender/run.py --variant optie_2 --only birdseye --angles 0
```

Pictures land in `derived/optie_2/views/neutral/`. Leave out `--only …` for all views (slower). Renders wait in a
queue shared with other sessions and are skipped when nothing changed (`--force` renders anyway).
Renders are not in git: every checkout shares them through the machine's render store, so a render another worktree
already made is copied in instead of rendered ([tools/render_store.md](tools/render_store.md)).
All flags: [tools/blender.md](tools/blender.md).

## Everything else (only when you need it)

| I want to… | Command | More |
|---|---|---|
| See what is up to date and what is behind (live page, http://localhost:8770) | `uv run tirol dashboard` (`--text` = in the terminal) | [tools/dashboard.md](tools/dashboard.md) |
| Get the renders other checkouts made (publishes your own first; hooks do it on checkout/merge) | `uv run tirol renders sync [<plan> …]` (`--dry-run`) | [tools/render_store.md](tools/render_store.md) |
| Which renders are current, behind, fetchable or unpublished | `uv run tirol renders status [<plan> …]` | [tools/render_store.md](tools/render_store.md) |
| Import existing renders into the store / prune it | `uv run tirol renders publish [<plan> …]` / `uv run tirol renders gc [--keep 3] [--dry-run]` | [tools/render_store.md](tools/render_store.md) |
| Check a variant without plan pictures | `uv run tirol check-variant <name>` | [design_workflow.md](design_workflow.md) |
| See a variant as a table (with the owning part) | `uv run tirol op show <name>` | [tools/ops.md](tools/ops.md) |
| Edit a variant by command (move, place, resize, walls, paint) | `uv run tirol op <command> <name> …` | [tools/ops.md](tools/ops.md) |
| Does it fit? (fits / does not fit / insufficient evidence) | `uv run tirol fit <op command …>` | [tools/ops.md](tools/ops.md#tirol-fit-does-it-fit) |
| Swap one part of an option (e.g. the shed) | `uv run tirol mix optie_2 --shed tall_cabinets` | [tools/ops.md](tools/ops.md) |
| Every version of one slot side by side | `uv run tirol compare-slot hall --on optie_3` | [tools/ops.md](tools/ops.md) |
| Refresh all variants | `uv run tirol variant-all` | |
| Cost range of a variant, or all side by side | `uv run tirol cost <name>` (`--all`, `--prices`) | [tools/cost.md](tools/cost.md) |
| Lighting & electrical plan of a variant (checks + sheet + DXF) | `uv run tirol lighting <name>` (`--all`) | [tools/lighting.md](tools/lighting.md) |
| Preview measurements before applying | `uv run tirol apply-measurements --dry-run` | [measurements.md](measurements.md) |
| Enter on-site measurements from your phone over Wi-Fi | `uv run tirol measure-app` (`--status` = terminal summary) | [tools/measure_app.md](tools/measure_app.md) |
| Print measurement sheets | `uv run tirol measure-docs` | [measurement_plan.md](measurement_plan.md) |
| Styled render | `… scripts/blender/run.py --variant <name> --style tirol_main` | [style_workflow.md](style_workflow.md) |
| Product registry check / per-variant products / more angles | `uv run tirol products [<name> \| angles <id> \| add-photo …]` | [tools/products.md](tools/products.md) |
| AI mood picture (**paid**, dry run unless `--yes`; structure-checked, `--model nb3` = Nano Banana 3) | `uv run tirol mood <name>` | [style_workflow.md](style_workflow.md) |
| Repair one area of a mood, or add a decor item (**paid**, dry run unless `--yes`) | `uv run tirol mood <name> --cam <cam> --fix "…"` / `--add "…"` `[--box x0,y0,x1,y1]` `[--ref photo]` | [style_workflow.md](style_workflow.md) |
| CAD drawings (LibreCAD/FreeCAD) | `uv run tirol cad --variant <name>` | [tools/cad.md](tools/cad.md) |
| Open in Pascal Editor | `uv run tirol pascal <name> --open` | [tools/pascal_editor.md](tools/pascal_editor.md) |
| Pull Pascal edits back as `tirol op` commands, paint included (dry run; `--apply` writes) | `uv run tirol pascal <name> --pull [--apply]` | [tools/pascal_editor.md](tools/pascal_editor.md#import-back---pull---apply-done-2026-12-07) |
| Pictures from the local Pascal editor at the Blender cameras (~2 s a view; `--open` pushes first) | `uv run --group shots tirol pascal <name> --shots [--only a,b]` | [tools/pascal_editor.md](tools/pascal_editor.md#pictures---shots) |
| Draw on a plan in the browser | `uv run python scripts/build_sketch_pad.py` | [tools/sketch_pad.md](tools/sketch_pad.md) |
| Rebuild our own furniture models for Pascal (Blender, no render) | `uv run python scripts/build_item_glbs.py [key ...]` | [tools/pascal_editor.md](tools/pascal_editor.md#own-furniture-models) |
| Download furniture models | `uv run python scripts/fetch_assets.py` | |
| Generate the cut-out wall-art set (seeded, same pixels every run) | `uv run python scripts/make_cutout_art.py` | [tools/decor.md](tools/decor.md) |
| Furniture catalog: each own model rendered next to its shop photos, sizes and shop link (Blender render: ask first) | `uv run python scripts/build_furniture_catalog.py [--no-render \| --force]` | [tools/furniture_catalog.md](tools/furniture_catalog.md) |

## Where output goes

```
derived/current/       the current house
derived/<variant>/     one folder per design option
  plan/plan.png          2D plan (start here)
  report.md              design checks (variants)
  lighting/              lighting & electrical plan: lighting.png, lighting.dxf, report.md
  views/neutral/         3D pictures
  views/pascal/          pictures from the local Pascal editor (`tirol pascal <name> --shots`)
```

## Decor trials
A board idea on top of an option, without changing it (reference: `docs/tools/decor_trials.md`):
```bash
uv run python scripts/blender/render_trial.py <name> [...] | --all [--check] [--engine eevee|cycles] [--samples N] [--resolution WxH]
```
