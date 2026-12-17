"""
Underground car park: its ramp, its spaces and its levels, designed before the dwellings.

The car park is designed first because it is the most rigid part of the building: the ramp needs a length that the
plot may not have, the spaces and their aisle a width that sets the grid of the columns, and the core (stair and
lift) must go down to it. The dwellings come next, on the structural grid it leaves.

The car park is laid out in the frame of the street the ramp comes from: u along the street, v from the street into
the plot. Its basement is a rectangle along the street, as deep as the ramp needs, whose area leaves the open ground of
the PLU (pleine terre, with nothing built under it) to the rest of the plot. Two families of ramps are tried on each
street, at each end of the frontage:

- a ramp perpendicular to the street, continued by the aisle of the spaces: it needs a deep plot,
- a ramp parallel to the street, after a landing perpendicular to it, with a U-turn at its bottom into an aisle
  parallel to the street: it needs a wide plot.

The profile of the ramp starts with the flat landing of the PLU (5 % at most over 4 or 5 m from the street), runs at
the maximum slope with transitions of half its slope at its top and its bottom, down to the floor of the level, 3 m
under the ground. A one way ramp with traffic lights serves the car parks of up to 30 spaces, a two way ramp the
larger ones. The lower levels are reached by scissor ramps, alternately beside the first ramp, descending the other
way, and under it: each level gets back the footprint of the ramps that do not cross it.

The aisle is lined by rows of slots of 2.50 m x 5.00 m. The core (stair, lift and airlock) takes two slots side by
side, or the dead end of the aisle, under the building where it goes up. The spaces adapted to the disabled (3.30 m
wide) are next to it, on the first level, and the other slots are spaces. The bike room is at the ground floor, as
the PLU-H asks, with the dwellings.

The spaces required by the PLU are binding, the market target (spaces per dwelling type) is a wish: the car park
keeps the layout holding the spaces of the PLU with the fewest levels, each level costing much, then the one with the
most spaces up to the target and the smallest basement. A layout
that does not fit reports issues (the ramp longer than the basement, the core out of the building); when no layout
holds the spaces of the PLU, the program turns to larger dwellings, fewer for the same area, needing fewer spaces.
"""

import math
from dataclasses import dataclass, field

import design3d
import design3d.curves as d3dc
import design3d.primitives3d as p3d
import design3d.wires as d3dw
from design3d.core import Assembly
from housing_components.envelope import BuildableEnvelope
from housing_components.issues import DesignIssue
from housing_components.program import Program
from housing_components.site import PlotSide

# Floor to floor height of a basement level: 2.20 m of clearance, the slab, the beams and the networks
LEVEL_HEIGHT = 3.0
WALL_THICKNESS = 0.3
SPACE_WIDTH = 2.5
SPACE_LENGTH = 5.0
ADAPTED_SPACE_WIDTH = 3.3
AISLE_WIDTH = 5.5
ONE_WAY_RAMP_WIDTH = 3.0
TWO_WAY_RAMP_WIDTH = 5.0
# Largest car park served by a one way ramp with traffic lights
ONE_WAY_MAX_SPACES = 30
# Slope of the flat landing at the top of the ramp, and transitions of half the slope over this length
FLAT_SLOPE = 0.05
TRANSITION_LENGTH = 3.0
# Length of the area where the cars turn back at the bottom of a ramp parallel to the street
TURN_LENGTH = 6.0
# Slots taken by the core in the basement: stair, lift and airlock in 5.00 m x 5.00 m
CORE_SLOTS = 2
MAX_LEVELS = 3
DEPTH_STEP = 1.0


