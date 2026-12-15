#!/usr/bin/env python3
"""
A straight gear, made by extruding its profile.

Created on Mon Mar  6 14:51:21 2017

@author: steven
"""

import math

import design3d as d3d
from design3d import curves, edges, primitives2d, primitives3d, wires

ROOT_RADIUS = 0.032
TIP_RADIUS = 0.04
NUMBER_TEETH = 12
FILLET_RADIUS = 0.001
WIDTH = 0.030
BORE_RADIUS = 0.015

pitch_angle = 2 * math.pi / NUMBER_TEETH
tip_angle = 0.4 * pitch_angle
flank_angle = 0.4 * pitch_angle
root_angle = pitch_angle - tip_angle - flank_angle

# One tooth, drawn clockwise: the tip arc, then the flanks and the root, rounded at the root corners.
tip_start = d3d.Point2D(0, TIP_RADIUS)
tip_end = tip_start.rotation(d3d.O2D, -tip_angle)
tip_arc = edges.Arc2D.from_3_points(tip_start, tip_start.rotation(d3d.O2D, -0.5 * tip_angle), tip_end)
root_start = d3d.Point2D(0, ROOT_RADIUS).rotation(d3d.O2D, -(tip_angle + root_angle))
root_end = root_start.rotation(d3d.O2D, -flank_angle)
flanks = primitives2d.OpenedRoundedLineSegments2D(
    [tip_end, root_start, root_end, tip_start.rotation(d3d.O2D, -pitch_angle)], {1: FILLET_RADIUS, 2: FILLET_RADIUS}
)
tooth = [tip_arc] + flanks.primitives

outer_contour = wires.Contour2D(
    [primitive.rotation(d3d.O2D, -i * pitch_angle) for i in range(NUMBER_TEETH) for primitive in tooth]
)
bore = wires.Contour2D([edges.FullArc2D.from_curve(curves.Circle2D(d3d.OXY, BORE_RADIUS))])

gear = primitives3d.ExtrudedProfile(d3d.OXYZ, outer_contour, [bore], WIDTH, name="straight gear")

model = d3d.core.VolumeModel([gear])
model.babylonjs()
model.to_stl("gear.stl")
