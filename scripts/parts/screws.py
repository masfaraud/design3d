"""
Screws of the library: the sizes in increasing order along a line, one line per type.

The types are the property classes of the socket head cap screws, each with its material. The screws are about three
diameters long, and have their head up to show their socket.
"""

from parts_grid import AXIS_DOWN, parts_grid

from design3d.parts import DetailLevel
from design3d.parts.data import iso_4762
from design3d.parts.fasteners import SocketHeadCapScrew


def usual_length(size: str) -> float:
    """Nominal length of the standard the closest to three diameters."""
    return min(SocketHeadCapScrew.standard_lengths(size), key=lambda length: abs(length - 3 * 1e-3 * float(size[1:])))


lines = {
    f"{SocketHeadCapScrew.standard} - {property_class}": {
        size: SocketHeadCapScrew(size, usual_length(size), property_class, detail_level=DetailLevel.DETAILED)
        for size in iso_4762.DIMENSIONS
    }
    for property_class in SocketHeadCapScrew.PROPERTY_CLASSES
}

model = parts_grid(lines, "Screws", orientation=AXIS_DOWN)
model.babylonjs()