@dataclass(frozen=True)
class Rectangle:
    """Rectangle in the frame of the street of the car park: u along the street, v into the plot."""

    u_min: float
    u_max: float
    v_min: float
    v_max: float

    @property
    def area(self) -> float:
        """Area of the rectangle."""
        return max(self.u_max - self.u_min, 0.0) * max(self.v_max - self.v_min, 0.0)

    @property
    def center(self) -> design3d.Point2D:
        """Center of the rectangle."""
        return design3d.Point2D(0.5 * (self.u_min + self.u_max), 0.5 * (self.v_min + self.v_max))

    def overlaps(self, other: "Rectangle", tolerance: float = 1e-6) -> bool:
        """Whether two rectangles overlap over a non-null area."""
        return (
            self.u_min < other.u_max - tolerance
            and other.u_min < self.u_max - tolerance
            and self.v_min < other.v_max - tolerance
            and other.v_min < self.v_max - tolerance
        )

    def contains(self, other: "Rectangle", tolerance: float = 1e-6) -> bool:
        """Whether a rectangle is inside this one."""
        return (
            self.u_min - tolerance <= other.u_min
            and other.u_max <= self.u_max + tolerance
            and self.v_min - tolerance <= other.v_min
            and other.v_max <= self.v_max + tolerance
        )

    def union(self, other: "Rectangle") -> "Rectangle":
        """Smallest rectangle around two rectangles."""
        return Rectangle(
            min(self.u_min, other.u_min),
            max(self.u_max, other.u_max),
            min(self.v_min, other.v_min),
            max(self.v_max, other.v_max),
        )

    def shrunk(self, margin: float) -> "Rectangle":
        """Rectangle shrunk by a margin on each side."""
        return Rectangle(self.u_min + margin, self.u_max - margin, self.v_min + margin, self.v_max - margin)

    def corners(self) -> list[design3d.Point2D]:
        """Corners of the rectangle, counterclockwise in the frame (u, v)."""
        return [
            design3d.Point2D(self.u_min, self.v_min),
            design3d.Point2D(self.u_max, self.v_min),
            design3d.Point2D(self.u_max, self.v_max),
            design3d.Point2D(self.u_min, self.v_max),
        ]

    def polygon(self) -> d3dw.ClosedPolygon2D:
        """Rectangle as a polygon."""
        return d3dw.ClosedPolygon2D(self.corners())


def bounding(rectangles: list[Rectangle]) -> Rectangle:
    """Smallest rectangle around rectangles."""
    result = rectangles[0]
    for rectangle in rectangles[1:]:
        result = result.union(rectangle)
    return result


def ramp_profile(depth: float, flat_length: float, max_slope: float) -> list[tuple[float, float]]:
    """
    Profile of a ramp, as (abscissa along the ramp, altitude) points down to a depth: the flat landing, a transition
    of half the slope, the run at the slope and a transition of half the slope.
    """
    points = [(0.0, 0.0)]
    if flat_length > 0.0:
        points.append((flat_length, -FLAT_SLOPE * flat_length))
    transition_drop = 0.5 * max_slope * TRANSITION_LENGTH
    run = (depth + points[-1][1] - 2.0 * transition_drop) / max_slope
    for length, drop in (
        (TRANSITION_LENGTH, transition_drop),
        (run, max_slope * run),
        (TRANSITION_LENGTH, transition_drop),
    ):
        points.append((points[-1][0] + length, points[-1][1] - drop))
    return points


@dataclass
class StreetFrame:
    """Frame of a street side of the plot: origin at the start of its reference edge, u along it, v into the plot."""

    side: PlotSide

    @property
    def origin(self) -> design3d.Point2D:
        """Origin of the frame."""
        return self.side.reference_edge.start

    @property
    def u(self) -> design3d.Vector2D:
        """Direction along the street."""
        direction = self.side.reference_edge.unit_direction_vector()
        return design3d.Vector2D(direction.x, direction.y)

    @property
    def v(self) -> design3d.Vector2D:
        """Direction into the plot."""
        return self.side.inward_normal

    def local(self, point: design3d.Point2D) -> design3d.Point2D:
        """Coordinates (u, v) of a point of the site."""
        return design3d.Point2D((point - self.origin).dot(self.u), (point - self.origin).dot(self.v))

    def to_site(self, point: design3d.Point2D) -> design3d.Point2D:
        """Point of the site of coordinates (u, v)."""
        return self.origin + point.x * self.u + point.y * self.v

    def vector3d(self, u: float, v: float) -> design3d.Vector3D:
        """Horizontal vector of the site of components (u, v)."""
        vector = u * self.u + v * self.v
        return design3d.Vector3D(vector.x, vector.y, 0.0)

    def frame3d(self, altitude: float = 0.0) -> design3d.Frame3D:
        """3D frame of the street frame at an altitude, its third axis upward."""
        u, v = self.vector3d(1.0, 0.0), self.vector3d(0.0, 1.0)
        return design3d.Frame3D(design3d.Point3D(self.origin.x, self.origin.y, altitude), u, v, u.cross(v))


def horizontal_extent(polygon: d3dw.ClosedPolygon2D, v: float) -> tuple[float, float] | None:
    """Range of u of a polygon along the line of a v, between its extreme intersections."""
    line = d3dc.Line2D(design3d.Point2D(0.0, v), design3d.Point2D(1.0, v))
    intersections = sorted(point.x for point, _ in polygon.line_intersections(line))
    if len(intersections) < 2:
        return None
    return intersections[0], intersections[-1]


