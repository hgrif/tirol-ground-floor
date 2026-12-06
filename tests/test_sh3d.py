"""Sweet Home 3D export: coordinates, angles, wall centrelines and file determinism."""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
import zipfile

import pytest
from shapely.geometry import LineString

from tirol.design.apply import apply_variant, list_variants, load_variant
from tirol.design.library import is_person
from tirol.plan import Plan
from tirol.sh3d import _models, angle_to_sh3d, centreline, to_sh3d, write_sh3d


def _home(tmp_path, plan, items, name="t"):
    out = write_sh3d(plan, items, name, tmp_path / f"{name}.sh3d")
    with zipfile.ZipFile(out) as z:
        return out, z.namelist(), ET.fromstring(z.read("Home.xml"))


def test_to_sh3d_flips_y_and_converts_to_cm():
    assert to_sh3d(5200, 8400) == (520.0, -840.0)


@pytest.mark.parametrize("deg", [0, 90, 180, 270, 9.4])
def test_angle_maps_item_front(deg):
    """An item's front (local -y in the plan) must land on SH3D's front (local +y) after the y flip."""
    a = math.radians(deg)
    plan_front = (math.sin(a), -math.cos(a))  # (0, -1) rotated CCW by a
    s = angle_to_sh3d(a)
    sh3d_front = (-math.sin(s), math.cos(s))  # (0, +1) rotated by SH3D's angle
    assert sh3d_front[0] == pytest.approx(plan_front[0], abs=1e-6)
    assert sh3d_front[1] == pytest.approx(-plan_front[1], abs=1e-6)  # y flipped


@pytest.mark.parametrize("grow", ["left", "right"])
def test_centreline_is_half_thickness_from_face(grow):
    path = [[0, 0], [1000, 0], [1000, 800], [1600, 1400]]
    cl = centreline(path, 200, grow)
    for i in range(len(path) - 1):  # each centreline segment runs parallel to its face segment at 100 mm
        face_line = LineString([path[i], path[i + 1]])
        p, q = LineString([cl[i], cl[i + 1]]).boundary.geoms
        (fx1, fy1), (fx2, fy2) = path[i], path[i + 1]
        for pt in (p, q):  # distance to the infinite face line
            cross = (fx2 - fx1) * (pt.y - fy1) - (fy2 - fy1) * (pt.x - fx1)
            assert abs(cross) / face_line.length == pytest.approx(100, abs=0.01)
    side = 1 if grow == "left" else -1
    assert cl[0][1] == pytest.approx(100 * side)


def test_base_plan_export(tmp_path):
    from tirol.design.apply import base_items

    plan = Plan.load()
    _, names, root = _home(tmp_path, plan, base_items(plan))
    for model in root.iter():
        if "model" in model.attrib:
            assert model.get("model") in names
    segs = sum(len(w["path"]) - 1 for w in plan.walls)
    assert len(root.findall("wall")) == segs
    assert len(root.findall("doorOrWindow")) == len(plan.openings)
    assert len(root.findall("room")) == len(plan.rooms)
    ids = [e.get("id") for e in root if e.get("id")]
    assert len(ids) == len(set(ids)), "SH3D ids must be unique"


@pytest.mark.parametrize("name", list_variants())
def test_variant_items_round_trip(tmp_path, name):
    av = apply_variant(load_variant(name))
    _, _, root = _home(tmp_path, av.plan, av.items, name)
    by_id = {e.find("property[@name='tirol_id']").get("value"): e for e in root.findall("pieceOfFurniture")}
    for it in av.items:
        if is_person(it.lib.key):
            assert it.id not in by_id
            continue
        e = by_id[it.id]
        assert float(e.get("x")) * 10 == pytest.approx(it.spec.x, abs=0.1)
        assert -float(e.get("y")) * 10 == pytest.approx(it.spec.y, abs=0.1)
        assert float(e.get("width")) * 10 == pytest.approx(it.w, abs=0.1)
        assert float(e.get("elevation")) * 10 == pytest.approx(it.z0, abs=0.1)
        assert math.degrees(-float(e.get("angle"))) % 360 == pytest.approx(it.spec.rotation % 360, abs=1e-3)


def test_export_is_deterministic(tmp_path):
    plan = Plan.load()
    a = write_sh3d(plan, [], "x", tmp_path / "a.sh3d").read_bytes()
    b = write_sh3d(plan, [], "x", tmp_path / "b.sh3d").read_bytes()
    assert a == b


def test_content_digests_cover_every_model(tmp_path):
    """Sweet Home 3D de-duplicates contents by these digests: without a correct entry every piece gets one model."""
    import base64
    import hashlib

    out = write_sh3d(Plan.load(), [], "x", tmp_path / "x.sh3d")
    with zipfile.ZipFile(out) as z:
        text = z.read("ContentDigests").decode()
        assert text.startswith("ContentDigests-Version: 1")
        digests = dict(
            zip(*[iter([ln.split(": ", 1)[1] for ln in text.splitlines()[1:] if ": " in ln])] * 2, strict=True)
        )
        models = {e.get("model") for e in ET.fromstring(z.read("Home.xml")).iter() if e.get("model")}
        assert models <= digests.keys()
        assert len({digests[m] for m in models}) == len(models), "models must differ, or SH3D merges them"
        for entry, digest in digests.items():
            assert "/" not in entry, "single-file contents live at the zip root"
            assert base64.b64encode(hashlib.sha1(z.read(entry)).digest()).decode() == digest


def test_obj_models_index_valid_vertices():
    for entry, text in _models().items():
        if not entry.endswith(".obj"):
            continue
        n = sum(1 for line in text.splitlines() if line.startswith("v "))
        idx = [int(i) for line in text.splitlines() if line.startswith("f ") for i in line.split()[1:]]
        assert idx and max(idx) <= n and min(idx) >= 1, entry
