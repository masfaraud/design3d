"""
A plane face with holes: a ring with small circular holes, placed in a random plane.

Created on Tue May 26 09:45:01 2020

@author: Mack Pro
"""

import math
import random

import design3d as d3d
from design3d import core, curves, edges, faces, shells, surfaces, wires

random.seed(1)

NUMBER_HOLES = 5


def circle_contour(center: d3d.Point2D, radius: float) -> wires.Contour2D:
    """Contour made of a full circle."""
    return wires.Contour2D([edges.FullArc2D.from_curve(curves.Circle2D(d3d.Frame2D(center, d3d.X2D, d3d.Y2D), radius))])


# A plane face is defined by a surface 2D in the parametric domain of its plane: an outer contour, and inner contours
# that cut holes in it.
outer_contour = circle_contour(d3d.O2D, 0.06)
inner_contours = [circle_contour(d3d.O2D, 0.04)]
for i in range(NUMBER_HOLES):
    hole_center = d3d.Point2D(0, 0.05).rotation(d3d.O2D, i * 2 * math.pi / NUMBER_HOLES)
    inner_contours.append(circle_contour(hole_center, 0.005))

origin = d3d.Point3D.random(-1, 1, -1, 1, -1, 1)
normal = d3d.Vector3D.random(-1, 1, -1, 1, -1, 1).unit_vector()
plane = surfaces.Plane3D.from_normal(origin, normal)

plane_face = faces.PlaneFace3D(plane, surfaces.Surface2D(outer_contour, inner_contours))
print("area:", plane_face.area())

model = core.VolumeModel([shells.OpenShell3D([plane_face])])
model.babylonjs()
