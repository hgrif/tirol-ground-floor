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

`model/plan.json` (plus `model/variants/<name>.json`) is the source of truth; `.blend`, `.glb`, and PNG renders are purely derived artifacts rebuilt from scratch on every run.

## Reference

- Full Blender pipeline, collections, cameras, and optional Blender MCP setup: [docs/tools/blender.md](../../../docs/tools/blender.md)
- Style profiles, conditioning passes, and Layer-2 AI mood workflow: [docs/style_workflow.md](../../../docs/style_workflow.md), [src/tirol/style/mood.py](../../../src/tirol/style/mood.py)
- Runner and scene builder: [scripts/blender/run.py](../../../scripts/blender/run.py), [scripts/blender/build_model.py](../../../scripts/blender/build_model.py)

## Style Profiles (`model/styles/`)

- `tirol_main` — **default / primary owner profile** (Pinterest boards in `data/inspiratie/` + real exterior photos in `data/tuin/`).
- `warm_minimal_playful`, `warm_oak_playful` — starter profiles (only render when explicitly requested).

**Default rule:** Only render `tirol_main` unless the user explicitly specifies another style. When asked to "rerender `<variant>` including styling", follow this priority order so Blender + styled output lands first:

1. Export geometry & 2D once (`MPLCONFIGDIR=/tmp/matplotlib .venv/bin/tirol render-variant <name>`).
2. Run **styled Blender (`--style tirol_main --passes --skip-export`)** first (plus neutral Blender if needed) without CAD competing for CPU.
3. Run **Layer-2 AI mood renders** for `tirol_main` (and run `tirol cad --variant <name>` either last or in parallel with mood generation, since mood is API-bound while CAD uses local CPU).
4. Refresh `derived/_compare/tirol_main*.png` (and `.venv/bin/tirol build-web` if `site/` is used).

## Commands

Run using `.venv/bin/python` (avoids macOS `uv` sandbox panic):

```bash
# Base ground floor (add --refresh to run `tirol all` first)
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py --refresh

# Neutral single design variant (runs render-variant + Blender build + 4 angles + overview)
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py --variant optie_1

# Layer-1 styled variant + clay/depth/edges passes + prompt.txt (EEVEE Metal ~35s; add --skip-export if geometry.json is already fresh)
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py \
  --variant optie_1 --style tirol_main --passes --skip-export

# Photorealistic Cycles styled render (CPU default — Metal headless can stall in Blender 5.3)
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py \
  --variant optie_1 --style tirol_main --engine cycles --samples 48 --passes --skip-export

# Iterate on specific shots only
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py \
  --variant optie_1 --style tirol_main --only eye/living_to_kitchen,birdseye --skip-export

# All design variants + side-by-side comparison matrix (derived/_compare/<style>.png)
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py \
  --all-variants --style tirol_main --passes --compare --workers 2

# Faster/fallback options
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py --engine workbench
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py --angles 0 --no-render
```

## Layer-2 AI Mood Renders & Follow-ups

- **Standard mood shots**:
  - `tirol_main` (default): `living_to_kitchen` (rear garden) and `living_front` (front street)
  - `warm_minimal_playful` (only if requested): `living_to_kitchen`
- **Inputs per shot**:
  - Base geometry lock: `derived/<name>/views/<style>/eye/<cam>.png`
  - Prompt: `derived/<name>/_work/passes/<style>/<cam>/prompt.txt`
  - Style reference collages (`tirol_main`): `data/converted/inspiratie/tirol_main/ref_kitchen_dining.png` (rear/kitchen/dining) or `ref_living_play.png` (living/front)
  - Actual site exterior photos: `data/converted/tuin/{back_2,back}.png` (rear-facing) or `front.png` (front-facing)
- **Outputs**: save `derived/<name>/views/<style>/mood/<cam>_mood.png`, then build `<cam>_compare.png` with `tirol.style.mood.compose_comparison_strip(...)`.
- **Cross-variant sheets & web viewer**:
  - Update `derived/_compare/<style>.png` and `derived/_compare/<style>_mood.png` with `tirol.style.mood.compose_variant_grid(...)`.
  - If CAD or the local web showcase (`site/`) should reflect the update: `.venv/bin/tirol cad --variant <name>` and `.venv/bin/tirol build-web`.

## Outputs to verify

Always inspect the rendered images with `read_file` after a build:

- Base floor: `derived/current/views/neutral/overview.png`, `top_ortho.png`, `birdseye_cutaway.png`, `living_to_garden.png`, and `angles/*.png`
- Variant (neutral): `derived/<name>/views/neutral/overview.png`, `top_ortho.png`, `birdseye.png`, `eye_level.png`, and `angles/*.png`
- Variant (styled): `derived/<name>/views/<style>/overview.png`, `birdseye.png`, `eye/*.png`, and `mood/*_compare.png`

Note: `.blend`/`.glb`/`.FCStd`/`.step` files in `derived/*/model/` and everything in `derived/*/_work/` are gitignored and regenerable at any time.
