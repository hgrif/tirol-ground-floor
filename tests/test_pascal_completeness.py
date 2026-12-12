"""Phase 1 "done when" of docs/pascal_plan.md: a pushed variant shows everything in its item list.

Every item / fixture / wall / opening / room of an active plan must be a scene node (`metadata.tirol_id`) or be in the
scene's `skipped` list; every skip must be allow-listed here with a reason. A new, unexpected skip fails the test.
"""

from __future__ import annotations

import pytest

from tirol.design.apply import apply_variant, base_items, list_variants, load_variant
from tirol.design.library import is_person
from tirol.pascal import build_scene
from tirol.plan import Plan

ACTIVE = list_variants()

# library key / fixture kind -> why it is (still) not in the Pascal scene (scale figures are allowed implicitly)
EXPECTED_SKIPS = {
    "pendant_light": "hosted (ceiling item): needs a ceiling host, in progress elsewhere",
    "wall_art": "hosted (wall item): needs a wall host, in progress elsewhere",
    "slat_screen": "slatted screen on a counter: no Pascal equivalent (needs design judgement)",
    "styling": "loose styling piece of the decor part (cushion, vase): Blender renders only",
    "bike_parking": "parking place, not an object",
    "ceiling_koof": "fixture (ceiling box): no clearly-right Pascal node for a 300 mm ceiling soffit box",
}


def _scenes():
    plan = Plan.load()
    yield "current", plan, base_items(plan)
    for name in ACTIVE:
        av = apply_variant(load_variant(name))
        yield name, av.plan, av.items


SCENES = {name: (plan, items) for name, plan, items in _scenes()}


@pytest.fixture(scope="module", params=sorted(SCENES))
def exported(request):
    plan, items = SCENES[request.param]
    return request.param, plan, items, build_scene(plan, items, request.param)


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
