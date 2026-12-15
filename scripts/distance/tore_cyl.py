"""
Minimum distance between a toroidal face and a cylindrical face, with random positions, orientations and sizes.

Created on Wed Jun  3 17:08:56 2020

@author: Mack Pro
"""

import random

import design3d as d3d
from design3d import faces, surfaces

random.seed(5)


def random_frame() -> d3d.Frame3D:
    """Frame with a random origin and a random w axis."""
    origin = d3d.Point3D.random(-1, 1, -1, 1, -1, 1)
    normal = d3d.Vector3D.random(-1, 1, -1, 1, -1, 1).unit_vector()
    return d3d.Frame3D.from_point_and_vector(origin, normal, d3d.Z3D)


toroidal_surface = surfaces.ToroidalSurface3D(random_frame(), random.uniform(0.1, 1.0), random.uniform(0.01, 0.1))
theta_offset = random.uniform(0.0, d3d.TWO_PI)
toroidal_face = faces.ToroidalFace3D.from_surface_rectangular_cut(
    toroidal_surface, theta_offset, theta_offset + random.uniform(1.0, d3d.TWO_PI), 0.0, d3d.TWO_PI
)

cylindrical_surface = surfaces.CylindricalSurface3D(random_frame(), random.uniform(0.01, 0.1))
cylindrical_face = faces.CylindricalFace3D.from_surface_rectangular_cut(
    cylindrical_surface, 0.0, d3d.TWO_PI, 0.0, random.uniform(0.1, 1.0)
)

distance, point1, point2 = toroidal_face.face_minimum_distance(cylindrical_face, return_points=True)
print("minimum distance:", distance)

ax = toroidal_face.plot()
cylindrical_face.plot(ax=ax, color="b")
point1.plot(ax=ax, color="r")
point2.plot(ax=ax, color="r")
