"""Kitchen furniture builders for Blender styled mode: runs, islands, through-wall counters, tall columns,
wall cabinets, built-in ovens, sinks, and hobs."""

from __future__ import annotations

from _common import MM

WALL_CABINET_Z0 = 1.45  # m: underside of the wall units (library wall_cabinets z0 = 1450), top of the backsplash


def _add_kitchen_features(f, mats: dict, y_top: float, ly_center: float = 0.0) -> None:
    """Place sink + Quooker tap and induction hob at exact local offsets from ``feature_offsets``."""
    for feat in f.it.get("feature_offsets", []):
        role = feat.get("role")
        lx = -f.w / 2 + float(feat.get("offset", 0.0)) * MM
        ly_center_feat = ly_center - float(feat.get("depth", 0.0)) * MM  # front of the item is -y
        if role == "sink":
            # Brushed RVS sink rim + recessed dark basin + brushed RVS Quooker gooseneck tap
            f.box(lx, ly_center_feat, y_top - 0.008, 0.54, 0.40, 0.016, mats["rvs_fittings"])
            f.box(lx, ly_center_feat, y_top - 0.002, 0.48, 0.34, 0.012, mats["hob_glass"])
            ty = ly_center_feat + 0.22
            tap = mats.get("kitchen_tap", mats["rvs_fittings"])
            f.cyl(lx, ty, y_top, 0.032, 0.032, 0.28, tap, segments=16)
            f.box(lx, ty - 0.075, y_top + 0.265, 0.026, 0.16, 0.026, tap)
            f.cyl(lx, ty - 0.14, y_top + 0.21, 0.024, 0.024, 0.07, tap, segments=16)
        elif role == "hob":
            # Flush black glass induction hob (760 x 520 mm)
            hw = min(0.76, f.w * 0.45)
            hd = min(0.50, f.d * 0.65)
            f.box(lx, ly_center_feat, y_top, hw, hd, 0.008, mats["hob_glass"], bevel=0.02)
            for dx in (-hw * 0.24, hw * 0.24):
                for dy in (-hd * 0.22, hd * 0.22):
                    f.cyl(
                        lx + dx,
                        ly_center_feat + dy,
                        y_top + 0.007,
                        0.15,
                        0.15,
                        0.003,
                        mats["metal_hardware"],
                        segments=20,
                    )


def _module_seams(it: dict) -> list[float] | None:
    """Door seams (m from the item's local left edge) between the cabinet modules that ``tirol.design.kitchen``
    laid out for this item (geometry.json ``kitchen.modules``). ``None`` for items without a kitchen layout."""
    mods = (it.get("kitchen") or {}).get("modules")
    if not mods:
        return None
    return [float(m["x0"]) * MM for m in mods[1:]]


def _add_cabinet_seams(
    f,
    ly_face: float,
    z0: float,
    h: float,
    mats: dict,
    w_span: float | None = None,
) -> None:
    seams = _module_seams(f.it)
    if seams is not None:
        x_left = -f.w / 2
    else:  # no kitchen layout (e.g. a wardrobe-like box): equal ~600 mm doors over the span
        span = w_span or f.w
        n = max(1, round(span / 0.60))
        seams, x_left = [span * k / n for k in range(1, n)], -span / 2
    for s in seams:
        f.box(x_left + s, ly_face, z0, 0.005, 0.008, h, mats["metal_hardware"])


def _add_oven_unit(f, lx: float, z0: float, ov_h: float, mats: dict) -> None:
    """Built-in 60 cm oven (ov_h ~ 0.595) or 45 cm compact combi (ov_h ~ 0.455) flush in a 600 mm column."""
    ov_w = min(0.586, f.w - 0.014)
    y_front = -f.d / 2
    trim_mat = mats.get("rvs_fittings", mats["metal_hardware"])
    f.box(lx, y_front - 0.005, z0, ov_w, 0.012, ov_h, mats["metal_hardware"], bevel=0.003)
    f.box(lx, y_front - 0.009, z0 + 0.006, ov_w - 0.012, 0.010, ov_h - 0.012, mats["hob_glass"], bevel=0.003)
    ctrl_z = z0 + ov_h - 0.092
    f.box(lx, y_front - 0.014, ctrl_z, ov_w - 0.008, 0.004, 0.005, trim_mat)
    f.box(lx, y_front - 0.0145, ctrl_z + 0.036, 0.11, 0.003, 0.022, mats["metal_hardware"])
    hz = ctrl_z - 0.044
    bar_w = ov_w - 0.08
    f.box(lx, y_front - 0.036, hz, bar_w, 0.012, 0.014, trim_mat, bevel=0.003)
    for sx in (-1, 1):
        f.box(lx + sx * (bar_w / 2 - 0.035), y_front - 0.022, hz + 0.002, 0.012, 0.020, 0.010, trim_mat)


