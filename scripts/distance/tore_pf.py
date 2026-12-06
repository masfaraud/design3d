"""
Minimum distance between a toroidal face and the faces of an extruded profile.

Created on Wed Jun  3 17:08:56 2020

@author: Mack Pro
"""

import random

import design3d as d3d
from design3d import edges, faces, primitives2d, primitives3d, surfaces, wires

random.seed(3)

origin = d3d.Point3D.random(-1, 1, -1, 1, -1, 1)
normal = d3d.Vector3D.random(-1, 1, -1, 1, -1, 1).unit_vector()
toroidal_surface = surfaces.ToroidalSurface3D(
    d3d.Frame3D.from_point_and_vector(origin, normal, d3d.Z3D),
    random.uniform(0.1, 1.0),
    random.uniform(0.01, 0.1),
)
theta_offset = random.uniform(0.0, d3d.TWO_PI)
toroidal_face = faces.ToroidalFace3D.from_surface_rectangular_cut(
    toroidal_surface, theta_offset, theta_offset + random.uniform(1.0, d3d.TWO_PI), 0.0, d3d.TWO_PI
)

outer_profile = primitives2d.ClosedRoundedLineSegments2D(
    [
        d3d.Point2D(0, 0),
        d3d.Point2D(0.1, 0.0),
        d3d.Point2D(0.1, 0.2),
        d3d.Point2D(0.05, 0.1),
        d3d.Point2D(0.0, 0.21),
    ],
    {0: 0.01, 2: 0.01, 3: 0.015},
)
hole_points = [d3d.Point2D(0.05, 0.05), d3d.Point2D(0.06, 0.05), d3d.Point2D(0.04, 0.07)]
hole = wires.Contour2D([edges.LineSegment2D(hole_points[i - 1], hole_points[i]) for i in range(3)])
# Sketch plane (O, Y, Z), extruded along X
profile = primitives3d.ExtrudedProfile(
    d3d.Frame3D(d3d.O3D, d3d.Y3D, d3d.Z3D, d3d.X3D), outer_profile, [hole], 0.1, name="extrusion"
)

distance, point1, point2 = min(
    (toroidal_face.face_minimum_distance(face, return_points=True) for face in profile.faces),
    key=lambda result: result[0],
)
print("minimum distance:", distance)

ax = toroidal_face.plot()
profile.plot(ax=ax, color="b")
point1.plot(ax=ax, color="r")
point2.plot(ax=ax, color="r")
