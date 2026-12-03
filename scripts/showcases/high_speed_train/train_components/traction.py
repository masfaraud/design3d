"""
Summary electrical design of the traction chain: from the high-level traction needs to the equipment to integrate.

1. Traction needs: the power at the wheels holds the maximum speed with a residual acceleration, against the running
   resistance of the trainset (Davis formula A + B.v + C.v^2); the starting effort gives the starting acceleration and
   must stay under the adhesion of the motored axles.
2. Traction chain: from the wheels to the pantograph, through the gears, the motors (one per motored axle), the
   traction converters (one per motor bogie) and the main transformer (one per power car), which also feeds the
   auxiliary converter. Under the 1.5 kV DC catenary, the converters are fed directly through a line filter, at a
   reduced power. The efficiencies give the ratings of each stage, and the losses to evacuate: the losses of the
   converters and of the transformer by the cooling units, the losses of the motors by the blowers of the machine
   room, which force the outside air through them. These losses give the airflows taken in through the body sides.
3. Equipment: each piece of equipment gets its dimensions and its mass from its rating, through technology ratios
   (kW/kg, kW/m...): the mass of a piece of equipment is not its volume times a density, but what the technology
   needs per unit of power. The equipment not sized by a power (high and low voltage cabinets, compressor, brake
   panel, signalling, low voltage battery) has a fixed length and mass. The power car is then designed to
   accommodate them.

The ratios are orders of magnitude of current equipment (asynchronous motors and IGBT converters of high-speed
trains), not the figures of a given supplier.
"""

import math
from dataclasses import dataclass, field

from .architecture import DesignIssue

GRAVITY = 9.81
# Outside air taken in by the cooling units and the blowers, at 40 °C
AIR_DENSITY = 1.13
AIR_HEAT_CAPACITY = 1007.0


def airflow(heat: float, temperature_rise: float) -> float:
    """Airflow carrying away a heat (W) with the given temperature rise (K), in m³/s."""
    return heat / (AIR_DENSITY * AIR_HEAT_CAPACITY * temperature_rise)


@dataclass
class TractionNeeds:
    """
    High-level traction needs of the trainset.

    :param rotating_mass_factor: equivalent mass of the rotating parts (wheelsets, motors), as a share of the mass.
    :param adhesion: usable adhesion coefficient at start.
    """

    max_speed: float = 320 / 3.6
    residual_acceleration: float = 0.03
    starting_acceleration: float = 0.5
    rotating_mass_factor: float = 1.04
    adhesion: float = 0.2
    # Steepest gradient of the French high-speed lines, to check the balancing speed on it
    gradient: float = 0.035
    # Power of the auxiliaries of the whole trainset (air conditioning, lighting, compressors...), in W
    auxiliary_power: float = 480000.0
    # Running resistance of the trainset, Davis formula: A + B v + C v^2 (N, v in m/s), order of magnitude of a
    # double-deck trainset of 200 m
    resistance_a: float = 2700.0
    resistance_b: float = 33.0 * 3.6
    resistance_c: float = 0.53 * 3.6**2

    def running_resistance(self, speed: float) -> float:
        return self.resistance_a + self.resistance_b * speed + self.resistance_c * speed**2


