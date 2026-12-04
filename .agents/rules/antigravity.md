---
trigger: always_on
---

# Antigravity runtime conventions for Tirol 104

The shared project rules live in `AGENTS.md` (symlinked to `CLAUDE.md`). Apply these Antigravity-specific conventions on top:

## Running commands in the sandbox

- Plain `uv run ...` panics on macOS inside the offline sandbox (`system-configuration` / `SCDynamicStore`). Run the project's virtual environment binaries directly — `.venv/bin/tirol`, `.venv/bin/pytest`, `.venv/bin/python` — or pass `uv run --offline --no-sync ...`.
- Prefix Matplotlib-heavy runs (plan rendering, measurement sheets, tests) with `MPLCONFIGDIR=/tmp/matplotlib` so Matplotlib does not rebuild its font cache into a fresh temp directory on every invocation.
- `blender` (5.3.0), `magick`, and `tesseract` are installed locally and work directly inside the sandbox.

## Worktrees and subagents

- Follow the project's worktree + subagent rule using Antigravity's native primitives:
  - Use `invoke_subagent(..., Workspace="share")` (isolated working copy sharing `.git`, equivalent to a git worktree) or explicit `git worktree` branches instead of editing directly on `main` for feature/variant/measurement work, then merge back to `main` once validated.
  - Fan out independent work (document transcription, Blender renders, context summaries, variant checks) to parallel subagents (`research` for read-only analysis, `self` for edits/builds).

## Render defaults & limits

- **Shared render queue:** all Blender runs (yours, Claude's, every worktree) go through `scripts/blender/run.py`, which waits for a machine-wide slot (lock files in `<git common dir>/tirol-render/`, `TIROL_RENDER_SLOTS`, default 1) and skips renders whose inputs are unchanged (`render_inputs.json` stamp; `--force` overrides). Always launch Blender via `run.py`, never the `blender` binary directly. If the sandbox cannot write the lock dir, set `TIROL_RENDER_LOCK_DIR` to a writable shared path rather than disabling the queue. Follow the "Renders are shared and queued" rule in `AGENTS.md` (2D first, narrow `--only` renders in worktrees, full refresh once on `main`).

- **Blender resolution:** default is `960×640` eye-level (`960×720` bird's-eye/orbit). Only pass `--resolution 1280x854` (or higher) when explicitly requested.
- **CAD is opt-in:** do **not** run `tirol cad` (LibreCAD / FreeCAD) or CAD backends in `tirol render-all` unless explicitly asked. Even on a "full rerun", confirm with the user first before running CAD.
- **Stylized & AI mood renders are opt-in:** do **not** run Layer-1 styled (`--style`) or Layer-2 AI mood renders unless explicitly asked. If existing stylized renders are > 24 h old (check with `.venv/bin/tirol style-status <variant>`), confirm with the user before regenerating. Limit Layer-2 AI mood runs to the 4 hero shots (`living_to_kitchen`, `living_front`, `dining_wide`, `dining_to_living`) of the target variant.

## Visual verification

- After changing `model/plan.json` or any `model/variants/*.json`, always inspect the generated 2D PNGs (`derived/current/plan/plan.png`, `derived/<name>/plan/plan.png`) and Blender renders with `read_file` rather than assuming geometry is right from numbers alone.
