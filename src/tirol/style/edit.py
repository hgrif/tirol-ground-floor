"""Edit one existing mood instead of regenerating it: repair a wrong area (`--fix`) or add a decor item (`--add`).

    tirol mood optie_4 --cam dining_to_living --fix "the ceiling is bare white plaster" --box 0.4,0,0.6,0.25
    tirol mood optie_4 --cam dining_to_living --add "a round woven wall basket" --box 0.1,0.2,0.3,0.5 --ref basket.jpg

Without `--box` it is a text edit of the whole picture (shadows adapt freely, but anything may shift a little). With
`--box` the model gets a binary mask, and the result is pasted back through that mask here, so pixels well outside
the box are the original ones whatever the model returned. Google: "high-precision control rather than guaranteed
pixel-for-pixel identity", and a mask must include the object's shadow (docs.cloud.google.com, mask-edit-images).

A fix replaces the picture it started from (the old one is kept in `_work/mood_attempts/`). An added item is not in
the plan, so it is written next to the mood as `mood/<cam>_<tag>.png` (default tag `decor`) and the mood stays true
to the plan. Every result passes the structure judge first, which is told what was asked.
"""

from __future__ import annotations

import base64
import io
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from tirol.paths import ROOT, outputs
from tirol.style import gemini
from tirol.style import ledger as _ledger
from tirol.style.imaging import aspect_ratio, attempt_path, check_path, image_bytes, rel_path

Box = tuple[float, float, float, float]  # x0, y0, x1, y1 as fractions of the image, origin top left

MODEL = "nb3"  # the only model with binary masks
MAX_PIXELS = 2048 * 2048  # API limit for a masked base image (~4.2 MP)
MIN_SIDE = 512
GROW = 0.012  # every box grows by this share of the image width, to take in contact shadows
CHANGED_LEVELS = 24  # a pixel counts as changed when a channel moves more than this (0-255)


@dataclass
class EditJob:
    mood: gemini.MoodJob  # for the base render, visible items and ledger labels
    source: Path  # the picture that is edited
    dest: Path  # where a passing result goes
    request: str
    add: bool = False
    boxes: list[Box] = field(default_factory=list)
    refs: list[Path] = field(default_factory=list)  # product photos
    use_base: bool = False  # also send the Blender render of this view (`--ref base`)

    @property
    def n_images(self) -> int:
        return 1 + bool(self.boxes) + self.use_base + len(self.refs)

    @property
    def thinking(self) -> str:
        # Google: minimal for simple edits with a tight background lock, medium for everyday and masked edits
        return "MEDIUM" if self.boxes or self.add else "MINIMAL"


# ---------------------------------------------------------------- regions


def parse_box(text: str, diff_boxes: list[Box] | None = None) -> Box:
    """`x0,y0,x1,y1` in fractions, or `diff:N` = region N of `tirol mood --diff`."""
    if text.startswith("diff:"):
        n, found = text[5:], diff_boxes or []
        if not n.isdigit() or not 1 <= int(n) <= len(found):
            raise ValueError(f"--box {text}: --diff finds {len(found)} region(s) in this mood")
        return found[int(n) - 1]
    try:
        x0, y0, x1, y1 = (float(v) for v in text.split(","))
    except ValueError:
        raise ValueError(f"--box {text}: expected x0,y0,x1,y1 or diff:N") from None
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError(f"--box {text}: need 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1 (fractions from the top left)")
    return x0, y0, x1, y1


def box_mask(size: tuple[int, int], boxes: list[Box], grow: float = GROW) -> Image.Image:
    """Binary mask (white = editable), each box grown by `grow` x image width."""
    w, h = size
    g = grow * w
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    for x0, y0, x1, y1 in boxes:
        draw.rectangle((round(x0 * w - g), round(y0 * h - g), round(x1 * w + g), round(y1 * h + g)), fill=255)
    return mask


def paste_back(source: Image.Image, edited: Image.Image, boxes: list[Box]) -> Image.Image:
    """The edit inside the boxes, the untouched source elsewhere, with a soft seam just outside the sent mask."""
    edited = edited.resize(source.size, Image.Resampling.LANCZOS) if edited.size != source.size else edited
    soft = box_mask(source.size, boxes, 2 * GROW).filter(ImageFilter.GaussianBlur(GROW * source.width / 2))
    return Image.composite(edited, source, soft)


