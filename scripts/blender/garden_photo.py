"""Where the rear garden photo belongs outside the house (pure maths, no bpy).

data/converted/tuin/rear_garden_backdrop.png is a 1:1 crop of data/tuin/back_2.avif, taken through the dining doors.
The photo's own camera follows from things with known plan positions: the door opening (x 1830-3300, head 2300, at
y 10972) is 567 px wide, and the far corner of neighbour 106's shed (x 4260, y 14807) is 160 px right of centre.
That gives the eye point and focal length below, and from them the real distance of whatever meets the ground at a
given photo row: terrace edge row 445, hedge foot row 395. Metres, plan axes. Accuracy: indicative (about 0.5 m).
"""

from __future__ import annotations

CAM_X, CAM_Y, EYE_Z = 2.52, 9.77, 1.53  # photographer's eye point
FOCAL_PX = 462.0
CENTRE_X_PX, HORIZON_PX = 540.0, 337.0  # photo px
CROP_X, CROP_Y, CROP_W, CROP_H = 2, 48, 850, 560  # the backdrop inside the photo, px
HEDGE_FOOT_PX, TERRACE_EDGE_PX = 395.0, 445.0


def ground_distance(row_px: float) -> float:
    """Distance from the photographer of a ground point seen at this photo row."""
    return FOCAL_PX * EYE_Z / (row_px - HORIZON_PX)


HEDGE_Y = CAM_Y + ground_distance(HEDGE_FOOT_PX)
TERRACE_EDGE_Y = CAM_Y + ground_distance(TERRACE_EDGE_PX)


def backdrop_rect() -> tuple[float, float, float, float]:
    """(x0, x1, z0, z1) of the backdrop standing at HEDGE_Y: true scale, horizon at eye height.

    The part of the photo nearer than the hedge (terrace, chairs) lands below z = 0, hidden by the modelled ground."""
    m_per_px = ground_distance(HEDGE_FOOT_PX) / FOCAL_PX
    x0 = CAM_X + (CROP_X - CENTRE_X_PX) * m_per_px
    z1 = EYE_Z + (HORIZON_PX - CROP_Y) * m_per_px
    return x0, x0 + CROP_W * m_per_px, z1 - CROP_H * m_per_px, z1
