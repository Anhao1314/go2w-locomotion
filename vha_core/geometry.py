"""平面几何小工具：点到多边形边界的带符号距离。

约定：多边形顶点按顺序给出（顺/逆时针均可）；返回值为正表示点在多边形内，
为负表示在多边形外，绝对值是到最近边/顶点的欧氏距离。
"""

from __future__ import annotations

import math
from typing import Iterable, List, Tuple

Point = Tuple[float, float]


def _point_segment_distance(p: Point, a: Point, b: Point) -> float:
    px, py = p
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq == 0.0:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / seg_len_sq
    t = max(0.0, min(1.0, t))
    cx, cy = ax + t * dx, ay + t * dy
    return math.hypot(px - cx, py - cy)


def point_in_polygon(point: Point, polygon: Iterable[Point]) -> bool:
    """射线法判断点是否在多边形内部（边界点结果不保证，配合距离使用）。"""
    pts: List[Point] = list(polygon)
    x, y = point
    inside = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        intersects = (y1 > y) != (y2 > y)
        if intersects:
            x_cross = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < x_cross:
                inside = not inside
    return inside


def signed_distance_to_polygon(point: Point, polygon: Iterable[Point]) -> float:
    """点到多边形的带符号距离（内正外负；距离为到边界最近距离）。"""
    pts: List[Point] = list(polygon)
    if len(pts) < 3:
        raise ValueError("support_polygon 至少需要 3 个顶点")
    pts = [(float(x), float(y)) for x, y in pts]
    d = min(
        _point_segment_distance(point, pts[i], pts[(i + 1) % len(pts)])
        for i in range(len(pts))
    )
    return d if point_in_polygon(point, pts) else -d