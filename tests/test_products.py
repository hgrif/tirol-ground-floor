"""Product registry (model/products/), photo choice per camera angle, camera visibility and mood wiring."""

from __future__ import annotations

import json

import pytest
from PIL import Image

from tirol.plan import ROOT
from tirol.products import (
    Photo,
    Product,
    add_photo,
    check_all,
    choose_photo,
    implied_products,
    lens_links,
    load_products,
    variant_report,
    view_angle,
)
from tirol.style import gemini
from tirol.style.visibility import _blender_constant, camera_spec, half_hfov_deg, visible_items


def _geo(name: str) -> dict:
    return json.loads((ROOT / "derived" / name / "geometry.json").read_text())


def test_registry_has_no_errors():
    errors, _ = check_all()
    assert errors == []


def test_registry_covers_owner_picks():
    products = load_products()
    keys = {k for p in products.values() for k in p.library_keys}
    assert {"sofa_fat_joe", "armchair_luca", "armchair_evani", "armchair_plump", "dining_chair"} <= keys
    assert products["floor_kubus_oak"].style_material == "floor"


def test_view_angle_uses_item_front():
    basin = {"center": [3550.0, 125.0], "rotation_deg": 180.0}  # against the front facade, facing +y
    assert view_angle(basin, (3550.0, 3000.0)) == pytest.approx(0.0, abs=1e-6)
    assert view_angle(basin, (3550.0, -3000.0)) == pytest.approx(180.0, abs=1e-6)
    assert view_angle(basin, (6550.0, 125.0)) == pytest.approx(90.0, abs=1e-6)


def _product(tmp_path, views):
    photos = []
    for i, (view, ctx) in enumerate(views):
        f = tmp_path / f"{i}_{view}.jpg"
        Image.new("RGB", (10, 10)).save(f)
        photos.append(Photo(path=f.name, view=view, context=ctx))
    return Product(id="x", name="X", photos=photos)


def test_choose_photo_matches_angle(tmp_path):
    p = _product(tmp_path, [("front", "in_situ"), ("front", "cutout"), ("three_quarter", "cutout"), ("back", "cutout")])
    assert choose_photo(p, 5, tmp_path).path == "1_front.jpg"  # front, cutout preferred over in situ
    assert choose_photo(p, 50, tmp_path).view == "three_quarter"
    assert choose_photo(p, 90, tmp_path).view == "three_quarter"  # no side photo
    assert choose_photo(p, 170, tmp_path).view == "back"
    only_front = _product(tmp_path, [("front", "cutout")])
    assert choose_photo(only_front, 170, tmp_path).view == "front"  # fallback: any photo beats none


def test_implied_chairs_only_without_own_chairs():
    products = load_products()
    cubu = [products["dining_chair_cubu"]]
    table = {"type": "dining_table_8", "center": [0, 0]}
    assert implied_products([table], cubu) == [(cubu[0], table)]
    chair = {"type": "dining_chair", "center": [0, 0]}
    assert implied_products([table, chair], cubu) == []


def test_variant_report_marks_products_and_generics():
    rows = {r["type"]: r for r in variant_report(_geo("optie_3"), load_products())}
    assert rows["sofa_fat_joe"]["product"] == "sofa_fat_joe"
    assert "l_leg" in rows["sofa_fat_joe"]["dims"]  # estimated dimension surfaced
    assert rows["dining_table_organic"]["product"] == "dining_table_organic"  # owner pick 2026-12-10
    assert rows["dining_table_organic"]["dims"].startswith("estimated only")  # real dimensions unknown


def test_add_photo_copies_and_records(tmp_path):
    src = tmp_path / "in.png"
    Image.new("RGB", (10, 10)).save(src)
    pf = tmp_path / "model" / "products" / "x.json"
    pf.parent.mkdir(parents=True)
    pf.write_text(json.dumps({"id": "x", "name": "X"}))
    p = Product(id="x", name="X", path=pf)
    ph = add_photo(
        p, str(src), "side", method="reverse_image_search", source_url="https://example.com/p", root=tmp_path
    )
    assert ph.path == "data/products/x/01_side.png" and (tmp_path / ph.path).is_file()
    saved = json.loads(pf.read_text())["photos"][0]
    assert saved["view"] == "side" and saved["method"] == "reverse_image_search"


def test_lens_links_encode_url():
    links = lens_links("https://shop.example/a b.jpg?x=1")
    assert links["google_lens"].endswith("https%3A%2F%2Fshop.example%2Fa%20b.jpg%3Fx%3D1")


def test_blender_camera_constants_parse():
    assert "dining_to_shed" in _blender_constant("DEFAULT_NAMED_CAMERAS")
    assert _blender_constant("DEFAULT_EYE_LEVEL")["lens"] > 0


def test_hfov():
    assert half_hfov_deg(18.0, 1.5) == pytest.approx(45.0)
    assert half_hfov_deg(18.0, 0.5) < half_hfov_deg(18.0, 1.5)  # portrait: sensor fits the height


def test_visibility_living_front_optie_3():
    geo = _geo("optie_3")
    assert camera_spec(geo, "living_front") is not None
    seen = {it["type"] for it, _ in visible_items(geo, "living_front", 1.5)}
    assert "sofa_fat_joe" in seen
    assert "dining_chair" not in seen  # behind the camera, in the extension
    assert visible_items(geo, "no_such_camera") == []


