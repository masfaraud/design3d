"""
Insulation coordination of the substation: insulation levels, clearances in air and creepage distances.

The values are simplified from the standards, for a showcase, not for a design:

- IEC 60038: highest voltage for equipment Um of a network of given nominal voltage,
- IEC 61936-1 (table 1, range I, Um <= 245 kV): rated lightning impulse withstand voltage (LIWL) and minimum
  phase-to-earth clearance N, and the safety distances derived from N (section 7),
- IEC TS 60815-1/-2: site pollution severity classes, reference unified specific creepage distances, and correction
  of the creepage distance for large insulators.

All the lengths are in meters and all the voltages in volts.
"""

import math
from dataclasses import dataclass

# Highest voltage for equipment Um (IEC 60038) of the usual nominal voltages
HIGHEST_VOLTAGES = {
    3e3: 3.6e3,
    6e3: 7.2e3,
    10e3: 12e3,
    15e3: 17.5e3,
    20e3: 24e3,
    30e3: 36e3,
    45e3: 52e3,
    63e3: 72.5e3,
    66e3: 72.5e3,
    90e3: 100e3,
    110e3: 123e3,
    132e3: 145e3,
    150e3: 170e3,
    220e3: 245e3,
    225e3: 245e3,
}

# IEC 61936-1 table 1, range I: Um -> [(LIWL, minimum phase-to-earth clearance N)], lowest LIWL first
INSULATION_LEVELS = {
    3.6e3: [(20e3, 0.060), (40e3, 0.060)],
    7.2e3: [(40e3, 0.060), (60e3, 0.090)],
    12e3: [(60e3, 0.090), (75e3, 0.120)],
    17.5e3: [(75e3, 0.120), (95e3, 0.160)],
    24e3: [(95e3, 0.160), (125e3, 0.220), (145e3, 0.270)],
    36e3: [(145e3, 0.270), (170e3, 0.320)],
    52e3: [(250e3, 0.480)],
    72.5e3: [(325e3, 0.630)],
    100e3: [(380e3, 0.750), (450e3, 0.900)],
    123e3: [(450e3, 0.900), (550e3, 1.100)],
    145e3: [(550e3, 1.100), (650e3, 1.300)],
    170e3: [(650e3, 1.300), (750e3, 1.500)],
    245e3: [(850e3, 1.700), (950e3, 1.900), (1050e3, 2.100)],
}

# IEC TS 60815-2: reference unified specific creepage distance (RUSCD, creepage per phase-to-earth volt) of the site
# pollution severity classes, and maximum creepage factor of the profiles
POLLUTION_CLASSES = {
    "a": ("very light", 22.0e-6, 3.5),
    "b": ("light", 27.8e-6, 3.5),
    "c": ("medium", 34.7e-6, 4.0),
    "d": ("heavy", 43.3e-6, 4.0),
    "e": ("very heavy", 53.7e-6, 4.0),
}


def highest_voltage(nominal_voltage: float) -> float:
    """Highest voltage for equipment Um of a network, from its nominal voltage (IEC 60038)."""
    for nominal, highest in HIGHEST_VOLTAGES.items():
        if math.isclose(nominal, nominal_voltage):
            return highest
    raise ValueError(f"No standard highest voltage for a nominal voltage of {nominal_voltage / 1e3:g} kV")


