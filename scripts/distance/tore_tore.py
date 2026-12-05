"""
Minimum distance between two toroidal faces, with random positions, orientations, sizes and angles.

Created on Wed Jun  3 17:08:56 2020

@author: Mack Pro
"""

import random

import design3d as d3d
from design3d import faces, surfaces

random.seed(4)


def random_toroidal_face() -> faces.ToroidalFace3D:
    """Toroidal face with a random frame, random radii and a random angular sector."""
    origin = d3d.Point3D.random(-1, 1, -1, 1, -1, 1)
    normal = d3d.Vector3D.random(-1, 1, -1, 1, -1, 1).unit_vector()
    surface = surfaces.ToroidalSurface3D(
        d3d.Frame3D.from_point_and_vector(origin, normal, d3d.Z3D),
        random.uniform(0.1, 1.0),
        random.uniform(0.01, 0.1),
    )
    theta_offset = random.uniform(0.0, d3d.TWO_PI)
    return faces.ToroidalFace3D.from_surface_rectangular_cut(
        surface, theta_offset, theta_offset + random.uniform(1.0, d3d.TWO_PI), 0.0, d3d.TWO_PI
    )


toroidal_face1 = random_toroidal_face()
toroidal_face2 = random_toroidal_face()

distance, point1, point2 = toroidal_face1.face_minimum_distance(toroidal_face2, return_points=True)
print("minimum distance:", distance)

ax = toroidal_face1.plot()
toroidal_face2.plot(ax=ax, color="b")
point1.plot(ax=ax, color="r")
point2.plot(ax=ax, color="r")
