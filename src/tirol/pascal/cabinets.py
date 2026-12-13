"""Cabinet run splitting, compartment stacks, and kitchen/island helpers for Pascal export."""

from __future__ import annotations

import math

from tirol.design.kitchen import expand, kitchen_tier, layout_modules, module_label, roles_for
from tirol.design.library import LIBRARY
from tirol.pascal.coords import Scene, _meta, _name, m, nid, yaw

PLINTH = 100  # mm, Pascal's default plinth
COUNTERTOP = 20  # mm, Pascal's default worktop thickness
MAX_RUN_WIDTH = 3000  # mm: Pascal cabinet.width max (schema/nodes/cabinet.js @ core 1.1.6)
MAX_BACK_OVERHANG = 450  # mm: Pascal cabinet.countertopBackOverhang max
# module layout, appliance widths and kitchen item kinds: one shared model (tirol.design.kitchen)
BASE_ROLES = roles_for("base")
TALL_ROLES = roles_for("tall")

# Derived from LibraryItem traits (single source of truth in tirol.design.library)
ISLAND_TYPES = tuple(k for k, it in LIBRARY.items() if it.freestanding)
KITCHEN_TYPES = tuple(
    k for k, it in LIBRARY.items() if not it.freestanding and (it.kitchen_tier is not None or it.tall_unit)
)

_module_label = module_label


def cabinet_materials(key: str) -> tuple[str, str]:
    """(front, worktop) style materials of a kitchen / storage item, as the styled Blender build draws it."""
    lib = LIBRARY.get(key)
    if lib is not None and lib.freestanding:
        return "kitchen_island_fronts", "kitchen_island_worktop"
    if (lib is not None and (lib.kitchen_tier is not None or lib.tall_unit)) or kitchen_tier(key):
        return "kitchen_fronts", "kitchen_worktop"
    return "storage_fronts", "kitchen_worktop"


def _stack(module_id: str, tier: str, roles: list[str], carcass: float) -> list[dict]:
    """Compartments bottom -> top, as Pascal's presets build them (presets.ts / stack.ts)."""

    def c(i: int, kind: str, **kw) -> dict:
        return {"id": f"{module_id}-c{i}", "type": kind, **kw}

    if tier == "wall":
        return [c(0, "door", doorType="double", shelfCount=2)]
    if tier == "tall":
        if "oven" in roles or "oven_compact" in roles:
            stack = [c(0, "drawer", height=0.42, drawerCount=2)]
            if "oven" in roles:
                stack.append(c(len(stack), "oven", height=0.595))
            if "oven_compact" in roles:
                stack.append(c(len(stack), "microwave", height=0.39))
            return [*stack, c(len(stack), "door", doorType="double", shelfCount=2)]
        if "fridge" in roles or "freezer" in roles:
            return [c(0, "fridge-single")]
        return [c(0, "door", doorType="double", shelfCount=4)]
    if "sink" in roles:
        return [c(0, "door", doorType="double"), c(1, "sink", sinkLayout="single")]
    if "hob" in roles and "oven" in roles:  # built-under oven below the hob
        return [
            c(0, "drawer", drawerCount=1),
            c(1, "oven", height=0.595),
            c(
                2,
                "cooktop-induction",
                height=0.08,
                cooktopLayout="induction-4zone",
                cooktopBurnersOn=False,
                cooktopActiveBurners=[],
                cooktopKnobProgress=[],
                cooktopShowGrate=True,
            ),
        ]
    if "oven" in roles:
        return [c(0, "drawer", drawerCount=1), c(1, "oven", height=0.595)]
    if "oven_compact" in roles:
        return [c(0, "drawer", drawerCount=2), c(1, "microwave", height=0.39)]
    if "hob" in roles:
        return [
            c(0, "drawer", drawerCount=2),
            c(
                1,
                "cooktop-induction",
                height=0.08,
                cooktopLayout="induction-4zone",
                cooktopBurnersOn=False,
                cooktopActiveBurners=[],
                cooktopKnobProgress=[],
                cooktopShowGrate=True,
            ),
        ]
    if "dishwasher" in roles:
        return [c(0, "dishwasher", height=round(carcass, 4))]
    return [c(0, "drawer", drawerCount=3)]