def _back_seams(it: dict, b: dict, bw: float) -> list[float]:
    """Seams (m from the stretch's ``end``: the back row faces the other way) of a back row, from ``kitchen.back``."""
    for kb in (it.get("kitchen") or {}).get("back", []):
        if abs(float(kb["start"]) - float(b["start"])) < 1 and abs(float(kb["end"]) - float(b["end"])) < 1:
            return [float(m["x0"]) * MM for m in kb["modules"][1:]]
    n = max(1, round(bw / 0.60))
    return [bw * k / n for k in range(1, n)]


def _oven_columns(it: dict) -> list[tuple[float, set[str]]]:
    """(centre m from the local left edge, oven roles) per cabinet module that holds an oven."""
    cols: list[tuple[float, set[str]]] = []
    for m in (it.get("kitchen") or {}).get("modules", []):
        roles = {r for r in m["roles"] if r in ("oven", "oven_compact")}
        if roles:
            cols.append(((float(m["x0"]) + float(m["w"]) / 2) * MM, roles))
    return cols


def _add_built_in_ovens(f, mats: dict, plinth: float, under_counter: float | None = None) -> None:
    """Place built-in oven and/or stacked compact combi-microwave per column, with horizontal niche seams."""
    cols = _oven_columns(f.it)
    for off, roles in cols:
        lx = -f.w / 2 + off
        has_main = "oven" in roles
        has_compact = "oven_compact" in roles
        units: list[tuple[float, float]] = []
        if under_counter is not None:
            ov_h = 0.595 if has_main else 0.455
            units = [(max(plinth + 0.02, under_counter - 0.02 - ov_h), ov_h)]
        elif has_main and has_compact:
            oven_h, compact_h, gap = 0.595, 0.455, 0.008
            z_base = min(0.76, max(plinth + 0.30, f.h - (oven_h + gap + compact_h) - 0.16))
            units = [(z_base, oven_h), (z_base + oven_h + gap, compact_h)]
        elif has_main:
            oven_h = 0.595
            z_base = min(0.88, max(plinth + 0.30, f.h - oven_h - 0.18))
            units = [(z_base, oven_h)]
        elif has_compact:
            compact_h = 0.455
            z_base = min(0.95, max(plinth + 0.30, f.h - compact_h - 0.18))
            units = [(z_base, compact_h)]
        for z0, ov_h in units:
            _add_oven_unit(f, lx, z0, ov_h, mats)
        if units and under_counter is None:
            col_w = min(0.60, f.w)
            z_lo = units[0][0]
            z_hi = units[-1][0] + units[-1][1]
            f.box(lx, -f.d / 2 - 0.001, z_lo - 0.004, col_w, 0.008, 0.005, mats["metal_hardware"])
            if z_hi < f.h - 0.04:
                f.box(lx, -f.d / 2 - 0.001, z_hi + 0.002, col_w, 0.008, 0.005, mats["metal_hardware"])


