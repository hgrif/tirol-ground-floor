"""Chair layout around dining tables, as data (bpy-free).

Single source of the chair layout for the Pascal export (``tirol.pascal``) and both Blender paths (styled
``scripts/blender/furniture.py``, neutral ``scripts/blender/build_model.py``); ``accent`` marks the chairs the styled
render colours with the accent material (table ends, every third chair at a 6-seat round table).

Stdlib only: the Blender scripts load this file by path. A slot is ``(lx, ly, yaw_deg, accent)`` in the table's frame (origin = table centre, metres, front of the table = local -y,
like :meth:`tirol.design.apply.PlacedItem.local_to_world`, but in metres here). ``yaw_deg`` is the chair's rotation
relative to the table, in the plan convention (counter-clockwise, front = local -y): 180 = chair on the -y side
looking at the table, 0 = chair on the +y side, 90 / -90 = chair at the -x / +x end.
"""

from __future__ import annotations

import math

Slot = tuple[float, float, float, bool]
CHAIR_RING_MM = 600  # explicit dining_chair items closer than table half-length + this replace the automatic chairs
CHAIR_OFFSET = 0.105  # m, chair centre beyond the table edge: the 610-deep seat tucks 200 mm under (owner 2026-12-22)


def has_own_chairs(table_centre, table_w_mm: float, table_d_mm: float, chair_centres) -> bool:
    """True when any explicit ``dining_chair`` (centre, plan mm) stands within the table's chair ring (centre distance
    < max(w, d) / 2 + ``CHAIR_RING_MM``): the plan seats this table itself, so no automatic chairs are drawn or
    exported for it (Pascal export and both Blender paths)."""
    ring = max(table_w_mm, table_d_mm) / 2 + CHAIR_RING_MM
    tx, ty = table_centre[0], table_centre[1]
    return any(math.hypot(c[0] - tx, c[1] - ty) < ring for c in chair_centres)


def dining_chair_slots(key: str, w_mm: float, d_mm: float) -> list[Slot]:
    """Chair positions for a ``dining_table_*`` library type of footprint ``w_mm`` x ``d_mm`` (empty for others)."""
    if not key.startswith("dining_table"):
        return []
    w, d = w_mm / 1000, d_mm / 1000
    if key.startswith("dining_table_round"):
        n = 6 if (key == "dining_table_round_d140" or w >= 1.35) else 4
        r = max(w, d) / 2 + CHAIR_OFFSET
        return [
            (r * math.cos(t), r * math.sin(t), math.degrees(t) - 90.0, n == 6 and k % 3 == 0)
            for k, t in ((k, math.radians(360.0 * k / n)) for k in range(n))
        ]
    if key == "dining_table_organic":  # 3 per long side + 1 at each end
        along = [-w * 0.33 + w * 0.33 * k for k in range(3)]
        off_side, off_end = d / 2 + CHAIR_OFFSET, w / 2 + CHAIR_OFFSET
    else:
        n = 3 if (key in ("dining_table_6", "dining_table_oval") or w >= 1.7) else 2
        along = [-w * 0.38 + (w * 0.76) * (k / max(1, n - 1)) if n > 1 else 0.0 for k in range(n)]
        off_side, off_end = d / 2 + CHAIR_OFFSET, w / 2 + CHAIR_OFFSET
    slots: list[Slot] = []
    for lx in along:
        slots += [(lx, -off_side, 180.0, False), (lx, off_side, 0.0, False)]
    if key == "dining_table_organic" or w >= 2.0:
        slots += [(-off_end, 0.0, 90.0, True), (off_end, 0.0, -90.0, True)]
    return slots
