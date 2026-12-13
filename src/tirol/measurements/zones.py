"""Per-zone measurement spec builders (zones Z1–Z6) and registry lookups."""

from __future__ import annotations

import math

from tirol.fields import expr_refs
from tirol.measurements.engine import (
    BF,
    BFT,
    BK,
    BKT,
    CF,
    CL,
    CR,
    CY,
    DT,
    DX0,
    DY,
    ET,
    EX,
    EY,
    FT,
    KT,
    KY,
    LT,
    PT,
    PX,
    RT,
    RY,
    SX,
    SY,
    TIP_CEIL,
    TIP_HEAD,
    TIP_REVEAL,
    XR,
    XRT,
    Check,
    Coord,
    Fields,
    Near,
    PointFixture,
    Reading,
    RectFixture,
    Spec,
    g,
)
from tirol.measurements.markers import (
    _cum_marker,
    _dining_marker,
    _facet_diag_marker,
    _facet_marker,
    _lintel_marker,
    _m02_points,
    _open_mid,
    _slant_x,
    _window_marker,
    _x_open,
    _y_open,
    diag,
    dim,
    pt,
)
from tirol.measurements.solvers import KitchenFacets, SlantWall, _xy, kitchen_anchor


def _coord(priority: str, why: str, readings: list[Reading], target: str, links=()) -> Coord:
    return Coord(priority, why, readings, target=target, links=list(links))


def _check(priority: str, why: str, reading: Reading, predict, element: str = "") -> Check:
    return Check(priority, why, [reading], predict=predict, element=element)


def zone_1() -> list[Spec]:
    """Z1: street side (outside, front-left) + slanted wall definition."""
    return [
        _coord(
            "A",
            "Fixes the storage front wall (and so the start of the slanted wall) relative to the house.",
            [
                Reading(
                    "M01",
                    "Z1",
                    "Outside: from the house's front-left corner (front facade brick face) along the end facade to the "
                    "storage front wall's outer face",
                    lambda r: [dim((-g(r, LT) - 120, -g(r, FT)), (-g(r, LT) - 120, g(r, BF) - g(r, BFT)))],
                    base=[(-1, FT), (1, BFT)],
                    tip="Hook the tape on the front corner, run it along the end facade at ~1 m height.",
                )
            ],
            BF,
            [
                Near(1, [(1, BF)], ["X_berging_front", "R_storage"]),
                # the slanted wall starts at the storage front's outer face: keep it there
                Near(1, [(1, BF), (-1, BFT)], ["X_slant"], tol=40),
            ],
        ),
        SlantWall(
            "A",
            "Defines the slanted wall on the plot boundary (thickness from M02; line from M92, M95, M96 + kitchen P0).",
            [
                Reading(
                    "M02",
                    "Z1",
                    "Outside: storage front width, from the house end facade face to the outer corner of the slanted wall",
                    lambda r: [dim(*_m02_points(r))],
                    tip="Along the storage front wall outside, square to the end facade. Gives the slanted wall's thickness.",
                ),
                Reading(
                    "M92",
                    "Z5",
                    "Kitchen width along the storage partition: end-wall face (x = outer face of the old end wall) to the "
                    "slanted wall face",
                    lambda r: [
                        dim(
                            (-g(r, LT), g(r, BK) + g(r, BKT) + 120),
                            (_slant_x(r, g(r, BK) + g(r, BKT)), g(r, BK) + g(r, BKT) + 120),
                        )
                    ],
                    tip="Keep the tape against the partition so it stays square to the end wall.",
                ),
                Reading(
                    "M95",
                    "Z6",
                    "Storage front width (inside): end-wall face to the slanted wall face, along the front wall",
                    lambda r: [dim((-g(r, LT), g(r, BF) + 120), (_slant_x(r, g(r, BF)), g(r, BF) + 120))],
                    tip="At ~1 m height, tape against the front wall.",
                ),
                Reading(
                    "M96",
                    "Z6",
                    "Storage rear width (inside): end-wall face to the slanted wall face, along the partition to the kitchen",
                    lambda r: [dim((-g(r, LT), g(r, BK) - 120), (_slant_x(r, g(r, BK)), g(r, BK) - 120))],
                ),
            ],
            p0_ids=("M86", "M87"),
        ),
        _coord(
            "B",
            "Facade build-up; also the zero for M01 (front corner).",
            [
                Reading(
                    "M03",
                    "Z1",
                    "Front facade thickness at the front-door reveal (inner plaster face to outer brick face)",
                    lambda r: [pt((_x_open(r, "O_front_door", 0) - 60, -g(r, FT) / 2))],
                    tip=TIP_REVEAL,
                )
            ],
            FT,
        ),
    ]


