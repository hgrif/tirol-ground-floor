import copy
import math

import pytest

from tirol.apply_measurements import Row, apply, coverage, read_csv, write_template
from tirol.fields import get
from tirol.measurements import (
    READINGS,
    SPECS,
    MeasurementError,
    SlantWall,
    circle_intersection,
    expected_all,
    kitchen_anchor,
)
from tirol.plan import Plan
from tirol.validate import validate


def rows(**vals):
    return {k: Row(k, float(v), "2027-03-14") for k, v in vals.items()}


@pytest.fixture
def raw():
    return Plan.load().raw


def test_registry_ids_unique_and_contiguous():
    ids = [r.id for s in SPECS for r in s.readings]
    assert len(ids) == len(set(ids)) == len(READINGS)
    assert {int(i[1:]) for i in ids} == set(range(1, len(ids) + 1))


def test_every_marker_draws(raw):
    for rd, _ in READINGS.values():
        for prim in rd.marker(raw):
            assert prim[0] in ("dim", "diag", "pt")


def test_model_values_roundtrip(raw):
    """Feeding the model's own predictions back in must leave the plan unchanged (slanted wall: refit within 60 mm)."""
    exp = expected_all(raw)
    res = apply(raw, rows(**{k: v for k, v in exp.items() if v is not None}))
    for ref, (old, new) in res.changes.items():
        # Funda points are not exactly collinear: the slanted wall and corners/endpoints on it (x < -1500) follow the refit
        on_slant = ref.startswith("X_slant:path") or (
            ref.endswith(".0") and old < -1500 and ("polygon" in ref or ref.startswith("X_berging_"))
        )
        tol = 60 if on_slant else 5
        assert abs(new - old) <= tol, (ref, old, new)
    assert validate(Plan(res.raw)) == []
    assert all(abs(v - m) < 5 for _, v, m in res.checks)  # diagonals over refitted corners: a few mm


def test_party_wall_moves_linked_faces(raw):
    res = apply(raw, rows(M24=5180, M25=5190))
    r = res.raw
    assert get(r, "W_party:path.0.0") == get(r, "W_party:path.1.0") == 5185
    assert get(r, "W_front:path.1.0") == 5385  # outer face of the party wall
    assert get(r, "W_stair:path.2.0") == 5185
    assert max(p[0] for p in get(r, "R_hall:polygon")) == 5185
    assert get(r, "W_entree:path.0.0") == get(raw, "W_entree:path.0.0")  # not measured → unchanged
    assert validate(Plan(r)) == []  # 1985 cross-check is skipped once measured


def test_chain_hall_width_after_party_and_thickness(raw):
    res = apply(raw, rows(M24=5185, M07=2100, M09=100))
    r = res.raw
    ex, et = get(r, "W_entree:path.0.0"), get(r, "W_entree:thickness")
    assert et == 100
    assert ex + et + 2100 == 5185
    assert get(r, "W_entree:path.1.0") == ex
    hall_face_pts = [p for p in get(r, "R_hall:polygon") if p[0] < 3500 and p[1] > 1400]
    assert all(p[0] == ex + et for p in hall_face_pts)
    assert get(r, "W_mk:path.2.0") == ex + et


def test_end_wall_thickness_from_pier(raw):
    res = apply(raw, rows(M30=230, M52=640))
    r = res.raw
    assert get(r, "W_left:thickness") == 410
    assert get(r, "W_front:path.0.0") == -410
    assert get(r, "X_berging_kitchen:path.1.0") == -410
    assert any(p[0] == -410 for p in get(r, "R_kitchen_dining:polygon"))


