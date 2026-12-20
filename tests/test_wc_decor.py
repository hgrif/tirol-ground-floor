"""The shared WC part carries the adopted bold_wc dressing (terracotta tiles, marbled paper, orange bowl, mirror)."""

import json
from pathlib import Path

PART = Path(__file__).resolve().parents[1] / "model/parts/wc/koof_cabinets_tiles.json"


def test_wc_part_dressed():
    items = {i["id"]: i for i in json.loads(PART.read_text())["items"]}
    assert items["I_wc_toilet_new"]["color"] == "#DD6B2C"
    assert "I_wc_tiles" not in items
    surfaces = {
        i["prop"].get("surface") for i in items.values() if i["type"] == "styling" and i["prop"]["kind"] == "wall_panel"
    }
    assert surfaces == {"terracotta", "marbled"}
    assert items["WC_mirror"]["prop"]["kind"] == "mirror"


def test_wc_fitout_meets_measured_koof_and_ceiling():
    """Cabinet runs up to the measured ceiling koof; the side papers reach the measured WC ceiling (2026-12-10)."""
    plan = json.loads((PART.parents[3] / "model/plan.json").read_text())
    koof = next(f for f in plan["fixtures"] if f["id"] == "F_wc_ceiling_koof")
    ceiling = next(r for r in plan["rooms"] if r["id"] == "R_toilet")["ceiling_height"]
    items = {i["id"]: i for i in json.loads(PART.read_text())["items"]}
    top = lambda i: items[i]["z0"] + items[i]["h"]  # noqa: E731
    assert top("I_wc_cabinet") == koof["z0"]
    assert top("WC_paper_b") == koof["z0"]
    assert top("WC_paper_l") == top("WC_paper_r") == ceiling
