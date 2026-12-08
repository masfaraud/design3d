"""
Library of standard parts: parametric solids built from the dimension tables of the standards.

Each part is a :class:`design3d.parts.base.StandardPart`: it has a designation, a detail level, a material from
:mod:`design3d.parts.materials` and named interfaces, and gives its solids in its own frame. The parts are grouped
by theme in subpackages, for instance :mod:`design3d.parts.fasteners`.
"""

from design3d.parts.base import CustomPart, DetailLevel, Part, StandardPart
from design3d.parts.interfaces import (
    Compatibility,
    CylinderInterface,
    Interface,
    JointType,
    PlaneInterface,
    Side,
    ThreadInterface,
    axial_frame,
    check_compatibility,
)
from design3d.parts.materials import MATERIALS, Material, MaterialFamily, get_material, materials_of_family

__all__ = [
    "MATERIALS",
    "Compatibility",
    "CustomPart",
    "CylinderInterface",
    "DetailLevel",
    "Interface",
    "JointType",
    "Material",
    "MaterialFamily",
    "Part",
    "PlaneInterface",
    "Side",
    "StandardPart",
    "ThreadInterface",
    "axial_frame",
    "check_compatibility",
    "get_material",
    "materials_of_family",
]
