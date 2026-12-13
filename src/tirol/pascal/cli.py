"""CLI entry point for `tirol pascal`."""

from __future__ import annotations

from tirol.pascal.coords import DEFAULT_STYLE
from tirol.pascal.export import export_base, export_variant


def _pop_only(args: list[str]) -> tuple[list[str], list[str] | None]:
    """Take `--only a,b` / `--only=a,b` out of args -> (rest, [a, b]) or (args, None)."""
    rest, only, it = [], None, iter(args)
    for a in it:
        if a == "--only":
            only = [*(only or []), *next(it, "").split(",")]
        elif a.startswith("--only="):
            only = [*(only or []), *a.split("=", 1)[1].split(",")]
        else:
            rest.append(a)
    return rest, ([o for o in only if o] if only is not None else None)


def main(args: list[str]) -> None:
    """`tirol pascal [<variant> ...] [--all] [--style=<name>] [--open [--no-browser] | --pull [--apply] [--no-fetch]]
    [--shots [--only a,b]]`.

    No names = the base plan; --all = base plan + every variant. --open sends each scene to the local editor (project
    `tirol-<name>`) and opens it; --pull saves the editor's current graph without exporting (pascal_live.py) and prints
    the edits as `tirol op` commands (pascal_pull.py; a dry run); --apply runs them, --no-fetch diffs the graph saved
    by the last pull instead of asking the editor. --style picks the style profile for the wall / frame colours
    (default DEFAULT_STYLE). --shots captures the Blender cameras from the editor's project as PNGs
    (pascal_shots.py; needs `uv run --group shots`): alone it shoots what the editor holds now, with --open it exports
    and pushes first (no system browser); --only limits the cameras.
    """
    from tirol.design.apply import list_variants
    from tirol.pascal_live import PascalError, open_scene
    from tirol.plan import ROOT

    given = args
    args, only = _pop_only(args)
    styles = [a.split("=", 1)[1] for a in args if a.startswith("--style=")]
    style = styles[-1] if styles else DEFAULT_STYLE
    flags = {"--all", "--open", "--pull", "--no-browser", "--apply", "--no-fetch", "--shots"}
    unknown = [a for a in args if a.startswith("-") and a not in flags and not a.startswith("--style=")]
    pull_only = {"--apply", "--no-fetch"} & set(args)
    shots = "--shots" in args
    if (
        unknown
        or ("--open" in args and "--pull" in args)
        or (pull_only and "--pull" not in args)
        or (shots and "--pull" in args)
        or (only is not None and not shots)
    ):
        raise SystemExit(
            "usage: tirol pascal [<variant> ...] [--all] [--style=<name>] "
            f"[--open [--no-browser] | --pull [--apply] [--no-fetch]] [--shots [--only a,b]]  (got {given})"
        )
    names = [a for a in args if not a.startswith("-")]
    if "--all" in args:
        names = ["current", *list_variants()]
    names = names or ["current"]
    try:
        if "--pull" in args:
            from tirol.pascal_pull import pull_ops

            rc = 0
            for n in names:
                try:
                    rc |= pull_ops(n, do_apply="--apply" in args, fetch="--no-fetch" not in args)
                except FileNotFoundError as e:
                    print(f"pascal: {e}")
                    rc |= 2
            if rc:
                raise SystemExit(rc)
            return
        if shots and "--open" not in args:  # shoot what the editor holds now: no export, no push
            from tirol.pascal_shots import shoot

            for n in names:
                print(f"pascal: {shoot(n, only).relative_to(ROOT)}")
            return
        paths = [export_base(style=style) if n == "current" else export_variant(n, style) for n in names]
        for n, p in zip(names, paths, strict=True):
            print(f"pascal: {p.relative_to(ROOT)}")
            if "--open" in args:
                open_scene(n, p, browser="--no-browser" not in args and not shots)
            if shots:
                from tirol.pascal_shots import shoot

                print(f"pascal: {shoot(n, only).relative_to(ROOT)}")
    except ValueError as e:  # --only with an unknown camera
        raise SystemExit(f"pascal: {e}") from None
    except PascalError as e:
        raise SystemExit(f"pascal: {e}") from None
