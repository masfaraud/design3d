"""
Line bay of the substation: the apparatuses between the busbars and the incoming overhead line.

From the busbars to the line, a bay holds the busbar disconnector, the circuit breaker, the current transformers,
the line disconnector with its earthing switch, the voltage transformers and the surge arresters, then the gantry
where the line is anchored through insulator strings. The apparatuses are connected by rigid aluminium tubes, the
gantry to the surge arresters by a flexible downlead with a sag. The busbars run across the bays, perpendicular to
their axis, on post insulators carried by steel posts at the boundaries of the bay, and each phase of the bay rises
to its busbar over the busbars of the other phases.

The layout of the bay is set by a few architecture parameters (phase spacing, side clearance to the boundary of the
bay, gap between the apparatuses, height of the busbars and of the gantry). Their initial values are tight, and the
bay is designed by iterations: the clearances are checked on the live and earthed parts in the closed and open
states of the disconnectors (see live_parts.py), and each violated clearance changes the parameter that resolves
it: the open blades of the disconnectors widen the phase spacing, the gantry columns and the busbar posts widen the
bay, the busbars rise over the connections of the other phases... The conductors and the post insulators are
designed again at each iteration, the short-circuit forces depending on the phase spacing.

The axis of the bay is x, from the busbars towards the line, the phases L1, L2, L3 are along y, and z is upwards
from the ground. The busbar of L1 is at x = 0.
"""

import math
from dataclasses import dataclass, replace

import design3d as d3d
from design3d.core import Assembly
from substation_components.checks import Constraint
from substation_components.clearances import InsulationLevel, PollutionClass
from substation_components.conductors import (
    ALUMINIUM_COLOR,
    FlexibleConductor,
    ShortCircuit,
    choose_flexible_conductor,
    choose_tube,
)
from substation_components.insulator import PostInsulatorDesign, PostInsulatorRequirements
from substation_components.live_parts import EARTH, Capsule, check_clearances, segment_capsules
from substation_components.switchgear import (
    SUPPORT_HEIGHT,
    SUPPORT_WIDTH,
    Apparatus,
    CircuitBreaker,
    CurrentTransformer,
    Disconnector,
    SurgeArrester,
    VoltageTransformer,
    bar,
    box,
)

PHASES = ("L1", "L2", "L3")
# Standard cantilever strength classes of the post insulators (IEC 60273)
CANTILEVER_CLASSES = (4e3, 6e3, 8e3, 10e3, 12.5e3)
GANTRY_SECTION = 0.4
GANTRY_RADIUS = 0.5 * GANTRY_SECTION * math.sqrt(2.0)
GANTRY_PEAK_SECTION = 0.15
GANTRY_PEAK_HEIGHT = 1.5


def sagged_points(start: d3d.Point3D, end: d3d.Point3D, sag: float, number_segments: int = 8) -> list[d3d.Point3D]:
    """Points of a parabolic conductor between two clamps, with a sag at mid span under their chord."""
    points = []
    for index in range(number_segments + 1):
        t = index / number_segments
        points.append(start + (end - start) * t - d3d.Vector3D(0.0, 0.0, 4.0 * sag * t * (1.0 - t)))
    return points


@dataclass
class LineBayRequirements:
    """
    Requirements of a line bay.

    :param insulation_level: insulation level of the network.
    :param pollution: site pollution severity class.
    :param short_circuit: short-circuit at the substation.
    :param current: permanent current of the bay.
    :param busbar_current: permanent current of the busbars.
    :param downlead_tension: tension of the flexible downlead from the gantry.
    :param wind_load: load of the wind on an apparatus, added to the short-circuit load on the post insulators.
    """

    insulation_level: InsulationLevel
    pollution: PollutionClass
    short_circuit: ShortCircuit
    current: float
    busbar_current: float
    downlead_tension: float = 1.5e3
    wind_load: float = 0.5e3

    @property
    def isolating_distance(self) -> float:
        """Isolating distance of the disconnectors, 15 % longer than N."""
        return 1.15 * self.insulation_level.phase_to_earth


