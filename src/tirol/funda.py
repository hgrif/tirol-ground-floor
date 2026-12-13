"""Extract room polygons from the Funda/Maltipo ground-floor plan by colour segmentation.

The Funda plan is *indicative* only. Its scale is calibrated from its own dimension
lines (8.49 m top chain, 5.19 m bottom chain, 8.40 m right chain all agree at
~94.35 px/m) and anchored to the original 1985 drawing: the living-room interior
(520 x 840 cm) starts at pixel (552, 1615) = plan origin.

Coordinate system (shared with plan.json): millimetres, origin = inside corner of
front facade and left wall of the original house, +x to the right (towards the
neighbour), +y towards the garden (rear).
"""

from __future__ import annotations

import json

import cv2
import numpy as np

from tirol.paths import ROOT

FUNDA_PNG = ROOT / "data/converted/funda_ground_floor.png"
PX_PER_M = 94.35
ORIGIN_PX = (552, 1615)

FLOOR_COLOURS = [(222, 207, 189), (242, 234, 223), (236, 226, 213), (229, 215, 199)]
WALL_COLOUR = (126, 114, 104)

SEEDS = {
    "keuken_eetkamer": (750, 660),
    "woonkamer_entree": (700, 1000),
    "berging": (424, 1100),
    "kast_achter": (1100, 740),
    "kast_trap": (1000, 1180),
    "toilet": (860, 1600),
}


def px_to_mm(x: float, y: float) -> tuple[int, int]:
    return (
        round((x - ORIGIN_PX[0]) / PX_PER_M * 1000),
        round((ORIGIN_PX[1] - y) / PX_PER_M * 1000),
    )


def _near(rgb: np.ndarray, colour: tuple[int, int, int], tol: int) -> np.ndarray:
    return np.abs(rgb - np.array(colour)).max(2) <= tol


def extract(epsilon_px: float = 3.0) -> dict:
    img = cv2.imread(str(FUNDA_PNG))
    if img is None:
        raise FileNotFoundError(f"could not read image: {FUNDA_PNG}")
    rgb = img[:, :, ::-1].astype(int)
    floor = np.zeros(rgb.shape[:2], bool)
    for c in FLOOR_COLOURS:
        floor |= _near(rgb, c, 10)
    floor = cv2.morphologyEx(floor.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    rooms = {}
    for name, seed in SEEDS.items():
        mask = np.zeros((floor.shape[0] + 2, floor.shape[1] + 2), np.uint8)
        f = floor.copy()
        cv2.floodFill(f, mask, seed, 2)
        cnts, _ = cv2.findContours((f == 2).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        c = max(cnts, key=cv2.contourArea)
        poly = cv2.approxPolyDP(c, epsilon_px, True)[:, 0]
        rooms[name] = {
            "area_m2": round(cv2.contourArea(c) / PX_PER_M**2, 2),
            "polygon_mm": [px_to_mm(x, y) for x, y in poly],
        }
    # outer footprint (walls + floors)
    wall = _near(rgb, WALL_COLOUR, 18)
    foot = cv2.morphologyEx(
        ((wall | floor.astype(bool)) * 255).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8)
    )
    cnts, _ = cv2.findContours(foot, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    c = max(cnts, key=cv2.contourArea)
    poly = cv2.approxPolyDP(c, 6, True)[:, 0]
    return {
        "source": "data/funda_ground_floor.webp (Maltipo, indicative)",
        "px_per_m": PX_PER_M,
        "origin_px": ORIGIN_PX,
        "rooms": rooms,
        "footprint_mm": [px_to_mm(x, y) for x, y in poly],
        "footprint_area_m2": round(cv2.contourArea(c) / PX_PER_M**2, 2),
    }


def main() -> None:
    out = ROOT / "data/extracted/funda_extract.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    data = extract()
    out.write_text(json.dumps(data, indent=1))
    for k, v in data["rooms"].items():
        print(k, v["area_m2"], v["polygon_mm"])
    print("footprint", data["footprint_area_m2"], data["footprint_mm"])


if __name__ == "__main__":
    main()
