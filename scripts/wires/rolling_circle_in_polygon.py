#!/usr/bin/env python3
"""
Rolls a circle inside a polygon to find its thinnest place.

The sides of the polygon are discretized. For each point of a side, the circle inside the polygon, tangent to this side
at this point and tangent to another side, is computed. The smallest circle that contains no point of the polygon gives
the minimum thickness of the polygon, and where it is.

Created on Fri May 31 12:05:03 2019

@author: ringhausen
"""

import numpy as np

import design3d as d3d
from design3d import curves, edges, wires
from design3d.core import EdgeStyle

INTERPOINTS_DISTANCE = 0.002

polygon = wires.ClosedPolygon2D(
    [
        d3d.Point2D(*point)
        for point in [
            (-0.01, 0.23222834),
            (0.01, 0.23222834),
            (0.012, 0.23222834),
            (0.024, 0.23222834),
            (0.026, 0.2469398),
            (0.07067182, 0.2469398),
            (0.19392024, 0.23222834),
            (0.20092024, 0.23222834),
            (0.20092024, 0.22722834),
            (0.19392024, 0.22722834),
            (0.07067182, 0.2419398),
            (0.026, 0.2419398),
            (0.024, 0.22722834),
            (0.012, 0.22722834),
            (0.01, 0.22722834),
            (-0.01, 0.22722834),
        ]
    ]
)
sides = polygon.line_segments
sides_points = [
    side.discretization_points(number_points=max(2, int(side.length() / INTERPOINTS_DISTANCE) + 1)) for side in sides
]
all_points = np.array([[point.x, point.y] for points in sides_points for point in points])
tolerance = 1e-9
# Unit normals of the sides, pointing inside the polygon
orientation = 1 if polygon.is_trigo else -1
inward_normals = [orientation * side.unit_normal_vector() for side in sides]


def tangent_circle(point: d3d.Point2D, index1: int, index2: int):
    """
    Circle inside the polygon, tangent to the side index1 at a point of this side, and tangent to the side index2.

    Its center is point + radius * normal1, at the distance radius of the line of the side index2:
    (point - start2).normal2 + radius * normal1.normal2 = radius.
    """
    normal1, normal2 = inward_normals[index1], inward_normals[index2]
    denominator = 1 - normal1.dot(normal2)
    if denominator < tolerance:
        return None
    radius = (point - sides[index2].start).dot(normal2) / denominator
    if radius <= tolerance:
        return None
    center = point + radius * normal1
    # The tangency point must lie on the side index2
    tangency_point = center - radius * normal2
    if not sides[index2].point_belongs(tangency_point, abs_tol=1e-6):
        return None
    return curves.Circle2D(d3d.Frame2D(center, d3d.X2D, d3d.Y2D), radius)


def is_empty(circle) -> bool:
    """Checks that no point of the polygon is strictly inside a circle."""
    distances = np.linalg.norm(all_points - [circle.center.x, circle.center.y], axis=1)
    return bool(np.all(distances >= circle.radius - tolerance))


min_circle, min_point = None, None
number_sides = len(sides)
for index1 in range(number_sides):
    for index2 in range(number_sides):
        # The adjacent sides of side1 are skipped: a circle tangent to two adjacent sides at their common vertex is
        # degenerate.
        if index1 == index2 or (index2 - index1) % number_sides in (1, number_sides - 1):
            continue
        for point in sides_points[index1][1:-1]:
            circle = tangent_circle(point, index1, index2)
            if circle is not None and is_empty(circle) and (min_circle is None or circle.radius < min_circle.radius):
                min_circle, min_point = circle, point

print("minimum thickness:", 2 * min_circle.radius)

ax = polygon.plot()
ax.set_aspect("equal")
edges.FullArc2D.from_curve(min_circle).plot(ax=ax, edge_style=EdgeStyle(color="r"))
min_point.plot(ax=ax, color="r")
