"""Non-rectangular item outlines (local frame: centre at the origin, width along x, depth along y, front at -y)."""

from __future__ import annotations

import math


def organic_outline(w: float, d: float, n: int = 72) -> list[tuple[float, float]]:
    """Pebble / free-form table top filling the w x d box: a soft superellipse whose depth swells towards local +x
    and curves in along the back edge, so ends and long sides differ (one fuller end) like a hand-drawn top.
    Counter-clockwise, not closed; touches all four sides of the box."""
    ex = 2 / 2.6  # superellipse exponent 2.6: between an ellipse and a rounded rectangle
    raw = []
    for k in range(n):
        t = 2 * math.pi * k / n
        c, s = math.cos(t), math.sin(t)
        u = math.copysign(abs(c) ** ex, c)  # -1..1 along x
        v = math.copysign(abs(s) ** ex, s)
        swell = 0.86 + 0.14 * (u + 1) / 2  # depth grows towards +x: one fuller end
        # gentle inward curve on the back (+y) edge only, just left of centre: the two long sides differ
        waist = 1 - (0.14 if v > 0 else 0.03) * math.exp(-((u + 0.15) ** 2) / 0.10)
        raw.append((u, v * swell * waist))
    xs = [p[0] for p in raw]
    ys = [p[1] for p in raw]
    sx = w / (max(xs) - min(xs))
    sy = d / (max(ys) - min(ys))
    oy = (max(ys) + min(ys)) / 2
    return [(x * sx, (y - oy) * sy) for x, y in raw]
