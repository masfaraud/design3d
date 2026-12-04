"""
Staircase of a double-deck trailer, at its door end: the steps of the doors, and an L-shaped staircase from the door
threshold up to the platform of the gangway, housed in the rise of the body over the bogie.

The design goes in four steps:

1. The steps of the doors: from the door threshold, a landing against the side wall over the sole bar, then steps of
   equal rises down to the vestibule floor, towards the axis of the body.
2. The steps of the flight, from the threshold landing to the platform of the gangway, lowered under the upper floor:
   the number of risers comes from the height to climb and the maximum rise, the going from the Blondel rule (2
   risers + 1 going close to the length of a pace).
3. The L-shaped staircase, on the steps: on the side of the staircase, the threshold landing is extended towards the
   end of the car as the first step of the staircase, the lower steps of the door along it to reach the flight. The
   passenger climbs the door steps towards the side wall, turns on the landing and climbs the flight along the side
   wall, over the swan neck of the end underframe, and its last steps, winders, turn towards the axis of the body,
   onto the platform of the gangway next to the end wall, as in the TGV Duplex: there is no landing at the top. The
   turn moves away from the end wall only when the flight would come too close to the swan neck. Two stringers carry
   the straight treads, standing on the landing, on a post on the end underframe and on the winders.
4. The information for the upper floor: the stairwell, the opening the floor must leave over the flight for the
   headroom, and the casing over the landing, whose bottom keeps the headroom over the landing. Through the
   stairwell, the headroom is kept under the roof, lower against the side walls where its sides slope. The steps of
   the doors too high for the headroom under the upper floor stand under the casings, beyond the nosing of the
   lowest of them by a head margin: the casing over the landing widens towards the axis as far as the passage of the
   upper floor beside it allows, then the steps of the door start earlier, towards the side wall.

The staircase also checks that the flight leaves the doors free: when it does not, the architecture moves the doors
towards the middle of the car.

The module also designs the service staircase of the power cars, for the crew: from the gangway to the end trailer,
at the level of its upper floor, down to the central corridor of the machine room, lower.

Local frame: the door end of the trailer is at the front, X from the pivot of the door end towards the middle of the
car, Y to the left, Z from the rails. For a door at the rear, the staircase is placed with a half turn.
"""

import math
from dataclasses import dataclass

import design3d as d3d

from .architecture import DesignIssue, DetailLevel, SystemAllocation, SystemDesign
from .base import Box, SubAssembly, Tube
from .carbody import GLASS, GLASS_ALPHA, FloorPlate, SideViewPlate, polygon, polygon_area

STEEL = (0.5, 0.5, 0.52)
TREAD = (0.32, 0.33, 0.36)
PARTITION = (0.8, 0.8, 0.78)


@dataclass
class StairParameters:
    """
    Rules and sections of the staircase.

    :param pace: target of the Blondel rule, 2 risers + 1 going.
    :param headroom: vertical clearance kept above the nosing of each step.
    """

    max_rise: float = 0.18
    min_going: float = 0.25
    pace: float = 0.63
    pace_tolerance: float = 0.02
    width: float = 0.8
    tread_thickness: float = 0.04
    riser_thickness: float = 0.015
    stringer_depth: float = 0.22
    stringer_thickness: float = 0.03
    headroom: float = 1.9
    # Clearance kept between the stringers and the end underframe
    underframe_clearance: float = 0.03
    # Distance of the walking line from the inner edge of the winders, where their going is measured
    walking_line: float = 0.4
    # Shortest space between the end wall and the quarter turn usable as a landing: a shorter one is taken by the
    # winders, which go on up to the end wall
    min_turn_landing: float = 0.4
    # Length of the threshold landing kept between the foot of the flight and the door opening
    foot_clearance: float = 0.1
    # Tolerance on the position of the doors asked by the staircase
    door_tolerance: float = 0.01
    # Going of the steps of the doors, deeper than on the flight for the luggage
    entrance_going: float = 0.3
    # Steps of the doors wider than the door openings on both sides
    entrance_margin: float = 0.05
    # Width of the vestibule left between the steps of the two doors, and of the upper floor between the casings
    min_vestibule_passage: float = 0.8
    min_upper_passage: float = 0.8
    # Headroom over the steps of the doors, as in the vestibule: the steps too high for it under the upper floor stand
    # under a casing, whose edge is beyond the nosing of the lowest of them by the head margin, the head of a
    # passenger stepping down being ahead of the feet
    door_headroom: float = 1.8
    head_margin: float = 0.1
    # Guard rail around the stairwell on the upper floor, glazed between its posts
    guard_height: float = 1.0
    guard_post_spacing: float = 1.0
    # Partition closing the inner side of the flight and the space under it from the vestibule
    partition_thickness: float = 0.03
    # Service staircase of the power cars: width of its flight, length of its landing behind the rear wall, and
    # thickness of the plate of the landing
    service_width: float = 0.7
    service_landing_length: float = 0.8
    service_landing_thickness: float = 0.06