def test_kitchen_trilateration_recovers_corners(raw):
    r0 = copy.deepcopy(raw)
    A = kitchen_anchor(r0)
    pts = [list(p) for p in get(r0, "X_rear_kitchen:path")]
    target = copy.deepcopy(pts)
    target[4] = [pts[4][0] + 40, pts[4][1] - 30]
    target[3] = [pts[3][0] - 25, pts[3][1] + 50]
    target[0] = [pts[0][0] + 60, pts[0][1] - 40]
    vals = {}
    n = 78
    for idx in (4, 3, 2, 1, 0):
        vals[f"M{n}"] = math.dist(target[idx + 1], target[idx])
        vals[f"M{n + 1}"] = math.dist(A, target[idx])
        n += 2
    res = apply(raw, rows(**vals))
    got = get(res.raw, "X_rear_kitchen:path")
    for idx in (4, 3, 2, 1):
        assert math.dist(got[idx], target[idx]) <= 2, idx
    # P0 is also refitted onto the slanted wall line only if storage widths are given; here it stays the trilaterated point
    assert math.dist(got[0], target[0]) <= 2
    poly = get(res.raw, "R_kitchen_dining:polygon")
    assert any(math.dist(p, target[3]) <= 2 for p in poly)


def test_kitchen_inconsistent_readings_raise(raw):
    with pytest.raises(MeasurementError):
        apply(raw, rows(M78=100, M79=8000))


def test_slant_wall_fit_and_thickness(raw):
    """Synthetic straight slanted wall at 9° → widths + outside width reproduce it."""
    r0 = raw
    xe = -get(r0, "W_left:thickness")
    yF, yP = get(r0, "X_berging_front:path.0.1"), get(r0, "X_berging_kitchen:path.0.1")
    yK = yP + get(r0, "X_berging_kitchen:thickness")
    ys = yF - get(r0, "X_berging_front:thickness")
    b = -math.tan(math.radians(9))
    a = -1950 - b * yF  # inner face passes through (-1950, yF)

    def line(y):
        return a + b * y

    t = 320
    out = xe - (line(ys) - t / math.cos(math.atan(b)))
    res = apply(raw, rows(M95=xe - line(yF), M96=xe - line(yP), M92=xe - line(yK), M02=out))
    r = res.raw
    (x1, y1), (x2, y2) = get(r, "X_slant:path")
    assert y1 == pytest.approx(yF - 320, abs=1) and x1 == pytest.approx(line(y1), abs=1)  # overhang kept
    assert x2 == pytest.approx(line(y2), abs=1)
    p0 = get(r, "X_rear_kitchen:path.0")
    expected_overhang = get(r0, "X_slant:path.1.1") - get(r0, "X_rear_kitchen:path.0.1")
    assert p0[0] == pytest.approx(line(p0[1]), abs=1) and y2 - p0[1] == expected_overhang
    assert get(r, "X_slant:thickness") == pytest.approx(t, abs=2)
    assert get(r, "X_berging_front:path.1.0") == pytest.approx(line(yF), abs=1)
    assert validate(Plan(r)) == []
    assert SlantWall.current_line(r)[1] == pytest.approx(b, abs=1e-3)


def test_circle_intersection_picks_nearest():
    p = circle_intersection((0, 0), 5, (8, 0), 5, near=(4, 2))
    assert p == pytest.approx((4, 3))
    p = circle_intersection((0, 0), 5, (8, 0), 5, near=(4, -2))
    assert p == pytest.approx((4, -3))


def test_idempotent(raw):
    vals = rows(M24=5185, M26=8390, M07=2120, M53=5560, M70=3000, M71=700)
    once = apply(raw, vals).raw
    twice = apply(once, vals)
    assert twice.changes == {}
    assert twice.raw["walls"] == once["walls"] and twice.raw["rooms"] == once["rooms"]


