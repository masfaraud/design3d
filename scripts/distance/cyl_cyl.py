"""
Minimum distance between two cylindrical faces, with random positions, orientations and sizes.

Created on Fri May 22 11:19:52 2020

@author: Mack Pro
"""

import math
import random

import design3d as d3d
from design3d import faces, surfaces

random.seed(1)


def random_frame(position_bound: float = 1.0) -> d3d.Frame3D:
    """Frame with a random origin and a random w axis."""
    origin = d3d.Point3D.random(*(-position_bound, position_bound) * 3)
    normal = d3d.Vector3D.random(-1, 1, -1, 1, -1, 1).unit_vector()
    return d3d.Frame3D.from_point_and_vector(origin, normal, d3d.Z3D)


cylindrical_face1 = faces.CylindricalFace3D.from_surface_rectangular_cut(
    surfaces.CylindricalSurface3D(random_frame(), random.uniform(0.01, 0.1)),
    0.0,
    1.5 * math.pi,
    0.0,
    random.uniform(0.1, 1.0),
)
cylindrical_face2 = faces.CylindricalFace3D.from_surface_rectangular_cut(
    surfaces.CylindricalSurface3D(random_frame(), random.uniform(0.01, 0.1)),
    0.0,
    d3d.TWO_PI,
    0.0,
    random.uniform(0.1, 1.0),
)

distance, point1, point2 = cylindrical_face1.face_minimum_distance(cylindrical_face2, return_points=True)
print("minimum distance:", distance)

ax = cylindrical_face1.plot()
cylindrical_face2.plot(ax=ax, color="b")
point1.plot(ax=ax, color="r")
point2.plot(ax=ax, color="r")