def changed_share(a: Image.Image, b: Image.Image) -> float:
    """Share of pixels that visibly changed (compared at 960 px wide, so resampling noise does not count)."""
    import numpy as np

    size = (960, round(960 * a.height / a.width))
    x, y = (np.asarray(i.convert("RGB").resize(size, Image.Resampling.BOX), dtype=np.int16) for i in (a, b))
    return float((abs(x - y).max(axis=2) > CHANGED_LEVELS).mean())


def preview(job: EditJob, out: Path) -> None:
    """Free picture of what a masked edit may touch: the source with the rest darkened."""
    with Image.open(job.source) as im:
        src = im.convert("RGB")
    src.thumbnail((1280, 1280))
    dark = Image.blend(src, Image.new("RGB", src.size), 0.6)
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.composite(src, dark, box_mask(src.size, job.boxes)).save(out, quality=88)


# ---------------------------------------------------------------- request


def instruction(job: EditJob) -> str:
    verb = "Add to this interior photo" if job.add else "Correct this interior photo"
    where = " inside the masked area only" if job.boxes else ""
    lines = [f"{verb}{where}: {job.request.strip().rstrip('.')}."]
    if job.add:
        lines.append(
            "Place it naturally, at a realistic size, with the perspective, light direction and contact shadow of the "
            "photo. Add this one thing once and nothing more."
        )
    else:
        lines.append("Continue the surrounding surfaces, materials, perspective and light seamlessly.")
    if job.use_base:
        lines.append(
            "The 3D render shows the same view of the design: take the true shapes, positions and sizes from it, "
            "never its plain materials or light."
        )
    if job.refs:
        lines.append(
            "The reference photo(s) show the exact product: reproduce its form, material and colour, and leave out "
            "the room, furniture and objects around it."
        )
    lines.append(
        "Keep the camera, framing, walls, openings, windows, furniture, materials, colours and light exactly as they "
        "are. Do not change anything else in the image."
    )
    return " ".join(lines)


