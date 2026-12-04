# Style, Furnishing & Visualisation Workflow (Roadmap Step 5)

This workflow translates interior inspiration images into a structured, pixel-verified style profile
(`model/styles/<name>.json`), renders dimensionally exact styled 3D views in Blender (Layer 1), exports
pixel-aligned conditioning passes (`clay`, `depth`, `edges`, `prompt.txt`), and layers AI mood renders on top
(Layer 2).

**Core rule:** `model/plan.json` and `model/variants/*.json` remain the sole source of dimensional truth.
Never decide furniture sizes, wall positions, or clearances from an AI mood render.

---

## 1. Collect 10–30 Inspiration Images

Drop raw photos into `data/inspiratie/` (JPG, PNG, WEBP, or HEIC — never modify originals).
Run the pixel-based CIE Lab palette extractor:

```bash
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/tirol style-palette data/inspiratie --name tirol_main
```

This writes:
- `data/converted/inspiratie/tirol_main/palette_summary.json` (dominant hex swatches, pixel share %, image recurrence, warmth/chroma stats)
- `docs/figures/style_palette_tirol_main.png` (moodboard + global hex swatch strip)

## 2. Create or Edit a Style Profile (`model/styles/<name>.json`)

Available profiles:
- `tirol_main` (`owner_profile`) — Synthesized from the owner's 196 Pinterest pins in `data/inspiratie/` (6 Tirol boards) paired with real site front-street and back-garden photos in `data/tuin/`: seamless warm sand-putty cast floor, chalk-putty limewash plaster, honey-golden fluted oak island, warm olive-moss tall/wall cabinetry, terracotta velvet/corduroy modular seating, and playful Dutch-eclectic accents.
- `warm_minimal_playful` (`starter`) — Warm Scandinavian / Modern Dutch seamless sand microcement floor + matte sage & fluted oak kitchen + playful terracotta/ochre accents
- `warm_oak_playful` (`starter`) — Light oak herringbone floor + warm putty cabinetry + playful fluted slate-blue island & terracotta accents
- `eighties_eclectic` (`starter`) — '80s eclectic / Memphis: pale rose-grey marble floor, high-gloss pastel mint cabinetry + glossy cobalt island, speckled terrazzo worktop, black lacquer, teal velvet, flamingo-pink & sunflower accents, polished chrome

Real site exterior views (`data/tuin/front.avif`, `back.avif`, `back_2.avif`) are wired via `exterior` in the style profile:
- Cropped outdoor backdrops in `data/converted/tuin/` (`front_street_backdrop.png`, `rear_garden_backdrop.png`) are mounted behind the front and rear glazing in Layer-1 Blender styled renders (visible through glass/camera without blocking sunlight).
- `build_mood_prompt()` injects camera-specific exterior descriptions (`living_to_kitchen`/`kitchen_to_dining` → actual back garden; `living_front` → actual front street), and Layer-2 AI mood generation passes the site photos alongside curated inspiration collages (`data/converted/inspiratie/tirol_main/ref_*.png`).

Validate any style profile (and check any optional `.glb` asset bindings):

```bash
.venv/bin/tirol style-validate warm_minimal_playful
```

## 3. Optional CC0 3D Furniture Assets (`assets/furniture/`)

By default, `scripts/blender/furniture.py` generates detailed procedural furniture locked to each item's exact
mm dimensions (including sink/Quooker tap, induction hob, and oven windows placed at exact `features` offsets).
To swap in a downloaded CC0 `.glb` (Poly Haven, BlenderKit, manufacturer BIM), place it in `assets/furniture/`
and add an entry under `furniture_assets` in your style JSON (see `assets/furniture/README.md`). The starter styles
already bind 8 Poly Haven models and an HDRI sky (`lighting.hdri`); list new ones in `assets/furniture/manifest.json`.

## 4. Layer 1 — Styled Blender Renders & Conditioning Passes

Styled renders are **opt-in**: run them only when explicitly requested (or after checking `.venv/bin/tirol style-status <name>` and confirming with the owner when existing styled images are > 24 h old). Default eye-level resolution is **`960×640`** (override with `--resolution 1280x854` for high-res finals); `--only` filters both styled renders and `--passes`.