def build_kitchen_item(f, it: dict, mats: dict, accent_mat) -> bool:
    """Build a kitchen furniture item if ``it['type']`` belongs to the kitchen domain. Returns True if handled."""
    t, cat = it.get("type", ""), it.get("category", "")
    w, d, h = f.w, f.d, f.h

    if t == "kitchen_counter_through_wall" and not it.get("back_cabinets"):
        plinth, top = 0.10, 0.04
        front_mat = accent_mat or mats["kitchen_island_fronts"]
        body_d = max(0.60, d - 0.26)
        body_ly = -d / 2 + body_d / 2
        f.box(0, body_ly, 0.0, w - 0.08, body_d - 0.08, plinth, mats["metal_hardware"])
        f.box(0, body_ly, plinth, w - 0.02, body_d, h - plinth - top, front_mat, bevel=0.008)
        _add_cabinet_seams(f, -d / 2 + 0.004, plinth, h - plinth - top, mats, w_span=w - 0.02)
        f.box(0, 0, h - top, w, d, top, mats["kitchen_island_worktop"], bevel=0.008)
        _add_kitchen_features(f, mats, h, ly_center=-d / 2 + 0.30)
        return True

    if t in ("kitchen_run", "kitchen_peninsula", "sink_unit", "hob_unit", "dishwasher") or (
        cat == "kitchen"
        and t not in ("kitchen_island", "kitchen_run_tall", "wall_cabinets", "oven_column")
        and h <= 1.0
        and f.z0 == 0
    ):
        plinth, top = 0.10, 0.04
        front_mat = accent_mat or (
            mats["kitchen_island_fronts"] if t == "kitchen_peninsula" else mats["kitchen_fronts"]
        )
        f.box(0, 0.03, 0.0, w - 0.02, d - 0.08, plinth, mats.get("kitchen_plinth", mats["metal_hardware"]))
        f.box(0, 0.01, plinth, w, d - 0.02, h - plinth - top, front_mat, bevel=0.008)
        _add_cabinet_seams(f, -d / 2 + 0.004, plinth, h - plinth - top, mats)
        top_mat = mats["kitchen_island_worktop"] if t == "kitchen_peninsula" else mats["kitchen_worktop"]
        f.box(0, 0, h - top, w, d, top, top_mat, bevel=0.008)
        if t == "kitchen_run" and "kitchen_backsplash" in mats:
            z_wall = WALL_CABINET_Z0 - f.z0
            if z_wall > h + 0.1:
                f.box(0, d / 2 - 0.006, h, w, 0.012, z_wall - h, mats["kitchen_backsplash"])
        _add_kitchen_features(f, mats, h)
        return True

    if t in ("kitchen_island", "kitchen_counter_through_wall") and it.get("back_cabinets"):
        plinth, top = 0.10, 0.04
        front_mat = accent_mat or mats["kitchen_island_fronts"]
        backs = it["back_cabinets"]
        back_d = max(float(b["depth"]) + float(b.get("offset", 0)) for b in backs) * MM
        front_d = max(0.30, d - back_d)
        carc_h = h - plinth - top
        fy = -d / 2 + front_d / 2
        f.box(0, fy + 0.04, 0.0, w - 0.08, front_d - 0.08, plinth, mats["metal_hardware"])
        f.box(0, fy, plinth, w - 0.02, front_d, carc_h, front_mat, bevel=0.008)
        _add_cabinet_seams(f, -d / 2 - 0.001, plinth, carc_h, mats, w_span=w - 0.02)
        _add_built_in_ovens(f, mats, plinth, under_counter=h - top)
        y_back0 = -d / 2 + front_d
        for b in backs:
            x0, x1 = float(b["start"]) * MM, float(b["end"]) * MM
            bd = float(b["depth"]) * MM
            bo = float(b.get("offset", 0)) * MM
            bw = x1 - x0
            if bw <= 0.05 or bd <= 0.05:
                continue
            lx = -w / 2 + (x0 + x1) / 2
            by = y_back0 + bo + bd / 2
            f.box(lx, by - 0.04, 0.0, bw - 0.02, bd - 0.08, plinth, mats["metal_hardware"])
            f.box(lx, by, plinth, bw - 0.004, bd, carc_h, front_mat, bevel=0.006)
            for sx in _back_seams(it, b, bw):
                f.box(lx + bw / 2 - sx, y_back0 + bo + bd + 0.001, plinth, 0.005, 0.008, carc_h,
                      mats["metal_hardware"])  # fmt: skip
        f.box(0, 0, h - top, w, d, top, mats["kitchen_island_worktop"], bevel=0.008)
        _add_kitchen_features(f, mats, h)
        return True

    if t == "kitchen_island":
        plinth, top = 0.10, 0.04
        front_mat = accent_mat or mats["kitchen_island_fronts"]
        body_d = max(0.56, d - 0.26)
        body_ly = -d / 2 + body_d / 2
        f.box(0, body_ly, 0.0, w - 0.08, body_d - 0.08, plinth, mats["metal_hardware"])
        f.box(0, body_ly, plinth, w - 0.02, body_d, h - plinth - top, front_mat, bevel=0.008)
        _add_cabinet_seams(f, -d / 2 + 0.004, plinth, h - plinth - top, mats, w_span=w - 0.02)
        f.box(0, 0, h - top, w, d, top, mats["kitchen_island_worktop"], bevel=0.008)
        _add_kitchen_features(f, mats, h, ly_center=body_ly * 0.5)
        return True

    if t in ("kitchen_run_tall", "oven_column", "fridge_tall", "fridge_american"):
        plinth = 0.10
        front_mat = accent_mat or mats["kitchen_fronts"]
        f.box(0, 0.03, 0.0, w - 0.02, d - 0.08, plinth, mats.get("kitchen_plinth", mats["metal_hardware"]))
        f.box(0, 0, plinth, w, d, h - plinth, front_mat, bevel=0.006)
        _add_cabinet_seams(f, -d / 2 - 0.001, plinth, h - plinth, mats)
        _add_built_in_ovens(f, mats, plinth)
        return True

    if t == "wall_cabinets":
        front_mat = accent_mat or mats.get("kitchen_wall_fronts", mats["kitchen_fronts"])
        f.box(0, 0, 0.0, w, d, h, front_mat, bevel=0.006)
        _add_cabinet_seams(f, -d / 2 - 0.001, 0.0, h, mats)
        return True

    return False
