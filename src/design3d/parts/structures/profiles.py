"""
Hot rolled and hot finished steel profiles, cut to length, built from the dimension tables of their standards.
"""

import math
from abc import ABC, abstractmethod
from typing import ClassVar

import design3d
from design3d import curves, edges, primitives3d, wires
from design3d.parts.base import DEFAULT_MATERIAL, DetailLevel, StandardPart
from design3d.parts.data import en_10056, en_10210, en_10365
from design3d.parts.interfaces import CylinderInterface, Interface, PlaneInterface, Side, axial_frame
from design3d.parts.materials import Material
from design3d.primitives2d import ClosedRoundedLineSegments2D


def _rectangle(xmin: float, xmax: float, ymin: float, ymax: float, radius: float = 0.0) -> wires.Contour2D:
    """Rectangle with rounded corners."""
    points = [design3d.Point2D(x, y) for x, y in ((xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax))]
    return ClosedRoundedLineSegments2D(points, dict.fromkeys(range(4), radius) if radius else {})


def _circle(diameter: float) -> wires.Contour2D:
    """Circle centered on the origin."""
    return wires.Contour2D([edges.FullArc2D.from_curve(curves.Circle2D(design3d.OXY, 0.5 * diameter))])


def _side_frame(x: float, y: float, normal: design3d.Vector3D) -> design3d.Frame3D:
    """Frame on a side of the profile at z = 0: w is the normal of the side, u the axis of the profile."""
    return design3d.Frame3D(design3d.Point3D(x, y, 0.0), design3d.Z3D, normal.cross(design3d.Z3D), normal)


class SteelProfile(StandardPart, ABC):
    """
    Abstract steel profile: a section of a standard, extruded over a length.

    The local frame of the profile has its w axis along the profile, which lies between z = 0 and z = length. The
    height of the section is along y and its width along x.

    Interfaces, with those of the sides of the section given by each class:

    - "start": plane, the end at z = 0, its normal along -z.
    - "end": plane, the end at z = length, its normal along z.

    The frames of the plane sides have their u axis along the profile, and their origin at z = 0.

    Detail levels:

    - ENVELOPE: a full prism holding the section. Its mass is not the one of the profile.
    - SIMPLIFIED and DETAILED: the section of the standard with its radii, giving the mass of the profile.

    :param size: The size of the profile in its standard, for instance "IPE 300".
    :param length: The length of the profile, in m.
    :param material: The material of the profile.
    :param detail_level: The detail level of the solid of the profile.
    :param name: The name of the profile in the models. Defaults to its designation.
    """

    #: Dimension table of the standard, by size, in mm
    DIMENSIONS: ClassVar[dict[str, tuple]] = {}

    def __init__(
        self,
        size: str,
        length: float,
        material: Material = DEFAULT_MATERIAL,
        detail_level: DetailLevel = DetailLevel.SIMPLIFIED,
        name: str = "",
    ):
        if size not in self.DIMENSIONS:
            raise ValueError(f"Unknown size {size!r} for {self.standard}, available: {', '.join(self.DIMENSIONS)}")
        if length <= 0.0:
            raise ValueError(f"The length of a profile must be positive, got {length} m")
        self.size = size
        self.length = length
        self._set_dimensions(*(1e-3 * dimension for dimension in self.DIMENSIONS[size]))
        if detail_level == DetailLevel.ENVELOPE:
            contours = [self._envelope()]
        else:
            contours = self._section()
        interfaces = [
            PlaneInterface("start", axial_frame(0.0, reverse=True), "End at z = 0"),
            PlaneInterface("end", axial_frame(length), "End at z = length"),
            *self._side_interfaces(),
        ]
        StandardPart.__init__(
            self,
            primitives3d.ExtrudedProfile(design3d.OXYZ, contours[0], contours[1:], length),
            interfaces,
            detail_level=detail_level,
            material=material,
            name=name,
        )

    @property
    def designation(self) -> str:
        """
        Designation of the profile, with its length in mm, for instance "EN 10365 - IPE 300 x 6000 - S355J2".
        """
        return f"{self.standard} - {self.size} x {1e3 * self.length:g} - {self.material.name}"

    def section_area(self) -> float:
        """
        Area of the section of the standard, whatever the detail level, in m².
        """
        outer_contour, *inner_contours = self._section()
        return outer_contour.area() - sum(contour.area() for contour in inner_contours)

    def linear_mass(self) -> float:
        """
        Mass of the profile by unit of length, whatever the detail level, in kg/m.
        """
        return self.section_area() * self.material.density

    @abstractmethod
    def _set_dimensions(self, *dimensions: float):
        """
        Sets the dimensions of the section from those of the table, in m.
        """

    @abstractmethod
    def _envelope(self) -> wires.Contour2D:
        """
        Contour holding the section.
        """

    @abstractmethod
    def _section(self) -> list[wires.Contour2D]:
        """
        Contours of the section: the outer one, then the inner ones.
        """

    @abstractmethod
    def _side_interfaces(self) -> list[Interface]:
        """
        Interfaces of the sides of the section.
        """