def _png(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def _send_size(size: tuple[int, int]) -> tuple[int, int]:
    w, h = size
    if min(w, h) < MIN_SIDE:
        raise ValueError(f"picture of {w}x{h} is too small to edit (min {MIN_SIDE} px)")
    k = min(1.0, (MAX_PIXELS / (w * h)) ** 0.5)
    return int(w * k), int(h * k)


def _tier(size: tuple[int, int]) -> str:
    # Gemini outputs: 1K <= ~1408 px, 2K ~2048-2752 px (NB3 3:2 = 2496x1664, Pro 3:2 = 2528x1696), 4K >= 3840 px.
    longest = max(size)
    if longest > 2800:
        return "4K"
    return "2K" if longest > 1600 else "1K"


def estimate(job: EditJob) -> float:
    with Image.open(job.source) as im:
        return gemini.estimate_cost(MODEL, _tier(im.size), job.n_images, len(instruction(job)))


def _item(data: bytes, mime: str, role: str | None = None) -> dict:
    """An input picture for the Interactions API; `role` = base_image or mask."""
    item: dict = {"type": "image", "mime_type": mime, "data": base64.b64encode(data).decode()}
    if role:
        item["annotations"] = [{"type": "image_metadata", "reference_type": role}]
    return item


def generate_edit(job: EditJob, dest: Path, *, budget: float | None = None) -> dict:
    """One paid edit call -> `dest`. Same budget guard and ledger as a full mood."""
    from google.genai import types

    with Image.open(job.source) as im:
        source = im.convert("RGB")
    size = _send_size(source.size)
    sent = source if size == source.size else source.resize(size, Image.Resampling.LANCZOS)

    refs = [("3D render:", job.mood.base_render)] if job.use_base else []
    refs += [(f"Reference photo {i}:", ref) for i, ref in enumerate(job.refs, 1)]
    tier = _tier(source.size)
    if job.boxes:  # only the Interactions API takes a mask; the result has the size of the base image
        parts = [_item(_png(sent), "image/png", "base_image")]
        parts.append(_item(_png(box_mask(size, job.boxes)), "image/png", "mask"))
        for title, path in refs:
            parts += [{"type": "text", "text": title}, _item(image_bytes(path), "image/jpeg")]
        parts.append({"type": "text", "text": instruction(job)})
        config = {
            "response_modalities": ["text", "image"],
            "response_format": {"type": "image", "mime_type": "image/png"},
            "generation_config": {"thinking_level": job.thinking.lower()},
        }
        send = gemini.send_interaction
    else:
        parts = [types.Part.from_bytes(data=_png(sent), mime_type="image/png")]
        for title, path in refs:
            photo = types.Part.from_bytes(data=image_bytes(path), mime_type="image/jpeg")
            parts += [types.Part(text=title), photo]
        parts.append(types.Part(text=instruction(job)))
        config = types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            thinking_config=types.ThinkingConfig(thinking_level=job.thinking),
            image_config=types.ImageConfig(image_size=tier, aspect_ratio=aspect_ratio(job.source)),
        )
        send = gemini.send_content
    image, entry = gemini.paid_image_call(
        parts,
        config,
        send=send,
        model=MODEL,
        image_size=tier,
        estimate=estimate(job),
        labels={
            "variant": job.mood.variant,
            "style": job.mood.style,
            "camera": f"{job.mood.camera} [{'add' if job.add else 'fix'}]",
        },
        budget=budget,
    )
    if job.boxes:
        result = paste_back(source, image, job.boxes)
    else:
        result = image if image.size == source.size else image.resize(source.size, Image.Resampling.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    result.save(dest, optimize=True)
    return {**entry, "path": str(dest), "changed": changed_share(source, result)}


# ---------------------------------------------------------------- run


def run_edit(
    job: EditJob,
    *,
    budget: float | None = None,
    check: bool = True,
    retries: int = 0,
    keep_failed: bool = False,
    attempts_dir: Path | None = None,
    log=print,
) -> dict:
    """Edit -> judge -> publish. Every attempt starts from the same source picture."""
    from tirol.style.judge import JUDGE_EST_EUR, check_structure

    cap = _ledger.budget_eur() if budget is None else budget
    m, rel = job.mood, rel_path
    attempts: list[tuple[Path, object]] = []
    cost = 0.0
    for _ in range(1 + (retries if check else 0)):
        if check and _ledger.spent_eur() + _ledger.reserved_eur() + estimate(job) + JUDGE_EST_EUR > cap:
            raise _ledger.BudgetExceeded("budget: no room left for the edit and its check")
        dest = attempt_path(m, attempts_dir)
        entry = generate_edit(job, dest, budget=cap)
        cost += entry["cost_eur"]
        note = f"  attempt {rel(dest)}  (€{entry['cost_eur']:.3f}, {entry['changed']:.1%} of the picture changed)"
        if not check:
            attempts.append((dest, None))
            log(f"{note}, unchecked")
            break
        chk = check_structure(
            m.base_render,
            dest,
            variant=m.variant,
            camera=m.camera,
            style=m.style,
            expected=m.visible,
            request=job.request,
            request_adds=job.add,
            budget=cap,
        )
        cost += chk.cost_eur
        chk.save(check_path(dest))
        attempts.append((dest, chk))
        log(f"{note} -> {chk.summary()}")
        if chk.passed:
            break
    best, chk = attempts[0] if not check else max(attempts, key=lambda a: (a[1].passed, a[1].score))
    passed = None if chk is None else chk.passed
    if passed is False and not keep_failed:
        log(f"  NOT published: no attempt passed; best is {rel(best)} (--keep-failed publishes it)")
        return {"published": None, "passed": passed, "cost": cost, "best": best}
    if job.dest.is_file():  # moods are often uncommitted: never lose the previous one
        old = best.with_name(f"{best.stem}_before.png")
        shutil.copyfile(job.dest, old)
        log(f"  previous picture kept as {rel(old)}")
    job.dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(best, job.dest)
    if chk is None:
        check_path(job.dest).unlink(missing_ok=True)  # the old verdict is not about this picture
    else:
        chk.save(check_path(job.dest))
    log(f"  published {rel(job.dest)}" + (" (FAILED check, kept)" if passed is False else ""))
    return {"published": job.dest, "passed": passed, "cost": cost, "best": best}


def plan_edit(
    mood: gemini.MoodJob,
    request: str,
    *,
    add: bool = False,
    boxes: list[str] | None = None,
    refs: list[Path] | None = None,
    use_base: bool = False,
    source_tag: str = "mood",
    tag: str = "decor",
) -> EditJob:
    """Resolve pictures and regions. A fix goes back to its source, an addition to `<cam>_<tag>.png`."""
    if add and (tag == "mood" or not tag.replace("-", "").replace("_", "").isalnum()):
        raise ValueError(f"--tag {tag}: use letters, digits, - or _ (and not 'mood', the plan-true picture)")
    source = mood.out_mood.with_name(f"{mood.camera}_{source_tag}.png")
    if not source.is_file():
        raise FileNotFoundError(f"no picture to edit: {rel_path(source)}")
    for r in refs or []:
        if not r.is_file():
            raise FileNotFoundError(f"no reference photo {r}")
    found = None
    if any(b.startswith("diff:") for b in boxes or []):
        from tirol.style.diffmask import diff_mood

        found = diff_mood(mood.base_render, source).fractions
    return EditJob(
        mood=mood,
        source=source,
        dest=mood.out_mood.with_name(f"{mood.camera}_{tag}.png") if add else source,
        request=request,
        add=add,
        boxes=[parse_box(b, found) for b in boxes or []],
        refs=list(refs or []),
        use_base=use_base,
    )


def cli(a, mood: gemini.MoodJob) -> int:
    """`tirol mood <variant> --cam <cam> --fix/--add …` (arguments parsed by `gemini.main`)."""
    from google.genai.errors import APIError

    from tirol.style.judge import JUDGE_EST_EUR

    try:
        job = plan_edit(
            mood,
            a.fix or a.add,
            add=bool(a.add),
            boxes=a.box,
            refs=[Path(r) for r in a.ref if r != "base"],
            use_base="base" in a.ref,
            source_tag=a.source,
            tag=a.tag,
        )
        est = estimate(job)
    except (ValueError, FileNotFoundError) as exc:
        raise SystemExit(str(exc)) from None
    check, retries = not a.no_check, a.retries or 0
    tries = 1 + (max(0, retries) if check else 0)
    total = tries * (est + (JUDGE_EST_EUR if check else 0.0))
    cap, spent = _ledger.budget_eur(), _ledger.spent_eur()
    print(f"{'add to' if job.add else 'fix'} {rel_path(job.source)} -> {rel_path(job.dest)}")
    print(f"  request: {job.request}")
    if job.boxes:
        out = outputs(mood.variant, derived=ROOT / "derived").work_dir / "mood_edit" / mood.style / f"{mood.camera}.jpg"
        preview(job, out)
        print(f"  area: {len(job.boxes)} box(es), preview {rel_path(out)}; pixels outside it stay as they are")
    else:
        print("  area: whole picture (text edit; --box x0,y0,x1,y1 or --box diff:N limits it)")
    if job.use_base:
        print(f"  reference: 3D render {rel_path(mood.base_render)}")
    for r in job.refs:
        print(f"  reference: {r}")
    print(
        f"model {gemini.MODELS[MODEL].model_id}, thinking {job.thinking.lower()}: est. up to €{total:.2f}"
        f" ({tries} attempt(s){', incl. structure check' if check else ', unchecked'}); spent €{spent:.2f} of €{cap:.2f}"
    )
    if spent + total > cap:
        raise SystemExit("refusing: estimate would exceed the budget cap (GEMINI_BUDGET_EUR)")
    if not a.yes:
        print("dry run — add --yes to edit (paid)")
        return 0
    try:
        r = run_edit(job, budget=cap, check=check, retries=max(0, retries), keep_failed=a.keep_failed)
    except _ledger.BudgetExceeded as exc:
        print(f"  STOP: {exc}")
        return 2
    except (RuntimeError, OSError, ValueError, APIError) as exc:  # a made call is already in the ledger
        print(f"  FAILED: {exc}")
        return 1
    print(f"spent €{_ledger.spent_eur():.2f} of €{cap:.2f}")
    return 3 if r["passed"] is False else 0
