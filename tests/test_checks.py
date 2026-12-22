"""Design checks against the real base plan with small hand-built variants."""

from __future__ import annotations

from tirol.design.apply import apply_variant
from tirol.design.checks import Report, check_variant
from tirol.design.model import Variant
from tirol.plan import Plan

BASE_ITEMS = ["I_wc_toilet", "I_wc_fontein"]  # existing WC fittings in plan.json; dropped so tests start empty


def run(**changes) -> Report:
    v = Variant.model_validate({"name": "t", "title": "test", "status": "draft", "items_remove": BASE_ITEMS, **changes})
    return check_variant(apply_variant(v))


def has(report: Report, check: str, severity: str, *ids: str, text: str = "") -> bool:
    return any(
        f.check == check and f.severity == severity and set(ids) <= set(f.ids) and text in f.message
        for f in report.findings
    )


# --- a kitchen in the extension: run against X_right (front faces -x), island facing it, fridge at the rear ------
KITCHEN = [
    {"id": "run", "type": "kitchen_run", "x": 4870, "y": 9750, "rotation": 270, "w": 2100,
     "features": [{"role": "sink", "offset": 400}, {"role": "dishwasher", "offset": 1000}]},
    {"id": "island", "type": "kitchen_island", "x": 2860, "y": 9700, "rotation": 90, "w": 2000,
     "features": [{"role": "hob", "offset": 1000}]},
    {"id": "fridge", "type": "fridge_tall", "x": 1000, "y": 10510, "rotation": 0},
]  # fmt: skip


def test_no_changes_no_errors():
    r = run()
    assert r.ok, r.to_text()
    assert not [f for f in r.findings if f.severity == "warning"], r.to_text()
    routes = r.metrics["routes_mm"]
    assert {"living", "stair foot F_stair", "garden door O_dining_doors"} <= routes.keys()
    assert all(w >= 900 for w in routes.values())
    assert r.metrics["sanitary_rooms"]["R_toilet"]["kind"] == "wc"
    assert 85 < r.metrics["total_room_area_m2"] < 100
    text = r.to_text()
    assert "0 errors" in text and "## Walkway widths" in text and "## Metrics" in text


def test_sofa_in_party_wall_is_error():
    r = run(items=[{"id": "sofa", "type": "sofa_3", "x": 5150, "y": 6500, "rotation": 270}])
    assert not r.ok
    assert has(r, "items", "error", "sofa", "W_party")
    finding = next(f for f in r.findings if f.check == "items" and "sofa" in f.ids)
    assert finding.where == (5150, 6500)


def storage_ceiling() -> int:
    """Ceiling of the storage (x = -1000, y = 3000 lies in it): site-measured, so read it, don't hard-code it."""
    return next(r for r in Plan.load().rooms if r["id"] == "R_storage")["ceiling_height"]


def test_item_overlap_and_ceiling():
    r = run(items=[
        {"id": "pax", "type": "wardrobe", "x": -1000, "y": 3000, "rotation": 90, "h": storage_ceiling() + 10},
        {"id": "a1", "type": "armchair", "x": 1000, "y": 4000},
        {"id": "a2", "type": "armchair", "x": 1400, "y": 4000},
    ])  # fmt: skip
    assert has(r, "items", "error", "pax", text="ceiling")
    assert has(r, "items", "error", "a1", "a2", text="hard bodies overlap")


def test_floor_to_ceiling_cabinet_warns_while_taller_errors():
    c = storage_ceiling()
    r_fit = run(items=[{"id": "cab", "type": "wardrobe", "x": -1000, "y": 3000, "rotation": 90, "h": c}])
    assert r_fit.ok, r_fit.to_text()
    assert has(r_fit, "items", "warning", "cab", text="ceiling")
    assert not has(r_fit, "items", "error", "cab", text="ceiling")

    r_tall = run(items=[{"id": "cab", "type": "wardrobe", "x": -1000, "y": 3000, "rotation": 90, "h": c + 10}])
    assert not r_tall.ok
    assert has(r_tall, "items", "error", "cab", text="ceiling")


def test_soft_items_and_rug_may_overlap():
    r = run(items=[
        {"id": "rug", "type": "rug", "x": 1500, "y": 5000},
        {"id": "table", "type": "coffee_table", "x": 1500, "y": 5000},
        {"id": "sofa", "type": "sofa_3", "x": 1500, "y": 6500, "rotation": 180},
    ])  # fmt: skip
    assert r.ok, r.to_text()
    assert not any(f.check == "items" for f in r.findings)