def zone_2() -> list[Spec]:
    """Z2: hall, front door, WC, meter cupboard, crawl hatch, stair metrics."""
    return [
        _coord(
            "B",
            "Front door position (new hall layout / threshold for underfloor heating).",
            [
                Reading(
                    "M04",
                    "Z2",
                    "Hall: party-wall face to the nearest jamb (reveal) of the front-door opening",
                    lambda r: [dim((g(r, PX), 150), (_x_open(r, "O_front_door", 1), 150))],
                    base=[(1, PX)],
                    sign=-1,
                )
            ],
            "O_front_door:x_range.1",
        ),
        _coord(
            "B",
            "Front door opening width.",
            [
                Reading(
                    "M05",
                    "Z2",
                    "Front-door opening width between the reveals (wall opening, not the frame's clear width)",
                    lambda r: [dim((_x_open(r, "O_front_door", 0), 300), (_x_open(r, "O_front_door", 1), 300))],
                    base=[(1, "O_front_door:x_range.1")],
                    sign=-1,
                    tip="Note the frame's clear width in the note column too.",
                )
            ],
            "O_front_door:x_range.0",
        ),
        _coord(
            "B",
            "Door height (3D model).",
            [
                Reading(
                    "M06",
                    "Z2",
                    "Front-door opening height",
                    lambda r: [pt((sum(g(r, "O_front_door:x_range")) / 2, 450))],
                    tip=TIP_HEAD,
                )
            ],
            "O_front_door:height",
        ),
        _coord(
            "A",
            "Position of the living/hall partition (Funda vs 1985 disagree; hall was altered).",
            [
                Reading(
                    "M07",
                    "Z2",
                    "Hall width at the back of the hall (~0.2 m before the stair wall): partition face to party-wall face",
                    lambda r: [
                        dim((g(r, EX) + g(r, ET), g(r, EY) - g(r, ET) - 200), (g(r, PX), g(r, EY) - g(r, ET) - 200))
                    ],
                    base=[(1, PX), (-1, ET)],
                    sign=-1,
                )
            ],
            EX,
            [
                Near(0, [(1, EX)], ["W_entree", "R_living"]),
                Near(0, [(1, EX), (1, ET)], ["R_hall", "W_mk", "W_shaft", "R_meterkast"]),
            ],
        ),
        _coord(
            "A",
            "Depth of the hall = where the stair enclosure starts (1985: 3265, Funda: 2700).",
            [
                Reading(
                    "M08",
                    "Z2",
                    "Hall depth: front wall inner face to the hall face of the cross wall (stair side), along the party wall",
                    lambda r: [dim((g(r, PX) - 150, 0), (g(r, PX) - 150, g(r, EY) - g(r, ET)))],
                    base=[(1, ET)],
                )
            ],
            EY,
            [
                Near(1, [(1, EY)], ["W_entree", "W_stair", "R_living", "R_stair", "F_stair"]),
                Near(1, [(1, EY), (-1, ET)], ["R_hall"], tol=25),
            ],
        ),
        _coord(
            "B",
            "Partition thickness (7 cm gypsum per 1985 spec — verify).",
            [
                Reading(
                    "M09",
                    "Z2",
                    "Thickness of the living/hall partition at the living→hall door reveal",
                    lambda r: [pt((g(r, EX) + g(r, ET) / 2, sum(g(r, "O_living_hall:y_range")) / 2))],
                    tip=TIP_REVEAL,
                )
            ],
            ET,
            [
                Near(0, [(1, EX), (1, ET)], ["R_hall", "W_mk", "W_shaft", "R_meterkast"]),
                Near(1, [(1, EY), (-1, ET)], ["R_hall"], tol=25, factor=-1),
            ],
        ),
        _coord(
            "B",
            "Current living→hall door position (moved after 1985).",
            [
                Reading(
                    "M10",
                    "Z2",
                    "Hall: cross-wall face (stair side) to the nearest jamb of the living→hall door",
                    lambda r: [
                        dim((g(r, EX) + 200, g(r, EY) - g(r, ET)), (g(r, EX) + 200, _y_open(r, "O_living_hall", 1)))
                    ],
                    base=[(1, EY), (-1, ET)],
                    sign=-1,
                )
            ],
            "O_living_hall:y_range.1",
        ),
        _coord(
            "B",
            "Door width.",
            [
                Reading(
                    "M11",
                    "Z2",
                    "Living→hall door opening width (between reveals)",
                    lambda r: [
                        dim(
                            (g(r, EX) + 350, _y_open(r, "O_living_hall", 0)),
                            (g(r, EX) + 350, _y_open(r, "O_living_hall", 1)),
                        )
                    ],
                    base=[(1, "O_living_hall:y_range.1")],
                    sign=-1,
                )
            ],
            "O_living_hall:y_range.0",
        ),
        _coord(
            "B",
            "Door height.",
            [
                Reading(
                    "M12",
                    "Z2",
                    "Living→hall door opening height",
                    lambda r: [pt((g(r, EX) + 120, sum(g(r, "O_living_hall:y_range")) / 2))],
                    tip=TIP_HEAD,
                )
            ],
            "O_living_hall:height",
        ),
        _coord(
            "B",
            "WC door position.",
            [
                Reading(
                    "M13",
                    "Z2",
                    "Hall: front wall inner face to the nearest jamb of the WC door",
                    lambda r: [dim((4150, 0), (4150, _y_open(r, "O_toilet", 0)))],
                )
            ],
            "O_toilet:y_range.0",
        ),
        _coord(
            "B",
            "WC door width.",
            [
                Reading(
                    "M14",
                    "Z2",
                    "WC door opening width (between reveals)",
                    lambda r: [dim((4300, _y_open(r, "O_toilet", 0)), (4300, _y_open(r, "O_toilet", 1)))],
                    base=[(1, "O_toilet:y_range.0")],
                )
            ],
            "O_toilet:y_range.1",
        ),
        _coord(
            "B",
            "Meter-cupboard door (keep it accessible; gas/electric entry).",
            [
                Reading(
                    "M15",
                    "Z2",
                    "Hall: partition face (living/hall wall) to the nearest jamb of the meter-cupboard door",
                    lambda r: [dim((g(r, EX) + g(r, ET), 1600), (_x_open(r, "O_meterkast", 0), 1600))],
                    base=[(1, EX), (1, ET)],
                )
            ],
            "O_meterkast:x_range.0",
        ),
        _coord(
            "B",
            "Meter-cupboard door width.",
            [
                Reading(
                    "M16",
                    "Z2",
                    "Meter-cupboard door opening width",
                    lambda r: [dim((_x_open(r, "O_meterkast", 0), 1750), (_x_open(r, "O_meterkast", 1), 1750))],
                    base=[(1, "O_meterkast:x_range.0")],
                )
            ],
            "O_meterkast:x_range.1",
        ),
        _coord(
            "B",
            "WC door height.",
            [
                Reading(
                    "M107",
                    "Z2",
                    "WC door opening height",
                    lambda r: [pt((4050, sum(g(r, "O_toilet:y_range")) / 2))],
                    tip=TIP_HEAD,
                )
            ],
            "O_toilet:height",
        ),
        _coord(
            "B",
            "Meter-cupboard door height.",
            [
                Reading(
                    "M108",
                    "Z2",
                    "Meter-cupboard door opening height",
                    lambda r: [pt((sum(g(r, "O_meterkast:x_range")) / 2, 1500))],
                    tip=TIP_HEAD,
                )
            ],
            "O_meterkast:height",
        ),
        _coord(
            "B",
            "WC ceiling koof depth (headroom & lighting above the toilet).",
            [
                Reading(
                    "M109",
                    "Z2",
                    "WC ceiling koof depth: back wall inner face to front face of the ceiling koof",
                    lambda r: [
                        dim(
                            (g(r, "F_wc_ceiling_koof:polygon.0.0"), 470),
                            (g(r, "F_wc_ceiling_koof:polygon.1.0"), 470),
                        )
                    ],
                    base=[(1, "F_wc_ceiling_koof:polygon.0.0")],
                    tip="Measure overhead along the ceiling from the WC back wall (behind the toilet) to the vertical drop face of the koof.",
                )
            ],
            "F_wc_ceiling_koof:polygon.1.0",
            [Fields(["F_wc_ceiling_koof:polygon.2.0"])],
        ),
        _coord(
            "B",
            "WC ceiling koof drop below the ceiling (underside clearance above the toilet).",
            [
                Reading(
                    "M110",
                    "Z2",
                    "WC ceiling koof drop: WC ceiling down to the underside of the koof",
                    lambda r: [
                        pt(
                            (
                                (g(r, "F_wc_ceiling_koof:polygon.0.0") + g(r, "F_wc_ceiling_koof:polygon.1.0")) / 2,
                                470,
                            )
                        )
                    ],
                    base=[(1, "R_toilet:ceiling_height")],
                    sign=-1,
                    tip="Measure the vertical drop of the koof down from the WC ceiling (or ceiling height minus floor-to-underside).",
                )
            ],
            "F_wc_ceiling_koof:z0",
        ),
        RectFixture(
            "B",
            "Crawl-space hatch (kruipluik): must stay reachable after the new floor; access for floor insulation.",
            [
                Reading(
                    "M17",
                    "Z2",
                    "Crawl hatch: party-wall face to the nearest hatch edge",
                    lambda r: [pt((4700, 2100))],
                    tip="1985 spec puts the hatch in the hall. If it is elsewhere, measure from the two nearest walls and say which in the note.",
                ),
                Reading(
                    "M18",
                    "Z2",
                    "Crawl hatch: front wall inner face to the nearest hatch edge",
                    lambda r: [pt((4700, 2100))],
                ),
                Reading("M19", "Z2", "Crawl hatch size along the front wall (x)", lambda r: [pt((4700, 2100))]),
                Reading("M20", "Z2", "Crawl hatch size front-to-back (y)", lambda r: [pt((4700, 2100))]),
            ],
            fixture_id="F_hatch",
            kind="crawl-space hatch (kruipluik)",
        ),
        _coord(
            "B",
            "Ceiling height of the hall/WC (screed + underfloor heating build-up).",
            [Reading("M21", "Z2", "Hall ceiling height", lambda r: [pt((4600, 1900))], tip=TIP_CEIL)],
            "R_hall:ceiling_height",
            [
                Fields(
                    [
                        "R_toilet:ceiling_height",
                        "R_meterkast:ceiling_height",
                        "W_toilet:height",
                        "W_mk:height",
                        "F_wc_ceiling_koof:z1",
                    ],
                    absolute=True,
                ),
                Fields(["F_wc_ceiling_koof:z0"]),
            ],
        ),
        _coord(
            "B",
            "Stair: riser count → riser height check (2700 / n).",
            [
                Reading(
                    "M22", "Z2", "Stair: number of risers (count, not mm)", lambda r: [pt((4740, 3000))], unit="count"
                )
            ],
            "F_stair:risers",
        ),
        _coord(
            "B",
            "Stair going (tread depth) → stair footprint.",
            [Reading("M23", "Z2", "Stair going: nosing to nosing of two steps", lambda r: [pt((4740, 3300))])],
            "F_stair:going",
        ),
    ]


