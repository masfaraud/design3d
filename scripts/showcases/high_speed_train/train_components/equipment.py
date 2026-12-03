"""
Equipment systems, designed from the assembly point of view: their sizes come from a functional sizing (power,
energy, passage...) and their interior is not detailed.

Detail levels:

- functional: the box required by the sizing;
- coarse: main blocks (casing, cabinets, arms, bellows...);
- detailed: not developed for these systems, it falls back to the coarse level.
"""

import math
from dataclasses import dataclass

import design3d as d3d
from design3d.primitives2d import ClosedRoundedLineSegments2D
from design3d.primitives3d import ExtrudedProfile

from .architecture import DesignIssue, DetailLevel, SystemAllocation, SystemDesign
from .base import Box, Part, SubAssembly, Tube, frame
from .carbody import (
    GLASS,
    GLASS_ALPHA,
    SIDE_VIEW_FRAME,
    SectionExtrusion,
    offset_polygon,
    polygon,
    rectangle_points,
    rounded_rectangle,
)

CASING = (0.55, 0.58, 0.6)
DARK = (0.2, 0.2, 0.22)
TRANSFORMER_COLOR = (0.25, 0.35, 0.25)
CABINET_COLOR = (0.75, 0.72, 0.6)
MOTOR_CABINET = (0.3, 0.4, 0.6)
COPPER = (0.72, 0.45, 0.2)
BELLOWS = (0.12, 0.12, 0.13)
BATTERY_COLOR = (0.2, 0.45, 0.35)


class SizedSystem(SystemDesign, SubAssembly):
    """
    System sized as a box: its local frame has its origin at the center of the bottom face of the box.

    The subclasses give the sizes from their sizing, and the blocks shown at the coarse level.
    """

    color = CASING

    def __init__(self, allocation: SystemAllocation, level: DetailLevel, name: str):
        SubAssembly.__init__(self, name)
        SystemDesign.__init__(self, allocation, level)
        self.system_name = name

    @property
    def sizes(self) -> tuple[float, float, float]:
        raise NotImplementedError

    def occupied_bounds(self):
        length, width, height = self.sizes
        return (-0.5 * length, -0.5 * width, 0.0), (0.5 * length, 0.5 * width, height)

    def coarse_blocks(self):
        minimum, maximum = self.occupied_bounds()
        return [(Box(minimum, maximum, color=self.color, name=f"{self.name} casing"), d3d.OXYZ)]

    def children(self):
        if self.level == DetailLevel.FUNCTIONAL:
            minimum, maximum = self.occupied_bounds()
            return [(Box(minimum, maximum, color=self.color, alpha=0.5, name=f"{self.name} volume"), d3d.OXYZ)]
        return self.coarse_blocks()


class HvacUnit(SizedSystem):
    """
    Air conditioning unit of a trailer, in the technical space over a bogie: its volume and its mass come from the
    heat balance of the trailer (see comfort.py), it takes the length of the space, as flat as possible. Its height
    includes the air ducts.

    When the allocation has a "Platform" interface, the floor over the unit can be lowered: the unit reports the
    height left above it, as long as the floor can go down.
    """

    color = (0.6, 0.65, 0.7)
    # Height left above the unit beyond which the floor over it can go down
    height_tolerance = 0.01

    def __init__(self, load, allocation, level, name="HVAC unit"):
        super().__init__(allocation, level, name)
        self.load = load

    @property
    def sizes(self):
        return self.load.unit_sizes(self.allocation.envelope.sizes[0])

    def mass(self):
        return self.load.unit_mass

    def design_issues(self):
        platform = self.allocation.interfaces.get("Platform")
        if platform is None:
            return []
        envelope = self.allocation.envelope
        margin = envelope.maximum[2] - (self.allocation.placement.origin.z + self.sizes[2])
        if min(margin, platform.values["lowering left"]) > self.height_tolerance:
            return [DesignIssue(self.system_name, platform.name, "height left above", 0.0, margin)]
        return []

    def coarse_blocks(self):
        length, width, height = self.sizes
        casing = Box(
            (-0.5 * length, -0.5 * width, 0.0),
            (0.2 * length, 0.5 * width, height),
            color=self.color,
            name="Evaporator casing",
        )
        compressor = Box(
            (0.2 * length, -0.35 * width, 0.0),
            (0.5 * length, 0.35 * width, 0.75 * height),
            color=DARK,
            name="Compressor block",
        )
        fan = Tube(
            (0.0, -0.3 * width, 0.5 * height), (0.0, 0.3 * width, 0.5 * height), 0.8 * height, color=DARK, name="Fan"
        )
        return [(casing, d3d.OXYZ), (compressor, d3d.OXYZ), (fan, frame(-0.2 * length))]


