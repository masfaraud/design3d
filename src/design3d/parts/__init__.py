"""
Library of standard parts: parametric solids built from the dimension tables of the standards.

Each standard part is a :class:`design3d.parts.base.StandardPart`: it has a designation, a detail level, a material from
:mod:`design3d.parts.materials` and named interfaces, and gives its solid in its own frame. The parts are grouped
by theme in subpackages, for instance :mod:`design3d.parts.fasteners`. The parts designed by the user are made
with :class:`design3d.parts.base.Part`, used as is or subclassed.
"""

from design3d.parts.base import DetailLevel, Part, StandardPart
from design3d.parts.bill_of_materials import BillOfMaterials, BillOfMaterialsLine, bill_of_materials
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
from design3d.parts.mating import MateSolution, MateSolver

__all__ = [
    "MATERIALS",
    "BillOfMaterials",
    "BillOfMaterialsLine",
    "Compatibility",
    "CylinderInterface",
    "DetailLevel",
    "Interface",
    "JointType",
    "MateSolution",
    "MateSolver",
    "Material",
    "MaterialFamily",
    "Part",
    "PlaneInterface",
    "Side",
    "StandardPart",
    "ThreadInterface",
    "axial_frame",
    "bill_of_materials",
    "check_compatibility",
    "get_material",
    "materials_of_family",
]
