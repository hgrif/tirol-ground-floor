"""Mix-and-match commands (docs/pascal_plan.md §2b, `tirol.design.parts`).

tirol parts [<slot>]                          slots, their parts and which variants use each part
tirol mix <variant> --<slot> <part> … [--save <name>] [--no-plan]
                                              compose a throwaway `_mix_…` variant (derived/_mix/<name>/), run the
                                              checks, render the 2D plan; --save keeps it as model/variants/<name>.json
tirol compare-slot <slot> --on <variant>      every part of <slot> on <variant>, side by side
                                              (derived/_compare/slot_<slot>_on_<variant>.png)
tirol pascal --mix <variant> --<slot> <part> … [--open]   push a mix to the local Pascal editor
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from tirol.design.parts import CompositionError, compose, dump_json, list_parts, load_slots, mix_recipe, recipes_using
from tirol.paths import COMPARE_DIR, is_reserved, outputs
from tirol.plan import ROOT

VALUE_FLAGS = frozenset({"--save", "--style", "--only"})


def _usage(msg: str = "") -> SystemExit:
    return SystemExit((msg + "\n\n" if msg else "") + (__doc__ or ""))


def parse_choices(
    args: list[str], value_flags: frozenset[str] | set[str] = VALUE_FLAGS
) -> tuple[str, dict[str, str], list[str]]:
    """`<variant> --<slot> <part> …` -> (variant, {slot: part}, leftover args)."""
    slots = {s.name for s in load_slots()}
    names, choices, rest = [], {}, []
    i = 0
    while i < len(args):
        a = args[i]
        if a.startswith("--") and "=" in a:
            flag, val = a.split("=", 1)
            key = flag[2:].replace("-", "_")
            if key in slots:
                choices[key] = val
            else:
                rest.append(a)
            i += 1
            continue
        if a.startswith("--") and a[2:].replace("-", "_") in slots:
            if i + 1 >= len(args) or args[i + 1].startswith("-"):
                raise _usage(f"slot flag {a} requires a part name")
            choices[a[2:].replace("-", "_")] = args[i + 1]
            i += 2
            continue
        if a in value_flags:
            if i + 1 >= len(args) or args[i + 1].startswith("-"):
                raise _usage(f"flag {a} requires a value")
            rest.extend((a, args[i + 1]))
            i += 2
            continue
        (rest if a.startswith("-") else names).append(a)
        i += 1
    if len(names) != 1:
        raise _usage(f"give exactly one variant (got {names or 'none'})")
    return names[0], choices, rest


def make_mix(variant: str, choices: dict[str, str], name: str | None = None) -> str:
    """Compose, validate and write derived/_mix/<name>/recipe.json; returns the mix name."""
    from tirol.design.apply import load_recipe

    recipe = mix_recipe(load_recipe(variant), choices, name)
    compose(recipe)  # raises CompositionError with both parts named
    out = outputs(recipe.name).root / "recipe.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dump_json(recipe.model_dump(by_alias=True, exclude_unset=True) | {"name": recipe.name,
                   "status": "draft", "title": recipe.title, "parts": recipe.parts}))  # fmt: skip
    return recipe.name


def check_and_plan(name: str, plan: bool = True) -> tuple[int, int, Path | None]:
    """Checks -> report.md (+ 2D plan PNG) for a variant or mix; returns (errors, warnings, png)."""
    from tirol.design.apply import apply_variant, load_variant
    from tirol.design.checks import check_variant

    av = apply_variant(load_variant(name))
    report = check_variant(av)
    out = outputs(name)
    out.report.parent.mkdir(parents=True, exist_ok=True)
    out.report.write_text(report.to_text() + "\n")
    png = None
    if plan:
        from tirol.design.render_plan import render_variant_plan

        png = render_variant_plan(av, report)
    return report.count("error"), report.count("warning"), png


def cmd_parts(args: list[str]) -> None:
    for s in load_slots():
        if args and s.name not in args:
            continue
        zone = "exclusive zone" if s.exclusive else ("zone" if s.zone else "main floor")
        print(f"{s.name}  ({zone}{', structural' if s.structural else ''}) — {s.description}")
        for p in list_parts(s.name):
            used = recipes_using(s.name, p)
            desc = json.loads((ROOT / f"model/parts/{s.name}/{p}.json").read_text()).get("description", "")
            print(f"  {p:<34} {'[' + ', '.join(used) + ']' if used else '[unused]':<22} {desc[:90]}")


def cmd_mix(args: list[str]) -> None:
    variant, choices, rest = parse_choices(args)
    save = None
    for idx, tok in enumerate(rest):
        if tok == "--save" and idx + 1 < len(rest):
            save = rest[idx + 1]
        elif tok.startswith("--save="):
            save = tok.split("=", 1)[1]
    if not choices:
        raise _usage("name at least one slot to swap, e.g. --shed tall_cabinets")
    dest = None
    if save is not None:
        if not re.fullmatch(r"[a-z0-9_]+", save) or is_reserved(save):
            raise SystemExit(
                f"mix: invalid --save name {save!r} (use lowercase letters, digits, underscores; not 'current' or '_*')"
            )
        from tirol.design.apply import VARIANTS_DIR

        dest = VARIANTS_DIR / f"{save}.json"
        if dest.exists():
            raise SystemExit(f"mix: {dest.relative_to(ROOT)} exists; pick another --save name")
    try:
        name = make_mix(variant, choices)
    except CompositionError as e:
        raise SystemExit(f"mix: {e}") from None
    errors, warnings, png = check_and_plan(name, plan="--no-plan" not in rest)
    rel = outputs(name).root.relative_to(ROOT)
    print(
        f"mix {name}: {errors} errors, {warnings} warnings -> {rel}/report.md"
        + (f", {png.relative_to(ROOT)}" if png else "")
    )
    if save is not None and dest is not None:
        from tirol.design.apply import load_recipe

        base = load_recipe(variant)
        data = json.loads((outputs(name).root / "recipe.json").read_text())
        data |= {"name": save, "status": "draft", "title": f"{base.title} — with " +
                 ", ".join(f"{s} {p}" for s, p in choices.items())}  # fmt: skip
        dest.write_text(dump_json(data))
        print(f"saved recipe {dest.relative_to(ROOT)} (status draft); next: uv run tirol render-variant {save}")


def cmd_compare_slot(args: list[str]) -> Path:
    from PIL import Image, ImageDraw, ImageFont

    if "--on" not in args or args.index("--on") + 1 >= len(args) or not args or args[0].startswith("-"):
        raise _usage("usage: tirol compare-slot <slot> --on <variant>")
    slot, variant = args[0], args[args.index("--on") + 1]
    parts = list_parts(slot)
    if not parts:
        raise SystemExit(f"compare-slot: no parts for slot {slot!r}")
    tiles: list[tuple[str, Image.Image | None]] = []
    for p in parts:
        try:
            name = make_mix(variant, {slot: p}, name=f"_mix_{variant}_{slot}-{p}")
        except CompositionError as e:
            print(f"  {p}: does not compose — {str(e).splitlines()[-1].strip(' -')}")
            tiles.append((f"{p}: does not compose", None))
            continue
        errors, warnings, png = check_and_plan(name)
        print(f"  {p}: {errors} errors, {warnings} warnings")
        im = Image.open(png).convert("RGB")
        im = im.crop((0, round(im.height * 0.06), round(im.width * 0.64), im.height))  # plan only: no title, legend
        tiles.append((f"{slot} = {p}   ({errors} errors, {warnings} warnings)", im))
    tw = 1100
    th = max((round(im.height * tw / im.width) for _, im in tiles if im), default=800)
    cols = min(3, len(tiles))
    rows = -(-len(tiles) // cols)
    sheet = Image.new("RGB", (cols * tw, rows * (th + 50) + 60), "white")
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.load_default(size=26)
    except TypeError:  # old Pillow
        font = ImageFont.load_default()
    draw.text((20, 15), f"{variant}: every part of slot '{slot}'", fill="black", font=font)
    for k, (caption, im) in enumerate(tiles):
        x, y = (k % cols) * tw, 60 + (k // cols) * (th + 50)
        draw.text((x + 20, y + 10), caption, fill="black", font=font)
        if im:
            sheet.paste(im.resize((tw, round(im.height * tw / im.width))), (x, y + 50))
    out = COMPARE_DIR / f"slot_{slot}_on_{variant}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(f"compare-slot: {out.relative_to(ROOT)}")
    return out


def _normalize_pascal_rest(rest: list[str]) -> list[str]:
    """Normalize `--style <name>` to `--style=<name>` as expected by `tirol.pascal.main()`."""
    out: list[str] = []
    i = 0
    while i < len(rest):
        if rest[i] == "--style" and i + 1 < len(rest):
            out.append(f"--style={rest[i + 1]}")
            i += 2
        else:
            out.append(rest[i])
            i += 1
    return out


def pascal_mix_args(args: list[str]) -> list[str]:
    """`tirol pascal --mix <variant> --<slot> <part> … [pascal flags]` -> pascal args naming the new mix."""
    args = [a for a in args if a != "--mix"]
    variant, choices, rest = parse_choices(args)
    rest = _normalize_pascal_rest(rest)
    if "--pull" in rest:  # the mix already exists: re-writing its recipe would drop the tweaks a pull applied
        from tirol.design.apply import load_recipe

        name = mix_recipe(load_recipe(variant), choices).name
        if not (outputs(name).root / "recipe.json").exists():
            raise SystemExit(f"pascal --mix: no mix {name} yet; push it first with `--open`")
        return [name, *rest]
    try:
        name = make_mix(variant, choices)
    except CompositionError as e:
        raise SystemExit(f"pascal --mix: {e}") from None
    return [name, *rest]


def main(cmd: str, args: list[str]) -> None:
    if cmd == "parts":
        cmd_parts(args)
    elif cmd == "mix":
        cmd_mix(args)
    elif cmd == "compare-slot":
        cmd_compare_slot(args)
    else:
        raise _usage()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
