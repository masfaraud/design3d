"""
Materials of the standard parts, named by their standard designations.

Each material gives its density, for the mass of the parts, its color in the views, and its elastic and strength
properties for the checks. Materials are found by designation or by number with :func:`get_material`, for instance
``get_material("S355J2")``, ``get_material("1.4301")`` or ``get_material("EN AW-6082 T6")``.

The strengths are the minimum values of the standards, for the condition and the dimension range given by
:attr:`Material.condition`: they decrease for thicker products, and the standard of the material must be checked for
other dimensions. They are None where the standard gives no single value, for instance for the case hardening steels
whose strength depends on their heat treatment. The moduli are typical values, the standards giving none.
"""

from dataclasses import dataclass
from enum import Enum

# Units of the tables below, converted to SI
_MPA = 1e6
_GPA = 1e9


class MaterialFamily(Enum):
    """
    Family of a material, to filter the catalog with :func:`materials_of_family`.
    """

    STRUCTURAL_STEEL = "Structural steel"
    ENGINEERING_STEEL = "Engineering steel"
    STAINLESS_STEEL = "Stainless steel"
    CAST_IRON = "Cast iron"
    WROUGHT_ALUMINIUM_ALLOY = "Wrought aluminium alloy"
    CAST_ALUMINIUM_ALLOY = "Cast aluminium alloy"
    COPPER = "Copper"
    COPPER_ALLOY = "Copper alloy"
    REINFORCING_STEEL = "Reinforcing steel"
    CONCRETE = "Concrete"
    TIMBER = "Timber"
    OTHER = "Other"


@dataclass(frozen=True)
class Material:
    """
    Material of a part, giving its mass, its color in the views and its mechanical properties.

    :param name: The designation of the material in its standard, for instance "S235JR" or "EN AW-6082 T6".
    :param density: The density, in kg/m³.
    :param color: The RGB color of the material in the views, each component between 0 and 1.
    :param number: The number of the material in its standard, for instance "1.0038" or "CW614N".
    :param standard: The standard defining the material and the values of its strengths.
    :param family: The family of the material.
    :param young_modulus: The Young's modulus, in Pa. Typical value.
    :param poisson_ratio: The Poisson's ratio. Typical value.
    :param yield_strength: The minimum yield strength (ReH or Rp0.2), in Pa, None if not given by the standard.
    :param tensile_strength: The minimum tensile strength Rm, in Pa, None if not given by the standard.
    :param compressive_strength: The characteristic compressive strength, in Pa, for the concretes (cylinder strength
        fck) and the timbers (parallel to the grain). None for the metals.
    :param condition: The condition and the dimension range for which the strengths are given.
    """

    name: str
    density: float
    color: tuple[float, float, float]
    number: str = ""
    standard: str = ""
    family: MaterialFamily = MaterialFamily.OTHER
    young_modulus: float | None = None
    poisson_ratio: float | None = None
    yield_strength: float | None = None
    tensile_strength: float | None = None
    condition: str = ""
    compressive_strength: float | None = None


# Colors of the families in the views
_STEEL_COLOR = (0.35, 0.36, 0.38)
_STAINLESS_STEEL_COLOR = (0.72, 0.73, 0.75)
_CAST_IRON_COLOR = (0.25, 0.25, 0.26)
_ALUMINIUM_COLOR = (0.80, 0.81, 0.83)
_COPPER_COLOR = (0.72, 0.45, 0.20)
_BRASS_COLOR = (0.80, 0.65, 0.30)
_BRONZE_COLOR = (0.70, 0.50, 0.25)
_REINFORCING_STEEL_COLOR = (0.45, 0.30, 0.22)
_CONCRETE_COLOR = (0.66, 0.65, 0.62)
_TIMBER_COLOR = (0.82, 0.64, 0.40)


