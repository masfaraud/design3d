"""
HV/MV power transformer of the substation: a three-phase core type transformer in an oil filled tank.

The design goes from the rating to the geometry, with the usual ratios of the power transformers:

1. Electromagnetic design: the voltage per turn grows with the square root of the power of a limb, e = K sqrt(S),
   which sets the number of turns, and the net section of the core, e = 4.44 f B A. The core is stepped to fill the
   circle of the windings: the corners of the steps on the circle are placed by an optimization of the area, their
   widths rounded to the strips of the slitting line, and the diameter grows until the rounded section is enough.
   The windings are concentric, the MV winding around the core and the HV winding around it, their sections given by
   the current density. Their height is found so that the short-circuit impedance, mostly the leakage reactance of
   the gap between the windings, is the specified one.
2. Losses and cooling: the no-load losses of the core steel and the load losses of the copper heat the oil, which is
   cooled by the tank walls and by radiators of panels on the long sides of the tank (ONAN). When the radiators
   needed do not fit along the tank, fans blow on them (ONAF).
3. Tank, oil and accessories: the tank holds the active part with the clearances in oil, the conservator absorbs the
   expansion of the oil, the bushings bring the windings out through the cover, and the retention pit under the
   transformer collects the oil in case of a leak or a fire.

The lengths are in meters, the axis x of the transformer along its core, z upwards from the ground.
"""

import math
from dataclasses import dataclass
from functools import lru_cache

from scipy.optimize import minimize

import design3d as d3d
import design3d.primitives3d as p3d
import design3d.wires as d3dw
from design3d.core import Assembly
from substation_components.checks import Constraint
from substation_components.clearances import InsulationLevel, PollutionClass
from substation_components.conductors import rated_current
from substation_components.insulator import (
    GALVANIZED_STEEL_COLOR,
    PostInsulatorDesign,
    PostInsulatorRequirements,
)
from substation_components.switchgear import bar, box

MU0 = 4e-7 * math.pi
COPPER_DENSITY = 8900.0
COPPER_RESISTIVITY_75 = 2.1e-8
STEEL_DENSITY = 7850.0
CORE_STEEL_DENSITY = 7650.0
OIL_DENSITY = 880.0
# Volumic expansion of the mineral oil, per kelvin
OIL_EXPANSION = 7.5e-4

TANK_COLOR = (0.47, 0.52, 0.47)
CORE_COLOR = (0.35, 0.36, 0.40)
COPPER_COLOR = (0.80, 0.45, 0.20)
PRESSBOARD_COLOR = (0.80, 0.68, 0.45)
CONCRETE_COLOR = (0.70, 0.69, 0.66)
GRAVEL_COLOR = (0.55, 0.53, 0.50)


@lru_cache
def optimal_steps(number_steps: int) -> tuple[tuple[float, ...], float]:
    """
    Angles of the corners on the unit circle of the steps of a core section maximizing its area, and its fill factor.

    The steps are symmetric about both axes. The corner of the step i is at the angle phi_i from the axis of the
    widest step: its half width is cos(phi_i) and it spans from sin(phi_(i-1)) to sin(phi_i) in half height. The area
    4 sum cos(phi_i) (sin(phi_i) - sin(phi_(i-1))) is maximized over the angles.
    """

    def negative_area(angles):
        area, previous = 0.0, 0.0
        for angle in angles:
            area += math.cos(angle) * (math.sin(angle) - previous)
            previous = math.sin(angle)
        return -4.0 * area

    initial = [(index + 0.5) / number_steps * 0.5 * math.pi for index in range(number_steps)]
    result = minimize(negative_area, initial, bounds=[(0.0, 0.5 * math.pi)] * number_steps, method="L-BFGS-B")
    angles = tuple(sorted(result.x))
    return angles, -negative_area(angles) / math.pi