@dataclass
class BayParameters:
    """
    Architecture parameters of the bay.

    :param phase_spacing: distance between the axes of neighbouring phases.
    :param side_clearance: distance from the axis of an outer phase to the boundary of the bay, where the gantry
        columns and the busbar posts stand.
    :param apparatus_gap: gap along the axis between the footprints of neighbouring apparatuses.
    :param busbar_spacing: distance between the busbars of neighbouring phases, along the axis of the bay.
    :param busbar_gap: gap along the axis between the busbar of L1 and the footprint of the busbar disconnector.
    :param busbar_height: height of the axis of the busbars.
    :param gantry_gap: gap along the axis between the footprint of the last apparatus and the gantry.
    :param gantry_height: height of the top of the gantry beam.
    """

    phase_spacing: float
    side_clearance: float
    apparatus_gap: float
    busbar_spacing: float
    busbar_gap: float
    busbar_height: float
    gantry_gap: float
    gantry_height: float

    @classmethod
    def initial(cls, insulation_level: InsulationLevel) -> "BayParameters":
        """
        Tight first guesses from the clearance N: the phases spaced by N plus the head of a current transformer,
        the busbars just over the apparatuses, and the gantry as low as its strings allow. The apparatuses are
        spaced by an access for their maintenance (ladders, aerial work platforms).
        """
        clearance = insulation_level.phase_to_earth
        return cls(
            phase_spacing=clearance + 0.5,
            side_clearance=clearance,
            apparatus_gap=1.5,
            busbar_spacing=clearance + 0.5,
            busbar_gap=0.5,
            busbar_height=SUPPORT_HEIGHT + 2.0,
            gantry_gap=1.0,
            gantry_height=SUPPORT_HEIGHT + 3.0,
        )

    @property
    def width(self) -> float:
        """Width of the bay, which is the distance between the axes of neighbouring bays."""
        return 2.0 * (self.phase_spacing + self.side_clearance)

    def phases(self) -> dict[str, float]:
        return {phase: (index - 1) * self.phase_spacing for index, phase in enumerate(PHASES)}


@dataclass
class Conductor:
    """Conductor of a phase along a polyline, a rigid tube or a flexible conductor."""

    name: str
    phase: str
    points: list[d3d.Point3D]
    radius: float
    kind: str

    @property
    def length(self) -> float:
        return sum((end - start).norm() for start, end in zip(self.points[:-1], self.points[1:]))

    def parts(self) -> list[Capsule]:
        return segment_capsules(self.points, self.radius, self.phase, self.name, self.kind)

    def to_design3d(self):
        bars = [
            bar(start, end, self.radius, color=ALUMINIUM_COLOR, name=f"{self.name} {index + 1}")
            for index, (start, end) in enumerate(zip(self.points[:-1], self.points[1:]))
        ]
        if len(bars) == 1:
            return bars[0]
        return Assembly(bars, [d3d.OXYZ] * len(bars), name=self.name)


@dataclass
class EarthedStructure:
    """Steel structure at the earth potential, a beam or a post of square section."""

    name: str
    start: d3d.Point3D
    end: d3d.Point3D
    section: float
    kind: str

    def parts(self) -> list[Capsule]:
        return [Capsule(self.start, self.end, 0.5 * self.section * math.sqrt(2.0), EARTH, self.name, self.kind)]

    def to_design3d(self):
        """Box between the ends along the structure, of its section across it."""
        bounds = []
        for start, end in zip(self.start, self.end):
            low, high = min(start, end), max(start, end)
            if high - low < self.section:
                center = 0.5 * (low + high)
                low, high = center - 0.5 * self.section, center + 0.5 * self.section
            bounds.extend((low, high))
        return box(*bounds, name=self.name)


@dataclass
class InsulatorPlacement:
    """Insulator placed with its bottom flange at a point, its axis along a direction."""

    name: str
    insulator: PostInsulatorDesign
    base: d3d.Point3D
    axis: d3d.Vector3D

    def to_design3d(self) -> Assembly:
        axis = self.axis.unit_vector()
        u = axis.deterministic_unit_normal_vector()
        frame = d3d.Frame3D(self.base, u, axis.cross(u), axis)
        assembly = self.insulator.to_design3d(frame)
        assembly.name = self.name
        return assembly