class IProfile(SteelProfile):
    """
    I or H section with parallel flanges, EN 10365: IPE, HEA and HEB.

    The local frame and the parameters are those of :class:`SteelProfile`, the origin being at the center of the
    section and the web in the plane x = 0.

    Interfaces of the sides:

    - "top" and "bottom": planes, the outer faces of the flanges, at y = h / 2 and y = -h / 2.
    - "web_left" and "web_right": planes, the faces of the web, at x = -tw / 2 and x = tw / 2.
    """

    standard = "EN 10365"
    DIMENSIONS = en_10365.I_SECTIONS

    def _set_dimensions(
        self, height: float, width: float, web_thickness: float, flange_thickness: float, root_radius: float
    ):
        """
        Sets the height, the width, the thicknesses and the root radius.
        """
        self.height = height
        self.width = width
        self.web_thickness = web_thickness
        self.flange_thickness = flange_thickness
        self.root_radius = root_radius

    def _envelope(self) -> wires.Contour2D:
        """
        Rectangle h x b.
        """
        return _rectangle(-0.5 * self.width, 0.5 * self.width, -0.5 * self.height, 0.5 * self.height)

    def _section(self) -> list[wires.Contour2D]:
        """
        I contour with the fillets between the web and the flanges.
        """
        x_flange, x_web = 0.5 * self.width, 0.5 * self.web_thickness
        y_top, y_inner = 0.5 * self.height, 0.5 * self.height - self.flange_thickness
        points = [
            (-x_flange, -y_top), (x_flange, -y_top), (x_flange, -y_inner), (x_web, -y_inner),
            (x_web, y_inner), (x_flange, y_inner), (x_flange, y_top), (-x_flange, y_top),
            (-x_flange, y_inner), (-x_web, y_inner), (-x_web, -y_inner), (-x_flange, -y_inner),
        ]  # fmt: skip
        radii = dict.fromkeys((3, 4, 9, 10), self.root_radius)
        return [ClosedRoundedLineSegments2D([design3d.Point2D(*point) for point in points], radii)]

    def _side_interfaces(self) -> list[Interface]:
        """
        Outer faces of the flanges and faces of the web.
        """
        return [
            PlaneInterface("top", _side_frame(0.0, 0.5 * self.height, design3d.Y3D), "Top flange"),
            PlaneInterface("bottom", _side_frame(0.0, -0.5 * self.height, -design3d.Y3D), "Bottom flange"),
            PlaneInterface("web_left", _side_frame(-0.5 * self.web_thickness, 0.0, -design3d.X3D), "Web, -x side"),
            PlaneInterface("web_right", _side_frame(0.5 * self.web_thickness, 0.0, design3d.X3D), "Web, x side"),
        ]


