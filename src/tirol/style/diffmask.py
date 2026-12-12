"""Free, local "where did the AI add something?" map for a mood render vs its Blender base.

Edges of the mood (Canny on a bilateral-filtered greyscale) that lie far from any edge of the base render are "new"
edges; dense clusters of them are boxed. Areas the base shows as exterior (green foliage, blue sky) are ignored, since
the garden is meant to change. It is a triage aid, not a gate: material texture and lighting also create new edges, and
low-contrast additions (an accent-painted wall) or thin ones (wardrobe door seams) can be missed.

Calibrated 2026-12-10 on the 15 published tirol_main moods (docs/research/mood_hallucinations.md): the boxed area
ranks the three worst moods (optie_4 dining_to_living, optie_2 living_to_kitchen, optie_5 living_to_kitchen) at the
top and the cleanest (optie_4 living_to_kitchen / backroom_to_street, optie_3 living_to_kitchen) at the bottom.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

WIDTH = 960  # compare at the Blender base resolution
NEAR_PX = 15  # a mood edge within this many px of a base edge is "explained" (tolerates small drift)
WINDOW_PX = 31  # density window for clustering new edges
DENSITY = 0.04  # share of new-edge pixels in the window that makes a region
MIN_AREA = 600  # px, smaller regions are dropped


@dataclass
class DiffResult:
    new_edge_share: float  # new-edge pixels / all pixels
    region_share: float  # boxed region area / image area
    boxes: list[tuple[int, int, int, int]] = field(default_factory=list)  # x, y, w, h at WIDTH scale, largest first
    height: int = 0  # image height at WIDTH scale

    @property
    def fractions(self) -> list[tuple[float, float, float, float]]:
        """The boxes as x0, y0, x1, y1 fractions of the image (`tirol mood --fix … --box diff:N`)."""
        h = self.height
        return [(x / WIDTH, y / h, (x + w) / WIDTH, (y + bh) / h) for x, y, w, bh in self.boxes]

    def summary(self) -> str:
        return (
            f"new edges {self.new_edge_share:.2%}, flagged area {self.region_share:.1%} in {len(self.boxes)} region(s)"
        )


def _edges(img):
    import cv2

    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = cv2.bilateralFilter(g, 9, 40, 9)
    g = cv2.GaussianBlur(g, (5, 5), 0)
    return cv2.Canny(g, 40, 110)


def exterior_mask(base) -> np.ndarray:
    """Pixels of the base render that show foliage or sky (saturated green / bright blue), slightly grown."""
    import cv2

    hsv = cv2.cvtColor(base, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    green = (h > 30) & (h < 90) & (s > 60)
    sky = (h > 95) & (h < 130) & (s > 50) & (v > 150)
    return cv2.dilate((green | sky).astype(np.uint8), np.ones((25, 25), np.uint8)) > 0


def _load_pair(base: Path, mood: Path):
    import cv2

    b, m = cv2.imread(str(base)), cv2.imread(str(mood))
    if b is None or m is None:
        raise FileNotFoundError(f"cannot read {base if b is None else mood}")
    h = round(b.shape[0] * WIDTH / b.shape[1])
    return (
        cv2.resize(b, (WIDTH, h), interpolation=cv2.INTER_AREA),
        cv2.resize(m, (WIDTH, h), interpolation=cv2.INTER_AREA),
    )


def diff_arrays(b, m) -> DiffResult:
    """Core of `diff_mood` on two BGR arrays of the same size."""
    import cv2

    near = cv2.dilate(_edges(b), np.ones((NEAR_PX, NEAR_PX), np.uint8)) > 0
    new = (_edges(m) > 0) & ~near & ~exterior_mask(b)
    dens = cv2.boxFilter(new.astype(np.float32), -1, (WINDOW_PX, WINDOW_PX))
    mask = cv2.morphologyEx((dens > DENSITY).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    n, _lab, stats, _ = cv2.connectedComponentsWithStats(mask)
    boxes = [tuple(int(v) for v in stats[i][:4]) for i in range(1, n) if stats[i][4] >= MIN_AREA]
    boxes.sort(key=lambda bx: -bx[2] * bx[3])
    kept = np.zeros_like(mask)
    for x, y, w, h in boxes:
        kept[y : y + h, x : x + w] |= mask[y : y + h, x : x + w]
    return DiffResult(float(new.mean()), float(kept.mean()), boxes, b.shape[0])


def diff_mood(base: Path, mood: Path, overlay: Path | None = None) -> DiffResult:
    """Compare a mood with its base; optionally write a side-by-side JPEG with the flagged regions boxed in red."""
    import cv2

    b, m = _load_pair(base, mood)
    res = diff_arrays(b, m)
    if overlay is not None:
        vis = m.copy()
        for n, (x, y, w, h) in enumerate(res.boxes, 1):
            cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 0, 255), 2)
            cv2.putText(vis, str(n), (x + 5, y + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        overlay.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(overlay), np.hstack([b, vis]), [cv2.IMWRITE_JPEG_QUALITY, 85])
    return res
