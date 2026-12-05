"""
An assembly of primitives: an extruded profile, cylinders, revolved profiles and pipes made by sweeps.

Created on Mon Apr 27 11:22:27 2020

@author: Mack Pro
"""

import design3d as d3d
from design3d import core, curves, edges, primitives2d, primitives3d, wires

# Extruded profile, sketched in the plane (O, Y, Z) and extruded along X
profile_points = [
    d3d.Point2D(0, 0),
    d3d.Point2D(0.02, 0),
    d3d.Point2D(0.02, -0.025),
    d3d.Point2D(0.230, -0.025),
    d3d.Point2D(0.230, 0),
    d3d.Point2D(0.285, 0.055),
    d3d.Point2D(0.285, 0.065),
    d3d.Point2D(0.275, 0.075),
    d3d.Point2D(0.225, 0.175),
    d3d.Point2D(0.225, 0.3),
    d3d.Point2D(0.09, 0.3),
    d3d.Point2D(0.09, 0.245),
    d3d.Point2D(0.08, 0.235),
    d3d.Point2D(0.08, 0.205),
    d3d.Point2D(0.02, 0.150),
    d3d.Point2D(0.03, 0.05),
]
profile_contour = primitives2d.ClosedRoundedLineSegments2D(
    profile_points, {2: 0.005, 3: 0.005, 4: 0.005, 8: 0.005, 9: 0.005, 10: 0.005, 14: 0.005}
)
yz_frame = d3d.Frame3D(d3d.O3D, d3d.Y3D, d3d.Z3D, d3d.X3D)
extrusion = primitives3d.ExtrudedProfile(yz_frame, profile_contour, [], 0.40, name="extrusion")

# Cylinders along X, centered on the side face of the extrusion
cylinders = [
    primitives3d.Cylinder(
        d3d.Frame3D(d3d.Point3D(0.0, y, z), d3d.Y3D, d3d.Z3D, d3d.X3D), radius=radius, length=0.015, name=name
    )
    for y, z, radius, name in [
        (0.14, 0.25, 0.02, "cylinder1"),
        (0.19, 0.25, 0.02, "cylinder2"),
        (0.15, 0.08, 0.08, "cylinder3"),
    ]
]

# Revolved profiles: a stepped section revolved around an axis parallel to X
revolved_contour = wires.ClosedPolygon2D(
    [
        d3d.Point2D(0, 0),
        d3d.Point2D(0.13, 0),
        d3d.Point2D(0.13, 0.04),
        d3d.Point2D(0.11, 0.04),
        d3d.Point2D(0.11, 0.03),
        d3d.Point2D(0, 0.03),
    ]
)
revolved_profiles = []
for i, axis_point in enumerate([d3d.Point3D(0, -0.015, 0.08), d3d.Point3D(0, 0.035, 0.22)]):
    sketch_frame = d3d.Frame3D(axis_point, d3d.X3D, d3d.Z3D, -d3d.Y3D)
    revolved_profiles.append(
        primitives3d.RevolvedProfile(sketch_frame, revolved_contour, axis_point, d3d.X3D, name=f"revolved{i + 1}")
    )

# Pipes, made by sweeping a circle along rounded line segments
pipe_section = wires.Contour2D([edges.FullArc2D.from_curve(curves.Circle2D(d3d.OXY, 0.008))])
pipe_paths = [
    (
        [
            d3d.Point3D(0.01, 0.04, 0.16),
            d3d.Point3D(0.03, 0, 0.2),
            d3d.Point3D(0.45, 0.01, 0.1),
            d3d.Point3D(0.45, 0, -0.1),
            d3d.Point3D(0.3, 0.04, -0.02),
        ],
        {1: 0.03, 2: 0.01, 3: 0.07},
    ),
    (
        [
            d3d.Point3D(0.02, 0.22, 0.25),
            d3d.Point3D(0.02, 0.24, 0.25),
            d3d.Point3D(0.6, 0.24, 0.20),
            d3d.Point3D(0.40, 0.17, 0.13),
        ],
        {1: 0.01, 2: 0.05},
    ),
]
pipes = [
    primitives3d.Sweep(
        pipe_section, primitives3d.OpenRoundedLineSegments3D(points, radius, adapt_radius=True), name=f"pipe{i + 1}"
    )
    for i, (points, radius) in enumerate(pipe_paths)
]

model = core.VolumeModel([extrusion] + cylinders + revolved_profiles + pipes, name="assembly")
model.babylonjs()
