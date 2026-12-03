"""
Conductors of the substation: currents, short-circuit forces, and choice of the rigid tubes and flexible conductors.

The catalogues are simplified: aluminium tubes of EN 755-8 and AAAC (aluminium alloy) conductors of EN 50182, with
approximate permanent currents for an outdoor installation at 35 degC with sun and some wind.

All the values are in SI units (m, kg, N, A, Pa).
"""

import math
from dataclasses import dataclass

GRAVITY = 9.81
VACUUM_PERMEABILITY = 4e-7 * math.pi
ALUMINIUM_DENSITY = 2700.0
ALUMINIUM_YOUNG_MODULUS = 70e9
# Proof stress Rp0.2 of the 6101 T6 alloy of the tubes
ALUMINIUM_PROOF_STRESS = 160e6
ALUMINIUM_COLOR = (0.80, 0.82, 0.84)


@dataclass
class ShortCircuit:
    """
    Three-phase short-circuit at the substation (IEC 60909 and IEC 60865-1).

    :param initial_current: initial symmetrical short-circuit current Ik".
    :param peak_factor: factor kappa of the peak current, 1.8 in the high voltage networks (X/R about 14).
    """

    initial_current: float
    peak_factor: float = 1.8

    @property
    def peak_current(self) -> float:
        """Peak short-circuit current ip = kappa sqrt(2) Ik"."""
        return self.peak_factor * math.sqrt(2.0) * self.initial_current

    def force_per_length(self, phase_spacing: float) -> float:
        """
        Largest electromagnetic force per length between parallel conductors, on the middle one of three conductors
        in a plane: F' = mu0 / (2 pi) * sqrt(3) / 2 * ip^2 / a (IEC 60865-1).
        """
        return VACUUM_PERMEABILITY / (2.0 * math.pi) * math.sqrt(3.0) / 2.0 * self.peak_current**2 / phase_spacing


@dataclass
class Tube:
    """
    Rigid aluminium tube.

    :param outer_diameter: outer diameter.
    :param thickness: wall thickness.
    :param rated_current: permanent current.
    """

    outer_diameter: float
    thickness: float
    rated_current: float

    @property
    def name(self) -> str:
        return f"Al tube {self.outer_diameter * 1e3:.0f}x{self.thickness * 1e3:.0f}"

    @property
    def radius(self) -> float:
        return 0.5 * self.outer_diameter

    @property
    def inner_diameter(self) -> float:
        return self.outer_diameter - 2.0 * self.thickness

    @property
    def section(self) -> float:
        return math.pi / 4.0 * (self.outer_diameter**2 - self.inner_diameter**2)

    @property
    def weight_per_length(self) -> float:
        return ALUMINIUM_DENSITY * self.section * GRAVITY

    @property
    def second_moment(self) -> float:
        return math.pi / 64.0 * (self.outer_diameter**4 - self.inner_diameter**4)

    @property
    def section_modulus(self) -> float:
        return 2.0 * self.second_moment / self.outer_diameter

    def deflection(self, span: float) -> float:
        """Deflection under its own weight of a tube simply supported at both ends."""
        return 5.0 * self.weight_per_length * span**4 / (384.0 * ALUMINIUM_YOUNG_MODULUS * self.second_moment)

    def short_circuit_stress(self, force_per_length: float, span: float) -> float:
        """
        Bending stress of a tube simply supported at both ends under the short-circuit force, without dynamic
        factors (V_sigma = V_r = 1, beta = 1).
        """
        return force_per_length * span**2 / (8.0 * self.section_modulus)

    def is_suitable(self, current: float, span: float, force_per_length: float) -> bool:
        """
        Carries the current, deflects less than 1/200 of the span, and withstands the short-circuit stress with the
        plasticity factor q = 1.7 of tubes of IEC 60865-1 (in a simplified form).
        """
        return (
            self.rated_current >= current
            and self.deflection(span) <= span / 200.0
            and self.short_circuit_stress(force_per_length, span) <= 1.7 * ALUMINIUM_PROOF_STRESS
        )


TUBES = [
    Tube(0.040, 0.004, 820.0),
    Tube(0.050, 0.005, 1080.0),
    Tube(0.063, 0.006, 1450.0),
    Tube(0.080, 0.006, 1850.0),
    Tube(0.100, 0.008, 2580.0),
    Tube(0.120, 0.010, 3300.0),
    Tube(0.160, 0.010, 4200.0),
]


@dataclass
class FlexibleConductor:
    """
    Stranded aluminium alloy conductor (AAAC).

    :param name: designation.
    :param diameter: outer diameter.
    :param mass_per_length: mass per length.
    :param rated_current: permanent current.
    :param rated_tensile_strength: breaking load of the conductor.
    """

    name: str
    diameter: float
    mass_per_length: float
    rated_current: float
    rated_tensile_strength: float

    @property
    def radius(self) -> float:
        return 0.5 * self.diameter

    @property
    def weight_per_length(self) -> float:
        return self.mass_per_length * GRAVITY

    def sag(self, span: float, tension: float) -> float:
        """Sag at mid span of a parabolic conductor, f = w L^2 / (8 T)."""
        return self.weight_per_length * span**2 / (8.0 * tension)


FLEXIBLE_CONDUCTORS = [
    FlexibleConductor("AAAC 148 mm2", 0.01575, 0.406, 450.0, 48.6e3),
    FlexibleConductor("AAAC 228 mm2", 0.01960, 0.627, 600.0, 72.9e3),
    FlexibleConductor("AAAC 288 mm2", 0.02205, 0.794, 700.0, 92.1e3),
    FlexibleConductor("AAAC 366 mm2", 0.02485, 1.009, 830.0, 117.0e3),
    FlexibleConductor("AAAC 570 mm2", 0.03105, 1.574, 1100.0, 182.0e3),
]


def choose_tube(current: float, span: float, force_per_length: float) -> Tube:
    """Lightest tube of the catalogue suitable for the current, the span and the short-circuit force."""
    for tube in TUBES:
        if tube.is_suitable(current, span, force_per_length):
            return tube
    raise ValueError(f"No tube for {current:.0f} A on a span of {span:.1f} m")


def choose_flexible_conductor(current: float) -> FlexibleConductor:
    """Lightest flexible conductor of the catalogue carrying the current."""
    for conductor in FLEXIBLE_CONDUCTORS:
        if conductor.rated_current >= current:
            return conductor
    raise ValueError(f"No flexible conductor for {current:.0f} A")


def rated_current(power: float, voltage: float) -> float:
    """Current of a three-phase power at a phase-to-phase voltage, I = S / (sqrt(3) U)."""
    return power / (math.sqrt(3.0) * voltage)
