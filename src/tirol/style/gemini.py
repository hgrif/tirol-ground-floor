"""Layer-2 AI mood renders through the Gemini API ("Nano Banana"), with a hard local spending cap.

Inputs per shot (see docs/style_workflow.md §5):
  1. the Layer-1 styled Blender render `views/<style>/eye/<cam>.png`  (geometry lock)
  2. the prompt `_work/passes/<style>/<cam>/prompt.txt`, or one built with `build_mood_prompt()`
  3. the style's reference board (rear-facing -> kitchen_dining, front-facing -> living_play)
  4. the real site exterior photos for that camera direction
Output: `views/<style>/mood/<cam>_mood.png` + `<cam>_compare.png`.

Budget guard: every paid call is appended to a JSONL ledger (`.tirol/gemini_spend.jsonl` in the *main*
checkout, shared by all worktrees). A call is refused when (spent + worst-case estimate) would exceed the cap
(`GEMINI_BUDGET_EUR`, default 20). Prices are deliberately conservative (USD treated as EUR, rounded up), so the
ledger over-counts rather than under-counts; check the real bill in Google AI Studio / Cloud Billing.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

from tirol.paths import outputs
from tirol.plan import ROOT
from tirol.style.model import StyleProfile, load_style
from tirol.style.mood import (
    FRONT_FACING_CAMERAS,
    REAR_FACING_CAMERAS,
    build_mood_prompt,
    camera_exterior_photos,
    compose_comparison_strip,
)

DEFAULT_BUDGET_EUR = 20.0
DEFAULT_MAX_IMAGES = 2  # project rule: max 2 hero shots per round
HERO_CAMERAS = ("living_to_kitchen", "living_front")
INPUT_MAX_SIDE = 1536  # downscale every input image (fewer input tokens, smaller requests)


@dataclass(frozen=True)
class ModelPrice:
    """Conservative price model, in EUR (= USD, rounded up)."""

    model_id: str
    input_per_mtok: float  # text + image input
    output_per_mtok: float  # image output tokens
    output_tokens: dict[str, int]  # image_size -> output tokens per image
    input_tokens_per_image: int = 1120


MODELS: dict[str, ModelPrice] = {
    "flash": ModelPrice(
        "gemini-3.1-flash-image",
        input_per_mtok=0.50,
        output_per_mtok=60.0,
        # measured 2026-12-04: 1K call returned 1718 output tokens (image + thinking); keep headroom
        output_tokens={"1K": 2000, "2K": 2500, "4K": 3400},
    ),
    "pro": ModelPrice(
        "gemini-3-pro-image",
        input_per_mtok=2.00,
        output_per_mtok=120.0,
        output_tokens={"1K": 1800, "2K": 1800, "4K": 2700},  # image tokens + thinking headroom
    ),
}
IMAGE_SIZES = ("1K", "2K", "4K")


# ---------------------------------------------------------------- environment & ledger


def main_checkout_root() -> Path:
    """Root of the main checkout (so worktrees share one .env and one spend ledger)."""
    try:
        common = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        return Path(common).parent
    except (OSError, subprocess.CalledProcessError):
        return ROOT


def load_dotenv(path: Path | None = None) -> dict[str, str]:
    """Minimal KEY=VALUE .env reader; values already in os.environ win."""
    path = path or (main_checkout_root() / ".env")
    found: dict[str, str] = {}
    if path.is_file():
        for raw in path.read_text().splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.removeprefix("export ").partition("=")
            found[key.strip()] = val.strip().strip("'\"")
    for k, v in found.items():
        os.environ.setdefault(k, v)
    return found


def ledger_path() -> Path:
    return main_checkout_root() / ".tirol" / "gemini_spend.jsonl"


def read_ledger(path: Path | None = None) -> list[dict]:
    path = path or ledger_path()
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def spent_eur(path: Path | None = None) -> float:
    return round(sum(float(e.get("cost_eur", 0.0)) for e in read_ledger(path)), 4)


def append_ledger(entry: dict, path: Path | None = None) -> None:
    path = path or ledger_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(entry) + "\n")


def budget_eur() -> float:
    return float(os.environ.get("GEMINI_BUDGET_EUR", DEFAULT_BUDGET_EUR))


# ---------------------------------------------------------------- pricing


def estimate_cost(model: str, image_size: str, n_input_images: int, prompt_chars: int) -> float:
    """Worst-case EUR estimate for one generate call (used *before* the call)."""
    p = MODELS[model]
    in_tok = n_input_images * p.input_tokens_per_image + prompt_chars // 3 + 200
    out_tok = p.output_tokens[image_size] + 300  # + text tokens
    return round(in_tok * p.input_per_mtok / 1e6 + out_tok * p.output_per_mtok / 1e6, 4)


def usage_cost(model: str, prompt_tokens: int, output_tokens: int) -> float:
    """EUR cost from the API's usage metadata (all output tokens priced at the image rate)."""
    p = MODELS[model]
    return round(prompt_tokens * p.input_per_mtok / 1e6 + output_tokens * p.output_per_mtok / 1e6, 4)


