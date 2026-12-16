"""
Screws of the library: the sizes in increasing order along a line, one line per type.

The types are the property classes of the socket head cap screws and of the hexagon head bolts, each with its material.
The screws are about three diameters long, and have their head up.
"""

from parts_grid import AXIS_DOWN, parts_grid

from design3d.parts import DetailLevel
from design3d.parts.fasteners import HexagonHeadBolt, SocketHeadCapScrew
from design3d.parts.fasteners.screws import HeadedScrew


def usual_length(screw_class: type[HeadedScrew], size: str) -> float:
    """Nominal length of the standard the closest to three diameters."""
    return min(screw_class.standard_lengths(size), key=lambda length: abs(length - 3 * 1e-3 * float(size[1:])))


lines = {
    f"{screw_class.standard} - {property_class}": {
        size: screw_class(size, usual_length(screw_class, size), property_class, detail_level=DetailLevel.DETAILED)
        for size in screw_class.DIMENSIONS
    }
    for screw_class in (SocketHeadCapScrew, HexagonHeadBolt)
    for property_class in screw_class.PROPERTY_CLASSES
}

model = parts_grid(lines, "Screws", orientation=AXIS_DOWN)
model.babylonjs()