class ChannelProfile(SteelProfile):
    """
    Channel with taper flanges, EN 10365: UPN.

    The local frame and the parameters are those of :class:`SteelProfile`, the origin being at the middle of the back
    of the web: the web starts at x = 0 and the flanges go towards x.

    Interfaces of the sides:

    - "back": plane, the back of the web, at x = 0.
    - "top" and "bottom": planes, the outer faces of the flanges, at y = h / 2 and y = -h / 2.
    """

    standard = "EN 10365"
    DIMENSIONS = en_10365.CHANNELS

    def _set_dimensions(
        self,
        height: float,
        width: float,
        web_thickness: float,
        flange_thickness: float,
        root_radius: float,
        toe_radius: float,
    ):
        """
        Sets the height, the width, the thicknesses and the radii.
        """
        self.height = height
        self.width = width
        self.web_thickness = web_thickness
        self.flange_thickness = flange_thickness
        self.root_radius = root_radius
        self.toe_radius = toe_radius

    def _envelope(self) -> wires.Contour2D:
        """
        Rectangle h x b.
        """
        return _rectangle(0.0, self.width, -0.5 * self.height, 0.5 * self.height)

    def _section(self) -> list[wires.Contour2D]:
        """
        Channel contour, the inner faces of the flanges being sloped, with the root and toe radii.
        """
        if self.height <= 0.3 + 1e-9:
            slope, x_thickness = 0.08, 0.5 * self.width
        else:
            slope, x_thickness = 0.05, 0.5 * (self.width + self.web_thickness)
        y_top = 0.5 * self.height
        # Height of the inner face of the flange at the toe and at the web, the flange being thicker at the web
        y_toe = y_top - self.flange_thickness + slope * (self.width - x_thickness)
        y_root = y_top - self.flange_thickness - slope * (x_thickness - self.web_thickness)
        points = [
            (0.0, -y_top), (self.width, -y_top), (self.width, -y_toe), (self.web_thickness, -y_root),
            (self.web_thickness, y_root), (self.width, y_toe), (self.width, y_top), (0.0, y_top),
        ]  # fmt: skip
        radii = {2: self.toe_radius, 3: self.root_radius, 4: self.root_radius, 5: self.toe_radius}
        return [ClosedRoundedLineSegments2D([design3d.Point2D(*point) for point in points], radii)]

    def _side_interfaces(self) -> list[Interface]:
        """
        Back of the web and outer faces of the flanges.
        """
        return [
            PlaneInterface("back", _side_frame(0.0, 0.0, -design3d.X3D), "Back of the web"),
            PlaneInterface("top", _side_frame(0.5 * self.width, 0.5 * self.height, design3d.Y3D), "Top flange"),
            PlaneInterface("bottom", _side_frame(0.5 * self.width, -0.5 * self.height, -design3d.Y3D), "Bottom flange"),
        ]


class EqualAngleProfile(SteelProfile):
    """
    Equal leg angle, EN 10056-1.

    The local frame and the parameters are those of :class:`SteelProfile`, the origin being at the heel, the outer
    corner of the angle: the legs go towards x and y.

    Interfaces of the sides:

    - "leg_x": plane, the outer face of the leg along x, at y = 0.
    - "leg_y": plane, the outer face of the leg along y, at x = 0.
    """

    standard = "EN 10056-1"
    DIMENSIONS = en_10056.DIMENSIONS

    def _set_dimensions(self, width: float, thickness: float, root_radius: float):
        """
        Sets the length of the legs, their thickness and the radii, the toe radius being half the root radius.
        """
        self.width = width
        self.thickness = thickness
        self.root_radius = root_radius
        self.toe_radius = 0.5 * root_radius

    def _envelope(self) -> wires.Contour2D:
        """
        Square a x a.
        """
        return _rectangle(0.0, self.width, 0.0, self.width)

    def _section(self) -> list[wires.Contour2D]:
        """
        L contour with the root and toe radii.
        """
        width, thickness = self.width, self.thickness
        points = [
            (0.0, 0.0),
            (width, 0.0),
            (width, thickness),
            (thickness, thickness),
            (thickness, width),
            (0.0, width),
        ]
        radii = {2: self.toe_radius, 3: self.root_radius, 4: self.toe_radius}
        return [ClosedRoundedLineSegments2D([design3d.Point2D(*point) for point in points], radii)]

    def _side_interfaces(self) -> list[Interface]:
        """
        Outer faces of the legs.
        """
        return [
            PlaneInterface("leg_x", _side_frame(0.5 * self.width, 0.0, -design3d.Y3D), "Leg along x"),
            PlaneInterface("leg_y", _side_frame(0.0, 0.5 * self.width, -design3d.X3D), "Leg along y"),
        ]


