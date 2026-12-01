"""
Overhead line entering the substation: the terminal tower and the slack span down to the gantry of the line bay.

The line comes from its last regular span, whose sag at the maximum temperature sets the height of the conductors on
the towers over the ground clearance. The phases are arranged in a triangle on the terminal tower: two of them on
the lower crossarms, on both sides of the body, the third one on an upper crossarm over the first one. The spacing of
the phases follows EN 50341-1 (5.4.3, simplified): D = k sqrt(f + lk) + k_pp D_pp, with the sag f of the regular
span, the length lk of the swinging insulator strings (none on a tension tower), and the phase-to-phase clearance
D_pp. The earth wire, on a peak at the top of the tower, shields the phases under a protection angle of 30 degrees.

The terminal tower is a square lattice tower, tapered from its base to the bottom of its head: four legs, horizontal
members at the panel levels, and crossed diagonals on its faces. Its crossarms are pyramids of four members,
whose tips carry the tension insulator strings, the jumpers of the phases passing under them.

From the tower, the slack span crosses over the fence to the gantry with a low tension: the phases go from the
triangle of the tower to the horizontal arrangement of the bay, and the earth wire to the peak of the gantry. The
clearances are checked on the conductors, the jumpers, the tower and the gantry (see live_parts.py), and the
architecture parameters of the tower (reach of the crossarms, height of the earth wire peak, vertical spacing of the
crossarms) change by iterations until no clearance is violated.

The axis of the line is the axis x of the bay, the tower beyond the gantry, the line going on towards +x. All the
lengths are in meters.
"""

import math
from dataclasses import dataclass, replace

import design3d as d3d
import design3d.primitives3d as p3d
from design3d.core import Assembly
from substation_components.bay import Conductor, InsulatorPlacement, LineBay, sagged_points
from substation_components.checks import Constraint
from substation_components.clearances import InsulationLevel
from substation_components.conductors import FlexibleConductor
from substation_components.insulator import GALVANIZED_STEEL_COLOR, PostInsulatorDesign
from substation_components.live_parts import EARTH, Capsule, check_clearances
from substation_components.switchgear import bar, box

CONCRETE_COLOR = (0.70, 0.69, 0.66)
PHASE_ORDER = ("L1", "L2", "L3")


@dataclass
class OverheadLineRequirements:
    """
    Requirements of the line entering the substation.

    :param insulation_level: insulation level of the line.
    :param conductor: phase conductor.
    :param earth_wire: earth wire.
    :param span: length of the regular spans of the line.
    :param hot_tension_ratio: horizontal tension of the conductors at their maximum temperature, as a fraction of
        their breaking load.
    :param ground_clearance: minimum height of the conductors over the ground outside the substation (French
        technical order, simplified for 63 kV).
    :param slack_span: distance from the gantry to the terminal tower.
    :param slack_tension: tension of the phases and of the earth wire in the slack span.
    :param swing_factor: factor k of the phase spacing (EN 50341-1, for swing angles of 40 to 55 degrees).
    :param shielding_angle: maximum angle from the vertical between the earth wire and the phases.
    :param maximum_deviation: largest angle of the slack span from the axis of the line bay, which its gantry takes.
    """

    insulation_level: InsulationLevel
    conductor: FlexibleConductor
    earth_wire: FlexibleConductor
    span: float = 300.0
    hot_tension_ratio: float = 0.12
    ground_clearance: float = 6.0
    slack_span: float = 40.0
    slack_tension: float = 2.0e3
    swing_factor: float = 0.65
    shielding_angle: float = math.radians(30.0)
    maximum_deviation: float = math.radians(45.0)

    @property
    def hot_tension(self) -> float:
        return self.hot_tension_ratio * self.conductor.rated_tensile_strength

    @property
    def span_sag(self) -> float:
        """Sag of the regular spans at the maximum temperature."""
        return self.conductor.sag(self.span, self.hot_tension)

    @property
    def phase_spacing(self) -> float:
        """Minimum distance between the phases on the towers, D = k sqrt(f) + 0.75 D_pp (tension strings, lk = 0)."""
        return self.swing_factor * math.sqrt(self.span_sag) + 0.75 * self.insulation_level.phase_to_phase