def basement_rectangles(plot: d3dw.ClosedPolygon2D, max_area: float, min_depth: float, min_width: float):
    """
    Rectangles of basement along the street, from the edge of the plot along it, inside the plot and its walls, of an
    area of at most max_area with the walls: for each depth from min_depth, the widest one, or two of max_area at both
    ends of the frontage.
    """
    _, _, v_start, v_end = plot.bounding_rectangle.bounds()
    rectangles = []
    extents = []
    sampled = 0.0
    depth = min_depth
    while v_start + depth + WALL_THICKNESS <= v_end:
        while sampled <= depth + WALL_THICKNESS:
            extents.append(horizontal_extent(plot, v_start + max(sampled, 0.05)))
            sampled += 0.5
        if any(extent is None for extent in extents):
            break
        u_min = max(extent[0] for extent in extents) + WALL_THICKNESS
        u_max = min(extent[1] for extent in extents) - WALL_THICKNESS
        width = min(u_max - u_min, max_area / (depth + WALL_THICKNESS) - 2.0 * WALL_THICKNESS)
        if width < min_width:
            break
        if width >= u_max - u_min - 1e-6:
            rectangles.append(Rectangle(u_min, u_max, v_start, v_start + depth))
        else:
            rectangles.append(Rectangle(u_min, u_min + width, v_start, v_start + depth))
            rectangles.append(Rectangle(u_max - width, u_max, v_start, v_start + depth))
        depth += DEPTH_STEP
    return rectangles


def row_of_slots(start: float, end: float, low: float, along_u: bool, obstacles: list[Rectangle]) -> list[Rectangle]:
    """
    Slots side by side from start to end, without the slots on the obstacles: along u, the slots are between v = low
    and low + SPACE_LENGTH; along v, between u = low and low + SPACE_LENGTH.
    """
    slots = []
    for index in range(int((end - start) / SPACE_WIDTH + 1e-6)):
        position = start + index * SPACE_WIDTH
        if along_u:
            slot = Rectangle(position, position + SPACE_WIDTH, low, low + SPACE_LENGTH)
        else:
            slot = Rectangle(low, low + SPACE_LENGTH, position, position + SPACE_WIDTH)
        if not any(obstacle.overlaps(slot) for obstacle in obstacles):
            slots.append(slot)
    return slots


def adjacent(first: Rectangle, second: Rectangle) -> bool:
    """Whether two slots of a row are side by side."""
    return (abs(first.u_max - second.u_min) < 1e-6 and abs(first.v_min - second.v_min) < 1e-6) or (
        abs(first.v_max - second.v_min) < 1e-6 and abs(first.u_min - second.u_min) < 1e-6
    )


def runs(rows: list[list[Rectangle]], length: int) -> list[list[Rectangle]]:
    """Runs of a number of slots side by side in rows."""
    found = []
    for row in rows:
        for index in range(len(row) - length + 1):
            run = row[index : index + length]
            if all(adjacent(first, second) for first, second in zip(run, run[1:])):
                found.append(run)
    return found


@dataclass
class Ramp:
    """
    Straight part of a ramp, along u or v.

    :param rectangle: footprint of the part.
    :param along_u: whether the part goes along u (else along v).
    :param forward: whether the part goes towards the increasing coordinate.
    :param profile: profile of the part, (abscissa, altitude) points from its start.
    """

    rectangle: Rectangle
    along_u: bool
    forward: bool
    profile: list[tuple[float, float]]

    @property
    def length(self) -> float:
        """Length of the part."""
        return self.profile[-1][0] - self.profile[0][0]


