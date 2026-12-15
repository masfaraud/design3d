"""
A toroidal face: a piece of a torus, cut in its parametric domain.

Created on Thu Apr  2 15:25:47 2020

@author: Mack Pro
"""

import math

import design3d as d3d
from design3d import core, faces, shells, surfaces

MAJOR_RADIUS = 10e-3  # Radius of the circle followed by the center of the tube
MINOR_RADIUS = 3e-3  # Radius of the tube

toroidal_surface = surfaces.ToroidalSurface3D(d3d.OXYZ, MAJOR_RADIUS, MINOR_RADIUS)

# The face is cut in the parametric domain (theta, phi) of the surface: theta around the axis of the torus, phi around
# the tube. Here 240° of the torus, with the whole tube.
theta_offset = math.pi / 4
toroidal_face = faces.ToroidalFace3D.from_surface_rectangular_cut(
    toroidal_surface, theta_offset, theta_offset + 4 * math.pi / 3, 0.0, 2 * math.pi
)

model = core.VolumeModel([shells.OpenShell3D([toroidal_face])])
model.babylonjs()
