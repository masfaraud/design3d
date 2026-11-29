"""
Bogies: wheelsets, frame, primary and secondary suspensions, brake discs and traction motors.

The bogie frame is centered on the bogie pivot, on the top of the rails: X along the train, Y to the left, Z upwards.

The bogie is designed from the assembly point of view: its interior (bearings, dampers, brake calipers...) is not
detailed, but the volume it occupies, the height and the lateral span of its carbody support (the top of the air
springs), and its mass are what the architecture needs.

Detail levels:

- functional: sizing of the support height and of the occupied volume, shown as a box;
- coarse and detailed (not refined yet): wheels with their standard running profile, side frames shaped as inverted
  moustaches, cross beam, springs, discs, motors, and the fairings covering the upper part of the wheels.
"""

import math
from dataclasses import dataclass

import design3d as d3d
from design3d.primitives2d import ClosedRoundedLineSegments2D
from design3d.primitives3d import Cylinder, ExtrudedProfile, RevolvedProfile
from design3d.wires import ClosedPolygon2D

from .architecture import DesignIssue, DetailLevel, SystemAllocation, SystemDesign
from .base import Box, Part, SubAssembly, Tube, frame

STEEL = (0.35, 0.36, 0.38)
WHEEL_COLOR = (0.55, 0.55, 0.57)
RUBBER = (0.1, 0.1, 0.1)
SPRING_COLOR = (0.85, 0.65, 0.1)
MOTOR_COLOR = (0.15, 0.3, 0.55)
DISC_COLOR = (0.7, 0.45, 0.3)


@dataclass
class BogieParameters:
    """
    Sizing parameters of a bogie, the default values are those of a trailer bogie of a high-speed train.

    :param wheel_contact_span: lateral distance between the contact points of the wheels (about 1500 mm on a standard
        gauge track of 1435 mm).
    :param frame_top_above_axle: height of the top of the frame above the axle (primary suspension and frame).
    :param air_spring_travel: vertical travel kept above the air springs, up to the carbody support.
    """

    wheel_diameter: float = 0.92
    wheelbase: float = 3.0
    wheel_contact_span: float = 1.5
    wheel_width: float = 0.135
    axle_diameter: float = 0.2
    frame_side_span: float = 2.0
    side_beam_width: float = 0.22
    side_beam_height: float = 0.28
    frame_top_above_axle: float = 0.3
    air_spring_diameter: float = 0.6
    air_spring_height: float = 0.3
    air_spring_span: float = 2.0
    air_spring_travel: float = 0.04
    fairing_half_width: float = 1.36
    fairing_half_length: float = 1.95
    brake_discs_per_axle: int = 4
    brake_disc_diameter: float = 0.64
    motorized: bool = False
    motor_diameter: float = 0.55
    motor_length: float = 0.65
    # Masses, in kg
    wheelset_mass: float = 1400.0
    frame_mass: float = 2000.0
    motor_mass: float = 1300.0
    equipment_mass: float = 900.0
    fairing_mass: float = 120.0


class Wheelset(SubAssembly):
    """Axle, two wheels and the brake discs, centered on the axle, which is along Y."""

    def __init__(self, parameters: BogieParameters, level: DetailLevel, name: str = "Wheelset"):
        super().__init__(name)
        self.parameters = parameters
        self.wheel = Wheel(parameters.wheel_diameter, parameters.wheel_width, level)
        self.axle = Tube(
            (0, -0.5 * parameters.frame_side_span, 0),
            (0, 0.5 * parameters.frame_side_span, 0),
            parameters.axle_diameter,
            color=STEEL,
            name="Axle",
        )
        self.disc = BrakeDisc(parameters.brake_disc_diameter)

    def children(self):
        parameters = self.parameters
        children = [(self.axle, d3d.OXYZ)]
        for side in (-1, 1):
            y = side * 0.5 * parameters.wheel_contact_span
            # The wheel is drawn with its outer side towards +Y, it is turned for the right-hand side
            children.append(
                (
                    self.wheel,
                    frame(0, y, 0) if side > 0 else d3d.Frame3D(d3d.Point3D(0, y, 0), -d3d.X3D, -d3d.Y3D, d3d.Z3D),
                )
            )
        number_discs = parameters.brake_discs_per_axle
        spacing = 0.6 * parameters.wheel_contact_span / max(number_discs, 1)
        for i in range(number_discs):
            children.append((self.disc, frame(0, (i - 0.5 * (number_discs - 1)) * spacing, 0)))
        return children