@dataclass
class TransformerParameters:
    """
    Main transformer of a power car, under the body: its section is standard, its length comes from its rating.

    :param specific_volume: active volume per MVA of rating.
    """

    rated_power: float = 4.3
    width: float = 2.1
    height: float = 0.72
    specific_volume: float = 1.4
    specific_mass: float = 2000.0

    @property
    def length(self) -> float:
        return self.rated_power * self.specific_volume / (self.width * self.height)


class MainTransformer(SizedSystem):
    color = TRANSFORMER_COLOR

    def __init__(self, parameters: TransformerParameters, allocation, level, name="Main transformer"):
        super().__init__(allocation, level, name)
        self.parameters = parameters

    @property
    def sizes(self):
        return self.parameters.length, self.parameters.width, self.parameters.height

    def mass(self):
        return self.parameters.rated_power * self.parameters.specific_mass

    def coarse_blocks(self):
        length, width, height = self.sizes
        tank = Box(
            (-0.5 * length + 0.4, -0.5 * width, 0.0),
            (0.5 * length - 0.4, 0.5 * width, height),
            color=self.color,
            name="Tank",
        )
        cooler = Box.centered(0.38, 0.8 * width, 0.8 * height, color=DARK, name="Oil cooler")
        return [
            (tank, d3d.OXYZ),
            (cooler, frame(-0.5 * length + 0.2, 0, 0.5 * height)),
            (cooler, frame(0.5 * length - 0.2, 0, 0.5 * height)),
        ]


@dataclass
class TractionEquipmentParameters:
    """
    Cabinets of the machine room, along both sides of the central corridor: their height, the gap between them, and
    their clearance under the sloping sides of the roof, along which their upper outer edge is chamfered.

    The cooling units and the blowers of the motors take the outside air in through grilles on the body sides, facing
    them, sized for the given air velocity across their area, low enough for the louvres to separate rain and snow. The
    grilles have the same height, centered on the band of the vertical body side above the floor: the height needed
    by the grille that spans its cabinet with the given margin at its ends, the others being shorter.

    :param grille_air_velocity: air velocity across the area of a grille, in m/s.
    :param grille_margin: margin between a grille and the ends of its cabinet, and between the grille and the floor or
        the top of the vertical body side.
    """

    cabinet_height: float = 2.25
    cabinet_gap: float = 0.1
    roof_clearance: float = 0.05
    grille_air_velocity: float = 2.5
    grille_margin: float = 0.1


