"""
Outdoor high voltage switchgear of a bay: one apparatus per phase, aligned along the axis of the bay.

The apparatuses are coarse models, sized by the insulation level through their post insulators (see insulator.py):

- surge arrester and voltage transformer: a column with a single terminal at its top,
- current transformer: a head with the primary conductor passing through, on a column, its tank on the support,
- circuit breaker (live tank): a support column, the interrupting chamber over it, a terminal at each end of the
  chamber,
- center-break disconnector: two rotating columns on a common base, whose blades meet in the middle when closed,
  and turn by 90 degrees to open. Open, the blades stand out towards the neighbouring phase: they set the phase
  spacing of the bay. The line disconnector has an earthing switch, whose blade lies along its base when open.

The base of the insulators is at the support height of IEC 61936-1 (2.25 m over the walkways), so that people may
walk under the apparatuses. The axis of the bay is x, from the busbars towards the line, the phases are along y and
z is upwards, from the ground. Each apparatus gives its live and earthed parts for the clearance checks (see
live_parts.py), its terminals, and its 3D model in its closed or open state.
"""

import math

import design3d as d3d
import design3d.primitives3d as p3d
from design3d.core import Assembly
from substation_components.insulator import GALVANIZED_STEEL_COLOR, PostInsulatorDesign
from substation_components.live_parts import EARTH, Capsule

# Height of the base of the insulators over the walkways (IEC 61936-1)
SUPPORT_HEIGHT = 2.25
# Section of the steel supports, and radius of the capsule enclosing it
SUPPORT_WIDTH = 0.25
SUPPORT_RADIUS = 0.5 * SUPPORT_WIDTH * math.sqrt(2.0)
ALUMINIUM_CAST_COLOR = (0.75, 0.77, 0.80)
TANK_COLOR = (0.55, 0.60, 0.58)
CABINET_COLOR = (0.62, 0.66, 0.70)


def box(xmin, xmax, ymin, ymax, zmin, zmax, color=GALVANIZED_STEEL_COLOR, name=""):
    """Block aligned with the axes."""
    center = d3d.Point3D(0.5 * (xmin + xmax), 0.5 * (ymin + ymax), 0.5 * (zmin + zmax))
    frame = d3d.Frame3D(
        center, d3d.Vector3D(xmax - xmin, 0, 0), d3d.Vector3D(0, ymax - ymin, 0), d3d.Vector3D(0, 0, zmax - zmin)
    )
    return p3d.Block(frame, color=color, name=name)


def bar(start: d3d.Point3D, end: d3d.Point3D, radius: float, color=ALUMINIUM_CAST_COLOR, name=""):
    """Cylinder between two points."""
    return p3d.Cylinder.from_end_points(start, end, radius, color=color, name=name)


def vertical_frame(point: d3d.Point3D) -> d3d.Frame3D:
    return d3d.Frame3D(point, d3d.X3D, d3d.Y3D, d3d.Z3D)


class Apparatus:
    """
    Apparatus of a bay, one per phase.

    :param name: name of the apparatus.
    :param position: abscissa of its center along the axis of the bay.
    :param phases: ordinate of each phase, by name of the phase.
    :param insulator: post insulator of the apparatus.
    """

    kind = "apparatus"

    def __init__(self, name: str, position: float, phases: dict[str, float], insulator: PostInsulatorDesign):
        self.name = name
        self.position = position
        self.phases = phases
        self.insulator = insulator

    @property
    def length(self) -> float:
        """Footprint along the axis of the bay."""
        raise NotImplementedError

    @property
    def column_top(self) -> float:
        """Height of the top flange of an insulator standing on the support."""
        return SUPPORT_HEIGHT + self.insulator.height

    def terminals(self, y: float) -> list[d3d.Point3D]:
        """Terminals of a phase, from the busbar side to the line side (twice the same for a single terminal)."""
        raise NotImplementedError

    def phase_parts(self, phase: str, y: float, is_open: bool) -> list[Capsule]:
        raise NotImplementedError

    def phase_primitives(self, phase: str, y: float, is_open: bool) -> list:
        raise NotImplementedError

    def parts(self, is_open: bool = False) -> list[Capsule]:
        return [part for phase, y in self.phases.items() for part in self.phase_parts(phase, y, is_open)]

    def support_capsule(self, x: float, y: float, top: float, phase: str) -> Capsule:
        return Capsule(
            d3d.Point3D(x, y, 0.0),
            d3d.Point3D(x, y, top),
            SUPPORT_RADIUS,
            EARTH,
            f"{self.name} {phase} support",
            "support",
        )

    def support(self, x: float, y: float, top: float, phase: str):
        half = 0.5 * SUPPORT_WIDTH
        return box(x - half, x + half, y - half, y + half, 0.0, top, name=f"{self.name} {phase} support")

    # Detail level of the insulators in the 3D model, set by to_design3d
    detailed = True

    def column(self, x: float, y: float, bottom: float, phase: str, name: str = "column") -> Assembly:
        assembly = self.insulator.to_design3d(vertical_frame(d3d.Point3D(x, y, bottom)), self.detailed)
        assembly.name = f"{self.name} {phase} {name}"
        return assembly

    def to_design3d(self, is_open: bool = False, detailed: bool = True) -> Assembly:
        self.detailed = detailed
        poles = []
        for phase, y in self.phases.items():
            primitives = self.phase_primitives(phase, y, is_open)
            poles.append(Assembly(primitives, [d3d.OXYZ] * len(primitives), name=f"{self.name} {phase}"))
        return Assembly(poles, [d3d.OXYZ] * len(poles), name=self.name)