def test_dining_chair_tucked_under_table_is_fine_but_deeper_warns():
    table = {"id": "table", "type": "dining_table_4", "x": 2600, "y": 4000}  # 1400 x 900: edge at y 3550
    tucked = run(items=[table, {"id": "chair", "type": "dining_chair", "x": 2600, "y": 3445}])  # seat 200 under
    assert not any(f.check == "items" for f in tucked.findings), tucked.to_text()
    deep = run(
        items=[table, {"id": "chair", "type": "dining_chair", "x": 2600, "y": 3550}]
    )  # centre on the edge: 305 under
    assert has(deep, "items", "warning", "table", "chair", text="tucked under")


def test_clearance_blocked_is_warning():
    r = run(items=[
        {"id": "tv", "type": "tv_unit", "x": 1500, "y": 7000, "rotation": 0},
        {"id": "chair", "type": "armchair", "x": 1500, "y": 6300},
    ])  # fmt: skip
    assert has(r, "clearances", "warning", "tv", "chair", text="blocked")


def test_toilet_far_from_stack_warns_and_reports_distance():
    r = run(items=[{"id": "wc", "type": "toilet_floor", "x": -2000, "y": 9500, "rotation": 90}])
    assert has(r, "soil_stack", "warning", "wc")
    row = next(d for d in r.metrics["drains"] if d["id"] == "wc")
    assert row["manhattan_mm"] > row["euclid_mm"] > 4000
    assert row["pipe_mm"] == 110
    assert has(r, "soil_stack", "info", text="systeemvloer")


def test_toilet_near_stack_is_info():
    r = run(items=[{"id": "wc", "type": "toilet_wall_hung", "x": 3300, "y": 270, "rotation": 180}])
    assert has(r, "soil_stack", "info", "wc")
    assert not has(r, "soil_stack", "warning", "wc")


def test_removing_party_wall_is_structural_error():
    r = run(walls_remove=["W_party"])
    assert has(r, "structure", "error", "W_party", text="structural engineer")


def test_removing_rear_wall_and_pier_opening_warn():
    r = run(walls_remove=["W_rear_orig"])
    assert has(r, "structure", "warning", "W_rear_orig", text="pier + lintels")
    assert has(r, "geometry", "info", text="openings removed with their wall")
    r2 = run(openings_modify=[{"id": "O_rear_1", "x_range": [220, 3000]}])
    assert has(r2, "structure", "warning", "O_rear_1", "W_rear_orig", text="pier")


def test_opening_in_party_wall_is_error():
    r = run(openings_add=[{"id": "O_new", "wall": "W_party", "kind": "door", "y_range": [6000, 6900]}])
    assert has(r, "structure", "error", "O_new", "W_party")
    assert has(r, "door_swings", "info", "O_new", text="swing not specified")


def test_kitchen_triangle_and_island():
    r = run(items=KITCHEN)
    wt = r.metrics["work_triangle"]
    assert set(wt) == {"sink-hob", "hob-fridge", "fridge-sink", "sum"}
    assert 2000 < wt["sink-hob"] < 2200
    assert wt["fridge-sink"] > 2700
    assert has(r, "kitchen", "warning", text="work triangle outside guidance")
    assert has(r, "kitchen", "warning", "island", text="crosses")
    # 1200 between the run front (x 4560) and the island front (x 3860) -> no warning, only info
    assert has(r, "kitchen", "info", "island", "run", text="1200 mm")
    assert r.metrics["counter_length_mm"] == 4100
    drains = {(d["id"], d["role"]) for d in r.metrics["drains"]}
    assert {("run", "sink"), ("run", "dishwasher")} <= drains


def test_island_too_close_is_error():
    items = [dict(KITCHEN[0]), dict(KITCHEN[1], x=2860 + 400)]
    r = run(items=items)
    assert has(r, "kitchen", "error", "island", "run")


def test_hob_landing_and_prep_space():
    r = run(items=[{"id": "run", "type": "kitchen_run", "x": 4870, "y": 9750, "rotation": 270, "w": 2100,
                    "features": [{"role": "hob", "offset": 350}, {"role": "sink", "offset": 1100}]}])  # fmt: skip
    assert has(r, "kitchen", "warning", "run", text="landing")
    assert has(r, "kitchen", "warning", "run", text="prep space")
    assert has(r, "kitchen", "warning", "run", text="counter length")