def _steel(name, number, standard, family, yield_strength, tensile_strength, condition, density=7850.0):
    """Steel with the moduli shared by the carbon and low alloy steels."""
    color = _STAINLESS_STEEL_COLOR if family == MaterialFamily.STAINLESS_STEEL else _STEEL_COLOR
    young_modulus = 200.0 if family == MaterialFamily.STAINLESS_STEEL else 210.0
    return Material(
        name,
        density,
        color,
        number,
        standard,
        family,
        young_modulus * _GPA,
        0.3,
        None if yield_strength is None else yield_strength * _MPA,
        None if tensile_strength is None else tensile_strength * _MPA,
        condition,
    )


def _material(
    name,
    number,
    standard,
    family,
    density,
    color,
    young_modulus,
    poisson_ratio,
    yield_strength,
    tensile_strength,
    condition,
):
    """Material with its moduli in GPa and its strengths in MPa."""
    return Material(
        name,
        density,
        color,
        number,
        standard,
        family,
        young_modulus * _GPA,
        poisson_ratio,
        None if yield_strength is None else yield_strength * _MPA,
        None if tensile_strength is None else tensile_strength * _MPA,
        condition,
    )


def _concrete(name, strength, young_modulus):
    """Concrete of normal weight, its density being the one of the reinforced concrete."""
    return Material(
        name,
        2500.0,
        _CONCRETE_COLOR,
        standard="EN 1992-1-1",
        family=MaterialFamily.CONCRETE,
        young_modulus=young_modulus * _GPA,
        poisson_ratio=0.2,
        condition="At 28 days, reinforced, uncracked",
        compressive_strength=strength * _MPA,
    )


def _timber(name, standard, density, young_modulus, tensile_strength, compressive_strength):
    """Timber, with its mean density, and its modulus and strengths parallel to the grain."""
    return Material(
        name,
        density,
        _TIMBER_COLOR,
        standard=standard,
        family=MaterialFamily.TIMBER,
        young_modulus=young_modulus * _GPA,
        tensile_strength=tensile_strength * _MPA,
        condition="Parallel to the grain",
        compressive_strength=compressive_strength * _MPA,
    )


_STRUCTURAL = MaterialFamily.STRUCTURAL_STEEL
_ENGINEERING = MaterialFamily.ENGINEERING_STEEL
_STAINLESS = MaterialFamily.STAINLESS_STEEL
_CAST_IRON = MaterialFamily.CAST_IRON
_WROUGHT_ALUMINIUM = MaterialFamily.WROUGHT_ALUMINIUM_ALLOY
_CAST_ALUMINIUM = MaterialFamily.CAST_ALUMINIUM_ALLOY
_COPPER = MaterialFamily.COPPER
_COPPER_ALLOY = MaterialFamily.COPPER_ALLOY

