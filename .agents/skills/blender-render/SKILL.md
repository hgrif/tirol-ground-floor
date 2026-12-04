---
name: blender-render
description: >-
  Build headless 3D Blender (.blend, .glb) models, neutral cut-away views,
  styled architectural renders (--style), conditioning passes (--passes),
  Layer-2 AI mood renders, and overview/comparison sheets for the base ground
  floor or design variants using scripts/blender/run.py. Use when regenerating
  3D or styled visuals, or troubleshooting Blender renders.
---

# Blender 3D Build & Render Workflow

`model/plan.json` (plus `model/variants/<name>.json`) is the source of truth; `.blend`, `.glb`, and PNG renders are purely derived artifacts rebuilt from scratch on every run that is not skipped as unchanged (see rule 0).

## Reference

- Full Blender pipeline, collections, cameras, and optional Blender MCP setup: [docs/tools/blender.md](../../../docs/tools/blender.md)
- Style profiles, conditioning passes, and Layer-2 AI mood workflow: [docs/style_workflow.md](../../../docs/style_workflow.md), [src/tirol/style/mood.py](../../../src/tirol/style/mood.py)
- Runner and scene builder: [scripts/blender/run.py](../../../scripts/blender/run.py), [scripts/blender/build_model.py](../../../scripts/blender/build_model.py)

## Render Limits & Confirmation Rules (ALWAYS FOLLOW)