@dataclass
class StairLayout:
    """
    Space given by the architecture to the staircase, in the local frame of the door end.

    :param upper_floor_bottom: height of the bottom of the structure of the upper floor, where the partition along
        the flight ends.
    :param platform_floor: height of the platform of the gangway at the end wall, where the flight arrives: lowered
        under the upper floor, a ramp or steps in the central corridor going on up to it.
    :param platform_end: X up to which the floor beside the inner edge of the flight is at the platform level.
    :param end_wall: X of the inner face of the end wall, where the quarter turn at the top of the flight ends.
    :param underframe_top: (x, z) points of the top of the end underframe, from the end wall to the vestibule: the
        flat part over the bogie, then the swan neck going down.
    :param side_half_width: distance from the axis of the body to the inner face of the side walls.
    :param bench_inner_y: distance from the axis to the inner edge of the sole bars, where the vestibule floor ends.
    :param door_head_depth: depth from the side walls of the casings over the door heads, on the upper floor.
    :param casing_wall: thickness of the walls of the casings, inside their outline.
    :param roof_inner: (y, z) points of the inner face of the roof, from the axis of the body to its side.
    :param side: side wall the staircase is against, 1 on the left-hand side, -1 on the right-hand side.
    """

    vestibule_floor: float
    upper_floor: float
    upper_floor_underside: float
    upper_floor_bottom: float
    platform_floor: float
    platform_end: float
    end_wall: float
    vestibule_end: float
    underframe_top: list[tuple[float, float]]
    door_threshold: float
    door_range: tuple[float, float]
    side_half_width: float
    bench_inner_y: float
    door_head_depth: float
    casing_wall: float
    roof_inner: list[tuple[float, float]]
    side: int = 1


def interpolate_line(points: list[tuple[float, float]], x: float) -> float:
    """Height of a polyline given by (x, z) points at a position: no obstacle beyond its ends."""
    points = sorted(points)
    for (x1, z1), (x2, z2) in zip(points, points[1:]):
        if x1 <= x <= x2:
            return z1 + (z2 - z1) * (x - x1) / (x2 - x1)
    return -math.inf


def side_box(x1, x2, side, y1, y2, z1, z2, color, name):
    """Box drawn with distances to the axis of the body, placed on a side (1 on the left-hand side)."""
    return (
        Box((x1, min(side * y1, side * y2), z1), (x2, max(side * y1, side * y2), z2), color=color, name=name),
        d3d.OXYZ,
    )