@dataclass
class CarParkLayout:
    """
    Layout of a car park in the frame of a street.

    :param variant: kind and place of the ramp.
    :param frame: frame of the street the ramp comes from.
    :param basement: rectangle of the basement, alike on all its levels.
    :param ramps: parts of the ramps, from the street down to the lowest level.
    :param ramp_width: width of the ramps.
    :param aisle: aisle of the spaces.
    :param core: core (stair, lift and airlock), on all levels.
    :param level_spaces: spaces of each level, (rectangle, adapted) pairs, from the first level down.
    :param issues: issues of the layout.
    """

    variant: str
    frame: StreetFrame
    basement: Rectangle
    ramps: list[Ramp]
    ramp_width: float
    aisle: Rectangle
    core: Rectangle | None = None
    level_spaces: list[list[tuple[Rectangle, bool]]] = field(default_factory=list)
    issues: list[DesignIssue] = field(default_factory=list)

    @property
    def levels(self) -> int:
        """Number of levels."""
        return len(self.level_spaces)

    @property
    def capacity(self) -> int:
        """Spaces of the car park."""
        return sum(len(spaces) for spaces in self.level_spaces)

    @property
    def adapted_spaces(self) -> int:
        """Spaces adapted to the disabled."""
        return sum(1 for spaces in self.level_spaces for _, adapted in spaces if adapted)

    @property
    def ramp_length(self) -> float:
        """Length of the ramp from the street to the first level."""
        return sum(ramp.length for ramp in self.ramps if ramp.profile[0][1] > -LEVEL_HEIGHT + 1e-6)

    @property
    def max_slope(self) -> float:
        """Largest slope of the ramps."""
        return max(
            (z0 - z1) / (s1 - s0)
            for ramp in self.ramps
            for (s0, z0), (s1, z1) in zip(ramp.profile, ramp.profile[1:])
            if s1 > s0
        )

    @property
    def feasible(self) -> bool:
        """Whether the layout has no blocking issue."""
        return not any(issue.blocking for issue in self.issues)

    @property
    def excavated_area(self) -> float:
        """Area of the basement, all levels."""
        return self.basement.area * self.levels

    def report(self) -> list[str]:
        """Report of the car park."""
        lines = [
            f"car park: {self.levels} level(s) of {self.basement.area:.0f} m2 "
            f"({self.basement.u_max - self.basement.u_min:.1f} m x {self.basement.v_max:.1f} m), "
            f"{self.capacity} spaces ("
            + " + ".join(str(len(spaces)) for spaces in self.level_spaces)
            + f") of which {self.adapted_spaces} adapted",
            f"ramp {self.variant} from {self.frame.side.street.name}: {self.ramp_width:g} m wide, "
            f"{self.ramp_length:.1f} m long to the level -1, {self.max_slope:.0%} at most",
        ]
        lines.extend(f"  {issue}" for issue in self.issues)
        return lines

    def volumes(self) -> list:
        """Solids of the car park: its basement, its ramps, and its core and spaces on each level."""
        depth = self.levels * LEVEL_HEIGHT
        solids = [
            p3d.ExtrudedProfile(
                self.frame.frame3d(-depth),
                self.basement.polygon(),
                [],
                depth,
                color=(0.55, 0.55, 0.58),
                alpha=0.2,
                name="Basement",
            )
        ]
        solids.extend(self._ramp_solid(ramp, index) for index, ramp in enumerate(self.ramps))
        for level, spaces in enumerate(self.level_spaces, start=1):
            frame = self.frame.frame3d(-level * LEVEL_HEIGHT)
            level_solids = []
            if self.core is not None:
                level_solids.append(
                    p3d.ExtrudedProfile(
                        frame, self.core.polygon(), [], LEVEL_HEIGHT, color=(0.75, 0.30, 0.25), name="Core"
                    )
                )
            for index, (space, adapted) in enumerate(spaces):
                level_solids.append(
                    p3d.ExtrudedProfile(
                        frame,
                        space.shrunk(0.06).polygon(),
                        [],
                        0.03,
                        color=(0.25, 0.45, 0.85) if adapted else (0.92, 0.92, 0.88),
                        name=f"Space -{level}.{index + 1}",
                    )
                )
            solids.append(Assembly(level_solids, [design3d.OXYZ] * len(level_solids), name=f"Level -{level}"))
        return solids

    def _ramp_solid(self, ramp: Ramp, index: int, thickness: float = 0.25):
        """Slab of a part of a ramp, its profile drawn in the vertical plane of its axis and extruded across."""
        rectangle = ramp.rectangle
        sign = 1.0 if ramp.forward else -1.0
        axis = self.frame.vector3d(sign, 0.0) if ramp.along_u else self.frame.vector3d(0.0, sign)
        across = axis.cross(design3d.Z3D)
        across_2d = design3d.Vector2D(across.x, across.y)
        if ramp.along_u:
            start = rectangle.u_min if ramp.forward else rectangle.u_max
            side = rectangle.v_min if across_2d.dot(self.frame.v) > 0.0 else rectangle.v_max
            origin = design3d.Point2D(start, side)
            width = rectangle.v_max - rectangle.v_min
        else:
            start = rectangle.v_min if ramp.forward else rectangle.v_max
            side = rectangle.u_min if across_2d.dot(self.frame.u) > 0.0 else rectangle.u_max
            origin = design3d.Point2D(side, start)
            width = rectangle.u_max - rectangle.u_min
        s_start = ramp.profile[0][0]
        outline = [design3d.Point2D(s - s_start, z) for s, z in ramp.profile] + [
            design3d.Point2D(s - s_start, z - thickness) for s, z in reversed(ramp.profile)
        ]
        site_origin = self.frame.to_site(origin)
        frame = design3d.Frame3D(design3d.Point3D(site_origin.x, site_origin.y, 0.0), axis, design3d.Z3D, across)
        return p3d.ExtrudedProfile(
            frame, d3dw.ClosedPolygon2D(outline), [], width, color=(0.45, 0.45, 0.45), name=f"Ramp {index + 1}"
        )

    def plot(self, ax):
        """Plan of the level -1 of the car park on the plan of the site."""

        def draw(rectangle: Rectangle, **kwargs):
            points = [self.frame.to_site(corner) for corner in rectangle.corners()]
            ax.fill([point.x for point in points], [point.y for point in points], **kwargs)

        draw(self.basement, color="0.55", alpha=0.3, zorder=5)
        for ramp in self.ramps:
            draw(ramp.rectangle, color="0.3", alpha=0.5, zorder=6)
        if self.core is not None:
            draw(self.core, color="tab:red", zorder=7)
        for space, adapted in self.level_spaces[0] if self.level_spaces else []:
            draw(space.shrunk(0.08), color="tab:blue" if adapted else "white", ec="0.2", lw=0.4, zorder=7)


