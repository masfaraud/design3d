#!/usr/bin/env python3
"""
Created on Thu Jul 23 16:14:08 2020

@author: joly

Stepped casing around random electronic components.

Random rectangular components are laid out on a plane and extruded to random heights. The casing follows them: its
base is built on the convex hull of all the components, closed by a bottom plate and a belt with screw holes. Above
the belt, the lid is made of floors stepping in: each floor is built on the convex hull of the components that are
taller than the previous floor, and is closed by a rooftop. A moving volume model reveals the parts step by step.
"""

import math
import random

import design3d as d3d
from design3d import core, curves, edges, primitives2d, primitives3d, wires

random.seed(1)

XMIN, XMAX, YMIN, YMAX = -10.0, 10.0, -10.0, 10.0
SIDE_MIN, SIDE_MAX = 0.5, 6.0
HEIGHT_MIN, HEIGHT_MAX = 5.0, 20.0
N_COMPONENTS = 20

THICKNESS = 0.3
CORNER_RADIUS = 0.3
BELT_THICKNESS = 0.5
SCREW_HOLES_DIAMETER = 0.3
SCREW_HOLES_CLEARANCE = 0.4
N_SCREWS = 25
# A new floor needs this minimal height, and a footprint area smaller than this ratio of the floor below.
MINIMUM_FLOOR_HEIGHT = 0.8
FLOOR_AREA_RATIO = 0.8

ALPHA = 0.8
COMPONENT_COLOR = (0.44313725, 0.27058824, 0.12156863)


class Component:
    """A rectangular electronic component, extruded from the XY plane."""

    def __init__(self, center: d3d.Point2D, length: float, width: float, direction: d3d.Vector2D, height: float):
        self.center = center
        self.height = height
        u = direction.unit_vector()
        v = u.unit_normal_vector()
        half_u, half_v = 0.5 * length * u, 0.5 * width * v
        # Counterclockwise corners
        self.points = [
            center + half_u + half_v,
            center - half_u + half_v,
            center - half_u - half_v,
            center + half_u - half_v,
        ]
        self.contour = wires.ClosedPolygon2D(self.points)
        self.solid = primitives3d.ExtrudedProfile(
            d3d.OXYZ, self.contour, [], height, color=COMPONENT_COLOR, name="component"
        )


def random_component(index: int) -> Component:
    """Draws a component with a random position, size, orientation and height. One in three is axis aligned."""
    center = d3d.Point2D(random.uniform(XMIN, XMAX), random.uniform(YMIN, YMAX))
    side = random.uniform(SIDE_MIN, SIDE_MAX)
    length, width = side * random.uniform(0.2, 1.0), side * random.uniform(0.2, 1.0)
    if index % 3 == 0:
        direction = d3d.X2D
    else:
        angle = random.uniform(0, math.pi)
        direction = d3d.Vector2D(math.cos(angle), math.sin(angle))
    return Component(center, length, width, direction, random.uniform(HEIGHT_MIN, HEIGHT_MAX))


def convex_hull(components: list[Component]) -> wires.ClosedPolygon2D:
    """Counterclockwise convex hull of the corners of components."""
    return wires.ClosedPolygon2D.points_convex_hull([point for component in components for point in component.points])


def inner_contour_of(polygon: wires.ClosedPolygon2D) -> primitives2d.ClosedRoundedLineSegments2D:
    """
    Rounds the corners of the hull, then offsets it outward so that the components fit inside.

    The same corner radius for all the floors keeps the inner contour of a floor inside the one of the floor below.
    """
    radius = {i: CORNER_RADIUS for i in range(len(polygon.points))}
    rounded = primitives2d.ClosedRoundedLineSegments2D(polygon.points, radius, adapt_radius=True)
    return rounded.offset(CORNER_RADIUS)


def extrusion(z: float, outer_contour, inner_contours, length: float, name: str) -> primitives3d.ExtrudedProfile:
    """Extrusion along Z of a profile sketched in the horizontal plane at height z."""
    frame = d3d.Frame3D(d3d.Point3D(0, 0, z), d3d.X3D, d3d.Y3D, d3d.Z3D)
    return primitives3d.ExtrudedProfile(frame, outer_contour, inner_contours, length, alpha=ALPHA, name=name)


