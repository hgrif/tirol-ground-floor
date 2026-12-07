"""Try finishes through the LOCAL MCP: parquet floor in the main rooms, soft-white interior wall faces; save as a draft."""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from client import MCP


def txt(r):
    return " ".join(
        c.get("text", "") for c in r.get("result", {}).get("content", []) if c.get("type") == "text"
    ) or json.dumps(r.get("error"))


m = MCP()
print("load", txt(m.call("load_scene", {"id": "tirol-optie-2"}))[:200])
z = json.loads(txt(m.call("get_zones", {})))
zones = z.get("zones", z) if isinstance(z, dict) else z
ids = [(x.get("id"), x.get("name")) for x in zones]
print("zones", ids)
for zid, name in ids:
    if any(k in (name or "") for k in ("Kitchen", "Dining", "Living", "Sitting")):
        r = m.call(
            "set_zone_intent", {"zoneId": zid, "patch": {"floor": {"finish": "library:wood-hungarianparquet10"}}}
        )
        print("floor", name, txt(r)[:200])
w = json.loads(txt(m.call("get_walls", {})))
walls = w.get("walls", w) if isinstance(w, dict) else w
wids = [x.get("id") for x in walls]
ok, bad = 0, []
for wid in wids:
    r = m.call("paint", {"targets": [wid], "role": "interior", "material": "library:preset-softwhite"})
    t = txt(r)
    if '"error"' in t or "error" in r:
        bad.append(wid)
    else:
        ok += 1
print("walls painted", ok, "skipped (side unknown etc.)", len(bad), bad[:12])
st = json.loads(txt(m.call("get_project_status", {"id": "tirol-optie-2"})))
print("status before save: version", st.get("version"), "draft", st.get("draftVersion"))
r = m.call(
    "save_scene",
    {
        "name": "Tirol 104 · optie_2",
        "id": "tirol-optie-2",
        "saveMode": "draft",
        "expectedVersion": st.get("draftVersion") or st.get("version"),
    },
)
print("save", txt(r)[:400])
sys.stdout.flush()
m.p.kill()
os._exit(0)