class SquareHollowProfile(SteelProfile):
    """
    Hot finished square hollow section, EN 10210-2.

    The local frame and the parameters are those of :class:`SteelProfile`, the origin being at the center of the
    section.

    Interfaces of the sides: "top", "bottom", "left" and "right", planes, at y = b / 2, y = -b / 2, x = -b / 2 and
    x = b / 2.
    """

    standard = "EN 10210-2"
    DIMENSIONS = en_10210.SQUARE_SECTIONS

    def _set_dimensions(self, width: float, thickness: float):
        """
        Sets the side of the section and its thickness.
        """
        self.width = width
        self.thickness = thickness

    def _envelope(self) -> wires.Contour2D:
        """
        Square b x b.
        """
        half_width = 0.5 * self.width
        return _rectangle(-half_width, half_width, -half_width, half_width)

    def _section(self) -> list[wires.Contour2D]:
        """
        Outer and inner rounded squares, of radii 1.5 t and t.
        """
        outer, inner = 0.5 * self.width, 0.5 * self.width - self.thickness
        return [
            _rectangle(-outer, outer, -outer, outer, 1.5 * self.thickness),
            _rectangle(-inner, inner, -inner, inner, self.thickness),
        ]

    def _side_interfaces(self) -> list[Interface]:
        """
        Four sides of the section.
        """
        half_width = 0.5 * self.width
        return [
            PlaneInterface("top", _side_frame(0.0, half_width, design3d.Y3D), "Side at y = b / 2"),
            PlaneInterface("bottom", _side_frame(0.0, -half_width, -design3d.Y3D), "Side at y = -b / 2"),
            PlaneInterface("left", _side_frame(-half_width, 0.0, -design3d.X3D), "Side at x = -b / 2"),
            PlaneInterface("right", _side_frame(half_width, 0.0, design3d.X3D), "Side at x = b / 2"),
        ]


class CircularHollowProfile(SteelProfile):
    """
    Hot finished circular hollow section, EN 10210-2.

    The local frame and the parameters are those of :class:`SteelProfile`, the origin being on the axis.

    Interfaces of the sides: "outside", external cylinder, and "bore", internal cylinder, over the whole length.
    """

    standard = "EN 10210-2"
    DIMENSIONS = en_10210.CIRCULAR_SECTIONS

    def _set_dimensions(self, diameter: float, thickness: float):
        """
        Sets the outside diameter and the thickness.
        """
        self.diameter = diameter
        self.thickness = thickness

    def _envelope(self) -> wires.Contour2D:
        """
        Outside circle.
        """
        return _circle(self.diameter)

    def _section(self) -> list[wires.Contour2D]:
        """
        Outside and inside circles.
        """
        return [_circle(self.diameter), _circle(self.diameter - 2 * self.thickness)]

    def section_area(self) -> float:
        """
        Area of the ring, in m².
        """
        return math.pi * self.thickness * (self.diameter - self.thickness)

    def _side_interfaces(self) -> list[Interface]:
        """
        Outside and inside cylinders.
        """
        return [
            CylinderInterface(
                "outside", axial_frame(0.0), diameter=self.diameter, length=self.length, side=Side.EXTERNAL
            ),
            CylinderInterface(
                "bore",
                axial_frame(0.0),
                diameter=self.diameter - 2 * self.thickness,
                length=self.length,
                side=Side.INTERNAL,
            ),
        ]