_CATALOG = [
    # Non-alloy structural steels, EN 10025-2, thickness up to 16 mm
    _steel("S235JR", "1.0038", "EN 10025-2", _STRUCTURAL, 235, 360, "Hot rolled, t ≤ 16 mm"),
    _steel("S235J2", "1.0117", "EN 10025-2", _STRUCTURAL, 235, 360, "Hot rolled, t ≤ 16 mm"),
    _steel("S275JR", "1.0044", "EN 10025-2", _STRUCTURAL, 275, 410, "Hot rolled, t ≤ 16 mm"),
    _steel("S355JR", "1.0045", "EN 10025-2", _STRUCTURAL, 355, 470, "Hot rolled, t ≤ 16 mm"),
    _steel("S355J2", "1.0577", "EN 10025-2", _STRUCTURAL, 355, 470, "Hot rolled, t ≤ 16 mm"),
    # Steels for quenching and tempering, EN 10083-2 and EN 10083-3, quenched and tempered, diameter up to 16 mm
    _steel("C35", "1.0501", "EN 10083-2", _ENGINEERING, 430, 630, "Quenched and tempered, d ≤ 16 mm"),
    _steel("C45", "1.0503", "EN 10083-2", _ENGINEERING, 490, 700, "Quenched and tempered, d ≤ 16 mm"),
    _steel("C60", "1.0601", "EN 10083-2", _ENGINEERING, 580, 850, "Quenched and tempered, d ≤ 16 mm"),
    _steel("25CrMo4", "1.7218", "EN 10083-3", _ENGINEERING, 700, 900, "Quenched and tempered, d ≤ 16 mm"),
    _steel("42CrMo4", "1.7225", "EN 10083-3", _ENGINEERING, 900, 1100, "Quenched and tempered, d ≤ 16 mm"),
    _steel("34CrNiMo6", "1.6582", "EN 10083-3", _ENGINEERING, 1000, 1200, "Quenched and tempered, d ≤ 16 mm"),
    # Case hardening, bearing and free-cutting steels: strengths given by the heat treatment or the product
    _steel("16MnCr5", "1.7131", "EN 10084", _ENGINEERING, None, None, "Strength given by the heat treatment"),
    _steel("20MnCr5", "1.7147", "EN 10084", _ENGINEERING, None, None, "Strength given by the heat treatment"),
    _steel("100Cr6", "1.3505", "ISO 683-17", _ENGINEERING, None, None, "Strength given by the heat treatment", 7810.0),
    _steel("11SMnPb30", "1.0718", "EN 10087", _ENGINEERING, None, None, "Strength given by the product"),
    # Stainless steels, EN 10088-3 bars, annealed (martensitic: quenched and tempered), diameter up to 160 mm
    _steel("X5CrNi18-10", "1.4301", "EN 10088-3", _STAINLESS, 190, 500, "Annealed bars", 7900.0),
    _steel("X2CrNi18-9", "1.4307", "EN 10088-3", _STAINLESS, 175, 450, "Annealed bars", 7900.0),
    _steel("X2CrNiMo17-12-2", "1.4404", "EN 10088-3", _STAINLESS, 200, 500, "Annealed bars", 8000.0),
    _steel("X6Cr17", "1.4016", "EN 10088-3", _STAINLESS, 240, 400, "Annealed bars, d ≤ 100 mm", 7700.0),
    _steel("X20Cr13", "1.4021", "EN 10088-3", _STAINLESS, 500, 700, "Quenched and tempered QT700 bars", 7700.0),
    # Grey and spheroidal graphite cast irons, EN 1561 and EN 1563, separately cast samples
    _material("EN-GJL-200", "5.1300", "EN 1561", _CAST_IRON, 7200.0, _CAST_IRON_COLOR, 100, 0.26, None, 200, "Cast"),
    _material("EN-GJL-250", "5.1301", "EN 1561", _CAST_IRON, 7200.0, _CAST_IRON_COLOR, 110, 0.26, None, 250, "Cast"),
    _material("EN-GJL-300", "5.1302", "EN 1561", _CAST_IRON, 7250.0, _CAST_IRON_COLOR, 113, 0.26, None, 300, "Cast"),
    _material("EN-GJS-400-15", "5.3106", "EN 1563", _CAST_IRON, 7100.0, _CAST_IRON_COLOR, 169, 0.275, 250, 400, "Cast"),
    _material("EN-GJS-500-7", "5.3200", "EN 1563", _CAST_IRON, 7100.0, _CAST_IRON_COLOR, 169, 0.275, 320, 500, "Cast"),
    _material("EN-GJS-600-3", "5.3201", "EN 1563", _CAST_IRON, 7200.0, _CAST_IRON_COLOR, 174, 0.275, 370, 600, "Cast"),
    _material("EN-GJS-700-2", "5.3300", "EN 1563", _CAST_IRON, 7200.0, _CAST_IRON_COLOR, 176, 0.275, 420, 700, "Cast"),
    # Wrought aluminium alloys, EN 485-2 sheets (t ≤ 1.5 mm) and EN 755-2 extruded products
    _material(
        "EN AW-1050A H14",
        "EN AW-1050A",
        "EN 485-2",
        _WROUGHT_ALUMINIUM,
        2710.0,
        _ALUMINIUM_COLOR,
        69,
        0.33,
        85,
        105,
        "Sheet, half hard, t ≤ 1.5 mm",
    ),  # fmt: skip
    _material(
        "EN AW-2017A T4",
        "EN AW-2017A",
        "EN 755-2",
        _WROUGHT_ALUMINIUM,
        2790.0,
        _ALUMINIUM_COLOR,
        72,
        0.33,
        250,
        390,
        "Extruded bars, d ≤ 75 mm",
    ),  # fmt: skip
    _material(
        "EN AW-2024 T3",
        "EN AW-2024",
        "EN 485-2",
        _WROUGHT_ALUMINIUM,
        2780.0,
        _ALUMINIUM_COLOR,
        73,
        0.33,
        290,
        435,
        "Sheet, t ≤ 1.5 mm",
    ),  # fmt: skip
    _material(
        "EN AW-5083 H111",
        "EN AW-5083",
        "EN 485-2",
        _WROUGHT_ALUMINIUM,
        2660.0,
        _ALUMINIUM_COLOR,
        71,
        0.33,
        125,
        275,
        "Sheet, annealed, t ≤ 50 mm",
    ),  # fmt: skip
    _material(
        "EN AW-5754 H111",
        "EN AW-5754",
        "EN 485-2",
        _WROUGHT_ALUMINIUM,
        2670.0,
        _ALUMINIUM_COLOR,
        70,
        0.33,
        80,
        190,
        "Sheet, annealed, t ≤ 100 mm",
    ),  # fmt: skip
    _material(
        "EN AW-6060 T6",
        "EN AW-6060",
        "EN 755-2",
        _WROUGHT_ALUMINIUM,
        2700.0,
        _ALUMINIUM_COLOR,
        69,
        0.33,
        150,
        190,
        "Extruded profiles, t ≤ 3 mm",
    ),  # fmt: skip
    _material(
        "EN AW-6061 T6",
        "EN AW-6061",
        "EN 485-2",
        _WROUGHT_ALUMINIUM,
        2700.0,
        _ALUMINIUM_COLOR,
        69,
        0.33,
        240,
        290,
        "Sheet, t ≤ 1.5 mm",
    ),  # fmt: skip
    _material(
        "EN AW-6082 T6",
        "EN AW-6082",
        "EN 485-2",
        _WROUGHT_ALUMINIUM,
        2700.0,
        _ALUMINIUM_COLOR,
        70,
        0.33,
        260,
        310,
        "Sheet, t ≤ 1.5 mm",
    ),  # fmt: skip
    _material(
        "EN AW-7075 T6",
        "EN AW-7075",
        "EN 485-2",
        _WROUGHT_ALUMINIUM,
        2810.0,
        _ALUMINIUM_COLOR,
        72,
        0.33,
        460,
        525,
        "Sheet, t ≤ 1.5 mm",
    ),  # fmt: skip
    # Cast aluminium alloys, EN 1706, separately cast samples
    _material(
        "EN AC-42100 T6",
        "EN AC-42100",
        "EN 1706",
        _CAST_ALUMINIUM,
        2680.0,
        _ALUMINIUM_COLOR,
        72,
        0.33,
        210,
        290,
        "Permanent mold cast, AlSi7Mg0.3",
    ),  # fmt: skip
    _material(
        "EN AC-44200 F",
        "EN AC-44200",
        "EN 1706",
        _CAST_ALUMINIUM,
        2650.0,
        _ALUMINIUM_COLOR,
        75,
        0.33,
        70,
        150,
        "Sand cast, AlSi12(a)",
    ),  # fmt: skip
    # Copper and copper alloys, EN 12163/12164 (wrought) and EN 1982 (cast): strengths given by the temper
    _material("Cu-ETP", "CW004A", "EN 13601", _COPPER, 8930.0, _COPPER_COLOR, 125, 0.34, None, None, "By temper"),
    _material("CuZn37", "CW508L", "EN 12163", _COPPER_ALLOY, 8440.0, _BRASS_COLOR, 110, 0.35, None, None, "By temper"),
    _material(
        "CuZn39Pb3", "CW614N", "EN 12164", _COPPER_ALLOY, 8470.0, _BRASS_COLOR, 96, 0.35, None, None, "By temper"
    ),
    _material("CuSn8", "CW453K", "EN 12163", _COPPER_ALLOY, 8800.0, _BRONZE_COLOR, 115, 0.34, None, None, "By temper"),
    _material(
        "CuAl10Ni5Fe4", "CW307G", "EN 12163", _COPPER_ALLOY, 7600.0, _BRONZE_COLOR, 120, 0.32, None, None, "By temper"
    ),
    _material("CuBe2", "CW101C", "EN 12163", _COPPER_ALLOY, 8260.0, _COPPER_COLOR, 130, 0.3, None, None, "By temper"),
    _material(
        "CuNi10Fe1Mn", "CW352H", "EN 12163", _COPPER_ALLOY, 8900.0, _COPPER_COLOR, 135, 0.34, None, None, "By temper"
    ),
    _material("CuSn12-C", "CC483K", "EN 1982", _COPPER_ALLOY, 8700.0, _BRONZE_COLOR, 95, 0.34, None, None, "Cast"),
    _material("CuSn5Zn5Pb5-C", "CC491K", "EN 1982", _COPPER_ALLOY, 8800.0, _BRONZE_COLOR, 90, 0.34, None, None, "Cast"),
    # Reinforcing steel, EN 1992-1-1 annex C: class B, tensile strength at least 1.08 times the yield strength
    _material(
        "B500B",
        "1.0439",
        "EN 10080",
        MaterialFamily.REINFORCING_STEEL,
        7850.0,
        _REINFORCING_STEEL_COLOR,
        200,
        0.3,
        500,
        540,
        "Ribbed bars",
    ),  # fmt: skip
    # Concretes, by cylinder / cube strength, with their secant modulus Ecm
    _concrete("C20/25", 20, 30),
    _concrete("C25/30", 25, 31),
    _concrete("C30/37", 30, 33),
    _concrete("C35/45", 35, 34),
    _concrete("C40/50", 40, 35),
    _concrete("C50/60", 50, 37),
    # Softwood and homogeneous glued laminated timber
    _timber("C24", "EN 338", 420.0, 11.0, 14.5, 21),
    _timber("GL24h", "EN 14080", 420.0, 11.5, 19.2, 24),
    _timber("GL28h", "EN 14080", 460.0, 12.6, 22.3, 28),
]

#: Catalog of the materials, by designation
MATERIALS: dict[str, Material] = {material.name: material for material in _CATALOG}

# Lookup by designation or number, ignoring the case
_INDEX = {key.casefold(): material for material in _CATALOG for key in (material.name, material.number) if key}


def get_material(name: str) -> Material:
    """
    Gets a material of the catalog by its designation or its number, ignoring the case.

    :param name: The designation, for instance "S355J2", or the number, for instance "1.0577".
    :return: The material.
    :raises KeyError: If no material of the catalog has this designation or number. The message lists the designations.
    """
    try:
        return _INDEX[name.strip().casefold()]
    except KeyError:
        raise KeyError(f"Unknown material {name!r}, available: {', '.join(MATERIALS)}") from None


def materials_of_family(family: MaterialFamily) -> list[Material]:
    """
    Gives the materials of the catalog of a family.

    :param family: The family of the materials.
    :return: The materials of this family, in the order of the catalog.
    """
    return [material for material in _CATALOG if material.family == family]