class CarParkDesigner:
    """
    Designs the car park of a program on a plot: tries the ramps on each street, at each end of the frontage, one way
    and two way, on basements of each depth and on one or more levels, and keeps the best feasible layout.

    :param envelope: buildable envelope of the plot.
    :param program: dwellings of the building.
    :param floor_area: floor area of the building.
    """

    def __init__(self, envelope: BuildableEnvelope, program: Program, floor_area: float):
        self.envelope = envelope
        self.site = envelope.site
        self.zone = envelope.zone
        self.program = program
        self.required_spaces, self.market_spaces, self.adapted_spaces = program.parking_spaces(self.zone, floor_area)
        self.spaces = max(self.required_spaces, self.market_spaces)
        self.max_basement_area = self.site.area - envelope.open_ground_area
        self.profile = ramp_profile(LEVEL_HEIGHT, self.zone.ramp_flat_length, self.zone.ramp_max_slope)
        self.lower_profile = ramp_profile(LEVEL_HEIGHT, 0.0, self.zone.ramp_max_slope)
        self._building = [polygon for part in envelope.parts for polygon in part.polygons]
        self._under_building = {}
        self.layouts = self._layouts() if self.spaces else []

    def _layouts(self) -> list[CarParkLayout]:
        """Layouts of all the variants, on one or more levels."""
        layouts = []
        flat = self.zone.ramp_flat_length
        target_polygon = max(self._building, key=lambda polygon: polygon.area())
        for side in self.envelope.street_sides:
            frame = StreetFrame(side)
            plot = d3dw.ClosedPolygon2D([frame.local(point) for point in self.envelope.free_plot.points])
            target = frame.local(target_polygon.center_of_mass())
            for width in (ONE_WAY_RAMP_WIDTH, TWO_WAY_RAMP_WIDTH):
                # Perpendicular: the ramp, then rows of spaces along the aisle
                depth = self.profile[-1][0] + 2 * SPACE_WIDTH
                for basement in basement_rectangles(plot, self.max_basement_area, depth, AISLE_WIDTH + SPACE_LENGTH):
                    for place in ("start", "middle", "end"):
                        for levels in range(1, MAX_LEVELS + 1):
                            layouts.append(self._perpendicular(frame, basement, width, place, levels, target))
                # Parallel: the landing, the ramp along the street, the aisle behind it and its rows
                depth = flat + width + AISLE_WIDTH + SPACE_LENGTH
                for basement in basement_rectangles(plot, self.max_basement_area, depth, depth)[:2]:
                    for place in ("start", "end"):
                        for levels in range(1, MAX_LEVELS + 1):
                            layouts.append(self._parallel(frame, basement, width, place, levels, target))
        layouts = [layout for layout in layouts if layout is not None]
        for layout in layouts:
            if layout.ramp_width < TWO_WAY_RAMP_WIDTH and layout.capacity > ONE_WAY_MAX_SPACES:
                layout.issues.append(DesignIssue("ramp", f"one way ramp for more than {ONE_WAY_MAX_SPACES} spaces"))
        return layouts

    def _lower_ramps(self, levels: int, end: float, forward: bool, along_u: bool, strips) -> list[Ramp]:
        """
        Scissor ramps to the lower levels, between the end of the first ramp and a length before it, alternately in
        the strip beside the first ramp, going back, and in the strip of the first ramp, going forward.

        :param strips: ranges across the ramps of the strip beside the first ramp and of the strip of the first ramp.
        """
        sign = 1.0 if forward else -1.0
        lower_end = end - sign * self.lower_profile[-1][0]
        ramps = []
        for level in range(1, levels):
            across = strips[(level - 1) % 2]
            along = (min(end, lower_end), max(end, lower_end))
            rectangle = Rectangle(*along, *across) if along_u else Rectangle(*across, *along)
            profile = [(s, z - level * LEVEL_HEIGHT) for s, z in self.lower_profile]
            ramps.append(Ramp(rectangle, along_u, forward if level % 2 == 0 else not forward, profile))
        return ramps

    def _perpendicular(
        self, frame, basement: Rectangle, width: float, place: str, levels: int, target
    ) -> CarParkLayout | None:
        """Ramp perpendicular to the street, continued by the aisle, the rows of spaces on its sides."""
        start = basement.v_min
        length = self.profile[-1][0]
        end = start + length
        if place == "start":
            center = basement.u_min + 0.5 * AISLE_WIDTH
            ramp_u = (basement.u_min, basement.u_min + width)
        elif place == "end":
            center = basement.u_max - 0.5 * AISLE_WIDTH
            ramp_u = (basement.u_max - width, basement.u_max)
        else:
            if basement.u_max - basement.u_min < AISLE_WIDTH + 2 * SPACE_LENGTH:
                return None
            center = 0.5 * (basement.u_min + basement.u_max)
            ramp_u = (center - 0.5 * width, center + 0.5 * width)
        aisle = Rectangle(center - 0.5 * AISLE_WIDTH, center + 0.5 * AISLE_WIDTH, end, basement.v_max)
        # The scissor ramps beside the first one, on the side of the larger room
        right = basement.u_max - ramp_u[1] >= ramp_u[0] - basement.u_min
        beside = (ramp_u[1], ramp_u[1] + width) if right else (ramp_u[0] - width, ramp_u[0])
        ramps = [Ramp(Rectangle(*ramp_u, start, end), False, True, self.profile)]
        ramps += self._lower_ramps(levels, end, True, False, (beside, ramp_u))
        layout = CarParkLayout(
            f"perpendicular to the street ({place} of the frontage)", frame, basement, ramps, width, aisle
        )

        def rows(obstacles: list[Rectangle]) -> list[list[Rectangle]]:
            return [
                row_of_slots(aisle.v_min, aisle.v_max, low, False, obstacles)
                for low in (aisle.u_max, aisle.u_min - SPACE_LENGTH)
                if basement.u_min - 1e-6 <= low and low + SPACE_LENGTH <= basement.u_max + 1e-6
            ]

        level_rows = [rows(self._level_obstacles(ramps, level, [])) for level in range(1, levels + 1)]
        dead_end = Rectangle(aisle.u_min, aisle.u_max, aisle.v_max - CORE_SLOTS * SPACE_WIDTH, aisle.v_max)
        shadow = Rectangle(-math.inf, math.inf, dead_end.v_min, dead_end.v_max)
        return self._fill(layout, level_rows, target, [(dead_end, shadow)])

    def _parallel(self, frame, basement: Rectangle, width: float, place: str, levels: int, target) -> CarParkLayout:
        """Landing perpendicular to the street, ramp along it, U-turn into an aisle parallel to the street."""
        flat = self.zone.ramp_flat_length
        forward = place == "start"
        sign = 1.0 if forward else -1.0
        u_entry = basement.u_min if forward else basement.u_max
        v0 = basement.v_min
        landing_altitude = self.profile[1][1]
        landing = Rectangle(
            min(u_entry, u_entry + sign * width), max(u_entry, u_entry + sign * width), v0, v0 + flat + width
        )
        run_profile = [(s - flat, z) for s, z in self.profile[1:]]
        start = u_entry + sign * width
        end = start + sign * run_profile[-1][0]
        band = (v0 + flat, v0 + flat + width)
        ramps = [
            Ramp(landing, False, True, [(0.0, 0.0), (flat, landing_altitude), (flat + width, landing_altitude)]),
            Ramp(Rectangle(min(start, end), max(start, end), *band), True, forward, run_profile),
        ]
        # The scissor ramps in front of the first one, along the street wall
        ramps += self._lower_ramps(levels, end, forward, True, ((v0, v0 + width), band))
        layout = CarParkLayout(
            f"parallel to the street ({place} of the frontage)",
            frame,
            basement,
            ramps,
            width,
            Rectangle(basement.u_min, basement.u_max, band[1], band[1] + AISLE_WIDTH),
        )
        if levels > 1 and flat < width:
            layout.issues.append(
                DesignIssue("ramp", f"landing of {flat:g} m too short for a scissor ramp of {width:g} m")
            )
        # Turning areas at the bottom of the ramps, between the street wall and the aisle, in the basement
        turns = []
        for ramp in ramps[1:]:
            bottom = ramp.rectangle.u_max if ramp.forward else ramp.rectangle.u_min
            ramp_sign = 1.0 if ramp.forward else -1.0
            turn_end = bottom + ramp_sign * TURN_LENGTH
            turns.append(
                Rectangle(
                    max(min(bottom, turn_end), basement.u_min), min(max(bottom, turn_end), basement.u_max), v0, band[1]
                )
            )
        # The first turning area may not be cut: the cars come down the first ramp at its speed
        first_turn = turns[0].u_max - turns[0].u_min
        if not all(basement.contains(ramp.rectangle) for ramp in ramps) or first_turn < TURN_LENGTH - 1e-6:
            layout.issues.append(
                DesignIssue(
                    "ramp",
                    f"ramp of {self.profile[-1][0]:.1f} m along {frame.side.street.name} and its turning area "
                    f"longer than the basement ({basement.u_max - basement.u_min:.1f} m wide)",
                )
            )
        aisle = layout.aisle

        def rows(obstacles: list[Rectangle]) -> list[list[Rectangle]]:
            return [
                row_of_slots(basement.u_min, basement.u_max, aisle.v_max, True, obstacles),
                row_of_slots(basement.u_min, basement.u_max, aisle.v_min - SPACE_LENGTH, True, obstacles),
            ]

        level_rows = [rows(self._level_obstacles(ramps[1:], level, turns)) for level in range(1, levels + 1)]
        # The end of the aisle away from the first ramp is a dead end
        if forward:
            dead_end = Rectangle(aisle.u_max - CORE_SLOTS * SPACE_WIDTH, aisle.u_max, aisle.v_min, aisle.v_max)
        else:
            dead_end = Rectangle(aisle.u_min, aisle.u_min + CORE_SLOTS * SPACE_WIDTH, aisle.v_min, aisle.v_max)
        shadow = Rectangle(dead_end.u_min, dead_end.u_max, -math.inf, math.inf)
        dead_ends = [] if any(dead_end.overlaps(turn) for turn in turns) else [(dead_end, shadow)]
        return self._fill(layout, level_rows, target, dead_ends)

    @staticmethod
    def _level_obstacles(ramps: list[Ramp], level: int, turns: list[Rectangle]) -> list[Rectangle]:
        """
        Footprints taken on a level: the ramp arriving on it, the ramp leaving it downward and the turning area at the
        bottom of the ramp arriving on it.
        """
        obstacles = []
        for index, ramp in enumerate(ramps):
            arriving = round(-ramp.profile[-1][1] / LEVEL_HEIGHT) == level
            leaving = round(-ramp.profile[-1][1] / LEVEL_HEIGHT) == level + 1
            if arriving or leaving:
                obstacles.append(ramp.rectangle)
            if arriving and index < len(turns):
                obstacles.append(turns[index])
        return obstacles

    def under_building(self, frame: StreetFrame, rectangle: Rectangle) -> bool:
        """Whether a rectangle is under the buildable envelope, where the core goes up."""
        key = (id(frame.side), *(round(value, 2) for value in vars(rectangle).values()))
        if key not in self._under_building:
            self._under_building[key] = all(
                any(polygon.point_inside(frame.to_site(corner), include_edge_points=True) for polygon in self._building)
                for corner in rectangle.shrunk(0.1).corners()
            )
        return self._under_building[key]

    def _fill(self, layout: CarParkLayout, level_rows: list[list[list[Rectangle]]], target, dead_ends) -> CarParkLayout:
        """
        Gives the slots of the rows of each level to the core, the adapted spaces and the spaces. The core takes side
        by side slots free on all the levels, or the dead end of the aisle, which cuts off the slots on its sides
        (its shadow).
        """
        on_all_levels = [
            [slot for slot in row if all(any(slot in other for other in rows) for rows in level_rows)]
            for row in level_rows[0]
        ]
        candidates = [(bounding(run), bounding(run)) for run in runs(on_all_levels, CORE_SLOTS)] + list(dead_ends)
        if not candidates:
            layout.issues.append(DesignIssue("core", "no room for the core along the aisle"))
            layout.level_spaces = [[] for _ in level_rows]
            return layout
        layout.core, shadow = min(
            candidates,
            key=lambda candidate: (
                not self.under_building(layout.frame, candidate[0]),
                sum(1 for slot in on_all_levels for slot in slot if slot.overlaps(candidate[1])),
                candidate[0].center.point_distance(target),
            ),
        )
        if not self.under_building(layout.frame, layout.core):
            layout.issues.append(DesignIssue("core", "core of the car park out of the building above it", False))
        level_rows = [[[slot for slot in row if not slot.overlaps(shadow)] for row in rows] for rows in level_rows]
        # The adapted spaces of 3.30 m take side by side slots of 2.50 m of the first level, next to the core
        adapted = []
        first_rows = level_rows[0]
        adapted_runs = runs(first_rows, math.ceil(self.adapted_spaces * ADAPTED_SPACE_WIDTH / SPACE_WIDTH - 1e-6))
        if self.adapted_spaces and adapted_runs:
            run = min(adapted_runs, key=lambda run: bounding(run).center.point_distance(layout.core.center))
            area = bounding(run)
            along_u = abs(run[0].v_min - run[-1].v_min) < 1e-6
            for index in range(self.adapted_spaces):
                offset = index * ADAPTED_SPACE_WIDTH
                if along_u:
                    adapted.append(
                        Rectangle(
                            area.u_min + offset, area.u_min + offset + ADAPTED_SPACE_WIDTH, area.v_min, area.v_max
                        )
                    )
                else:
                    adapted.append(
                        Rectangle(
                            area.u_min, area.u_max, area.v_min + offset, area.v_min + offset + ADAPTED_SPACE_WIDTH
                        )
                    )
            first_rows = [[slot for slot in row if slot not in run] for row in first_rows]
        elif self.adapted_spaces:
            layout.issues.append(DesignIssue("car park", "no room for the adapted spaces"))
        layout.level_spaces = [
            [(space, True) for space in adapted] + [(slot, False) for row in first_rows for slot in row]
        ]
        layout.level_spaces.extend([(slot, False) for row in rows for slot in row] for rows in level_rows[1:])
        return layout

    def best(self) -> CarParkLayout | None:
        """
        Feasible layout holding the spaces required by the PLU with the fewest levels, then with the most spaces up
        to the market target, the fewest issues and the smallest basement.
        """
        holding = [layout for layout in self.layouts if layout.feasible and layout.capacity >= self.required_spaces]
        if not holding:
            return None
        return min(
            holding,
            key=lambda layout: (
                layout.levels,
                -min(layout.capacity, self.spaces),
                len(layout.issues),
                round(layout.excavated_area),
                -layout.capacity,
            ),
        )

    def largest(self, levels: int | None = None) -> CarParkLayout | None:
        """Feasible layout with the most spaces, on a number of levels or on any."""
        feasible = [
            layout for layout in self.layouts if layout.feasible and (levels is None or layout.levels == levels)
        ]
        return max(feasible, key=lambda layout: (layout.capacity, -layout.excavated_area)) if feasible else None

    def report(self) -> list[str]:
        """Report of the design of the car park: the spaces needed, the most spaces on each number of levels."""
        lines = [
            f"spaces: {self.required_spaces} required by the PLU ({self.zone.parking.reference}), "
            f"{self.market_spaces} for the market target, {self.adapted_spaces} adapted"
        ]
        if not self.spaces:
            return lines + ["no car park"]
        most = []
        for levels in range(1, MAX_LEVELS + 1):
            largest = self.largest(levels)
            most.append(f"{largest.capacity if largest else 0} on {levels} level(s)")
        lines.append(f"most spaces of {len(self.layouts)} layouts: {', '.join(most)}")
        best = self.best()
        lines.extend(best.report() if best else ["no feasible car park"])
        return lines

    def issues(self) -> list[DesignIssue]:
        """
        Issues of the car park: why no layout holds the spaces required by the PLU, if none does, or the spaces
        missing to the market target.
        """
        if not self.layouts:
            return []
        best = self.best()
        if best is not None:
            if best.capacity < self.spaces:
                return [
                    DesignIssue(
                        "car park",
                        f"{best.capacity} spaces for a market target of {self.market_spaces} "
                        f"({self.required_spaces} required by the PLU)",
                        False,
                    )
                ]
            return []
        largest = self.largest()
        issues = [
            DesignIssue(
                "car park",
                f"{largest.capacity if largest else 0} spaces at most on {MAX_LEVELS} levels for the "
                f"{self.required_spaces} required by the PLU",
            )
        ]
        reasons = {}
        for layout in self.layouts:
            for issue in layout.issues:
                if issue.blocking:
                    reasons.setdefault(issue.message.split(" (")[0], issue)
        issues.extend(reasons.values())
        return issues


def design_car_park(envelope: BuildableEnvelope, program: Program, floor_area: float, max_iterations: int = 10):
    """
    Designs the car park of a program, the program turning to larger dwellings while no car park holds its spaces.
    Gives the designer of the last car park and the history of the iterations, (program, issues) pairs.
    """
    history = []
    designer = None
    for _ in range(max_iterations):
        designer = CarParkDesigner(envelope, program, floor_area)
        history.append((program, designer.issues()))
        if not designer.layouts or designer.best() is not None:
            break
        larger = program.larger()
        if larger.counts == program.counts:
            break
        program = larger
    return designer, history