@dataclass
class TowerParameters:
    """
    Architecture parameters of the terminal tower.

    :param arm_reach: horizontal distance from the axis of the tower to the tips of the crossarms.
    :param level_spacing: vertical distance between the lower and the upper crossarms.
    :param peak_margin: height of the earth wire over the height giving the shielding angle.
    :param head_width: width of the body over its tapered part.
    :param arm_height: height of the crossarms at the body.
    :param string_hardware: length of the hardware of the tension strings (yoke plates, extension links, clamp),
        between the insulator and the conductor.
    """

    arm_reach: float
    level_spacing: float
    peak_margin: float = 0.0
    head_width: float = 1.2
    arm_height: float = 0.8
    string_hardware: float = 0.2

    @classmethod
    def initial(cls, requirements: OverheadLineRequirements, string_length: float) -> "TowerParameters":
        """
        Tight first guesses: the phases at the minimum spacing D, the tips of the crossarms as close to the body
        as the insulator strings.
        """
        spacing = requirements.phase_spacing
        return cls(arm_reach=max(0.5 * spacing, 0.6 + string_length), level_spacing=spacing)


@dataclass
class TowerMember:
    """Steel member of the lattice tower, a bar between two points."""

    name: str
    start: d3d.Point3D
    end: d3d.Point3D
    radius: float

    def part(self) -> Capsule:
        return Capsule(self.start, self.end, self.radius, EARTH, self.name, "tower")

    def to_design3d(self):
        return p3d.Cylinder.from_end_points(
            self.start, self.end, self.radius, color=GALVANIZED_STEEL_COLOR, name=self.name
        )