def test_door_swing_blocked_by_item():
    r = run(
        openings_modify=[{"id": "O_living_hall", "swing": {"into": "left", "hinge": "start"}}],
        items=[{"id": "chair", "type": "armchair", "x": 2500, "y": 1800, "rotation": 90}],
    )
    assert has(r, "door_swings", "error", "O_living_hall", "chair")
    r2 = run(openings_modify=[{"id": "O_living_hall", "swing": {"into": "right", "hinge": "start"}}])
    # only the (real) clashes with the meterkast may remain: its door also swings into the hall, and the measured
    # 823 opening (M11, 2026-12-10) lets a right-swinging leaf reach the meterkast wall W_mk
    others = [
        f
        for f in r2.findings
        if f.check == "door_swings" and f.severity != "info" and not {"O_meterkast", "W_mk"} & set(f.ids)
    ]
    assert not others, r2.to_text()


def test_narrow_hall_route_warning():
    r = run(items=[{"id": "shelf", "type": "shelving", "x": 5000, "y": 1200, "rotation": 270}])
    assert 800 <= r.metrics["routes_mm"]["living"] < 900
    assert has(r, "walkways", "warning", "O_front_door", text="living")


def test_blocked_route_is_error():
    r = run(items=[{"id": "shelf", "type": "wardrobe", "x": 4600, "y": 1200, "w": 1200}])
    assert has(r, "walkways", "error", "O_front_door")


def test_small_wc_is_error():
    r = run(
        rooms_remove=["R_toilet"],
        rooms_add=[{"id": "R_wc", "name_en": "WC", "zone": "wc", "polygon": [[2643, 0], [3443, 0], [3443, 940],
                                                                           [2643, 940]]}],
        items=[{"id": "wc", "type": "toilet_wall_hung", "x": 3043, "y": 270, "rotation": 180}],
    )  # fmt: skip
    assert has(r, "sanitary", "error", "R_wc", text="Bouwbesluit")
    assert has(r, "sanitary", "info", "R_wc", text="turning circle")


def test_floor_buildup_headroom_and_riser():
    r = run(floor_buildup={"system": "new_screed", "added_height_mm": 60})
    assert has(r, "floor", "warning", "R_kitchen_dining", text="clear height")
    assert has(r, "floor", "warning", "F_stair", text="first riser")
    assert r.metrics["clear_height_mm"]["R_living"] == 2390


def test_wet_item_against_party_wall_note():
    r = run(items=[{"id": "wm", "type": "washing_machine", "x": 4880, "y": 7000, "rotation": 270}])
    assert has(r, "structure", "info", "wm", "W_party", text="no pipe chases")


def test_counters_joined_end_to_end_are_not_facing():
    from tirol.design.apply import apply_variant
    from tirol.design.checks import check_variant
    from tirol.design.model import Variant

    v = Variant.model_validate({"name": "t", "title": "t", "status": "draft", "items": [
        {"id": "pen", "type": "kitchen_peninsula", "x": 2000, "y": 9500, "w": 2000, "rotation": 180},
        {"id": "run", "type": "kitchen_run", "x": 3600, "y": 9500, "w": 1200, "d": 900, "rotation": 180},
    ]})  # fmt: skip
    msgs = [f.message for f in check_variant(apply_variant(v)).findings if f.check == "kitchen"]
    assert not any("facing counters" in m for m in msgs), msgs


# --- an island built around the pier of the 1985 rear wall ----------------------------------------------------
PIER_ISLAND = {"id": "island", "type": "kitchen_island", "x": 2860, "y": 8420, "rotation": 90, "w": 2800,
               "room": "R_living"}  # fmt: skip


def test_island_through_pier_without_encloses_is_error():
    r = run(items=[PIER_ISLAND])
    assert has(r, "items", "error", "island", "W_rear_orig", text="intersects wall")


def test_island_enclosing_pier_is_info():
    r = run(items=[{**PIER_ISLAND, "encloses": ["W_rear_orig"]}])
    assert r.ok, r.to_text()
    assert has(r, "items", "info", "island", "W_rear_orig", text="built around")
    # only the pier (site-measured: between O_rear_1 and O_rear_2, W_rear_orig thick) counts as wall inside it,
    # not the openings beside it
    plan = Plan.load()
    ops = {o["id"]: o for o in plan.raw["openings"]}
    wall = next(w for w in plan.raw["walls"] if w["id"] == "W_rear_orig")
    pier = (ops["O_rear_2"]["x_range"][0] - ops["O_rear_1"]["x_range"][1]) * wall["thickness"] / 1e6
    assert any(f"{pier:.3f} m2" in f.message for f in r.findings if "built around" in f.message)
    # the openings next to the pier are floor for its clearances
    assert not has(r, "clearances", "warning", "island")


