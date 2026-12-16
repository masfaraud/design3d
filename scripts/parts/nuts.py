"""
Nuts of the library: the sizes in increasing order along a line, one line per type.

The types are the property classes of the hexagon nuts, each with its material.
"""

from parts_grid import parts_grid

from design3d.parts.data import iso_4032
from design3d.parts.fasteners import HexagonNut

lines = {
    f"{HexagonNut.standard} - {property_class}": {
        size: HexagonNut(size, property_class) for size in iso_4032.DIMENSIONS
    }
    for property_class in HexagonNut.PROPERTY_CLASSES
}

model = parts_grid(lines, "Nuts")
model.babylonjs()
