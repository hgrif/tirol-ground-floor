"""Lighting & electrical plan as DXF for the installer: the variant's architectural drawing (walls, doors, rooms,
furniture) from `tirol.cad.dxf`, plus E-* layers. Every block carries its id as text so the drawing maps 1:1 to
`model/lighting/<variant>.json` and the report.

    E-LIGHT   fittings (circle + cross = ceiling point, circle = downlight, line = track / LED profile)
    E-SWITCH  switch boxes, labelled with the groups they switch (L1 ...)
    E-WIRE    switch -> fitting and fitting -> fitting (dashed, schematic, not a cable route)
    E-SOCKET  socket boxes (gangs, appliance, circuit)
    E-DATA    data outlets
    E-ZONE    ceiling construction zones (concrete slab / lichtstraat / unknown)
    E-TEXT    ids, circuits, heights
"""

from __future__ import annotations

import math
from pathlib import Path

from shapely.geometry import Polygon

from tirol.cad import dxf as cad
from tirol.design.apply import AppliedVariant
from tirol.export import opening_boxes
from tirol.lighting.checks import LightingReport, house_slab
from tirol.lighting.model import LightingPlan
from tirol.paths import outputs
from tirol.plan import room_polygon

E_LAYERS = [  # (name, ACI colour, linetype, lineweight)
    ("E-LIGHT", 2, "Continuous", 35),
    ("E-SWITCH", 1, "Continuous", 35),
    ("E-WIRE", 6, "DASHED", 18),
    ("E-SOCKET", 4, "Continuous", 30),
    ("E-DATA", 5, "Continuous", 25),
    ("E-ZONE", 8, "DASHED", 13),
    ("E-TEXT", 7, "Continuous", 18),
]
R = 110.0
TXT = 90.0


def export_lighting_dxf(av: AppliedVariant, lp: LightingPlan, rep: LightingReport, out: Path | None = None) -> Path:
    doc = cad._setup_doc()
    for name, colour, lt, lw in E_LAYERS:
        doc.layers.add(name, color=colour, linetype=lt, lineweight=lw)
    msp = doc.modelspace()
    boxes = opening_boxes(av.plan)
    cad._draw_rooms(msp, av.plan)
    cad._draw_fixtures(msp, av.plan)
    cad._draw_walls(msp, av.plan, boxes, added_ids=set())
    cad._draw_openings(msp, av.plan, boxes)
    chair_centres = [(it.spec.x, it.spec.y) for it in av.items if it.lib.key == "dining_chair"]
    for it in av.items:
        if not it.lib.key.startswith("person_"):
            cad._draw_item(msp, it, chair_centres=chair_centres)

    def text(s, x, y, h=TXT, layer="E-TEXT"):
        msp.add_text(s, height=h, dxfattribs={"layer": layer}).set_placement((x, y))

    zones = [(house_slab(av.base), "CONCRETE SLAB - surface fittings only")]
    zones += [(Polygon(rf["polygon"]), "LICHTSTRAAT - no ceiling") for rf in av.plan.roof_features
              if rf.get("kind") == "rooflight_strip"]  # fmt: skip
    shed = next((r for r in av.base.rooms if r["id"] == "R_kast"), None)
    if shed:
        zones.append((room_polygon(shed), "OLD SHED - ceiling unknown"))
    for poly, label in zones:
        msp.add_lwpolyline(list(poly.exterior.coords), close=True, dxfattribs={"layer": "E-ZONE"})
        x0, _, _, y1 = poly.bounds
        text(label, x0 + 60, y1 - 160, 80, "E-ZONE")

    codes = {g.id: f"L{i + 1}" for i, g in enumerate(lp.groups)}
    for f in rep.fixtures:
        lab = f"{f.id} {codes[f.spec.group]} {f.spec.circuit or 'plug'}"
        if f.type.linear:
            msp.add_lwpolyline(f.spec.path, dxfattribs={"layer": "E-LIGHT"})
            for x, y in f.points if f.type.mount == "track" else []:
                msp.add_circle((x, y), R * 0.6, dxfattribs={"layer": "E-LIGHT"})
            ax, ay = f.anchor
            text(lab + (f" z{f.z:.0f}" if f.z else ""), ax + 60, ay + 80)
            continue
        x, y = f.points[0]
        msp.add_circle((x, y), R, dxfattribs={"layer": "E-LIGHT"})
        if f.type.mount in ("surface", "pendant") and f.spec.type != "surface_spot":
            d = R * 0.7
            msp.add_line((x - d, y - d), (x + d, y + d), dxfattribs={"layer": "E-LIGHT"})
            msp.add_line((x - d, y + d), (x + d, y - d), dxfattribs={"layer": "E-LIGHT"})
        if f.type.mount == "pendant":
            msp.add_circle((x, y), R * 1.6, dxfattribs={"layer": "E-LIGHT"})
        if f.type.mount == "recessed":
            msp.add_circle((x, y), R * 0.35, dxfattribs={"layer": "E-LIGHT"})
        text(lab + (f" z{f.z:.0f}" if f.z else ""), x + R + 30, y + 30)

    anchors: dict[str, list[tuple[float, float]]] = {}
    for f in rep.fixtures:
        anchors.setdefault(f.spec.group, []).append(f.anchor)
    for s in lp.switches:
        msp.add_circle((s.x, s.y), R * 0.8, dxfattribs={"layer": "E-SWITCH"})
        msp.add_line((s.x, s.y), (s.x + R * 1.6, s.y + R * 1.6), dxfattribs={"layer": "E-SWITCH"})
        text(f"{s.id} {' '.join(codes[g] for g in s.controls)}{' dim' if s.kind == 'dimmer' else ''} z{s.z:.0f}",
             s.x + R * 1.8, s.y + R * 1.2)  # fmt: skip
        for gid in s.controls:
            pts = anchors.get(gid)
            if pts:
                tgt = min(pts, key=lambda p: math.dist(p, (s.x, s.y)))
                msp.add_line((s.x, s.y), tgt, dxfattribs={"layer": "E-WIRE"})
    for k in lp.sockets:
        layer = "E-DATA" if k.kind == "data" else "E-SOCKET"
        msp.add_arc((k.x, k.y), R, 0, 180, dxfattribs={"layer": layer})
        msp.add_line((k.x - R, k.y), (k.x + R, k.y), dxfattribs={"layer": layer})
        bits = [
            k.id,
            f"{k.gangs}x",
            k.kind if k.kind != "wall" else "",
            k.appliance or "",
            k.circuit or "",
            f"z{k.z:.0f}",
        ]
        text(" ".join(b for b in bits if b), k.x + R + 30, k.y - 120, 70)

    pmin, pmax = cad._draw_sheet_and_title_block(
        msp, av.plan, title=f"Lighting & electrical: {av.name} [{lp.status}]", subtitle=lp.title, is_variant=True
    )
    cad._finalize_extents(doc, pmin, pmax)
    out_path = Path(out) if out is not None else outputs(av.name).lighting_dxf
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(out_path)
    return out_path
