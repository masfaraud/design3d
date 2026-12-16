"""
Grid of standard parts, shared by the scripts of this folder: one line per type, one column per size.
"""

import design3d as d3d
from design3d.core import Assembly, VolumeModel
from design3d.parts import Part

# Space between two parts of a line, as a fraction of their widths, and between two lines, of the largest width
COLUMN_GAP = 0.3
LINE_GAP = 0.4
# Orientation of the parts in the grid: their axis up, or down to show the head of the screws from above
AXIS_UP = d3d.OXYZ
AXIS_DOWN = d3d.Frame3D(d3d.O3D, d3d.X3D, -d3d.Y3D, -d3d.Z3D)


def parts_grid(lines: dict[str, dict[str, Part]], name: str, orientation: d3d.Frame3D = AXIS_UP) -> VolumeModel:
    """
    Places parts on a grid: the sizes go along x, the types along -y, each type being an assembly of the model.

    The columns are as wide as their largest part. A type can miss some sizes: their places stay empty.

    :param lines: The parts by type, then by size. The sizes are in increasing order.
    :param name: The name of the model.
    :param orientation: The orientation of the parts, whose axis is the z axis of their local frame.
    """
    widths: dict[str, float] = {}
    for parts in lines.values():
        for size, part in parts.items():
            box = part.bounding_box
            widths[size] = max(widths.get(size, 0.0), box.xmax - box.xmin, box.ymax - box.ymin)
    # Columns by increasing width, so that a size missing in the first type still comes at its place
    abscissas, x = {}, 0.0
    for size, width in sorted(widths.items(), key=lambda column: column[1]):
        abscissas[size] = x + 0.5 * width
        x += (1 + COLUMN_GAP) * width
    line_pitch = (1 + LINE_GAP) * max(widths.values())
    assemblies = []
    for i, (type_name, parts) in enumerate(lines.items()):
        positions = [orientation.translation(d3d.Vector3D(abscissas[size], -i * line_pitch, 0.0)) for size in parts]
        assemblies.append(Assembly(list(parts.values()), positions, name=type_name))
    return VolumeModel(assemblies, name=name)