def _split_runs(modules: list[dict], width: float) -> list[tuple[float, float, list[dict]]]:
    """Cut a module list into consecutive runs of at most ``MAX_RUN_WIDTH`` (Pascal's schema limit), at module
    boundaries. Returns ``(x0, x1, modules)`` per run in mm from the item's local left end."""
    runs: list[tuple[float, float, list[dict]]] = []
    x0, cur = 0.0, []
    for mod in modules:
        if cur and mod["x0"] + mod["w"] - x0 > MAX_RUN_WIDTH + 1e-6:
            runs.append((x0, mod["x0"], cur))
            x0, cur = mod["x0"], []
        cur.append(mod)
    runs.append((x0, width, cur))
    return runs


def _emit_runs(
    scene: Scene,
    it,
    *,
    key: str,
    label: str,
    tier: str,
    modules: list[dict],
    width: float,
    lx0: float,
    ly: float,
    rotation: float,
    depth: float,
    carcass: float,
    countertop: bool,
    back_overhang: float,
    z_shift: float,
    freestanding: bool,
    meta: dict,
) -> str:
    """One or more Pascal cabinet runs (split at MAX_RUN_WIDTH) for a strip of ``modules`` that starts at item-local
    x ``lx0`` (mm, from the item centre) at item-local depth ``ly``. ``rotation`` = plan degrees of the strip's front.
    Returns the first run's id."""
    a = math.radians(rotation - it.spec.rotation)  # strip direction inside the item frame (0 or 180 deg)
    first = ""
    parts = _split_runs(modules, width)
    for p, (x0, x1, mods) in enumerate(parts):
        rw = x1 - x0
        cx_local = lx0 + (x0 + rw / 2) * math.cos(a)
        wx, wy = it.local_to_world(cx_local, ly)
        suffix = [key] if key else []
        if len(parts) > 1 and p:
            suffix.append(f"part{p + 1}")
        run_id = nid("cabinet", it.id, *suffix)
        first = first or run_id
        name = label if len(parts) == 1 else f"{label} ({p + 1}/{len(parts)})"
        scene.add(
            {
                "id": run_id,
                "type": "cabinet",
                "name": _name(it.id, name),
                "runTier": tier,
                "position": [m(wx), m(it.z0) if tier == "wall" else 0, m(-wy)],
                "rotation": yaw(rotation),
                "width": m(rw),
                "depth": m(depth),
                "carcassHeight": m(carcass),
                "plinthHeight": m(PLINTH) if tier != "wall" else 0,
                "showPlinth": tier != "wall",
                "toeKickDepth": 0.075 if tier != "wall" else 0,
                "withCountertop": countertop,
                "countertopThickness": m(COUNTERTOP) if countertop else 0,
                "countertopOverhang": 0.02 if countertop else 0,
                "countertopBackOverhang": m(back_overhang),
                "withFinishedBack": freestanding,
                "withFinishedEnds": freestanding,
                "children": [],
                "metadata": _meta(it.id, "design", None, **meta, **({"run_part": p + 1} if len(parts) > 1 else {})),
            },
            scene.level_id,
        )
        cab_type = "tall" if tier == "tall" else "base"
        for mod in mods:
            k = modules.index(mod)
            mid = nid("cabinet-module", it.id, f"{key}m{k}" if key else f"m{k}")
            scene.add(
                {
                    "id": mid,
                    "type": "cabinet-module",
                    "name": _name(it.id, f"{key + ' ' if key else ''}{k + 1} {_module_label(tier, mod['roles'])}"),
                    "cabinetType": cab_type,
                    "position": [
                        m(mod["x0"] - x0 + mod["w"] / 2 - rw / 2),
                        m(PLINTH) if tier != "wall" else 0,
                        m(z_shift),
                    ],
                    "rotation": 0,
                    "width": m(mod["w"]),
                    "depth": m(depth),
                    "carcassHeight": m(carcass),
                    "plinthHeight": m(PLINTH) if tier != "wall" else 0,
                    "showPlinth": False,
                    "withCountertop": False,
                    "countertopThickness": 0,
                    "toeKickDepth": 0.075 if tier != "wall" else 0,
                    "stack": _stack(mid, tier, mod["roles"], carcass / 1000),
                    "children": [],
                    "metadata": _meta(
                        it.id,
                        "design",
                        None,
                        module=k,
                        roles=mod["roles"],
                        x0_mm=round(mod["x0"], 1),
                        w_mm=round(mod["w"], 1),
                        **({"part": key} if key else {}),
                    ),
                },
                run_id,
            )
    return first


