"""Which pictures build_model.render_all makes for a plan (pure Python, no bpy: tested in tests/test_blender_shots.py)."""

from __future__ import annotations

LABEL_Z_TOP = 2.9  # m, labels are lifted above all geometry for the top view

# (key, resolution, visible wall collection, ceilings?, label z (None = no labels), exterior?)
Shot = tuple[str, tuple[int, int], str, bool, "float | None", bool]


def build_shots(
    cams: dict,
    aspect_top: float,
    *,
    variant: bool = False,
    styled: bool = False,
    only: set[str] | None = None,
    eye_res: tuple[int, int] = (960, 640),
) -> list[Shot]:
    """All shots of this run, or just the `only` ones. `cams` maps camera key -> object with `.get("orientation")`.

    Raises SystemExit when `only` matches no shot at all, so run.py never stamps an empty run as rendered.
    """
    rw = eye_res[0]
    birdseye_res = orbit_res = (rw, round(rw * 3 / 4))  # 4:3 -> 960x720 at default 960x640
    top_h = round(rw * 1.5)  # 1440 at default 960x640 (keeps room labels crisp)
    top: Shot = ("top_ortho", (round(top_h * aspect_top), top_h), "WallsPlanCut", False, LABEL_Z_TOP, False)
    named_eyes = sorted(k for k in cams if k.startswith("eye/"))

    def eye_shots(show_ext: bool) -> list[Shot]:
        def res(k: str) -> tuple[int, int]:
            return (eye_res[1], eye_res[0]) if cams[k].get("orientation") == "portrait" else eye_res

        return [(k, res(k), "Walls", True, None, show_ext) for k in named_eyes]

    if variant:  # labels would float inside furniture in the perspective views: show them only on top
        shots = [top, ("birdseye", birdseye_res, "WallsCutaway", False, None, False)]
        if styled and named_eyes:
            shots += eye_shots(True)
        else:
            shots.append(("eye_level", eye_res, "Walls", True, None, styled))
            if only:
                shots += eye_shots(False)
    else:
        shots = [
            top,
            ("living_to_garden", eye_res, "Walls", True, 0.005, styled),
            ("birdseye_cutaway", birdseye_res, "WallsCutaway", False, 0.005, False),
        ]
        if only:  # base plan: named eye cameras are rendered on request (--only), like in variants
            shots += [(k, eye_res, "Walls", True, None, False) for k in named_eyes]
    if not styled:
        label_z = None if variant else 0.005
        shots += [(k, orbit_res, "WallsCutaway", False, label_z, False) for k in cams if k.startswith("angles/")]
    if not only:
        return shots
    # quick iteration on a few cameras: skip the other shots
    picked = [sh for sh in shots if sh[0] in only or sh[0].split("/")[-1] in only]
    missing = only - {sh[0] for sh in picked} - {sh[0].split("/")[-1] for sh in picked}
    if missing:
        msg = (
            f"--only: no such view in this run: {', '.join(sorted(missing))} (has: {', '.join(sh[0] for sh in shots)})"
        )
        if not picked:
            raise SystemExit(msg)
        print(f"[build_model] WARNING {msg}", flush=True)
    return picked
