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
import design3d.curves as d3dc
import design3d.edges as d3de
import design3d.primitives3d as p3d
import design3d.shells as d3ds
import design3d.wires as d3dw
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
from substation_components.transformer import TransformerDesign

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
class BayRequirements:
    """
    Requirements of a bay.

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
    :param end_gap: gap along the axis between the footprint of the last apparatus and the end of the bay (the
        gantry of a line bay, the retention pit of a transformer bay).
    :param gantry_height: height of the top of the gantry beam of a line bay.
    """

    phase_spacing: float
    side_clearance: float
    apparatus_gap: float
    busbar_spacing: float
    busbar_gap: float
    busbar_height: float
    end_gap: float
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
            end_gap=1.0,
            gantry_height=SUPPORT_HEIGHT + 3.0,
        )

    @property
    def width(self) -> float:
        """Width of the bay, which is the distance between the axes of neighbouring bays."""
        return 2.0 * (self.phase_spacing + self.side_clearance)

    def phases(self) -> dict[str, float]:
        return {phase: (index - 1) * self.phase_spacing for index, phase in enumerate(PHASES)}

    # Parameters shared by the bays of a substation, so that the busbars run straight through them
    SHARED = ("phase_spacing", "side_clearance", "busbar_spacing", "busbar_height")

    def shared(self) -> dict[str, float]:
        return {name: getattr(self, name) for name in self.SHARED}


@dataclass
class Conductor:
    """
    Conductor of a phase along a polyline, a rigid tube or a flexible conductor.

    The clearances are checked on the capsules of the polyline. In 3D, a rigid tube is a cylinder on each segment of
    the polyline, and a flexible conductor (downlead, slack span, jumper, line, earth wire) the sweep of its circular
    section along a smooth B-spline curve interpolating the polyline, without the kinks of the segments.
    """

    FLEXIBLE_KINDS = ("downlead", "line", "jumper", "earth wire")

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

    @property
    def is_flexible(self) -> bool:
        return self.kind in self.FLEXIBLE_KINDS and len(self.points) > 2

    def to_design3d(self):
        if self.is_flexible:
            curve = d3de.BSplineCurve3D.from_points_interpolation(self.points, min(3, len(self.points) - 1))
            section = d3dw.Contour2D.from_circle(d3dc.Circle2D(d3d.OXY, self.radius))
            sweep = p3d.Sweep(section, d3dw.Wire3D([curve]))
            # The frame mapping of a Sweep builds it again from its mapped path, which costs as much as building it:
            # its faces are kept in a shell, whose frame mapping maps them
            return d3ds.ClosedShell3D(sweep.faces, color=ALUMINIUM_COLOR, name=self.name)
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

    def to_design3d(self, detailed: bool = True) -> Assembly:
        axis = self.axis.unit_vector()
        u = axis.deterministic_unit_normal_vector()
        frame = d3d.Frame3D(self.base, u, axis.cross(u), axis)
        assembly = self.insulator.to_design3d(frame, detailed)
        assembly.name = self.name
        return assembly