def test_koof_shrinking_wc_is_a_warning_not_an_error():
    koof = {"id": "K", "path": [[2643, 0], [2643, 940]], "thickness": 150, "grow": "right", "height": 1200}
    small = [[2793, 0], [3913, 0], [3913, 940], [2793, 940]]
    r = run(walls_add=[koof], rooms_modify=[{"id": "R_toilet", "polygon": small}])
    assert has(r, "sanitary", "warning", "R_toilet", "K", text="koof")
    assert not has(r, "sanitary", "error", "R_toilet")
    full = run(walls_add=[{**koof, "height": 2450}], rooms_modify=[{"id": "R_toilet", "polygon": small}])
    assert has(full, "sanitary", "error", "R_toilet")


def test_kitchen_programme():
    # KITCHEN has sink, dishwasher, hob and a fridge only: freezer and both ovens are missing
    r = run(items=KITCHEN)
    assert has(r, "kitchen", "error", text="no freezer, oven, oven_compact")
    full = [*KITCHEN[:2], {"id": "tall", "type": "kitchen_run_tall", "x": 4870, "y": 11200, "rotation": 270,
                           "w": 1800, "h": 2000, "features": [{"role": "fridge", "offset": 300},
                           {"role": "freezer", "offset": 900}, {"role": "oven", "offset": 1500},
                           {"role": "oven_compact", "offset": 1500}]}]  # fmt: skip
    r = run(items=full)
    assert not has(r, "kitchen", "error", text="programme")
    assert has(r, "kitchen", "info", text="kitchen programme complete")
    # a freezer in an under-counter run is not a tall unit
    low = [*full[:2], dict(full[2], features=[f for f in full[2]["features"] if f["role"] != "freezer"])]
    low[0] = dict(low[0], features=[*low[0]["features"], {"role": "freezer", "offset": 1700}])
    assert has(run(items=low), "kitchen", "warning", "run", text="not in a tall unit")


def test_feature_depth_moves_point_towards_front():
    """A hob on the cook side of a deep island sits `depth` mm in front of the island's centre line."""
    items = [dict(KITCHEN[1], d=1200, features=[{"role": "hob", "offset": 1000, "depth": 300}])]
    island = next(it for it in apply_variant(Variant.model_validate(
        {"name": "t", "title": "test", "status": "draft", "items_remove": BASE_ITEMS, "items": items})).items
        if it.id == "island")  # fmt: skip
    hx, hy = island.feature_points()["hob"]
    # rotation 90: the front faces +x
    assert abs(hx - 3160) < 1e-6 and abs(hy - 9700) < 1e-6


def test_island_and_peninsula_drains_and_drain_point():
    from tirol.design.render_plan import _drain_point

    items = [
        {
            "id": "isl_wet",
            "type": "kitchen_island",
            "x": 2860,
            "y": 9700,
            "rotation": 90,
            "w": 2000,
            "features": [{"role": "sink", "offset": 500}, {"role": "dishwasher", "offset": 1400}],
        },
        {
            "id": "pen_dw",
            "type": "kitchen_peninsula",
            "x": 1000,
            "y": 9700,
            "rotation": 0,
            "w": 1500,
            "features": [{"role": "dishwasher", "offset": 400}],
        },
        {
            "id": "isl_dry",
            "type": "kitchen_island",
            "x": 2860,
            "y": 6500,
            "rotation": 90,
            "w": 1600,
            "features": [{"role": "hob", "offset": 800}],
        },
        {
            "id": "pen_tap",
            "type": "kitchen_peninsula",
            "x": 1200,
            "y": 6500,
            "rotation": 0,
            "w": 1200,
            "features": [{"role": "tap", "offset": 300}],
        },
    ]
    av = apply_variant(
        Variant.model_validate(
            {"name": "t", "title": "test", "status": "draft", "items_remove": BASE_ITEMS, "items": items}
        )
    )
    by_id = {it.id: it for it in av.items}
    assert by_id["isl_wet"].has_drain is True
    assert by_id["pen_dw"].has_drain is True
    assert by_id["pen_tap"].has_drain is True
    assert by_id["isl_dry"].has_drain is False
    assert _drain_point(by_id["isl_wet"]) == by_id["isl_wet"].feature_points()["sink"]
    assert _drain_point(by_id["pen_tap"]) == by_id["pen_tap"].feature_points()["tap"]
    assert _drain_point(by_id["pen_dw"]) == by_id["pen_dw"].feature_points()["dishwasher"]

    r = check_variant(av)
    drains = {(d["id"], d["role"]) for d in r.metrics["drains"]}
    assert {("isl_wet", "sink"), ("isl_wet", "dishwasher"), ("pen_dw", "dishwasher"), ("pen_tap", "tap")} <= drains
    assert all(d["id"] != "isl_dry" for d in r.metrics["drains"])