def zone_3() -> list[Spec]:
    """Z3: living room, 1985 rear wall, front window, stair enclosure, soil stack."""
    rear_scope = ["W_left", "W_party", "R_kitchen_dining", "X_right", "X_kast", "R_kast"]
    specs: list[Spec] = [
        _coord(
            "A",
            "Inner width of the house (1985: 5200). Everything right of the living room hangs on it.",
            [
                Reading(
                    "M24",
                    "Z3",
                    "Living width at ~5.5 m from the front: left (end) wall face to party-wall face",
                    lambda r: [dim((0, g(r, SY) + 400), (g(r, PX), g(r, SY) + 400))],
                    tip="Two people: one holds the hook on the left wall, the other swings the tape slightly up/down at the party wall and reads the minimum (= square).",
                ),
                Reading(
                    "M25",
                    "Z3",
                    "Living width at ~0.3 m before the rear facade: left wall face to party-wall face",
                    lambda r: [dim((0, g(r, RY) - 300), (g(r, PX), g(r, RY) - 300))],
                ),
            ],
            PX,
            [
                Near(0, [(1, PX)], ["W_party", "W_rear_orig", "W_stair", "R_living", "R_hall", "R_stair", "F_stair"]),
                Near(0, [(1, PX), (1, PT)], ["W_front"]),
            ],
        ),
        _coord(
            "A",
            "Inner depth of the house (1985: 8400); position of the 1985 rear wall.",
            [
                Reading(
                    "M26",
                    "Z3",
                    "Living depth along the left wall (~10 cm from it): front wall face to 1985 rear wall face",
                    lambda r: [dim((110, 0), (110, g(r, RY)))],
                    tip="Use the 8 m/10 m tape; keep it on the floor along the skirting and read at the far face.",
                ),
                Reading(
                    "M27",
                    "Z3",
                    "Living depth at the pier (x≈2.8 m): living face of the shaft/WC block to 1985 rear wall face (pier)",
                    lambda r: [dim((2800, g(r, "W_shaft:path.0.1") + g(r, "W_shaft:thickness")), (2800, g(r, RY)))],
                    base=[(1, "W_shaft:path.0.1"), (1, "W_shaft:thickness")],
                ),
            ],
            RY,
            [
                Near(1, [(1, RY)], ["W_rear_orig", "R_living"]),
                Near(1, [(1, RY), (1, RT)], rear_scope, tol=25),
            ],
        ),
        _check(
            "A",
            "Diagonal: checks that the living room is square (√(5200²+8400²)).",
            Reading(
                "M28",
                "Z3",
                "Living diagonal: front-left corner (front wall × left wall) to rear-right corner (rear facade × party wall)",
                lambda r: [diag((0, 0), (g(r, PX), g(r, RY)))],
                tip="Two people; tape on the floor. A difference of >15 mm vs the model means a corner is not square.",
            ),
            lambda r: math.hypot(g(r, PX), g(r, RY)),
            "R_living",
        ),
        _coord(
            "B",
            "1985 rear wall thickness (1985: 250; Funda ~300) → dining-zone depth chain.",
            [
                Reading(
                    "M29",
                    "Z3",
                    "1985 rear wall thickness at the reveal of the left opening",
                    lambda r: [pt((_x_open(r, "O_rear_1", 1) - 80, g(r, RY) + g(r, RT) / 2))],
                    tip=TIP_REVEAL,
                )
            ],
            RT,
            [Near(1, [(1, RY), (1, RT)], rear_scope, tol=25)],
        ),
    ]
    for rid, oid, i, label in (
        ("M30", "O_rear_1", 0, "left opening, left jamb"),
        ("M31", "O_rear_1", 1, "left opening, right jamb"),
        ("M32", "O_rear_2", 0, "right opening, left jamb"),
        ("M33", "O_rear_2", 1, "right opening, right jamb"),
    ):
        specs.append(
            _coord(
                "B",
                "Openings in the 1985 rear wall and the pier between them (structural — engineer).",
                [
                    Reading(
                        rid,
                        "Z3",
                        f"Cumulative from the left wall along the 1985 rear wall: to the {label}",
                        _cum_marker(oid, i, int(rid[1:]) - 30),
                        tip="Hook the tape on the left wall once and read all four jambs without moving it (cumulative).",
                    )
                ],
                f"{oid}:x_range.{i}",
            )
        )
    for rid, oid in (("M34", "O_rear_1"), ("M35", "O_rear_2")):
        specs.append(
            _coord(
                "B",
                "Lintel height of the 1985 rear-wall openings.",
                [
                    Reading(
                        rid,
                        "Z3",
                        f"Height of the {'left' if oid == 'O_rear_1' else 'right'} rear opening (floor to underside of lintel)",
                        _lintel_marker(oid),
                        tip=TIP_HEAD,
                    )
                ],
                f"{oid}:height",
            )
        )
    for rid, i, label in (("M36", 0, "left reveal"), ("M37", 1, "right reveal")):
        specs.append(
            _coord(
                "B",
                "Front window position.",
                [
                    Reading(
                        rid,
                        "Z3",
                        f"Cumulative from the left wall along the front wall: to the front window's {label}",
                        _window_marker(i),
                    )
                ],
                f"O_front_window:x_range.{i}",
            )
        )
    specs.extend(
        [
            _coord(
                "B",
                "Window sill height (furniture, radiator/convector under the window).",
                [
                    Reading(
                        "M38",
                        "Z3",
                        "Front window: floor to top of the inner sill (bottom of the opening)",
                        lambda r: [pt((sum(g(r, "O_front_window:x_range")) / 2, 500))],
                    )
                ],
                "O_front_window:sill",
            ),
            _coord(
                "B",
                "Window head height.",
                [
                    Reading(
                        "M39",
                        "Z3",
                        "Front window: floor to the top of the opening",
                        lambda r: [pt((sum(g(r, "O_front_window:x_range")) / 2 + 300, 500))],
                        base=[(-1, "O_front_window:sill")],
                        tip=TIP_HEAD,
                    )
                ],
                "O_front_window:height",
            ),
            _coord(
                "A",
                "Position of the stair enclosure (living-room side).",
                [
                    Reading(
                        "M40",
                        "Z3",
                        "Left wall face to the living-room face of the stair enclosure (at ~4 m from the front)",
                        lambda r: [dim((0, 4000), (g(r, SX), 4000))],
                    )
                ],
                SX,
                [
                    Near(0, [(1, SX)], ["W_stair", "W_entree", "R_living"]),
                    Near(0, [(1, SX), 80], ["R_stair", "F_stair"]),
                ],
            ),
            _check(
                "A",
                "Closes the loop with the hall width (M07): living + partition + hall = house width.",
                Reading(
                    "M41",
                    "Z3",
                    "Left wall face to the living-room face of the living/hall partition (at ~2 m from the front)",
                    lambda r: [dim((0, 2000), (g(r, EX), 2000))],
                ),
                lambda r: g(r, EX),
                "W_entree",
            ),
            _coord(
                "A",
                "Rear end of the stair enclosure (Funda '3.24' segment / handwritten 324 on the 1985 drawing).",
                [
                    Reading(
                        "M42",
                        "Z3",
                        "1985 rear wall face to the rear face of the stair enclosure, along the party wall",
                        lambda r: [dim((g(r, PX) - 150, g(r, SY)), (g(r, PX) - 150, g(r, RY)))],
                        base=[(1, RY)],
                        sign=-1,
                    )
                ],
                SY,
                [Near(1, [(1, SY)], ["W_stair", "R_living"]), Near(1, [(1, SY), -80], ["R_stair", "F_stair"])],
            ),
            _coord(
                "B",
                "Under-stair cupboard door position.",
                [
                    Reading(
                        "M43",
                        "Z3",
                        "Stair enclosure rear face to the nearest jamb of the under-stair cupboard door",
                        lambda r: [dim((g(r, SX) - 200, g(r, SY)), (g(r, SX) - 200, _y_open(r, "O_stair_kast", 1)))],
                        base=[(1, SY)],
                        sign=-1,
                    )
                ],
                "O_stair_kast:y_range.1",
            ),
            _coord(
                "B",
                "Cupboard door width.",
                [
                    Reading(
                        "M44",
                        "Z3",
                        "Under-stair cupboard door opening width",
                        lambda r: [
                            dim(
                                (g(r, SX) - 350, _y_open(r, "O_stair_kast", 0)),
                                (g(r, SX) - 350, _y_open(r, "O_stair_kast", 1)),
                            )
                        ],
                        base=[(1, "O_stair_kast:y_range.1")],
                        sign=-1,
                    )
                ],
                "O_stair_kast:y_range.0",
            ),
            _coord(
                "B",
                "Cupboard door height.",
                [
                    Reading(
                        "M45",
                        "Z3",
                        "Under-stair cupboard door height",
                        lambda r: [pt((g(r, SX) - 120, sum(g(r, "O_stair_kast:y_range")) / 2))],
                        tip=TIP_HEAD,
                    )
                ],
                "O_stair_kast:height",
            ),
            _coord(
                "B",
                "Stair enclosure wall thickness.",
                [
                    Reading(
                        "M46",
                        "Z3",
                        "Stair enclosure wall thickness at the cupboard door reveal",
                        lambda r: [pt((g(r, SX) + 35, _y_open(r, "O_stair_kast", 0) - 100))],
                        tip=TIP_REVEAL,
                    )
                ],
                "W_stair:thickness",
            ),
            _coord(
                "A",
                "Ceiling height of the house (Funda 2.45 m) → floor build-up for underfloor heating.",
                [
                    Reading(
                        "M47",
                        "Z3",
                        "Living-room ceiling height (middle of the room)",
                        lambda r: [pt((1500, 5000))],
                        tip=TIP_CEIL,
                    )
                ],
                "R_living:ceiling_height",
                [
                    Fields(
                        [
                            "R_stair:ceiling_height",
                            "W_entree:height",
                            "W_stair:height",
                            "W_wc_living:height",
                            "W_shaft:height",
                        ]
                    )
                ],
            ),
            PointFixture(
                "B",
                "Soil/vent stack in the shaft: fixes the WC/bathroom drain options.",
                [
                    Reading(
                        "M48",
                        "Z3",
                        "Soil stack: left wall face to the centre of the pipe (open the shaft panel)",
                        lambda r: [pt((2800, 1050))],
                        tip="Measure to the pipe's near side and add half the diameter.",
                    ),
                    Reading(
                        "M49",
                        "Z3",
                        "Soil stack: depth of the pipe centre behind the shaft's living-room face",
                        lambda r: [pt((2800, 1050))],
                    ),
                    Reading("M50", "Z3", "Soil stack outside diameter", lambda r: [pt((2800, 1050))]),
                ],
                fixture_id="F_stack",
                kind="soil/vent stack (standleiding)",
            ),
        ]
    )
    return specs


