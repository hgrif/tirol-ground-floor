"""Layer-2 AI mood renders through the Gemini API ("Nano Banana"), with a hard local spending cap.
(Repairing a mood or adding a decor item to it: `tirol.style.edit`.)

Inputs per shot (see docs/style_workflow.md §5):
  1. the Layer-1 styled Blender render `views/<style>/eye/<cam>.png`  (geometry lock)
  2. a prompt built fresh with `build_mood_prompt(geometry.json, style, cam)` (so prompt wording changes apply
     without re-running Blender; `_work/passes/.../prompt.txt` is not used)
  3. the style's reference board (rear-facing/dining -> kitchen_dining, front-facing -> living_play) -- only with
     `--loose`: the boards are full of pendants, gallery walls, shelves and plants that the model copied into the
     moods (docs/research/mood_hallucinations.md); the default strict prompt sends none
  4. material samples: the texture of every style material with an `ai_prompt` (e.g. the Versailles floor panel)
  5. the real site exterior photos for that camera direction (at most MAX_SITE_PHOTOS per view direction)
  + the Blender `edges` pass of the same camera, when it is at least as new as the base render (structure lock:
    `scripts/blender/run.py --variant <v> --style <s> --only <cam> --passes`)
Output: `views/<style>/mood/<cam>_mood.png` + `<cam>_mood.check.json` (structure judge, `tirol.style.judge`).

Every attempt is first written to `_work/mood_attempts/<style>/<cam>_<n>.png` and checked by the structure judge;
only a passing attempt replaces the published mood. A failing one is retried (`--retries`, default 1).

Budget guard: every paid call is appended to a JSONL ledger (`.tirol/gemini_spend.jsonl` in the *main*
checkout, shared by all worktrees). A call is refused when (spent + worst-case estimate) would exceed the cap
(`GEMINI_BUDGET_EUR`, default 20). Prices are deliberately conservative (USD treated as EUR, rounded up), so the
ledger over-counts rather than under-counts; check the real bill in Google AI Studio / Cloud Billing.
"""

from __future__ import annotations

import base64
import contextlib
import datetime as dt
import fcntl
import io
import json
import os
import re
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from tirol.paths import outputs
from tirol.plan import ROOT
from tirol.style.model import StyleProfile, load_style
from tirol.style.mood import (
    FRONT_FACING_CAMERAS,
    REAR_FACING_CAMERAS,
    build_mood_prompt,
    camera_exterior_photos,
)

DEFAULT_BUDGET_EUR = 20.0
DEFAULT_MAX_IMAGES = 4  # project rule: max 4 hero shots per round
MAX_PRODUCT_PHOTOS = 4  # product photos per mood call (largest in frame first; one photo per product)
MAX_SITE_PHOTOS = (
    1  # per view direction (real house photos pull towards the existing layout; one per direction suffices)
)
RESERVATION_TTL_S = 600.0  # > HTTP_OPTIONS timeout (300s); prunes orphaned entries after a hard crash
DEFAULT_RETRIES = 1  # extra attempts when the structure judge fails a mood
DEFAULT_MODEL = "nb3"  # owner 2026-12-10, after the pilot: NB3 kept the structure 3/3, Pro 1/3
HERO_CAMERAS = ("living_to_kitchen", "living_front", "dining_wide", "dining_to_living")
DINING_CAMERAS = {"dining_wide", "dining_to_living"}  # look into the house, but get the kitchen/dining board
INPUT_MAX_SIDE = 1536  # downscale every input image (fewer input tokens, smaller requests)


@dataclass(frozen=True)
class ModelPrice:
    """Price model in EUR (USD counted as EUR). Rates: https://aistudio.google.com/docs/pricing, read 2026-12-12."""

    model_id: str
    input_per_mtok: float  # text + image input
    output_per_mtok: float  # image output tokens
    thinking_per_mtok: float  # thinking + text output tokens (billed far below the image rate)
    image_tokens: dict[str, int]  # image_size -> billed image tokens per image
    output_tokens: dict[str, int]  # image_size -> worst-case output tokens per image, thinking included
    input_tokens_per_image: int = 1120


