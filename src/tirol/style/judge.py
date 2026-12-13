"""Structure judge for Layer-2 mood renders: does the AI photo keep the architecture of its Blender base render?

A cheap Gemini text model compares image 1 (the styled Blender render = ground truth) with image 2 (the mood)
on camera, walls/openings, windows/glazing and the kitchen; furniture style, materials and decor are ignored.
Verdict "pass" / "fail" plus a list of concrete differences (docs/style_workflow.md §5.3).

Since 2026-12-10 (docs/research/mood_hallucinations.md) the judge also lists objects ADDED in image 2 and fails on
any added furniture, built-in, lighting fitting, wall art, plant or structure (stairs, skylights, accent walls):
all 15 published moods passed the architecture-only judge while the owner still saw invented gallery walls, pendants,
a round table and stairs. It gets the names of the plan items the camera sees, because the Blender base sometimes
renders built-in cabinets as plain wall. Small accessories (vases, cushions, books on a table) do not fail.

Calibrated 2026-12-10 on 20 tirol_main moods labelled by eye: all 7 drifted images failed, no false pass;
it is stricter than a quick human look (it also caught a door turned into wall). Every call is a paid call and
goes into the shared spend ledger (`tirol mood --spend`).
"""

from __future__ import annotations

import datetime as dt
import io
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from PIL import Image, ImageOps

from tirol.style import ledger as _ledger

JUDGE_MODEL = "gemini-3.8-flash"
# EUR = USD, the rates from 2027-01-01 (half of this until then, so checks are over-counted by < €0.005 in 2026;
# https://aistudio.google.com/docs/pricing, read 2026-12-12); ~2.5-2.9k input + ~0.5k output tokens per check
JUDGE_IN_PER_MTOK = 1.5
JUDGE_OUT_PER_MTOK = 7.5
JUDGE_EST_EUR = 0.01
JUDGE_SIDE = 1024  # both images are downscaled to this longest side

PROMPT = """You check AI-restyled interior photos against the 3D render they were made from.
Image 1 is the 3D render: its architecture is the ground truth. Image 2 is a photorealistic restyle of it.
Judge ONLY the architecture and fixed kitchen joinery, as seen from the same camera:
- camera: same viewpoint, direction and framing (small crop/zoom differences are fine)
- walls, wall ends, piers/columns, beams and openings between rooms: same places and sizes
- windows, glazed doors and glazed screens: same number, places and sizes; none added or removed
- kitchen: island/peninsula and kitchen units in the same place, orientation and length
- doors: same places (door style may differ)
IGNORE: furniture style, colours, materials, textures, lighting, plants, art, lamps, rugs, small decor,
and the exact model of loose furniture. Loose furniture moved a little is fine; furniture invented where
image 1 has empty floor or a different room layout counts as a layout change.
Answer as JSON: {"camera": "same|shifted|different", "walls_openings": "same|minor|different",
"windows_glazing": "same|minor|different", "kitchen": "same|minor|different|not_visible",
"differences": ["short concrete list of structural differences"], "score": 0-10 (10 = architecture identical),
"verdict": "pass|fail"}. Fail when any category is "different" or the camera is "different"."""

# kinds of added object that fail a mood (accessories such as vases, cushions or books on a table do not)
FAILING_ADDITIONS = {"structure", "built_in", "furniture", "lighting", "wall_art", "plant"}

ADDITIONS = """
ALSO list every object or surface in image 2 that image 1 does NOT show (look region by region: left wall, back
wall, right wall, ceiling, floor, each opening and the view through it, foreground). Things to look for: pendant or
wall lamps, framed pictures or wall art, plants, extra tables or chairs, cabinets/wardrobes/shelving, TV furniture,
stairs (e.g. an open shelf niche turned into a staircase), skylights, accent-painted walls, a different door or
window type. Image 1 is a plain 3D render: plain walls in it ARE plain, empty floor IS empty. Do NOT list finishing
details a real photo always has: skirting boards, trims, switches, sockets, taps, recessed spots, door handles, light
glow or shadows. Also list objects of image 1 missing from image 2.
{expected}Add to the JSON: "added": [{{"what": "...", "where": "...", "kind":
"structure|built_in|furniture|lighting|wall_art|plant|accessory"}}], "removed": ["..."]. accessory = small items on a
table or sofa (vases, cushions, throws, books); garden furniture outside the glass is not an addition."""


def judge_prompt(expected: list[str] | None = None, request: str = "", request_adds: bool = False) -> str:
    """The judge prompt: architecture checks + the additions checklist (expected = plan items the camera sees).
    `request` = the edit that was asked for (`tirol.style.edit`); with `request_adds` its item is a wanted addition."""
    exp = (
        "The plan has these items in view (some may be rendered faintly in image 1, e.g. built-in cabinets that look "
        f"like plain wall; they are not additions): {', '.join(dict.fromkeys(expected))}.\n"
        if expected
        else ""
    )
    prompt = PROMPT + ADDITIONS.format(expected=exp)
    if request:
        prompt += (
            f'\nImage 2 was edited on request: <<{request}>>. Add to the JSON: "request_done": true if image 2 clearly '
            "shows the requested result, else false."
        )
        if request_adds:
            prompt += (
                " The requested item itself is wanted: do not list it as added and do not fail for it. Anything else "
                "that image 1 lacks, a second copy of it included, still counts."
            )
    return prompt


