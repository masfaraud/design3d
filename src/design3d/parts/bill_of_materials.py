"""
Bill of materials and mass of the assemblies of parts.
"""

from dataclasses import dataclass, field

from design3d.parts.base import Part
from design3d.parts.materials import Material


@dataclass
class BillOfMaterialsLine:
    """
    Line of a bill of materials: identical parts.

    :param designation: The designation of the parts.
    :param material: The material of the parts.
    :param unit_mass: The mass of one part, in kg.
    :param quantity: The number of parts.
    """

    designation: str
    material: Material
    unit_mass: float
    quantity: int = 1

    @property
    def mass(self) -> float:
        """
        Mass of all the parts of the line, in kg.
        """
        return self.quantity * self.unit_mass


@dataclass
class BillOfMaterials:
    """
    Parts of an assembly, counted by designation.

    :param lines: The lines, in the order where the parts are found in the assembly.
    :param without_material: The names of the components that are not parts, such as plain shells. They have no
        material, and are not counted in the mass.
    """

    lines: list[BillOfMaterialsLine] = field(default_factory=list)
    without_material: list[str] = field(default_factory=list)

    @property
    def mass(self) -> float:
        """
        Mass of all the parts, in kg. It does not include the components of :attr:`without_material`.
        """
        return sum(line.mass for line in self.lines)

    def __str__(self):
        rows = [
            f"{line.quantity} x {line.designation} ({line.material.name}): {line.mass:.4g} kg" for line in self.lines
        ]
        rows.append(f"Total: {self.mass:.4g} kg")
        if self.without_material:
            rows.append(f"Without material, not in the total: {', '.join(self.without_material)}")
        return "\n".join(rows)


def _components(model) -> list | None:
    """Components of an assembly, primitives of a compound or of a volume model, None for the other objects."""
    if hasattr(model, "components"):
        return model.components
    if model.__class__.__name__ in ("Compound", "VolumeModel"):
        return model.primitives
    return None


def bill_of_materials(model) -> BillOfMaterials:
    """
    Gives the bill of materials of a model, going through its sub-assemblies.

    The parts are on the same line if they have the same designation, material and mass: two custom parts of the same
    name but of different shapes are kept apart.

    :param model: An assembly, a compound, a volume model or a part.
    :return: The bill of materials.
    """
    bill = BillOfMaterials()
    lines: dict[tuple, BillOfMaterialsLine] = {}

    def collect(item):
        if isinstance(item, Part):
            mass = item.mass()
            key = (item.designation, item.material.name, f"{mass:.6g}")
            if key in lines:
                lines[key].quantity += 1
            else:
                lines[key] = BillOfMaterialsLine(item.designation, item.material, mass)
            return
        components = _components(item)
        if components is None:
            bill.without_material.append(getattr(item, "name", "") or item.__class__.__name__)
            return
        for component in components:
            collect(component)

    collect(model)
    bill.lines = list(lines.values())
    return bill