def zone_4() -> list[Spec]:
    """Z4: dining zone, rear cupboard, and outside garden readings."""
    specs: list[Spec] = [
        _coord(
            "A",
            "Floor-level step house ↔ extension (screed thickness for underfloor heating, thresholds).",
            [
                Reading(
                    "M51",
                    "Z4",
                    "Floor step at the left rear opening: dining floor minus living floor (+ = dining higher)",
                    lambda r: [pt((sum(g(r, "O_rear_1:x_range")) / 2, g(r, RY) + g(r, RT) / 2))],
                    tip="Lay a straight edge/level on the living floor across the threshold; measure the gap to the dining floor. Can be negative.",
                )
            ],
            "levels:extension_floor_offset",
        ),
        _coord(
            "A",
            "End-wall thickness (estimate 371): needed for every extension dimension measured from the end wall.",
            [
                Reading(
                    "M52",
                    "Z4",
                    "Dining side: from the kitchen-side face of the old end wall (its rear corner) along the 1985 rear wall to the left jamb of the left opening",
                    lambda r: [
                        dim(
                            (-g(r, LT), g(r, RY) + g(r, RT) + 120),
                            (_x_open(r, "O_rear_1", 0), g(r, RY) + g(r, RT) + 120),
                        )
                    ],
                    base=[(-1, "O_rear_1:x_range.0")],
                    tip="Thickness = this reading − M30.",
                )
            ],
            LT,
            [
                Near(
                    0,
                    [(-1, LT)],
                    ["W_front", "X_berging_front", "X_berging_kitchen", "R_storage", "R_kitchen_dining"],
                    factor=-1,
                )
            ],
        ),
        _coord(
            "A",
            "Dining width, position of the dining/cupboard wall.",
            [
                Reading(
                    "M53",
                    "Z4",
                    "Dining width along the 1985 rear wall: end-wall corner (kitchen side) to the right wall (cupboard wall)",
                    lambda r: [dim((-g(r, LT), g(r, RY) + g(r, RT) + 300), (g(r, XR), g(r, RY) + g(r, RT) + 300))],
                    base=[(-1, LT)],
                )
            ],
            XR,
            [
                Near(0, [(1, XR)], ["X_right", "X_dining_kast", "R_kitchen_dining"]),
                Near(0, [(1, XR), (1, XRT)], ["X_kast", "R_kast"]),
            ],
        ),
        _coord(
            "A",
            "Dining depth (Funda ~2170) at the left (glazed) part.",
            [
                Reading(
                    "M54",
                    "Z4",
                    "Dining depth at x≈0.8 m: 1985 rear wall (dining face) to the rear wall face",
                    lambda r: [dim((800, g(r, RY) + g(r, RT)), (800, g(r, DY)))],
                    base=[(1, RY), (1, RT)],
                )
            ],
            DY,
            [
                Near(1, [(1, DY)], ["X_rear_dining"]),
                Near(1, [(1, DY)], ["X_rear_kitchen", "R_kitchen_dining"], other=(-5000, 4200)),
            ],
        ),
        _coord(
            "A",
            "Dining depth at the right end (wall to the cupboard leg).",
            [
                Reading(
                    "M55",
                    "Z4",
                    "Dining depth at x≈4.8 m: 1985 rear wall (dining face) to the rear wall (in front of the cupboard leg)",
                    lambda r: [dim((4800, g(r, RY) + g(r, RT)), (4800, g(r, KY)))],
                    base=[(1, RY), (1, RT)],
                )
            ],
            KY,
            [
                Near(1, [(1, KY)], ["X_dining_kast"]),
                Near(1, [(1, KY)], ["R_kitchen_dining"], other=(4200, 99999)),
                Near(1, [(1, KY), (1, KT)], ["X_right", "X_kast", "R_kast"]),
            ],
        ),
        _coord(
            "A",
            "Where the faceted kitchen facade starts (Funda 4.49 m) = point P5 for the kitchen triangulation.",
            [
                Reading(
                    "M56",
                    "Z4",
                    "Along the dining rear wall: right wall face to the inner corner where the kitchen facets start (P5)",
                    lambda r: [dim((g(r, XR), g(r, DY) - 150), (g(r, DX0), g(r, DY) - 150))],
                    base=[(1, XR)],
                    sign=-1,
                )
            ],
            DX0,
            [Near(0, [(1, DX0)], ["X_rear_kitchen", "R_kitchen_dining"])],
        ),
    ]
    for rid, target, extra, label in (
        ("M57", "O_dining_window_r:x_range.1", [], "right edge of the right window"),
        (
            "M58",
            "O_dining_window_r:x_range.0",
            ["O_dining_doors:x_range.1"],
            "left edge of the right window (= right edge of the doors)",
        ),
        (
            "M59",
            "O_dining_doors:x_range.0",
            ["O_dining_window_l:x_range.1"],
            "left edge of the doors (= right edge of the left window)",
        ),
        ("M60", "O_dining_window_l:x_range.0", [], "left edge of the left window"),
    ):
        k = int(rid[1:]) - 57
        specs.append(
            _coord(
                "B",
                "Dining rear glazing/doors layout.",
                [
                    Reading(
                        rid,
                        "Z4",
                        f"Cumulative from the right wall along the dining rear wall: to the {label}",
                        _dining_marker(target, k),
                        base=[(1, XR)],
                        sign=-1,
                        tip="Hook on the right wall once, read the four frame edges (masonry opening) without moving the tape.",
                    )
                ],
                target,
                [Fields(extra)] if extra else [],
            )
        )
    specs.extend(
        [
            _coord(
                "B",
                "Door height (dining).",
                [
                    Reading(
                        "M61",
                        "Z4",
                        "Dining door-pair opening height",
                        lambda r: [pt((sum(g(r, "O_dining_doors:x_range")) / 2, g(r, DY) - 120))],
                        tip=TIP_HEAD,
                    )
                ],
                "O_dining_doors:height",
            ),
            _coord(
                "B",
                "Dining window sill.",
                [
                    Reading(
                        "M62",
                        "Z4",
                        "Dining windows: floor to the bottom of the glazing/frame (sill)",
                        lambda r: [pt((sum(g(r, "O_dining_window_l:x_range")) / 2, g(r, DY) - 120))],
                    )
                ],
                "O_dining_window_l:sill",
                [Fields(["O_dining_window_r:sill"])],
            ),
            _coord(
                "B",
                "Dining window head.",
                [
                    Reading(
                        "M63",
                        "Z4",
                        "Dining windows: floor to the top of the opening",
                        lambda r: [pt((sum(g(r, "O_dining_window_r:x_range")) / 2, g(r, DY) - 120))],
                        base=[(-1, "O_dining_window_l:sill")],
                        tip=TIP_HEAD,
                    )
                ],
                "O_dining_window_l:height",
                [Fields(["O_dining_window_r:height"])],
            ),
            _coord(
                "B",
                "Extension rear wall build-up.",
                [
                    Reading(
                        "M64",
                        "Z4",
                        "Dining rear wall thickness at the door-pair reveal",
                        lambda r: [pt((_x_open(r, "O_dining_doors", 0) + 80, g(r, DY) + g(r, DT) / 2))],
                        tip=TIP_REVEAL,
                    )
                ],
                DT,
            ),
            _coord(
                "A",
                "HIGH PRIO (shed opening): cupboard door position along X_right (needed if widening the doorway instead of demolishing the corner).",
                [
                    Reading(
                        "M65",
                        "Z4",
                        "1985 rear wall (dining face) along the right wall to the nearest jamb of the cupboard door",
                        lambda r: [
                            dim((g(r, XR) - 150, g(r, RY) + g(r, RT)), (g(r, XR) - 150, _y_open(r, "O_kast_door", 0)))
                        ],
                        base=[(1, RY), (1, RT)],
                    )
                ],
                "O_kast_door:y_range.0",
            ),
            _coord(
                "A",
                "HIGH PRIO (shed opening): cupboard door width.",
                [
                    Reading(
                        "M66",
                        "Z4",
                        "Cupboard door opening width",
                        lambda r: [
                            dim(
                                (g(r, XR) - 300, _y_open(r, "O_kast_door", 0)),
                                (g(r, XR) - 300, _y_open(r, "O_kast_door", 1)),
                            )
                        ],
                        base=[(1, "O_kast_door:y_range.0")],
                    )
                ],
                "O_kast_door:y_range.1",
            ),
            _coord(
                "A",
                "HIGH PRIO (shed opening): cupboard door height and lintel clearance.",
                [
                    Reading(
                        "M67",
                        "Z4",
                        "Cupboard door opening height",
                        lambda r: [pt((g(r, XR) - 100, _y_open(r, "O_kast_door", 0) + 250))],
                        tip=TIP_HEAD
                        + " Note whether a lintel/beam is visible above the frame and which way the door swings.",
                    )
                ],
                "O_kast_door:height",
            ),
            _coord(
                "A",
                "HIGH PRIO (structural/thermal): confirms whether X_right is a 1995 load-bearing cavity wall (~300–360 mm) or thin masonry.",
                [
                    Reading(
                        "M68",
                        "Z4",
                        "Dining/cupboard wall thickness (X_right) at the cupboard door reveal",
                        lambda r: [pt((g(r, XR) + g(r, XRT) / 2, _y_open(r, "O_kast_door", 0) - 120))],
                        tip=TIP_REVEAL
                        + " Crucial: 1995 drawing shows ~360 mm cavity wall. Note wall material/hollow feel in N02.",
                    )
                ],
                XRT,
                [Near(0, [(1, XR), (1, XRT)], ["X_kast", "R_kast"])],
            ),
            _coord(
                "A",
                "HIGH PRIO (shed opening): main leg width along neighbour side — fixes usable space after ~100–150 mm interior insulation.",
                [
                    Reading(
                        "M69",
                        "Z4",
                        "Inside the cupboard, ~1 m in: cupboard face of the dining wall to the far (neighbour-side) wall",
                        lambda r: [dim((g(r, XR) + g(r, XRT), 9500), (g(r, CR), 9500))],
                        base=[(1, XR), (1, XRT)],
                    )
                ],
                CR,
                [Near(0, [(1, CR)], ["X_kast", "R_kast"])],
            ),
            _coord(
                "A",
                "HIGH PRIO (shed opening): full cupboard depth to neighbour 106's shed wall; with M55 + M71 derives X_dining_kast thickness.",
                [
                    Reading(
                        "M70",
                        "Z4",
                        "Inside the cupboard, along the far wall: front wall (house rear facade line) to the rear wall",
                        lambda r: [dim((g(r, CR) - 150, g(r, CF)), (g(r, CR) - 150, g(r, CY)))],
                        base=[(1, CF)],
                    )
                ],
                CY,
                [Near(1, [(1, CY)], ["X_kast", "R_kast"])],
            ),
            _coord(
                "A",
                "HIGH PRIO (blocker for Options II/III): 1995 drawing suggests ~430 mm vs 687 mm modelled — decides if a 950 mm sofa fits after insulation. With M55 + M70 derives X_dining_kast thickness.",
                [
                    Reading(
                        "M71",
                        "Z4",
                        "Cupboard leg behind the dining room: depth from its front wall (X_dining_kast) to the rear wall (X_kast)",
                        lambda r: [dim((4700, g(r, KY) + g(r, KT)), (4700, g(r, CY)))],
                        base=[(1, CY), (-1, KY)],
                        sign=-1,
                        tip="X_dining_kast thickness = M70 + front − M71 − dining depth (M55); 1995 drawing shows cavity wall (~300–360 mm) and ~430 mm leg depth.",
                    )
                ],
                KT,
                [Near(1, [(1, KY), (1, KT)], ["X_right", "X_kast", "R_kast"])],
            ),
            _coord(
                "A",
                "HIGH PRIO (shed opening): full rear-leg length along X_kast (sofa width + insulation clearance) and left outer wall position.",
                [
                    Reading(
                        "M72",
                        "Z4",
                        "Cupboard leg: far (neighbour-side) wall along the rear wall to the leg's left end wall",
                        lambda r: [dim((g(r, CR), g(r, CY) - 150), (g(r, CL), g(r, CY) - 150))],
                        base=[(1, CR)],
                        sign=-1,
                    )
                ],
                CL,
                [Near(0, [(1, CL)], ["X_kast", "R_kast", "X_dining_kast", "X_rear_dining"])],
            ),
            _coord(
                "A",
                "HIGH PRIO (headroom trap): cupboard ceiling height (Funda 2.12 m) — a steel corner beam or UFH build-up drops headroom further.",
                [
                    Reading(
                        "M73",
                        "Z4",
                        "Cupboard ceiling height (check both the main leg and rear leg)",
                        lambda r: [pt((5850, 10000))],
                        tip=TIP_CEIL
                        + " Check both legs; note ceiling material (plasterboard / plywood / exposed joists) and joist span direction in N03.",
                    )
                ],
                "R_kast:ceiling_height",
            ),
            _coord(
                "A",
                "Extension ceiling height (Funda 2.35) → roof/floor build-up. Mean of dining and kitchen.",
                [
                    Reading(
                        "M74",
                        "Z4",
                        "Dining ceiling height (middle of the dining zone)",
                        lambda r: [pt((2500, 9700))],
                        tip=TIP_CEIL,
                    ),
                    Reading(
                        "M76",
                        "Z5",
                        "Kitchen ceiling height (middle of the kitchen)",
                        lambda r: [pt((-1500, 11500))],
                        tip=TIP_CEIL,
                    ),
                ],
                "R_kitchen_dining:ceiling_height",
                [Fields(["R_storage:ceiling_height"])],
            ),
            _coord(
                "A",
                "HIGH PRIO (thermal/window): fixes X_kast outer wall thickness (expected ~100–150 mm single-leaf brick) and garden projection for O_nook_window.",
                [
                    Reading(
                        "M75",
                        "Z4",
                        "GARDEN (outside): dining rear facade outer face to the cupboard's rear outer face, along the cupboard leg",
                        lambda r: [
                            dim(
                                (g(r, CL) - 300, g(r, DY) + g(r, DT)),
                                (g(r, CL) - 300, g(r, CY) + g(r, "X_kast:thickness")),
                            )
                        ],
                        base=[(1, DY), (1, DT), (-1, CY)],
                        tip="Also inspect X_kast brick bond outside (single-leaf Moduna brick, cracks, damp, junction with neighbour 106's shed) in N02/N05.",
                    )
                ],
                "X_kast:thickness",
            ),
            _coord(
                "A",
                "HIGH PRIO (floor/UFH): 1985 shed has an uninsulated prefab slab on a separate foundation; checks for a level step and UFH feasibility.",
                [
                    Reading(
                        "M111",
                        "Z4",
                        "Floor step at the cupboard door: cupboard floor minus dining floor (+ = cupboard higher, − = lower)",
                        lambda r: [pt((g(r, XR) + g(r, XRT) / 2, _y_open(r, "O_kast_door", 1) - 160))],
                        tip="Lay a spirit level across the cupboard threshold from the dining floor (+ if cupboard is higher, − if lower). Note floor finish and any threshold/crack in N04.",
                    )
                ],
                "levels:cupboard_floor_offset",
            ),
            _check(
                "A",
                "HIGH PRIO (L-corner check): verifies squareness (M69 + M112 = M72) and catches a thicker X_right cavity wall (~360 vs 225 mm).",
                Reading(
                    "M112",
                    "Z4",
                    "Inside the cupboard along the dining rear wall (X_dining_kast): inner L-corner to the leg's left end wall",
                    lambda r: [
                        dim((g(r, XR) + g(r, XRT), g(r, KY) + g(r, KT) + 120), (g(r, CL), g(r, KY) + g(r, KT) + 120))
                    ],
                    tip="Hook in the inner L-corner inside the cupboard and measure left to the leg's end wall; M69 + M112 should equal M72.",
                ),
                lambda r: g(r, XR) + g(r, XRT) - g(r, CL),
                "R_kast",
            ),
            _coord(
                "A",
                "HIGH PRIO (roof step): height of the extension flat-roof edge outside (+2800 per 1995 drawing); with M114 gives the vertical roof step carried by X_right/X_dining_kast.",
                [
                    Reading(
                        "M113",
                        "Z4",
                        "GARDEN (outside): terrace paving up to top of the extension flat-roof fascia/edge at the dining/cupboard corner",
                        lambda r: [pt((g(r, CL) - 850, g(r, DY) + g(r, DT) + 180))],
                        tip="Measure M113 and M114 from the exact same terrace tile so M113 − M114 gives the exact roof step (expected ≈ 400 mm). Note terrace-to-indoor floor drop in N05.",
                    )
                ],
                "levels:extension_roof_edge_outside",
            ),
            _coord(
                "A",
                "HIGH PRIO (roof step/insulation): height of the 1985 shed roof edge outside (+2400 per 1995 drawing); checks roof step (M113 − M114) and warm-roof junction with neighbour 106.",
                [
                    Reading(
                        "M114",
                        "Z4",
                        "GARDEN (outside): same terrace paving spot up to top of the cupboard/shed roof fascia/edge",
                        lambda r: [pt((g(r, CL) - 850, g(r, CY) + g(r, "X_kast:thickness") + 150))],
                        tip="Measure from the exact same terrace tile as M113. Also note shed roof covering (gravel/bitumen), drainage, and how it meets neighbour 106's shed/canopy in N05.",
                    )
                ],
                "levels:shed_roof_edge_outside",
            ),
        ]
    )
    return specs


