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
