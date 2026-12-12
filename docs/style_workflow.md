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
- Cropped outdoor backdrops in `data/converted/tuin/` (`front_street_backdrop.png`, `rear_garden_backdrop.png`) are mounted behind the front and rear glazing in Layer-1 Blender styled renders (visible through glass/camera without blocking sunlight). The rear photo stands at the real hedge line (y ≈ 22.0 m) at true scale with its horizon at eye height, computed in `scripts/blender/garden_photo.py` from the photo's own camera (calibrated on the dining doors and 106's shed); mirrored side wings continue the greenery. The lawn and terrace in front of it are procedural (`garden_lawn` / `garden_paving` in `materials.py`), with colours measured from the same photo.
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
    Default model **Nano Banana 3** (`gemini-nano-banana-3`, `--model nb3`) at **2K**, owner choice 2026-12-10 after
    the structure pilot (NB3 kept the Blender geometry in 3/3 drifting views, Pro in 1/3; ~€0.07–0.09 vs ~€0.15 a
    shot). `--model pro` (the default 2026-12-04 to 12-10) and `--model flash` only when asked. Max 4 shots per run
    unless `--max-images` is raised.
  - **Budget cap:** every call is logged in `.tirol/gemini_spend.jsonl` (main checkout, gitignored); a call is refused
    when spent + worst-case estimate would exceed `GEMINI_BUDGET_EUR` (default €20, override in `.env`). Prices follow
    Google's price page (read 2026-12-12; USD counted as EUR, thinking tokens at their own lower rate). Entries before
    2026-12-12 priced thinking at the image rate, so they are too high — check the real bill in AI Studio / Cloud Billing, and
    set a Cloud Billing budget alert as a second line (alerts only, it does not stop spending).
  - `uv run tirol mood --spend` shows the ledger and what is left.
  - **Structure lock (2026-12-10).** Mood renders drifted: walls, windows and the island moved in 6 of 21 shots.
    Three guards now apply:
    1. **Edges pass as input.** When `_work/passes/<style>/<cam>/edges.png` exists and is not older than
       geometry.json, it goes in as image 2 ("pixel-aligned line drawing; never add, remove or move a window,
       opening or wall"). Render it first; it is free and local:
       `scripts/blender/run.py --variant <v> --style <s> --only <cam> --passes --angles 0`. The dry run says
       which cameras lack one; since 2026-12-10 a paid run **stops** (exit 4) instead of going on without it
       (`--no-passes` to do that on purpose).
    2. **At most 1 site photo** (`MAX_SITE_PHOTOS`). Photos of the existing house pulled the model towards the
       current layout.
    3. **Structure judge** (`src/tirol/style/judge.py`, Gemini 3.8 Flash, ~€0.005 a check). Every attempt is
       written to `_work/mood_attempts/<style>/<cam>_<n>.png` and compared with the Blender render on camera,
       walls/openings, windows/glazing and kitchen; furniture style, materials and decor are ignored. Only a
       passing attempt replaces `mood/<cam>_mood.png` (with `<cam>_mood.check.json` next to it). A failing one is
       retried (`--retries`, default 1). If none passes, the existing mood stays and the best attempt is named
       (`--keep-failed` publishes it anyway). Calibrated on 20 labelled shots: all 7 drifted ones failed, no false
       pass. It is stricter than a quick look. `--check-only --yes` judges the published moods; `--no-check` turns
       it off. Since 2026-12-10 it also lists objects **added** in the mood (and gets the plan items in view) and
       fails on added furniture, built-ins, lamps, wall art, plants or structure; accessories do not count.
    4. **Strict prompt (default since 2026-12-10)** — the published moods had gallery walls, pendants, plants, an
       invented round table and stairs that the old prompt literally asked for ([research](research/mood_hallucinations.md)).
       The strict prompt drops decor and loose-furniture wording from the style prose and motifs, lists only the plan
       items the camera sees (with vertical framing, `tirol.style.visibility`) and ends with a binding NOTHING ADDED
       block; no reference board is sent. `--loose` restores the old prompt and boards.
    5. **Free diff map:** `tirol mood <v> --cam <c> --diff` boxes the regions where the published mood has edges the
       base lacks (`_work/mood_diff/<style>/<cam>.jpg`); a triage aid, not a gate. It numbers the regions and prints
       each as a `--box` for an edit.
  - **Edit one mood instead of regenerating it (2026-12-12, `src/tirol/style/edit.py`)** — one `--cam`, Nano Banana 3,
    dry run unless `--yes`, ~€0.06–0.09 incl. the check; same budget cap and ledger.
    - `--fix "<what it should look like>"` repairs a wrong area. A passing result replaces the picture; the previous
      one is kept as `_work/mood_attempts/<style>/<cam>_<n>_before.png`.
    - `--add "<item>"` adds a decor item that is not in the plan, written as `mood/<cam>_<tag>.png` (`--tag`, default
      `decor`), so `<cam>_mood.png` stays true to the plan. Stack items with `--from decor`.
    - `--box x0,y0,x1,y1` (fractions, top left = 0,0; repeatable) or `--box diff:N` limits the edit: a binary mask goes
      to the model (Interactions API: with an API key `generate_content` rejects masks) and the result is pasted back
      through it locally, so pixels away from the box stay the originals.
      The dry run writes a free preview to `_work/mood_edit/<style>/<cam>.jpg`. Include the item's shadow in the box.
      Without `--box` it is a text edit of the whole picture: better blending, but anything may shift a little.
    - `--ref <photo>` = the product to show; `--ref base` = the Blender render, for repairs of shapes and positions.
    - Word it positively ("the ceiling is bare white plaster", not "no lamp").
    - The structure judge is told the request: it fails when the result is not visible, and accepts the added item.
      It still judges the whole picture, so an older flaw elsewhere can block a good fix (`--keep-failed`).
    - An item that should stay belongs in the plan's `decor` slot ([decor](tools/decor.md)), not only in a picture.
  - **Models:** `--model nb3` = Nano Banana 3 (`gemini-nano-banana-3`, released 2026-12-08, $0.0504 per 2K
    image plus thinking and input, about half of Pro), `nb21` = Nano Banana 2.1, `flash` = Nano Banana 2. nb3 is the default since 2026-12-10 (pilot in
    docs/roadmap.md).

```bash
uv run tirol mood optie_1                                   # dry run: inputs + estimate
uv run tirol mood optie_1 --yes                             # NB3 2K, the 4 hero shots, checked (+1 retry each)
uv run tirol mood optie_1 --cam living_to_kitchen --model nb3 --yes   # Nano Banana 3 (~€0.07-0.09 + <€0.01 check)
uv run tirol mood optie_1 --cam living_to_kitchen --check-only --yes  # judge the published mood only
uv run tirol mood optie_1 --cam living_to_kitchen --diff    # free: box what the mood added vs the base
uv run tirol mood optie_1 --cam living_to_kitchen --fix "the ceiling is bare white plaster" --box diff:1   # repair (dry run)
uv run tirol mood optie_1 --cam living_front --add "a round woven wall basket" --box 0.1,0.2,0.3,0.5 --ref basket.jpg
uv run tirol mood optie_1 --cam dining_wide --yes           # just the dining-table view
uv run tirol mood optie_1 --cam living_front --yes          # one shot (~€0.22)
uv run tirol mood --spend
```
- **External (ComfyUI / Flux Depth / ControlNet):** Load `depth.png` + `edges.png` directly as Depth/Lineart conditioning with `prompt.txt`.