# Running profile of the wheels: (lateral distance from the rolling circle, positive towards the flange, height
# above the rolling circle), in mm. The flange is the one of the EN 13715 S1002 profile (height 28 mm, thickness
# 32.5 mm, qR 10.8 mm), from the coordinates of the CONTACT benchmark file MBench_S1002_v3.prw; the rolling surface is the cone
# at 1/40 of the SNCF GV 1/40 profile of the TGVs, with a 15 % slope and a chamfer towards the outer face
WHEEL_PROFILE = [
    (69.61, 13.486),
    (66.51, 20.955),
    (60.32, 26.758),
    (54.89, 28.0),
    (48.31, 26.008),
    (42.13, 20.234),
    (38.66, 12.639),
    (34.01, 6.043),
    (26.52, 2.87),
    (18.07, 1.2),
    (10.0, 0.25),
    (0.0, 0.0),
    (-50.0, -1.25),
    (-60.0, -2.75),
    (-65.0, -7.75),
]
# Inner face of the wheel, 70 mm from the rolling circle, and outer face
WHEEL_INNER_FACE = 70.0
WHEEL_OUTER_FACE = -65.0


class Wheel(Part):
    """
    Monobloc wheel, its rolling circle centered on the local origin, its outer side towards +Y. The rolling circles
    of a wheelset are 1500 mm apart, the inner faces 1360 mm apart.
    """

    color = WHEEL_COLOR

    def __init__(self, diameter: float, width: float, level: DetailLevel, name: str = "Wheel"):
        super().__init__(name)
        self.diameter = diameter
        self.width = width
        self.level = level

    def section(self) -> list[tuple[float, float]]:
        """(y, radius) points of the half section: running profile, rim, web and hub."""
        radius = 0.5 * self.diameter
        inner, outer = -WHEEL_INNER_FACE / 1000, -WHEEL_OUTER_FACE / 1000
        rim = radius - 0.07
        points = [(inner, rim), (inner, radius + WHEEL_PROFILE[0][1] / 1000)]
        points += [(-y / 1000, radius + z / 1000) for y, z in WHEEL_PROFILE]
        # Rim, then the web and the hub around the axle, from the outer side back to the inner side
        points += [
            (outer, rim),
            (0.015, rim),
            (0.015, 0.17),
            (0.07, 0.17),
            (0.07, 0.1),
            (-0.09, 0.1),
            (-0.09, 0.17),
            (-0.015, 0.17),
            (-0.015, rim),
        ]
        return points

    def geometry(self):
        section = ClosedPolygon2D([d3d.Point2D(y, r) for y, r in self.section()])
        # The section is drawn in the (Y, Z) plane, and revolved around the Y axis
        sketch_frame = d3d.Frame3D(d3d.O3D, d3d.Y3D, d3d.Z3D, d3d.X3D)
        return RevolvedProfile(sketch_frame, section, d3d.O3D, d3d.Y3D, name=self.name)


class BrakeDisc(Part):
    """Axle-mounted brake disc, centered on the axle (along Y)."""

    color = DISC_COLOR

    def __init__(self, diameter: float, thickness: float = 0.045, name: str = "Brake disc"):
        super().__init__(name)
        self.diameter = diameter
        self.thickness = thickness

    def geometry(self):
        return Cylinder(d3d.Frame3D(d3d.O3D, d3d.X3D, d3d.Z3D, -d3d.Y3D), 0.5 * self.diameter, self.thickness)


def smooth_curve(points: list[tuple[float, float]], samples: int = 6) -> list[tuple[float, float]]:
    """Catmull-Rom curve through points, sampled between each pair of points (the last point included)."""
    extended = [points[0], *points, points[-1]]
    curve = []
    for i in range(1, len(extended) - 2):
        p0, p1, p2, p3 = extended[i - 1 : i + 3]
        for k in range(samples):
            t = k / samples
            curve.append(
                tuple(
                    0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3)
                    for a, b, c, d in zip(p0, p1, p2, p3)
                )
            )
    curve.append(points[-1])
    return curve


