"""Scale the 1995 extension drawing (blad 02, 'gewijzigde toestand', 1:100) into plan.json coordinates.

Source photo: ``data/converted/uitbouw_documenten/top_view.jpg`` (1268 x 2252, auto-oriented). It shows the
ground floor of houses 104 and 106 at 1:100 with the front facade at the bottom, i.e. the same orientation as
plan.json (+x right towards 106, +y up the image towards the garden).

The photo is a hand-held shot of a folded sheet, so it has a slight perspective. Wall *faces* were read by eye
from zoomed, gridded crops (scratch tool: crop x4-x6 with a 10 px grid); the reading precision is about +-2 px
(~ +-25 mm). A homography is fitted on the four inner corners of the original 1985 house (inner width 5200,
inner depth 8400, both from the 1985 drawing p.16) and checked on independent points (residuals reported).

Run: ``uv run python -m tirol.extension_drawing`` -> prints the points and writes
``data/extracted/extension_drawing_extract.json``.
"""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
PHOTO = ROOT / "data/converted/uitbouw_documenten/top_view.jpg"
OUT = ROOT / "data/extracted/extension_drawing_extract.json"

# --- control points: inner corners of the 1985 house (pixel -> mm) -------------------------------------
CONTROL = {
    "house_front_left_inner": ((538, 1950), (0, 0)),
    "house_front_right_inner": ((978, 1950), (5200, 0)),
    "house_rear_left_inner": ((540, 1238), (0, 8400)),
    "house_rear_right_inner": ((969, 1238), (5200, 8400)),
}

# --- independent check points with a known model value (pixel -> mm; None = coordinate not checked) ----
CHECKS = {
    "party_wall_far_face_front": ((998, 1950), (5400, None)),  # 200 mm party wall (1985)
    "party_wall_far_face_rear": ((989, 1238), (5400, None)),
    "front_facade_outer_face": ((760, 1973), (None, -250)),  # 250 mm facade (1985)
    "rear_facade_outer_face": ((760, 1213), (None, 8650)),
    "pier_left_face": ((752, 1226), (2600, None)),  # pier in the 1985 rear wall (Funda)
    "pier_right_face": ((800, 1226), (3230, None)),
}

# --- extension points read from the photo (pixel) -------------------------------------------------------
POINTS_PX = {
    # end (kop) wall of the 1985 house, outer face (the drawing shows a cavity wall)
    "end_wall_outer_front": (503, 1950),
    "end_wall_outer_rear": (505, 1238),
    # slanted side wall of the extension, room-side (inner) face, from the rear corner to the storage front
    "slant_inner_rear_corner": (200, 742),
    "slant_inner_y970": (244, 970),
    "slant_inner_y1470": (324, 1470),
    "slant_inner_storage_front": (367, 1722),
    # slanted wall outer face
    "slant_outer_rear_corner": (183, 725),
    "slant_outer_y970": (217, 970),
    "slant_outer_y1470": (298, 1470),
    # faceted rear wall of the kitchen, inner face, from the slanted wall to the dining glazing
    "rear_solid_end": (285, 722),  # end of the solid wall piece at the rear-left corner; window starts
    "rear_window_door_mullion": (380, 757),  # fixed window -> double doors
    "rear_doors_end": (512, 830),  # end of the double doors; steep glazed facet starts
    "rear_steep_end": (556, 980),  # end of the steep glazed facet at the corner pier
    "corner_pier_inner": (556, 1029),  # room-side corner of the pier between kitchen facet and dining glazing
    # rear wall of the dining zone (behind the 1985 rear wall), inner face
    "dining_glazing_left": (585, 1029),
    "dining_doors_left": (650, 1029),
    "dining_doors_right": (792, 1029),
    "dining_glazing_right": (865, 1027),
    "dining_rear_wall_right_end": (960, 1024),  # meets the west wall of cupboard 06
    "dining_rear_wall_outer": (700, 1000),
    # cupboard 06 (lower, door from the dining room): west wall dining-side face x=960, cavity wall to x=990
    "kast_west_wall_dining_face_rear": (960, 1024),
    "kast_west_wall_dining_face_front": (960, 1213),
    "kast_inner_west_rear": (990, 965),
    "kast_inner_east_rear": (1053, 965),
    "kast_inner_east_front": (1053, 1213),
    "kast_inner_west_front": (990, 1213),
    "kast_leg_west_rear": (880, 965),  # leg behind the solid dining wall
    "kast_leg_west_front": (880, 1000),
    "kast_door_a": (960, 1050),
    "kast_door_b": (960, 1118),
    # shed 06 (upper, door to the garden)
    "shed_inner_rl": (877, 718),
    "shed_inner_rr": (1050, 718),
    "shed_inner_fr": (1050, 953),
    "shed_inner_fl": (877, 953),
    "shed_outer_rl": (866, 703),
    "shed_outer_fr": (1062, 965),
    "shed_door_a": (970, 710),
    "shed_door_b": (1043, 710),
    # storage 07
    "storage_rear_wall_kitchen_face": (420, 1293),
    "storage_rear_wall_storage_face": (420, 1305),
    "storage_inner_door_a": (365, 1299),
    "storage_inner_door_b": (440, 1299),
    "storage_front_inner_face": (450, 1722),
    "storage_front_outer_face": (450, 1757),
    "storage_front_door_a": (413, 1740),
    "storage_front_door_b": (497, 1740),
    # lichtstraat (dashed rectangle over the 1985 rear wall zone)
    "lichtstraat_rl": (553, 1143),
    "lichtstraat_rr": (948, 1143),
    "lichtstraat_fr": (948, 1212),
    "lichtstraat_fl": (553, 1212),
    # rain-water downpipes (hemelwaterafvoer, 'hwa')
    "hwa_rear_left_corner": (205, 712),
    "hwa_slant_wall_mid": (240, 1157),
    "hwa_shed_east": (1072, 785),
    # old (1985) front-zone partition, rear face (check only)
    "partition_1985_rear_face": (575, 1655),
}