def add_cabinet_run(
    scene: Scene,
    it,
    tier: str,
    features: list[tuple[str, float]],
    label: str,
    *,
    freestanding: bool = False,
    tirol_type: str | None = None,
) -> str:
    """Pascal cabinet run(s) for placed item ``it``: modules along local x, split into runs of at most
    MAX_RUN_WIDTH. A two-sided island (``back_cabinets``) gets back-facing runs too, each with its own worktop
    (Pascal caps the worktop's back overhang at MAX_BACK_OVERHANG)."""
    w, d, h, z0 = it.w, it.d, it.h, it.z0
    kit = expand(it) if it.lib.kitchen_tier is not None else None
    backs = kit["back"] if kit else []
    depth = kit["front_depth"] if kit else d
    back_overhang = 0.0 if backs or not freestanding else min(MAX_BACK_OVERHANG, d - depth)
    z_shift = (d - depth) / 2  # modules sit at the front of a deeper island footprint; the worktop overhangs behind
    if tier == "base":
        carcass = h - PLINTH - COUNTERTOP
    elif tier == "tall":
        carcass = h - PLINTH
    else:
        carcass = h
    carcass = min(max(carcass, 400), 2400)
    depth = min(max(depth, 300), 1200)
    meta = {
        "tirol_type": tirol_type or it.lib.key,
        "footprint_mm": {"w": w, "d": d, "h": h, "z0": z0},
        "features": [{"role": r, "offset": o} for r, o in features],
    }
    run_id = _emit_runs(
        scene,
        it,
        key="",
        label=label,
        tier=tier,
        modules=kit["modules"] if kit else layout_modules(w, features, tier),
        width=w,
        lx0=-w / 2,
        ly=0.0,
        rotation=it.spec.rotation,
        depth=depth,
        carcass=carcass,
        countertop=tier == "base",
        back_overhang=back_overhang,
        z_shift=z_shift,
        freestanding=freestanding,
        meta=meta,
    )
    y_back0 = -d / 2 + depth  # item-local y of the front row's back face (front = -y)
    for j, b in enumerate(backs):
        bw, bd = b["end"] - b["start"], b["depth"]
        knee = min(MAX_BACK_OVERHANG, max(0.0, d / 2 - (y_back0 + b["offset"] + bd)))  # open worktop beyond
        _emit_runs(
            scene,
            it,
            key=f"back{j}",
            label=f"{label} back {j + 1}",
            tier="base",
            modules=b["modules"],
            width=bw,
            lx0=b["end"] - w / 2,  # the back run faces the other way: its local left end is the stretch's end
            ly=y_back0 + b["offset"] + bd / 2,
            rotation=it.spec.rotation + 180,
            depth=bd,
            carcass=carcass,
            countertop=True,
            back_overhang=knee,
            z_shift=0.0,
            freestanding=True,
            meta={
                "tirol_type": it.lib.key,
                "back_mm": {"start": b["start"], "end": b["end"], "depth": bd, "offset": b["offset"]},
            },
        )
    return run_id
