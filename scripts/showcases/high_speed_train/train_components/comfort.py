"""
Sizing of the air conditioning of a trailer, from an estimated specification.

The cooling capacity balances, on a hot day with a full trailer:

- the heat through the body (walls, roof and ends), with a higher temperature on the roof heated by the sun;
- the sun through the windows, on the sunny side;
- the heat of the passengers (sensible and latent);
- the fresh air, brought from the outside conditions to the inside ones (enthalpy difference);
- the internal gains (lighting, equipment).

The heating capacity balances, on a cold day with an empty trailer, the heat through the body and the fresh air.
Technology ratios then give the volume and the mass of the unit to house: the unit takes the length of its
technical space, as flat as its volume allows, down to the height of its components. The figures are orders of
magnitude for railway air conditioning (EN 14750), not a supplier's data.
"""

from dataclasses import dataclass


@dataclass
class HvacSpecification:
    """
    Estimated specification of the air conditioning of a trailer.

    :param heat_transfer_coefficient: average heat transfer coefficient of the body, insulation included, in W/m2/K.
    :param roof_overheating: extra temperature of the roof heated by the sun, in K.
    :param solar_factor: share of the sun flux through the glazing.
    :param sunny_glazing: share of the glazing in the sun (one side of the car).
    """

    passengers: int = 66
    summer_outdoor_temperature: float = 35.0
    summer_indoor_temperature: float = 26.0
    # Enthalpies of the outdoor air (35 degC, 40 %) and of the indoor air (26 degC, 50 %), in J/kg
    summer_outdoor_enthalpy: float = 72000.0
    summer_indoor_enthalpy: float = 53000.0
    winter_outdoor_temperature: float = -15.0
    winter_indoor_temperature: float = 20.0
    fresh_air_per_passenger: float = 15.0 / 3600
    air_density: float = 1.2
    air_heat_capacity: float = 1005.0
    heat_per_passenger: float = 120.0
    heat_transfer_coefficient: float = 1.2
    roof_overheating: float = 15.0
    solar_flux: float = 600.0
    solar_factor: float = 0.4
    sunny_glazing: float = 0.5
    internal_gains: float = 2000.0
    margin: float = 1.2


@dataclass
class HvacTechnology:
    """
    Technology ratios of a compact air conditioning unit: volume and mass per kW of cooling, width of the unit, its
    usual height and the smallest one, set by its components (compressor, fans, air ducts).
    """

    specific_volume: float = 0.09
    specific_mass: float = 30.0
    height: float = 0.77
    min_height: float = 0.55
    width: float = 2.0


@dataclass
class HvacLoad:
    """
    Heat balance of a trailer, from its specification and the geometry of its carbody.

    :param body_area: outer area of the body (sides, roof, floor and ends), in m2.
    :param roof_area: area of the roof, in m2.
    :param glazing_area: area of the windows of both sides, in m2.
    """

    specification: HvacSpecification
    technology: HvacTechnology
    body_area: float
    roof_area: float
    glazing_area: float

    @property
    def fresh_air_flow(self) -> float:
        """Mass flow of fresh air, in kg/s."""
        specification = self.specification
        return specification.passengers * specification.fresh_air_per_passenger * specification.air_density

    @property
    def cooling_loads(self) -> dict[str, float]:
        specification = self.specification
        delta = specification.summer_outdoor_temperature - specification.summer_indoor_temperature
        transmission = specification.heat_transfer_coefficient * (
            self.body_area * delta + self.roof_area * specification.roof_overheating
        )
        solar = self.glazing_area * specification.sunny_glazing * specification.solar_flux * specification.solar_factor
        enthalpy = specification.summer_outdoor_enthalpy - specification.summer_indoor_enthalpy
        return {
            "body": transmission,
            "sun through the windows": solar,
            "passengers": specification.passengers * specification.heat_per_passenger,
            "fresh air": self.fresh_air_flow * enthalpy,
            "internal gains": specification.internal_gains,
        }

    @property
    def cooling_capacity(self) -> float:
        """Cooling capacity of the unit, margin included, in W."""
        return self.specification.margin * sum(self.cooling_loads.values())

    @property
    def heating_capacity(self) -> float:
        """Heating capacity of the unit, margin included, in W."""
        specification = self.specification
        delta = specification.winter_indoor_temperature - specification.winter_outdoor_temperature
        transmission = specification.heat_transfer_coefficient * self.body_area * delta
        fresh_air = self.fresh_air_flow * specification.air_heat_capacity * delta
        return specification.margin * (transmission + fresh_air)

    @property
    def unit_volume(self) -> float:
        """Volume of the unit to house, in m3."""
        return self.technology.specific_volume * self.cooling_capacity / 1000

    def unit_sizes(self, available_length: float) -> tuple[float, float, float]:
        """
        Length, width and height of the unit to house in a technical space: as flat as its volume allows over the
        length of the space, between the smallest height and the usual one (beyond it, the unit is longer).
        """
        technology = self.technology
        height = self.unit_volume / (technology.width * available_length)
        height = min(technology.height, max(technology.min_height, height))
        return self.unit_volume / (technology.width * height), technology.width, height

    @property
    def unit_mass(self) -> float:
        return self.technology.specific_mass * self.cooling_capacity / 1000

    def report(self) -> list[str]:
        lines = [f"{name}: {load / 1000:.1f} kW" for name, load in self.cooling_loads.items()]
        lines += [
            f"Cooling capacity: {self.cooling_capacity / 1000:.1f} kW, heating capacity:"
            f" {self.heating_capacity / 1000:.1f} kW",
            f"Unit to house: {self.unit_volume:.2f} m3, {self.unit_mass:.0f} kg",
        ]
        return lines