@dataclass
class TractionTechnology:
    """
    Efficiencies and technology ratios of the equipment of the traction chain. The lengths are those of cabinets
    standing up to the roof of the machine room.
    """

    gear_efficiency: float = 0.975
    motor_efficiency: float = 0.955
    converter_efficiency: float = 0.975
    transformer_efficiency: float = 0.97
    power_factor: float = 0.99
    # Traction motors: mass per kW and power per volume (kW/m3), the diameter being set by the space between the
    # axle and the frame
    motor_specific_mass: float = 1.33
    motor_power_density: float = 3500.0
    motor_diameter: float = 0.62
    # Traction converters, in cabinets of the machine room: mass per kW and power per length of cabinet (kW/m)
    converter_specific_mass: float = 1.8
    converter_power_per_length: float = 900.0
    converter_extra_length: float = 0.3
    # Line filter of the 1.5 kV DC catenary (inductor and capacitors): share of the power under 25 kV available under
    # 1.5 kV, limited by the current of the pantograph, mass and length per A, plus a fixed length
    dc_voltage: float = 1500.0
    dc_power_share: float = 0.45
    line_filter_specific_mass: float = 1.5
    line_filter_length_per_a: float = 0.0012
    line_filter_extra_length: float = 0.4
    # Main transformer, under the body: mass (kg) and active volume (m3) per kVA. About 1.9 kg/kVA, in line with the 8 t
    # transformer of a TGV Atlantique power car of 4.4 MW
    transformer_specific_mass: float = 1.9
    transformer_specific_volume: float = 0.002
    # Cooling units of the converters and of the transformer: mass and length per kW of losses, in two units, and
    # temperature rise of their air (K)
    cooling_specific_mass: float = 5.5
    cooling_length_per_kw: float = 0.015
    cooling_air_rise: float = 20.0
    # Blowers of the traction motors, one per motor bogie: mass and length per kW of losses of the motors, plus a
    # fixed mass and length, and temperature rise of their air through the motors (K)
    blower_specific_mass: float = 2.5
    blower_extra_mass: float = 150.0
    blower_length_per_kw: float = 0.005
    blower_extra_length: float = 0.4
    motor_air_rise: float = 30.0
    # Auxiliary converter: mass and length per kW, plus a fixed length
    auxiliary_specific_mass: float = 2.5
    auxiliary_length_per_kw: float = 0.004
    auxiliary_extra_length: float = 0.6
    # Equipment not sized by the power: (name, length, mass). The compressor comes with its air dryer, the brake panel
    # with the auxiliary reservoirs, the signalling cabinet holds the cab signalling and train protection (TVM, ETCS,
    # KVB), the event recorder and the radio
    fixed_cabinets: tuple = (
        ("High voltage cabinet", 1.3, 1500.0),
        ("Low voltage cabinet", 1.1, 800.0),
        ("Compressor", 1.1, 750.0),
        ("Brake panel", 0.9, 450.0),
        ("Signalling cabinet", 0.8, 400.0),
        ("Low voltage battery", 0.8, 800.0),
    )


@dataclass
class Equipment:
    """Piece of equipment to integrate: its location, its dimensions (length, width, height) and its mass, in kg."""

    name: str
    location: str
    length: float
    mass: float
    width: float = None
    height: float = None
    rating: str = ""
    # Outside air taken in, in m³/s, for the equipment cooled by the outside air
    airflow: float = 0.0