class SurgeArrester(Apparatus):
    """Metal oxide surge arrester: a housing on a support, a terminal on its top cap."""

    kind = "surge arrester"
    cap_radius = 0.09
    cap_height = 0.08

    @property
    def length(self) -> float:
        return 0.6

    def terminals(self, y):
        top = d3d.Point3D(self.position, y, self.column_top + self.cap_height)
        return [top, top]

    def phase_parts(self, phase, y, is_open):
        x = self.position
        return [
            self.support_capsule(x, y, SUPPORT_HEIGHT, phase),
            Capsule(
                d3d.Point3D(x, y, self.column_top),
                d3d.Point3D(x, y, self.column_top + self.cap_height),
                self.cap_radius,
                phase,
                f"{self.name} {phase}",
                self.kind,
            ),
        ]

    def phase_primitives(self, phase, y, is_open):
        x = self.position
        return [
            self.support(x, y, SUPPORT_HEIGHT, phase),
            self.column(x, y, SUPPORT_HEIGHT, phase, "housing"),
            bar(
                d3d.Point3D(x, y, self.column_top),
                d3d.Point3D(x, y, self.column_top + self.cap_height),
                self.cap_radius,
                name=f"{self.name} {phase} cap",
            ),
        ]


class VoltageTransformer(Apparatus):
    """Inductive voltage transformer: its earthed tank on the support, the insulator over it, the primary head."""

    kind = "voltage transformer"
    tank_size = 0.5
    tank_height = 0.6
    head_radius = 0.16
    head_height = 0.35

    @property
    def length(self) -> float:
        return self.tank_size + 0.3

    def terminals(self, y):
        top = d3d.Point3D(self.position, y, self.column_top + self.head_height)
        return [top, top]

    def phase_parts(self, phase, y, is_open):
        x = self.position
        half = 0.5 * self.tank_size
        return [
            self.support_capsule(x, y, SUPPORT_HEIGHT, phase),
            Capsule(
                d3d.Point3D(x, y, SUPPORT_HEIGHT - self.tank_height + half),
                d3d.Point3D(x, y, SUPPORT_HEIGHT - half),
                half * math.sqrt(2.0),
                EARTH,
                f"{self.name} {phase} tank",
                "apparatus earth",
            ),
            Capsule(
                d3d.Point3D(x, y, self.column_top),
                d3d.Point3D(x, y, self.column_top + self.head_height),
                self.head_radius,
                phase,
                f"{self.name} {phase}",
                self.kind,
            ),
        ]

    def phase_primitives(self, phase, y, is_open):
        x = self.position
        half = 0.5 * self.tank_size
        return [
            self.support(x, y, SUPPORT_HEIGHT - self.tank_height, phase),
            box(
                x - half,
                x + half,
                y - half,
                y + half,
                SUPPORT_HEIGHT - self.tank_height,
                SUPPORT_HEIGHT,
                color=TANK_COLOR,
                name=f"{self.name} {phase} tank",
            ),
            self.column(x, y, SUPPORT_HEIGHT, phase),
            bar(
                d3d.Point3D(x, y, self.column_top),
                d3d.Point3D(x, y, self.column_top + self.head_height),
                self.head_radius,
                name=f"{self.name} {phase} head",
            ),
        ]