@dataclass
class StructureCheck:
    verdict: str  # "pass" | "fail"
    score: int
    camera: str = ""
    walls_openings: str = ""
    windows_glazing: str = ""
    kitchen: str = ""
    differences: list[str] = field(default_factory=list)
    added: list[dict] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    request_done: bool | None = None  # only for edits: is the requested result visible?
    model: str = JUDGE_MODEL
    cost_eur: float = 0.0

    @property
    def passed(self) -> bool:
        return self.verdict == "pass"

    @property
    def failing_additions(self) -> list[dict]:
        return [a for a in self.added if str(a.get("kind", "")) in FAILING_ADDITIONS]

    def summary(self) -> str:
        adds = [f"added {a.get('what', '?')} ({a.get('where', '')})" for a in self.failing_additions]
        undone = ["requested edit not visible"] if self.request_done is False else []
        diffs = "; ".join([*undone, *self.differences, *adds])
        return f"{self.verdict.upper()} {self.score}/10" + (f" — {diffs}" if diffs and not self.passed else "")

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=1) + "\n")


def parse_check(text: str) -> StructureCheck:
    """The judge's JSON answer -> StructureCheck; a hard "different" always fails, whatever verdict it gave."""
    d = json.loads(text)
    if isinstance(d, list):
        d = d[0]
    chk = StructureCheck(
        verdict=str(d.get("verdict", "fail")).lower(),
        score=int(d.get("score", 0)),
        camera=str(d.get("camera", "")),
        walls_openings=str(d.get("walls_openings", "")),
        windows_glazing=str(d.get("windows_glazing", "")),
        kitchen=str(d.get("kitchen", "")),
        differences=[str(x) for x in d.get("differences", [])],
        added=[a if isinstance(a, dict) else {"what": str(a), "kind": "furniture"} for a in d.get("added", []) or []],
        removed=[str(x) for x in d.get("removed", []) or []],
        request_done=d["request_done"] if isinstance(d.get("request_done"), bool) else None,
    )
    hard = chk.camera == "different" or "different" in (chk.walls_openings, chk.windows_glazing, chk.kitchen)
    if hard or chk.failing_additions or chk.request_done is False or chk.verdict not in ("pass", "fail"):
        chk.verdict = "fail"
    return chk


def _jpeg(path: Path) -> bytes:
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((JUDGE_SIDE, JUDGE_SIDE), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=88)
        return buf.getvalue()


def check_structure(
    base: Path,
    mood: Path,
    *,
    variant: str = "",
    camera: str = "",
    style: str = "",
    expected: list[str] | None = None,
    request: str = "",
    request_adds: bool = False,
    budget: float | None = None,
) -> StructureCheck:
    """One paid judge call (~€0.005); enforces the locked budget cap and records usage in the spend ledger."""
    from google import genai
    from google.genai import types

    _ledger.load_dotenv()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("GEMINI_API_KEY not set (add it to .env in the main checkout)")

    contents = [
        judge_prompt(expected, request, request_adds),
        types.Part.from_bytes(data=_jpeg(base), mime_type="image/jpeg"),
        types.Part.from_bytes(data=_jpeg(mood), mime_type="image/jpeg"),
    ]
    entry = {
        "time": dt.datetime.now().isoformat(timespec="seconds"),
        "model": JUDGE_MODEL,
        "image_size": "",
        "variant": variant,
        "style": style,
        "camera": f"{camera} [check]",
        "estimate_eur": JUDGE_EST_EUR,
    }
    with _ledger.reserve_budget(JUDGE_EST_EUR, budget=budget) as reservation:
        client = genai.Client(api_key=key, http_options=_ledger.HTTP_OPTIONS)
        try:
            resp = client.models.generate_content(
                model=JUDGE_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0),
            )
        except Exception as exc:
            entry.update(ok=False, error=_ledger.scrub_secret(str(exc), key)[:300], cost_eur=JUDGE_EST_EUR)
            reservation.commit(entry)
            raise
        um = resp.usage_metadata
        p_tok = (um.prompt_token_count or 0) if um else 0
        o_tok = ((um.candidates_token_count or 0) + (getattr(um, "thoughts_token_count", 0) or 0)) if um else 0
        cost = round(p_tok * JUDGE_IN_PER_MTOK / 1e6 + o_tok * JUDGE_OUT_PER_MTOK / 1e6, 4) if um else JUDGE_EST_EUR
        try:
            chk = parse_check(resp.text or "")
        except (ValueError, TypeError) as exc:
            entry.update(
                ok=False,
                error=_ledger.scrub_secret(f"unparseable judge answer: {exc}", key)[:300],
                cost_eur=cost,
            )
            reservation.commit(entry)
            raise RuntimeError(f"structure judge gave no usable answer ({exc})") from exc
        chk.cost_eur = cost
        entry.update(prompt_tokens=p_tok, output_tokens=o_tok, cost_eur=cost, ok=True, verdict=chk.verdict)
        reservation.commit(entry)
        return chk