def homography() -> np.ndarray:
    src = np.array([p for p, _ in CONTROL.values()], np.float64)
    dst = np.array([m for _, m in CONTROL.values()], np.float64)
    h, _ = cv2.findHomography(src, dst, 0)
    return h


def to_mm(h: np.ndarray, pts: dict[str, tuple[float, float]]) -> dict[str, tuple[int, int]]:
    arr = np.array(list(pts.values()), np.float64).reshape(-1, 1, 2)
    out = cv2.perspectiveTransform(arr, h).reshape(-1, 2)
    return {k: (round(float(x)), round(float(y))) for k, (x, y) in zip(pts, out)}


def check_residuals(h: np.ndarray) -> dict[str, dict]:
    got = to_mm(h, {k: p for k, (p, _) in CHECKS.items()})
    res = {}
    for k, (_, exp) in CHECKS.items():
        gx, gy = got[k]
        res[k] = {
            "got": [gx, gy],
            "expected": list(exp),
            "dx": None if exp[0] is None else gx - exp[0],
            "dy": None if exp[1] is None else gy - exp[1],
        }
    return res


def extract() -> dict:
    h = homography()
    pts = to_mm(h, POINTS_PX)
    res = check_residuals(h)
    errs = [abs(v[d]) for v in res.values() for d in ("dx", "dy") if v[d] is not None]
    # local scale at the house centre (mm per px), for the reading-precision estimate
    c = to_mm(h, {"a": (758, 1594), "b": (759, 1594), "c": (758, 1595)})
    mm_per_px = abs(c["b"][0] - c["a"][0]) or 12
    return {
        "source": "data/converted/uitbouw_documenten/top_view.jpg (blad 02, 1995, 1:100)",
        "method": "homography on the 4 inner corners of the 1985 house (5200 x 8400)",
        "mm_per_px_approx": mm_per_px,
        "check_residuals_mm": res,
        "check_rms_mm": round(float(np.sqrt(np.mean(np.square(errs)))), 1),
        "check_max_mm": max(errs),
        "points_mm": pts,
        "points_px": POINTS_PX,
    }


def main() -> None:
    data = extract()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=1))
    print(f"check residuals (mm): rms {data['check_rms_mm']}, max {data['check_max_mm']}")
    for k, v in data["check_residuals_mm"].items():
        print(f"  {k:30s} got {v['got']} expected {v['expected']}")
    print("points (mm):")
    for k, v in data["points_mm"].items():
        print(f"  {k:34s} {v}")


if __name__ == "__main__":
    main()
