#!/usr/bin/env python3
"""
2D meshes of the sections of the rotor and of the stator of an electric machine, with the design3d mesher.

The rotor is a chamfered square with a shaft hole, carrying one surface magnet per pole. The stator is a ring with
slots, open on the air gap.
"""

import math
import os
import tempfile

import design3d as d3d
from design3d import curves, edges, surfaces, wires
from design3d.fem_mesher import FEMMesher
from design3d.gmsh_vm import GmshParser

NUMBER_POLES = 4
SHAFT_RADIUS = 0.03
ROTOR_HALF_WIDTH = 0.056
ROTOR_CHAMFER = 0.006
MAGNET_HALF_WIDTH = 0.05
MAGNET_RADIUS = 0.095

NUMBER_SLOTS = 12
STATOR_EXTERNAL_RADIUS = 0.2
SLOT_OPENING_HALF_WIDTH = 0.01
SLOT_OPENING_Y = 0.1
SLOT_OPENING_DEPTH = 0.115
STATOR_BORE_RADIUS = math.hypot(SLOT_OPENING_HALF_WIDTH, SLOT_OPENING_Y)
SLOT_BOTTOM_RADIUS = 0.174
SLOT_BOTTOM_HALF_ANGLE = math.asin(0.0358 / SLOT_BOTTOM_RADIUS)
SLOT_SHOULDER = d3d.Point2D(0.0218, 0.1179)


def circle_contour(radius: float) -> wires.Contour2D:
    """Contour made of a full circle, centered on the origin."""
    return wires.Contour2D([edges.FullArc2D.from_curve(curves.Circle2D(d3d.OXY, radius))])


def arc(start: d3d.Point2D, end: d3d.Point2D, radius: float) -> edges.Arc2D:
    """Counterclockwise arc of a circle centered on the origin."""
    interior = (start + end).to_vector().unit_vector() * radius
    return edges.Arc2D.from_3_points(start, d3d.Point2D(*interior), end)


def mesh(surface: surfaces.Surface2D, factor: float):
    """Meshes a surface with triangles and returns the mesh, read back from the .msh file."""
    mesher = FEMMesher.from_surface2d(surface, factor=factor).generate(mesh_dimension=2)
    with tempfile.TemporaryDirectory() as folder:
        file_name = os.path.join(folder, "mesh.msh")
        mesher.to_msh(file_name)
        return GmshParser.from_file(file_name).define_triangular_element_mesh()


# Rotor: chamfered square, with the magnets of the poles on its flat sides
rotor_points = []
for i in range(4):
    angle = i * math.pi / 2
    rotor_points.append(d3d.Point2D(ROTOR_HALF_WIDTH - ROTOR_CHAMFER, ROTOR_HALF_WIDTH).rotation(d3d.O2D, angle))
    rotor_points.append(d3d.Point2D(-ROTOR_HALF_WIDTH + ROTOR_CHAMFER, ROTOR_HALF_WIDTH).rotation(d3d.O2D, angle))
rotor_contour = wires.ClosedPolygon2D(rotor_points[::-1])

magnet_top = math.sqrt(MAGNET_RADIUS**2 - MAGNET_HALF_WIDTH**2)
magnet = wires.Contour2D(
    [
        arc(d3d.Point2D(MAGNET_HALF_WIDTH, magnet_top), d3d.Point2D(-MAGNET_HALF_WIDTH, magnet_top), MAGNET_RADIUS),
        edges.LineSegment2D(
            d3d.Point2D(-MAGNET_HALF_WIDTH, magnet_top), d3d.Point2D(-MAGNET_HALF_WIDTH, ROTOR_HALF_WIDTH)
        ),
        edges.LineSegment2D(
            d3d.Point2D(-MAGNET_HALF_WIDTH, ROTOR_HALF_WIDTH), d3d.Point2D(MAGNET_HALF_WIDTH, ROTOR_HALF_WIDTH)
        ),
        edges.LineSegment2D(
            d3d.Point2D(MAGNET_HALF_WIDTH, ROTOR_HALF_WIDTH), d3d.Point2D(MAGNET_HALF_WIDTH, magnet_top)
        ),
    ]
)
magnets = [magnet.rotation(d3d.O2D, i * 2 * math.pi / NUMBER_POLES) for i in range(NUMBER_POLES)]

rotor = surfaces.Surface2D(rotor_contour, [circle_contour(SHAFT_RADIUS)])
magnet_surfaces = [surfaces.Surface2D(magnet_contour, []) for magnet_contour in magnets]

# Stator: ring with slots open on the air gap. The slot pattern is drawn around the y axis, then rotated.
slot_pitch = 2 * math.pi / NUMBER_SLOTS


def slot_and_tooth(angle: float) -> list:
    """Edges of a slot followed by the air gap arc of the next tooth, rotated by angle (clockwise slot order)."""
    left = [
        d3d.Point2D(-SLOT_OPENING_HALF_WIDTH, SLOT_OPENING_Y),
        d3d.Point2D(-SLOT_OPENING_HALF_WIDTH, SLOT_OPENING_DEPTH),
        d3d.Point2D(-SLOT_SHOULDER.x, SLOT_SHOULDER.y),
        d3d.Point2D(
            -SLOT_BOTTOM_RADIUS * math.sin(SLOT_BOTTOM_HALF_ANGLE),
            SLOT_BOTTOM_RADIUS * math.cos(SLOT_BOTTOM_HALF_ANGLE),
        ),
    ]
    right = [d3d.Point2D(-point.x, point.y) for point in left]
    slot_edges = [edges.LineSegment2D(left[i], left[i + 1]) for i in range(3)]
    slot_edges.append(arc(right[3], left[3], SLOT_BOTTOM_RADIUS).reverse())
    slot_edges.extend(edges.LineSegment2D(right[i], right[i - 1]) for i in range(3, 0, -1))
    next_opening = left[0].rotation(d3d.O2D, -slot_pitch)
    slot_edges.append(arc(next_opening, right[0], STATOR_BORE_RADIUS).reverse())
    return [edge.rotation(d3d.O2D, angle) for edge in slot_edges]


stator_bore = wires.Contour2D([edge for i in range(NUMBER_SLOTS) for edge in slot_and_tooth(-i * slot_pitch)])
stator = surfaces.Surface2D(circle_contour(STATOR_EXTERNAL_RADIUS), [stator_bore])

rotor_mesh = mesh(rotor, factor=0.3)
magnet_meshes = [mesh(magnet_surface, factor=0.5) for magnet_surface in magnet_surfaces]
stator_mesh = mesh(stator, factor=0.2)

for part_name, part_mesh in [("rotor", rotor_mesh), ("magnets", magnet_meshes[0]), ("stator", stator_mesh)]:
    number_elements = sum(len(group.elements) for group in part_mesh.elements_groups)
    print(f"{part_name}: {number_elements} triangles")

ax = stator_mesh.plot()
rotor_mesh.plot(ax=ax)
for magnet_mesh in magnet_meshes:
    magnet_mesh.plot(ax=ax)
ax.set_aspect("equal")