def test_serving_hatch_not_passable_and_narrow_opening_measured():
    from tirol.design.checks_common import Ctx

    # Replace O_living_hall with a raised serving hatch (sill 900) and close O_stair_kast: must not connect hall->living
    v_hatch = Variant.model_validate(
        {
            "name": "t",
            "title": "test",
            "status": "draft",
            "items_remove": BASE_ITEMS,
            "openings_remove": ["O_living_hall", "O_stair_kast"],
            "openings_add": [
                {
                    "id": "O_hatch",
                    "wall": "W_entree",
                    "kind": "opening",
                    "y_range": [1600, 2400],
                    "sill": 900,
                    "height": 1000,
                }
            ],
        }
    )
    av_hatch = apply_variant(v_hatch)
    assert all(d.id != "O_hatch" for d in Ctx(av_hatch).passable)
    r_hatch = check_variant(av_hatch)
    assert r_hatch.metrics["routes_mm"]["living"] == 0
    assert has(r_hatch, "walkways", "error", "O_front_door", text="living")

    # Narrow 550 mm wall opening (kind='opening') must be measured by erosion (~550 mm), not bridged to 1210 mm
    r_narrow = run(
        openings_remove=["O_rear_2"],
        openings_modify=[{"id": "O_rear_1", "x_range": [1200, 1750]}],
    )
    assert 500 <= r_narrow.metrics["routes_mm"]["garden door O_dining_doors"] <= 560
    assert has(r_narrow, "walkways", "error", "O_front_door", text="O_dining_doors")


def test_shallow_cabinet_blocking_door_breaks_walkway():
    # O_living_hall is on W_entree (x ~ 3018, y ~ 1538..2361); with O_stair_kast closed, it is the sole route to living.
    # A shallow 300 mm deep bookcase across its living-room face (flush or 80 mm off) must block the doorway instead
    # of being jumped over by the 400 mm doorway bridge.
    assert run(openings_remove=["O_stair_kast"]).metrics["routes_mm"]["living"] >= 1200
    for x in (2860, 2780):
        r = run(
            openings_remove=["O_stair_kast"],
            items=[{"id": "blk", "type": "bookcase", "x": x, "y": 1950, "rotation": 90}],
        )
        assert r.metrics["routes_mm"]["living"] == 0
        assert has(r, "walkways", "error", "O_front_door", text="living")


def test_structure_modified_walls_no_duplicate_rear_and_dynamic_pier():
    # Removing W_rear_orig emits exactly one structural warning (no duplicate)
    r_rm = run(walls_remove=["W_rear_orig"])
    rear_warns = [f for f in r_rm.findings if f.check == "structure" and "W_rear_orig" in f.ids]
    assert len(rear_warns) == 1
    assert "pier + lintels" in rear_warns[0].message

    # Modifying load-bearing walls triggers structural checks; metadata-only or partition edits do not
    r_party = run(walls_modify=[{"id": "W_party", "thickness": 150}])
    assert has(r_party, "structure", "error", "W_party", text="modified")
    r_meta = run(walls_modify=[{"id": "W_party", "note": "note only"}])
    assert not has(r_meta, "structure", "error", "W_party")
    assert not has(r_meta, "structure", "warning", "W_party")
    r_rear_mod = run(walls_modify=[{"id": "W_rear_orig", "thickness": 200}])
    rear_mod = [f for f in r_rear_mod.findings if f.check == "structure" and "W_rear_orig" in f.ids]
    assert len(rear_mod) == 1 and rear_mod[0].severity == "warning" and "modified" in rear_mod[0].message
    r_ext = run(walls_modify=[{"id": "X_rear_dining", "thickness": 200}])
    assert has(r_ext, "structure", "warning", "X_rear_dining", text="modified")
    r_part = run(walls_modify=[{"id": "W_entree", "thickness": 80}])
    assert not any(f.check == "structure" and "W_entree" in f.ids for f in r_part.findings)

    # Dynamic pier from base plan (2606..3202, not stale hardcoded 2600..3230)
    r_clear = run(openings_modify=[{"id": "O_rear_2", "x_range": [3210, 4853]}])
    assert not has(r_clear, "structure", "warning", "O_rear_2", text="pier")
    r_hit = run(openings_modify=[{"id": "O_rear_1", "x_range": [212, 2700]}])
    assert has(r_hit, "structure", "warning", "O_rear_1", "W_rear_orig", text="x 2606-3202")