@dataclass
class TransformerSpecification:
    """
    Rating of the transformer.

    :param power: rated power.
    :param high_voltage: insulation level of the HV winding.
    :param medium_voltage: insulation level of the MV winding.
    :param short_circuit_impedance: short-circuit impedance uk, high to limit the short-circuit current of the MV
        network.
    :param frequency: frequency of the network.
    :param top_oil_rise: maximum top oil temperature rise over the ambient air (IEC 60076-2).
    """

    power: float
    high_voltage: InsulationLevel
    medium_voltage: InsulationLevel
    short_circuit_impedance: float = 0.17
    frequency: float = 50.0
    top_oil_rise: float = 60.0

    @property
    def limb_power(self) -> float:
        return self.power / 3.0

    @property
    def hv_phase_voltage(self) -> float:
        return self.high_voltage.nominal_voltage / math.sqrt(3.0)

    @property
    def mv_phase_voltage(self) -> float:
        return self.medium_voltage.nominal_voltage / math.sqrt(3.0)

    @property
    def hv_current(self) -> float:
        return rated_current(self.power, self.high_voltage.nominal_voltage)

    @property
    def mv_current(self) -> float:
        return rated_current(self.power, self.medium_voltage.nominal_voltage)


@dataclass
class TransformerTechnology:
    """
    Technology ratios of the transformer.

    :param turn_voltage_factor: factor K of the voltage per turn e = K sqrt(S), S the power of a limb in kVA.
    :param flux_density: peak flux density in the core (grain oriented steel).
    :param stacking_factor: ratio of steel in the stacked core.
    :param number_steps: number of steps of the core section.
    :param strip_width_step: widths of the core strips, multiples of this step.
    :param current_density: current density in the copper of the windings (ONAN).
    :param mv_space_factor: ratio of copper in the section of the MV winding.
    :param hv_space_factor: ratio of copper in the section of the HV winding, lower for its thicker insulation.
    :param core_to_mv: radial gap from the core circle to the MV winding.
    :param main_gap: radial gap between the MV and HV windings (oil ducts and pressboard barriers).
    :param winding_end_clearance: clearance from the ends of the windings to the yokes.
    :param phase_gap: gap between the HV windings of neighbouring limbs.
    :param tank_clearance: clearance from the HV windings and the core to the tank, with the leads.
    :param core_loss: specific loss of the core steel at the flux density, building factor included.
    :param stray_loss_ratio: stray losses, as a fraction of the copper losses.
    :param tank_heat_transfer: heat transfer coefficient of the tank walls (convection and radiation).
    :param panel_heat_transfer: heat transfer coefficient of the radiator panels in a bank, in natural air.
    :param fan_factor: increase of the heat transfer of the radiators with fans.
    :param panel_width: width of the radiator panels.
    :param panel_pitch: pitch of the panels in a radiator.
    :param maximum_panels: maximum number of panels of a radiator.
    :param radiator_gap: gap between neighbouring radiators along the tank.
    """

    turn_voltage_factor: float = 0.60
    flux_density: float = 1.70
    stacking_factor: float = 0.97
    number_steps: int = 8
    strip_width_step: float = 0.010
    current_density: float = 3.0e6
    mv_space_factor: float = 0.50
    hv_space_factor: float = 0.40
    core_to_mv: float = 0.020
    main_gap: float = 0.045
    winding_end_clearance: float = 0.12
    phase_gap: float = 0.040
    tank_clearance: float = 0.30
    core_loss: float = 1.25
    stray_loss_ratio: float = 0.10
    tank_heat_transfer: float = 10.0
    panel_heat_transfer: float = 5.5
    fan_factor: float = 1.6
    panel_width: float = 0.52
    panel_pitch: float = 0.045
    maximum_panels: int = 30
    radiator_gap: float = 0.08


@dataclass
class Winding:
    """Concentric winding of a limb."""

    name: str
    turns: int
    current: float
    conductor_section: float
    inner_radius: float
    radial_width: float
    height: float

    @property
    def outer_radius(self) -> float:
        return self.inner_radius + self.radial_width

    @property
    def mean_turn_length(self) -> float:
        return math.pi * (2.0 * self.inner_radius + self.radial_width)

    @property
    def copper_volume(self) -> float:
        """Copper volume of the three phases."""
        return 3.0 * self.turns * self.conductor_section * self.mean_turn_length

    def losses(self) -> float:
        """Joule losses of the three phases at 75 degC."""
        resistance = COPPER_RESISTIVITY_75 * self.turns * self.mean_turn_length / self.conductor_section
        return 3.0 * resistance * self.current**2