def test_traceability_and_confidence(raw):
    # start W_party from its pre-site state: the live plan may already carry site readings on it (M27/M29 2026-12-04)
    w0 = next(w for w in raw["walls"] if w["id"] == "W_party")
    w0["confidence"] = w0.pop("confidence_before_site", w0["confidence"])
    w0.pop("measured_by", None)
    w0["source"] = w0["source"].split(" | site:")[0]
    party_x0 = get(raw, "W_party:path.0.0")
    res = apply(raw, rows(M24=5185, M25=5195))
    party = next(w for w in res.raw["walls"] if w["id"] == "W_party")
    assert party["measured_by"] == {"M24": "2027-03-14", "M25": "2027-03-14"}
    assert party["source"].endswith("| site: M24 2027-03-14, M25 2027-03-14")
    # W_party's path end also depends on the rear-facade depth (M26/M27) → only partly measured
    assert party["confidence"] == "original_drawing"
    assert "W_party" in res.partial
    log = {e["id"]: e for e in res.raw["meta"]["measurement_log"]}
    assert log["M24"]["fields"]["W_party:path.0.0"] == [party_x0, 5190]

    full = apply(res.raw, rows(M24=5185, M25=5195, M26=8400))
    party = next(w for w in full.raw["walls"] if w["id"] == "W_party")
    assert party["confidence"] == "measured_on_site"
    assert party["confidence_before_site"] == "original_drawing"
    door = apply(raw, rows(M13=110, M14=730)).raw
    o = next(o for o in door["openings"] if o["id"] == "O_toilet")
    # its height (M107) is site-measured in the base plan since 2026-12-10, so with M13/M14 it is fully measured
    assert o["y_range"] == [110, 840] and o["confidence"] == "measured_on_site"


def test_coverage_includes_everything_with_geometry(raw):
    cov = coverage(raw)
    for lst in ("walls", "rooms", "openings"):
        for el in raw[lst]:
            assert el["id"] in cov, el["id"]


def test_check_residual_reported(raw):
    res = apply(raw, rows(M28=9900))
    ((rid, v, m),) = res.checks
    assert rid == "M28" and v - m == pytest.approx(9900 - expected_all(raw)["M28"])
    assert res.changes == {}


def test_new_fields_and_fixtures(raw):
    res = apply(raw, rows(M51=-15, M17=300, M18=1800, M19=600, M20=500, M22=14, M48=2800, M49=80, M50=110))
    r = res.raw
    assert r["levels"]["extension_floor_offset"] == -15
    hatch = next(f for f in r["fixtures"] if f["id"] == "F_hatch")
    assert (
        hatch["polygon"][1] == [get(raw, "W_party:path.0.0") - 300, 1800] and hatch["confidence"] == "measured_on_site"
    )
    assert next(f for f in r["fixtures"] if f["id"] == "F_stair")["risers"] == 14
    assert validate(Plan(r)) == []


def test_csv_template_and_read(tmp_path, raw):
    p = tmp_path / "m.csv"
    assert write_template(p, raw)
    assert not write_template(p, raw)  # never overwrite entered values by accident
    text = p.read_text().splitlines()
    assert text[0] == "id,description,value_mm,measured_on,note"
    assert len(text) == len(READINGS) + 2
    lines = [text[0], "M24,x,5185,2027-03-14,ok", "M25,x,,,", "N01,radiator,600,2027-03-14,living front wall"]
    p.write_text("\n".join(lines))
    readings, notes = read_csv(p)
    assert set(readings) == {"M24"} and readings["M24"].value == 5185
    assert notes[0].note == "living front wall"
    res = apply(raw, readings, notes)
    assert res.raw["meta"]["site_notes"][0]["id"] == "N01"
    p.write_text("\n".join([text[0], "M999,x,1,,"]))
    with pytest.raises(MeasurementError):
        read_csv(p)


def test_suspicious_reading_warns(raw):
    res = apply(raw, rows(M26=8900))
    assert any("M26" in w for w in res.warnings)


