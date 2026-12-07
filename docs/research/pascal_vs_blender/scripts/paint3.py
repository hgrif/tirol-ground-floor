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
m.call("load_scene", {"id": "tirol-optie-2"})
cabs = [
    "cabinet_k-island",
    "cabinet_k-island-part2",
    "cabinet_k-island-back0",
    "cabinet_k-island-back1",
    "cabinet_k-island-back2",
]
print("front", txt(m.call("paint", {"targets": cabs, "role": "front", "color": "#3f5a4a", "exact": True}))[:300])
print("top", txt(m.call("paint", {"targets": cabs, "role": "countertop", "material": "library:wood-finewood27"}))[:300])
print("version", json.loads(txt(m.call("get_project_status", {"id": "tirol-optie-2"}))).get("version"))
sys.stdout.flush()
m.p.kill()
os._exit(0)