class CurrentTransformer(Apparatus):
    """Head type current transformer: the primary conductor passes through its head, along the axis of the bay."""

    kind = "current transformer"
    tank_size = 0.45
    tank_height = 0.4
    head_radius = 0.25
    head_length = 0.8
    pad_length = 0.08

    @property
    def length(self) -> float:
        return self.head_length + 2.0 * self.pad_length

    @property
    def head_axis(self) -> float:
        return self.column_top + self.head_radius

    def terminals(self, y):
        half = 0.5 * self.head_length + self.pad_length
        return [
            d3d.Point3D(self.position - half, y, self.head_axis),
            d3d.Point3D(self.position + half, y, self.head_axis),
        ]

    def phase_parts(self, phase, y, is_open):
        x = self.position
        half = 0.5 * self.tank_size
        core = 0.5 * self.head_length - self.head_radius
        terminals = self.terminals(y)
        return [
            self.support_capsule(x, y, SUPPORT_HEIGHT - self.tank_height, phase),
            Capsule(
                d3d.Point3D(x, y, SUPPORT_HEIGHT - self.tank_height + half),
                d3d.Point3D(x, y, SUPPORT_HEIGHT - half),
                half * math.sqrt(2.0),
                EARTH,
                f"{self.name} {phase} tank",
                "apparatus earth",
            ),
            Capsule(
                d3d.Point3D(x - core, y, self.head_axis),
                d3d.Point3D(x + core, y, self.head_axis),
                self.head_radius,
                phase,
                f"{self.name} {phase}",
                self.kind,
            ),
            Capsule(terminals[0], terminals[1], 0.03, phase, f"{self.name} {phase}", self.kind),
        ]

    def phase_primitives(self, phase, y, is_open):
        x = self.position
        half = 0.5 * self.tank_size
        terminals = self.terminals(y)
        return [
            self.support(x, y, SUPPORT_HEIGHT - self.tank_height, phase),
            box(
                x - half,
                x + half,
                y - half,
                y + half,
                SUPPORT_HEIGHT - self.tank_height,
                SUPPORT_HEIGHT,
                color=TANK_COLOR,
                name=f"{self.name} {phase} tank",
            ),
            self.column(x, y, SUPPORT_HEIGHT, phase),
            bar(
                d3d.Point3D(x - 0.5 * self.head_length, y, self.head_axis),
                d3d.Point3D(x + 0.5 * self.head_length, y, self.head_axis),
                self.head_radius,
                color=TANK_COLOR,
                name=f"{self.name} {phase} head",
            ),
            bar(terminals[0], terminals[1], 0.03, name=f"{self.name} {phase} primary"),
        ]