```bash
# Check age of existing stylized/mood renders before regenerating
.venv/bin/tirol style-status optie_1

# Single variant (EEVEE styled at 960x640; add --passes only when preparing Layer-2 mood)
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py \
    --variant optie_1 --style tirol_main --skip-export

# Photorealistic Cycles render at 960x640 (CPU, physically accurate bounce light)
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py \
    --variant optie_1 --style tirol_main --engine cycles --samples 32 --skip-export

# Targeted hero shots + conditioning passes only (fast prep for the 4 Layer-2 mood hero shots)
MPLCONFIGDIR=/tmp/matplotlib .venv/bin/python scripts/blender/run.py \
    --variant optie_1 --style tirol_main --engine cycles --samples 32 \
    --only living_to_kitchen,living_front,dining_wide,dining_to_living --passes --skip-export
```

Outputs per variant (leaving the unstyled `views/neutral/` untouched):
- `derived/<name>/views/<style>/birdseye.png`
- `derived/<name>/views/<style>/eye/<cam>.png` (`living_to_kitchen`, `kitchen_to_dining`, `dining_wide`, `dining_to_living`, `living_front`, `backroom_to_street`, `front_to_garden`, `entrance_to_stairs`, `hall_to_toilet`, `dining_to_shed`; cameras per variant in `cameras` of `model/variants/<name>.json`; iterate on a few with `--only living_front,front_to_garden`)
- `derived/<name>/views/<style>/overview.png`
- `derived/<name>/_work/passes/<style>/<cam>/{clay.png,depth.png,edges.png,prompt.txt}`
- Cross-variant matrix: `derived/_compare/<style>.png`

## 5. Layer 2 — AI Mood Renders

Each `passes/<cam>/` folder contains pixel-aligned `clay.png`, `depth.png`, `edges.png`, and `prompt.txt`:
- **Built-in:** Generate atmospheric mood renders from `eye/<cam>.png` (or `clay.png`) + `prompt.txt` + reference inspiration photos, and save them as `derived/<name>/views/<style>/mood/<cam>_mood.png`. Hero shots: `living_to_kitchen`, `living_front`, `dining_wide`, `dining_to_living`. No side-by-side strip is written.
- **Gemini API ("Nano Banana", `tirol mood`):** `src/tirol/style/gemini.py` sends `eye/<cam>.png` + a prompt built
  fresh by `build_mood_prompt(geometry.json)` (prompt wording changes apply without re-running Blender) + the style's
  reference board + **material samples** (the texture of every style material that has an `ai_prompt`, e.g. the
  Versailles floor panel) + the site photos for that camera direction, and writes `mood/<cam>_mood.png`
  (overwrites the previous run).
  - Binding material wording lives in the style profile: `materials.<key>.ai_prompt` (rendered as
    `<KEY> (binding): …` in the geometry-lock block); `ai_prompt_negative` lists what must not appear.
  - Key: `GEMINI_API_KEY` in `.env` in the **main checkout** (gitignored; read from worktrees too). Image generation
    needs pay-as-you-go billing on the key's Google Cloud project.
  - **Dry run by default** — shows inputs and the cost estimate; `--yes` makes the paid call(s).
    Default model **Pro** (`gemini-3-pro-image`) at **2K**, owner choice 2026-12-04 (keeps the Blender geometry far
    better than Flash; measured €0.22/shot, estimate €0.27). `--model flash` only when asked. Max 4 shots per run
    unless `--max-images` is raised.
  - **Budget cap:** every call is logged in `.tirol/gemini_spend.jsonl` (main checkout, gitignored); a call is refused
    when spent + worst-case estimate would exceed `GEMINI_BUDGET_EUR` (default €20, override in `.env`). Prices are
    deliberately pessimistic (USD counted as EUR, rounded up) — check the real bill in AI Studio / Cloud Billing, and
    set a Cloud Billing budget alert as a second line (alerts only, it does not stop spending).
  - `uv run tirol mood --spend` shows the ledger and what is left.

```bash
uv run tirol mood optie_1                                   # dry run: inputs + estimate
uv run tirol mood optie_1 --yes                             # Flash 1K, the 4 hero shots (~€0.40)
uv run tirol mood optie_1 --cam dining_wide --yes           # just the dining-table view
uv run tirol mood optie_1 --cam living_front --yes          # one shot (~€0.22)
uv run tirol mood --spend
```
- **External (ComfyUI / Flux Depth / ControlNet):** Load `depth.png` + `edges.png` directly as Depth/Lineart conditioning with `prompt.txt`.