class SideFrame(Part):
    """
    Side beam of the bogie frame, along X, centered on the bogie pivot, heights relative to the axles.

    Its side view is an inverted moustache: deep and low in the middle, where it carries the air spring and the
    bending moment is the largest, arched over the axleboxes, and tapering down to its tips.
    """

    color = STEEL

    def __init__(self, parameters: BogieParameters, level: DetailLevel, name: str = "Side frame"):
        super().__init__(name)
        self.parameters = parameters
        self.level = level

    @property
    def half_length(self):
        return 0.5 * self.parameters.wheelbase + 0.35

    def edges(self) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
        """Top and bottom edges, from the front tip to the rear tip."""
        parameters = self.parameters
        tip = self.half_length
        axle = 0.5 * parameters.wheelbase
        top = parameters.frame_top_above_axle
        # (x, top, bottom) of the half beam, from the front tip to the middle
        stations = [
            (-tip, top - 0.1, top - 0.26),
            (-axle, top + 0.06, top - 0.2),
            (-0.5, top, top - 0.4),
            (0.0, top, top - 0.4),
        ]
        stations += [(-x, z_top, z_bottom) for x, z_top, z_bottom in reversed(stations[:-1])]
        top_edge = smooth_curve([(x, z) for x, z, _ in stations])
        bottom_edge = smooth_curve([(x, z) for x, _, z in stations])
        return top_edge, bottom_edge

    def geometry(self):
        top_edge, bottom_edge = self.edges()
        # The outline goes along the bottom edge, then back along the top edge
        profile = ClosedPolygon2D([d3d.Point2D(*point) for point in bottom_edge + top_edge[::-1]])
        # Side view in the (X, Z) plane, extruded symmetrically across Y
        sketch_frame = d3d.Frame3D(d3d.O3D, d3d.X3D, d3d.Z3D, -d3d.Y3D)
        return ExtrudedProfile(sketch_frame, profile, [], self.parameters.side_beam_width, symmetric=True)


class BogieFairing(Part):
    """
    Fairing on a side of the bogie, outside the wheels, covering their upper part to reduce the aerodynamic drag
    and the noise. Centered on the bogie pivot, its top under the carbody support.
    """

    # Same color as the bodies
    color = (0.87, 0.88, 0.9)

    def __init__(
        self, half_length: float, bottom: float, top: float, thickness: float = 0.02, name: str = "Bogie fairing"
    ):
        super().__init__(name)
        self.half_length = half_length
        self.bottom = bottom
        self.top = top
        self.thickness = thickness

    def geometry(self):
        points = [
            (-self.half_length, self.bottom),
            (self.half_length, self.bottom),
            (self.half_length, self.top),
            (-self.half_length, self.top),
        ]
        profile = ClosedRoundedLineSegments2D([d3d.Point2D(*point) for point in points], {0: 0.2, 1: 0.2})
        sketch_frame = d3d.Frame3D(d3d.O3D, d3d.X3D, d3d.Z3D, -d3d.Y3D)
        return ExtrudedProfile(sketch_frame, profile, [], self.thickness, symmetric=True, name=self.name)


