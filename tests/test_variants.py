"""Every file in model/variants/ must be a valid, applicable variant."""

import pytest

from tirol.design.apply import VARIANTS_DIR, apply_variant, list_variants, load_variant
from tirol.design.library import LIBRARY

VARIANT_FILES = sorted(p for p in VARIANTS_DIR.glob("*.json") if not p.name.endswith(".schema.json"))


def test_there_are_variants():
    assert VARIANT_FILES, f"no variants in {VARIANTS_DIR}"
    assert {p.stem for p in VARIANT_FILES} <= set(list_variants())


@pytest.mark.parametrize("path", VARIANT_FILES, ids=lambda p: p.stem)
def test_variant_loads_and_applies(path):
    v = load_variant(path)  # pydantic validation + name == file stem
    assert v.status in ("example", "owner_sketch", "draft")
    if v.status == "example":
        assert "EXAMPLE" in v.title, "example titles must say EXAMPLE (not the owner's design)"
        assert v.description and v.assumptions and v.structural_notes
    if v.status == "owner_sketch":
        assert v.source_sketch, "owner_sketch variants must reference their sketch in data/schetsen/"
    ids = [it.id for it in v.items]
    assert len(ids) == len(set(ids)), f"duplicate item ids: {sorted({i for i in ids if ids.count(i) > 1})}"
    unknown = sorted({it.type for it in v.items} - set(LIBRARY))
    assert not unknown, f"unknown library types: {unknown}"
    av = apply_variant(v)
    n_base = len([i for i in av.base.items if i["id"] not in v.items_remove])
    assert len(av.items) == n_base + len(v.items)


@pytest.mark.parametrize("path", VARIANT_FILES, ids=lambda p: p.stem)
def test_added_doors_have_a_swing(path):
    v = load_variant(path)
    missing = [o.id for o in v.openings_add if o.kind in ("door", "door_pair") and o.swing is None]
    assert not missing, f"doors without swing: {missing}"


def test_base_items_are_inherited_and_removable():
    from tirol.design.model import Variant
    from tirol.export import export_geometry

    v = Variant.model_validate({"name": "t", "title": "test", "status": "draft"})
    av = apply_variant(v)
    base_ids = [i["id"] for i in av.base.items]
    assert {"I_wc_toilet", "I_wc_fontein"} <= set(base_ids)
    assert [it.id for it in av.items][: len(base_ids)] == base_ids
    assert all(it.room == "R_toilet" for it in av.items if it.id.startswith("I_wc_"))
    # the base geometry.json carries the existing fittings too
    assert {i["id"] for i in export_geometry(av.base, out=None)["items"]} == set(base_ids)

    v2 = Variant.model_validate({**v.model_dump(by_alias=True, exclude_none=True), "items_remove": ["I_wc_fontein"]})
    assert "I_wc_fontein" not in {it.id for it in apply_variant(v2).items}
    bad = Variant.model_validate({**v.model_dump(by_alias=True, exclude_none=True), "items_remove": ["nope"]})
    with pytest.raises(KeyError):
        apply_variant(bad)


def test_meterkast_door_has_a_closed_leaf():
    from tirol.export import export_geometry
    from tirol.plan import Plan

    box = next(b for b in export_geometry(Plan.load(), out=None)["openings"] if b["id"] == "O_meterkast")
    assert box["leaf"] == "closed" and box["swing"]["into"] in ("left", "right")