components = [random_component(k) for k in range(N_COMPONENTS)]
heights = sorted(component.height for component in components)

# The belt lies on the lowest component, the lid starts above it.
belt_z = heights[0]
lid_z = belt_z + 2 * BELT_THICKNESS

# Floors of the lid, as (footprint, ceiling height): the first floor contains all the components that go through the
# belt, and a new floor starts when the components taller than a height have a footprint small enough compared to the
# current floor.
floors = []
floor_z = lid_z
footprint = convex_hull([component for component in components if component.height > belt_z])
if footprint is None:
    floors.append((convex_hull(components), lid_z + MINIMUM_FLOOR_HEIGHT))
else:
    for height in heights:
        if height <= floor_z + MINIMUM_FLOOR_HEIGHT:
            continue
        next_footprint = convex_hull([component for component in components if component.height > height])
        if next_footprint is None:
            break
        if next_footprint.area() < FLOOR_AREA_RATIO * footprint.area():
            floors.append((footprint, height))
            floor_z, footprint = height, next_footprint
    floors.append((footprint, max(heights[-1], floor_z + MINIMUM_FLOOR_HEIGHT)))

# Base: bottom plate, sides and lower half of the belt with the screw holes
inner_contour = inner_contour_of(convex_hull(components))
outer_contour = inner_contour.offset(THICKNESS)
bottom = extrusion(-THICKNESS, outer_contour, [], THICKNESS, "bottom")
sides = extrusion(0.0, outer_contour, [inner_contour], belt_z, "sides")

screw_holes_line = inner_contour.offset(BELT_THICKNESS + SCREW_HOLES_CLEARANCE + 0.5 * SCREW_HOLES_DIAMETER)
screw_holes_length = screw_holes_line.length()
screw_holes = []
for i in range(N_SCREWS):
    point = screw_holes_line.point_at_abscissa(i * screw_holes_length / N_SCREWS)
    circle = curves.Circle2D(d3d.Frame2D(point, d3d.X2D, d3d.Y2D), 0.5 * SCREW_HOLES_DIAMETER)
    screw_holes.append(wires.Contour2D([edges.FullArc2D.from_curve(circle)]))

belt_outer_contour = inner_contour.offset(2 * SCREW_HOLES_CLEARANCE + SCREW_HOLES_DIAMETER + BELT_THICKNESS)
belt = extrusion(belt_z, belt_outer_contour, [inner_contour] + screw_holes, BELT_THICKNESS, "belt")

# Lid: upper half of the belt, then the sides and the rooftop of each floor
floor_inner_contours = [inner_contour_of(footprint) for footprint, _ in floors]
belt_top = extrusion(
    belt_z + BELT_THICKNESS, belt_outer_contour, [floor_inner_contours[0]] + screw_holes, BELT_THICKNESS, "belt top"
)
floor_primitives = []
floor_z = lid_z
for i, ((_, ceiling_z), floor_inner_contour) in enumerate(zip(floors, floor_inner_contours)):
    floor_outer_contour = floor_inner_contour.offset(THICKNESS)
    floor_sides = extrusion(floor_z, floor_outer_contour, [floor_inner_contour], ceiling_z - floor_z, f"floor {i + 1}")
    # The rooftop is open on the next floor, if any
    rooftop_holes = floor_inner_contours[i + 1 : i + 2]
    rooftop = extrusion(ceiling_z, floor_outer_contour, rooftop_holes, THICKNESS, f"rooftop {i + 1}")
    floor_primitives.append([floor_sides, rooftop])
    floor_z = ceiling_z

# Steps reveal the components, then the bottom, the sides and the belt, the top of the belt, and the floors one by one
groups = [[component.solid for component in components], [bottom], [sides, belt], [belt_top]] + floor_primitives
primitives = [primitive for group in groups for primitive in group]
away_frame = d3d.Frame3D(d3d.Point3D(100, 100, 100), d3d.X3D, d3d.Y3D, d3d.Z3D)
steps = []
n_shown = 0
for group in groups:
    n_shown += len(group)
    steps.append([d3d.OXYZ] * n_shown + [away_frame] * (len(primitives) - n_shown))

model = core.MovingVolumeModel(primitives, steps, name="Random casing")
model.babylonjs()
