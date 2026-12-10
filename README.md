# Tirol 104 — ground floor

Data-first model of the ground floor of Tirol 104 (Utrecht) for redesign and furnishing.

- **Roadmap:** [docs/roadmap.md](docs/roadmap.md)
- **Measurements & open questions:** [docs/measurements.md](docs/measurements.md)
- **Source of truth:** [model/plan.json](model/plan.json) → `uv run tirol all`
- **Knowledge:** [docs/knowledge/](docs/knowledge/) · **Sources:** [docs/sources/](docs/sources/)
- **Agent instructions:** [CLAUDE.md](CLAUDE.md) (symlinked as [AGENTS.md](AGENTS.md); Antigravity rules & skills in [.agents/](.agents/))

## Artifacts (claude.ai)

- **3D viewer:** [Ontwerpopties begane grond](https://claude.ai/artifact/FYYaQnCS8GEmXN89xSNGCY): read-only
  3D view of current + the design options, built by `scripts/build_share_view.py` ([docs/tools/share_view.md](docs/tools/share_view.md))
- **Sketch pad (owner only):** [Tirol 104 sketch pad](https://claude.ai/artifact/CX8WzH5YSCQitKxPb59uz1): draw over
  any plan; sketches feed new variants ([docs/tools/sketch_pad.md](docs/tools/sketch_pad.md))

Workflow (per the research in docs/research): sketch/drawings → `plan.json` (verified numbers) → validation →
geometry export → Blender (bpy, headless) → renders → furnishing variants as data → AI mood renders on top.