class TractionEquipment(SystemDesign, SubAssembly):
    """
    Cabinets of the machine room, whose lengths and masses come from the electrical design of the traction chain.
    Local frame: origin at the front of the machine room, on its floor, on the axis.

    :param rows: (name, length) of the cabinets on the left-hand side, then on the right-hand side.
    :param cabinets_mass: total mass of the cabinets, in kg.
    :param airflows: outside airflow taken in by a cabinet, in m³/s, by name of the cabinets cooled by the outside air.
    :param roof_side: (y, z) points of the inner line of a sloping side of the roof, from the top of the vertical body
        side to the inner face of the roof, z above the floor of the machine room.
    """

    def __init__(
        self,
        parameters: TractionEquipmentParameters,
        rows: list[list[tuple[str, float]]],
        cabinets_mass: float,
        cabinet_width: float,
        corridor_width: float,
        airflows: dict[str, float],
        roof_side: tuple[tuple[float, float], tuple[float, float]],
        allocation: SystemAllocation,
        level: DetailLevel,
        name: str = "Traction equipment",
    ):
        SubAssembly.__init__(self, name)
        SystemDesign.__init__(self, allocation, level)
        self.system_name = name
        self.parameters = parameters
        self.cabinet_rows = rows
        self.cabinets_mass = cabinets_mass
        self.cabinet_width = cabinet_width
        self.corridor_width = corridor_width
        self.airflows = airflows
        self.roof_side = roof_side

    def rows(self) -> list[list[tuple[str, float]]]:
        return self.cabinet_rows

    def row_length(self, row) -> float:
        return sum(length for _, length in row) + self.parameters.cabinet_gap * (len(row) - 1)

    def cabinets(self) -> list[tuple[str, int, float, float]]:
        """(name, side, x start, length) of the cabinets, side 1 on the left-hand side and -1 on the right-hand side."""
        cabinets = []
        for side, row in zip((1, -1), self.rows()):
            x = 0.0
            for name, length in row:
                cabinets.append((name, side, x, length))
                x += length + self.parameters.cabinet_gap
        return cabinets

    @property
    def side_height(self) -> float:
        """Height of the vertical body side above the floor, where the grilles are."""
        return self.roof_side[0][1]

    def chamfer_height(self, y: float) -> float:
        """Height above the floor of the chamfer of the cabinets at a distance y from the axis: under the roof side."""
        (y1, z1), (y2, z2) = self.roof_side
        slope = (z2 - z1) / (y2 - y1)
        return z1 + (y - y1) * slope - self.parameters.roof_clearance * math.sqrt(1 + slope**2)

    def cabinet_section(self) -> list[tuple[float, float]]:
        """(y, z) points of the cross section of a cabinet on the left-hand side, its upper outer edge chamfered."""
        height = self.parameters.cabinet_height
        y_inner = 0.5 * self.corridor_width
        y_outer = y_inner + self.cabinet_width
        z_outer = self.chamfer_height(y_outer)
        if z_outer >= height:
            return rectangle_points(y_inner, y_outer, 0.0, height)
        (y1, z1), (y2, z2) = self.roof_side
        # Where the chamfer meets the top of the cabinet
        y_top = y_outer + (height - z_outer) * (y2 - y1) / (z2 - z1)
        return [(y_inner, 0.0), (y_outer, 0.0), (y_outer, z_outer), (y_top, height), (y_inner, height)]

    def grille_area(self, name: str) -> float:
        """Area of the grille of a cabinet cooled by the outside air, in m²."""
        return self.airflows[name] / self.parameters.grille_air_velocity

    @property
    def grille_height(self) -> float:
        """
        Height of the grilles, the same for all of them so that their edges are aligned: the height of the grille
        that needs the most, spanning its cabinet.
        """
        margin = self.parameters.grille_margin
        lengths = {name: length for name, _, _, length in self.cabinets()}
        return max(self.grille_area(name) / (lengths[name] - 2 * margin) for name in self.airflows)

    def grille(self, name: str) -> tuple[float, float, float]:
        """
        (length, height, z of the center above the floor) of the grille of a cabinet cooled by the outside air: at
        the height of the grilles, its length gives the area required by the airflow.
        """
        height = self.grille_height
        return self.grille_area(name) / height, height, 0.5 * self.side_height

    def design_issues(self):
        issues = []
        available = self.side_height - 2 * self.parameters.grille_margin
        if self.grille_height > available + 1e-9:
            issues.append(
                DesignIssue(self.system_name, "body side", "height of the grilles", self.grille_height, available)
            )
        # The chamfer must leave the top of the cabinets on the side of the corridor
        corridor_height = self.chamfer_height(0.5 * self.corridor_width)
        if self.parameters.cabinet_height > corridor_height + 1e-9:
            issues.append(
                DesignIssue(self.system_name, "roof", "cabinet height", self.parameters.cabinet_height, corridor_height)
            )
        return issues

    def report(self) -> list[str]:
        parameters = self.parameters
        rows = ", ".join(f"{self.row_length(row):.2f}" for row in self.rows())
        lines = [
            f"Cabinets {parameters.cabinet_height * 1000:.0f} mm high, chamfered under the roof sides, rows of {rows} m"
            f" in a machine room of {self.allocation.envelope.sizes[0]:.2f} m"
        ]
        for name, airflow in self.airflows.items():
            length, height, z = self.grille(name)
            lines.append(
                f"{name}: airflow {airflow:.2f} m³/s, grille of {self.grille_area(name):.2f} m² at"
                f" {parameters.grille_air_velocity:.1f} m/s: {length * 1000:.0f} × {height * 1000:.0f} mm on the body"
                f" side, from {(z - 0.5 * height) * 1000:.0f} to {(z + 0.5 * height) * 1000:.0f} mm above the floor"
            )
        return lines

    def occupied_bounds(self):
        length = max(self.row_length(row) for row in self.rows())
        half_width = 0.5 * self.corridor_width + self.cabinet_width
        return (0.0, -half_width, 0.0), (length, half_width, self.parameters.cabinet_height)

    def mass(self):
        return self.cabinets_mass

    def children(self):
        if self.level == DetailLevel.FUNCTIONAL:
            minimum, maximum = self.occupied_bounds()
            return [(Box(minimum, maximum, color=CABINET_COLOR, alpha=0.5, name="Cabinets volume"), d3d.OXYZ)]
        children = []
        section = self.cabinet_section()
        sections = {1: polygon(section), -1: polygon([(-y, z) for y, z in reversed(section)])}
        for name, side, x, length in self.cabinets():
            color = MOTOR_CABINET if name == "Traction converter" else CABINET_COLOR
            cabinet = SectionExtrusion(sections[side], [], length, color=color, name=name)
            children.append((cabinet, frame(x)))
        return children