0. **Queue & skip:** `run.py` waits for a machine-wide render slot shared with Claude Code and all worktrees (`[queue] waiting … held by …` is normal; keep working, don't launch a parallel render) and skips jobs whose inputs match `views/<style>/render_inputs.json`. Pass `--force` only when you need a fresh `.blend`/render despite unchanged inputs (e.g. a worktree without `derived/*/model/model.blend`).

1. **Resolution & speed (`960×640` default):**
   - Blender defaults to **`960×640`** eye-level (`960×720` bird's-eye/orbit, `1440`px tall `top_ortho`) — ~44% fewer pixels than `1280×854` (~2× faster on Cycles CPU). Only pass `--resolution 1280x854` (or higher) when the user explicitly asks for high-res finals.
   - Use **EEVEE** for layout iteration and `--only <cam1>,<cam2>` when tweaking specific views. Omit `--passes` unless preparing for Layer-2 AI mood renders (when `--only` is passed, `--passes` only renders passes for those selected cameras).
2. **CAD is opt-in (confirm on full reruns):**
   - **Never run CAD** (`tirol cad`, LibreCAD, FreeCAD, or `tirol render-all` with `librecad`/`freecad`) unless the user explicitly asks for CAD.
   - Even when the user asks for a **"full rerun"** or **"rerender everything"**, **ask the user to confirm first** before running CAD (`tirol cad`).
3. **Stylized & Layer-2 AI mood renders are opt-in (confirm when > 1 day old):**
   - **Never run stylized Layer-1 (`--style ...`) or Layer-2 AI mood renders** unless the user explicitly asks for stylized/mood renders. Normal rerenders run 2D (`tirol render-variant`) + **neutral Blender only**.
   - **> 1 day staleness check:** During a rerender where the user did not mention styling, check freshness with `.venv/bin/tirol style-status <variant>`.
     - If `fresh` (≤ 24 h old): skip stylized renders silently.
     - If `stale` (> 24 h old) or `missing` on a full rerun: **still check/confirm with the user first** before running Layer-1 styled or Layer-2 mood renders (do not auto-regenerate).
   - **Quota discipline when styling IS requested/confirmed:**
     - Only render `tirol_main` unless the user names another style (`warm_minimal_playful`, `warm_oak_playful` are starter profiles).
     - Limit Layer-2 AI mood generation to the **4 hero shots** (`living_to_kitchen`, `living_front`, `dining_wide`, `dining_to_living`) of the target variant — never fan out across all variants at once without explicit confirmation (Pro image quota refreshes on a rolling 5-hour window, ~8–15 images/window).

## Style Profiles (`model/styles/`)

- `tirol_main` — **default / primary owner profile** (Pinterest boards in `data/inspiratie/` + real exterior photos in `data/tuin/`).
- `warm_minimal_playful`, `warm_oak_playful` — starter profiles (only render when explicitly requested).

**Priority order ONLY when the user explicitly requests (or confirms) stylized renders for `<variant>`:**

1. Export geometry & 2D once (`MPLCONFIGDIR=/tmp/matplotlib .venv/bin/tirol render-variant <name>`).
2. Run **styled Blender (`--style tirol_main --skip-export`)** at default `960×640` (add `--passes` only if Layer-2 mood renders are also requested/confirmed; use `--only living_to_kitchen,living_front,dining_wide,dining_to_living --passes` if only refreshing mood heroes).
3. If Layer-2 AI mood renders were explicitly requested/confirmed, generate `living_to_kitchen` + `living_front` + `dining_wide` + `dining_to_living` for `tirol_main` (no `*_compare.png` strips).
4. Refresh `derived/_compare/tirol_main*.png`. **Do not run `tirol cad` unless the user explicitly requested or confirmed CAD.**

## Commands

Run using `.venv/bin/python` (avoids macOS `uv` sandbox panic):

```bash
# Check whether stylized/mood renders are > 24h old before asking the user
.venv/bin/tirol style-status optie_1

# Base ground floor (default 960x640; add --refresh to run `tirol all` first)
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py --refresh

# Neutral single design variant (default for normal 3D rerenders: render-variant + neutral Blender at 960x640)
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py --variant optie_1

# Layer-1 styled variant (ONLY when requested/confirmed; EEVEE Metal ~20s at 960x640)
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py \
  --variant optie_1 --style tirol_main --skip-export

# Photorealistic Cycles styled render at 960x640 (CPU default; add --passes only for Layer-2 mood)
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py \
  --variant optie_1 --style tirol_main --engine cycles --samples 32 --skip-export

# Targeted hero shots + conditioning passes only (fast prep for the 4 Layer-2 mood hero shots)
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py \
  --variant optie_1 --style tirol_main --engine cycles --samples 32 \
  --only living_to_kitchen,living_front,dining_wide,dining_to_living --passes --skip-export

# Override resolution only when explicitly requested for high-res finals
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py \
  --variant optie_1 --style tirol_main --engine cycles --samples 48 --resolution 1280x854 --skip-export

# Faster/fallback options
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py --engine workbench
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py --angles 0 --no-render
```

## Layer-2 AI Mood Renders & Follow-ups (opt-in / confirm if > 1 day old)

- **Standard mood shots** (max 4 hero shots per round unless asked otherwise):
  - `tirol_main` (default): `living_to_kitchen` (rear garden), `living_front` (front street), `dining_wide` (dining table + slanted wall + storage door, from the garden doors) and `dining_to_living` (dining bay looking back past the kitchen island/peninsula into the living room)
  - `warm_minimal_playful` (only if explicitly requested): `living_to_kitchen`
- **Inputs per shot**:
  - Base geometry lock: `derived/<name>/views/<style>/eye/<cam>.png`
  - Prompt: `derived/<name>/_work/passes/<style>/<cam>/prompt.txt`
  - Style reference collages (`tirol_main`): `data/converted/inspiratie/tirol_main/ref_kitchen_dining.png` (rear/kitchen/dining) or `ref_living_play.png` (living/front)
  - Actual site exterior photos: `data/converted/tuin/{back_2,back}.png` (rear-facing) or `front.png` (front-facing)
- **Generator**: `uv run tirol mood <name> [--cam a,b] [--model flash|pro] [--size 1K|2K]` (dry run; `--yes` = paid
  Gemini call, refused above the `GEMINI_BUDGET_EUR` cap, default €20; `tirol mood --spend` = ledger). Default to
  `flash`; use `pro` only for keepers or when the user asks. Never pass `--yes` without the user's go-ahead.
- **Outputs**: save `derived/<name>/views/<style>/mood/<cam>_mood.png` (only that; no compare strip).
- **Cross-variant sheets**:
  - Update `derived/_compare/<style>.png` and `derived/_compare/<style>_mood.png` with `tirol.style.mood.compose_variant_grid(...)`.
  - Only run `.venv/bin/tirol cad --variant <name>` when CAD is explicitly requested or confirmed.

## Outputs to verify

Always inspect the rendered images with `read_file` after a build:

- Base floor: `derived/current/views/neutral/overview.png`, `top_ortho.png`, `birdseye_cutaway.png`, `living_to_garden.png`, and `angles/*.png`
- Variant (neutral): `derived/<name>/views/neutral/overview.png`, `top_ortho.png`, `birdseye.png`, `eye_level.png`, and `angles/*.png`
- Variant (styled): `derived/<name>/views/<style>/overview.png`, `birdseye.png`, `eye/*.png`, and `mood/*_mood.png`

Note: `.blend`/`.glb`/`.FCStd`/`.step` files in `derived/*/model/` and everything in `derived/*/_work/` are gitignored and regenerable at any time.
