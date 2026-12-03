"""
Infrastructure: track, platform and overhead contact line.

Track: 60E1 (UIC 60) rails, inclined at 1/20 towards the track axis as on the French lines, on a standard gauge.

The rail section is drawn from the dimensions of the 60E1 drawing (EN 13674-1): height 172 mm, head width 72 mm,
foot width 150 mm, web 16.5 mm, crown radii R300, R80 and R13, head sides at 1:20, head underside and foot top at
1:2.75, fillets R7, R35 and R120 between the web and the head and the foot. The arcs are sampled: the section is a
polygon. Source: sheet VI-5100 (60E1) of the TSTG rail catalogue.
"""

import math
from dataclasses import dataclass

import design3d as d3d
from design3d.primitives3d import ExtrudedProfile
from design3d.wires import ClosedPolygon2D

from .base import Box, Part, SubAssembly, Tube, frame

RAIL_STEEL = (0.45, 0.43, 0.41)


def arc(center: tuple[float, float], start: tuple[float, float], end: tuple[float, float], number_points: int):
    """Points of the shorter arc of a circle from start to end (start excluded, end included)."""
    angle1 = math.atan2(start[1] - center[1], start[0] - center[0])
    angle2 = math.atan2(end[1] - center[1], end[0] - center[0])
    sweep = (angle2 - angle1 + math.pi) % (2 * math.pi) - math.pi
    radius = math.dist(center, start)
    return [
        (
            center[0] + radius * math.cos(angle1 + sweep * i / number_points),
            center[1] + radius * math.sin(angle1 + sweep * i / number_points),
        )
        for i in range(1, number_points + 1)
    ]


def rail_half_section() -> list[tuple[float, float]]:
    """
    Right half of the 60E1 section, in mm, from the top of the crown to the middle of the base: (lateral distance
    from the rail axis, height above the base). The tangency points are computed from the radii of the drawing.
    """
    points = [(0.0, 172.0)]
    points += arc((0.0, -128.0), points[-1], (10.228, 171.826), 2)
    points += arc((7.501, 91.872), points[-1], (25.950, 169.716), 3)
    points += arc((22.952, 157.066), points[-1], (35.936, 156.417), 4)
    # Head side at 1:20, R3 corner, then the head underside at 1:2.75
    points += [(34.897, 135.643), (34.2, 133.5), (32.927, 132.974), (16.502, 127.001)]
    # Fillets from the head underside to the web: R7, R35, R120
    points += arc((18.894, 120.422), points[-1], (12.238, 122.590), 2)
    points += arc((45.517, 111.75), points[-1], (11.450, 119.779), 2)
    points += arc((128.25, 92.25), points[-1], (8.25, 92.25), 3)
    # Web, then the fillets from the web to the foot: R120, R35, R7
    points.append((8.25, 60.25))
    points += arc((128.25, 60.25), points[-1], (11.450, 32.721), 3)
    points += arc((45.517, 40.75), points[-1], (12.238, 29.910), 2)
    points += arc((18.894, 32.078), points[-1], (16.502, 25.499), 2)
    # Foot top at 1:2.75, R40, then 1:14 to the foot edge, with its R4 and R2 corners
    points += [
        (44.862, 15.186),
        (50.0, 13.6),
        (55.682, 12.880),
        (71.28, 11.766),
        (74.0, 11.0),
        (75.0, 7.78),
        (75.0, 2.0),
        (74.4, 0.6),
        (73.0, 0.0),
        (0.0, 0.0),
    ]
    return points


class Rail(Part):
    """
    Rail along X, from x_start over its length, its top at the height 0. Its axis is at the lateral position y, and
    it is inclined towards the track axis.
    """

    color = RAIL_STEEL

    def __init__(self, x_start: float, length: float, y: float, inclination: float = 1 / 20, name: str = "Rail"):
        super().__init__(name)
        self.x_start = x_start
        self.length = length
        self.y = y
        self.inclination = inclination

    def section(self) -> list[tuple[float, float]]:
        """(y, z) points of the section, in meters, in the track frame."""
        half = rail_half_section()
        # Whole section, counterclockwise: right half from the top, then the left half from the base
        section = [(y / 1000, (z - 172.0) / 1000) for y, z in half[:-1]]
        section += [(-y / 1000, (z - 172.0) / 1000) for y, z in reversed(half[1:-1])]
        # Rotation about the top of the rail, towards the track axis
        side = 1 if self.y > 0 else -1
        angle = side * math.atan(self.inclination)
        cos, sin = math.cos(angle), math.sin(angle)
        return [(self.y + y * cos - z * sin, y * sin + z * cos) for y, z in section]

    def geometry(self):
        profile = ClosedPolygon2D([d3d.Point2D(*point) for point in self.section()])
        sketch_frame = d3d.Frame3D(d3d.Point3D(self.x_start, 0, 0), d3d.Y3D, d3d.Z3D, d3d.X3D)
        return ExtrudedProfile(sketch_frame, profile, [], self.length, name=self.name)


def rail_axis_position(gauge: float = 1.435, inclination: float = 1 / 20) -> float:
    """
    Lateral position of a rail axis: the gauge is measured between the gauge faces 14 mm below the top, where the
    head is 72 mm wide (60E1).
    """
    angle = math.atan(inclination)
    return 0.5 * gauge + 0.036 * math.cos(angle) - 0.0143 * math.sin(angle)