class CircuitBreaker(Apparatus):
    """
    Live tank SF6 circuit breaker: on each pole, the support column carries the interrupting chamber, an insulator
    of the same insulation level across its open contacts. The lower terminal faces the busbars, the upper terminal
    the line. The operating mechanism of the three poles is in a cabinet at the foot of the middle pole.
    """

    kind = "circuit breaker"
    housing_radius = 0.13
    housing_height = 0.25
    pad_length = 0.25

    @property
    def length(self) -> float:
        return 2.0 * self.pad_length + 0.3

    @property
    def lower_terminal_height(self) -> float:
        return self.column_top + 0.5 * self.housing_height

    @property
    def chamber_top(self) -> float:
        return self.column_top + self.housing_height + self.insulator.height

    @property
    def upper_terminal_height(self) -> float:
        return self.chamber_top + 0.5 * self.housing_height

    def terminals(self, y):
        return [
            d3d.Point3D(self.position - self.pad_length, y, self.lower_terminal_height),
            d3d.Point3D(self.position + self.pad_length, y, self.upper_terminal_height),
        ]

    def phase_parts(self, phase, y, is_open):
        x = self.position
        terminals = self.terminals(y)
        owner = f"{self.name} {phase}"
        parts = [
            self.support_capsule(x, y, SUPPORT_HEIGHT, phase),
            Capsule(
                d3d.Point3D(x, y, self.column_top),
                d3d.Point3D(x, y, self.column_top + self.housing_height),
                self.housing_radius,
                phase,
                owner,
                self.kind,
            ),
            Capsule(
                d3d.Point3D(x, y, self.chamber_top),
                d3d.Point3D(x, y, self.chamber_top + self.housing_height),
                self.housing_radius,
                phase,
                owner,
                self.kind,
            ),
            Capsule(d3d.Point3D(x, y, terminals[0].z), terminals[0], 0.04, phase, owner, self.kind),
            Capsule(d3d.Point3D(x, y, terminals[1].z), terminals[1], 0.04, phase, owner, self.kind),
        ]
        if math.isclose(y, 0.0, abs_tol=1e-9):
            parts.append(
                Capsule(
                    d3d.Point3D(x, y, 0.9),
                    d3d.Point3D(x, y, 1.5),
                    0.45,
                    EARTH,
                    f"{self.name} mechanism",
                    "apparatus earth",
                )
            )
        return parts

    def phase_primitives(self, phase, y, is_open):
        x = self.position
        terminals = self.terminals(y)
        primitives = [
            self.support(x, y, SUPPORT_HEIGHT, phase),
            self.column(x, y, SUPPORT_HEIGHT, phase, "support column"),
            bar(
                d3d.Point3D(x, y, self.column_top),
                d3d.Point3D(x, y, self.column_top + self.housing_height),
                self.housing_radius,
                name=f"{self.name} {phase} lower housing",
            ),
            self.column(x, y, self.column_top + self.housing_height, phase, "interrupting chamber"),
            bar(
                d3d.Point3D(x, y, self.chamber_top),
                d3d.Point3D(x, y, self.chamber_top + self.housing_height),
                self.housing_radius,
                name=f"{self.name} {phase} upper housing",
            ),
            bar(d3d.Point3D(x, y, terminals[0].z), terminals[0], 0.04, name=f"{self.name} {phase} lower pad"),
            bar(d3d.Point3D(x, y, terminals[1].z), terminals[1], 0.04, name=f"{self.name} {phase} upper pad"),
        ]
        if math.isclose(y, 0.0, abs_tol=1e-9):
            primitives.append(
                box(x - 0.3, x + 0.3, y - 0.3, y + 0.3, 0.6, 1.8, color=CABINET_COLOR, name=f"{self.name} mechanism")
            )
        return primitives