class Bay:
    """
    Bay designed by iterations on its architecture parameters, from the busbars to its end.

    :param requirements: electrical requirements of the bay.
    :param parameters: initial architecture parameters, tight by default.
    :param busbar_order: index of the busbar of each phase L1, L2, L3, from the busbar at x = 0 towards -x. A bay
        on the other side of the busbars, turned by 180 degrees, takes them in the reverse order.
    :param busbar_post_sides: sides (-1 or 1 along y) of the bay where the busbar posts stand: the neighbouring bays
        share the posts at their common boundary.
    :param maximum_iterations: maximum number of iterations.
    """

    def __init__(
        self,
        requirements: BayRequirements,
        parameters: BayParameters = None,
        busbar_order: tuple[int, int, int] = (0, 1, 2),
        busbar_post_sides: tuple[float, ...] = (-1.0, 1.0),
        maximum_iterations: int = 40,
        name: str = "Bay",
    ):
        self.requirements = requirements
        self.parameters = parameters or BayParameters.initial(requirements.insulation_level)
        self.busbar_order = busbar_order
        self.busbar_post_sides = busbar_post_sides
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

    def _apparatuses(self, phases: dict[str, float]) -> list[Apparatus]:
        """Apparatuses of the bay, from the busbars to its end."""
        raise NotImplementedError

    def _termination(self, end: float):
        """
        Builds the end of the bay after the last apparatus, from the abscissa of the end of its footprint: adds its
        conductors, earthed structures and insulators, and sets the abscissa of the end of the bay.
        """
        raise NotImplementedError

    def _build(self):
        parameters = self.parameters
        requirements = self.requirements
        self._design_insulator()
        phases = parameters.phases()
        apparatuses = self._apparatuses(phases)
        cursor = parameters.busbar_gap
        for apparatus in apparatuses:
            apparatus.position = cursor + 0.5 * apparatus.length
            cursor += apparatus.length + parameters.apparatus_gap
        self.apparatuses: list[Apparatus] = apparatuses
        self.busbar_positions = {
            phase: -index * parameters.busbar_spacing for phase, index in zip(PHASES, self.busbar_order)
        }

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

        half_width = 0.5 * parameters.width
        self.conductors = [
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
        self.conductors.extend(
            Conductor(f"Busbar riser {phase}", phase, points, self.tube.radius, "busbar riser")
            for phase, points in risers
        )
        self.conductors.extend(
            Conductor(f"{name} {phase}", phase, points, self.tube.radius, "connection")
            for phase, name, points in connections
        )

        # Busbar supports: post insulators on steel posts at the boundaries of the bay
        self.structures, self.insulators = [], []
        insulator_base = parameters.busbar_height - self.busbar_tube.radius - self.insulator.height
        self.busbar_insulator_base = insulator_base
        for phase in PHASES:
            for side in self.busbar_post_sides:
                y = side * half_width
                base = d3d.Point3D(self.busbar_positions[phase], y, insulator_base)
                self.structures.append(
                    EarthedStructure(
                        f"Busbar post {phase} {'left' if y < 0 else 'right'}",
                        d3d.Point3D(base.x, y, 0.0),
                        base,
                        SUPPORT_WIDTH,
                        "busbar support",
                    )
                )
                self.insulators.append(InsulatorPlacement(f"Busbar insulator {phase}", self.insulator, base, d3d.Z3D))
        self._termination(cursor - parameters.apparatus_gap)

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

    def _resolve_termination(self, violation, changes: dict) -> bool:
        """Resolves a violated clearance at the end of the bay, returns whether it did."""
        return False

    def _resolve(self, violations) -> list[str]:
        """Changes the architecture parameters to resolve the violated clearances, each parameter once."""
        changes = {}
        for violation in violations:
            if self._resolve_termination(violation, changes):
                continue
            live_kind = violation.part1.kind
            if violation.part2 is None:
                changes["busbar_height"] = 0.2
                continue
            other_kind = violation.part2.kind
            kinds = {live_kind, other_kind}
            if violation.part2.is_live:
                if kinds & {"busbar", "busbar riser"}:
                    changes["busbar_height"] = 0.2
                else:
                    changes["phase_spacing"] = 0.05
            elif other_kind == "busbar support":
                changes["side_clearance"] = 0.1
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
        """Length of the bay, from the farthest busbar to its end."""
        return self.end_position - min(self.busbar_positions.values())

    def constraints(self) -> list[Constraint]:
        level = self.requirements.insulation_level
        constraints = list(self.insulator.constraints())
        disconnector = self.apparatuses[0]
        constraints.append(
            Constraint(
                f"{self.name} disconnector open gap",
                disconnector.open_gap,
                minimum=self.requirements.isolating_distance,
            )
        )
        constraints.append(
            Constraint(
                f"{self.name} busbar insulator base over the ground", self.busbar_insulator_base, minimum=SUPPORT_HEIGHT
            )
        )
        constraints.append(
            Constraint(
                f"{self.name} lowest live part over the ground",
                min(part.lowest_point for part in self.parts(True) if part.is_live),
                minimum=level.walkway_height,
            )
        )
        for name, tube, span in (
            ("connection tube", self.tube, self.span),
            ("busbar tube", self.busbar_tube, self.parameters.width),
        ):
            constraints.append(
                Constraint(f"{self.name} {name} deflection", tube.deflection(span), maximum=span / 200.0)
            )
            constraints.append(
                Constraint(
                    f"{self.name} {name} short-circuit stress",
                    tube.short_circuit_stress(self.short_circuit_force, span),
                    maximum=1.7 * 160e6,
                    unit="MPa",
                    scale=1e-6,
                    decimals=0,
                )
            )
        return constraints

    def termination_report(self) -> list[str]:
        return []

    def report(self) -> list[str]:
        parameters = self.parameters
        level = self.requirements.insulation_level
        short_circuit = self.requirements.short_circuit
        return [
            *(f"iteration {index + 1}: {line}" for index, line in enumerate(self.iterations)),
            f"phase spacing {parameters.phase_spacing:.2f} m, bay width {parameters.width:.2f} m, "
            f"bay length {self.length:.2f} m",
            f"busbars at {parameters.busbar_height:.2f} m, spaced by {parameters.busbar_spacing:.2f} m",
            f"peak short-circuit current {short_circuit.peak_current / 1e3:.1f} kA, force "
            f"{self.short_circuit_force:.0f} N/m, post insulators of class {self.cantilever_load / 1e3:g} kN",
            f"connections: {self.tube.name} (longest span {self.span:.2f} m), busbars: {self.busbar_tube.name}",
            *self.termination_report(),
            f"isolating distance of the disconnectors {self.requirements.isolating_distance * 1e3:.0f} mm, "
            f"N = {level.phase_to_earth * 1e3:.0f} mm, H = {level.walkway_height * 1e3:.0f} mm",
        ]

    def to_design3d(self, is_open: bool = False, detailed: bool = True) -> Assembly:
        components = [apparatus.to_design3d(is_open, detailed) for apparatus in self.apparatuses]
        components.extend(conductor.to_design3d() for conductor in self.conductors)
        components.extend(structure.to_design3d() for structure in self.structures)
        components.extend(insulator.to_design3d(detailed) for insulator in self.insulators)
        return Assembly(components, [d3d.OXYZ] * len(components), name=self.name)


class LineBay(Bay):
    """
    Line bay: after the busbar disconnector, the circuit breaker and the current transformers, the line disconnector
    with its earthing switch, the voltage transformers and the surge arresters, then the gantry where the overhead
    line is anchored (see overhead_line.py).
    """

    def __init__(
        self, requirements: BayRequirements, parameters: BayParameters = None, name: str = "Line bay", **kwargs
    ):
        super().__init__(requirements, parameters, name=name, **kwargs)

    def _apparatuses(self, phases):
        isolating_distance = self.requirements.isolating_distance
        return [
            Disconnector("Busbar disconnector", 0.0, phases, self.insulator, isolating_distance),
            CircuitBreaker("Circuit breaker", 0.0, phases, self.insulator),
            CurrentTransformer("Current transformer", 0.0, phases, self.insulator),
            Disconnector("Line disconnector", 0.0, phases, self.insulator, isolating_distance, earthing_switch=True),
            VoltageTransformer("Voltage transformer", 0.0, phases, self.insulator),
            SurgeArrester("Surge arrester", 0.0, phases, self.insulator),
        ]

    @property
    def gantry_position(self) -> float:
        return self.end_position - 0.5 * GANTRY_SECTION

    def _termination(self, end):
        """Gantry: two columns at the boundaries of the bay and a beam, the line anchored on strings on both sides."""
        parameters = self.parameters
        requirements = self.requirements
        self.end_position = end + parameters.end_gap + GANTRY_SECTION
        self.downlead_conductor = choose_flexible_conductor(requirements.current)
        half_width = 0.5 * parameters.width
        x_gantry = self.gantry_position
        beam_axis = parameters.gantry_height - 0.5 * GANTRY_SECTION
        for y in (-half_width, half_width):
            self.structures.append(
                EarthedStructure(
                    f"Gantry column {'left' if y < 0 else 'right'}",
                    d3d.Point3D(x_gantry, y, 0.0),
                    d3d.Point3D(x_gantry, y, parameters.gantry_height),
                    GANTRY_SECTION,
                    "gantry column",
                )
            )
        self.structures.append(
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
        last = self.apparatuses[-1]
        for phase, y in parameters.phases().items():
            for side, direction in (("bay", -1.0), ("line", 1.0)):
                base = d3d.Point3D(x_gantry + direction * 0.5 * GANTRY_SECTION, y, beam_axis)
                self.insulators.append(
                    InsulatorPlacement(f"{side.capitalize()} string {phase}", self.insulator, base, direction * d3d.X3D)
                )
            bay_clamp = d3d.Point3D(x_gantry - 0.5 * GANTRY_SECTION - string_length, y, beam_axis)
            terminal = last.terminals(y)[1]
            downlead = self._sagged_points(bay_clamp, terminal, self.downlead_conductor, requirements.downlead_tension)
            self.downlead_sag[phase] = self.downlead_conductor.sag(
                (terminal - bay_clamp).norm(), requirements.downlead_tension
            )
            self.conductors.append(
                Conductor(f"Downlead {phase}", phase, downlead, self.downlead_conductor.radius, "downlead")
            )
            # The overhead line is anchored here (see overhead_line.py)
            self.line_clamps[phase] = d3d.Point3D(x_gantry + 0.5 * GANTRY_SECTION + string_length, y, beam_axis)
        # Peak on the middle of the beam, where the earth wire of the line is anchored
        self.structures.append(
            EarthedStructure(
                "Gantry peak",
                d3d.Point3D(x_gantry, 0.0, parameters.gantry_height),
                self.earth_wire_clamp,
                GANTRY_PEAK_SECTION,
                "gantry peak",
            )
        )

    def _resolve_termination(self, violation, changes):
        if violation.part2 is None:
            if violation.part1.kind == "downlead":
                changes["gantry_height"] = 0.2
                return True
            return False
        if violation.part2.kind == "gantry column":
            changes["side_clearance"] = 0.1
            return True
        if violation.part2.kind in ("gantry beam", "gantry peak"):
            changes["end_gap"] = 0.2
            return True
        return False

    def termination_report(self):
        return [
            f"gantry {self.parameters.gantry_height:.2f} m high, downlead: {self.downlead_conductor.name} "
            f"(sag {max(self.downlead_sag.values()) * 1e3:.0f} mm)"
        ]


class TransformerBay(Bay):
    """
    Transformer bay: after the busbar disconnector, the circuit breaker and the current transformers, the surge
    arresters protect the transformer, at the end of the bay in its retention pit, its HV bushings facing the bay.
    The connections from the surge arresters rise to the HV terminals of the transformer, over its cover and clear of
    its conservator, whose earthed parts are checked with the parts of the bay.

    :param transformer: the transformer of the bay.
    """

    def __init__(
        self,
        requirements: BayRequirements,
        transformer: TransformerDesign,
        parameters: BayParameters = None,
        name: str = "Transformer bay",
        **kwargs,
    ):
        self.transformer = transformer
        super().__init__(requirements, parameters, name=name, **kwargs)

    def _apparatuses(self, phases):
        isolating_distance = self.requirements.isolating_distance
        return [
            Disconnector("Busbar disconnector", 0.0, phases, self.insulator, isolating_distance),
            CircuitBreaker("Circuit breaker", 0.0, phases, self.insulator),
            CurrentTransformer("Current transformer", 0.0, phases, self.insulator),
            SurgeArrester("Surge arrester", 0.0, phases, self.insulator),
        ]

    @property
    def transformer_frame(self) -> d3d.Frame3D:
        """Frame of the transformer: its length across the bay, its HV side (-y of the transformer) facing the bay."""
        return d3d.Frame3D(d3d.Point3D(self.transformer_position, 0.0, 0.0), -d3d.Y3D, d3d.X3D, d3d.Z3D)

    def _termination(self, end):
        transformer = self.transformer
        self.transformer_position = end + self.parameters.end_gap + 0.5 * transformer.pit_width
        self.end_position = end + self.parameters.end_gap + transformer.pit_width
        frame = self.transformer_frame
        terminals = [frame.local_to_global_coordinates(point) for point in transformer.hv_terminals()]
        last = self.apparatuses[-1]
        # The phases L1, L2, L3 go to the bushings in the order of their ordinates
        terminals.sort(key=lambda point: point.y)
        for (phase, y), terminal in zip(self.parameters.phases().items(), terminals):
            self.conductors.append(
                Conductor(
                    f"Transformer connection {phase}",
                    phase,
                    [last.terminals(y)[1], terminal],
                    self.tube.radius,
                    "transformer connection",
                )
            )
            self.conductors.append(
                Conductor(
                    f"Transformer terminal {phase}",
                    phase,
                    [terminal, terminal - d3d.Vector3D(0.0, 0.0, 0.05)],
                    0.06,
                    "transformer terminal",
                )
            )
        self.transformer_parts = self._transformer_parts(frame)

    def _transformer_parts(self, frame: d3d.Frame3D) -> list[Capsule]:
        """Earthed parts of the transformer near the live parts: the edges of the cover, the HV turrets, the
        conservator."""
        transformer = self.transformer
        half_length, half_width = 0.5 * transformer.tank_length, 0.5 * transformer.tank_width
        z = transformer.cover_height
        corners = [d3d.Point3D(sx * half_length, sy * half_width, z) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        parts = [
            Capsule(
                frame.local_to_global_coordinates(corners[index]),
                frame.local_to_global_coordinates(corners[(index + 1) % 4]),
                0.05,
                EARTH,
                "Transformer cover",
                "transformer",
            )
            for index in range(4)
        ]
        for position in transformer.hv_bushing_positions():
            parts.append(
                Capsule(
                    frame.local_to_global_coordinates(position),
                    frame.local_to_global_coordinates(position + d3d.Vector3D(0.0, 0.0, transformer.turret_height)),
                    0.18,
                    EARTH,
                    "Transformer HV turret",
                    "transformer",
                )
            )
        axis = transformer.conservator_axis
        half = d3d.Vector3D(0.5 * transformer.conservator_length, 0.0, 0.0)
        parts.append(
            Capsule(
                frame.local_to_global_coordinates(axis - half),
                frame.local_to_global_coordinates(axis + half),
                0.5 * transformer.conservator_diameter,
                EARTH,
                "Transformer conservator",
                "transformer",
            )
        )
        return parts

    def parts(self, is_open):
        return super().parts(is_open) + self.transformer_parts

    def _resolve_termination(self, violation, changes):
        if violation.part2 is not None and violation.part2.kind == "transformer":
            changes["end_gap"] = 0.2
            return True
        return False

    def termination_report(self):
        return [
            f"transformer {self.transformer_position - min(self.busbar_positions.values()):.2f} m from the "
            f"farthest busbar, gap to its pit {self.parameters.end_gap:.2f} m"
        ]

    def to_design3d(self, is_open=False, detailed=True):
        assembly = super().to_design3d(is_open, detailed)
        transformer = self.transformer.to_design3d(self.transformer_frame, detailed)
        return Assembly([*assembly.components, transformer], [*assembly.positions, d3d.OXYZ], name=self.name)