class Staircase(SystemDesign, SubAssembly):
    """Steps of the doors, and L-shaped staircase from the door threshold up to the upper floor along a side wall."""

    system_name = "Staircase"

    def __init__(
        self,
        parameters: StairParameters,
        layout: StairLayout,
        allocation: SystemAllocation,
        level: DetailLevel,
        name: str = "Staircase",
    ):
        SubAssembly.__init__(self, name)
        SystemDesign.__init__(self, allocation, level)
        self.parameters = parameters
        self.layout = layout

    # 1. Steps of the doors

    @property
    def entrance_height(self) -> float:
        return self.layout.door_threshold - self.layout.vestibule_floor

    @property
    def entrance_risers(self) -> int:
        """Risers from the door threshold down to the vestibule floor, all of the same height."""
        return max(1, math.ceil(self.entrance_height / self.parameters.max_rise - 1e-9))

    @property
    def entrance_rise(self) -> float:
        return self.entrance_height / self.entrance_risers

    @property
    def entrance_range(self) -> tuple[float, float]:
        """X range of the steps of the doors."""
        door_start, door_end = self.layout.door_range
        margin = self.parameters.entrance_margin
        return door_start - margin, door_end + margin

    @property
    def covered_steps(self) -> int:
        """
        Number of levels of the steps of the doors, from the threshold landing down, too high for the headroom under
        the upper floor: they stand under the casings of the upper floor.
        """
        layout = self.layout
        levels = [layout.door_threshold - i * self.entrance_rise for i in range(self.entrance_risers)]
        return sum(level + self.parameters.door_headroom > layout.upper_floor_underside + 1e-9 for level in levels)

    @property
    def landing_cover_edge(self) -> float:
        """
        Distance to the axis of the inner edge of the casing over the threshold landing, on the side of the staircase:
        beyond the edge of the flight, towards the axis, to cover the steps of the door, as far as the passage left on
        the upper floor beside it allows.
        """
        parameters = self.parameters
        layout = self.layout
        inner = self.band_edges[0]
        if not self.covered_steps:
            return inner
        needed = inner - (self.covered_steps - 1) * parameters.entrance_going - parameters.head_margin
        allowed = parameters.min_upper_passage - (layout.side_half_width - layout.door_head_depth)
        return min(inner, max(needed, allowed))

    def landing_edge(self, stair_side: bool) -> float:
        """
        Distance to the axis of the edge of the threshold landing in front of a door: over the sole bar, or on the side
        of the staircase at the edge of the flight, the steps starting earlier when the casing over the landing cannot
        cover them.
        """
        if not stair_side:
            return self.layout.bench_inner_y
        inner = self.band_edges[0]
        if not self.covered_steps:
            return inner
        covered = self.landing_cover_edge + self.layout.casing_wall + self.parameters.head_margin
        return max(inner, covered + (self.covered_steps - 1) * self.parameters.entrance_going)

    def head_margin(self, stair_side: bool) -> float:
        """
        Horizontal clearance, beyond the head margin, from the nosing of the lowest step of a door too high for the
        headroom under the upper floor, to the wall of the casing over it.
        """
        layout = self.layout
        if not self.covered_steps:
            return math.inf
        nosing = self.landing_edge(stair_side) - (self.covered_steps - 1) * self.parameters.entrance_going
        cover = self.landing_cover_edge if stair_side else layout.side_half_width - layout.door_head_depth
        return nosing - cover - layout.casing_wall - self.parameters.head_margin

    def lowest_step_edge(self, stair_side: bool) -> float:
        """Distance to the axis of the edge of the lowest step of a door, towards the vestibule."""
        return self.landing_edge(stair_side) - (self.entrance_risers - 1) * self.parameters.entrance_going

    @property
    def vestibule_passage(self) -> float:
        """Width of the vestibule floor left between the steps of the two doors."""
        return self.lowest_step_edge(True) + self.lowest_step_edge(False)

    # 2. Steps of the flight, from the threshold landing

    @property
    def height(self) -> float:
        """Height climbed by the flight, from the door threshold to the platform of the gangway."""
        return self.layout.platform_floor - self.layout.door_threshold

    @property
    def number_risers(self) -> int:
        return math.ceil(self.height / self.parameters.max_rise - 1e-9)

    @property
    def rise(self) -> float:
        return self.height / self.number_risers

    @property
    def going(self) -> float:
        return max(self.parameters.min_going, self.parameters.pace - 2 * self.rise)

    def nosing(self, i: int) -> float:
        """Height of the i-th tread of the flight, the threshold landing being the 0-th."""
        return self.layout.door_threshold + i * self.rise

    # 3. L-shaped staircase, ending with a quarter turn

    @property
    def number_winders(self) -> int:
        """
        Number of winders of the quarter turn at the top of the flight: their going on the walking line, a quarter
        of a circle around the inner corner of the turn, is at least the going of the flight.
        """
        arc = 0.5 * math.pi * self.parameters.walking_line
        return max(1, min(self.number_risers - 1, math.floor(arc / self.going + 1e-9)))

    @property
    def turn_offset(self) -> float:
        """
        Distance of the quarter turn from the end wall: none, unless the straight part of the flight would come too
        close to the swan neck of the end underframe, then as little as needed, to the next centimetre. The platform
        of the gangway goes on between the end wall and the turn.
        """
        start = self.layout.end_wall + self.parameters.width
        if self.clearance_at(start) >= 0:
            return 0.0
        low, high = 0.0, 3.0
        for _ in range(40):
            middle = 0.5 * (low + high)
            low, high = (low, middle) if self.clearance_at(start + middle) >= 0 else (middle, high)
        return math.ceil(high / 0.01 - 1e-9) * 0.01

    @property
    def top_end(self) -> float:
        """
        X of the entry of the quarter turn at the top of the flight: a square of the width of the flight next to the
        end wall, where the winders turn towards the axis of the body, up to the platform of the gangway.
        """
        return self.layout.end_wall + self.turn_offset + self.parameters.width

    @property
    def turn_depth(self) -> float:
        """
        Length along X of the quarter turn: the width of the flight, or up to the end wall when the space left between
        the end wall and the turn is too short to be used as a landing.
        """
        width = self.parameters.width
        if self.turn_offset < self.parameters.min_turn_landing:
            return width + self.turn_offset
        return width

    @property
    def straight_treads(self) -> int:
        """Number of treads of the straight part of the flight, before the winders."""
        return self.number_risers - 1 - self.number_winders

    @property
    def foot_x(self) -> float:
        """X of the first riser of the flight, on the threshold landing: the straight treads lead to the turn."""
        return self.top_end + self.straight_treads * self.going

    def clearance_at(self, top_end: float) -> float:
        """
        Smallest clearance between the stringers of the straight part of the flight and the top of the end underframe,
        beyond the required one, the turn starting at a position.
        """
        foot = top_end + self.straight_treads * self.going
        samples = [top_end + (foot - top_end) * i / 40 for i in range(41)]
        clearances = [self.flight_bottom(x, foot) - interpolate_line(self.layout.underframe_top, x) for x in samples]
        return min(clearances) - self.parameters.underframe_clearance

    def winder_outlines(self) -> list[list[tuple[float, float]]]:
        """
        Outlines in top view of the winders, counterclockwise, from the first one: sectors of the turn around its inner
        corner, at the entry of the turn and the edge of the flight, from the side of the flight to the side of the
        exit towards the axis, of equal angles (equal goings on the walking line).
        """
        layout = self.layout
        width, depth = self.parameters.width, self.turn_depth
        inner = self.band_edges[0]
        corner_x = self.top_end

        def point(u, v):
            return corner_x - u, layout.side * (inner + v)

        def ray(angle):
            # From the inner corner, angle 0 along the entry of the turn, 90 degrees along its exit, up to the outer
            # edges of the turn
            u, v = math.sin(angle), math.cos(angle)
            scale = min(depth / u if u > 1e-12 else math.inf, width / v if v > 1e-12 else math.inf)
            return u * scale, v * scale

        outer_corner = math.atan2(depth, width)
        outlines = []
        number = self.number_winders
        for k in range(number):
            angle1, angle2 = 0.5 * math.pi * k / number, 0.5 * math.pi * (k + 1) / number
            points = [(0.0, 0.0), ray(angle1)]
            if angle1 < outer_corner < angle2:
                points.append((depth, width))
            points.append(ray(angle2))
            outline = [point(u, v) for u, v in points]
            outlines.append(outline if polygon_area(outline) > 0 else outline[::-1])
        return outlines

    def exit_strip(self) -> tuple[float, float, float]:
        """(x1, x2, distance to the axis) of the exit of the quarter turn towards the axis, onto the platform."""
        return self.top_end - self.turn_depth, self.top_end, self.band_edges[0]

    @property
    def door_start(self) -> float:
        """
        Position of the door opening asked by the staircase: the doors are as close to the end of the car as the
        flight allows, just beyond its foot on the threshold landing.
        """
        parameters = self.parameters
        return self.foot_x + parameters.foot_clearance + parameters.entrance_margin

    def roof_height(self, y: float) -> float:
        """Height of the inner face of the roof at a lateral position in the car."""
        points = sorted(self.layout.roof_inner)
        y = abs(y)
        for (y1, z1), (y2, z2) in zip(points, points[1:]):
            if y1 <= y <= y2:
                return z1 + (z2 - z1) * (y - y1) / (y2 - y1)
        return points[0][1] if y < points[0][0] else points[-1][1]

    @property
    def wall_gap(self) -> float:
        """
        Gap left between the flight and the side wall: the flight goes against the wall, unless the sloping side of
        the roof leaves too little headroom over its highest tread, then it moves towards the axis of the body as
        little as needed (the walking line is the middle of the flight).
        """
        half_width = 0.5 * self.parameters.width
        needed = self.nosing(self.number_risers - 1) + self.parameters.headroom
        outer = self.layout.side_half_width
        if self.roof_height(outer - half_width) >= needed:
            return 0.0
        low, high = 0.0, outer - half_width
        if self.roof_height(low) < needed:
            return high
        for _ in range(50):
            middle = 0.5 * (low + high)
            low, high = (middle, high) if self.roof_height(middle) >= needed else (low, middle)
        return outer - half_width - low

    @property
    def band_edges(self) -> tuple[float, float]:
        """Distances to the axis of the inner and outer edges of the flight."""
        outer = self.layout.side_half_width - self.wall_gap
        return outer - self.parameters.width, outer

    @property
    def band(self) -> tuple[float, float]:
        """Lateral range of the flight in the car."""
        side = self.layout.side
        inner, outer = self.band_edges
        return min(side * inner, side * outer), max(side * inner, side * outer)

    def flight_bottom(self, x: float, foot: float = None) -> float:
        """Height of the bottom edge of the stringers at a position: the line of the nosings, lowered."""
        foot = self.foot_x if foot is None else foot
        return self.nosing(1) + (foot - x) * self.rise / self.going - self.parameters.stringer_depth

    def flight_clearance(self) -> float:
        """Smallest clearance between the stringers and the top of the end underframe."""
        return self.clearance_at(self.top_end)

    def roof_headroom(self) -> float:
        """Headroom under the roof above the highest tread, along the walking line, beyond the one required."""
        walking_line = 0.5 * sum(self.band_edges)
        return self.roof_height(walking_line) - self.nosing(self.number_risers - 1) - self.parameters.headroom

    # 4. Information for the upper floor

    def stairwell(self) -> list[tuple[float, float]]:
        """
        Opening the upper floor must leave over the flight, in top view, from the side wall: over the quarter turn,
        then to the first tread whose nosing is closer to the underside of the floor than the headroom.
        """
        layout = self.layout
        end = self.top_end
        for i in range(1, self.number_risers):
            if self.nosing(i) + self.parameters.headroom > layout.upper_floor_underside:
                end = self.foot_x - (i - 1) * self.going
                break
        side, inner, wall = layout.side, self.band_edges[0], layout.side_half_width
        start = self.top_end - self.turn_depth
        return [(start, side * inner), (end, side * inner), (end, side * wall), (start, side * wall)]

    @property
    def landing_casing_start(self) -> float:
        """
        X where the casing over the threshold landing starts over the width of the flight: beyond the foot of the
        flight by a going, where the line of the nosings going down onto the landing, raised by the headroom, meets
        the bottom of the casing, and by the head margin, the head of a passenger going down being ahead of the feet.
        In front of it, the stairwell goes on up to the roof.
        """
        start = self.foot_x + self.going + self.parameters.head_margin
        return math.ceil(start / 0.01 - 1e-9) * 0.01

    def landing_casing(self) -> tuple[list[tuple[float, float]], float, float]:
        """
        Outline in top view of the casing the upper floor must have over the threshold landing, from the side wall,
        the lowest height of its bottom, for the headroom over the landing, and the X where it starts over the width
        of the flight.
        """
        layout = self.layout
        side, inner, wall = layout.side, self.landing_cover_edge, layout.side_half_width
        x1, x2 = self.foot_x, self.entrance_range[1]
        outline = [(x1, side * inner), (x2, side * inner), (x2, side * wall), (x1, side * wall)]
        return outline, layout.door_threshold + self.parameters.headroom, self.landing_casing_start

    @property
    def upper_passage(self) -> float:
        """Width of the upper floor left between the casing over the landing and the casing over the other door."""
        layout = self.layout
        return self.landing_cover_edge + layout.side_half_width - layout.door_head_depth

    # Checks

    def occupied_bounds(self):
        layout = self.layout
        side = layout.side
        y1, y2 = side * self.lowest_step_edge(True), side * layout.side_half_width
        return (
            (layout.end_wall, min(y1, y2), layout.vestibule_floor),
            (max(self.entrance_range[1], layout.vestibule_end), max(y1, y2), layout.upper_floor),
        )

    def mass(self) -> float:
        return 0.0

    def design_issues(self):
        parameters = self.parameters
        layout = self.layout
        issues = []
        if self.going < parameters.min_going - 1e-9:
            issues.append(DesignIssue(self.system_name, "steps", "going", parameters.min_going, self.going))
        pace = 2 * self.rise + self.going
        if abs(pace - parameters.pace) > parameters.pace_tolerance + 1e-9:
            issues.append(DesignIssue(self.system_name, "steps", "Blondel pace", parameters.pace, pace))
        clearance = self.flight_clearance()
        if clearance < 0:
            issues.append(DesignIssue(self.system_name, "end underframe", "clearance of the flight", 0.0, clearance))
        headroom = self.roof_headroom()
        if headroom < -1e-6:
            issues.append(DesignIssue(self.system_name, "roof", "headroom", 0.0, headroom))
        # The staircase sets the position of the doors: beyond the foot of the flight, as close to it as possible
        door_start = layout.door_range[0]
        if not -1e-6 <= door_start - self.door_start <= parameters.door_tolerance:
            issues.append(DesignIssue(self.system_name, "Door opening", "door start", self.door_start, door_start))
        if self.entrance_range[1] > layout.vestibule_end:
            issues.append(
                DesignIssue(
                    self.system_name, "vestibule", "steps of the doors", self.entrance_range[1], layout.vestibule_end
                )
            )
        if self.vestibule_passage < parameters.min_vestibule_passage:
            issues.append(
                DesignIssue(
                    self.system_name, "vestibule", "passage", parameters.min_vestibule_passage, self.vestibule_passage
                )
            )
        for stair_side, element in ((True, "landing casing"), (False, "door head casing")):
            margin = self.head_margin(stair_side)
            if margin < -1e-9:
                issues.append(DesignIssue(self.system_name, element, "head margin over the door steps", 0.0, margin))
        guard_top = layout.upper_floor + parameters.guard_height
        roof = self.roof_height(layout.side_half_width)
        if roof < guard_top:
            issues.append(DesignIssue(self.system_name, "guard rail", "height under the roof", guard_top, roof))
        if self.upper_passage < parameters.min_upper_passage - 1e-9:
            issues.append(
                DesignIssue(
                    self.system_name, "upper floor", "passage", parameters.min_upper_passage, self.upper_passage
                )
            )
        return issues

    def report(self) -> list[str]:
        side = "left" if self.layout.side > 0 else "right"
        landing_length = self.entrance_range[1] - self.foot_x
        return [
            f"Steps of the doors: landing at the threshold, {self.entrance_risers} risers of"
            f" {self.entrance_rise * 1000:.0f} mm, going {self.parameters.entrance_going * 1000:.0f} mm, vestibule"
            f" {self.vestibule_passage * 1000:.0f} mm wide between them",
            f"L-shaped staircase: the steps of the {side}-hand door, the threshold landing extended over"
            f" {landing_length * 1000:.0f} mm, then a flight of {self.number_risers} risers, the last"
            f" {self.number_winders} treads winders turning towards the platform of the gangway, risers of"
            f" {self.rise * 1000:.0f} mm, going {self.going * 1000:.0f} mm, Blondel"
            f" {(2 * self.rise + self.going) * 1000:.0f} mm, {self.wall_gap * 1000:.0f} mm from the side wall for the"
            " headroom under the sloping roof",
            f"Clearance to the end underframe {self.flight_clearance() * 1000:.0f} mm, headroom under the roof beyond"
            f" the {self.parameters.headroom * 1000:.0f} mm required: {round(self.roof_headroom() * 1000)} mm",
            f"Quarter turn {self.turn_depth * 1000:.0f} mm long, landing of"
            f" {round((self.top_end - self.turn_depth - self.layout.end_wall) * 1000)} mm between it and the end wall,"
            f" foot of the flight at {self.foot_x * 1000:.0f} mm, doors from {self.layout.door_range[0] * 1000:.0f} mm",
            f"Upper floor: stairwell {[(round(x, 3), round(y, 3)) for x, y in self.stairwell()]}, casing over the"
            f" landing from {self.landing_casing()[1] * 1000:.0f} mm high, its edge"
            f" {self.landing_cover_edge * 1000:.0f} mm from the axis, passage of {self.upper_passage * 1000:.0f} mm"
            " beside it",
            f"Guard rail of {self.parameters.guard_height * 1000:.0f} mm along the stairwell, partition along the"
            f" flight from the turn to the threshold landing, up to the upper floor, casing over the landing from"
            f" {self.landing_casing_start * 1000:.0f} mm over the flight, closed by partitions up to the roof",
            f"Door steps under the casings: {self.covered_steps} levels, head margin beyond the"
            f" {self.parameters.head_margin * 1000:.0f} mm required: {round(self.head_margin(True) * 1000)} mm on the"
            f" side of the staircase, {round(self.head_margin(False) * 1000)} mm on the other side",
        ]

    # Geometry

    def door_steps(self, stair_side: bool) -> list:
        """
        Steps of a door: a landing at the threshold level against the side wall, over the sole bar, then the steps
        down to the vestibule floor towards the axis of the body, with cheeks at both ends over the floor, the landing
        resting on the sole bar beyond. On the side of the staircase, they are extended up to the foot of the flight, where the landing
        keeps the width of the flight, the steps in front of it cut by its edge.
        """
        parameters = self.parameters
        layout = self.layout
        side = layout.side if stair_side else -layout.side
        x1, x2 = self.entrance_range
        floor, threshold = layout.vestibule_floor, layout.door_threshold
        wall, edge = layout.side_half_width, self.landing_edge(stair_side)
        rise, going = self.entrance_rise, parameters.entrance_going
        thickness, riser = parameters.tread_thickness, parameters.riser_thickness
        # Zones along X: (start, end, edge of the threshold landing)
        zones = [(x1, x2, edge)]
        if stair_side and x1 - self.foot_x > 1e-9:
            zones.insert(0, (self.foot_x, x1, min(edge, self.band_edges[0])))
        steps = []
        for start, end, landing_edge in zones:
            # Levels of the zone, from the threshold landing down: (inner y, outer y, top)
            levels = [(landing_edge, wall, threshold)]
            for i in range(1, self.entrance_risers):
                upper = edge - (i - 1) * going
                levels.append((upper - going, min(upper, landing_edge), threshold - i * rise))
            levels = [level for level in levels if level[1] - level[0] > 1e-9]
            for (inner, outer, top), below in zip(levels, levels[1:] + [None]):
                name = "Threshold landing" if top == threshold else "Door step"
                steps.append(side_box(start, end, side, inner, outer, top - thickness, top, TREAD, name))
                bottom = below[2] if below else floor
                steps.append(
                    side_box(start, end, side, inner - riser, inner, bottom, top - thickness, STEEL, "Door riser")
                )
            # Cheeks at the ends of the steps, drawn as one block under the landing and under each step, over the floor
            # only: beyond the inner edge of the sole bar, the landing rests on the sole bar
            cheeks = []
            if start == zones[0][0]:
                cheeks.append((start - riser, start))
            if end == zones[-1][1]:
                cheeks.append((end, end + riser))
            for x_a, x_b in cheeks:
                for inner, outer, top in levels:
                    outer = min(outer, layout.bench_inner_y)
                    if outer - inner > 1e-9:
                        steps.append(
                            side_box(x_a, x_b, side, inner, outer, floor, top - thickness, STEEL, "Door step cheek")
                        )
            # Where the landing is wider in front of the flight, a block under its part beyond the steps of the door
            if end != zones[-1][1] and edge - landing_edge > 1e-9:
                steps.append(
                    side_box(
                        end - riser,
                        end,
                        side,
                        landing_edge,
                        edge,
                        floor,
                        threshold - thickness,
                        STEEL,
                        "Door step cheek",
                    )
                )
        return steps

    def guard_rail(self) -> list:
        """
        Guard rail along the inner edge of the stairwell on the upper floor, from the top of the flight to its foot, at
        the platform level then at the upper floor level. Posts and a handrail, glazed between them. Beyond the foot of
        the flight, partitions up to the roof on the casing over the landing close the stairwell (see the carbody).
        """
        parameters = self.parameters
        layout = self.layout
        side, inner = layout.side, self.band_edges[0]
        start, end = self.top_end, self.foot_x
        post, rail = 0.04, 0.05
        split = min(max(layout.platform_end, start), end)
        parts = []
        for x1, x2, floor in ((start, split, layout.platform_floor), (split, end, layout.upper_floor)):
            if x2 - x1 < post:
                continue
            top = floor + parameters.guard_height
            parts.append(side_box(x1, x2, side, inner - post, inner, top - rail, top, STEEL, "Guard rail handrail"))
            parts.append(
                side_box(
                    x1, x2, side, inner - 0.025, inner - 0.015, floor + 0.1, top - rail, GLASS, "Guard rail glazing"
                )
            )
            number = max(1, math.ceil((x2 - x1) / parameters.guard_post_spacing - 1e-9))
            for i in range(number + 1):
                x = x1 + (x2 - x1 - post) * i / number
                parts.append(
                    side_box(x, x + post, side, inner - post, inner, floor, top - rail, STEEL, "Guard rail post")
                )
        for part, _ in parts:
            if part.color == GLASS:
                part.alpha = GLASS_ALPHA
        return parts

    def partition(self) -> list:
        """
        Partition along the inner side of the flight, beside its stringer, from the threshold landing to the quarter
        turn: it closes the staircase and the space under it from the vestibule, from the vestibule floor or the end
        underframe up to the structure of the upper floor, or of the platform of the gangway.
        """
        parameters = self.parameters
        layout = self.layout
        start, end = self.top_end, self.foot_x
        floor = layout.vestibule_floor
        bottom = [(x, max(z, floor)) for x, z in sorted(layout.underframe_top) if start <= x <= end]
        if not bottom or bottom[0][0] > start:
            bottom.insert(0, (start, max(interpolate_line(layout.underframe_top, start), floor)))
        if bottom[-1][0] < end:
            if bottom[-1][1] > floor:
                bottom.append((bottom[-1][0], floor))
            bottom.append((end, floor))
        top = layout.upper_floor_bottom
        lowered = top - (layout.upper_floor - layout.platform_floor)
        if lowered < top - 1e-6 and start < layout.platform_end < end:
            outline = [(start, lowered), (layout.platform_end, lowered), (layout.platform_end, top), (end, top)]
        else:
            level = lowered if layout.platform_end >= end else top
            outline = [(start, level), (end, level)]
        outline += bottom[::-1]
        plate = SideViewPlate(
            polygon(outline), [], parameters.partition_thickness, color=PARTITION, name="Stair partition"
        )
        y = self.band_edges[0] - parameters.stringer_thickness - 0.5 * parameters.partition_thickness
        return [(plate, d3d.Frame3D(d3d.Point3D(0, layout.side * y, 0), d3d.X3D, d3d.Y3D, d3d.Z3D))]

    def partition_face(self) -> float:
        """Distance to the axis of the face of the partition along the flight, on the side of the vestibule."""
        parameters = self.parameters
        return self.band_edges[0] - parameters.stringer_thickness - parameters.partition_thickness

    def children(self):
        parameters = self.parameters
        layout = self.layout
        if self.level == DetailLevel.FUNCTIONAL:
            minimum, maximum = self.occupied_bounds()
            return [(Box(minimum, maximum, color=TREAD, alpha=0.5, name="Staircase volume"), d3d.OXYZ)]
        # Steps of the doors, the one on the side of the staircase extended up to the flight
        children = self.door_steps(True) + self.door_steps(False)
        # Flight, from the threshold landing towards the end of the car: treads and risers
        y1, y2 = self.band
        rise, going = self.rise, self.going
        foot, top_end = self.foot_x, self.top_end
        thickness, riser = parameters.tread_thickness, parameters.riser_thickness
        for i in range(1, self.straight_treads + 1):
            x_front = foot - (i - 1) * going
            top = self.nosing(i)
            children.append(
                (
                    Box((x_front - going - 0.02, y1, top - thickness), (x_front, y2, top), color=TREAD, name="Tread"),
                    d3d.OXYZ,
                )
            )
            children.append(
                (
                    Box((x_front - riser, y1, top - rise), (x_front, y2, top - thickness), color=STEEL, name="Riser"),
                    d3d.OXYZ,
                )
            )
        # Winders of the quarter turn, drawn as blocks standing on the end underframe, and the last riser up to the
        # platform of the gangway, at the exit of the turn
        flat_top = max(z for _, z in layout.underframe_top)
        for k, outline in enumerate(self.winder_outlines()):
            top = self.nosing(self.straight_treads + 1 + k)
            winder = FloorPlate(outline, top, top - flat_top, name="Winder")
            winder.color = TREAD
            children.append((winder, d3d.OXYZ))
        x1, x2, inner = self.exit_strip()
        children.append(
            side_box(
                x1,
                x2,
                layout.side,
                inner - riser,
                inner,
                self.nosing(self.number_risers - 1),
                layout.platform_floor - thickness,
                STEEL,
                "Riser",
            )
        )
        # Stringers on both sides of the straight part of the flight, from the threshold landing to the turn
        slope = rise / going
        base = layout.door_threshold - thickness
        bottom_foot = self.flight_bottom(foot)
        stringer = SideViewPlate(
            polygon(
                [
                    (foot - (base - bottom_foot) / slope if bottom_foot < base else foot, base),
                    (foot, base),
                    (foot, self.nosing(1) + 0.05),
                    (top_end, self.nosing(self.straight_treads + 1) + 0.05),
                    (top_end, self.flight_bottom(top_end)),
                ]
            ),
            [],
            parameters.stringer_thickness,
            color=STEEL,
            name="Stringer",
        )
        for y in (y1 - 0.5 * parameters.stringer_thickness, y2 + 0.5 * parameters.stringer_thickness):
            children.append((stringer, d3d.Frame3D(d3d.Point3D(0, y, 0), d3d.X3D, d3d.Y3D, d3d.Z3D)))
        # Post under the flight, standing on the flat top of the end underframe, at the end of the flat part
        flat_end = max(x for x, z in layout.underframe_top if z == flat_top)
        post_x = max(top_end + 0.1, flat_end - 0.1)
        children.append(
            (
                Box(
                    (post_x - 0.05, y1, flat_top),
                    (post_x + 0.05, y2, self.flight_bottom(post_x)),
                    color=STEEL,
                    name="Stringer post",
                ),
                d3d.OXYZ,
            )
        )
        children += self.guard_rail() + self.partition()
        return children