@dataclass
class PantographParameters:
    """
    Single arm pantograph (as the Faiveley CX of the TGVs), on insulators on the roof.

    The lower arm pivots on the base frame, the upper arm on the knee, and the pan head stays nearly above the base
    while the arms open: the pantograph is parametrized by the height of its pan head.

    :param head_offset: position of the pan head along X from the pivot of the lower arm: the arms are flat when the
        pantograph is lowered.
    :param strips_height: height of the top of the contact strips above the pivot of the pan head.
    """

    base_length: float = 1.9
    base_width: float = 0.9
    insulator_height: float = 0.12
    base_height: float = 0.05
    lower_arm_length: float = 1.6
    upper_arm_length: float = 1.75
    lowered_head_height: float = 0.05
    strips_height: float = 0.08
    head_width: float = 1.95
    strips_length: float = 1.2
    strips_spacing: float = 0.3
    mass: float = 280.0

    @property
    def pivot_height(self) -> float:
        """Height of the pivot of the lower arm above the roof."""
        return self.insulator_height + self.base_height + 0.03

    @property
    def head_offset(self) -> float:
        return self.upper_arm_length - self.lower_arm_length

    @property
    def max_head_height(self) -> float:
        """Height of the pan head above the pivot of the lower arm, arms nearly aligned."""
        return 0.98 * math.sqrt((self.lower_arm_length + self.upper_arm_length) ** 2 - self.head_offset**2)


class Pantograph(SystemDesign, SubAssembly):
    """
    Pantograph. Local frame: origin on the roof, under the middle of the base frame. Lowered by default; deployed
    to a working height, its pan head touches the contact wire.

    :param working_height: height of the top of the contact strips above the roof, None when lowered.
    """

    def __init__(
        self,
        parameters: PantographParameters,
        allocation: SystemAllocation,
        level: DetailLevel,
        working_height: float = None,
        name: str = "Pantograph",
    ):
        SubAssembly.__init__(self, name)
        SystemDesign.__init__(self, allocation, level)
        self.system_name = name
        self.parameters = parameters
        self.working_height = working_height

    def deployed(self, working_height: float) -> "Pantograph":
        """The same pantograph, raised so that the top of its contact strips is at a working height above the roof."""
        return Pantograph(self.parameters, self.allocation, self.level, working_height, name=f"{self.name} raised")

    @property
    def pivot(self) -> tuple[float, float]:
        """(x, z) of the pivot of the lower arm, at the rear of the base frame."""
        return 0.5 * self.parameters.base_length - 0.2, self.parameters.pivot_height

    @property
    def head_height(self) -> float:
        """Height of the pivot of the pan head above the pivot of the lower arm."""
        parameters = self.parameters
        if self.working_height is None:
            return parameters.lowered_head_height
        return self.working_height - parameters.strips_height - parameters.pivot_height

    def joints(self) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float]]:
        """(x, z) of the pivot of the lower arm, of the knee and of the pan head: intersection of two circles."""
        parameters = self.parameters
        pivot_x, pivot_z = self.pivot
        head = (pivot_x + parameters.head_offset, pivot_z + self.head_height)
        lower, upper = parameters.lower_arm_length, parameters.upper_arm_length
        dx, dz = head[0] - pivot_x, head[1] - pivot_z
        distance = math.hypot(dx, dz)
        along = (lower**2 - upper**2 + distance**2) / (2 * distance)
        across = math.sqrt(max(0.0, lower**2 - along**2))
        middle = (pivot_x + along * dx / distance, pivot_z + along * dz / distance)
        knees = [
            (middle[0] + sign * across * dz / distance, middle[1] - sign * across * dx / distance) for sign in (-1, 1)
        ]
        # The knee points forwards (towards -X), above the arms
        knee = min(knees, key=lambda point: point[0])
        return (pivot_x, pivot_z), knee, head

    def occupied_bounds(self):
        parameters = self.parameters
        _, knee, head = self.joints()
        half_length = 0.5 * parameters.base_length
        top = max(head[1] + parameters.strips_height, knee[1] + 0.05)
        return (
            (min(-half_length, knee[0] - 0.05), -0.5 * parameters.head_width, 0.0),
            (max(half_length, head[0] + 0.5 * parameters.strips_spacing + 0.05), 0.5 * parameters.head_width, top),
        )

    def mass(self):
        return self.parameters.mass

    def design_issues(self):
        """The contact wire must be within the reach of the arms."""
        if self.working_height is not None and self.head_height > self.parameters.max_head_height:
            return [
                DesignIssue(
                    self.system_name, "Contact wire", "head height", self.head_height, self.parameters.max_head_height
                )
            ]
        return []

    def envelope_issues(self):
        # Raised, the pantograph leaves its envelope on the roof: its working space is checked by its reach
        return [] if self.working_height is not None else super().envelope_issues()

    def children(self):
        parameters = self.parameters
        if self.level == DetailLevel.FUNCTIONAL:
            minimum, maximum = self.occupied_bounds()
            return [(Box(minimum, maximum, color=DARK, alpha=0.5, name="Pantograph volume"), d3d.OXYZ)]
        half_length, half_width = 0.5 * parameters.base_length, 0.5 * parameters.base_width
        light = (0.8, 0.8, 0.82)
        insulator = Tube(
            (0, 0, 0), (0, 0, parameters.insulator_height), 0.12, color=(0.65, 0.35, 0.25), name="Insulator"
        )
        children = [
            (insulator, frame(x, y))
            for x in (-half_length + 0.1, half_length - 0.1)
            for y in (-half_width + 0.1, half_width - 0.1)
        ]
        z_base = parameters.insulator_height
        children.append(
            (
                Box(
                    (-half_length, -half_width, z_base),
                    (half_length, half_width, z_base + parameters.base_height),
                    color=CASING,
                    name="Base frame",
                ),
                d3d.OXYZ,
            )
        )
        (pivot_x, pivot_z), (knee_x, knee_z), (head_x, head_z) = self.joints()
        # Arms: a single lower arm, an upper arm made of two tubes converging to the pan head
        children.append(
            (Tube((pivot_x, 0, pivot_z), (knee_x, 0, knee_z), 0.09, color=light, name="Lower arm"), d3d.OXYZ)
        )
        for y in (-0.06, 0.06):
            children.append(
                (Tube((knee_x, 0, knee_z), (head_x, y * 4, head_z), 0.04, color=light, name="Upper arm"), d3d.OXYZ)
            )
        # Coupling rod under the lower arm, keeping the upper arm geometry, and the air spring drive raising the arms
        children.append(
            (
                Tube(
                    (pivot_x + 0.08, 0.12, pivot_z - 0.03),
                    (knee_x + 0.12, 0.12, knee_z - 0.02),
                    0.025,
                    color=CASING,
                    name="Coupling rod",
                ),
                d3d.OXYZ,
            )
        )
        drive_end = (pivot_x + 0.25 * (knee_x - pivot_x), pivot_z + 0.25 * (knee_z - pivot_z))
        children.append(
            (
                Tube(
                    (pivot_x - 0.55, 0, z_base + parameters.base_height),
                    (drive_end[0], 0, drive_end[1]),
                    0.11,
                    color=DARK,
                    name="Air spring drive",
                ),
                d3d.OXYZ,
            )
        )
        # Pan head: two contact strips across the track with their horns, on a small suspension
        strip_z = head_z + parameters.strips_height - 0.015
        half_strip = 0.5 * parameters.strips_length
        half_head = 0.5 * parameters.head_width
        children.append(
            (
                Tube((head_x, 0, head_z), (head_x, 0, strip_z - 0.02), 0.05, color=CASING, name="Pan head suspension"),
                d3d.OXYZ,
            )
        )
        for dx in (-0.5 * parameters.strips_spacing, 0.5 * parameters.strips_spacing):
            x = head_x + dx
            children.append(
                (
                    Box(
                        (x - 0.025, -half_strip, strip_z - 0.015),
                        (x + 0.025, half_strip, strip_z + 0.015),
                        color=DARK,
                        name="Contact strip",
                    ),
                    d3d.OXYZ,
                )
            )
            for side in (-1, 1):
                children.append(
                    (
                        Tube(
                            (x, side * half_strip, strip_z),
                            (x, side * half_head, strip_z - 0.12),
                            0.03,
                            color=COPPER,
                            name="Horn",
                        ),
                        d3d.OXYZ,
                    )
                )
        children.append(
            (
                Box(
                    (head_x - 0.5 * parameters.strips_spacing, -0.25, strip_z - 0.04),
                    (head_x + 0.5 * parameters.strips_spacing, 0.25, strip_z - 0.02),
                    color=CASING,
                    name="Pan head frame",
                ),
                d3d.OXYZ,
            )
        )
        return children


