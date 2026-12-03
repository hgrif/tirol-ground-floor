"""Every file in model/variants/ must be a valid, applicable variant; the worked examples must pass the checks."""

import json

import pytest

from tirol.design.apply import VARIANTS_DIR, apply_variant, list_variants, load_variant
from tirol.design.library import LIBRARY

VARIANT_FILES = sorted(p for p in VARIANTS_DIR.glob("*.json") if not p.name.endswith(".schema.json"))
EXAMPLES = [p.stem for p in VARIANT_FILES if json.loads(p.read_text()).get("status") == "example"]


def test_there_are_example_variants():
    assert len(EXAMPLES) >= 3, f"expected >= 3 example variants in {VARIANTS_DIR}"
    assert set(EXAMPLES) <= set(list_variants())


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
    assert len(av.items) == len(v.items)


@pytest.mark.parametrize("path", VARIANT_FILES, ids=lambda p: p.stem)
def test_added_doors_have_a_swing(path):
    v = load_variant(path)
    missing = [o.id for o in v.openings_add if o.kind in ("door", "door_pair") and o.swing is None]
    assert not missing, f"doors without swing: {missing}"


@pytest.mark.parametrize("name", EXAMPLES)
def test_example_has_no_check_errors(name):
    from tirol.design.checks import check_variant

    report = check_variant(apply_variant(load_variant(name)))
    errors = [f for f in report.findings if f.severity == "error"]
    assert not errors, f"{name}: check-variant reports errors (run `uv run tirol check-variant {name}`):\n" + "\n".join(
        f"  - {f.check}: {f.message}" for f in errors
    )
