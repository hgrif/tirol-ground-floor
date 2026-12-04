---
name: blender-render
description: >-
  Build headless 3D Blender (.blend, .glb) models, 4-angle cut-away views,
  eye-level renders, and overview contact sheets for the base ground floor or
  design variants using scripts/blender/run.py. Use when regenerating 3D
  visuals or troubleshooting Blender renders.
---

# Blender 3D Build & Render Workflow

`model/plan.json` (plus `model/variants/<name>.json`) is the source of truth; `.blend`, `.glb`, and PNG renders are purely derived artifacts rebuilt from scratch on every run.

## Reference

- Full Blender pipeline, collections, cameras, and optional Blender MCP setup: [docs/tools/blender.md](../../../docs/tools/blender.md)
- Runner and scene builder: [scripts/blender/run.py](../../../scripts/blender/run.py), [scripts/blender/build_model.py](../../../scripts/blender/build_model.py)

## Commands

Run using `.venv/bin/python` (avoids macOS `uv` sandbox panic):

```bash
# Base ground floor (add --refresh to run `tirol all` first)
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py --refresh

# Single design variant (runs render-variant + Blender build + 4 angles + overview)
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py --variant <name>

# All design variants
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py --all-variants

# Faster/fallback options
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py --engine workbench
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py --angles 0 --no-render
```

## Outputs to verify

Always inspect the rendered images with `read_file` after a build:

- Base floor: `derived/current/views/neutral/overview.png`, `top_ortho.png`, `birdseye_cutaway.png`, `living_to_garden.png`, and `angles/*.png`
- Variant: `derived/<name>/views/neutral/overview.png`, `top_ortho.png`, `birdseye.png`, `eye_level.png`, and `angles/*.png`

Note: `.blend`/`.glb`/`.FCStd`/`.step` files in `derived/*/model/` and everything in `derived/*/_work/` are gitignored and regenerable at any time.