@dataclass
class BatteryParameters:
    """Traction battery in the module between the power car and the end trailer, sized by its energy."""

    energy: float = 300.0
    specific_volume: float = 0.007
    width: float = 2.0
    height: float = 0.55
    specific_mass: float = 9.0

    @property
    def length(self) -> float:
        return self.energy * self.specific_volume / (self.width * self.height)


class TractionBattery(SizedSystem):
    color = BATTERY_COLOR

    def __init__(self, parameters: BatteryParameters, allocation, level, name="Traction battery"):
        super().__init__(allocation, level, name)
        self.parameters = parameters

    @property
    def sizes(self):
        return self.parameters.length, self.parameters.width, self.parameters.height

    def mass(self):
        return self.parameters.energy * self.parameters.specific_mass

    def coarse_blocks(self):
        length, width, height = self.sizes
        number_modules = 4
        module_length = (length - 0.05 * (number_modules - 1)) / number_modules
        module = Box(
            (0, -0.5 * width, 0), (module_length, 0.5 * width, height), color=self.color, name="Battery module"
        )
        return [(module, frame(-0.5 * length + i * (module_length + 0.05))) for i in range(number_modules)]


@dataclass
class DoorParameters:
    """
    Sliding plug door: closed, the leaf fills the opening of the body side, flush with it, with a clearance all
    around; to open, it moves out then slides along the body side. The opening and the threshold are interfaces with
    the carbody.
    """

    clearance: float = 0.006
    leaf_thickness: float = 0.05
    plug_stroke: float = 0.06
    mass: float = 180.0


