"""
Washers, built from the dimension tables of their standards.
"""

import design3d
from design3d import primitives3d
from design3d.parts.base import DetailLevel, StandardPart
from design3d.parts.data import iso_7089
from design3d.parts.interfaces import CylinderInterface, PlaneInterface, Side, axial_frame
from design3d.parts.materials import get_material


class PlainWasher(StandardPart):
    """
    Plain washer, normal series, product grade A, ISO 7089.

    The local frame of the washer has its origin at the center of one of its faces, "face_a", and its w axis along the
    washer axis: the washer lies between z = 0 and z = h. The washer is a ring at all the detail levels, its chamfers
    being not modeled.

    Interfaces:

    - "face_a": plane, the face at z = 0, its normal along -z.
    - "face_b": plane, the face at z = h, its normal along z.
    - "bore": internal cylinder of the inside diameter, from face_a to face_b.

    :param size: The size of the thread of the screw the washer is for, for instance "M8".
    :param hardness_class: The hardness class: "200 HV" or "300 HV" for steel, "A2" or "A4" for stainless steel. It
        gives the material of the washer, a typical grade of this class (:attr:`HARDNESS_CLASSES`).
    :param detail_level: The detail level of the solid of the washer.
    :param name: The name of the washer in the models. Defaults to its designation.
    """

    standard = "ISO 7089"
    # Typical material of each hardness class, giving the mass and the color of the washer
    HARDNESS_CLASSES = {
        "200 HV": get_material("S235JR"),
        "300 HV": get_material("C45"),
        "A2": get_material("X5CrNi18-10"),
        "A4": get_material("X2CrNiMo17-12-2"),
    }

    def __init__(
        self,
        size: str,
        hardness_class: str = "200 HV",
        detail_level: DetailLevel = DetailLevel.SIMPLIFIED,
        name: str = "",
    ):
        if size not in iso_7089.DIMENSIONS:
            raise ValueError(f"Unknown size {size!r} for {self.standard}, available: {', '.join(iso_7089.DIMENSIONS)}")
        if hardness_class not in self.HARDNESS_CLASSES:
            raise ValueError(
                f"Unknown hardness class {hardness_class!r} for {self.standard}, "
                f"available: {', '.join(self.HARDNESS_CLASSES)}"
            )
        inside_diameter, outside_diameter, thickness = iso_7089.DIMENSIONS[size]
        self.size = size
        self.hardness_class = hardness_class
        self.inside_diameter = 1e-3 * inside_diameter
        self.outside_diameter = 1e-3 * outside_diameter
        self.thickness = 1e-3 * thickness
        StandardPart.__init__(
            self,
            self._solid(),
            self._interfaces(),
            detail_level=detail_level,
            material=self.HARDNESS_CLASSES[hardness_class],
            name=name,
        )

    @property
    def designation(self) -> str:
        """
        Designation of the washer, for instance "ISO 7089 - 8 - 200 HV", the size being the thread diameter in mm.
        """
        return f"{self.standard} - {self.size[1:]} - {self.hardness_class}"

    def _interfaces(self):
        """
        Computes the interfaces of the washer, in its local frame.
        """
        return [
            PlaneInterface("face_a", axial_frame(0.0, reverse=True), "Face at z = 0"),
            PlaneInterface("face_b", axial_frame(self.thickness), "Face at z = h"),
            CylinderInterface(
                "bore",
                axial_frame(0.0),
                "Bore, from face_a to face_b",
                diameter=self.inside_diameter,
                length=self.thickness,
                side=Side.INTERNAL,
            ),
        ]

    def _solid(self):
        """
        Computes the solid of the washer, in its local frame.
        """
        # The hollow cylinder is centered on its frame
        frame = design3d.OXYZ.translation(design3d.Vector3D(0.0, 0.0, 0.5 * self.thickness))
        return primitives3d.HollowCylinder(
            frame, 0.5 * self.inside_diameter, 0.5 * self.outside_diameter, self.thickness
        )
