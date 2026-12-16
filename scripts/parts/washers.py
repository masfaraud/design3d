"""
Washers of the library: the sizes in increasing order along a line, one line per type.

The types are the hardness classes of the plain washers, each with its material.
"""

from parts_grid import parts_grid

from design3d.parts.data import iso_7089
from design3d.parts.fasteners import PlainWasher

lines = {
    f"{PlainWasher.standard} - {hardness_class}": {
        size: PlainWasher(size, hardness_class) for size in iso_7089.DIMENSIONS
    }
    for hardness_class in PlainWasher.HARDNESS_CLASSES
}

model = parts_grid(lines, "Washers")
model.babylonjs()