# ---------------------------------------------------------------- inputs


@dataclass
class MoodJob:
    variant: str
    style: str
    camera: str
    base_render: Path
    prompt: str
    prompt_source: str
    references: list[Path]
    exterior: list[Path]
    out_mood: Path
    out_compare: Path

    @property
    def n_images(self) -> int:
        return 1 + len(self.references) + len(self.exterior)


def reference_boards(style: StyleProfile, camera: str, root: Path = ROOT) -> list[Path]:
    boards = style.reference_boards or {}
    if camera in FRONT_FACING_CAMERAS:
        rels = boards.get("living_play", [])
    elif camera in REAR_FACING_CAMERAS:
        rels = boards.get("kitchen_dining", [])
    else:
        rels = []
    return [root / r for r in rels if (root / r).is_file()]


def plan_job(variant: str, camera: str, style_name: str = "tirol_main", root: Path = ROOT) -> MoodJob:
    out = outputs(variant, derived=root / "derived")
    style = load_style(style_name)
    vdir = out.view_dir(style_name)
    base = vdir / "eye" / f"{camera}.png"
    if not base.is_file():
        raise FileNotFoundError(
            f"no styled base render {base.relative_to(root)} — run "
            f"`uv run python scripts/blender/run.py --variant {variant} --style {style_name} --only {camera}` first"
        )
    prompt_file = out.passes_dir(style_name) / camera / "prompt.txt"
    if prompt_file.is_file():
        prompt, src = prompt_file.read_text(), str(prompt_file.relative_to(root))
    else:
        geo = json.loads(out.geometry.read_text())
        prompt, src = build_mood_prompt(geo, style, camera), "build_mood_prompt(geometry.json)"
    mood_dir = vdir / "mood"
    return MoodJob(
        variant=variant,
        style=style_name,
        camera=camera,
        base_render=base,
        prompt=prompt,
        prompt_source=src,
        references=reference_boards(style, camera, root),
        exterior=camera_exterior_photos(style, camera, root),
        out_mood=mood_dir / f"{camera}_mood.png",
        out_compare=mood_dir / f"{camera}_compare.png",
    )


def full_instruction(job: MoodJob) -> str:
    n_ref = len(job.references)
    lines = [
        "Re-render image 1 as a photorealistic interior photograph.",
        (
            "Image 1 is the exact 3D render of the design: keep its camera, perspective, framing, walls, openings, "
            "structural elements and every furniture position and proportion exactly as they are."
        ),
    ]
    if n_ref:
        lines.append(
            f"Image{'s' if n_ref > 1 else ''} 2{f'-{1 + n_ref}' if n_ref > 1 else ''}: style reference "
            "board — use only for materials, colours, styling and atmosphere, never for layout."
        )
    if job.exterior:
        first = 2 + n_ref
        lines.append(
            f"Images {first}-{first + len(job.exterior) - 1}: real photos of the site exterior — use only "
            "for what is visible through the windows."
        )
    lines.append("Output one image with the same aspect ratio as image 1, no text or watermarks.\n")
    return "\n".join(lines) + "\n" + job.prompt


def _image_bytes(path: Path) -> bytes:
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((INPUT_MAX_SIDE, INPUT_MAX_SIDE), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=90)
        return buf.getvalue()


def _aspect_ratio(path: Path) -> str:
    with Image.open(path) as im:
        r = im.width / im.height
    options = {"1:1": 1, "4:3": 4 / 3, "3:2": 1.5, "16:9": 16 / 9, "3:4": 0.75, "2:3": 2 / 3, "9:16": 9 / 16}
    return min(options, key=lambda k: abs(options[k] - r))


# ---------------------------------------------------------------- generation


class BudgetExceeded(RuntimeError):
    pass


