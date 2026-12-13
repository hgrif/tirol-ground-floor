"""Phase 1 "done when" of docs/pascal_plan.md: a pushed variant shows everything in its item list.

Every item / fixture / wall / opening / room of an active plan must be a scene node (`metadata.tirol_id`) or be in the
scene's `skipped` list; every skip must be allow-listed here with a reason. A new, unexpected skip fails the test.
Every key in `tirol.design.library.LIBRARY` must also be explicitly classified in Pascal so nothing silently falls
through into a parametric kitchen cabinet box.
"""

from __future__ import annotations

import pytest

from tirol.design.apply import apply_variant, base_items, list_variants, load_variant
from tirol.design.kitchen import RUN_TIERS, SINGLE_UNITS
from tirol.design.library import LIBRARY, is_person
from tirol.pascal import (
    BOX_CABINETS,
    CATALOG,
    ITEM_MAP,
    OWN_GLBS,
    SKIPPED,
    WALL_GLBS,
    build_scene,
    classify_library_key,
)
from tirol.plan import Plan

PLAN_NAMES = ["current", *sorted(list_variants())]

# library key / fixture kind -> why it is not in the Pascal scene (scale figures are allowed implicitly)
EXPECTED_SKIPS = {
    "slat_screen": "slatted screen on a counter: no Pascal equivalent (needs design judgement)",
    "styling": "loose styling piece of the decor part (cushion, vase): Blender renders only",
    "bike_parking": "parking place, not an object",
    "curtain": "decor curtain panel: Blender renders only (no Pascal curtain model)",
    "wall_tiles": "8 mm tiled wall finish layer: Blender renders only (no Pascal tile overlay)",
    "ceiling_koof": "fixture (ceiling box): no clearly-right Pascal node for a 300 mm ceiling soffit box",
}


@pytest.fixture(scope="session")
def scenes() -> dict[str, tuple[Plan, list]]:
    plan = Plan.load()
    out: dict[str, tuple[Plan, list]] = {"current": (plan, base_items(plan))}
    for name in sorted(list_variants()):
        av = apply_variant(load_variant(name))
        out[name] = (av.plan, av.items)
    return out


@pytest.fixture(scope="session")
def exported_scenes(scenes) -> dict[str, tuple[Plan, list, dict]]:
    return {name: (plan, items, build_scene(plan, items, name)) for name, (plan, items) in scenes.items()}


@pytest.fixture(params=PLAN_NAMES)
def exported(request, exported_scenes):
    plan, items, scene = exported_scenes[request.param]
    return request.param, plan, items, scene


def _has(tirol_ids: set[str], ident: str) -> bool:
    return ident in tirol_ids or any(t.startswith(ident) for t in tirol_ids)  # walls / openings are split in segments


def test_every_plan_element_is_exported_or_allow_listed_as_skipped(exported):
    name, plan, items, scene = exported
    ids = {n["metadata"]["tirol_id"] for n in scene["nodes"].values() if n.get("metadata", {}).get("tirol_id")}
    skipped = {s["id"]: s for s in scene["nodes"]["site_tirol-104"]["metadata"]["tirol_export"]["skipped"]}

    unexpected = []
    for it in items:
        if it.id in ids:
            continue
        if not (is_person(it.lib.key) or it.lib.key in EXPECTED_SKIPS) or it.id not in skipped:
            unexpected.append((it.id, it.lib.key, skipped.get(it.id, {}).get("reason")))
    for f in plan.fixtures:
        if f.get("stair") or _has(ids, f["id"]):
            continue
        if f["kind"] not in EXPECTED_SKIPS or f["id"] not in skipped:
            unexpected.append((f["id"], f["kind"], skipped.get(f["id"], {}).get("reason")))
    for kind, elems in (("wall", plan.walls), ("opening", plan.openings), ("room", plan.rooms)):
        for e in elems:
            if not _has(ids, e["id"]):
                unexpected.append((e["id"], kind, "not exported and not skipped"))
    assert not unexpected, (name, unexpected)
    # the skipped list only names things that really are absent
    assert not [i for i in skipped if i in ids], name


def test_every_library_key_is_explicitly_classified_in_pascal():
    """Every key in LIBRARY must be explicitly classified (never silently falling through to a kitchen cabinet box)."""
    classified_tables = (
        set(ITEM_MAP)
        | set(OWN_GLBS)
        | set(WALL_GLBS)
        | set(BOX_CABINETS)
        | set(SKIPPED)
        | set(RUN_TIERS)
        | set(SINGLE_UNITS)
    )
    unclassified = [k for k in LIBRARY if not is_person(k) and k not in classified_tables]
    assert unclassified == [], f"LIBRARY keys missing explicit Pascal mapping: {unclassified}"
    assert [k for k in LIBRARY if classify_library_key(k) is None] == []

    # Every own/wall GLB must also have a catalogue fallback in ITEM_MAP in case the GLB is absent
    missing_fallbacks = [k for k in (*OWN_GLBS, *WALL_GLBS) if k not in ITEM_MAP]
    assert missing_fallbacks == [], f"GLB keys missing ITEM_MAP fallback: {missing_fallbacks}"

    # Every ITEM_MAP target must exist in Pascal's CATALOG
    bad_targets = {k: v for k, v in ITEM_MAP.items() if v not in CATALOG}
    assert bad_targets == {}, f"ITEM_MAP points at unknown CATALOG entries: {bad_targets}"

    # EXPECTED_SKIPS must not carry stale library keys that are actually exported (e.g. pendant_light, wall_art)
    stale_skips = [k for k in EXPECTED_SKIPS if k in LIBRARY and k not in SKIPPED]
    assert stale_skips == [], f"stale EXPECTED_SKIPS entries that are no longer skipped: {stale_skips}"