def test_mood_instruction_lists_product_photos(tmp_path):
    base = tmp_path / "eye.png"
    Image.new("RGB", (960, 640)).save(base)
    prod = tmp_path / "cubu.jpg"
    Image.new("RGB", (10, 10)).save(prod)
    job = gemini.MoodJob(
        variant="v",
        style="tirol_main",
        camera="dining_wide",
        base_render=base,
        prompt="P\n",
        prompt_source="test",
        references=[],
        samples=[],
        exterior=[],
        out_mood=tmp_path / "m.png",
        products=[("Mondo 'Cubu' = the dining chairs; front view", prod)],
    )
    assert job.images == [base, prod] and job.n_images == 2
    assert "Image 2: product photo — Mondo 'Cubu'" in gemini.full_instruction(job)


def test_product_refs_for_dining_camera():
    base = ROOT / "derived" / "optie_2" / "views" / "tirol_main" / "eye" / "dining_wide.png"
    if not base.is_file():
        pytest.skip("no styled base render")
    refs = gemini.product_refs(_geo("optie_2"), "dining_wide", base)
    assert any("Cubu" in d for d, _ in refs)
    assert len(refs) <= gemini.MAX_PRODUCT_PHOTOS


def test_load_product_rejects_unknown_fields(tmp_path):
    from pydantic import ValidationError

    from tirol.products import load_product

    bad_top = tmp_path / "bad_top.json"
    bad_top.write_text(json.dumps({"id": "bad_top", "name": "Bad", "typo_field": 123}), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_product(bad_top)

    bad_photo = tmp_path / "bad_photo.json"
    bad_photo.write_text(
        json.dumps({"id": "bad_photo", "name": "Bad", "photos": [{"path": "a.jpg", "view": "front", "extra": 1}]}),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        load_product(bad_photo)

    bad_path = tmp_path / "bad_path.json"
    bad_path.write_text(json.dumps({"id": "bad_path", "name": "Bad", "path": "/tmp/x"}), encoding="utf-8")
    with pytest.raises(ValueError, match="unexpected field 'path'"):
        load_product(bad_path)


def test_add_photo_avoids_collision_and_requires_path(tmp_path):
    src = tmp_path / "in.png"
    Image.new("RGB", (10, 10)).save(src)
    pf = tmp_path / "model" / "products" / "x.json"
    pf.parent.mkdir(parents=True)
    pf.write_text(json.dumps({"id": "x", "name": "X"}), encoding="utf-8")

    # Existing photo 02_side.png with gap (no 01_*): next photo must be 03_side.png, not overwrite 02_side.png.
    existing_dir = tmp_path / "data" / "products" / "x"
    existing_dir.mkdir(parents=True)
    existing_file = existing_dir / "02_side.png"
    existing_file.write_bytes(b"original-bytes")

    p = Product(id="x", name="X", path=pf)
    ph = add_photo(p, str(src), "side", root=tmp_path)
    assert ph.path == "data/products/x/03_side.png"
    assert existing_file.read_bytes() == b"original-bytes"

    no_path = Product(id="x", name="X")
    with pytest.raises(ValueError, match="no file path"):
        add_photo(no_path, str(src), "front", root=tmp_path)


def test_add_photo_atomic_url_download_cleans_up_on_error(tmp_path, monkeypatch):
    import urllib.request

    pf = tmp_path / "model" / "products" / "x.json"
    pf.parent.mkdir(parents=True)
    pf.write_text(json.dumps({"id": "x", "name": "X"}), encoding="utf-8")
    p = Product(id="x", name="X", path=pf)

    class _FailingStream:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _n=-1):
            raise OSError("connection dropped")

    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: _FailingStream())
    with pytest.raises(OSError, match="connection dropped"):
        add_photo(p, "https://example.com/chair.jpg", "front", root=tmp_path)
    assert list((tmp_path / "data" / "products" / "x").iterdir()) == []


def test_variant_report_implied_product_computes_dims():
    est_only = Product(
        id="chair_est",
        name="Est Chair",
        kind="furniture",
        status="owner_pick",
        implied_by=["dining_table"],
        dimensions_mm={"estimated": {"w": 500, "d": 500}},
        model3d={"kind": "procedural"},
    )
    unknown = Product(
        id="chair_unk",
        name="Unk Chair",
        kind="furniture",
        status="owner_pick",
        implied_by=["dining_table"],
        model3d={"kind": "procedural"},
    )
    geo = {"items": [{"type": "dining_table_8", "center": [0, 0]}]}
    rows = {r["product"]: r for r in variant_report(geo, {"chair_est": est_only, "chair_unk": unknown})}
    assert rows["chair_est"]["dims"] == "estimated only (w, d)"
    assert rows["chair_unk"]["dims"] == "unknown"


def test_print_variant_empty_and_main_rejects_unknown_flags(tmp_path, monkeypatch, capsys):
    from tirol import paths
    from tirol import products as products_mod

    geo_path = tmp_path / "empty_v" / "geometry.json"
    geo_path.parent.mkdir(parents=True)
    geo_path.write_text(json.dumps({"items": []}), encoding="utf-8")
    real_outputs = paths.outputs
    monkeypatch.setattr(paths, "outputs", lambda name: real_outputs(name, derived=tmp_path))
    assert products_mod._print_variant("empty_v") == 0
    assert "0 of 0 item types" in capsys.readouterr().out

    with pytest.raises(SystemExit, match="unknown option: --bogus"):
        products_mod.main(["--bogus"])