class TerminalTower:
    """
    Square lattice terminal tower, built in its own frame: the origin at the foot of its axis, x along the line (the
    bisector of the slack span and of the next span), y along the crossarms, z upwards.

    :param frame: frame of the tower.
    :param lower_arm_height: height of the lower crossarms, where the phases L1 and L3 are anchored.
    :param parameters: architecture parameters.
    :param shielding_angle: maximum angle between the earth wire and the phases, from the vertical.
    """

    leg_radius = 0.06
    brace_radius = 0.035
    panel_height = 3.0

    def __init__(
        self, frame: d3d.Frame3D, lower_arm_height: float, parameters: TowerParameters, shielding_angle: float
    ):
        self.frame = frame
        self.parameters = parameters
        self.lower_arm_height = lower_arm_height
        self.upper_arm_height = lower_arm_height + parameters.level_spacing
        # The earth wire sees the farthest phases under the shielding angle
        self.peak_height = (
            self.upper_arm_height + parameters.arm_reach / math.tan(shielding_angle) + parameters.peak_margin
        )
        self.body_top = self.upper_arm_height + parameters.arm_height
        self.head_bottom = lower_arm_height - 2.0
        # Wide base for the overturning moment of the anchored line, about the height over 7
        self.base_width = max(self.peak_height / 7.0, 2.5)
        self.members = self._members()

    def width(self, z: float) -> float:
        """Width of the body at a height, tapered up to the head."""
        if z >= self.head_bottom:
            return self.parameters.head_width
        return self.base_width + (self.parameters.head_width - self.base_width) * z / self.head_bottom

    def point(self, x: float, y: float, z: float) -> d3d.Point3D:
        """Point of the frame of the tower, in the frame where the tower is placed."""
        return self.frame.local_to_global_coordinates(d3d.Point3D(x, y, z))

    def corners(self, z: float) -> list[d3d.Point3D]:
        half = 0.5 * self.width(z)
        return [self.point(sx * half, sy * half, z) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    @property
    def levels(self) -> list[float]:
        number_panels = max(1, round(self.head_bottom / self.panel_height))
        levels = [index * self.head_bottom / number_panels for index in range(number_panels + 1)]
        levels.extend(
            [
                self.lower_arm_height,
                self.lower_arm_height + self.parameters.arm_height,
                self.upper_arm_height,
                self.body_top,
            ]
        )
        return sorted(set(round(level, 6) for level in levels))

    def arm_tips(self) -> dict[str, tuple[float, float]]:
        """Side (along y of the tower) and height of the crossarm tips: L1 under L2 on the -y side, L3 on +y."""
        return {
            "L1": (-1.0, self.lower_arm_height),
            "L2": (-1.0, self.upper_arm_height),
            "L3": (1.0, self.lower_arm_height),
        }

    def attachments(self) -> dict[str, d3d.Point3D]:
        """Tips of the crossarms where the phases are anchored."""
        return {
            phase: self.point(0.0, side * self.parameters.arm_reach, z) for phase, (side, z) in self.arm_tips().items()
        }

    @property
    def earth_wire_clamp(self) -> d3d.Point3D:
        return self.point(0.0, 0.0, self.peak_height)

    def _members(self) -> list[TowerMember]:
        members = []
        levels = self.levels
        for index, z in enumerate(levels):
            corners = self.corners(z)
            for side in range(4):
                members.append(
                    TowerMember(f"Tower horizontal {index} {side}", corners[side], corners[(side + 1) % 4], 0.03)
                )
            if index == 0:
                continue
            lower_corners = self.corners(levels[index - 1])
            for side in range(4):
                members.append(TowerMember(f"Tower leg {index} {side}", lower_corners[side], corners[side], 0.06))
                next_side = (side + 1) % 4
                members.append(
                    TowerMember(
                        f"Tower diagonal {index} {side} a", lower_corners[side], corners[next_side], self.brace_radius
                    )
                )
                members.append(
                    TowerMember(
                        f"Tower diagonal {index} {side} b", lower_corners[next_side], corners[side], self.brace_radius
                    )
                )
        # Crossarms: pyramids from the corners of a face of the body to the tip
        attachments = self.attachments()
        for phase, (side, tip_height) in self.arm_tips().items():
            tip = attachments[phase]
            for z in (tip_height, tip_height + self.parameters.arm_height):
                half = 0.5 * self.width(z)
                for sx in (-1.0, 1.0):
                    members.append(
                        TowerMember(
                            f"Crossarm {phase} {'upper' if z > tip_height else 'lower'} {'back' if sx < 0 else 'front'}",
                            self.point(sx * half, side * half, z),
                            tip,
                            self.brace_radius,
                        )
                    )
        # Earth wire peak over the body
        for index, corner in enumerate(self.corners(self.body_top)):
            members.append(TowerMember(f"Peak {index}", corner, self.earth_wire_clamp, self.brace_radius))
        return members

    def foundations(self) -> list:
        """Foundation blocks under the legs, in the frame of the tower."""
        half = 0.5 * self.base_width
        return [
            box(
                sx * half - 0.5,
                sx * half + 0.5,
                sy * half - 0.5,
                sy * half + 0.5,
                0.0,
                0.3,
                color=CONCRETE_COLOR,
                name=f"Tower foundation {index}",
            )
            for index, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1)))
        ]

    def to_design3d(self) -> Assembly:
        foundations = self.foundations()
        components = [member.to_design3d() for member in self.members] + foundations
        positions = [d3d.OXYZ] * len(self.members) + [self.frame] * len(foundations)
        return Assembly(components, positions, name="Terminal tower")


