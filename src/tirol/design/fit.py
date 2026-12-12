"""`tirol fit …`: does it fit? — **fits / does not fit / insufficient evidence** plus one next action.

    tirol fit place optie_2 fridge_column --x 4880 --y 6200 --rot 270     any `tirol op` command, evaluated in memory
    tirol fit move-item optie_2 K_island --dy 150
    tirol fit add-appliance optie_2 K_run_sink hob --offset 300
    tirol fit item optie_2 K_island                                        an item as it stands now

Nothing is written. The verdict:

- **does not fit**: a check error involves the item (or, for a kitchen item, the kitchen checks newly fail) and the
  margins are larger than the walls' measurement uncertainty, so measuring will not save it;
- **insufficient evidence**: the item's footprint or clearance zones come closer to (or overlap) a wall by less than
  that wall's uncertainty, which follows from its `confidence` in plan.json (measured_on_site ±15 mm … estimate
  ±200 mm). Walls a variant adds inherit the uncertainty of the base walls they stand against. The next action names
  the readings (M…) in the measurement plan that pin that wall down;
- **fits**: no error, and every nearby wall is further away than its uncertainty.

Used by the check skills `.claude/skills/{kitchen-fit,clearance-fit,place-appliance}`.
"""

from __future__ import annotations

import csv
import re
from collections import defaultdict

from shapely.geometry import Polygon

from tirol.design.apply import apply_variant
from tirol.plan import ROOT, wall_solid

# ± mm a wall face may still move once measured, per confidence (docs/measurements.md)
UNCERTAINTY = {
    "measured_on_site": 15,
    "original_drawing": 50,
    "extension_drawing": 75,
    "funda_indicative": 100,
    "estimate": 200,
}
NEAR = 300  # mm: walls closer than this to the item or its clearance zones are reported
ANCHOR = 15  # mm: a body this close to a wall stands against it (moves with it), it is not squeezed by it
HARD_CHECKS = ("items", "clearances", "door_swings", "walkways", "geometry", "sanitary")


def wall_uncertainty(wall: dict, walls: list[dict]) -> tuple[float, str, str]:
    """(± mm, confidence label, wall to measure). A design wall takes the worst of the base walls it stands
    against; measuring that host wall pins it down."""
    conf = wall.get("confidence", "estimate")
    if conf in UNCERTAINTY:
        return UNCERTAINTY[conf], conf, wall["id"]
    solid = wall_solid(wall).buffer(60)
    hosts = [w for w in walls if w.get("confidence") in UNCERTAINTY and solid.intersects(wall_solid(w))]
    if not hosts:
        return 0.0, conf, wall["id"]
    worst = max(hosts, key=lambda w: UNCERTAINTY[w["confidence"]])
    return UNCERTAINTY[worst["confidence"]], f"{conf}, set from {worst['id']} ({worst['confidence']})", worst["id"]


def readings_for(wall_id: str) -> tuple[list[str], list[str]]:
    """(unmeasured, measured) reading ids that pin down a wall (model/measurements.csv)."""
    from tirol.measurements import SPECS, spec_refs

    done = set()
    p = ROOT / "model/measurements.csv"
    if p.exists():
        with p.open() as f:
            done = {r["id"] for r in csv.DictReader(f) if (r.get("value_mm") or "").strip()}
    by_el: dict[str, list[str]] = defaultdict(list)
    for s in SPECS:
        for el in {s.model_element(), *(r.split(":")[0] for r in spec_refs(s))}:
            if el:
                by_el[el] += s.ids
    ids = sorted(set(by_el.get(wall_id, [])), key=lambda i: int(i[1:]) if i[1:].isdigit() else 0)
    return [i for i in ids if i not in done], [i for i in ids if i in done]


def _what(reading_id: str) -> str:
    from tirol.measurements import READINGS

    r = READINGS.get(reading_id)
    return r[0].what if r else ""


