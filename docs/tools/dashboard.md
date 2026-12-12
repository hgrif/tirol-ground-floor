# Dashboard: what is up to date?

```bash
uv run tirol dashboard          # opens http://localhost:8770; Ctrl+C stops it
uv run tirol dashboard --text   # the same answer in the terminal
```

A local page with one row per design (current house, every `model/variants/*.json`) and the published claude.ai pages.
The status is computed again on every load, when you return to the tab, and every two minutes while it is visible, so
the page itself cannot go stale. It only reads: it never renders, builds or publishes. "Copy for Claude" copies the
request plus the commands; renders, paid moods and republishing still need the owner's OK (`CLAUDE.md`, render rule).
It reports on the checkout it runs in (`--root <path>` for another one); 3D models are gitignored, so run it in the main one.

| State | Meaning |
|---|---|
| Up to date | made from exactly today's inputs |
| Old look | the design is the same, but Blender scripts, furniture, textures, style or (moods) the base render changed |
| Behind | shows an older design |
| Missing / Check fails | file not there / `tirol check-derived` reports an error |
| Unknown | no record of what it was made from |

## How each column is judged (`src/tirol/dashboard/status.py`)

- **Checks + 2D plan**: `tirol check-derived`, plus `plan.png` against the geometry (lamps and cameras are ignored).
- **Plan view, bird's-eye, eye-level** (`tirol_main`): per camera. Up to date when a `render_inputs.json` stamp covering
  that camera matches the current inputs; otherwise `geometry.json` in the commit that last wrote the picture is compared
  with today's, only for what the picture can show (another camera that moved does not count).
  Click a status for the pictures and what changed since, e.g. "2 walls (height)": decide there if a re-render is worth it.
- **AI mood pictures**: the same commit comparison, plus: did the base render change since?
- **3D model**: `run.py --glb` writes `model/model_<style>.inputs.json` next to the `.glb` (gitignored, like the model). Without
  that record the plan at the time of the build is compared: changed = behind, the same = unknown.
- **Online 3D viewer**: `tirol share-view-status`; never better than the 3D model it was made from.
- **Mood gallery, sketch pad, furniture catalog**: did their sources change since the commit in `docs/tools/published.json`?

Other render styles are listed separately: they are not refreshed after changes (owner 2026-12-08).

## After publishing a page

Commit its sources, publish, then `uv run tirol dashboard --mark-published <mood_gallery|sketch_pad|furniture_catalog> <version>`
and commit `docs/tools/published.json`. The 3D viewer keeps its own record: `tirol share-view-status --mark-published`.

## Limits

- The dashboard cannot look at claude.ai: a publish that was not recorded still shows as behind.
- Pictures without a stamp are dated by their commit. One made just before a design change but committed after it can
  look newer than it is.
- "Changed sources" of a page means files changed, not that the difference is visible.
- Discussion sheets, CAD drawings, Pascal scenes and decor trials are not tracked.