def test_wc_ceiling_koof_measurements(raw):
    res = apply(raw, rows(M21=2470, M109=425, M110=285))
    koof = next(f for f in res.raw["fixtures"] if f["id"] == "F_wc_ceiling_koof")
    assert koof["polygon"] == [[2643, 0], [3068, 0], [3068, 940], [2643, 940]]
    assert koof["z1"] == 2470
    assert koof["z0"] == 2185
    assert koof["confidence"] == "measured_on_site"
    assert validate(Plan(res.raw)) == []


def test_cupboard_high_prio_measurements(raw):
    res = apply(raw, rows(M51=-10, M111=-25, M112=1150, M113=2950, M114=2540))
    lv = res.raw["levels"]
    assert lv["extension_floor_offset"] == -10
    assert lv["extension_floor_offset_source"] == "site: M51 2027-03-14"
    assert lv["cupboard_floor_offset"] == -25
    assert lv["cupboard_floor_offset_source"] == "site: M111 2027-03-14"
    assert lv["extension_roof_edge_outside"] == 2950
    assert lv["extension_roof_edge_outside_source"] == "site: M113 2027-03-14"
    assert lv["shed_roof_edge_outside"] == 2540
    assert lv["shed_roof_edge_outside_source"] == "site: M114 2027-03-14"
    ((rid, v, m),) = res.checks
    assert rid == "M112" and v == 1150 and m == pytest.approx(5405 - 4200)  # X_kast rear-leg west x (M72, 2026-12-04)
    assert validate(Plan(res.raw)) == []


def test_measure_sheets_fill_recorded_values_and_notes(tmp_path, raw):
    import matplotlib.pyplot as plt

    from tirol.measure_sheet import build_pages, read_recorded

    csv_file = tmp_path / "measurements.csv"
    csv_file.write_text(
        "id,description,value_mm,measured_on,note\n"
        "M01,front offset,2415,2026-12-03,\n"
        "M02,storage width,,,NOT MEASURED outside.\n"
        "M08,hall depth,2755,2026-12-03,125 mm deeper; re-check.\n"
        "N01,free note,,,ignore on sheets\n"
    )
    recorded = read_recorded(csv_file)
    assert set(recorded) == {"M01", "M02", "M08"}
    assert recorded["M01"].is_measured and not recorded["M01"].needs_attention
    assert not recorded["M02"].is_measured and recorded["M02"].needs_attention
    assert recorded["M08"].is_measured and recorded["M08"].needs_attention

    pages = build_pages(raw, recorded=recorded)
    by_name = dict(pages)
    try:
        ov_texts = [t.get_text() for t in by_name["overview"].texts]
        assert any("2/" in s and "gemeten" in s for s in ov_texts)

        z1_texts = [t.get_text() for t in by_name["Z1"].texts]
        assert "2415" in z1_texts
        assert "✓ 2026-12-03" in z1_texts
        assert any("NOT MEASURED outside." in s for s in z1_texts)

        z2_texts = [t.get_text() for t in by_name["Z2"].texts]
        assert "2755" in z2_texts
        assert any("re-check." in s for s in z2_texts)
    finally:
        for _, fig in pages:
            plt.close(fig)


def test_blank_measure_sheets_have_no_values(raw):
    import matplotlib.pyplot as plt

    from tirol.measure_sheet import Recorded, build_pages

    recorded = {"M01": Recorded(2415.0, "2026-12-03", "note text")}
    pages = build_pages(raw, recorded=recorded, blank=True)
    try:
        texts = [t.get_text() for _, fig in pages for t in fig.texts]
        assert "2415" not in texts and not any("note text" in s for s in texts)
        assert not any(s.startswith("✓ 2026") for s in texts)
        assert "model" not in texts and "measured_on_site" not in texts
        assert any(" 0/" in s and "gemeten" in s for s in texts)  # overview: nothing measured yet
    finally:
        for _, fig in pages:
            plt.close(fig)