class LineBay:
    """
    Line bay designed by iterations on its architecture parameters.

    :param requirements: electrical requirements of the bay.
    :param parameters: initial architecture parameters, tight by default.
    :param maximum_iterations: maximum number of iterations.
    """

    def __init__(
        self,
        requirements: LineBayRequirements,
        parameters: BayParameters = None,
        maximum_iterations: int = 40,
        name: str = "Line bay",
    ):
        self.requirements = requirements
        self.parameters = parameters or BayParameters.initial(requirements.insulation_level)
        self.name = name
        self.iterations = []
        self.span = 3.0
        self.cantilever_load = CANTILEVER_CLASSES[0]
        for _ in range(maximum_iterations):
            self._build()
            violations = self.violations()
            actions = self._resolve(violations)
            self.iterations.append(self._iteration_summary(violations, actions))
            if not violations:
                return
        raise ValueError(f"{self.name}: no layout found in {maximum_iterations} iterations")

    # Design
    def _design_insulator(self):
        """Post insulator for the short-circuit load of the tubes of the previous layout, rounded up to a class."""
        load = self.short_circuit_force * self.span + self.requirements.wind_load
        self.cantilever_load = next((c for c in CANTILEVER_CLASSES if c >= load), CANTILEVER_CLASSES[-1])
        self.insulator = PostInsulatorDesign(
            PostInsulatorRequirements(
                self.requirements.insulation_level, self.requirements.pollution, self.cantilever_load
            ),
            name=f"{self.name} post insulator",
        )

    @property
    def short_circuit_force(self) -> float:
        return self.requirements.short_circuit.force_per_length(self.parameters.phase_spacing)

    def _build(self):
        parameters = self.parameters
        requirements = self.requirements
        self._design_insulator()
        phases = parameters.phases()
        isolating_distance = requirements.isolating_distance
        apparatuses = [
            Disconnector("Busbar disconnector", 0.0, phases, self.insulator, isolating_distance),
            CircuitBreaker("Circuit breaker", 0.0, phases, self.insulator),
            CurrentTransformer("Current transformer", 0.0, phases, self.insulator),
            Disconnector("Line disconnector", 0.0, phases, self.insulator, isolating_distance, earthing_switch=True),
            VoltageTransformer("Voltage transformer", 0.0, phases, self.insulator),
            SurgeArrester("Surge arrester", 0.0, phases, self.insulator),
        ]
        cursor = parameters.busbar_gap
        for apparatus in apparatuses:
            apparatus.position = cursor + 0.5 * apparatus.length
            cursor += apparatus.length + parameters.apparatus_gap
        self.apparatuses: list[Apparatus] = apparatuses
        self.gantry_position = cursor - parameters.apparatus_gap + parameters.gantry_gap + 0.5 * GANTRY_SECTION
        self.busbar_positions = {phase: -index * parameters.busbar_spacing for index, phase in enumerate(PHASES)}

        # Conductors: the busbars, the risers to the busbars, the connections between the apparatuses
        connection_spans = []
        risers, connections = [], []
        for phase, y in phases.items():
            terminal = apparatuses[0].terminals(y)[0]
            busbar_point = d3d.Point3D(self.busbar_positions[phase], y, parameters.busbar_height)
            risers.append((phase, [terminal, busbar_point]))
            connection_spans.append((busbar_point - terminal).norm())
            for apparatus, next_apparatus in zip(apparatuses[:-1], apparatuses[1:]):
                start, end = apparatus.terminals(y)[1], next_apparatus.terminals(y)[0]
                if not start.is_close(end):
                    connections.append((phase, f"{apparatus.name} - {next_apparatus.name}", [start, end]))
                    connection_spans.append((end - start).norm())
        self.span = max(connection_spans)
        self.tube = choose_tube(requirements.current, self.span, self.short_circuit_force)
        self.busbar_tube = choose_tube(requirements.busbar_current, parameters.width, self.short_circuit_force)
        self.downlead_conductor = choose_flexible_conductor(requirements.current)

        half_width = 0.5 * parameters.width
        conductors = [
            Conductor(
                f"Busbar {phase}",
                phase,
                [
                    d3d.Point3D(self.busbar_positions[phase], -half_width, parameters.busbar_height),
                    d3d.Point3D(self.busbar_positions[phase], half_width, parameters.busbar_height),
                ],
                self.busbar_tube.radius,
                "busbar",
            )
            for phase in PHASES
        ]
        conductors.extend(
            Conductor(f"Busbar riser {phase}", phase, points, self.tube.radius, "busbar riser")
            for phase, points in risers
        )
        conductors.extend(
            Conductor(f"{name} {phase}", phase, points, self.tube.radius, "connection")
            for phase, name, points in connections
        )

        # Busbar supports: post insulators on steel posts at the boundaries of the bay
        structures, insulators = [], []
        insulator_base = parameters.busbar_height - self.busbar_tube.radius - self.insulator.height
        self.busbar_insulator_base = insulator_base
        for phase in PHASES:
            for y in (-half_width, half_width):
                base = d3d.Point3D(self.busbar_positions[phase], y, insulator_base)
                structures.append(
                    EarthedStructure(
                        f"Busbar post {phase} {'left' if y < 0 else 'right'}",
                        d3d.Point3D(base.x, y, 0.0),
                        base,
                        SUPPORT_WIDTH,
                        "busbar support",
                    )
                )
                insulators.append(InsulatorPlacement(f"Busbar insulator {phase}", self.insulator, base, d3d.Z3D))

        # Gantry: two columns at the boundaries of the bay and a beam, the line anchored on strings on both sides
        x_gantry = self.gantry_position
        beam_axis = parameters.gantry_height - 0.5 * GANTRY_SECTION
        for y in (-half_width, half_width):
            structures.append(
                EarthedStructure(
                    f"Gantry column {'left' if y < 0 else 'right'}",
                    d3d.Point3D(x_gantry, y, 0.0),
                    d3d.Point3D(x_gantry, y, parameters.gantry_height),
                    GANTRY_SECTION,
                    "gantry column",
                )
            )
        structures.append(
            EarthedStructure(
                "Gantry beam",
                d3d.Point3D(x_gantry, -half_width, beam_axis),
                d3d.Point3D(x_gantry, half_width, beam_axis),
                GANTRY_SECTION,
                "gantry beam",
            )
        )
        string_length = self.insulator.height
        self.downlead_sag = {}
        self.line_clamps = {}
        self.earth_wire_clamp = d3d.Point3D(x_gantry, 0.0, parameters.gantry_height + GANTRY_PEAK_HEIGHT)
        for phase, y in phases.items():
            for side, direction in (("bay", -1.0), ("line", 1.0)):
                base = d3d.Point3D(x_gantry + direction * 0.5 * GANTRY_SECTION, y, beam_axis)
                insulators.append(
                    InsulatorPlacement(f"{side.capitalize()} string {phase}", self.insulator, base, direction * d3d.X3D)
                )
            bay_clamp = d3d.Point3D(x_gantry - 0.5 * GANTRY_SECTION - string_length, y, beam_axis)
            line_clamp = d3d.Point3D(x_gantry + 0.5 * GANTRY_SECTION + string_length, y, beam_axis)
            downlead = self._sagged_points(
                bay_clamp, apparatuses[-1].terminals(y)[1], self.downlead_conductor, requirements.downlead_tension
            )
            self.downlead_sag[phase] = self.downlead_conductor.sag(
                (apparatuses[-1].terminals(y)[1] - bay_clamp).norm(), requirements.downlead_tension
            )
            conductors.append(
                Conductor(f"Downlead {phase}", phase, downlead, self.downlead_conductor.radius, "downlead")
            )
            # The overhead line is anchored here (see overhead_line.py)
            self.line_clamps[phase] = line_clamp
        # Peak on the middle of the beam, where the earth wire of the line is anchored
        structures.append(
            EarthedStructure(
                "Gantry peak",
                d3d.Point3D(x_gantry, 0.0, parameters.gantry_height),
                self.earth_wire_clamp,
                GANTRY_PEAK_SECTION,
                "gantry peak",
            )
        )
        self.conductors = conductors
        self.structures = structures
        self.insulators = insulators

    @staticmethod
    def _sagged_points(start, end, conductor: FlexibleConductor, tension: float, number_segments: int = 8):
        """Points of a parabolic conductor between two clamps."""
        return sagged_points(start, end, conductor.sag((end - start).norm(), tension), number_segments)

    # Checks
    def parts(self, is_open: bool) -> list[Capsule]:
        parts = [part for apparatus in self.apparatuses for part in apparatus.parts(is_open)]
        parts.extend(part for conductor in self.conductors for part in conductor.parts())
        parts.extend(part for structure in self.structures for part in structure.parts())
        return parts

    def violations(self):
        """Violated clearances, in the closed and open states of the disconnectors."""
        level = self.requirements.insulation_level
        violations = {}
        for is_open in (False, True):
            for violation in check_clearances(
                self.parts(is_open), level.phase_to_phase, level.phase_to_earth, level.walkway_height
            ):
                key = (violation.part1.owner, violation.part2.owner if violation.part2 else None)
                violations.setdefault(key, violation)
        return list(violations.values())

    def _resolve(self, violations) -> list[str]:
        """Changes the architecture parameters to resolve the violated clearances, each parameter once."""
        changes = {}
        for violation in violations:
            live_kind = violation.part1.kind
            if violation.part2 is None:
                if live_kind in ("downlead", "line"):
                    changes["gantry_height"] = 0.2
                else:
                    changes["busbar_height"] = 0.2
                continue
            other_kind = violation.part2.kind
            kinds = {live_kind, other_kind}
            if violation.part2.is_live:
                if kinds & {"busbar", "busbar riser"}:
                    changes["busbar_height"] = 0.2
                else:
                    changes["phase_spacing"] = 0.05
            elif other_kind in ("gantry column", "busbar support"):
                changes["side_clearance"] = 0.1
            elif other_kind == "gantry beam":
                changes["gantry_gap"] = 0.2
            elif kinds & {"busbar", "busbar riser"}:
                changes["busbar_gap"] = 0.2
            else:
                changes["apparatus_gap"] = 0.1
        if changes:
            self.parameters = replace(
                self.parameters,
                **{name: getattr(self.parameters, name) + increment for name, increment in changes.items()},
            )
        return [f"{name} +{increment * 1e3:.0f} mm" for name, increment in changes.items()]

    def _iteration_summary(self, violations, actions) -> str:
        summary = f"{len(violations)} violated clearances"
        if violations:
            worst = min(violations, key=lambda violation: violation.distance - violation.required)
            summary += f" (worst: {worst}) -> " + ", ".join(actions)
        return summary

    # Results
    @property
    def length(self) -> float:
        """Length of the bay, from the farthest busbar to the gantry."""
        return self.gantry_position + 0.5 * GANTRY_SECTION - min(self.busbar_positions.values())

    def constraints(self) -> list[Constraint]:
        level = self.requirements.insulation_level
        constraints = list(self.insulator.constraints())
        disconnector = self.apparatuses[0]
        constraints.append(
            Constraint("Disconnector open gap", disconnector.open_gap, minimum=self.requirements.isolating_distance)
        )
        constraints.append(
            Constraint("Busbar insulator base over the ground", self.busbar_insulator_base, minimum=SUPPORT_HEIGHT)
        )
        constraints.append(
            Constraint(
                "Lowest live part over the ground",
                min(part.lowest_point for part in self.parts(True) if part.is_live),
                minimum=level.walkway_height,
            )
        )
        for name, tube, span in (
            ("Connection tube", self.tube, self.span),
            ("Busbar tube", self.busbar_tube, self.parameters.width),
        ):
            constraints.append(Constraint(f"{name} deflection", tube.deflection(span), maximum=span / 200.0))
            constraints.append(
                Constraint(
                    f"{name} short-circuit stress",
                    tube.short_circuit_stress(self.short_circuit_force, span),
                    maximum=1.7 * 160e6,
                    unit="MPa",
                    scale=1e-6,
                    decimals=0,
                )
            )
        return constraints

    def report(self) -> list[str]:
        parameters = self.parameters
        level = self.requirements.insulation_level
        short_circuit = self.requirements.short_circuit
        return [
            *(f"iteration {index + 1}: {line}" for index, line in enumerate(self.iterations)),
            f"phase spacing {parameters.phase_spacing:.2f} m, bay width {parameters.width:.2f} m, "
            f"bay length {self.length:.2f} m",
            f"busbars at {parameters.busbar_height:.2f} m, spaced by {parameters.busbar_spacing:.2f} m, "
            f"gantry {parameters.gantry_height:.2f} m high",
            f"peak short-circuit current {short_circuit.peak_current / 1e3:.1f} kA, force "
            f"{self.short_circuit_force:.0f} N/m, post insulators of class {self.cantilever_load / 1e3:g} kN",
            f"connections: {self.tube.name} (longest span {self.span:.2f} m), busbars: {self.busbar_tube.name}, "
            f"downlead: {self.downlead_conductor.name} (sag {max(self.downlead_sag.values()) * 1e3:.0f} mm)",
            f"isolating distance of the disconnectors {self.requirements.isolating_distance * 1e3:.0f} mm, "
            f"N = {level.phase_to_earth * 1e3:.0f} mm, H = {level.walkway_height * 1e3:.0f} mm",
        ]

    def to_design3d(self, is_open: bool = False) -> Assembly:
        components = [apparatus.to_design3d(is_open) for apparatus in self.apparatuses]
        components.extend(conductor.to_design3d() for conductor in self.conductors)
        components.extend(structure.to_design3d() for structure in self.structures)
        components.extend(insulator.to_design3d() for insulator in self.insulators)
        return Assembly(components, [d3d.OXYZ] * len(components), name=self.name)
