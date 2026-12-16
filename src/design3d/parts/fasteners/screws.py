"""
Screws, built from the dimension tables of their standards.
"""

import math
import re
from abc import ABC, abstractmethod
from typing import ClassVar

import design3d
from design3d import curves, edges, primitives3d, wires
from design3d.faces import PlaneFace3D
from design3d.parts.base import DetailLevel, StandardPart
from design3d.parts.data import iso_4014, iso_4762
from design3d.parts.interfaces import CylinderInterface, PlaneInterface, Side, ThreadInterface, axial_frame
from design3d.parts.materials import Material, get_material
from design3d.shells import ClosedShell3D
from design3d.surfaces import Surface2D

# Height of the external thread profile, as a fraction of the pitch (ISO 68-1), used for the chamfer at the tip
THREAD_HEIGHT_RATIO = 0.6134
# Size of the chamfer of the top edge of the head, as a fraction of the head height
HEAD_CHAMFER_RATIO = 0.08


class HeadedScrew(StandardPart, ABC):
    """
    Abstract screw or bolt with a head and a coarse thread, given by its size, its length and its property class.

    The local frame of the screw has its origin at the center of the bearing face under the head, and its w axis along
    the screw axis, from the head to the tip: the head lies between z = -k and z = 0, the shank between z = 0 and
    z = l. The thread is not modeled: the shank is a cylinder of the nominal diameter, the length of the thread being
    given by :attr:`thread_length`.

    Interfaces:

    - "head_bearing": plane, the bearing face under the head, its normal towards the tip.
    - "head_top": plane, the top face of the head, its normal away from the tip.
    - "tip": plane, the end of the shank, its normal away from the head.
    - "shank": external cylinder of the nominal diameter, from under the head to the tip.
    - "thread": external thread, from the tip over the thread length, its axis from the head to the tip.

    :param size: The size of the screw, for instance "M8".
    :param length: The nominal length l of the screw, under the head, in m.
    :param property_class: The property class. It gives the material of the screw, a typical grade of this class
        (:attr:`PROPERTY_CLASSES`).
    :param detail_level: The detail level of the solid of the screw.
    :param standard_length_only: If True, the length must be one of the nominal lengths of the standard for this size.
    :param name: The name of the screw in the models. Defaults to its designation.
    """

    #: Dimension table of the standard: pitch, dimensions of the head, reference thread length, minimum and maximum
    #: nominal lengths, by size, in mm
    DIMENSIONS: ClassVar[dict[str, tuple]] = {}
    #: Nominal lengths of the standard, in mm
    NOMINAL_LENGTHS: ClassVar[tuple] = ()
    # Typical material of each property class. The strength of a screw is given by its property class (ISO 898-1,
    # ISO 3506-1), not by the strength of this material, the material giving the mass and the color of the screw
    PROPERTY_CLASSES: ClassVar[dict[str, Material]] = {
        "8.8": get_material("C45"),
        "10.9": get_material("42CrMo4"),
        "12.9": get_material("34CrNiMo6"),
        "A2-70": get_material("X5CrNi18-10"),
        "A4-70": get_material("X2CrNiMo17-12-2"),
    }
    head_height: float

    def __init__(
        self,
        size: str,
        length: float,
        property_class: str = "8.8",
        detail_level: DetailLevel = DetailLevel.SIMPLIFIED,
        standard_length_only: bool = True,
        name: str = "",
    ):
        if size not in self.DIMENSIONS:
            raise ValueError(f"Unknown size {size!r} for {self.standard}, available: {', '.join(self.DIMENSIONS)}")
        if property_class not in self.PROPERTY_CLASSES:
            raise ValueError(
                f"Unknown property class {property_class!r} for {self.standard}, "
                f"available: {', '.join(self.PROPERTY_CLASSES)}"
            )
        if length <= 0.0:
            raise ValueError(f"The length of a screw must be positive, got {length} m")
        pitch, *head, thread_length, _, _ = self.DIMENSIONS[size]
        if standard_length_only:
            lengths = self.standard_lengths(size)
            if not any(math.isclose(length, standard_length) for standard_length in lengths):
                raise ValueError(
                    f"The length {length} m is not a nominal length of {self.standard} {size}, available (m): "
                    f"{', '.join(f'{standard_length:g}' for standard_length in lengths)}. "
                    "Use standard_length_only=False for another length."
                )
        self.size = size
        self.length = length
        self.property_class = property_class
        self.nominal_diameter = 1e-3 * float(size[1:])
        self.pitch = 1e-3 * pitch
        self._set_head(*(1e-3 * dimension for dimension in head))
        self.thread_length = min(self._reference_thread_length(1e-3 * thread_length, length), length)
        StandardPart.__init__(
            self,
            self._solid(detail_level),
            self._interfaces(),
            detail_level=detail_level,
            material=self.PROPERTY_CLASSES[property_class],
            name=name,
        )

    @abstractmethod
    def _set_head(self, *dimensions: float):
        """
        Sets the dimensions of the head, :attr:`head_height` included, from those of the table, in m.
        """

    @abstractmethod
    def _solid(self, detail_level: DetailLevel) -> ClosedShell3D:
        """
        Computes the solid of the screw at a detail level, in its local frame.
        """

    @staticmethod
    def _reference_thread_length(table_length: float, length: float) -> float:
        """
        Gives the reference thread length b from the one of the table and the nominal length, in m.
        """
        return table_length

    @classmethod
    def standard_lengths(cls, size: str) -> list[float]:
        """
        Gives the nominal lengths of the standard for a size of screw.

        :param size: The size of the screw, for instance "M8".
        :return: The nominal lengths, in m, in increasing order.
        """
        *_, min_length, max_length = cls.DIMENSIONS[size]
        return [1e-3 * length for length in cls.NOMINAL_LENGTHS if min_length <= length <= max_length]

    @classmethod
    def from_designation(cls, designation: str, detail_level: DetailLevel = DetailLevel.SIMPLIFIED, name: str = ""):
        """
        Creates a screw from its designation, the length being given in millimeters as in the standard.

        Accepted forms include "M8 x 30", "M8x30 - 12.9" and, for a screw of ISO 4762, "ISO 4762 - M8 x 30 - 12.9",
        in any case. The property class defaults to 8.8.

        :param designation: The designation of the screw.
        :param detail_level: The detail level of the solid of the screw.
        :param name: The name of the screw in the models. Defaults to its designation.
        :return: The screw.
        """
        standard = cls.standard.replace(" ", r"\s*")
        match = re.match(
            rf"^\s*(?:{standard}\s*[-–]?\s*)?(?P<size>M\d+(?:\.\d+)?)\s*[xX×]\s*"
            r"(?P<length>\d+(?:\.\d+)?)\s*(?:[-–]\s*(?P<property_class>\S+))?\s*$",
            designation,
            re.IGNORECASE,
        )
        if match is None:
            raise ValueError(f"Cannot read the designation {designation!r}, expected for instance 'M8 x 30 - 12.9'")
        return cls(
            size=match["size"].upper(),
            length=1e-3 * float(match["length"]),
            property_class=(match["property_class"] or "8.8").upper(),
            detail_level=detail_level,
            name=name,
        )

    @property
    def designation(self) -> str:
        """
        Designation of the screw, for instance "ISO 4762 - M8 x 30 - 12.9".
        """
        return f"{self.standard} - {self.size} x {1e3 * self.length:g} - {self.property_class}"

    def _interfaces(self):
        """
        Computes the interfaces of the screw, in its local frame.
        """
        return [
            PlaneInterface("head_bearing", axial_frame(0.0), "Bearing face under the head"),
            PlaneInterface("head_top", axial_frame(-self.head_height, reverse=True), "Top face of the head"),
            PlaneInterface("tip", axial_frame(self.length), "End of the shank"),
            CylinderInterface(
                "shank",
                axial_frame(0.0),
                "Shank, from under the head to the tip",
                diameter=self.nominal_diameter,
                length=self.length,
                side=Side.EXTERNAL,
            ),
            ThreadInterface(
                "thread",
                axial_frame(self.length - self.thread_length),
                "Thread, ending at the tip",
                size=self.size,
                diameter=self.nominal_diameter,
                pitch=self.pitch,
                length=self.thread_length,
                side=Side.EXTERNAL,
            ),
        ]

    def _revolved_body(self, head_diameter: float, head_chamfer: float, tip_chamfer: float):
        """
        Builds the solid of revolution of the head and the shank, from its half section.

        :param head_diameter: The diameter of the revolved head, 0 for the shank alone.
        :param head_chamfer: The size of the 45° chamfer of the top edge of the head, 0 for none.
        :param tip_chamfer: The size of the 45° chamfer of the tip, 0 for none.
        """
        head_radius = 0.5 * head_diameter
        head_top = -self.head_height
        shank_radius = 0.5 * self.nominal_diameter
        if not head_diameter:
            points = [(0.0, 0.0)]
        elif head_chamfer:
            points = [(0.0, head_top), (head_radius - head_chamfer, head_top), (head_radius, head_top + head_chamfer)]
            points.append((head_radius, 0.0))
        else:
            points = [(0.0, head_top), (head_radius, head_top), (head_radius, 0.0)]
        points.append((shank_radius, 0.0))
        if tip_chamfer:
            points += [(shank_radius, self.length - tip_chamfer), (shank_radius - tip_chamfer, self.length)]
        else:
            points.append((shank_radius, self.length))
        points.append((0.0, self.length))
        # The half section is drawn in the plane (x, z) of the local frame, x being the radius
        section = wires.ClosedPolygon2D([design3d.Point2D(radius, z) for radius, z in points])
        section_frame = design3d.Frame3D(design3d.O3D, design3d.X3D, design3d.Z3D, -design3d.Y3D)
        return primitives3d.RevolvedProfile(section_frame, section, design3d.O3D, design3d.Z3D)


