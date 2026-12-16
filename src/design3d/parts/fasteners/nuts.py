"""
Nuts, built from the dimension tables of their standards.
"""

import math

import design3d
from design3d import curves, edges, primitives3d, wires
from design3d.parts.base import DetailLevel, StandardPart
from design3d.parts.data import iso_4032
from design3d.parts.interfaces import PlaneInterface, Side, ThreadInterface, axial_frame
from design3d.parts.materials import get_material

# Minor diameter of an internal metric thread: D1 = D - 1.0825 P (ISO 724), used for the bore of the nuts
MINOR_DIAMETER_RATIO = 1.0825


def _circle_contour(radius: float) -> wires.Contour2D:
    """Contour of a full circle centered on the origin."""
    return wires.Contour2D([edges.FullArc2D.from_curve(curves.Circle2D(design3d.OXY, radius))])


class HexagonNut(StandardPart):
    """
    Hexagon regular nut (style 1), ISO 4032, with a coarse thread.

    The local frame of the nut has its origin at the center of one of its faces, "face_a", and its w axis along the
    nut axis: the nut lies between z = 0 and z = m, two flats being parallel to the x axis. The thread is not modeled:
    the bore has the minor diameter of the thread. The chamfers of the corners are not modeled.

    Interfaces:

    - "face_a": plane, the face at z = 0, its normal along -z.
    - "face_b": plane, the face at z = m, its normal along z.
    - "thread": internal thread, from face_a to face_b.

    Detail levels:

    - ENVELOPE: a cylinder of the diameter across the corners.
    - SIMPLIFIED and DETAILED: the hexagonal prism with its bore.

    :param size: The size of the nut, for instance "M8".
    :param property_class: The property class: "6", "8" or "10" for steel, "A2-70" or "A4-70" for stainless steel. It
        gives the material of the nut, a typical grade of this class (:attr:`PROPERTY_CLASSES`).
    :param detail_level: The detail level of the solid of the nut.
    :param name: The name of the nut in the models. Defaults to its designation.
    """

    standard = "ISO 4032"
    # Typical material of each property class (ISO 898-2, ISO 3506-2), giving the mass and the color of the nut
    PROPERTY_CLASSES = {
        "6": get_material("C35"),
        "8": get_material("C45"),
        "10": get_material("C45"),
        "A2-70": get_material("X5CrNi18-10"),
        "A4-70": get_material("X2CrNiMo17-12-2"),
    }

    def __init__(
        self,
        size: str,
        property_class: str = "8",
        detail_level: DetailLevel = DetailLevel.SIMPLIFIED,
        name: str = "",
    ):
        if size not in iso_4032.DIMENSIONS:
            raise ValueError(f"Unknown size {size!r} for {self.standard}, available: {', '.join(iso_4032.DIMENSIONS)}")
        if property_class not in self.PROPERTY_CLASSES:
            raise ValueError(
                f"Unknown property class {property_class!r} for {self.standard}, "
                f"available: {', '.join(self.PROPERTY_CLASSES)}"
            )
        pitch, width_across_flats, height = iso_4032.DIMENSIONS[size]
        self.size = size
        self.property_class = property_class
        self.nominal_diameter = 1e-3 * float(size[1:])
        self.pitch = 1e-3 * pitch
        self.width_across_flats = 1e-3 * width_across_flats
        self.height = 1e-3 * height
        self.minor_diameter = self.nominal_diameter - MINOR_DIAMETER_RATIO * self.pitch
        StandardPart.__init__(
            self,
            self._solid(detail_level),
            self._interfaces(),
            detail_level=detail_level,
            material=self.PROPERTY_CLASSES[property_class],
            name=name,
        )

    @property
    def width_across_corners(self) -> float:
        """
        Theoretical width across the corners of the hexagon, s / cos 30°, in m.
        """
        return self.width_across_flats / math.cos(math.pi / 6)

    @property
    def designation(self) -> str:
        """
        Designation of the nut, for instance "ISO 4032 - M8 - 8".
        """
        return f"{self.standard} - {self.size} - {self.property_class}"

    def _interfaces(self):
        """
        Computes the interfaces of the nut, in its local frame.
        """
        return [
            PlaneInterface("face_a", axial_frame(0.0, reverse=True), "Face at z = 0"),
            PlaneInterface("face_b", axial_frame(self.height), "Face at z = m"),
            ThreadInterface(
                "thread",
                axial_frame(0.0),
                "Thread, from face_a to face_b",
                size=self.size,
                diameter=self.nominal_diameter,
                pitch=self.pitch,
                length=self.height,
                side=Side.INTERNAL,
            ),
        ]

    def _solid(self, detail_level: DetailLevel):
        """
        Computes the solid of the nut at a detail level, in its local frame.
        """
        if detail_level == DetailLevel.ENVELOPE:
            outer_contour = _circle_contour(0.5 * self.width_across_corners)
            inner_contours = []
        else:
            circumradius = 0.5 * self.width_across_corners
            # Two corners on the x axis: the flats between them are parallel to the x axis
            outer_contour = wires.ClosedPolygon2D(
                [
                    design3d.Point2D(circumradius * math.cos(i * math.pi / 3), circumradius * math.sin(i * math.pi / 3))
                    for i in range(6)
                ]
            )
            inner_contours = [_circle_contour(0.5 * self.minor_diameter)]
        return primitives3d.ExtrudedProfile(design3d.OXYZ, outer_contour, inner_contours, self.height)