class Bogie(SystemDesign, SubAssembly):
    """
    Bogie designed in its envelope: its support height and lateral span must match the carbody support interface.

    :param support_interface: name of the interface with the carbody in the allocation.
    """

    def __init__(
        self,
        parameters: BogieParameters,
        allocation: SystemAllocation,
        level: DetailLevel,
        support_interface: str,
        name: str = "Bogie",
    ):
        SubAssembly.__init__(self, name)
        SystemDesign.__init__(self, allocation, level)
        self.system_name = name
        self.parameters = parameters
        self.support_interface = support_interface

    # Functional level: sizing

    @property
    def axle_height(self) -> float:
        return 0.5 * self.parameters.wheel_diameter

    @property
    def frame_top(self) -> float:
        return self.axle_height + self.parameters.frame_top_above_axle

    @property
    def required_support_height(self) -> float:
        """Height of the carbody support: frame, air springs and their vertical travel."""
        parameters = self.parameters
        return self.frame_top + parameters.air_spring_height + parameters.air_spring_travel

    def occupied_bounds(self):
        parameters = self.parameters
        half_length = max(0.5 * (parameters.wheelbase + parameters.wheel_diameter), parameters.fairing_half_length)
        half_width = max(
            0.5 * (parameters.frame_side_span + parameters.side_beam_width),
            0.5 * (parameters.air_spring_span + parameters.air_spring_diameter),
            parameters.fairing_half_width + 0.01,
        )
        height = self.frame_top + parameters.air_spring_height
        return (-half_length, -half_width, 0.0), (half_length, half_width, height)

    def mass(self) -> float:
        parameters = self.parameters
        mass = (
            2 * parameters.wheelset_mass + parameters.frame_mass + parameters.equipment_mass + parameters.fairing_mass
        )
        if parameters.motorized:
            mass += 2 * parameters.motor_mass
        return mass

    def design_issues(self):
        interface = self.allocation.interfaces[self.support_interface]
        issues = []
        allocated_height = interface.values["height"]
        if self.required_support_height > allocated_height + 1e-6:
            issues.append(
                DesignIssue(self.system_name, interface.name, "height", self.required_support_height, allocated_height)
            )
        allocated_span = interface.values["span"]
        if not math.isclose(self.parameters.air_spring_span, allocated_span, abs_tol=1e-3):
            issues.append(
                DesignIssue(self.system_name, interface.name, "span", self.parameters.air_spring_span, allocated_span)
            )
        return issues

    # Geometry

    def children(self):
        if self.level == DetailLevel.FUNCTIONAL:
            minimum, maximum = self.occupied_bounds()
            return [(Box(minimum, maximum, color=STEEL, alpha=0.5, name=f"{self.name} volume"), d3d.OXYZ)]
        parameters = self.parameters
        half_wheelbase = 0.5 * parameters.wheelbase
        z_axle = self.axle_height
        wheelset = Wheelset(parameters, self.level)
        side_frame = SideFrame(parameters, self.level)
        cross_beam_width = parameters.frame_side_span - parameters.side_beam_width
        z_cross_beam = self.frame_top - parameters.side_beam_height - 0.06
        cross_beam = Box.centered(0.45, cross_beam_width, 0.22, color=STEEL, name="Cross beam")
        primary_spring = Tube((0, 0, 0), (0, 0, 0.18), 0.2, color=SPRING_COLOR, name="Primary spring")
        air_spring = Tube(
            (0, 0, 0),
            (0, 0, parameters.air_spring_height),
            parameters.air_spring_diameter,
            color=RUBBER,
            name="Air spring",
        )
        children = []
        for x in (-half_wheelbase, half_wheelbase):
            children.append((wheelset, frame(x, 0, z_axle)))
        for side in (-1, 1):
            y_frame = side * 0.5 * parameters.frame_side_span
            children.append((side_frame, frame(0, y_frame, z_axle)))
            for x in (-half_wheelbase, half_wheelbase):
                children.append((primary_spring, frame(x, y_frame, z_axle + 0.1)))
            children.append((air_spring, frame(0, side * 0.5 * parameters.air_spring_span, self.frame_top)))
        children.append((cross_beam, frame(0, 0, z_cross_beam)))
        # Fairings, from the axle height up to just under the carbody support
        support = self.allocation.interfaces[self.support_interface].values["height"]
        fairing = BogieFairing(parameters.fairing_half_length, z_axle - 0.05, support - 0.04)
        for side in (-1, 1):
            children.append((fairing, frame(0, side * parameters.fairing_half_width)))
        if parameters.motorized:
            motor = Tube(
                (0, -0.5 * parameters.motor_length, 0),
                (0, 0.5 * parameters.motor_length, 0),
                parameters.motor_diameter,
                color=MOTOR_COLOR,
                name="Traction motor",
            )
            for side in (-1, 1):
                x = side * (half_wheelbase - 0.5 * parameters.wheel_diameter - 0.5 * parameters.motor_diameter - 0.03)
                children.append((motor, frame(x, 0.0, z_axle + 0.05)))
        return children