def _margin(wall_geom: Polygon, zone) -> float:
    """Signed distance (mm): > 0 free gap, < 0 approximate overlap depth."""
    if not wall_geom.intersects(zone):
        return wall_geom.distance(zone)
    inter = wall_geom.intersection(zone)
    if inter.is_empty or inter.area < 1:
        return 0.0
    minx, miny, maxx, maxy = inter.bounds
    return -inter.area / max(maxx - minx, maxy - miny, 1.0)


def evaluate(av, subject: str, before_findings: set | None = None) -> dict:
    from tirol.design.checks import check_variant

    rep = check_variant(av)
    item = next((it for it in av.items if it.id == subject), None)
    mine = [f for f in rep.findings if subject in f.ids and f.severity != "info"]
    if item is not None and item.lib.category == "kitchen":
        mine += [f for f in rep.findings if f.check == "kitchen" and f.severity != "info" and f not in mine
                 and (before_findings is None or (f.severity, f.check, f.message) not in before_findings)]  # fmt: skip
    errors = [f for f in mine if f.severity == "error"]
    walls = av.plan.walls
    near = []
    if item is not None:
        zones = {"body": item.footprint, **item.clearances}
        for w in walls:
            if w["id"] in item.spec.encloses:  # built around it on purpose
                continue
            geom = wall_solid(w)
            for zname, zone in zones.items():
                m = _margin(geom, zone)
                if m < NEAR:
                    u, conf, host = wall_uncertainty(w, walls)
                    near.append({"wall": w["id"], "zone": zname, "margin": round(m), "u": u, "conf": conf,
                                 "measure": host})  # fmt: skip
        # keep the tightest zone per wall
        best: dict[str, dict] = {}
        for n in near:
            if n["wall"] not in best or n["margin"] < best[n["wall"]]["margin"]:
                best[n["wall"]] = n
        near = sorted(best.values(), key=lambda n: n["margin"])
        # walls the body stands against carry the item with them: their uncertainty adds to the gaps elsewhere
        anchors = [n for n in near if n["zone"] == "body" and abs(n["margin"]) <= ANCHOR]
        for n in near:
            n["anchor"] = n in anchors
            if n["anchor"]:
                continue
            # an anchor positioned from the same base wall moves together with this wall: no extra uncertainty
            extra = [a for a in anchors if a["measure"] != n["measure"]]
            shift = max((a["u"] for a in extra), default=0.0)
            if shift:
                n["u"] = n["u"] + shift
                n["conf"] += f" + ±{shift:.0f} via {max(extra, key=lambda a: a['u'])['wall']}"
    wall_ids = {w["id"] for w in walls}
    near_by_wall = {n["wall"]: n for n in near}
    uncertain = [n for n in near if not n["anchor"] and n["u"] > 0 and abs(n["margin"]) <= n["u"]]
    hard_errors = [f for f in errors if f.check in HARD_CHECKS or f.check == "kitchen"]

    # `check_clearances` emits warnings only: escalate clearance findings on the candidate item when a blocking wall
    # overlaps beyond its measurement uncertainty (margin < -u), or when non-wall blockers severely block the zone.
    for f in mine:
        if f.check != "clearances" or f in hard_errors:
            continue
        if (
            f.ids
            and f.ids[0] == subject
            and any(
                (n := near_by_wall.get(wid)) is not None and not n["anchor"] and n["margin"] < -n["u"]
                for wid in f.ids[1:]
                if wid in wall_ids
            )
        ):
            hard_errors.append(f)
            continue
        non_walls = [i for i in f.ids[1:] if i not in wall_ids]
        if non_walls or len(f.ids) == 1:
            m = re.search(r"(\d+)% blocked", f.message)
            if m and int(m.group(1)) >= 50:
                hard_errors.append(f)

    # an error that only involves walls within their uncertainty could go away after measuring
    def _only_uncertain(f) -> bool:
        involved = [i for i in f.ids if i in wall_ids]
        others = [i for i in f.ids if i not in wall_ids and i != subject]
        return bool(involved) and not others and all(any(n["wall"] == i for n in uncertain) for i in involved)

    if hard_errors and not all(_only_uncertain(f) for f in hard_errors):
        verdict = "does not fit"
    elif hard_errors or uncertain:
        verdict = "insufficient evidence"
    else:
        verdict = "fits"
    return {"verdict": verdict, "findings": mine, "near": near, "uncertain": uncertain, "report": rep, "item": item}