def generate(job: MoodJob, model: str = "flash", image_size: str = "1K", *, budget: float | None = None) -> dict:
    """One paid Gemini call. Checks the budget first, always records usage in the ledger."""
    from google import genai
    from google.genai import types

    load_dotenv()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("GEMINI_API_KEY not set (add it to .env in the main checkout)")
    cap = budget_eur() if budget is None else budget
    instruction = full_instruction(job)
    est = estimate_cost(model, image_size, job.n_images, len(instruction))
    spent = spent_eur()
    if spent + est > cap:
        raise BudgetExceeded(f"budget: spent €{spent:.2f} + estimate €{est:.2f} > cap €{cap:.2f}")

    parts: list = [instruction]
    for p in [job.base_render, *job.references, *job.exterior]:
        parts.append(types.Part.from_bytes(data=_image_bytes(p), mime_type="image/jpeg"))

    client = genai.Client(api_key=key)
    model_id = MODELS[model].model_id
    entry = {
        "time": dt.datetime.now().isoformat(timespec="seconds"),
        "model": model_id,
        "image_size": image_size,
        "variant": job.variant,
        "style": job.style,
        "camera": job.camera,
        "estimate_eur": est,
    }
    try:
        resp = client.models.generate_content(
            model=model_id,
            contents=parts,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE"],
                image_config=types.ImageConfig(aspect_ratio=_aspect_ratio(job.base_render), image_size=image_size),
            ),
        )
    except Exception as exc:  # request rejected: normally not billed, but log it (counted at estimate, to be safe)
        entry.update(ok=False, error=str(exc)[:300], cost_eur=est)
        append_ledger(entry)
        raise

    um = resp.usage_metadata
    p_tok = (um.prompt_token_count or 0) if um else 0
    o_tok = ((um.candidates_token_count or 0) + (getattr(um, "thoughts_token_count", 0) or 0)) if um else 0
    cost = usage_cost(model, p_tok, o_tok) if um else est
    image = None
    for cand in resp.candidates or []:
        for part in (cand.content.parts if cand.content else None) or []:
            if part.inline_data and part.inline_data.data:
                image = part.inline_data.data
    entry.update(prompt_tokens=p_tok, output_tokens=o_tok, cost_eur=cost, ok=image is not None)
    append_ledger(entry)
    if image is None:
        reason = resp.candidates[0].finish_reason if resp.candidates else "no candidates"
        raise RuntimeError(f"no image returned ({reason}); €{cost:.3f} recorded")

    job.out_mood.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(io.BytesIO(image)) as im:
        im.convert("RGB").save(job.out_mood, optimize=True)
    compose_comparison_strip(
        job.base_render,
        job.out_mood,
        job.out_compare,
        title=f"{job.variant} · {job.camera} · {job.style} · {model_id} {image_size}",
    )
    return entry


# ---------------------------------------------------------------- CLI


def print_spend() -> None:
    entries = read_ledger()
    cap, spent = budget_eur(), spent_eur()
    print(f"ledger: {ledger_path()}")
    for e in entries[-15:]:
        flag = "ok " if e.get("ok") else "ERR"
        print(
            f"  {e['time']}  {flag} {e['model']:<24} {e.get('image_size', ''):<3} "
            f"{e['variant']}/{e['camera']:<18} €{e['cost_eur']:.3f}"
        )
    print(f"spent €{spent:.2f} of €{cap:.2f} cap ({len(entries)} calls) — remaining €{cap - spent:.2f} (conservative)")


def main(argv: list[str]) -> int:
    import argparse

    ap = argparse.ArgumentParser(
        prog="tirol mood",
        description="Layer-2 AI mood renders via Gemini. Without --yes it only shows the plan and cost estimate.",
    )
    ap.add_argument("variant", nargs="?", help="variant name, e.g. optie_1")
    ap.add_argument("--cam", default=",".join(HERO_CAMERAS), help="comma-separated cameras (default: hero shots)")
    ap.add_argument("--style", default="tirol_main")
    ap.add_argument("--model", choices=sorted(MODELS), default="flash", help="flash = Nano Banana 2, pro = Pro")
    ap.add_argument("--size", choices=IMAGE_SIZES, default="1K", help="output image size")
    ap.add_argument("--max-images", type=int, default=DEFAULT_MAX_IMAGES, help="refuse runs with more paid calls")
    ap.add_argument("--yes", action="store_true", help="actually call the paid API")
    ap.add_argument("--spend", action="store_true", help="show the spend ledger and exit")
    a = ap.parse_args(argv)

    load_dotenv()
    if a.spend or not a.variant:
        print_spend()
        return 0

    cams = [c.strip() for c in a.cam.split(",") if c.strip()]
    if len(cams) > a.max_images:
        raise SystemExit(f"{len(cams)} shots > --max-images {a.max_images}; raise it explicitly if intended")
    jobs = [plan_job(a.variant, c, a.style) for c in cams]
    cap, spent = budget_eur(), spent_eur()
    total = 0.0
    for j in jobs:
        est = estimate_cost(a.model, a.size, j.n_images, len(full_instruction(j)))
        total += est
        print(
            f"{j.variant}/{j.camera}: base {j.base_render.relative_to(ROOT)}, prompt from {j.prompt_source}, "
            f"{len(j.references)} ref board(s), {len(j.exterior)} site photo(s) -> est. €{est:.3f}"
        )
    print(
        f"model {MODELS[a.model].model_id} @ {a.size}: est. €{total:.2f} for {len(jobs)} image(s); "
        f"spent €{spent:.2f} of €{cap:.2f}"
    )
    if spent + total > cap:
        raise SystemExit("refusing: estimate would exceed the budget cap (GEMINI_BUDGET_EUR)")
    if not a.yes:
        print("dry run — add --yes to generate (paid)")
        return 0
    rc = 0
    for j in jobs:
        try:
            e = generate(j, a.model, a.size, budget=cap)
            print(f"  wrote {j.out_mood.relative_to(ROOT)} + {j.out_compare.name}  (€{e['cost_eur']:.3f})")
        except BudgetExceeded as exc:
            print(f"  STOP {j.camera}: {exc}")
            return 2
        except (RuntimeError, OSError, ValueError) as exc:
            print(f"  FAILED {j.camera}: {exc}")
            rc = 1
    print(f"spent €{spent_eur():.2f} of €{cap:.2f}")
    return rc