class Platform(Part):
    """
    Platform along the track, on one side: its edge at a lateral distance from the track axis, its top at the
    platform height above the rails (550 mm on the French high-speed lines).
    """

    color = (0.72, 0.71, 0.68)
    alpha = 0.5

    def __init__(
        self,
        x_start: float,
        length: float,
        edge: float,
        height: float,
        width: float = 6.0,
        side: int = 1,
        name: str = "Platform",
    ):
        super().__init__(name)
        self.x_start = x_start
        self.length = length
        self.edge = edge
        self.height = height
        self.width = width
        self.side = side

    def geometry(self):
        y1, y2 = self.side * self.edge, self.side * (self.edge + self.width)
        box = Box(
            (self.x_start, min(y1, y2), -0.6), (self.x_start + self.length, max(y1, y2), self.height), name=self.name
        )
        return box.geometry()


@dataclass
class CatenaryParameters:
    """
    Overhead contact line of a French high-speed line (25 kV): contact wire 5.08 m above the rails, system height
    1.4 m, spans up to 63 m, the contact wire staggered from one mast to the next to wear the pantograph strips evenly.
    """

    contact_wire_height: float = 5.08
    system_height: float = 1.4
    span: float = 54.0
    stagger: float = 0.2
    mast_distance: float = 3.3
    mast_height: float = 7.2
    contact_wire_diameter: float = 0.0135
    messenger_wire_diameter: float = 0.012
    dropper_spacing: float = 6.75


class Mast(SubAssembly):
    """
    Mast with its cantilever, on the right-hand side of the track (towards -Y): an H-beam, a horizontal tube carrying
    the messenger wire, a diagonal brace, and the registration arm holding the contact wire at its stagger.
    """

    def __init__(self, parameters: CatenaryParameters, stagger: float, name: str = "Mast"):
        super().__init__(name)
        self.parameters = parameters
        self.stagger = stagger

    def children(self):
        parameters = self.parameters
        steel = (0.5, 0.52, 0.55)
        y_mast = -parameters.mast_distance
        contact = parameters.contact_wire_height
        messenger = contact + parameters.system_height
        beam = Box(
            (-0.1, y_mast - 0.15, -0.5), (0.1, y_mast + 0.15, parameters.mast_height), color=steel, name="H-beam"
        )
        arm = Tube(
            (0, y_mast + 0.15, messenger), (0, self.stagger + 0.3, messenger), 0.06, color=steel, name="Cantilever tube"
        )
        brace = Tube(
            (0, y_mast + 0.15, contact - 0.3), (0, self.stagger + 0.2, messenger), 0.05, color=steel, name="Brace"
        )
        registration = Tube(
            (0, y_mast + 0.15, contact + 0.25),
            (0, self.stagger, contact + 0.02),
            0.035,
            color=steel,
            name="Registration arm",
        )
        insulator = Tube(
            (0, y_mast + 0.15, messenger),
            (0, y_mast + 0.8, messenger),
            0.14,
            color=(0.65, 0.35, 0.25),
            name="Insulator",
        )
        return [(part, d3d.OXYZ) for part in (beam, arm, brace, registration, insulator)]


class Catenary(SubAssembly):
    """Masts and wires along the track, from x_start over a number of spans."""

    def __init__(self, parameters: CatenaryParameters, x_start: float, number_spans: int, name: str = "Catenary"):
        super().__init__(name)
        self.parameters = parameters
        self.x_start = x_start
        self.number_spans = number_spans

    def children(self):
        parameters = self.parameters
        contact = parameters.contact_wire_height
        messenger = contact + parameters.system_height
        staggers = [parameters.stagger * (-1) ** i for i in range(self.number_spans + 1)]
        masts = [Mast(parameters, stagger, name=f"Mast {'+' if stagger > 0 else '-'}") for stagger in staggers[:2]]
        children = []
        for i, stagger in enumerate(staggers):
            children.append((masts[i % 2], frame(self.x_start + i * parameters.span)))
        for i in range(self.number_spans):
            x1, x2 = self.x_start + i * parameters.span, self.x_start + (i + 1) * parameters.span
            y1, y2 = staggers[i], staggers[i + 1]
            children.append(
                (
                    Tube(
                        (x1, y1, contact),
                        (x2, y2, contact),
                        parameters.contact_wire_diameter,
                        color=(0.72, 0.45, 0.2),
                        name="Contact wire",
                    ),
                    d3d.OXYZ,
                )
            )
            children.append(
                (
                    Tube(
                        (x1, y1 + 0.1, messenger),
                        (x2, y2 + 0.1, messenger),
                        parameters.messenger_wire_diameter,
                        color=(0.6, 0.6, 0.6),
                        name="Messenger wire",
                    ),
                    d3d.OXYZ,
                )
            )
            number_droppers = int(parameters.span / parameters.dropper_spacing)
            for k in range(1, number_droppers):
                t = k / number_droppers
                x, y = x1 + t * (x2 - x1), y1 + t * (y2 - y1)
                children.append(
                    (
                        Tube((x, y, contact), (x, y + 0.1, messenger), 0.005, color=(0.6, 0.6, 0.6), name="Dropper"),
                        d3d.OXYZ,
                    )
                )
        return children