class SocketHeadCapScrew(HeadedScrew):
    """
    Hexagon socket head cap screw, ISO 4762, with a coarse thread.

    The frame, the interfaces and the parameters are those of :class:`HeadedScrew`. The key enters the socket in the top
    face of the head, "head_top". The property classes are "8.8", "10.9" and "12.9" for steel, "A2-70" and "A4-70" for
    stainless steel.

    Detail levels:

    - ENVELOPE: a cylinder for the head and one for the shank.
    - SIMPLIFIED: chamfers of the top edge of the head and of the tip.
    - DETAILED: the same with the hexagon socket in the head.
    """

    standard = "ISO 4762"
    DIMENSIONS = iso_4762.DIMENSIONS
    NOMINAL_LENGTHS = iso_4762.NOMINAL_LENGTHS

    def _set_head(self, head_diameter: float, head_height: float, socket_size: float, socket_depth: float):
        """
        Sets the dimensions of the cylindrical head and of its hexagon socket.
        """
        self.head_diameter = head_diameter
        self.head_height = head_height
        self.socket_size = socket_size
        self.socket_depth = socket_depth

    def _socket_body(self, head_chamfer: float, tip_chamfer: float) -> ClosedShell3D:
        """
        Builds the body with the hexagon socket in its head, from its faces.

        The top face of the solid body is replaced by the same face around the hexagon of the socket, and the sides
        and the bottom of the socket are added. No boolean operation is needed.
        """
        body = self._revolved_body(self.head_diameter, head_chamfer, tip_chamfer)
        top_face = min(body.faces, key=lambda face: face.bounding_box.zmax)
        # Hexagon of the socket, of circumradius s / √3 for a size s across flats
        circumradius = self.socket_size / math.sqrt(3)
        corners = [
            design3d.Point2D(circumradius * math.cos(i * math.pi / 3), circumradius * math.sin(i * math.pi / 3))
            for i in range(6)
        ]
        socket = primitives3d.ExtrudedProfile(
            axial_frame(-self.head_height), wires.ClosedPolygon2D(corners), [], self.socket_depth
        )
        # Sides and bottom of the socket: all the faces of the prism but the one closing it in the top of the head
        socket_top = min(socket.faces, key=lambda face: face.bounding_box.zmax)
        socket_faces = [face for face in socket.faces if face is not socket_top]
        plane = top_face.surface3d
        hexagon = wires.ClosedPolygon2D(
            [plane.point3d_to_2d(design3d.Point3D(corner.x, corner.y, -self.head_height)) for corner in corners]
        )
        # The contour of the disc made by the revolution goes to its center and back, through the socket: only its arcs
        # are kept
        edge_circle = wires.Contour2D(
            [edge for edge in top_face.surface2d.outer_contour.primitives if not isinstance(edge, edges.LineSegment2D)]
        )
        holed_top_face = PlaneFace3D(plane, Surface2D(edge_circle, [hexagon]))
        faces = [face for face in body.faces if face is not top_face]
        return ClosedShell3D([holed_top_face, *faces, *socket_faces])

    def _solid(self, detail_level: DetailLevel) -> ClosedShell3D:
        """
        Computes the solid of the screw at a detail level, in its local frame.
        """
        if detail_level == DetailLevel.ENVELOPE:
            return self._revolved_body(self.head_diameter, 0.0, 0.0)
        head_chamfer = HEAD_CHAMFER_RATIO * self.head_height
        tip_chamfer = THREAD_HEIGHT_RATIO * self.pitch
        if detail_level == DetailLevel.SIMPLIFIED:
            return self._revolved_body(self.head_diameter, head_chamfer, tip_chamfer)
        return self._socket_body(head_chamfer, tip_chamfer)

    def volume(self) -> float:
        """
        Volume of the screw at its detail level, in m³.

        With the socket, it is computed from the body and the hexagonal prism: the volume of the shell, computed on
        its triangulation, would be 0.5 % lower.
        """
        if self.detail_level < DetailLevel.DETAILED:
            return self.solid.volume()
        body = self._revolved_body(
            self.head_diameter, HEAD_CHAMFER_RATIO * self.head_height, THREAD_HEIGHT_RATIO * self.pitch
        )
        return body.volume() - 0.5 * math.sqrt(3) * self.socket_size**2 * self.socket_depth