class Disconnector(Apparatus):
    """
    Center-break disconnector, with an optional earthing switch on its line side.

    The distance between the columns is the isolating distance plus the caps: open, the blades turned by 90 degrees
    towards +y leave between them a gap at least the isolating distance, which withstands a higher voltage than the
    insulation to earth (IEC 62271-102), taken 15 % longer than N.

    :param isolating_distance: minimum gap between the open blades.
    :param earthing_switch: whether the disconnector has an earthing switch on its line side.
    """

    kind = "disconnector"
    cap_radius = 0.09
    cap_height = 0.15
    blade_radius = 0.025
    blade_overlap = 0.03
    pad_length = 0.2
    base_height = 0.2

    def __init__(self, name, position, phases, insulator, isolating_distance: float, earthing_switch: bool = False):
        super().__init__(name, position, phases, insulator)
        self.isolating_distance = isolating_distance
        self.earthing_switch = earthing_switch

    @property
    def column_spacing(self) -> float:
        return self.isolating_distance + 2.0 * (self.cap_radius + self.blade_radius)

    @property
    def length(self) -> float:
        return self.column_spacing + 2.0 * self.pad_length

    @property
    def blade_length(self) -> float:
        return 0.5 * self.column_spacing + self.blade_overlap

    @property
    def terminal_height(self) -> float:
        return self.column_top + 0.5 * self.cap_height

    @property
    def blade_height(self) -> float:
        return self.column_top + self.cap_height + self.blade_radius

    @property
    def open_gap(self) -> float:
        """Gap between the open blades."""
        return self.column_spacing - 2.0 * self.blade_radius

    def column_positions(self) -> tuple[float, float]:
        return self.position - 0.5 * self.column_spacing, self.position + 0.5 * self.column_spacing

    def terminals(self, y):
        busbar_side, line_side = self.column_positions()
        return [
            d3d.Point3D(busbar_side - self.pad_length, y, self.terminal_height),
            d3d.Point3D(line_side + self.pad_length, y, self.terminal_height),
        ]

    def blades(self, y: float, is_open: bool) -> list[tuple[d3d.Point3D, d3d.Point3D]]:
        busbar_side, line_side = self.column_positions()
        z = self.blade_height
        if is_open:
            return [(d3d.Point3D(x, y, z), d3d.Point3D(x, y + self.blade_length, z)) for x in (busbar_side, line_side)]
        return [
            (d3d.Point3D(busbar_side, y, z), d3d.Point3D(busbar_side + self.blade_length, y, z)),
            (d3d.Point3D(line_side, y, z), d3d.Point3D(line_side - self.blade_length, y, z)),
        ]

    def earthing_blade(self, y: float) -> tuple[d3d.Point3D, d3d.Point3D]:
        """Blade of the open earthing switch, lying along the base on the side of the line."""
        busbar_side, line_side = self.column_positions()
        z = SUPPORT_HEIGHT + 0.05
        return d3d.Point3D(line_side + 0.15, y - 0.15, z), d3d.Point3D(busbar_side, y - 0.15, z)

    def phase_parts(self, phase, y, is_open):
        busbar_side, line_side = self.column_positions()
        owner = f"{self.name} {phase}"
        terminals = self.terminals(y)
        parts = [
            self.support_capsule(busbar_side, y, SUPPORT_HEIGHT - self.base_height, phase),
            self.support_capsule(line_side, y, SUPPORT_HEIGHT - self.base_height, phase),
            Capsule(
                d3d.Point3D(busbar_side - 0.15, y, SUPPORT_HEIGHT - 0.5 * self.base_height),
                d3d.Point3D(line_side + 0.15, y, SUPPORT_HEIGHT - 0.5 * self.base_height),
                0.15,
                EARTH,
                f"{owner} base",
                "apparatus earth",
            ),
        ]
        for x, terminal in zip((busbar_side, line_side), terminals):
            parts.append(
                Capsule(
                    d3d.Point3D(x, y, self.column_top),
                    d3d.Point3D(x, y, self.column_top + self.cap_height),
                    self.cap_radius,
                    phase,
                    owner,
                    self.kind,
                )
            )
            parts.append(Capsule(d3d.Point3D(x, y, terminal.z), terminal, 0.03, phase, owner, self.kind))
        for start, end in self.blades(y, is_open):
            parts.append(Capsule(start, end, self.blade_radius, phase, owner, self.kind))
        if self.earthing_switch:
            parts.append(Capsule(*self.earthing_blade(y), 0.02, EARTH, f"{owner} earthing switch", "apparatus earth"))
        return parts

    def phase_primitives(self, phase, y, is_open):
        busbar_side, line_side = self.column_positions()
        terminals = self.terminals(y)
        primitives = [
            self.support(busbar_side, y, SUPPORT_HEIGHT - self.base_height, phase),
            self.support(line_side, y, SUPPORT_HEIGHT - self.base_height, phase),
            box(
                busbar_side - 0.15,
                line_side + 0.15,
                y - 0.1,
                y + 0.1,
                SUPPORT_HEIGHT - self.base_height,
                SUPPORT_HEIGHT,
                name=f"{self.name} {phase} base",
            ),
        ]
        for x, terminal, side in zip((busbar_side, line_side), terminals, ("busbar side", "line side")):
            primitives.extend(
                [
                    self.column(x, y, SUPPORT_HEIGHT, phase, f"{side} column"),
                    bar(
                        d3d.Point3D(x, y, self.column_top),
                        d3d.Point3D(x, y, self.column_top + self.cap_height),
                        self.cap_radius,
                        name=f"{self.name} {phase} {side} cap",
                    ),
                    bar(d3d.Point3D(x, y, terminal.z), terminal, 0.03, name=f"{self.name} {phase} {side} pad"),
                ]
            )
        for index, (start, end) in enumerate(self.blades(y, is_open)):
            primitives.append(bar(start, end, self.blade_radius, name=f"{self.name} {phase} blade {index + 1}"))
        if self.earthing_switch:
            primitives.append(
                bar(*self.earthing_blade(y), 0.02, color=GALVANIZED_STEEL_COLOR, name=f"{self.name} {phase} earthing")
            )
        return primitives