@dataclass
class InsulationLevel:
    """
    Insulation level of a voltage level of the substation, and the distances that derive from it.

    :param nominal_voltage: nominal phase-to-phase voltage of the network.
    :param highest_voltage: highest voltage for equipment Um.
    :param lightning_impulse_withstand: rated lightning impulse withstand voltage (LIWL), phase-to-earth.
    :param phase_to_earth: minimum phase-to-earth clearance N, corrected for the altitude.
    :param altitude: altitude of the site.
    """

    nominal_voltage: float
    highest_voltage: float
    lightning_impulse_withstand: float
    phase_to_earth: float
    altitude: float = 0.0

    @classmethod
    def from_nominal_voltage(cls, nominal_voltage: float, altitude: float = 0.0, high_liwl: bool = False):
        """
        Standard insulation level of a network.

        :param high_liwl: takes the highest LIWL of the table for Um (networks exposed to lightning), instead of the
            lowest one.
        :param altitude: above 1000 m, the clearances grow with the altitude correction factor of IEC 60071-2, the
            air being less dense.
        """
        um = highest_voltage(nominal_voltage)
        liwl, clearance = INSULATION_LEVELS[um][-1 if high_liwl else 0]
        return cls(nominal_voltage, um, liwl, clearance * cls.altitude_factor(altitude), altitude)

    @staticmethod
    def altitude_factor(altitude: float) -> float:
        """Correction of the clearances above 1000 m, Ka = exp((H - 1000) / 8150) (IEC 60071-2, m = 1)."""
        return math.exp(max(altitude - 1000.0, 0.0) / 8150.0)

    @property
    def phase_to_phase(self) -> float:
        """Minimum phase-to-phase clearance: equal to N in the range I of IEC 61936-1."""
        return self.phase_to_earth

    @property
    def phase_to_earth_voltage(self) -> float:
        """Highest phase-to-earth voltage Um / sqrt(3), to which the creepage distances are proportional."""
        return self.highest_voltage / math.sqrt(3)

    # Safety distances of IEC 61936-1 section 7, derived from N
    @property
    def walkway_height(self) -> float:
        """Minimum height H of the live parts above the areas accessible to people: N + 2.25 m, at least 2.5 m."""
        return max(self.phase_to_earth + 2.25, 2.5)

    @property
    def barrier_clearance(self) -> float:
        """Clearance B2 of the live parts from a wire mesh barrier of at least 1.8 m: N + 0.1 m."""
        return self.phase_to_earth + 0.1

    @property
    def boundary_clearance(self) -> float:
        """Clearance C of the live parts from the external fence of the substation: N + 1.5 m."""
        return self.phase_to_earth + 1.5

    @property
    def transport_clearance(self) -> float:
        """Clearance T of the live parts from the gauge of a vehicle in the substation: N + 0.1 m, at least 0.5 m."""
        return max(self.phase_to_earth + 0.1, 0.5)

    def report(self) -> list[str]:
        """Lines describing the insulation level and its distances."""
        return [
            f"Un = {self.nominal_voltage / 1e3:g} kV, Um = {self.highest_voltage / 1e3:g} kV, "
            f"LIWL = {self.lightning_impulse_withstand / 1e3:g} kV",
            f"N (phase-to-earth and phase-to-phase) = {self.phase_to_earth * 1e3:.0f} mm"
            + (f" (altitude {self.altitude:.0f} m)" if self.altitude > 1000.0 else ""),
            f"H (height over walkways) = {self.walkway_height * 1e3:.0f} mm, "
            f"B2 (mesh barrier) = {self.barrier_clearance * 1e3:.0f} mm, "
            f"C (external fence) = {self.boundary_clearance * 1e3:.0f} mm, "
            f"T (vehicles) = {self.transport_clearance * 1e3:.0f} mm",
        ]


@dataclass
class PollutionClass:
    """
    Site pollution severity class (IEC TS 60815-1), which sets the creepage distance of the outdoor insulators.

    :param name: letter of the class, from "a" (very light) to "e" (very heavy).
    """

    name: str = "c"

    @property
    def description(self) -> str:
        """Severity of the pollution."""
        return POLLUTION_CLASSES[self.name][0]

    @property
    def reference_specific_creepage(self) -> float:
        """Reference unified specific creepage distance RUSCD, in meters per phase-to-earth volt."""
        return POLLUTION_CLASSES[self.name][1]

    @property
    def maximum_creepage_factor(self) -> float:
        """Maximum creepage factor CF (creepage distance / arcing distance) of the profiles of the insulators."""
        return POLLUTION_CLASSES[self.name][2]

    @staticmethod
    def diameter_factor(average_diameter: float) -> float:
        """
        Correction Kad of the creepage distance of large insulators (IEC TS 60815-2).

        The pollution layer conducts more on a large diameter: the creepage grows by 0.0005 per mm of the average
        diameter above 300 mm.
        """
        return max(1.0, 0.5 * average_diameter + 0.85)

    def creepage_distance(self, insulation_level: InsulationLevel, average_diameter: float = 0.0) -> float:
        """Minimum creepage distance of an insulator between phase and earth."""
        return (
            self.reference_specific_creepage
            * self.diameter_factor(average_diameter)
            * insulation_level.phase_to_earth_voltage
        )