def test_blank_measure_sheets_are_a_fillable_form(raw, tmp_path):
    import pymupdf as fitz

    from tirol.measure_sheet import build_sheets
    from tirol.measurements import readings_in_order

    build_sheets(raw, out_dir=tmp_path, csv_path=None)
    with fitz.open(tmp_path / "measurement_sheets_blank.pdf") as doc:
        names = [w.field_name for page in doc for w in page.widgets()]
        assert len(names) == len(set(names))
        ids = [rd.id for rd, _ in readings_in_order()]
        assert {f"{i}_gemeten" for i in ids} | {f"{i}_notitie" for i in ids} <= set(names)
        assert sum(n.endswith("_datum") for n in names) == len(doc) - 1  # every zone page, not the overview
        # every field lies inside its page
        for page in doc:
            for w in page.widgets():
                assert page.rect.contains(w.rect)


def test_every_reading_has_dutch_text():
    from tirol.measurements_nl import TIP, WAT

    assert set(WAT) == set(READINGS)
    assert set(TIP) <= set(READINGS)


def test_measure_sheet_labels_do_not_overlap(raw):
    """Measurement labels on every zone map are placed apart (the reason the sheets were rebuilt)."""
    import matplotlib.pyplot as plt

    from tirol.measure_sheet import build_pages

    pages = build_pages(raw, recorded={})
    try:
        for name, fig in pages[1:]:
            ax = fig.axes[0]
            r = fig.canvas.get_renderer()
            boxes = [t.get_window_extent(r) for t in ax.texts if t.get_bbox_patch() is not None]
            assert boxes, name
            for i, a in enumerate(boxes):
                for b in boxes[i + 1 :]:
                    ow = min(a.x1, b.x1) - max(a.x0, b.x0)
                    oh = min(a.y1, b.y1) - max(a.y0, b.y0)
                    assert ow <= 1 or oh <= 1, (name, a, b)
    finally:
        for _, fig in pages:
            plt.close(fig)


def test_apply_preserves_log_fields_on_cumulative_rerun(raw):
    # First run changes M24/M25 -> records non-empty fields in measurement_log
    r1 = apply(raw, rows(M24=5185, M25=5195))
    log1 = {e["id"]: e for e in r1.raw["meta"]["measurement_log"]}
    assert log1["M24"]["fields"]["W_party:path.0.0"][1] == 5190

    # Identical cumulative rerun (empty res.changes) preserves historical fields
    r2 = apply(r1.raw, rows(M24=5185, M25=5195))
    assert r2.changes == {}
    log2 = {e["id"]: e for e in r2.raw["meta"]["measurement_log"]}
    assert log2["M24"]["fields"] == log1["M24"]["fields"]

    # Cumulative rerun adding a new reading (M26) still preserves M24's historical fields
    r3 = apply(r1.raw, rows(M24=5185, M25=5195, M26=8400))
    log3 = {e["id"]: e for e in r3.raw["meta"]["measurement_log"]}
    assert log3["M24"]["fields"] == log1["M24"]["fields"]
    assert log3["M26"]["fields"]

    # Live plan.json keeps M32/M33 historical fields after M21 re-apply
    live_log = {e["id"]: e for e in raw["meta"]["measurement_log"]}
    assert live_log["M32"]["fields"]
    assert live_log["M33"]["fields"]


def test_multisession_element_completeness(raw):
    # Reset W_party to pre-site state
    w0 = next(w for w in raw["walls"] if w["id"] == "W_party")
    w0["confidence"] = w0.pop("confidence_before_site", w0["confidence"])
    w0.pop("measured_by", None)
    w0["source"] = w0["source"].split(" | site:")[0]

    # Session 1: only width (M24/M25) -> W_party is partial
    s1 = apply(raw, rows(M24=5185, M25=5195))
    assert "W_party" in s1.partial
    assert next(w for w in s1.raw["walls"] if w["id"] == "W_party")["confidence"] == "original_drawing"

    # Session 2: ONLY depth + thickness (M26, M29), WITHOUT repeating M24/M25 -> W_party becomes complete
    s2 = apply(s1.raw, rows(M26=8400, M29=267))
    assert "W_party" in s2.complete
    assert "W_party" not in s2.partial
    party = next(w for w in s2.raw["walls"] if w["id"] == "W_party")
    assert party["confidence"] == "measured_on_site"
    assert {"M24", "M25", "M26", "M29"} <= set(party["measured_by"])

    # Session 3: touching just one reading again keeps W_party complete
    s3 = apply(s2.raw, rows(M24=5186))
    assert "W_party" in s3.complete
    assert "W_party" not in s3.partial


