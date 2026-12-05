"""
An extrusion face: an ellipse extruded along the normal of its plane.

Created on Thu Apr  2 14:09:52 2020

@author: Mack Pro
"""

import design3d as d3d
from design3d import core, curves, edges, faces, shells, surfaces

MAJOR_AXIS = 8e-3
MINOR_AXIS = 3e-3
HEIGHT = 20e-3

normal = d3d.Vector3D(1, 1, 1).unit_vector()
frame = d3d.Frame3D.from_point_and_vector(d3d.O3D, normal, d3d.Z3D)
ellipse = curves.Ellipse3D(MAJOR_AXIS, MINOR_AXIS, frame)

# The ellipse is extruded along the normal of its plane. The face is cut in the parametric domain of the surface:
# the abscissa along the ellipse, and the height along the extrusion direction.
full_ellipse = edges.FullArcEllipse3D(ellipse, ellipse.center + MAJOR_AXIS * ellipse.major_dir)
extrusion_surface = surfaces.ExtrusionSurface3D(full_ellipse, normal)
extrusion_face = faces.ExtrusionFace3D.from_surface_rectangular_cut(
    extrusion_surface, 0.0, full_ellipse.length(), 0.0, HEIGHT
)
print("area:", extrusion_face.area())

model = core.VolumeModel([shells.OpenShell3D([extrusion_face])])
model.babylonjs()