class AccessDoor(SystemDesign, SubAssembly):
    """
    Access door. Local frame: origin at the center of the opening, on the threshold, on the outer face of the body
    side; Y outwards. The leaf slides towards +X.
    """

    def __init__(
        self, parameters: DoorParameters, allocation: SystemAllocation, level: DetailLevel, name: str = "Access door"
    ):
        SubAssembly.__init__(self, name)
        SystemDesign.__init__(self, allocation, level)
        self.system_name = name
        self.parameters = parameters
        opening = allocation.interfaces["Door opening"].values
        self.opening_width = opening["width"]
        self.opening_height = opening["height"]
        self.opening_corner_radius = opening["corner radius"]

    @property
    def leaf_size(self) -> tuple[float, float]:
        clearance = self.parameters.clearance
        return self.opening_width - 2 * clearance, self.opening_height - 2 * clearance

    def occupied_bounds(self):
        """Closed and open positions of the leaf."""
        leaf_width, _ = self.leaf_size
        parameters = self.parameters
        return (
            (-0.5 * leaf_width, -parameters.leaf_thickness, 0.0),
            (1.5 * leaf_width + 0.05, parameters.plug_stroke, self.opening_height),
        )

    def mass(self):
        return self.parameters.mass

    def children(self):
        leaf_width, leaf_height = self.leaf_size
        parameters = self.parameters
        thickness = parameters.leaf_thickness
        if self.level == DetailLevel.FUNCTIONAL:
            minimum, maximum = self.occupied_bounds()
            return [(Box(minimum, maximum, color=CASING, alpha=0.5, name="Door volume"), d3d.OXYZ)]
        # The leaf follows the rounded corners of the opening, inside it
        clearance = parameters.clearance
        radius = self.opening_corner_radius - clearance
        outline = rounded_rectangle(-0.5 * leaf_width, clearance, 0.5 * leaf_width, clearance + leaf_height, radius)
        window = rounded_rectangle(-0.2, 0.95, 0.2, 1.65, 0.08)
        leaf = PlatePart(outline, [window], thickness, -0.5 * thickness, color=(0.55, 0.12, 0.2), name="Door leaf")
        glass = PlatePart(window, [], 0.012, -0.5 * thickness, color=GLASS, name="Door window")
        glass.alpha = GLASS_ALPHA
        return [(leaf, d3d.OXYZ), (glass, d3d.OXYZ)]


class PlatePart(Part):
    """Plate in the (X, Z) plane, with openings, its middle plane at a lateral position."""

    def __init__(self, outline, openings, thickness: float, y: float, color=None, name: str = "Plate"):
        super().__init__(name)
        self.outline = outline
        self.openings = openings
        self.thickness = thickness
        self.y = y
        self.color = color

    def geometry(self):
        sketch_frame = SIDE_VIEW_FRAME.translation(d3d.Vector3D(0, self.y, 0))
        return ExtrudedProfile(sketch_frame, self.outline, self.openings, self.thickness, symmetric=True)


@dataclass
class GangwayParameters:
    """Bellows between two trailers, or between a power car and its end trailer, at the upper deck level."""

    bellows_depth: float = 0.12
    min_clear_width: float = 0.8
    mass: float = 250.0


class Gangway(SystemDesign, SubAssembly):
    """
    Gangway bellows. Local frame: origin in the middle of the gap between the cars, on the floor of the passage. The
    passage is an interface with the end walls of the two cars.
    """

    def __init__(
        self, parameters: GangwayParameters, allocation: SystemAllocation, level: DetailLevel, name: str = "Gangway"
    ):
        SubAssembly.__init__(self, name)
        SystemDesign.__init__(self, allocation, level)
        self.system_name = name
        self.parameters = parameters
        passage = allocation.interfaces["Gangway passage"].values
        self.passage_width = passage["width"]
        self.passage_height = passage["height"]
        self.length = passage["length"]

    def occupied_bounds(self):
        depth = self.parameters.bellows_depth
        half_width = 0.5 * self.passage_width + depth
        return (-0.5 * self.length, -half_width, -0.02), (0.5 * self.length, half_width, self.passage_height + depth)

    def mass(self):
        return self.parameters.mass

    def design_issues(self):
        # The bellows folds narrow the passage of the end walls
        clear_width = self.passage_width - 2 * 0.25 * self.parameters.bellows_depth
        if clear_width < self.parameters.min_clear_width:
            return [
                DesignIssue(
                    self.system_name, "Gangway passage", "clear width", self.parameters.min_clear_width, clear_width
                )
            ]
        return []

    def children(self):
        minimum, maximum = self.occupied_bounds()
        if self.level == DetailLevel.FUNCTIONAL:
            return [(Box(minimum, maximum, color=BELLOWS, alpha=0.5, name="Gangway volume"), d3d.OXYZ)]
        half_width = 0.5 * self.passage_width
        outer = rectangle(minimum[1], minimum[2], maximum[1], maximum[2], 0.2)
        inner = rectangle(-half_width, 0.0, half_width, self.passage_height, 0.15)
        sketch = d3d.Frame3D(d3d.Point3D(minimum[0], 0, 0), d3d.Y3D, d3d.Z3D, d3d.X3D)
        return [(BellowsPart(sketch, outer, inner, self.length), d3d.OXYZ)]