def next_action(res: dict, op_argv: list[str] | None) -> str:
    v = res["verdict"]
    if v == "insufficient evidence":
        n = min(res["uncertain"], key=lambda n: abs(n["margin"])) if res["uncertain"] else None
        if n is None:
            return "re-check by hand: the error involves only walls whose position is uncertain"
        todo, _done = readings_for(n["measure"])
        if todo:
            return (f"measure {todo[0]} ({_what(todo[0])[:110]}) — pins down {n['measure']} "
                    f"(margin {n['margin']} mm vs ±{n['u']:.0f} mm, {n['conf']})"
                    + (f"; also {', '.join(todo[1:4])}" if len(todo) > 1 else ""))  # fmt: skip
        return (f"measure the face of {n['measure']} on site (margin {n['margin']} mm vs ±{n['u']:.0f} mm, {n['conf']}); "
                "no reading covers it yet: add one to docs/measurement_plan.md")  # fmt: skip
    if v == "does not fit":
        f = next(
            (f for f in res["findings"] if f.severity == "error"),
            next((f for f in res["findings"] if f.check == "clearances"), res["findings"][0]),
        )
        it = res["item"]
        overlap = [n for n in res["near"] if n["margin"] < 0 and n["zone"] == "body"]
        if it is not None and overlap:
            n = overlap[0]
            return f"move {it.id} at least {-n['margin'] + 10:.0f} mm away from {n['wall']} (body overlaps it), or shrink it"
        return f"resolve: [{f.check}] {f.message}"
    if op_argv:
        return "apply it: uv run tirol op " + " ".join(op_argv)
    return "nothing to do"


def _subject(ws, a) -> str:
    if a.cmd == "place":
        return next(e["id"] for doc in ([ws.doc(lbl) for lbl in ws.dirty]) for e in doc.get("items", [])[-1:])
    for k in ("id", "run"):
        if getattr(a, k, None):
            return getattr(a, k)
    raise SystemExit(f"fit: {a.cmd} has no item to judge")


def main(argv: list[str]) -> int:
    from tirol.design.apply import load_variant
    from tirol.design.ops import OpError, prepare

    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    try:
        if argv[0] == "item":
            if len(argv) != 3:
                raise SystemExit("usage: tirol fit item <variant> <item_id>")
            av = apply_variant(load_variant(argv[1]))
            subject, op_argv, before = argv[2], None, None
            if not any(it.id == subject for it in av.items):
                raise SystemExit(f"fit: no item {subject} in {argv[1]}")
        else:
            from tirol.design.checks import check_variant

            ws, a = prepare([*argv, "--dry-run"] if "--dry-run" not in argv else argv)
            subject = _subject(ws, a)
            before = {
                (f.severity, f.check, f.message) for f in check_variant(apply_variant(load_variant(a.variant))).findings
            }
            av = apply_variant(ws.compose().variant)
            op_argv = [x for x in argv if x != "--dry-run"]
    except (OpError, ValueError, KeyError) as e:
        print(f"fit: does not fit — the change itself is invalid: {e}")
        return 1
    res = evaluate(av, subject, before)
    print(f"fit {subject} in {av.name}: {res['verdict'].upper()}")
    for f in res["findings"]:
        print(f"  {f.severity} [{f.check}] {f.message}")
    if res["near"]:
        print("  nearest walls (margin to body / clearance zones; ± = measurement uncertainty):")
        for n in res["near"][:6]:
            flag = (
                "  <- within uncertainty" if n in res["uncertain"] else ("  (stands against it)" if n["anchor"] else "")
            )
            print(f"    {n['wall']:<22} {n['margin']:>6} mm to {n['zone']:<6} ±{n['u']:.0f} ({n['conf']}){flag}")
    print(f"next: {next_action(res, op_argv)}")
    return {"fits": 0, "insufficient evidence": 3, "does not fit": 1}[res["verdict"]]


__all__ = ["UNCERTAINTY", "evaluate", "main", "readings_for", "wall_uncertainty"]
