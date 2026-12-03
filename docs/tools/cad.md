# Open-Source CAD Pipeline: LibreCAD (2D) + FreeCAD (3D/BIM) + Parallel Runner

`model/plan.json` (and `model/variants/<name>.json`) remains the single source of truth. All CAD files are derived artifacts — never hand-edit them and copy changes back.

```
model/plan.json (+ variants/*.json)
  ├── Architectural R2010 DXF (src/tirol/cad/dxf.py, A3 Portrait 1:50, mm)
  │     └── LibreCAD headless dxf2pdf + pdftoppm ──▶ cad/cad_plan.pdf, cad/cad_plan.png
  ├── geometry.json
  │     ├── FreeCAD headless (scripts/cad/build_freecad.py)
  │     │     └── cad/*.FCStd, *.step, *.ifc, freecad_plan.svg, freecad_iso.svg
  │     └── Blender 5.3 headless (scripts/blender/run.py)
  │           └── *.blend, *.glb, renders/*.png, renders/overview.png
  └── Matplotlib 2D plans (ground_floor_plan.png / plan.png + plan_compare.png)
```

## Installation (macOS)

- **FreeCAD**: `brew install --cask freecad` → `/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd` (override with `FREECAD_BIN`).
- **LibreCAD**: Homebrew disabled the unsigned `librecad` cask in September 2026 due to macOS Gatekeeper notarization. Download the official Apple Silicon DMG from [LibreCAD GitHub Releases](https://github.com/LibreCAD/LibreCAD/releases) into `/Applications/LibreCAD.app` (override with `LIBRECAD_BIN`).
  - When `LibreCAD.app` is not installed, `tirol cad` / `tirol render-all` automatically falls back to `ezdxf.addons.drawing` to still produce crisp A3 portrait `cad_plan.pdf` + `cad_plan.png` from the exact same `.dxf` (pass `--no-fallback` to require the LibreCAD binary).
- **Poppler (`pdftoppm`)**: `brew install poppler` (used to rasterize LibreCAD PDFs to PNG).

## Commands

```bash
# Parallel runner across Matplotlib + DXF + Blender + LibreCAD + FreeCAD
uv run tirol render-all                                      # base plan, all backends
uv run tirol render-all --variant optie_1                    # single variant, all backends
uv run tirol render-all --all-variants --only mpl,librecad,freecad
uv run tirol render-all --all --workers 4                    # base + every variant
uv run python scripts/render_all.py --variant optie_1        # equivalent script entrypoint

# CAD backends only (LibreCAD 2D + FreeCAD 3D/BIM in parallel)
uv run tirol cad                                             # base plan
uv run tirol cad --variant optie_1                           # single variant
uv run tirol cad --all --refresh                             # refresh DXF/geometry first, then CAD
uv run tirol cad --only freecad --all-variants               # FreeCAD BIM only
```

## Architectural DXF Layer Standard (`src/tirol/cad/dxf.py`)

Sheet layout: **A3 Portrait (`297 × 420 mm`) at `1:50`** (`14,850 × 21,000 mm` model space), `R2010` format, metric mm (`$INSUNITS = 4`). Walls are cleanly cut by openings intersecting the `z = 1200 mm` plan plane.

| Layer | Contents | Default |
|---|---|---|
| `A-WALL-LOAD` | Load-bearing walls (0.50 mm) | ON |
| `A-WALL-UNCERT` | Structure to verify with engineer (0.35 mm) | ON |
| `A-WALL-PART` | Non-load-bearing partitions (0.25 mm) | ON |
| `A-WALL-NEW` | Variant added walls (green, 0.35 mm) | ON |
| `A-WALL-DEMO` | Variant demolished walls (red dashed + label) | ON |
| `A-WALL-HATCH` | Architectural hatch fills (`ANSI31` / `ANSI32` / `ANSI37`) | ON |
| `A-DOOR` / `A-DOOR-SWING` | Door jambs, leaves, 90° swing arcs, sliding tracks | ON |
| `A-GLAZ` | Windows (frame + double glazing lines) | ON |
| `A-OPEN` | Cased/open wall passages (dashed overhead lintel) | ON |
| `A-AREA` / `A-AREA-TEXT` | Room outlines + name / net m² / ceiling height | ON |
| `A-FIXT` | Base fixtures (stairs with treads, etc.) | ON |
| `A-FURN` | Variant furniture architectural 2D symbols | ON |
| `A-FURN-CLEAR` | Item clearance zones (toggle ON in LibreCAD to inspect) | **OFF** |
| `A-ROOF` / `A-UTIL` / `A-NEIGH` | Skylight (`lichtstraat`), `hwa` / soil stack / drain runs, neighbour context | ON |
| `A-DIMS` | True CAD `DIMENSION` chains (`TIROL_ARCH` dimstyle, mm) | ON |
| `A-ANNO-TB` | A3 `1:50` border, scale bar (0–5 m), layer legend, title block | ON |

## Outputs

- **Base plan**:
  - `model/derived/ground_floor.dxf`
  - `model/derived/cad/cad_plan.pdf`, `cad_plan.png`
  - `model/derived/cad/ground_floor.FCStd`, `ground_floor.step`, `ground_floor.ifc`
  - `model/derived/cad/freecad_plan.svg`, `freecad_iso.svg`
- **Variants (`<name>`)**:
  - `model/derived/variants/<name>/<name>.dxf`
  - `model/derived/variants/<name>/cad/cad_plan.pdf`, `cad_plan.png`
  - `model/derived/variants/<name>/cad/<name>.FCStd`, `<name>.step`, `<name>.ifc`
  - `model/derived/variants/<name>/cad/freecad_plan.svg`, `freecad_iso.svg`