class OverheadLineTermination:
    """
    Terminal tower and slack span of the line entering a line bay, designed by iterations on the tower.

    :param requirements: requirements of the line.
    :param bay: line bay where the line is anchored on the gantry.
    :param insulator: insulator of the tension strings.
    :param tower_position: foot of the terminal tower in the frame of the bay, at its real place when the line is
        known. By default, on the axis of the bay, beyond the gantry by the slack span of the requirements.
    :param line_direction: horizontal direction in which the line goes away from the tower, in the frame of the bay.
        By default, along the axis of the bay.
    :param maximum_iterations: maximum number of iterations.
    """

    next_span_length = 60.0

    def __init__(
        self,
        requirements: OverheadLineRequirements,
        bay: LineBay,
        insulator: PostInsulatorDesign,
        tower_position: d3d.Point3D = None,
        line_direction: d3d.Vector3D = None,
        maximum_iterations: int = 30,
    ):
        self.requirements = requirements
        self.bay = bay
        self.insulator = insulator
        gantry = d3d.Point3D(bay.gantry_position, 0.0, 0.0)
        if tower_position is None:
            tower_position = gantry + d3d.Vector3D(requirements.slack_span, 0.0, 0.0)
        self.tower_position = tower_position
        self.line_direction = (d3d.X3D if line_direction is None else line_direction).unit_vector()
        slack_direction = (self.tower_position - gantry).unit_vector()
        self.slack_span_length = (self.tower_position - gantry).norm()
        self.deviation = math.atan2(abs(slack_direction.y), slack_direction.x)
        # The tower faces the bisector of its two spans, its crossarms across it
        bisector = slack_direction + self.line_direction
        bisector = bisector.unit_vector() if bisector.norm() > 1e-6 else slack_direction
        crossarms = d3d.Z3D.cross(bisector)
        self.tower_frame = d3d.Frame3D(self.tower_position, bisector, crossarms, d3d.Z3D)
        # The phases keep their order across the bay: the crossarms of the -y side of the tower take L1 and L2 when
        # they are on the side of L1 in the bay, else L3 and L2
        self.phase_of_tip = (
            {"L1": "L1", "L2": "L2", "L3": "L3"} if crossarms.y >= 0.0 else {"L1": "L3", "L2": "L2", "L3": "L1"}
        )
        self.parameters = TowerParameters.initial(requirements, insulator.height)
        self.iterations = []
        for _ in range(maximum_iterations):
            self._build()
            violations = self.violations()
            actions = self._resolve(violations)
            summary = f"{len(violations)} violated clearances"
            if violations:
                worst = min(violations, key=lambda violation: violation.distance - violation.required)
                summary += f" (worst: {worst}) -> " + ", ".join(actions)
            self.iterations.append(summary)
            if not violations:
                return
        raise ValueError(
            f"Overhead line: no tower found in {maximum_iterations} iterations, the last ones: "
            + "; ".join(self.iterations[-3:])
        )

    # Largest sag of the slack span, as a fraction of its length
    maximum_slack_sag_ratio = 0.03

    @property
    def slack_tension(self) -> float:
        """
        Tension of the slack span: the low tension of the requirements, which spares the gantry, raised for a long
        slack span so that its sag stays under 3 % of its length, w L / (8 x 0.03).
        """
        conductor = self.requirements.conductor
        return max(
            self.requirements.slack_tension,
            conductor.weight_per_length * self.slack_span_length / (8.0 * self.maximum_slack_sag_ratio),
        )

    @property
    def jumper_sag(self) -> float:
        """Sag of the jumpers, which pass under the tips of the crossarms at the clearance N, plus a margin."""
        return self.requirements.insulation_level.phase_to_earth + 0.3

    def _build(self):
        requirements = self.requirements
        conductor = requirements.conductor
        lower_arm_height = requirements.ground_clearance + requirements.span_sag
        self.tower = TerminalTower(self.tower_frame, lower_arm_height, self.parameters, requirements.shielding_angle)
        string_length = self.insulator.height + self.parameters.string_hardware
        conductors, insulators = [], []
        self.string_hardware = []
        self.slack_sags = {}
        for tip_name, tip in self.tower.attachments().items():
            phase = self.phase_of_tip[tip_name]
            gantry_clamp = self.bay.line_clamps[phase]
            # Tension strings on both sides of the tip, towards the gantry and along the line, the jumper passing
            # under the tip
            towards_gantry = d3d.Vector3D(gantry_clamp.x - tip.x, gantry_clamp.y - tip.y, 0.0).unit_vector()
            slack_clamp = tip + towards_gantry * string_length
            line_clamp = tip + self.line_direction * string_length
            for side, direction in (("substation", towards_gantry), ("line", self.line_direction)):
                insulators.append(InsulatorPlacement(f"Tower {side} string {phase}", self.insulator, tip, direction))
                self.string_hardware.append(
                    (
                        f"Tower {side} string hardware {phase}",
                        tip + direction * self.insulator.height,
                        tip + direction * string_length,
                    )
                )
            sag = conductor.sag((slack_clamp - gantry_clamp).norm(), self.slack_tension)
            self.slack_sags[phase] = sag
            conductors.append(
                Conductor(
                    f"Slack span {phase}",
                    phase,
                    sagged_points(gantry_clamp, slack_clamp, sag),
                    conductor.radius,
                    "line",
                )
            )
            conductors.append(
                Conductor(
                    f"Jumper {phase}",
                    phase,
                    self._jumper_points(tip, slack_clamp, line_clamp),
                    conductor.radius,
                    "jumper",
                )
            )
            # First part of the next regular span, along its parabola
            conductors.append(
                Conductor(
                    f"Line {phase}",
                    phase,
                    self._span_points(line_clamp, requirements.span_sag),
                    conductor.radius,
                    "line",
                )
            )
        self.conductors = conductors
        self.insulators = insulators
        # Earth wire, from the peak of the gantry to the peak of the tower, then along the line
        earth_wire = requirements.earth_wire
        gantry_peak = self.bay.earth_wire_clamp
        tower_peak = self.tower.earth_wire_clamp
        self.earth_wire_points = [
            sagged_points(
                gantry_peak,
                tower_peak,
                earth_wire.sag((tower_peak - gantry_peak).norm(), self.slack_tension),
            ),
            self._span_points(tower_peak, 0.8 * requirements.span_sag),
        ]

    def _jumper_points(
        self, tip: d3d.Point3D, start: d3d.Point3D, end: d3d.Point3D, number_segments: int = 8
    ) -> list[d3d.Point3D]:
        """
        Jumper from the string of the slack span to the string of the line, a quadratic curve passing under the tip
        of the crossarm by the jumper sag, and outside it by the same distance: when the line turns at the tower, the
        chord between the strings would pass on the side of the body of the tower.
        """
        outwards = d3d.Vector3D(tip.x - self.tower_position.x, tip.y - self.tower_position.y, 0.0).unit_vector()
        middle = tip + outwards * self.jumper_sag - d3d.Vector3D(0.0, 0.0, self.jumper_sag)
        control = middle * 2.0 - (start + end) * 0.5
        points = []
        for index in range(number_segments + 1):
            t = index / number_segments
            points.append(start * (1.0 - t) ** 2 + control * (2.0 * t * (1.0 - t)) + end * t**2)
        return points

    def _span_points(self, start: d3d.Point3D, sag: float, number_segments: int = 6) -> list[d3d.Point3D]:
        """Points of the beginning of a regular span of the line, on its parabola between towers at the same height."""
        span = self.requirements.span
        points = []
        for index in range(number_segments + 1):
            x = index * self.next_span_length / number_segments
            points.append(
                start + self.line_direction * x - d3d.Vector3D(0.0, 0.0, 4.0 * sag * x / span * (1.0 - x / span))
            )
        return points

    def parts(self) -> list[Capsule]:
        parts = [part for conductor in self.conductors for part in conductor.parts()]
        parts.extend(member.part() for member in self.tower.members)
        earth_wire_radius = self.requirements.earth_wire.radius
        for points in self.earth_wire_points:
            parts.extend(
                Capsule(start, end, earth_wire_radius, EARTH, "Earth wire", "earth wire")
                for start, end in zip(points[:-1], points[1:])
            )
        # The gantry, and the downleads of the bay under the slack span
        parts.extend(part for part in self.bay.parts(is_open=False) if part.kind.startswith("gantry"))
        return parts

    def violations(self):
        level = self.requirements.insulation_level
        return check_clearances(self.parts(), level.phase_to_phase, level.phase_to_earth, level.walkway_height)

    def _resolve(self, violations) -> list[str]:
        """Changes the tower parameters to resolve the violated clearances, each parameter once."""
        changes = {}
        for violation in violations:
            if violation.part2 is None:
                continue
            other_kind = violation.part2.kind
            if other_kind == "tower":
                changes["arm_reach"] = 0.1
                # A longer string moves the jumper away from the crossarm when the line turns at the tower
                if violation.part1.kind == "jumper":
                    changes["string_hardware"] = 0.1
            elif other_kind == "earth wire":
                changes["peak_margin"] = 0.2
            elif violation.part2.is_live:
                changes["level_spacing"] = 0.1
        if any(violation.part2 is None for violation in violations):
            raise ValueError("The slack span is too low over the substation: tension it more")
        if changes:
            self.parameters = replace(
                self.parameters,
                **{name: getattr(self.parameters, name) + increment for name, increment in changes.items()},
            )
        return [f"{name} +{increment * 1e3:.0f} mm" for name, increment in changes.items()]

    def constraints(self) -> list[Constraint]:
        requirements = self.requirements
        tower = self.tower
        attachments = tower.attachments()
        distances = [
            (attachments[phase1] - attachments[phase2]).norm()
            for index, phase1 in enumerate(PHASE_ORDER)
            for phase2 in PHASE_ORDER[index + 1 :]
        ]
        lowest_phase = min(
            point.z for conductor in self.conductors if conductor.name.startswith("Line") for point in conductor.points
        )
        return [
            Constraint("Phase spacing on the tower (EN 50341-1)", min(distances), minimum=requirements.phase_spacing),
            Constraint(
                "Regular span lowest point over the ground",
                tower.lower_arm_height - requirements.span_sag,
                minimum=requirements.ground_clearance,
            ),
            Constraint(
                "Shielding angle of the earth wire",
                math.atan2(self.parameters.arm_reach, tower.peak_height - tower.upper_arm_height),
                maximum=requirements.shielding_angle,
                unit="deg",
                scale=180.0 / math.pi,
                decimals=1,
            ),
            Constraint(
                "Slack span lowest point over the ground",
                min(
                    point.z
                    for conductor in self.conductors
                    if conductor.name.startswith("Slack")
                    for point in conductor.points
                ),
                minimum=requirements.insulation_level.walkway_height,
            ),
            Constraint(
                "Next span lowest modelled point over the ground", lowest_phase, minimum=requirements.ground_clearance
            ),
            Constraint(
                "Slack span deviation from the axis of the bay",
                self.deviation,
                maximum=requirements.maximum_deviation,
                unit="deg",
                scale=180.0 / math.pi,
                decimals=1,
            ),
        ]

    def report(self) -> list[str]:
        requirements = self.requirements
        tower = self.tower
        return [
            *(f"iteration {index + 1}: {line}" for index, line in enumerate(self.iterations)),
            f"regular spans of {requirements.span:.0f} m: sag {requirements.span_sag:.2f} m at "
            f"{requirements.hot_tension / 1e3:.1f} kN ({requirements.conductor.name}), phase spacing D >= "
            f"{requirements.phase_spacing:.2f} m",
            f"terminal tower {tower.peak_height:.1f} m high, base {tower.base_width:.2f} m, crossarms at "
            f"{tower.lower_arm_height:.2f} and {tower.upper_arm_height:.2f} m reaching {self.parameters.arm_reach:.2f} m",
            f"slack span of {self.slack_span_length:.0f} m to the gantry, {math.degrees(self.deviation):.0f} deg from "
            f"the axis of the bay: sag up to "
            f"{max(self.slack_sags.values()):.2f} m at {self.slack_tension / 1e3:.1f} kN",
        ]

    def to_design3d(self, detailed: bool = True) -> Assembly:
        components = [self.tower.to_design3d()]
        components.extend(conductor.to_design3d() for conductor in self.conductors)
        components.extend(insulator.to_design3d(detailed) for insulator in self.insulators)
        components.extend(
            bar(start, end, 0.02, color=GALVANIZED_STEEL_COLOR, name=name) for name, start, end in self.string_hardware
        )
        components.extend(
            Conductor(
                f"Earth wire {index + 1}", EARTH, points, self.requirements.earth_wire.radius, "earth wire"
            ).to_design3d()
            for index, points in enumerate(self.earth_wire_points)
        )
        return Assembly(components, [d3d.OXYZ] * len(components), name="Overhead line")