def zone_5() -> list[Spec]:
    """Z5: faceted kitchen rear glazing and doors."""
    facet_names = {
        4: "short return P5→P4",
        3: "glazing segment P4→P3",
        2: "door-pair segment P3→P2",
        1: "glazing segment P2→P1",
        0: "solid end P1→P0 (slanted-wall corner)",
    }
    readings: list[Reading] = []
    n = 78
    for idx in (4, 3, 2, 1, 0):
        readings.append(
            Reading(
                f"M{n}",
                "Z5",
                f"Kitchen facade, inner face: length of the {facet_names[idx]}",
                _facet_marker(idx),
                tip="Corner to corner along the inner face at ~1 m (on the frames' inner face for glazing).",
            )
        )
        readings.append(Reading(f"M{n + 1}", "Z5", f"Diagonal: anchor A to corner P{idx}", _facet_diag_marker(idx)))
        n += 2
    return [
        _check(
            "A",
            "Closes the dining chain: anchor A to P5 must match M53/M54/M56.",
            Reading(
                "M77",
                "Z5",
                "Diagonal: anchor A (rear corner of the old end wall, kitchen side) to P5 (dining rear-left corner)",
                lambda r: [diag(kitchen_anchor(r), _xy(r, "X_rear_kitchen:path.5"))],
                tip="A is the vertical corner where the old end wall ends; hook the tape there at ~1 m height for ALL kitchen diagonals.",
            ),
            lambda r: math.dist(kitchen_anchor(r), _xy(r, "X_rear_kitchen:path.5")),
            "X_rear_kitchen",
        ),
        KitchenFacets(
            "A", "Faceted kitchen rear facade: each corner from the previous corner + a diagonal from A.", readings
        ),
        _coord(
            "B",
            "Kitchen facade build-up.",
            [
                Reading(
                    "M88",
                    "Z5",
                    "Kitchen rear wall thickness at the door-pair reveal",
                    lambda r: [pt(_open_mid(r, "O_kitchen_doors"))],
                    tip=TIP_REVEAL,
                )
            ],
            "X_rear_kitchen:thickness",
        ),
        _coord(
            "B",
            "Kitchen door height.",
            [
                Reading(
                    "M89",
                    "Z5",
                    "Kitchen door-pair opening height",
                    lambda r: [pt(_open_mid(r, "O_kitchen_doors"))],
                    tip=TIP_HEAD,
                )
            ],
            "O_kitchen_doors:height",
        ),
        _coord(
            "B",
            "Kitchen glazing sill.",
            [
                Reading(
                    "M90",
                    "Z5",
                    "Kitchen glazing: floor to the bottom of the glazing/frame",
                    lambda r: [pt(_open_mid(r, "O_kitchen_glazing_1"))],
                )
            ],
            "O_kitchen_glazing_1:sill",
            [Fields(["O_kitchen_glazing_2:sill"])],
        ),
        _coord(
            "B",
            "Kitchen glazing head.",
            [
                Reading(
                    "M91",
                    "Z5",
                    "Kitchen glazing: floor to the top of the opening",
                    lambda r: [pt(_open_mid(r, "O_kitchen_glazing_2"))],
                    base=[(-1, "O_kitchen_glazing_1:sill")],
                    tip=TIP_HEAD,
                )
            ],
            "O_kitchen_glazing_1:height",
            [Fields(["O_kitchen_glazing_2:height"])],
        ),
    ]


