"""
Reinforcing bars of concrete.
"""

import math

import design3d
from design3d import curves, edges, primitives3d, wires
from design3d.parts.base import DetailLevel, StandardPart
from design3d.parts.data import en_10080
from design3d.parts.interfaces import CylinderInterface, PlaneInterface, Side, axial_frame
from design3d.parts.materials import Material, get_material


class ReinforcingBar(StandardPart):
    """
    Straight ribbed reinforcing bar, EN 10080.

    The local frame of the bar has its origin at the center of one of its ends and its w axis along the bar, which
    lies between z = 0 and z = length. The ribs are not modeled: the bar is a cylinder of the nominal diameter, giving
    its nominal mass, at all the detail levels.

    Interfaces:

    - "start" and "end": planes, the ends at z = 0 and z = length, their normals pointing out of the bar.
    - "outside": external cylinder of the nominal diameter.

    :param diameter: The nominal diameter of the bar, in m.
    :param length: The length of the bar, in m.
    :param material: The reinforcing steel. Defaults to B500B.
    :param detail_level: The detail level of the solid of the bar.
    :param name: The name of the bar in the models. Defaults to its designation.
    """

    standard = "EN 10080"

    def __init__(
        self,
        diameter: float,
        length: float,
        material: Material = get_material("B500B"),
        detail_level: DetailLevel = DetailLevel.SIMPLIFIED,
        name: str = "",
    ):
        if not any(math.isclose(diameter, standard_diameter) for standard_diameter in self.standard_diameters()):
            raise ValueError(
                f"The diameter {diameter} m is not a nominal diameter of {self.standard}, available (m): "
                f"{', '.join(f'{standard_diameter:g}' for standard_diameter in self.standard_diameters())}"
            )
        if length <= 0.0:
            raise ValueError(f"The length of a bar must be positive, got {length} m")
        self.diameter = diameter
        self.length = length
        section = wires.Contour2D([edges.FullArc2D.from_curve(curves.Circle2D(design3d.OXY, 0.5 * diameter))])
        interfaces = [
            PlaneInterface("start", axial_frame(0.0, reverse=True), "End at z = 0"),
            PlaneInterface("end", axial_frame(length), "End at z = length"),
            CylinderInterface("outside", axial_frame(0.0), diameter=diameter, length=length, side=Side.EXTERNAL),
        ]
        StandardPart.__init__(
            self,
            primitives3d.ExtrudedProfile(design3d.OXYZ, section, [], length),
            interfaces,
            detail_level=detail_level,
            material=material,
            name=name,
        )

    @staticmethod
    def standard_diameters() -> list[float]:
        """
        Gives the nominal diameters of the standard, in m, in increasing order.
        """
        return [1e-3 * diameter for diameter in en_10080.DIAMETERS]

    @property
    def designation(self) -> str:
        """
        Designation of the bar, with its diameter and length in mm, for instance "EN 10080 - Ø12 x 3000 - B500B".
        """
        return f"{self.standard} - Ø{1e3 * self.diameter:g} x {1e3 * self.length:g} - {self.material.name}"