def rectangle(y1, z1, y2, z2, radius):
    points = [d3d.Point2D(y1, z1), d3d.Point2D(y2, z1), d3d.Point2D(y2, z2), d3d.Point2D(y1, z2)]
    return ClosedRoundedLineSegments2D(points, {i: radius for i in range(4)})


class BellowsPart(Part):
    """Bellows ring, extruded along X."""

    color = BELLOWS

    def __init__(self, sketch_frame, outer, inner, length, name="Bellows"):
        super().__init__(name)
        self.sketch_frame = sketch_frame
        self.outer = outer
        self.inner = inner
        self.length = length

    def geometry(self):
        return ExtrudedProfile(self.sketch_frame, self.outer, [self.inner], self.length)


@dataclass
class PowerCarCouplingParameters:
    """
    Link between a power car and its end trailer (TGV M: the greffon module): an articulated link, transmitting the
    traction and braking efforts by a drawbar, with buffers absorbing the energy of a collision (hydraulic-gas units
    and deformation tubes, SpeedInnov patent US11167778B2). The gap is closed by a rubber fairing following the
    profile of the trainset, for the aerodynamics, around the gangway of the crew between the power car and the
    trailer.
    """

    drawbar_diameter: float = 0.2
    buffer_spacing: float = 1.4
    buffer_diameter: float = 0.26
    fairing_depth: float = 0.12
    fairing_inset: float = 0.01
    mass: float = 900.0


class PowerCarCoupling(SystemDesign, SubAssembly):
    """
    Power car coupling. Local frame: origin at the rear face of the power car, on the rails, X towards the trailer.
    The interfaces give the length of the gap, the height of the coupling, and the profile of the fairing.
    """

    def __init__(
        self,
        parameters: PowerCarCouplingParameters,
        section,
        allocation: SystemAllocation,
        level: DetailLevel,
        name: str = "Power car coupling",
    ):
        SubAssembly.__init__(self, name)
        SystemDesign.__init__(self, allocation, level)
        self.system_name = name
        self.parameters = parameters
        self.section = section
        interface = allocation.interfaces["Coupling"].values
        self.gap = interface["gap"]
        self.height = interface["height"]
        self.fairing_bottom = interface["fairing bottom"]

    def occupied_bounds(self):
        section = self.section
        return (0.0, -section.half_width, self.fairing_bottom), (self.gap, section.half_width, section.roof_height)

    def mass(self):
        return self.parameters.mass

    def fairing_profile(self):
        """Ring following the profile of the trainset inside its outline, and its inner opening."""
        section = self.section
        parameters = self.parameters
        corners = section.points(self.fairing_bottom)
        radii = section.radii(self.fairing_bottom)
        contours = []
        for offset in (parameters.fairing_inset, parameters.fairing_inset + parameters.fairing_depth):
            points = offset_polygon(corners, offset)
            contours.append(
                ClosedRoundedLineSegments2D(
                    [d3d.Point2D(*point) for point in points], {i: radius - offset for i, radius in radii.items()}
                )
            )
        return contours

    def children(self):
        if self.level == DetailLevel.FUNCTIONAL:
            minimum, maximum = self.occupied_bounds()
            return [(Box(minimum, maximum, color=BELLOWS, alpha=0.5, name="Coupling volume"), d3d.OXYZ)]
        parameters = self.parameters
        outer, inner = self.fairing_profile()
        sketch = d3d.Frame3D(d3d.O3D, d3d.Y3D, d3d.Z3D, d3d.X3D)
        fairing = BellowsPart(sketch, outer, inner, self.gap, name="Coupling fairing")
        drawbar = Tube((0, 0, 0), (self.gap, 0, 0), parameters.drawbar_diameter, color=DARK, name="Drawbar")
        buffer = Tube(
            (0, 0, 0), (0.5 * self.gap, 0, 0), parameters.buffer_diameter, color=CASING, name="Energy absorbing buffer"
        )
        children = [(fairing, d3d.OXYZ), (drawbar, frame(0, 0, self.height))]
        for side in (-1, 1):
            children.append((buffer, frame(0, side * 0.5 * parameters.buffer_spacing, self.height)))
        return children


COUPLER_STEEL = (0.32, 0.34, 0.37)
COUPLER_FACE = (0.85, 0.65, 0.1)