class HexagonHeadBolt(HeadedScrew):
    """
    Hexagon head bolt, partly threaded, product grades A and B, ISO 4014, with a coarse thread.

    The frame, the interfaces and the parameters are those of :class:`HeadedScrew`, two flats of the head being
    parallel to the x axis. The chamfers of the corners of the head are not modeled.

    Detail levels:

    - ENVELOPE: a cylinder of the diameter across the corners for the head and one for the shank.
    - SIMPLIFIED and DETAILED: the hexagonal head and the shank with the chamfer of its tip.
    """

    standard = "ISO 4014"
    DIMENSIONS = iso_4014.DIMENSIONS
    NOMINAL_LENGTHS = iso_4014.NOMINAL_LENGTHS

    def _set_head(self, width_across_flats: float, head_height: float):
        """
        Sets the dimensions of the hexagonal head.
        """
        self.width_across_flats = width_across_flats
        self.head_height = head_height

    @staticmethod
    def _reference_thread_length(table_length: float, length: float) -> float:
        """
        Gives the reference thread length b, longer for the bolts longer than 125 mm and 200 mm.
        """
        if length <= 0.125 + 1e-9:
            return table_length
        return table_length + (0.006 if length <= 0.2 + 1e-9 else 0.019)

    @property
    def width_across_corners(self) -> float:
        """
        Theoretical width across the corners of the head, s / cos 30°, in m.
        """
        return self.width_across_flats / math.cos(math.pi / 6)

    def _solid(self, detail_level: DetailLevel) -> ClosedShell3D:
        """
        Computes the solid of the bolt at a detail level, in its local frame.

        The head and the shank are joined without boolean operation: the bearing face of the head is given the hole of
        the shank, whose disc is removed.
        """
        if detail_level == DetailLevel.ENVELOPE:
            return self._revolved_body(self.width_across_corners, 0.0, 0.0)
        circumradius = 0.5 * self.width_across_corners
        corners = [
            design3d.Point2D(circumradius * math.cos(i * math.pi / 3), circumradius * math.sin(i * math.pi / 3))
            for i in range(6)
        ]
        head = primitives3d.ExtrudedProfile(
            axial_frame(-self.head_height), wires.ClosedPolygon2D(corners), [], self.head_height
        )
        shank = self._revolved_body(0.0, 0.0, THREAD_HEIGHT_RATIO * self.pitch)
        bearing_face = max(head.faces, key=lambda face: face.bounding_box.zmin)
        shank_disc = min(shank.faces, key=lambda face: face.bounding_box.zmax)
        plane = bearing_face.surface3d
        center = plane.point3d_to_2d(design3d.O3D)
        hole = wires.Contour2D(
            [
                edges.FullArc2D.from_curve(
                    curves.Circle2D(design3d.Frame2D(center, design3d.X2D, design3d.Y2D), 0.5 * self.nominal_diameter)
                )
            ]
        )
        holed_face = PlaneFace3D(plane, Surface2D(bearing_face.surface2d.outer_contour, [hole]))
        faces = [face for face in head.faces if face is not bearing_face]
        return ClosedShell3D([*faces, holed_face, *(face for face in shank.faces if face is not shank_disc)])

    def volume(self) -> float:
        """
        Volume of the bolt at its detail level, in m³, the one of the hexagonal head being added to the shank.
        """
        if self.detail_level == DetailLevel.ENVELOPE:
            return self.solid.volume()
        shank = self._revolved_body(0.0, 0.0, THREAD_HEIGHT_RATIO * self.pitch)
        return 0.5 * math.sqrt(3) * self.width_across_flats**2 * self.head_height + shank.volume()