@dataclass
class TractionChain:
    """
    Summary electrical design of the traction chain of a trainset.

    :param mass: mass of the trainset used for the sizing: the loaded mass allowed by the axle loads.
    """

    needs: TractionNeeds
    technology: TractionTechnology
    mass: float
    motored_axles: int = 8
    motored_axle_load: float = 17000.0
    power_cars: int = 2
    transformer_section: tuple[float, float] = (2.1, 0.72)
    equipment_by_power_car: list[Equipment] = field(init=False)

    def __post_init__(self):
        self.equipment_by_power_car = self.size_equipment()

    # Traction needs

    @property
    def inertial_mass(self) -> float:
        return self.mass * self.needs.rotating_mass_factor

    @property
    def wheel_power(self) -> float:
        """Power at the wheels holding the maximum speed with the residual acceleration."""
        needs = self.needs
        effort = needs.running_resistance(needs.max_speed) + self.inertial_mass * needs.residual_acceleration
        return effort * needs.max_speed

    @property
    def starting_effort(self) -> float:
        return self.inertial_mass * self.needs.starting_acceleration + self.needs.running_resistance(0.0)

    @property
    def adhesion_limit(self) -> float:
        """Largest effort the motored axles can transmit at start."""
        return self.motored_axles * self.motored_axle_load * GRAVITY * self.needs.adhesion

    @property
    def base_speed(self) -> float:
        """Speed up to which the starting effort is available, above it the power is constant."""
        return self.wheel_power / self.starting_effort

    def balancing_speed(self, gradient: float) -> float:
        """Speed held at full power on a gradient (bisection on the power balance)."""
        low, high = 0.0, self.needs.max_speed
        for _ in range(60):
            speed = 0.5 * (low + high)
            effort = min(self.starting_effort, self.wheel_power / max(speed, 1e-9))
            resistance = self.needs.running_resistance(speed) + self.mass * GRAVITY * gradient
            low, high = (speed, high) if effort > resistance else (low, speed)
        return low

    # Ratings of the chain, for one power car

    @property
    def motor_power(self) -> float:
        """Mechanical power of a traction motor."""
        return self.wheel_power / (self.motored_axles * self.technology.gear_efficiency)

    @property
    def converter_power(self) -> float:
        """Input power of a traction converter, feeding the two motors of a bogie."""
        technology = self.technology
        return 2 * self.motor_power / (technology.motor_efficiency * technology.converter_efficiency)

    @property
    def auxiliary_power_by_power_car(self) -> float:
        return self.needs.auxiliary_power / self.power_cars

    @property
    def transformer_rating(self) -> float:
        """Apparent power of the main transformer of a power car, in VA."""
        technology = self.technology
        converters = self.motored_axles // (2 * self.power_cars)
        active_power = converters * self.converter_power + self.auxiliary_power_by_power_car
        return active_power / (technology.transformer_efficiency * technology.power_factor)

    @property
    def losses(self) -> dict[str, float]:
        """Losses of a power car to evacuate by the cooling units, in W."""
        technology = self.technology
        converters = self.motored_axles // (2 * self.power_cars)
        converter_losses = converters * self.converter_power * (1 - technology.converter_efficiency)
        transformer_losses = self.transformer_rating * technology.power_factor * (1 - technology.transformer_efficiency)
        return {"converters": converter_losses, "transformer": transformer_losses}

    @property
    def bogie_motor_losses(self) -> float:
        """Losses of the two motors of a bogie, carried away by its blower, in W."""
        return 2 * self.motor_power * (1 / self.technology.motor_efficiency - 1)

    @property
    def dc_line_current(self) -> float:
        """Current of a power car under the 1.5 kV DC catenary, through its line filter, in A."""
        technology = self.technology
        converters = self.motored_axles // (2 * self.power_cars)
        power = converters * self.converter_power + self.auxiliary_power_by_power_car
        return technology.dc_power_share * power / technology.dc_voltage

    # Equipment

    def size_equipment(self) -> list[Equipment]:
        technology = self.technology
        motor_kw = self.motor_power / 1000
        motor_volume = motor_kw / technology.motor_power_density
        motor_length = motor_volume / (math.pi * (0.5 * technology.motor_diameter) ** 2)
        converter_kw = self.converter_power / 1000
        transformer_kva = self.transformer_rating / 1000
        width, height = self.transformer_section
        cooling_kw = sum(self.losses.values()) / 1000
        blower_kw = self.bogie_motor_losses / 1000
        line_current = self.dc_line_current
        auxiliary_kw = self.auxiliary_power_by_power_car / 1000
        converters = self.motored_axles // (2 * self.power_cars)
        equipment = [
            Equipment(
                "Traction motor",
                "bogie",
                motor_length,
                motor_kw * technology.motor_specific_mass,
                technology.motor_diameter,
                technology.motor_diameter,
                f"{motor_kw:.0f} kW",
            ),
            Equipment(
                "Main transformer",
                "under the body",
                transformer_kva * technology.transformer_specific_volume / (width * height),
                transformer_kva * technology.transformer_specific_mass,
                width,
                height,
                f"{transformer_kva:.0f} kVA",
            ),
        ]
        equipment += [
            Equipment(
                "Traction converter",
                "machine room",
                converter_kw / technology.converter_power_per_length + technology.converter_extra_length,
                converter_kw * technology.converter_specific_mass,
                rating=f"{converter_kw:.0f} kW",
            )
            for _ in range(converters)
        ]
        equipment += [
            Equipment(
                "Cooling unit",
                "machine room",
                0.5 * cooling_kw * technology.cooling_length_per_kw,
                0.5 * cooling_kw * technology.cooling_specific_mass,
                rating=f"{0.5 * cooling_kw:.0f} kW of losses",
                airflow=airflow(500 * cooling_kw, technology.cooling_air_rise),
            )
            for _ in range(2)
        ]
        equipment += [
            Equipment(
                "Motor blower",
                "machine room",
                blower_kw * technology.blower_length_per_kw + technology.blower_extra_length,
                blower_kw * technology.blower_specific_mass + technology.blower_extra_mass,
                rating=f"{blower_kw:.0f} kW of losses of the motors",
                airflow=airflow(1000 * blower_kw, technology.motor_air_rise),
            )
            for _ in range(converters)
        ]
        equipment.append(
            Equipment(
                "Line filter",
                "machine room",
                line_current * technology.line_filter_length_per_a + technology.line_filter_extra_length,
                line_current * technology.line_filter_specific_mass,
                rating=f"{line_current:.0f} A under {technology.dc_voltage / 1000:.1f} kV",
            )
        )
        equipment.append(
            Equipment(
                "Auxiliary converter",
                "machine room",
                auxiliary_kw * technology.auxiliary_length_per_kw + technology.auxiliary_extra_length,
                auxiliary_kw * technology.auxiliary_specific_mass,
                rating=f"{auxiliary_kw:.0f} kW",
            )
        )
        equipment += [Equipment(name, "machine room", length, mass) for name, length, mass in technology.fixed_cabinets]
        return equipment

    def equipment(self, location: str) -> list[Equipment]:
        return [item for item in self.equipment_by_power_car if item.location == location]

    def report(self) -> list[str]:
        needs = self.needs
        lines = [
            f"Sizing mass: {self.mass / 1000:.0f} t",
            f"Power at the wheels: {self.wheel_power / 1e6:.2f} MW at {needs.max_speed * 3.6:.0f} km/h, residual"
            f" acceleration {needs.residual_acceleration:.2f} m/s2",
            f"Starting effort: {self.starting_effort / 1000:.0f} kN (adhesion limit {self.adhesion_limit / 1000:.0f} kN),"
            f" base speed {self.base_speed * 3.6:.0f} km/h",
            f"Balancing speed on {needs.gradient * 1000:.0f} per mil: {self.balancing_speed(needs.gradient) * 3.6:.0f}"
            " km/h",
            "Equipment of a power car:",
        ]
        for item in self.equipment_by_power_car:
            count = "x4 " if item.location == "bogie" else ""
            lines.append(
                f"  {count}{item.name} ({item.location}): {item.rating + ', ' if item.rating else ''}"
                f"{item.length:.2f} m long, {item.mass:.0f} kg"
            )
        return lines


class TractionChainDesign:
    """
    The summary electrical design as a system design of the iterations: it reports an issue when the starting effort
    needed exceeds the adhesion of the motored axles.
    """

    system_name = "Traction chain"

    def __init__(self, chain: TractionChain):
        self.chain = chain

    def mass(self) -> float:
        return 0.0

    def issues(self) -> list:
        chain = self.chain
        if chain.starting_effort > chain.adhesion_limit:
            return [
                DesignIssue(
                    self.system_name,
                    "adhesion",
                    "starting effort",
                    chain.starting_effort,
                    chain.adhesion_limit,
                    "kN",
                    1e-3,
                )
            ]
        return []