def test_slant_wall_stateless_no_residual_leak(raw):
    # First, force large slant-wall residuals (> 30 mm) with 3 non-collinear widths
    noisy = apply(raw, rows(M95=1600, M96=2800, M92=2000))
    assert any("slanted wall:" in w for w in noisy.warnings)

    # SlantWall singleton in SPECS must not hold leaked residual state
    slant_spec = next(s for s in SPECS if isinstance(s, SlantWall))
    assert not hasattr(slant_spec, "residuals")

    # Subsequent apply with < 2 slant-wall readings must NOT emit any slanted-wall warning
    clean = apply(raw, rows(M24=5201))
    assert not any("slanted wall:" in w for w in clean.warnings)


def test_slant_wall_zero_syy_raises_measurement_error(raw):
    # Degenerate geometry where storage front and partition share the exact same y -> syy == 0
    bad = copy.deepcopy(raw)
    bf = next(w for w in bad["walls"] if w["id"] == "X_berging_front")
    bk = next(w for w in bad["walls"] if w["id"] == "X_berging_kitchen")
    bk["path"][0][1] = bf["path"][0][1]
    bk["path"][1][1] = bf["path"][0][1]
    slant_spec = next(s for s in SPECS if isinstance(s, SlantWall))
    with pytest.raises(MeasurementError, match="same y coordinate"):
        slant_spec.apply(bad, {"M95": 1600.0, "M96": 2400.0})


def test_m21_links_wc_and_mk_wall_heights(raw):
    # Live plan.json has W_toilet and W_mk updated by M21 to 2471
    assert get(raw, "W_toilet:height") == 2471
    assert get(raw, "W_mk:height") == 2471

    # M21 updates W_toilet & W_mk heights; M47 does not
    r_m21 = apply(raw, rows(M21=2480))
    assert get(r_m21.raw, "W_toilet:height") == 2480
    assert get(r_m21.raw, "W_mk:height") == 2480
    assert validate(Plan(r_m21.raw)) == []

    r_m47 = apply(raw, rows(M47=2440))
    assert get(r_m47.raw, "W_toilet:height") == 2471
    assert get(r_m47.raw, "W_mk:height") == 2471
    assert get(r_m47.raw, "W_entree:height") == 2440
    assert validate(Plan(r_m47.raw)) == []


def test_open_mid_on_l_shaped_wall():
    from tirol.measurements import _open_mid

    synthetic = {
        "walls": [{"id": "W_L", "path": [[0, 0], [0, 2000], [3000, 2000]]}],
        "openings": [
            {"id": "O_horiz", "wall": "W_L", "x_range": [1000, 2000]},
            {"id": "O_vert", "wall": "W_L", "y_range": [500, 1500]},
        ],
    }
    assert _open_mid(synthetic, "O_horiz") == (1500.0, 2000.0)
    assert _open_mid(synthetic, "O_vert") == (0.0, 1000.0)


def test_measure_sheet_greedy_empty_and_dot_id_formatting():
    from tirol.measure_sheet import _format_id_group, _greedy

    assert _greedy([], [], 1.0) == []
    assert _format_id_group(["M17", "M18", "M19", "M20"]) == "M17–M20"
    assert _format_id_group(["M06", "M12", "M107"]) == "M06 M12 M107"
    assert _format_id_group(["M17", "M18", "M19", "M107"]) == "M17–M19 M107"