# Service staircase of the power cars


@dataclass
class ServiceStairLayout:
    """
    Space given by the architecture to the service staircase at the rear end of a power car. Local frame: origin on the
    axis of the body at the inner face of the rear wall, X towards the front of the power car, Z from the rails.

    :param floor: height of the floor of the machine room, in its central corridor.
    :param landing_floor: height of the landing behind the rear wall, at the level of the passage of the gangway.
    :param landing_width: width of the landing, the width of the passage of the gangway.
    """

    floor: float
    landing_floor: float
    landing_width: float


class ServiceStaircase(SystemDesign, SubAssembly):
    """
    Service staircase at the rear end of a power car, for the crew: a landing behind the rear wall, at the level of the
    passage of the gangway to the end trailer, then a straight flight down to the central corridor of the machine
    room, with guard rails on both sides. The headroom over the landing needs the roof at the profile of the trainset,
    over the recessed flat roof.
    """

    system_name = "Service staircase"

    def __init__(
        self,
        parameters: StairParameters,
        layout: ServiceStairLayout,
        allocation: SystemAllocation,
        level: DetailLevel,
        name: str = "Service staircase",
    ):
        SubAssembly.__init__(self, name)
        SystemDesign.__init__(self, allocation, level)
        self.parameters = parameters
        self.layout = layout

    @property
    def height(self) -> float:
        return self.layout.landing_floor - self.layout.floor

    @property
    def number_risers(self) -> int:
        return max(1, math.ceil(self.height / self.parameters.max_rise - 1e-9))

    @property
    def rise(self) -> float:
        return self.height / self.number_risers

    @property
    def going(self) -> float:
        return max(self.parameters.min_going, self.parameters.pace - 2 * self.rise)

    def riser_x(self, i: int) -> float:
        """X of the i-th riser from the floor, under the nosing of the i-th tread, the landing being the last one."""
        return self.parameters.service_landing_length + (self.number_risers - i) * self.going

    @property
    def foot_x(self) -> float:
        """X of the first riser, on the floor of the corridor."""
        return self.riser_x(1)

    def nosing(self, i: int) -> float:
        return self.layout.floor + i * self.rise

    @property
    def half_width(self) -> float:
        """Distance to the axis of the outer face of the stringers."""
        return 0.5 * self.parameters.service_width + self.parameters.stringer_thickness

    def occupied_bounds(self):
        """The landing and the flight, and the headroom over the landing."""
        layout = self.layout
        half_width = max(0.5 * layout.landing_width, self.half_width)
        return (
            (0.0, -half_width, layout.floor),
            (self.foot_x, half_width, layout.landing_floor + self.parameters.headroom),
        )

    def mass(self) -> float:
        # In the fittings of the power car
        return 0.0

    def design_issues(self):
        parameters = self.parameters
        issues = []
        if self.going < parameters.min_going - 1e-9:
            issues.append(DesignIssue(self.system_name, "steps", "going", parameters.min_going, self.going))
        pace = 2 * self.rise + self.going
        if abs(pace - parameters.pace) > parameters.pace_tolerance + 1e-9:
            issues.append(DesignIssue(self.system_name, "steps", "Blondel pace", parameters.pace, pace))
        return issues

    def report(self) -> list[str]:
        parameters = self.parameters
        return [
            f"Landing of {parameters.service_landing_length * 1000:.0f} mm behind the rear wall, at the level of the"
            f" gangway, then {self.number_risers} risers of {self.rise * 1000:.0f} mm, going"
            f" {self.going * 1000:.0f} mm, Blondel {(2 * self.rise + self.going) * 1000:.0f} mm, down to the corridor"
            f" of the machine room, {self.foot_x * 1000:.0f} mm from the rear wall, {parameters.service_width * 1000:.0f}"
            " mm wide",
        ]

    def children(self):
        parameters = self.parameters
        layout = self.layout
        if self.level == DetailLevel.FUNCTIONAL:
            minimum, maximum = self.occupied_bounds()
            return [(Box(minimum, maximum, color=TREAD, alpha=0.5, name="Service staircase volume"), d3d.OXYZ)]
        landing, top = parameters.service_landing_length, layout.landing_floor
        landing_half = 0.5 * layout.landing_width
        plate = parameters.service_landing_thickness
        half = 0.5 * parameters.service_width
        thickness, riser = parameters.tread_thickness, parameters.riser_thickness
        children = [
            (
                Box((0.0, -landing_half, top - plate), (landing, landing_half, top), color=TREAD, name="Landing"),
                d3d.OXYZ,
            )
        ]
        # Posts under the front corners of the landing, its rear fixed to the rear wall
        for side in (-1, 1):
            children.append(
                side_box(
                    landing - 0.06,
                    landing,
                    side,
                    landing_half - 0.06,
                    landing_half,
                    layout.floor,
                    top - plate,
                    STEEL,
                    "Landing post",
                )
            )
        # Treads and risers, from the floor of the corridor up to the landing
        for i in range(1, self.number_risers + 1):
            x = self.riser_x(i)
            bottom = self.nosing(i - 1)
            riser_top = (top - plate) if i == self.number_risers else self.nosing(i) - thickness
            children.append(
                (Box((x - riser, -half, bottom), (x, half, riser_top), color=STEEL, name="Riser"), d3d.OXYZ)
            )
            if i < self.number_risers:
                tread = Box(
                    (self.riser_x(i + 1), -half, self.nosing(i) - thickness),
                    (x + 0.02, half, self.nosing(i)),
                    color=TREAD,
                    name="Tread",
                )
                children.append((tread, d3d.OXYZ))
        # Stringers on both sides, from the floor to the landing, above the line of the nosings
        slope = self.rise / self.going
        depth = parameters.stringer_depth * math.hypot(1.0, slope)
        foot, first = self.foot_x, self.nosing(1)
        low = landing + max(0.0, top - depth - layout.floor) / slope
        stringer = SideViewPlate(
            polygon(
                [
                    (landing, top),
                    (landing + 0.05 / slope, top),
                    (foot, first + 0.05),
                    (foot, layout.floor),
                    (min(low, foot - 0.05), layout.floor),
                    (landing, max(top - depth, layout.floor + 0.05)),
                ]
            ),
            [],
            parameters.stringer_thickness,
            color=STEEL,
            name="Stringer",
        )
        stringer_y = half + 0.5 * parameters.stringer_thickness
        for side in (-1, 1):
            children.append((stringer, d3d.Frame3D(d3d.Point3D(0, side * stringer_y, 0), d3d.X3D, d3d.Y3D, d3d.Z3D)))
        # Guard rails: along the sides of the landing, then along the flight, over the stringers
        guard, diameter = parameters.guard_height, 0.04
        rail_y = stringer_y
        for side in (-1, 1):
            rails = [
                ((0.0, side * landing_half, top + guard), (landing, side * landing_half, top + guard)),
                ((landing, side * landing_half, top + guard), (landing, side * rail_y, top + guard)),
                ((landing, side * rail_y, top + guard), (foot, side * rail_y, first + guard)),
                ((landing, side * landing_half, top), (landing, side * landing_half, top + guard)),
                ((0.03, side * landing_half, top), (0.03, side * landing_half, top + guard)),
                ((foot, side * rail_y, first + 0.05), (foot, side * rail_y, first + guard)),
            ]
            for point1, point2 in rails:
                children.append((Tube(point1, point2, diameter, color=STEEL, name="Guard rail"), d3d.OXYZ))
        return children
