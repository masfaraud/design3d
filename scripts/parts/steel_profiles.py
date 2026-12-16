"""
Steel profiles of the library: the sizes in increasing order along a line, one line per type.

The profiles are short lengths standing on their end, to show their sections. The hollow sections have one thickness by
size, and the angles too.
"""

from parts_grid import parts_grid

from design3d.parts.structures import (
    ChannelProfile,
    CircularHollowProfile,
    EqualAngleProfile,
    IProfile,
    SquareHollowProfile,
)

LENGTH = 0.3

types = {
    "IPE": (IProfile, "IPE"),
    "HEA": (IProfile, "HEA"),
    "HEB": (IProfile, "HEB"),
    "UPN": (ChannelProfile, "UPN"),
    "Equal angles": (EqualAngleProfile, "L"),
    "Square hollow sections": (SquareHollowProfile, "SHS"),
    "Circular hollow sections": (CircularHollowProfile, "CHS"),
}

lines = {}
for type_name, (profile_class, prefix) in types.items():
    # By nominal dimension: the first thickness of the angles and hollow sections is kept
    parts = {}
    for size in profile_class.DIMENSIONS:
        series, dimensions = size.split(" ")
        nominal_dimension = float(dimensions.split("x")[0])
        if series == prefix and nominal_dimension <= 600:
            parts.setdefault(nominal_dimension, profile_class(size, LENGTH))
    lines[type_name] = parts

model = parts_grid(lines, "Steel profiles")
model.babylonjs()