def zone_6() -> list[Spec]:
    """Z6: storage (berging) & slanted wall checks."""
    return [
        _coord(
            "A",
            "Storage depth = position of the storage/kitchen partition.",
            [
                Reading(
                    "M93",
                    "Z6",
                    "Storage depth along the end wall: front wall inner face to the partition face",
                    lambda r: [dim((-g(r, LT) - 120, g(r, BF)), (-g(r, LT) - 120, g(r, BK)))],
                    base=[(1, BF)],
                )
            ],
            BK,
            [
                Near(1, [(1, BK)], ["X_berging_kitchen", "R_storage"]),
                Near(1, [(1, BK), (1, BKT)], ["R_kitchen_dining"]),
            ],
        ),
        _check(
            "A",
            "Storage diagonal: checks that the front wall is square to the end wall.",
            Reading(
                "M94",
                "Z6",
                "Storage diagonal: front-right corner (front wall × end wall) to rear-left corner (partition × slanted wall)",
                lambda r: [diag((-g(r, LT), g(r, BF)), (g(r, "X_berging_kitchen:path.0.0"), g(r, BK)))],
            ),
            lambda r: math.dist((-g(r, LT), g(r, BF)), (g(r, "X_berging_kitchen:path.0.0"), g(r, BK))),
            "X_slant",
        ),
        _check(
            "A",
            "Second storage diagonal: with M94 shows whether the partition is square too.",
            Reading(
                "M97",
                "Z6",
                "Storage diagonal: rear-right corner (partition × end wall) to front-left corner (front wall × slanted wall)",
                lambda r: [diag((-g(r, LT), g(r, BK)), (g(r, "X_berging_front:path.1.0"), g(r, BF)))],
            ),
            lambda r: math.dist((-g(r, LT), g(r, BK)), (g(r, "X_berging_front:path.1.0"), g(r, BF))),
            "X_slant",
        ),
        _coord(
            "B",
            "Storage/kitchen partition thickness.",
            [
                Reading(
                    "M98",
                    "Z6",
                    "Storage/kitchen partition thickness at the door reveal",
                    lambda r: [pt((sum(g(r, "O_berging_kitchen:x_range")) / 2, g(r, BK) + g(r, BKT) / 2))],
                    tip=TIP_REVEAL,
                )
            ],
            BKT,
            [Near(1, [(1, BK), (1, BKT)], ["R_kitchen_dining"])],
        ),
        _coord(
            "B",
            "Storage front wall thickness (also used by M01).",
            [
                Reading(
                    "M99",
                    "Z6",
                    "Storage front wall thickness at the front-door reveal",
                    lambda r: [pt((_x_open(r, "O_berging_front", 1) + 80, g(r, BF) - g(r, BFT) / 2))],
                    tip=TIP_REVEAL,
                )
            ],
            BFT,
        ),
        _coord(
            "B",
            "Storage front door position.",
            [
                Reading(
                    "M100",
                    "Z6",
                    "End-wall face along the front wall to the nearest jamb of the storage front door",
                    lambda r: [dim((-g(r, LT), g(r, BF) + 300), (_x_open(r, "O_berging_front", 1), g(r, BF) + 300))],
                    base=[(-1, LT)],
                    sign=-1,
                )
            ],
            "O_berging_front:x_range.1",
        ),
        _coord(
            "B",
            "Storage front door width.",
            [
                Reading(
                    "M101",
                    "Z6",
                    "Storage front door opening width",
                    lambda r: [
                        dim(
                            (_x_open(r, "O_berging_front", 0), g(r, BF) + 450),
                            (_x_open(r, "O_berging_front", 1), g(r, BF) + 450),
                        )
                    ],
                    base=[(1, "O_berging_front:x_range.1")],
                    sign=-1,
                )
            ],
            "O_berging_front:x_range.0",
        ),
        _coord(
            "B",
            "Storage front door height.",
            [
                Reading(
                    "M102",
                    "Z6",
                    "Storage front door opening height",
                    lambda r: [pt((sum(g(r, "O_berging_front:x_range")) / 2, g(r, BF) + 150))],
                    tip=TIP_HEAD,
                )
            ],
            "O_berging_front:height",
        ),
        _coord(
            "B",
            "Storage→kitchen door position.",
            [
                Reading(
                    "M103",
                    "Z6",
                    "End-wall face along the partition to the nearest jamb of the storage→kitchen door",
                    lambda r: [dim((-g(r, LT), g(r, BK) - 300), (_x_open(r, "O_berging_kitchen", 1), g(r, BK) - 300))],
                    base=[(-1, LT)],
                    sign=-1,
                )
            ],
            "O_berging_kitchen:x_range.1",
        ),
        _coord(
            "B",
            "Storage→kitchen door width.",
            [
                Reading(
                    "M104",
                    "Z6",
                    "Storage→kitchen door opening width",
                    lambda r: [
                        dim(
                            (_x_open(r, "O_berging_kitchen", 0), g(r, BK) - 450),
                            (_x_open(r, "O_berging_kitchen", 1), g(r, BK) - 450),
                        )
                    ],
                    base=[(1, "O_berging_kitchen:x_range.1")],
                    sign=-1,
                )
            ],
            "O_berging_kitchen:x_range.0",
        ),
        _coord(
            "B",
            "Storage→kitchen door height.",
            [
                Reading(
                    "M105",
                    "Z6",
                    "Storage→kitchen door opening height",
                    lambda r: [pt((sum(g(r, "O_berging_kitchen:x_range")) / 2, g(r, BK) - 150))],
                    tip=TIP_HEAD,
                )
            ],
            "O_berging_kitchen:height",
        ),
        _coord(
            "B",
            "Storage ceiling (may differ from the kitchen).",
            [Reading("M106", "Z6", "Storage ceiling height", lambda r: [pt((-1200, 5000))], tip=TIP_CEIL)],
            "R_storage:ceiling_height",
        ),
    ]


def build_specs() -> list[Spec]:
    return [*zone_1(), *zone_2(), *zone_3(), *zone_4(), *zone_5(), *zone_6()]


SPECS: list[Spec] = build_specs()
READINGS: dict[str, tuple[Reading, Spec]] = {r.id: (r, s) for s in SPECS for r in s.readings}


def _id_key(rid: str):
    digits = "".join(c for c in rid[1:] if c.isdigit())
    return (int(digits), rid)


def readings_in_order() -> list[tuple[Reading, Spec]]:
    """Walking order: by zone, then by id."""
    return sorted(READINGS.values(), key=lambda rs: (rs[0].zone, _id_key(rs[0].id)))


def expected_all(raw: dict) -> dict[str, float | None]:
    out: dict[str, float | None] = {}
    for s in SPECS:
        out.update(s.expected(raw))
    return out


def spec_refs(spec: Spec) -> list[str]:
    """Fields read by a spec's base expressions (for documentation)."""
    return sorted({ref for r in spec.readings for ref in expr_refs(r.base)})
