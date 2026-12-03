# Inspiration images (roadmap step 5)

Drop 10–30 interior inspiration images here (JPG, PNG, WEBP, or HEIC).

## Rules
- **Never modify originals** in this folder. Resized working copies and extracted colour stats are written to
  `data/converted/inspiratie/`.
- Optional filename prefixes help group what each photo is for:
  - `floor_...` (cast floor / gietvloer, oak herringbone, tiles)
  - `kitchen_...` (cabinets, island, worktop, tap/Quooker)
  - `living_...` (sofa, rug, coffee table, TV wall)
  - `dining_...` (table, chairs, pendant lighting)
  - `playful_...` (colour accents, art, lamps, ceramics, organic shapes)

## Usage
Once photos are in place, extract the pixel-verified palette and moodboard sheet:

```bash
uv run tirol style-palette data/inspiratie --name tirol_main
```

Then inspect `docs/figures/style_palette_tirol_main.png` and `data/converted/inspiratie/tirol_main/palette_summary.json`
to build `model/styles/tirol_main.json`.
