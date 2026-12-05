"""
Minimum distance between two random 3D line segments.

Created on Fri May 22 11:14:46 2020

@author: Mack Pro
"""

import random

import design3d as d3d
from design3d import edges

random.seed(6)

linesegment1 = edges.LineSegment3D(d3d.Point3D.random(-5, 5, -5, 5, -5, 5), d3d.Point3D.random(-5, 5, -5, 5, -5, 5))
linesegment2 = edges.LineSegment3D(d3d.Point3D.random(-5, 5, -5, 5, -5, 5), d3d.Point3D.random(-5, 5, -5, 5, -5, 5))

distance, point1, point2 = linesegment1.minimum_distance(linesegment2, return_points=True)
print("minimum distance:", distance)

ax = linesegment1.plot()
linesegment2.plot(ax=ax, edge_style=d3d.core.EdgeStyle(color="b"))
point1.plot(ax=ax, color="r")
point2.plot(ax=ax, color="r")
