"""Render Pascal views matching the Blender cameras via the LOCAL Pascal MCP (view_scene).
usage: render.py <worktree> <outdir> [lighting] [names...]"""

import base64
import json
import math
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from client import MCP

wt, out = sys.argv[1], sys.argv[2]
lighting = sys.argv[3] if len(sys.argv) > 3 else "day"
only = set(sys.argv[4:])
os.makedirs(out, exist_ok=True)

var = json.loads(Path(f"{wt}/model/variants/optie_2.json").read_text())
cams = dict(var["cameras"])
cams["dining_to_shed"] = {"location": [-200.0, 10150.0, 1550.0], "target": [6160.0, 9700.0, 1050.0], "lens": 34.0}
cams["eye_level"] = var["camera"]
fp = json.loads(Path(f"{wt}/derived/optie_2/geometry.json").read_text())["footprint"]
xs, ys = [p[0] for p in fp], [p[1] for p in fp]
minx, miny, maxx, maxy = min(xs), min(ys), max(xs), max(ys)
cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
# Blender bird's-eye: loc (cx-8, miny-8, 14) m, target (cx, cy-0.3, 0), lens 38, 960x720
cams["birdseye"] = {
    "location": [cx - 8000, miny - 8000, 14000],
    "target": [cx, cy - 300, 0],
    "lens": 38.0,
    "aspect": 4 / 3,
}


def p(v):  # plan mm (x, y, z-up) -> Pascal m [x, height, -y]
    return [v[0] / 1000, v[2] / 1000, -v[1] / 1000]


def vfov(lens, aspect):  # Blender sensor 36 mm, AUTO fit -> horizontal for landscape
    h = 2 * math.atan(18 / lens)
    return math.degrees(2 * math.atan(math.tan(h / 2) / aspect))


m = MCP()
r = m.call("load_scene", {"id": "tirol-optie-2"})
print("load:", json.dumps(r)[:300])
log = {}
for name, c in cams.items():
    if only and name not in only:
        continue
    aspect = c.get("aspect", 1.5)
    args = {
        "camera": {
            "position": p(c["location"]),
            "target": p(c["target"]),
            "fov": round(vfov(c["lens"], aspect), 2),
            "aspect": aspect,
        },
        "lighting": lighting,
        "maxPx": 1920,
    }
    if name == "birdseye":
        args["interior"] = {"levelId": "level_ground"}
    for attempt in range(6):
        t0 = time.time()
        r = m.call("view_scene", args)
        dt = time.time() - t0
        content = r.get("result", {}).get("content", [])
        imgs = [x for x in content if x.get("type") == "image"]
        texts = [x["text"] for x in content if x.get("type") == "text"]
        if imgs:
            break
        print(name, "attempt", attempt, (texts or r.get("error")), flush=True)
        if "busy" not in json.dumps(r):
            break
        time.sleep(5)
    if imgs:
        fn = f"{out}/{name}_{lighting}.png"
        Path(fn).write_bytes(base64.b64decode(imgs[0]["data"]))
        print(name, "ok", round(dt, 1), "s", imgs[0].get("mimeType"), fn, "|", " ".join(texts)[:300], flush=True)
    log[name] = {"args": args, "seconds": round(dt, 1), "ok": bool(imgs), "text": " ".join(texts)[:600]}
Path(f"{out}/views_{lighting}.json").write_text(json.dumps(log, indent=1))
sys.stdout.flush()
m.p.kill()
os._exit(0)