@dataclass
class CouplerParameters:
    """
    Automatic coupler of the Scharfenberg type at the front of the power cars, to couple two trainsets: the coupling
    head (a face plate with the cone and the funnel), the electrical coupling head under it, the drawbar and the
    draft gear with its pivot bearing, fixed to the front of the underframe. Orders of magnitude, not the figures of
    a given supplier.

    :param height: height of the axis of the coupler above the rails.
    :param length: from the face plate to the pivot bearing.
    :param clearance: clearance kept between the coupler and the skin of the nose.
    """

    height: float = 1.0
    head_width: float = 0.36
    head_height: float = 0.36
    head_length: float = 0.3
    cone_length: float = 0.12
    electrical_width: float = 0.44
    electrical_height: float = 0.16
    electrical_length: float = 0.35
    drawbar_diameter: float = 0.14
    bearing_size: tuple[float, float, float] = (0.3, 0.46, 0.42)
    length: float = 1.6
    mass: float = 480.0
    clearance: float = 0.04

    def occupied_bounds(self) -> tuple[tuple, tuple]:
        """Bounds of the coupler in its local frame: origin at the center of the face plate, X towards the rear."""
        half_width = 0.5 * max(self.head_width, self.electrical_width, self.bearing_size[1])
        bottom = -0.5 * self.head_height - self.electrical_height - 0.02
        top = max(0.5 * self.head_height, 0.5 * self.bearing_size[2])
        return (-self.cone_length, -half_width, bottom), (self.length, half_width, top)


class ScharfenbergCoupler(SystemDesign, SubAssembly):
    """
    Automatic coupler at the front of a power car, hidden by the cover of the nose. Local frame: origin at the center
    of the face plate, X towards the rear of the power car, Z up.
    """

    def __init__(
        self,
        parameters: CouplerParameters,
        allocation: SystemAllocation,
        level: DetailLevel,
        name: str = "Front coupler",
    ):
        SubAssembly.__init__(self, name)
        SystemDesign.__init__(self, allocation, level)
        self.system_name = name
        self.parameters = parameters

    def occupied_bounds(self):
        return self.parameters.occupied_bounds()

    def mass(self):
        return self.parameters.mass

    def children(self):
        if self.level == DetailLevel.FUNCTIONAL:
            minimum, maximum = self.occupied_bounds()
            return [(Box(minimum, maximum, color=COUPLER_STEEL, alpha=0.5, name="Coupler volume"), d3d.OXYZ)]
        p = self.parameters
        half_head = 0.5 * p.head_height
        head = Box(
            (0.0, -0.5 * p.head_width, -half_head),
            (p.head_length, 0.5 * p.head_width, half_head),
            color=COUPLER_STEEL,
            name="Coupling head",
        )
        # Face plate, painted, with the cone on one side and the funnel on the other
        face = Box(
            (0.0, -0.5 * p.head_width, -half_head),
            (0.03, 0.5 * p.head_width, half_head),
            color=COUPLER_FACE,
            name="Face plate",
        )
        offset = 0.25 * p.head_width
        cone = Tube((-p.cone_length, offset, 0.0), (0.0, offset, 0.0), 0.11, color=COUPLER_STEEL, name="Cone")
        funnel = Tube((-0.005, -offset, 0.0), (0.0, -offset, 0.0), 0.13, color=DARK, name="Funnel")
        electrical_top = -half_head - 0.02
        electrical = Box(
            (0.0, -0.5 * p.electrical_width, electrical_top - p.electrical_height),
            (p.electrical_length, 0.5 * p.electrical_width, electrical_top),
            color=CASING,
            name="Electrical coupling head",
        )
        contacts = Box(
            (-0.01, -0.4 * p.electrical_width, electrical_top - 0.8 * p.electrical_height),
            (0.0, 0.4 * p.electrical_width, electrical_top - 0.2 * p.electrical_height),
            color=COPPER,
            name="Electrical contacts",
        )
        bearing_length, bearing_width, bearing_height = p.bearing_size
        drawbar = Tube(
            (p.head_length, 0.0, 0.0),
            (p.length - bearing_length, 0.0, 0.0),
            p.drawbar_diameter,
            color=COUPLER_STEEL,
            name="Drawbar",
        )
        bearing = Box(
            (p.length - bearing_length, -0.5 * bearing_width, -0.5 * bearing_height),
            (p.length, 0.5 * bearing_width, 0.5 * bearing_height),
            color=DARK,
            name="Pivot bearing",
        )
        # Air pipes of the main reservoir and of the brake, along the drawbar
        pipes = [
            Tube(
                (0.05, side * 0.12, -0.12),
                (p.length - bearing_length, side * 0.12, -0.12),
                0.035,
                color=DARK,
                name="Air pipe",
            )
            for side in (-1, 1)
        ]
        parts = [head, face, cone, funnel, electrical, contacts, drawbar, bearing, *pipes]
        return [(part, d3d.OXYZ) for part in parts]
