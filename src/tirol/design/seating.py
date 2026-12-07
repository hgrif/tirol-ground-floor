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


def dining_chair_slots(key: str, w_mm: float, d_mm: float) -> list[Slot]:
    """Chair positions for a ``dining_table_*`` library type of footprint ``w_mm`` x ``d_mm`` (empty for others)."""
    if not key.startswith("dining_table"):
        return []
    w, d = w_mm / 1000, d_mm / 1000
    if key.startswith("dining_table_round"):
        n = 6 if (key == "dining_table_round_d140" or w >= 1.35) else 4
        r = max(w, d) / 2 + 0.20
        return [
            (r * math.cos(t), r * math.sin(t), math.degrees(t) - 90.0, n == 6 and k % 3 == 0)
            for k, t in ((k, math.radians(360.0 * k / n)) for k in range(n))
        ]
    if key == "dining_table_organic":  # 3 per long side + 1 at each end
        along = [-w * 0.33 + w * 0.33 * k for k in range(3)]
        off_side, off_end = d / 2 + 0.20, w / 2 + 0.22
    else:
        n = 3 if (key in ("dining_table_6", "dining_table_oval") or w >= 1.7) else 2
        along = [-w * 0.38 + (w * 0.76) * (k / max(1, n - 1)) if n > 1 else 0.0 for k in range(n)]
        off_side, off_end = d / 2 + 0.22, w / 2 + 0.24
    slots: list[Slot] = []
    for lx in along:
        slots += [(lx, -off_side, 180.0, False), (lx, off_side, 0.0, False)]
    if key == "dining_table_organic" or w >= 2.0:
        slots += [(-off_end, 0.0, 90.0, True), (off_end, 0.0, -90.0, True)]
    return slots