class TransformerDesign:
    """
    Design of the transformer from its rating.

    :param specification: rating of the transformer.
    :param pollution: site pollution severity class, for the bushings.
    :param technology: technology ratios.
    """

    def __init__(
        self,
        specification: TransformerSpecification,
        pollution: PollutionClass,
        technology: TransformerTechnology = None,
        name: str = "Transformer",
    ):
        self.specification = specification
        self.pollution = pollution
        self.technology = technology or TransformerTechnology()
        self.name = name
        self._electromagnetic_design()
        self._cooling_design()
        self._tank_design()

    # 1. Electromagnetic design
    def _electromagnetic_design(self):
        specification = self.specification
        technology = self.technology
        turn_voltage = technology.turn_voltage_factor * math.sqrt(specification.limb_power / 1e3)
        self.mv_turns = round(specification.mv_phase_voltage / turn_voltage)
        self.turn_voltage = specification.mv_phase_voltage / self.mv_turns
        self.hv_turns = round(specification.hv_phase_voltage / self.turn_voltage)
        self.required_core_area = self.turn_voltage / (4.44 * specification.frequency * technology.flux_density)
        self._core_section()
        self.flux_density = self.turn_voltage / (4.44 * specification.frequency * self.core_area)
        self._windings()

    def _core_section(self):
        """Stepped section, the widths rounded down to the strips, the diameter grown until the area is enough."""
        technology = self.technology
        angles, self.ideal_fill_factor = optimal_steps(technology.number_steps)
        diameter = 2.0 * math.sqrt(
            self.required_core_area / (technology.stacking_factor * self.ideal_fill_factor * math.pi)
        )
        while True:
            radius = 0.5 * diameter
            widths = [
                math.floor(2.0 * radius * math.cos(angle) / technology.strip_width_step) * technology.strip_width_step
                for angle in angles
            ]
            half_heights = [math.sqrt(radius**2 - (0.5 * width) ** 2) for width in widths]
            gross_area = 4.0 * sum(
                0.5 * width * (half_height - previous)
                for width, half_height, previous in zip(widths, half_heights, [0.0, *half_heights[:-1]])
            )
            if technology.stacking_factor * gross_area >= self.required_core_area:
                break
            diameter += 0.005
        self.core_diameter = diameter
        self.step_widths = widths
        self.step_half_heights = half_heights
        self.core_area = technology.stacking_factor * gross_area
        self.fill_factor = gross_area / (math.pi * radius**2)

    def core_section(self) -> d3dw.ClosedPolygon2D:
        """Stepped section of the core, centered on the origin."""
        quarter = []
        previous = 0.0
        for width, half_height in zip(self.step_widths, self.step_half_heights):
            quarter.extend([(0.5 * width, previous), (0.5 * width, half_height)])
            previous = half_height
        points = (
            quarter
            + [(-x, y) for x, y in reversed(quarter)]
            + [(-x, -y) for x, y in quarter]
            + [(x, -y) for x, y in reversed(quarter)]
        )
        unique = []
        for point in points:
            if not unique or math.dist(point, unique[-1]) > 1e-9:
                unique.append(point)
        if math.dist(unique[0], unique[-1]) < 1e-9:
            unique.pop()
        return d3dw.ClosedPolygon2D([d3d.Point2D(x, y) for x, y in unique])

    def _make_windings(self, height: float) -> tuple[Winding, Winding]:
        specification = self.specification
        technology = self.technology
        mv_section = specification.mv_current / technology.current_density
        hv_section = specification.hv_current / technology.current_density
        mv_inner = 0.5 * self.core_diameter + technology.core_to_mv
        mv_width = self.mv_turns * mv_section / (height * technology.mv_space_factor)
        hv_inner = mv_inner + mv_width + technology.main_gap
        hv_width = self.hv_turns * hv_section / (height * technology.hv_space_factor)
        return (
            Winding("MV winding", self.mv_turns, specification.mv_current, mv_section, mv_inner, mv_width, height),
            Winding("HV winding", self.hv_turns, specification.hv_current, hv_section, hv_inner, hv_width, height),
        )

    def _impedance(self, mv: Winding, hv: Winding) -> tuple[float, float]:
        """
        Resistive and reactive parts of the short-circuit impedance.

        The leakage flux crosses the gap between the windings and half of the windings: ux = 2 pi f mu0 (N I)
        Lm (a + (b1 + b2) / 3) / (e H), with Lm the mean turn length of the gap.
        """
        gap_mean_turn = math.pi * (mv.outer_radius + hv.inner_radius)
        reactive = (
            2.0
            * math.pi
            * self.specification.frequency
            * MU0
            * hv.turns
            * hv.current
            * gap_mean_turn
            * (self.technology.main_gap + (mv.radial_width + hv.radial_width) / 3.0)
            / (self.turn_voltage * mv.height)
        )
        load_losses = (mv.losses() + hv.losses()) * (1.0 + self.technology.stray_loss_ratio)
        return load_losses / self.specification.power, reactive

    def _windings(self):
        """Height of the windings giving the specified impedance, by bisection: the impedance falls with the height."""
        target = self.specification.short_circuit_impedance
        low, high = 0.3, 5.0
        for _ in range(60):
            height = 0.5 * (low + high)
            resistive, reactive = self._impedance(*self._make_windings(height))
            if math.hypot(resistive, reactive) > target:
                low = height
            else:
                high = height
        self.mv_winding, self.hv_winding = self._make_windings(high)
        self.impedance_resistive, self.impedance_reactive = self._impedance(self.mv_winding, self.hv_winding)

    @property
    def short_circuit_impedance(self) -> float:
        return math.hypot(self.impedance_resistive, self.impedance_reactive)

    # Core geometry
    @property
    def window_height(self) -> float:
        return self.mv_winding.height + 2.0 * self.technology.winding_end_clearance

    @property
    def limb_pitch(self) -> float:
        return 2.0 * self.hv_winding.outer_radius + self.technology.phase_gap

    @property
    def yoke_height(self) -> float:
        """Height of the yokes, of the same section as the limbs."""
        return self.core_diameter

    @property
    def core_length(self) -> float:
        return 2.0 * self.limb_pitch + self.core_diameter

    @property
    def core_height(self) -> float:
        return self.window_height + 2.0 * self.yoke_height

    @property
    def core_mass(self) -> float:
        length = 3.0 * self.window_height + 2.0 * self.core_length
        return CORE_STEEL_DENSITY * self.core_area * length

    @property
    def copper_mass(self) -> float:
        return COPPER_DENSITY * (self.mv_winding.copper_volume + self.hv_winding.copper_volume)

    @property
    def no_load_losses(self) -> float:
        return self.technology.core_loss * self.core_mass

    @property
    def load_losses(self) -> float:
        return (self.mv_winding.losses() + self.hv_winding.losses()) * (1.0 + self.technology.stray_loss_ratio)

    # 2. Cooling
    def _cooling_design(self):
        """
        Radiators along the long sides of the tank, the tank walls cooling the rest. The mean oil rise in the
        coolers is taken as 80 % of the top oil rise.
        """
        technology = self.technology
        self.tank_length = self.core_length + 2.0 * technology.tank_clearance
        self.tank_width = 2.0 * self.hv_winding.outer_radius + 2.0 * technology.tank_clearance
        self.tank_height = self.core_height + 0.15 + 0.45
        oil_rise = 0.8 * self.specification.top_oil_rise
        self.total_losses = self.no_load_losses + self.load_losses
        tank_area = 2.0 * (self.tank_length + self.tank_width) * self.tank_height + self.tank_length * self.tank_width
        # Half of the long sides is behind the radiators
        tank_area -= self.tank_length * self.tank_height
        self.tank_dissipation = technology.tank_heat_transfer * tank_area * oil_rise
        self.panel_length = self.tank_height - 0.6
        panel_area = 2.0 * technology.panel_width * self.panel_length
        self.radiators_per_side = int(
            (self.tank_length + technology.radiator_gap) // (technology.panel_width + technology.radiator_gap)
        )
        capacity = 2 * self.radiators_per_side * technology.maximum_panels
        for cooling, factor in (("ONAN", 1.0), ("ONAF", technology.fan_factor)):
            panel_dissipation = factor * technology.panel_heat_transfer * panel_area * oil_rise
            number_panels = math.ceil((self.total_losses - self.tank_dissipation) / panel_dissipation)
            if number_panels <= capacity:
                break
        else:
            raise ValueError(f"{self.name}: the radiators do not fit along the tank, even with fans")
        self.cooling = cooling
        self.number_radiators = min(
            2 * self.radiators_per_side, max(2, 2 * math.ceil(number_panels / technology.maximum_panels / 2))
        )
        self.panels_per_radiator = math.ceil(number_panels / self.number_radiators)
        self.number_panels = self.number_radiators * self.panels_per_radiator
        self.panel_dissipation = panel_dissipation

    @property
    def radiator_depth(self) -> float:
        return self.panels_per_radiator * self.technology.panel_pitch + 0.15

    # 3. Tank, oil, conservator, bushings
    def _tank_design(self):
        specification = self.specification
        active_volume = self.core_mass / CORE_STEEL_DENSITY + 1.6 * self.copper_mass / COPPER_DENSITY
        tank_volume = self.tank_length * self.tank_width * (self.tank_height - 0.1)
        radiator_oil = self.number_panels * self.technology.panel_width * self.panel_length * 0.010
        self.oil_volume = tank_volume - active_volume + radiator_oil
        # Expansion from -25 to +105 degC, and a reserve
        self.conservator_volume = 1.2 * OIL_EXPANSION * 130.0 * self.oil_volume
        self.conservator_length = 0.8 * self.tank_length
        self.conservator_diameter = math.sqrt(4.0 * self.conservator_volume / (math.pi * self.conservator_length))
        self.hv_bushing = PostInsulatorDesign(
            PostInsulatorRequirements(specification.high_voltage, self.pollution), name=f"{self.name} HV bushing"
        )
        self.mv_bushing = PostInsulatorDesign(
            PostInsulatorRequirements(specification.medium_voltage, self.pollution), name=f"{self.name} MV bushing"
        )
        tank_steel = 0.012 * (
            2.0 * (self.tank_length + self.tank_width) * self.tank_height + 2.0 * self.tank_length * self.tank_width
        )
        radiator_steel = self.number_panels * 2.0 * self.technology.panel_width * self.panel_length * 0.0012
        self.tank_mass = STEEL_DENSITY * (tank_steel + radiator_steel)
        self.active_part_mass = 1.08 * (self.core_mass + self.copper_mass)
        self.oil_mass = OIL_DENSITY * self.oil_volume

    @property
    def total_mass(self) -> float:
        return self.active_part_mass + self.tank_mass + self.oil_mass

    @property
    def transport_mass(self) -> float:
        """Mass on the road: the active part in its tank, without oil, radiators and conservator."""
        return self.active_part_mass + 0.75 * self.tank_mass

    # Layout of the outside of the transformer, from the center of the tank base at the origin
    base_height = 0.3

    @property
    def cover_height(self) -> float:
        return self.base_height + self.tank_height

    def hv_bushing_positions(self) -> list[d3d.Point3D]:
        """Bushings over the limbs, on the HV side of the cover (-y)."""
        y = -0.5 * self.tank_width + 0.35
        return [d3d.Point3D((index - 1) * self.limb_pitch, y, self.cover_height) for index in range(3)]

    def mv_bushing_positions(self) -> list[d3d.Point3D]:
        """Bushings on the MV side of the cover (+y)."""
        y = 0.5 * self.tank_width - 0.25
        return [d3d.Point3D((index - 1) * 0.45, y, self.cover_height) for index in range(3)]

    turret_height = 0.35

    def hv_terminals(self) -> list[d3d.Point3D]:
        top = self.turret_height + self.hv_bushing.height + 0.05
        return [point + d3d.Vector3D(0.0, 0.0, top) for point in self.hv_bushing_positions()]

    def mv_terminals(self) -> list[d3d.Point3D]:
        top = self.turret_height + self.mv_bushing.height + 0.05
        return [point + d3d.Vector3D(0.0, 0.0, top) for point in self.mv_bushing_positions()]

    @property
    def conservator_axis(self) -> d3d.Point3D:
        """
        Center of the conservator, a horizontal cylinder along x over the edge of the tank on the MV side.

        Its height is the lowest one keeping, with a margin of 0.1 m, the clearance N of the MV network over the MV
        terminals, and the clearance N of the HV network to the HV terminals, on the other side of the cover.
        """
        radius = 0.5 * self.conservator_diameter
        y = 0.5 * self.tank_width
        heights = [self.cover_height + 0.4 + radius]
        for terminals, level in (
            (self.mv_terminals(), self.specification.medium_voltage),
            (self.hv_terminals(), self.specification.high_voltage),
        ):
            distance = level.phase_to_earth + radius + 0.1
            for terminal in terminals:
                horizontal = abs(y - terminal.y)
                if horizontal < distance:
                    heights.append(terminal.z + math.sqrt(distance**2 - horizontal**2))
        return d3d.Point3D(0.0, y, max(heights))

    @property
    def footprint_width(self) -> float:
        """Width over the radiators."""
        return self.tank_width + 2.0 * self.radiator_depth

    # Retention pit
    pit_margin = 1.0
    pebble_layer = 0.3

    @property
    def pit_length(self) -> float:
        return self.tank_length + 2.0 * self.pit_margin

    @property
    def pit_width(self) -> float:
        return self.footprint_width + 2.0 * self.pit_margin

    @property
    def pit_depth(self) -> float:
        """Depth holding 110 % of the oil under the layer of pebbles that stifles a burning oil."""
        return 1.1 * self.oil_volume / (self.pit_length * self.pit_width) + self.pebble_layer

    def constraints(self) -> list[Constraint]:
        specification = self.specification
        level = specification.high_voltage
        conservator = self.conservator_axis

        def conservator_distance(terminals):
            """Distance from terminals to the conservator, a horizontal cylinder along x."""
            return min(
                math.hypot(terminal.y - conservator.y, terminal.z - conservator.z) - 0.5 * self.conservator_diameter
                for terminal in terminals
            )

        return [
            Constraint(
                f"{self.name} short-circuit impedance",
                self.short_circuit_impedance,
                minimum=specification.short_circuit_impedance - 0.002,
                maximum=specification.short_circuit_impedance + 0.002,
                unit="%",
                scale=100.0,
                decimals=1,
            ),
            Constraint(
                f"{self.name} flux density",
                self.flux_density,
                maximum=self.technology.flux_density,
                unit="T",
                scale=1.0,
                decimals=3,
            ),
            Constraint(f"{self.name} HV bushing spacing", self.limb_pitch, minimum=level.phase_to_phase + 0.2),
            Constraint(
                f"{self.name} HV terminals to the conservator",
                conservator_distance(self.hv_terminals()),
                minimum=level.phase_to_earth,
            ),
            Constraint(
                f"{self.name} MV terminals to the conservator",
                conservator_distance(self.mv_terminals()),
                minimum=specification.medium_voltage.phase_to_earth,
            ),
            Constraint(
                f"{self.name} radiators along the tank",
                math.ceil(self.number_radiators / 2),
                maximum=self.radiators_per_side,
                unit="",
                scale=1.0,
            ),
        ]

    def report(self) -> list[str]:
        specification = self.specification
        mv, hv = self.mv_winding, self.hv_winding
        return [
            f"{specification.power / 1e6:g} MVA, {specification.high_voltage.nominal_voltage / 1e3:g}/"
            f"{specification.medium_voltage.nominal_voltage / 1e3:g} kV, {specification.hv_current:.0f}/"
            f"{specification.mv_current:.0f} A",
            f"{self.turn_voltage:.1f} V/turn, {hv.turns}/{mv.turns} turns, core {self.core_diameter * 1e3:.0f} mm in "
            f"{self.technology.number_steps} steps (fill {self.fill_factor:.3f}, optimum {self.ideal_fill_factor:.3f}),"
            f" {self.flux_density:.3f} T",
            f"windings {mv.height * 1e3:.0f} mm high: MV {mv.radial_width * 1e3:.0f} mm, HV {hv.radial_width * 1e3:.0f}"
            f" mm thick, uk = {self.short_circuit_impedance:.1%} (ux {self.impedance_reactive:.1%}, "
            f"ur {self.impedance_resistive:.2%})",
            f"core {self.core_length:.2f} x {self.core_height:.2f} m, {self.core_mass / 1e3:.1f} t of steel, "
            f"{self.copper_mass / 1e3:.1f} t of copper",
            f"losses: no-load {self.no_load_losses / 1e3:.0f} kW, load {self.load_losses / 1e3:.0f} kW",
            f"cooling {self.cooling}: {self.number_radiators} radiators of {self.panels_per_radiator} panels "
            f"{self.panel_length:.2f} m long, tank walls {self.tank_dissipation / 1e3:.0f} kW",
            f"tank {self.tank_length:.2f} x {self.tank_width:.2f} x {self.tank_height:.2f} m, oil "
            f"{self.oil_volume:.1f} m3, conservator {self.conservator_volume:.2f} m3",
            f"masses: total {self.total_mass / 1e3:.1f} t, transport {self.transport_mass / 1e3:.1f} t",
            f"retention pit {self.pit_length:.2f} x {self.pit_width:.2f} m, {self.pit_depth:.2f} m deep",
        ]

    # 3D
    def active_part(self) -> Assembly:
        """Core and windings, the bottom of the core at the origin."""
        section = self.core_section()
        limb_bottom = self.yoke_height
        primitives = []
        for index in range(3):
            x = (index - 1) * self.limb_pitch
            primitives.append(
                p3d.ExtrudedProfile(
                    d3d.Frame3D(d3d.Point3D(x, 0.0, limb_bottom), d3d.X3D, d3d.Y3D, d3d.Z3D),
                    section,
                    [],
                    self.window_height,
                    color=CORE_COLOR,
                    name=f"Limb {index + 1}",
                )
            )
            winding_bottom = limb_bottom + self.technology.winding_end_clearance
            for winding, color in ((self.mv_winding, PRESSBOARD_COLOR), (self.hv_winding, COPPER_COLOR)):
                primitives.append(
                    p3d.HollowCylinder.from_end_points(
                        d3d.Point3D(x, 0.0, winding_bottom),
                        d3d.Point3D(x, 0.0, winding_bottom + winding.height),
                        winding.inner_radius,
                        winding.outer_radius,
                        color=color,
                        name=f"{winding.name} {index + 1}",
                    )
                )
        for name, z in (
            ("Lower yoke", 0.5 * self.yoke_height),
            ("Upper yoke", self.core_height - 0.5 * self.yoke_height),
        ):
            # The yoke section, in the (y, z) plane, extruded along x
            primitives.append(
                p3d.ExtrudedProfile(
                    d3d.Frame3D(d3d.Point3D(-0.5 * self.core_length, 0.0, z), d3d.Y3D, d3d.Z3D, d3d.X3D),
                    section,
                    [],
                    self.core_length,
                    color=CORE_COLOR,
                    name=name,
                )
            )
        return Assembly(primitives, [d3d.OXYZ] * len(primitives), name=f"{self.name} active part")

    def _radiators(self) -> list:
        technology = self.technology
        primitives = []
        per_side = self.number_radiators // 2
        pitch = technology.panel_width + technology.radiator_gap
        bottom = self.base_height + 0.3
        for side in (-1.0, 1.0):
            for index in range(per_side):
                x = (index - 0.5 * (per_side - 1)) * pitch
                for panel in range(self.panels_per_radiator):
                    y = side * (0.5 * self.tank_width + 0.15 + panel * technology.panel_pitch)
                    primitives.append(
                        box(
                            x - 0.5 * technology.panel_width,
                            x + 0.5 * technology.panel_width,
                            y - 0.006,
                            y + 0.006,
                            bottom,
                            bottom + self.panel_length,
                            color=TANK_COLOR,
                            name=f"Radiator {side:+.0f} {index + 1} panel {panel + 1}",
                        )
                    )
                for z in (bottom + 0.1, bottom + self.panel_length - 0.1):
                    primitives.append(
                        bar(
                            d3d.Point3D(x, side * 0.5 * self.tank_width, z),
                            d3d.Point3D(x, side * (0.5 * self.tank_width + self.radiator_depth - 0.1), z),
                            0.05,
                            color=TANK_COLOR,
                            name=f"Radiator {side:+.0f} {index + 1} header",
                        )
                    )
                if self.cooling == "ONAF":
                    primitives.append(
                        p3d.Cylinder(
                            d3d.Frame3D(
                                d3d.Point3D(
                                    x, side * (0.5 * self.tank_width + 0.5 * self.radiator_depth), bottom - 0.2
                                ),
                                d3d.X3D,
                                d3d.Y3D,
                                d3d.Z3D,
                            ),
                            0.3,
                            0.15,
                            color=GALVANIZED_STEEL_COLOR,
                            name=f"Fan {side:+.0f} {index + 1}",
                        )
                    )
        return primitives

    def to_design3d(self, frame: d3d.Frame3D = d3d.OXYZ, detailed: bool = True) -> Assembly:
        """Transformer on its plinths in its retention pit, the center of the pit at the origin of the frame."""
        primitives = []
        # Retention pit: concrete walls around the pebbles, plinths carrying the tank
        half_length, half_width = 0.5 * self.pit_length, 0.5 * self.pit_width
        outer = d3dw.ClosedPolygon2D(
            [
                d3d.Point2D(-half_length - 0.2, -half_width - 0.2),
                d3d.Point2D(half_length + 0.2, -half_width - 0.2),
                d3d.Point2D(half_length + 0.2, half_width + 0.2),
                d3d.Point2D(-half_length - 0.2, half_width + 0.2),
            ]
        )
        inner = d3dw.ClosedPolygon2D(
            [
                d3d.Point2D(-half_length, -half_width),
                d3d.Point2D(-half_length, half_width),
                d3d.Point2D(half_length, half_width),
                d3d.Point2D(half_length, -half_width),
            ]
        )
        primitives.append(
            p3d.ExtrudedProfile(
                d3d.Frame3D(d3d.Point3D(0.0, 0.0, -self.pit_depth), d3d.X3D, d3d.Y3D, d3d.Z3D),
                outer,
                [inner],
                self.pit_depth + 0.1,
                color=CONCRETE_COLOR,
                name="Retention pit walls",
            )
        )
        primitives.append(
            box(-half_length, half_length, -half_width, half_width, 0.0, 0.03, color=GRAVEL_COLOR, name="Pebbles")
        )
        for y in (-0.3 * self.tank_width, 0.3 * self.tank_width):
            primitives.append(
                box(
                    -0.5 * self.tank_length,
                    0.5 * self.tank_length,
                    y - 0.2,
                    y + 0.2,
                    0.03,
                    self.base_height,
                    color=CONCRETE_COLOR,
                    name="Plinth",
                )
            )
        # Tank and cover
        primitives.append(
            box(
                -0.5 * self.tank_length,
                0.5 * self.tank_length,
                -0.5 * self.tank_width,
                0.5 * self.tank_width,
                self.base_height,
                self.cover_height,
                color=TANK_COLOR,
                name="Tank",
            )
        )
        primitives.append(
            box(
                -0.5 * self.tank_length - 0.05,
                0.5 * self.tank_length + 0.05,
                -0.5 * self.tank_width - 0.05,
                0.5 * self.tank_width + 0.05,
                self.cover_height - 0.05,
                self.cover_height + 0.02,
                color=TANK_COLOR,
                name="Cover",
            )
        )
        primitives.extend(self._radiators())
        # Conservator on two brackets
        axis = self.conservator_axis
        primitives.append(
            bar(
                axis - d3d.Vector3D(0.5 * self.conservator_length, 0.0, 0.0),
                axis + d3d.Vector3D(0.5 * self.conservator_length, 0.0, 0.0),
                0.5 * self.conservator_diameter,
                color=TANK_COLOR,
                name="Conservator",
            )
        )
        for sign in (-1.0, 1.0):
            x = sign * 0.35 * self.conservator_length
            primitives.append(
                box(
                    x - 0.05,
                    x + 0.05,
                    axis.y - 0.05,
                    axis.y + 0.05,
                    self.cover_height,
                    axis.z - 0.4 * self.conservator_diameter,
                    color=TANK_COLOR,
                    name="Conservator bracket",
                )
            )
        # Bushings on turrets
        for voltage, positions, bushing, turret_radius in (
            ("HV", self.hv_bushing_positions(), self.hv_bushing, 0.18),
            ("MV", self.mv_bushing_positions(), self.mv_bushing, 0.14),
        ):
            for index, position in enumerate(positions):
                turret_top = position + d3d.Vector3D(0.0, 0.0, self.turret_height)
                primitives.append(bar(position, turret_top, turret_radius, color=TANK_COLOR, name=f"{voltage} turret"))
                insulator = bushing.to_design3d(d3d.Frame3D(turret_top, d3d.X3D, d3d.Y3D, d3d.Z3D), detailed)
                insulator.name = f"{voltage} bushing {index + 1}"
                primitives.append(insulator)
                top = turret_top + d3d.Vector3D(0.0, 0.0, bushing.height)
                primitives.append(
                    bar(top, top + d3d.Vector3D(0.0, 0.0, 0.05), 0.04, name=f"{voltage} terminal {index + 1}")
                )
        return Assembly(primitives, [frame] * len(primitives), name=self.name)