def test_runs_transitive_connected_component_grouping():
    from tirol.design.checks_common import Ctx
    from tirol.design.checks_rooms import _runs

    # Place left (A) and right (B) first, then middle bridge (C): transitive grouping must merge all 3 into 1 run.
    v = Variant.model_validate(
        {
            "name": "t",
            "title": "test",
            "status": "draft",
            "items_remove": BASE_ITEMS,
            "items": [
                {"id": "A", "type": "sink_unit", "x": 1400, "y": 9500, "rotation": 0},  # x: 1000..1800
                {"id": "B", "type": "hob_unit", "x": 2800, "y": 9500, "rotation": 0},  # x: 2400..3200
                {"id": "C", "type": "dishwasher", "x": 2100, "y": 9500, "rotation": 0},  # x: 1800..2400 (bridges A & B)
            ],
        }
    )
    groups = _runs(Ctx(apply_variant(v)))
    assert len(groups) == 1
    assert {it.id for it in groups[0]} == {"A", "B", "C"}


def test_freestanding_and_tall_unit_traits_checked_for_aisles():
    # kitchen_counter_through_wall facing an American fridge / oven column triggers facing-counter check;
    # a perpendicular tall unit does not.
    r = run(
        items=[
            {
                "id": "ctw",
                "type": "kitchen_counter_through_wall",
                "x": 2500,
                "y": 9500,
                "rotation": 0,
                "w": 2400,
                "features": [{"role": "sink", "offset": 600}],
            },
            # facing ctw across an 800 mm gap (front faces +y toward ctw's front -y) -> error (< 900)
            {"id": "af", "type": "fridge_american", "x": 2000, "y": 9500 - 625 - 800 - 370, "rotation": 180},
            # facing ctw across a 1050 mm gap -> warning (< 1200)
            {"id": "ov", "type": "oven_column", "x": 3100, "y": 9500 - 625 - 1050 - 310, "rotation": 180},
            # perpendicular tall unit right behind ctw -> ignored by facing check
            {"id": "perp", "type": "oven_column", "x": 3400, "y": 9500 + 625 + 600, "rotation": 270},
        ]
    )
    assert has(r, "kitchen", "error", "ctw", "af", text="facing counters")
    assert has(r, "kitchen", "warning", "ctw", "ov", text="facing counters")
    assert not has(r, "kitchen", "error", "ctw", "perp", text="facing counters")
    assert not has(r, "kitchen", "warning", "ctw", "perp", text="facing counters")


def test_door_geom_hinge_ordering_matches_dominant_axis_on_tilted_wall():
    import math

    from tirol.design.checks_common import DoorGeom, door_swing_leaves

    # Vertical wall with a tiny negative x-slant (like site-measured W_left): start hinge must stay at lower y (6500).
    ang = math.atan2(900.0, -0.003)
    b = {
        "id": "O_v",
        "wall": "W_v",
        "kind": "door",
        "center": [-194.0, 6950.0],
        "length": 900.0,
        "depth": 290.0,
        "angle_rad": ang,
    }
    wall = {"id": "W_v", "thickness": 250.0}
    swing = {"into": "right", "hinge": "start"}
    dg = DoorGeom.from_box({"id": "O_v", "kind": "door", "swing": swing, "y_range": [6500, 7400]}, wall, b)
    assert dg.ends[0][1] < dg.ends[1][1]
    assert abs(dg.ends[0][1] - 6500.0) < 0.1
    assert dg.swing_leaves() == door_swing_leaves(b, wall, swing)
