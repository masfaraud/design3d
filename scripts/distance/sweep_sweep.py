"""
Minimum distance between two random pipes, made by sweeping circles along rounded line segments.

Created on Fri May 22 11:16:18 2020

@author: Mack Pro
"""

import random

import design3d as d3d
from design3d import curves, edges, primitives3d, wires

random.seed(7)


def random_pipe(number_points: int, pipe_radius: float, name: str) -> primitives3d.Sweep:
    """Sweeps a circle along a random wire, rounded at its corners."""
    points = [d3d.Point3D.random(-1, 1, -1, 1, -1, 1)]
    for _ in range(number_points - 1):
        points.append(points[-1] + d3d.Point3D.random(-0.5, 0.5, -0.5, 0.5, -0.5, 0.5))
    radius = {i: random.uniform(0.02, 0.05) for i in range(1, number_points - 1)}
    wire = primitives3d.OpenRoundedLineSegments3D(points, radius, adapt_radius=True, name=f"{name} wire")
    section = wires.Contour2D([edges.FullArc2D.from_curve(curves.Circle2D(d3d.OXY, pipe_radius))])
    return primitives3d.Sweep(section, wire, name=name)


pipe1 = random_pipe(6, 0.008, "pipe1")
pipe2 = random_pipe(5, 0.01, "pipe2")

distance, point1, point2 = pipe1.minimum_distance(pipe2, return_points=True)
print("minimum distance:", distance)

ax = pipe1.wire3d.plot()
pipe2.wire3d.plot(ax=ax, edge_style=d3d.core.EdgeStyle(color="b"))
point1.plot(ax=ax, color="r")
point2.plot(ax=ax, color="r")

d3d.core.VolumeModel([pipe1, pipe2]).babylonjs()