MODELS: dict[str, ModelPrice] = {
    "flash": ModelPrice(
        "gemini-3.1-flash-image",
        input_per_mtok=0.50,
        output_per_mtok=60.0,
        thinking_per_mtok=3.0,
        image_tokens={"1K": 1120, "2K": 1680, "4K": 2520},
        # measured 2026-12-04: 1K call returned 1718 output tokens (image + thinking); keep headroom
        output_tokens={"1K": 2000, "2K": 2500, "4K": 3400},
    ),
    "pro": ModelPrice(
        "gemini-3-pro-image",
        input_per_mtok=2.00,
        output_per_mtok=120.0,
        thinking_per_mtok=12.0,
        image_tokens={"1K": 1120, "2K": 1120, "4K": 2000},
        output_tokens={"1K": 1800, "2K": 1800, "4K": 2700},  # image tokens + thinking headroom
    ),
    # Nano Banana 3 (released 2026-12-08) and 2.1: $0.0504 per 2K image plus thinking. Measured 2026-12-10 over 15 NB3
    # 2K calls: 2629-4319 output tokens (image + thinking), i.e. about €0.07-0.09 per image with the input; the
    # estimate covers the worst case
    "nb3": ModelPrice(
        "gemini-nano-banana-3",
        input_per_mtok=1.50,
        output_per_mtok=30.0,
        thinking_per_mtok=7.50,
        image_tokens={"1K": 1120, "2K": 1680, "4K": 3780},
        output_tokens={"1K": 3000, "2K": 4500, "4K": 6500},
    ),
    "nb21": ModelPrice(
        "gemini-nano-banana-2.1",
        input_per_mtok=1.50,
        output_per_mtok=30.0,
        thinking_per_mtok=7.50,
        image_tokens={"1K": 1120, "2K": 1680, "4K": 3780},
        output_tokens={"1K": 1500, "2K": 2200, "4K": 4500},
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


def _parse_dotenv_value(raw: str) -> str:
    """Parse a `.env` value: strip matching outer quotes and any inline `# comment` outside quotes."""
    val = raw.strip()
    if not val:
        return ""
    if val[0] in ("'", '"'):
        quote = val[0]
        i = 1
        chars: list[str] = []
        while i < len(val):
            ch = val[i]
            if quote == '"' and ch == "\\" and i + 1 < len(val) and val[i + 1] in ('"', "\\"):
                chars.append(val[i + 1])
                i += 2
                continue
            if ch == quote:
                rest = val[i + 1 :].strip()
                if not rest or rest.startswith("#"):
                    return "".join(chars)
                break
            chars.append(ch)
            i += 1
        # Unmatched/mismatched quotes (e.g. `"abc'`): keep quotes intact, still strip trailing ` # comment`.
        if " #" in val:
            val = val.split(" #", 1)[0].rstrip()
        return val
    if "#" in val:
        val = val.split("#", 1)[0].rstrip()
    return val


def load_dotenv(path: Path | None = None) -> dict[str, str]:
    """Minimal KEY=VALUE .env reader; values already in os.environ win."""
    path = path or (main_checkout_root() / ".env")
    found: dict[str, str] = {}
    if path.is_file():
        for raw in path.read_text().splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export") and len(line) > 6 and line[6].isspace():
                line = line[6:].lstrip()
            key, _, val = line.partition("=")
            key = key.strip()
            if not key:
                continue
            found[key] = _parse_dotenv_value(val)
    for k, v in found.items():
        os.environ.setdefault(k, v)
    return found


def scrub_secret(text: str, secret: str | None = None) -> str:
    """Redact API key values and `key=...` query params before persisting error messages."""
    out = text
    if secret:
        out = out.replace(secret, "[REDACTED]")
    out = re.sub(r"(?i)([?&]key=)[^&\s\"'<>]+", r"\1[REDACTED]", out)
    out = re.sub(r"(?i)(\bkey=)[^&\s\"'<>]+", r"\1[REDACTED]", out)
    return out


def ledger_path() -> Path:
    return main_checkout_root() / ".tirol" / "gemini_spend.jsonl"


def _ledger_lock_path(lp: Path) -> Path:
    return lp.with_name(lp.name + ".lock")


def _reservations_path(lp: Path) -> Path:
    return lp.with_name(lp.name + ".reservations.json")


@contextlib.contextmanager
def _ledger_lock(path: Path | None = None):
    lp = path or ledger_path()
    lp.parent.mkdir(parents=True, exist_ok=True)
    with _ledger_lock_path(lp).open("a+") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            yield lp
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _save_reservations_unlocked(lp: Path, reservations: dict[str, dict]) -> None:
    rp = _reservations_path(lp)
    if not reservations:
        rp.unlink(missing_ok=True)
        return
    rp.parent.mkdir(parents=True, exist_ok=True)
    tmp = rp.with_name(f".{rp.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    tmp.write_text(json.dumps(reservations))
    os.replace(tmp, rp)


def _load_reservations_unlocked(lp: Path) -> dict[str, dict]:
    rp = _reservations_path(lp)
    if not rp.is_file():
        return {}
    try:
        raw = json.loads(rp.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        print(f"warning: resetting corrupt reservations file {rp}: {exc}", file=sys.stderr)
        return {}
    if not isinstance(raw, dict):
        return {}
    now = time.time()
    live: dict[str, dict] = {}
    pruned = False
    for token, info in raw.items():
        if not isinstance(info, dict):
            pruned = True
            continue
        pid = info.get("pid")
        ts = info.get("time", 0.0)
        try:
            age = now - float(ts)
            pid_ok = isinstance(pid, int) and _pid_alive(pid)
        except (TypeError, ValueError):
            pruned = True
            continue
        if pid_ok and age <= RESERVATION_TTL_S:
            live[token] = info
        else:
            pruned = True
    if pruned:
        _save_reservations_unlocked(lp, live)
    return live


def _append_ledger_unlocked(entry: dict, lp: Path) -> None:
    lp.parent.mkdir(parents=True, exist_ok=True)
    with lp.open("a") as f:
        f.write(json.dumps(entry) + "\n")
        f.flush()


def read_ledger(path: Path | None = None) -> list[dict]:
    path = path or ledger_path()
    if not path.is_file():
        return []
    entries: list[dict] = []
    for lineno, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError as exc:
            print(f"warning: skipping corrupt ledger line {lineno} in {path}: {exc}", file=sys.stderr)
            continue
        if not isinstance(obj, dict):
            print(f"warning: skipping non-object ledger line {lineno} in {path}", file=sys.stderr)
            continue
        entries.append(obj)
    return entries


def spent_eur(path: Path | None = None) -> float:
    return round(sum(float(e.get("cost_eur") or 0.0) for e in read_ledger(path)), 4)


def reserved_eur(path: Path | None = None) -> float:
    lp = path or ledger_path()
    if not _reservations_path(lp).is_file():
        return 0.0
    with _ledger_lock(lp):
        reservations = _load_reservations_unlocked(lp)
        return round(sum(float(r.get("estimate_eur") or 0.0) for r in reservations.values()), 4)


def append_ledger(entry: dict, path: Path | None = None) -> None:
    with _ledger_lock(path) as lp:
        _append_ledger_unlocked(entry, lp)


def budget_eur() -> float:
    return float(os.environ.get("GEMINI_BUDGET_EUR", DEFAULT_BUDGET_EUR))


@dataclass
class BudgetReservation:
    """An active locked budget reservation reconciled atomically when committed or released on exit."""

    token: str
    estimate_eur: float
    cap_eur: float
    ledger: Path
    _settled: bool = False

    def commit(self, entry: dict) -> None:
        if self._settled:
            return
        with _ledger_lock(self.ledger) as lp:
            _append_ledger_unlocked(entry, lp)
            reservations = _load_reservations_unlocked(lp)
            if self.token in reservations:
                del reservations[self.token]
                _save_reservations_unlocked(lp, reservations)
            self._settled = True


@contextlib.contextmanager
def reserve_budget(
    estimate: float,
    *,
    budget: float | None = None,
    path: Path | None = None,
):
    """Reserve `estimate` EUR under an exclusive file lock before a paid API call.

    Releases the file lock while the network call runs, then atomically reconciles the ledger entry on `commit()`
    or cleans up the reservation in `finally` if the call aborts before committing.
    """
    cap = budget_eur() if budget is None else budget
    token = uuid.uuid4().hex
    with _ledger_lock(path) as lp:
        spent = spent_eur(lp)
        reservations = _load_reservations_unlocked(lp)
        reserved = round(sum(float(r.get("estimate_eur") or 0.0) for r in reservations.values()), 4)
        if spent + reserved + estimate > cap:
            res_note = f" + reserved €{reserved:.2f}" if reserved > 0 else ""
            raise BudgetExceeded(f"budget: spent €{spent:.2f}{res_note} + estimate €{estimate:.2f} > cap €{cap:.2f}")
        reservations[token] = {
            "pid": os.getpid(),
            "estimate_eur": round(float(estimate), 4),
            "time": time.time(),
        }
        _save_reservations_unlocked(lp, reservations)
    reservation = BudgetReservation(token=token, estimate_eur=estimate, cap_eur=cap, ledger=lp)
    try:
        yield reservation
    finally:
        if not reservation._settled:
            with _ledger_lock(lp):
                reservations = _load_reservations_unlocked(lp)
                if token in reservations:
                    del reservations[token]
                    _save_reservations_unlocked(lp, reservations)


# ---------------------------------------------------------------- pricing


def estimate_cost(model: str, image_size: str, n_input_images: int, prompt_chars: int) -> float:
    """Worst-case EUR estimate for one generate call (used *before* the call)."""
    p = MODELS[model]
    in_tok = n_input_images * p.input_tokens_per_image + prompt_chars // 3 + 200
    img_tok = p.image_tokens[image_size]
    think_tok = p.output_tokens[image_size] - img_tok + 300  # + text tokens
    return usage_cost(model, in_tok, img_tok, think_tok)


def usage_cost(model: str, prompt_tokens: int, image_tokens: int, thinking_tokens: int = 0) -> float:
    """EUR cost from the API's usage metadata: image output and thinking have their own rates."""
    p = MODELS[model]
    return round(
        (prompt_tokens * p.input_per_mtok + image_tokens * p.output_per_mtok + thinking_tokens * p.thinking_per_mtok)
        / 1e6,
        4,
    )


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
    samples: list[tuple[str, Path]]  # (material name, texture image)
    exterior: list[Path]
    out_mood: Path
    products: list[tuple[str, Path]] = field(default_factory=list)  # (description, product photo) of items in frame
    edges: Path | None = None  # Blender Freestyle edges pass of the same camera (pixel-aligned line drawing)
    passes_note: str = ""  # why no edges pass is sent (missing / older than the base render)
    visible: list[str] = field(default_factory=list)  # plan items the camera sees (strict prompt + judge)

    @property
    def n_images(self) -> int:
        return (
            1
            + (self.edges is not None)
            + len(self.references)
            + len(self.samples)
            + len(self.products)
            + len(self.exterior)
        )

    @property
    def images(self) -> list[Path]:
        return [
            self.base_render,
            *([self.edges] if self.edges is not None else []),
            *self.references,
            *(p for _, p in self.samples),
            *(p for _, p in self.products),
            *self.exterior,
        ]


def product_refs(
    geo: dict, camera: str, base_render: Path, root: Path = ROOT, limit: int = MAX_PRODUCT_PHOTOS
) -> list[tuple[str, Path]]:
    """One photo per picked product visible from `camera`, at the angle the camera sees it (model/products/)."""
    from tirol.products import active, choose_photo, implied_products, load_products, product_for_item, view_angle
    from tirol.style.visibility import camera_spec, visible_items

    cam = camera_spec(geo, camera)
    if cam is None:
        return []
    with Image.open(base_render) as im:
        aspect = im.width / im.height
    picks = [p for p in active(load_products(root / "model" / "products")) if p.kind == "furniture"]
    all_items = [it for it in geo.get("items", []) if not str(it.get("type", "")).startswith("person_")]
    implied = {id(host): p for p, host in implied_products(all_items, picks)}
    out: list[tuple[str, Path]] = []
    seen: set[str] = set()
    for it, _size in visible_items(geo, camera, aspect):
        p = product_for_item(it, picks) or implied.get(id(it))
        if p is None or p.id in seen:
            continue
        ph = choose_photo(p, view_angle(it, cam.location), root)
        if ph is None:
            continue
        seen.add(p.id)
        n = sum(1 for x in all_items if product_for_item(x, picks) is p)
        what = (
            f"the {it.get('name', it.get('type'))}" + (f" ({n} in the plan)" if n > 1 else "")
            if product_for_item(it, picks) is p
            else f"the chairs around the {it.get('name', it.get('type'))}"
        )
        out.append((f"{p.label} = {what}; {ph.view.replace('_', '-')} view", ph.file(root)))
        if len(out) >= limit:
            break
    return out


def reference_boards(style: StyleProfile, camera: str, root: Path = ROOT) -> list[Path]:
    boards = style.reference_boards or {}
    if camera in REAR_FACING_CAMERAS or camera in DINING_CAMERAS:
        rels = boards.get("kitchen_dining", [])
    elif camera in FRONT_FACING_CAMERAS:
        rels = boards.get("living_play", [])
    else:
        rels = []
    return [root / r for r in rels if (root / r).is_file()]


def edges_pass(
    passes_dir: Path, camera: str, geometry: Path, base_render: Path | None = None
) -> tuple[Path | None, str]:
    """The camera's edges pass if it exists and is at least as new as geometry.json and base_render, else (None, reason).
    (`scripts/blender/run.py` rewrites geometry.json before every Blender run and renders edges after the base render.)"""
    edges = passes_dir / camera / "edges.png"
    if not edges.is_file():
        return None, "no edges pass"
    edges_mtime = edges.stat().st_mtime
    if geometry.is_file() and edges_mtime + 1 < geometry.stat().st_mtime:
        return None, "edges pass older than geometry.json"
    if base_render is not None and base_render.is_file() and edges_mtime + 1 < base_render.stat().st_mtime:
        return None, "edges pass older than base render"
    return edges, ""


def visible_names(geo: dict, camera: str, base_render: Path) -> list[str]:
    """Names of the plan items the camera sees (for the strict prompt's closed inventory)."""
    from tirol.style.visibility import visible_items

    with Image.open(base_render) as im:
        aspect = im.width / im.height
    return [str(it.get("name", it.get("type", ""))) for it, _ in visible_items(geo, camera, aspect)]


def plan_job(
    variant: str,
    camera: str,
    style_name: str = "tirol_main",
    root: Path = ROOT,
    *,
    use_passes: bool = True,
    strict: bool = True,
) -> MoodJob:
    out = outputs(variant, derived=root / "derived")
    style = load_style(style_name)
    vdir = out.view_dir(style_name)
    base = vdir / "eye" / f"{camera}.png"
    if not base.is_file():
        raise FileNotFoundError(
            f"no styled base render {base.relative_to(root)} — run "
            f"`uv run python scripts/blender/run.py --variant {variant} --style {style_name} --only {camera}` first"
        )
    geo = json.loads(out.geometry.read_text())
    visible = visible_names(geo, camera, base)
    if strict:
        prompt = build_mood_prompt(geo, style, camera, strict=True, visible=visible)
        src = "build_mood_prompt(geometry.json, strict)"
    else:
        prompt, src = build_mood_prompt(geo, style, camera), "build_mood_prompt(geometry.json)"
    samples = [
        (k.replace("_", " "), root / m.texture)
        for k, m in style.materials.items()
        if m.ai_prompt and m.texture and (root / m.texture).is_file()
    ]
    mood_dir = vdir / "mood"
    edges, note = (
        edges_pass(out.passes_dir(style_name), camera, out.geometry, base) if use_passes else (None, "passes off")
    )
    return MoodJob(
        variant=variant,
        style=style_name,
        camera=camera,
        base_render=base,
        prompt=prompt,
        prompt_source=src,
        references=[] if strict else reference_boards(style, camera, root),
        samples=samples,
        exterior=camera_exterior_photos(style, camera, root, strict=strict, max_per_view=MAX_SITE_PHOTOS),
        out_mood=mood_dir / f"{camera}_mood.png",
        products=product_refs(geo, camera, base, root),
        edges=edges,
        passes_note=note,
        visible=visible,
    )


def full_instruction(job: MoodJob) -> str:
    lines = [
        "Re-render image 1 as a photorealistic interior photograph.",
        (
            "Image 1 is the exact 3D render of the design: keep its camera, perspective, framing, walls, openings, "
            "structural elements and every furniture position and proportion exactly as they are. Do not add "
            "furniture or objects that are not in image 1."
        ),
    ]
    i = 2
    if job.edges is not None:
        lines.append(
            f"Image {i}: pixel-aligned line drawing of image 1 (same camera). Every wall edge, wall end, pier, beam, "
            "opening, window and door frame and kitchen-unit edge in this drawing must stay exactly where it is; "
            "never add, remove or move a window, opening or wall."
        )
        i += 1
    for ref in job.references:
        lines.append(
            f"Image {i} ({ref.stem}): style reference board — only for colours, styling and atmosphere, "
            "never for layout or furniture."
        )
        i += 1
    for name, _ in job.samples:
        lines.append(f"Image {i}: exact {name} material sample — reproduce this pattern and scale faithfully.")
        i += 1
    for desc, _ in job.products:
        lines.append(
            f"Image {i}: product photo — {desc}. This exact product stands where image 1 shows it: reproduce its "
            "form, upholstery, colour and frame faithfully; take its position, size and orientation from image 1 only. "
            "Copy only the product itself, never the room, art, lamps, plants or other furniture around it in the "
            "photo; where image 1 shows only part of it, or none of it, show only that part."
        )
        i += 1
    for ext in job.exterior:
        lines.append(
            f"Image {i} ({ext.stem}): real photo of the site exterior — only for the view through the windows; "
            "never copy its windows, walls or room layout."
        )
        i += 1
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


# v1beta: the SDK sends interactions to v1 by default, masks are documented for v1beta. One attempt: a silent
# retry could be billed twice while the ledger sees one call.
HTTP_OPTIONS = {"api_version": "v1beta", "timeout": 300_000, "retry_options": {"attempts": 1}}


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class ImageReply:
    """What one image call returned. `tokens` = prompt, image and thinking tokens; None if not reported."""

    image: bytes | None
    tokens: tuple[int, int, int] | None
    reason: str = ""  # why there is no image


def send_content(client, model_id: str, parts: list, config) -> ImageReply:
    """`generate_content`: full moods and edits without a mask."""
    resp = client.models.generate_content(model=model_id, contents=parts, config=config)
    um, tokens, image = resp.usage_metadata, None, None
    if um:  # candidates = the image (any text in it is counted at the image rate)
        thinking = getattr(um, "thoughts_token_count", 0) or 0
        tokens = (um.prompt_token_count or 0, um.candidates_token_count or 0, thinking)
    for cand in resp.candidates or []:
        for part in (cand.content.parts if cand.content else None) or []:
            if part.inline_data and part.inline_data.data and not getattr(part, "thought", None):
                image = part.inline_data.data
    return ImageReply(image, tokens, str(resp.candidates[0].finish_reason) if resp.candidates else "no candidates")


def send_interaction(client, model_id: str, parts: list, config: dict) -> ImageReply:
    """Interactions API: the only one that takes a mask with an API key (`generate_content` rejects
    `image_metadata`, 2026-12-12). `store=False`: Google does not keep the pictures as a conversation."""
    try:
        resp = client.interactions.create(model=model_id, input=parts, store=False, **config)
    except Exception as exc:  # its error classes are private to the SDK and unrelated to genai's APIError
        raise RuntimeError(f"{type(exc).__name__}: {exc}") from exc
    u, tokens = resp.usage, None
    if u:
        prompt, thinking = u.total_input_tokens or 0, u.total_thought_tokens or 0
        # the total settles whether the output count includes the thinking tokens
        image_tokens = u.total_tokens - prompt - thinking if u.total_tokens else u.total_output_tokens or 0
        tokens = (prompt, max(0, image_tokens), thinking)
    out = resp.output_image
    data = out.data if out else None
    image: bytes | None = None
    decode_err = ""
    if isinstance(data, str):
        if data.strip():
            try:
                image = base64.b64decode(data) or None
            except ValueError as exc:
                decode_err = f"invalid base64 image: {exc}"
    elif isinstance(data, (bytes, bytearray)):
        image = bytes(data) or None
    reason = "; ".join(str(x) for x in (resp.status, *(resp.errors or []), resp.output_text, decode_err) if x)
    return ImageReply(image, tokens, reason)


def paid_image_call(
    parts: list,
    config,
    *,
    send=send_content,
    model: str,
    image_size: str,
    estimate: float,
    labels: dict,
    budget: float | None = None,
) -> tuple[Image.Image, dict]:
    """One paid image call: locked budget reservation first, usage always in the ledger. Returns (RGB image, ledger entry).
    `send` = the API used; `labels` = variant, style and camera of the ledger entry."""
    from google import genai

    load_dotenv()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("GEMINI_API_KEY not set (add it to .env in the main checkout)")

    model_id = MODELS[model].model_id
    entry = {
        "time": dt.datetime.now().isoformat(timespec="seconds"),
        "model": model_id,
        "image_size": image_size,
        **labels,
        "estimate_eur": estimate,
    }
    with reserve_budget(estimate, budget=budget) as reservation:
        client = genai.Client(api_key=key, http_options=HTTP_OPTIONS)
        try:
            reply = send(client, model_id, parts, config)
        except Exception as exc:  # request rejected: normally not billed, but log it (counted at estimate, to be safe)
            entry.update(ok=False, error=scrub_secret(str(exc), key)[:300], cost_eur=estimate)
            reservation.commit(entry)
            raise

        p_tok, c_tok, t_tok = reply.tokens or (0, 0, 0)
        cost = usage_cost(model, p_tok, c_tok, t_tok) if reply.tokens else estimate
        entry.update(
            prompt_tokens=p_tok,
            output_tokens=c_tok + t_tok,
            thinking_tokens=t_tok,
            cost_eur=cost,
        )
        if not reply.image:
            reason = scrub_secret(reply.reason or "empty image", key)[:300]
            entry.update(ok=False, error=f"no image returned ({reason})"[:300])
            reservation.commit(entry)
            raise RuntimeError(f"no image returned ({reason}); €{cost:.3f} recorded")
        try:
            with Image.open(io.BytesIO(reply.image)) as im:
                rgb = im.convert("RGB")
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            err = scrub_secret(f"corrupt image returned: {exc}", key)[:300]
            entry.update(ok=False, error=err)
            reservation.commit(entry)
            raise RuntimeError(f"{err}; €{cost:.3f} recorded") from exc

        entry["ok"] = True
        reservation.commit(entry)
        return rgb, entry


def generate(
    job: MoodJob,
    model: str = DEFAULT_MODEL,
    image_size: str = "2K",
    *,
    budget: float | None = None,
    out: Path | None = None,
) -> dict:
    """One paid Gemini call, writing to `out` (default the published mood). Checks the budget first, always
    records usage in the ledger."""
    from google.genai import types

    instruction = full_instruction(job)
    parts: list = [instruction]
    for p in job.images:
        parts.append(types.Part.from_bytes(data=_image_bytes(p), mime_type="image/jpeg"))
    image, entry = paid_image_call(
        parts,
        types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(aspect_ratio=_aspect_ratio(job.base_render), image_size=image_size),
        ),
        model=model,
        image_size=image_size,
        estimate=estimate_cost(model, image_size, job.n_images, len(instruction)),
        labels={"variant": job.variant, "style": job.style, "camera": job.camera},
        budget=budget,
    )
    dest = out or job.out_mood
    dest.parent.mkdir(parents=True, exist_ok=True)
    image.save(dest, optimize=True)
    entry["path"] = str(dest)
    return entry


def _rel(p: Path) -> str:
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


def check_path(mood: Path) -> Path:
    return mood.with_name(mood.stem + ".check.json")


def _attempt_path(job: MoodJob, attempts_dir: Path | None = None) -> Path:
    """Next free `<camera>_<n>.png` in the variant's `_work/mood_attempts/<style>/`."""
    d = attempts_dir or outputs(job.variant, derived=ROOT / "derived").mood_attempts_dir(job.style)
    d.mkdir(parents=True, exist_ok=True)
    taken = [p.stem.rsplit("_", 1)[1] for p in d.glob(f"{job.camera}_*.png")]
    return d / f"{job.camera}_{1 + max((int(n) for n in taken if n.isdigit()), default=0)}.png"


def run_job(
    job: MoodJob,
    model: str = DEFAULT_MODEL,
    image_size: str = "2K",
    *,
    budget: float | None = None,
    check: bool = True,
    retries: int = DEFAULT_RETRIES,
    keep_failed: bool = False,
    attempts_dir: Path | None = None,
    log=print,
) -> dict:
    """Generate -> structure check -> retry. Publishes the first passing attempt; with `keep_failed` the best
    failing one when none passes (otherwise the existing mood stays). Returns a summary dict."""
    import shutil

    from tirol.style.judge import JUDGE_EST_EUR, check_structure

    cap = budget_eur() if budget is None else budget
    gen_est = estimate_cost(model, image_size, job.n_images, len(full_instruction(job)))
    attempts: list[tuple[Path, object]] = []
    cost = 0.0
    for _ in range(1 + (retries if check else 0)):
        if check and spent_eur() + reserved_eur() + gen_est + JUDGE_EST_EUR > cap:
            raise BudgetExceeded("budget: no room left for generation and its structure check")
        dest = _attempt_path(job, attempts_dir) if check else job.out_mood
        entry = generate(job, model, image_size, budget=cap, out=dest)
        cost += entry["cost_eur"]
        if not check:
            log(f"  wrote {_rel(dest)}  (€{entry['cost_eur']:.3f}, unchecked)")
            return {"published": dest, "passed": None, "cost": cost, "attempts": 1}
        chk = check_structure(
            job.base_render,
            dest,
            variant=job.variant,
            camera=job.camera,
            style=job.style,
            expected=job.visible,
            budget=cap,
        )
        cost += chk.cost_eur
        chk.save(check_path(dest))
        attempts.append((dest, chk))
        log(f"  attempt {_rel(dest)}  (€{entry['cost_eur']:.3f}) -> {chk.summary()}")
        if chk.passed:
            break
    best, chk = max(attempts, key=lambda a: (a[1].passed, a[1].score))
    published = None
    if chk.passed or keep_failed:
        job.out_mood.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(best, job.out_mood)
        chk.save(check_path(job.out_mood))
        published = job.out_mood
        log(f"  published {_rel(job.out_mood)} ({'pass' if chk.passed else 'FAILED check, kept'})")
    else:
        log(f"  NOT published: no attempt passed; best is {_rel(best)} (existing mood unchanged)")
    return {"published": published, "passed": chk.passed, "cost": cost, "attempts": len(attempts), "best": best}


def check_existing(job: MoodJob, *, budget: float | None = None, log=print) -> object | None:
    """Judge the published mood of `job` (paid, ~€0.005) and write its .check.json."""
    from tirol.style.judge import check_structure

    if not job.out_mood.is_file():
        log(f"  {job.camera}: no mood yet")
        return None
    cap = budget_eur() if budget is None else budget
    chk = check_structure(
        job.base_render,
        job.out_mood,
        variant=job.variant,
        camera=job.camera,
        style=job.style,
        expected=job.visible,
        budget=cap,
    )
    chk.save(check_path(job.out_mood))
    log(f"  {job.variant}/{job.camera}: {chk.summary()}")
    return chk


# ---------------------------------------------------------------- CLI


def print_spend() -> None:
    entries = read_ledger()
    cap, spent = budget_eur(), spent_eur()
    print(f"ledger: {ledger_path()}")
    for e in entries[-15:]:
        flag = "ok " if e.get("ok") else "ERR"
        print(
            f"  {e.get('time', '?')}  {flag} {e.get('model', '?')!s:<24} {e.get('image_size', '')!s:<3} "
            f"{e.get('variant', '?')}/{e.get('camera', '?')!s:<18} €{float(e.get('cost_eur') or 0.0):.3f}"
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
    ap.add_argument(
        "--model",
        choices=sorted(MODELS),
        default=DEFAULT_MODEL,
        help="nb3 = Nano Banana 3 (default), pro = Nano Banana Pro, nb21 = Nano Banana 2.1, flash = Nano Banana 2",
    )
    ap.add_argument("--size", choices=IMAGE_SIZES, default="2K", help="output image size (default 2K)")
    ap.add_argument("--max-images", type=int, default=DEFAULT_MAX_IMAGES, help="refuse runs with more paid calls")
    ap.add_argument("--yes", action="store_true", help="actually call the paid API")
    ap.add_argument("--spend", action="store_true", help="show the spend ledger and exit")
    ap.add_argument("--no-check", action="store_true", help="skip the structure judge (publish every image)")
    ap.add_argument(
        "--retries",
        type=int,
        default=None,
        help=f"extra attempts when the check fails (default {DEFAULT_RETRIES}; 0 for --fix/--add)",
    )
    ap.add_argument("--keep-failed", action="store_true", help="publish the best attempt even if none passes")
    ap.add_argument("--no-passes", action="store_true", help="do not send the Blender edges pass")
    ap.add_argument(
        "--loose",
        action="store_true",
        help="pre-2026-12-10 prompt: full style prose with decor and motifs, plan-wide item list, reference boards",
    )
    ap.add_argument(
        "--diff",
        action="store_true",
        help="free, local: box the regions where each published mood has edges its base lacks (tirol.style.diffmask)",
    )
    ap.add_argument(
        "--check-only",
        action="store_true",
        help="only judge the published moods (paid, ~€0.005 each); writes .check.json",
    )
    ed = ap.add_argument_group("edit one existing mood (tirol.style.edit; one --cam)")
    what = ed.add_mutually_exclusive_group()
    what.add_argument("--fix", metavar="TEXT", help="repair: say what the area should look like; replaces the picture")
    what.add_argument("--add", metavar="TEXT", help="add a decor item; written as mood/<cam>_<tag>.png")
    ed.add_argument(
        "--box", action="append", default=[], help="only edit here: x0,y0,x1,y1 (fractions, top left = 0,0) or diff:N"
    )
    ed.add_argument(
        "--ref",
        action="append",
        default=[],
        metavar="FILE",
        help="product photo, or `base` = the Blender render of this view",
    )
    ed.add_argument("--tag", default="decor", help="name of the --add picture (default decor)")
    ed.add_argument("--from", dest="source", default="mood", metavar="TAG", help="edit <cam>_<TAG>.png (default mood)")
    a = ap.parse_args(argv)

    load_dotenv()
    if a.spend or not a.variant:
        print_spend()
        return 0

    cams = [c.strip() for c in a.cam.split(",") if c.strip()]
    if a.fix or a.add:
        if len(cams) != 1:
            raise SystemExit("--fix / --add edit one picture: give exactly one --cam")
        if a.model != DEFAULT_MODEL or a.diff or a.check_only:
            raise SystemExit(
                "--fix / --add use Nano Banana 3 and cannot be combined with --model, --diff or --check-only"
            )
        from tirol.style.edit import cli as edit_cli

        return edit_cli(a, plan_job(a.variant, cams[0], a.style, use_passes=False))
    if a.box or a.ref:
        raise SystemExit("--box / --ref need --fix or --add")
    retries = DEFAULT_RETRIES if a.retries is None else max(0, a.retries)
    if len(cams) > a.max_images:
        raise SystemExit(f"{len(cams)} shots > --max-images {a.max_images}; raise it explicitly if intended")
    jobs = [plan_job(a.variant, c, a.style, use_passes=not a.no_passes, strict=not a.loose) for c in cams]
    cap, spent = budget_eur(), spent_eur()
    from tirol.style.judge import JUDGE_EST_EUR

    if a.diff:
        from tirol.style.diffmask import diff_mood

        for j in jobs:
            if not j.out_mood.is_file():
                print(f"  {j.camera}: no mood yet")
                continue
            over = outputs(j.variant, derived=ROOT / "derived").work_dir / "mood_diff" / j.style / f"{j.camera}.jpg"
            res = diff_mood(j.base_render, j.out_mood, over)
            print(f"  {j.variant}/{j.camera}: {res.summary()} -> {_rel(over)}")
            for n, bx in enumerate(res.fractions, 1):
                print(f"    diff:{n}  --box {','.join(f'{v:.2f}' for v in bx)}")
        return 0
    if a.check_only:
        est = JUDGE_EST_EUR * len(jobs)
        print(f"structure check of {len(jobs)} published mood(s): est. €{est:.2f}; spent €{spent:.2f} of €{cap:.2f}")
        if spent + est > cap:
            raise SystemExit("refusing: estimate would exceed the budget cap (GEMINI_BUDGET_EUR)")
        if not a.yes:
            print("dry run — add --yes to check (paid)")
            return 0
        from google.genai.errors import APIError

        checks = []
        rc = 0
        for j in jobs:
            try:
                checks.append(check_existing(j, budget=cap))
            except BudgetExceeded as exc:
                print(f"  STOP {j.camera}: {exc}")
                return 2
            except (RuntimeError, OSError, ValueError, APIError) as exc:
                print(f"  FAILED {j.camera}: {exc}")
                rc = 1
        if rc:
            return rc
        return 0 if all(c is None or c.passed for c in checks) else 1

    check = not a.no_check
    tries = 1 + (retries if check else 0)
    total = 0.0
    for j in jobs:
        est = estimate_cost(a.model, a.size, j.n_images, len(full_instruction(j)))
        total += tries * (est + (JUDGE_EST_EUR if check else 0.0))
        print(
            f"{j.variant}/{j.camera}: base {_rel(j.base_render)}, prompt from {j.prompt_source}, "
            f"edges pass {'yes' if j.edges else 'NO (' + j.passes_note + ')'}, "
            f"{len(j.references)} ref board(s), {len(j.samples)} material sample(s), {len(j.products)} product photo(s), "
            f"{len(j.exterior)} site photo(s) -> est. €{est:.3f} per attempt"
        )
        for desc, path in j.products:
            print(f"    product: {desc} <- {_rel(path)}")
    missing = [j.camera for j in jobs if j.edges is None and not a.no_passes]
    if missing:
        # 2026-12-10: most published moods turned out to be made without a (current) edges pass; a paid run now
        # stops instead of silently sending less structure (docs/research/mood_hallucinations.md)
        print("STOP before paying: " if a.yes else "", end="")
        print(
            f"note: no current edges pass for {','.join(missing)} — render them (free, local Blender): "
            f"uv run python scripts/blender/run.py --variant {a.variant} --style {a.style} --only {','.join(missing)} "
            "--passes --angles 0" + ("  (or pass --no-passes on purpose)" if a.yes else "")
        )
        if a.yes:
            return 4
    print(
        f"model {MODELS[a.model].model_id} @ {a.size}: est. up to €{total:.2f} for {len(jobs)} image(s)"
        + (f" (incl. structure check, up to {tries} attempt(s) each)" if check else " (unchecked)")
        + f"; spent €{spent:.2f} of €{cap:.2f}"
    )
    if spent + total > cap:
        raise SystemExit("refusing: estimate would exceed the budget cap (GEMINI_BUDGET_EUR)")
    if not a.yes:
        print("dry run — add --yes to generate (paid)")
        return 0
    from google.genai.errors import APIError

    rc = 0
    for j in jobs:
        try:
            r = run_job(j, a.model, a.size, budget=cap, check=check, retries=retries, keep_failed=a.keep_failed)
            if r["passed"] is False:
                rc = max(rc, 3)
        except BudgetExceeded as exc:
            print(f"  STOP {j.camera}: {exc}")
            return 2
        except (RuntimeError, OSError, ValueError, APIError) as exc:
            print(f"  FAILED {j.camera}: {exc}")
            rc = 1
    print(f"spent €{spent_eur():.2f} of €{cap:.2f}")
    return rc
