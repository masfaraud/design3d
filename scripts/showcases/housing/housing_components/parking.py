"""
Underground car park: its access, its spaces and its levels, designed before the dwellings.

The car park is designed first because it is the most rigid part of the building: its access needs a length that the
plot may not have, the spaces and their aisle a width that sets the grid of the columns, and the core (stair and
lift) must go down to it. The dwellings come next, on the structural grid it leaves.

The car park is laid out in the frame of the street its access comes from: u along the street, v from the street into
the plot. Its basement is a rectangle along the street, whose area leaves the open ground of the PLU (pleine terre,
with nothing built under it) and the reserved locations to the rest of the plot. Four kinds of access are tried on
each street, at each end of the frontage (see housing_components/access.py):

- a straight ramp, perpendicular to the street and continued by the aisle (a deep plot), or parallel to the street
  after an entrance at the ground floor where the cars turn from the street (a wide plot); the lower levels are
  reached by scissor ramps, beside the first one, or by ramps stacked under it, the cars looping around the aisle,
- a ramp of half-level flights parallel to the street, the cars turning around on a landing between them: shorter,
- a curved ramp parallel to the street, the cars turning around while going down: shorter again, but more expensive,
- a car lift of the through type, the cars driving in from the street and out into the level: the shortest, but
  slow and maintained every year.

The profile of a straight ramp from the street starts with the flat landing of the PLU (5 % at most over 4 or 5 m),
runs at the maximum slope with transitions of half its slope at its top and its bottom, down to the floor of the
level, 3 m under the ground; a curved ramp goes down at 15 % at most. A one way ramp with traffic lights serves the
car parks of up to 30 spaces, a two way ramp the larger ones, and a car lift 30 spaces at most.

The car park must serve a large sedan that turns badly (see housing_components/vehicle.py), driving forward, down and
up, between the street and the access, between the flights and to the aisle of each level: no reverse between two
ramps. The slots on its routes are left free: they are the turning areas. A layout where a route does not fit is not
feasible.

The aisle is lined by rows of slots of 2.50 m x 5.00 m. The core (stair, lift and airlock) takes two slots side by
side, or the dead end of the aisle, under the building where it goes up. The spaces adapted to the disabled (3.30 m
wide) are next to it, on the first level, and the other slots are spaces. The cellars of the dwellings take slots
too, two cellars of 1.25 m x 5.00 m opening on the aisle in a slot: first the slots that the cars cannot reach (cut
off by the core, or beyond the spaces that the access serves), then the slots beyond the spaces required by the PLU,
on the deepest level and near the core, before the spaces of the market target. The bike room is at the ground floor,
as the PLU-H asks, with the dwellings.

The car park does not choose one layout: it proposes options (see housing_components/options.py), the layouts of
each kind of access holding the spaces required by the PLU that no other one beats on their cost, their spaces up to
the market target, their cellars, the area of the ground floor they take and the time to reach the spaces. A global optimizer makes
the synthesis with the other systems; the cheapest option holding the market target is shown meanwhile. When no
layout holds the spaces of the PLU, the program turns to larger dwellings, fewer for the same area, needing fewer
spaces.
"""

import math
from dataclasses import dataclass, field, replace

import numpy as np

import design3d
import design3d.curves as d3dc
import design3d.primitives3d as p3d
import design3d.wires as d3dw
from design3d.core import Assembly
from design3d.faces import PlaneFace3D
from design3d.shells import OpenShell3D
from design3d.surfaces import Plane3D, Surface2D
from housing_components import costs
from housing_components.access import (
    CLEARANCE,
    CURVED_MAX_SLOPE,
    DRIVING_SPEED,
    LEVEL_HEIGHT,
    LIFT_MAX_SPACES,
    LIFT_SHAFT_LENGTH,
    LIFT_SHAFT_WIDTH,
    ONE_WAY_MAX_SPACES,
    ONE_WAY_RAMP_WIDTH,
    ROUTE_STEP,
    TWO_WAY_LANE_OFFSET,
    TWO_WAY_RAMP_WIDTH,
    Access,
    CarLift,
    Flight,
    Platform,
    Route,
    Segment,
    arc_extents,
    find_route,
    follow_flight,
    is_level,
    level_altitude,
    ramp_profile,
)
from housing_components.building import Building
from housing_components.envelope import BuildableEnvelope
from housing_components.issues import DesignIssue
from housing_components.options import LIFECYCLE_YEARS, DesignOption, dominates, pareto_front
from housing_components.program import Program
from housing_components.shapes import Rectangle, StreetFrame, bounding, difference, merged
from housing_components.vehicle import LARGE_SEDAN, Vehicle, sample

WALL_THICKNESS = 0.3
SPACE_WIDTH = 2.5
SPACE_LENGTH = 5.0
ADAPTED_SPACE_WIDTH = 3.3
AISLE_WIDTH = 5.5
# Slots taken by the core in the basement: stair, lift and airlock in 5.00 m x 5.00 m
CORE_SLOTS = 2
MAX_LEVELS = 3
DEPTH_STEP = SPACE_WIDTH
# Distance from which the cars come straight from the street, and spacing of the places tried along the aisles
STREET_APPROACH = 8.0
AISLE_GOAL_SPACING = 2.0
# Margin of the areas sized from the swept radii of the vehicle
SWEPT_MARGIN = 0.2
# Depth of the forecourt of a car lift, where a car waits off the street
LIFT_FORECOURT = 6.0
# Cellars in a slot, side by side across it, opening on the aisle
CELLARS_PER_SLOT = 2
# Shares of the slots beyond the spaces of the PLU: the spaces of the market target first, or the cellars first
SPACES_FIRST, CELLARS_FIRST = "spaces first", "cellars first"
# Plans of the floors in 3D: plane faces half transparent
PLAN_OPACITY = 0.5
PLAN_COLORS = {
    "floor": (0.70, 0.70, 0.72),
    "entrance": (0.35, 0.35, 0.38),
    "aisle": (0.50, 0.50, 0.53),
    "core": (0.75, 0.30, 0.25),
    "space": (0.95, 0.95, 0.90),
    "adapted space": (0.25, 0.45, 0.85),
    "cellar": (0.80, 0.62, 0.40),
}
# Kinds of access, in the order of the options
STRAIGHT, HALF_LEVEL, CURVED, LIFT = "straight ramp", "half-level ramp", "curved ramp", "car lift"
ACCESS_KINDS = (STRAIGHT, HALF_LEVEL, CURVED, LIFT)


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


def row_of_slots(start: float, end: float, low: float, along_u: bool, obstacles: list) -> list[Rectangle]:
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


def straight_flight(start: tuple[float, float, float], profile, width: float, two_way: bool = False) -> Flight:
    """Straight flight from its top pose, along u or v."""
    length = profile[-1][0] - profile[0][0]
    return Flight([Segment(start, "S", length, inner=0.5 * width, outer=0.5 * width)], profile, two_way)


def lowered(flight: Flight, levels: int) -> Flight:
    """Flight under another one, a number of levels lower."""
    profile = [(s, z - levels * LEVEL_HEIGHT) for s, z in flight.profile]
    return Flight(flight.segments, profile, flight.two_way)


@dataclass
class CarParkLayout:
    """
    Layout of a car park in the frame of a street.

    :param variant: kind and place of the access.
    :param frame: frame of the street the access comes from.
    :param basement: rectangle of the basement, alike on all its levels.
    :param access: ramps or car lift, and entrance at the ground floor.
    :param aisle: aisle of the spaces.
    :param core: core (stair, lift and airlock), on all levels.
    :param level_spaces: spaces of each level, (rectangle, adapted) pairs, from the first level down.
    :param level_cellars: cellars of each level, from the first level down.
    :param priority: whether the slots beyond the spaces of the PLU go to the spaces of the market target first, or
        to the cellars first.
    :param routes: forward paths of the vehicle, down and up, from the street to the aisles.
    :param issues: issues of the layout.
    """

    variant: str
    frame: StreetFrame
    basement: Rectangle
    access: Access
    aisle: Rectangle
    core: Rectangle | None = None
    level_spaces: list[list[tuple[Rectangle, bool]]] = field(default_factory=list)
    level_cellars: list[list[Rectangle]] = field(default_factory=list)
    priority: str = SPACES_FIRST
    routes: list[Route] = field(default_factory=list)
    issues: list[DesignIssue] = field(default_factory=list)
    # Slots of the rows of each level and places of the core at the dead ends of the aisle, before the routes
    level_rows: list[list[list[Rectangle]]] = field(default_factory=list, repr=False)
    dead_ends: list[tuple[Rectangle, Rectangle]] = field(default_factory=list, repr=False)
    target: design3d.Point2D | None = field(default=None, repr=False)
    evaluated: bool = field(default=False, repr=False)
    # Free slots and dead ends once the routes are known, and the issues of the routes, to share the slots again
    free_slots: tuple | None = field(default=None, repr=False)

    @property
    def kind(self) -> str:
        """Kind of access."""
        return self.access.kind

    @property
    def levels(self) -> int:
        """Number of levels."""
        return len(self.level_rows)

    @property
    def upper_bound(self) -> int:
        """Most spaces the layout can hold, before the core and the routes take their slots."""
        return sum(len(row) for rows in self.level_rows for row in rows)

    @property
    def capacity(self) -> int:
        """Spaces of the car park, once evaluated."""
        return sum(len(spaces) for spaces in self.level_spaces)

    @property
    def name(self) -> str:
        """Name of the layout: its variant, and the share of its slots."""
        return f"{self.variant}, {self.priority}"

    @property
    def cellars(self) -> int:
        """Cellars of the car park, once evaluated."""
        return sum(len(cellars) for cellars in self.level_cellars)

    @property
    def adapted_spaces(self) -> int:
        """Spaces adapted to the disabled."""
        return sum(1 for spaces in self.level_spaces for _, adapted in spaces if adapted)

    @property
    def max_slope(self) -> float:
        """Largest slope of the ramps."""
        return max((flight.max_slope for flight in self.access.flights), default=0.0)

    @property
    def feasible(self) -> bool:
        """Whether the layout has no blocking issue."""
        return not any(issue.blocking for issue in self.issues)

    @property
    def excavated_area(self) -> float:
        """Area of the basement, all levels."""
        return self.basement.area * self.levels

    @property
    def ground_area(self) -> float:
        """Area of the ground floor taken by the access."""
        return self.access.ground_area()

    def ground_obstacles(self) -> list:
        """Shapes of the ground floor taken by the access: the entrance, the ramps under its slab, the lift shaft."""
        shapes = list(self.access.blocked(0.0))
        if self.access.entrance is not None:
            shapes.append(self.access.entrance)
        if self.access.lift is not None:
            shapes.append(self.access.lift.shaft)
        return shapes

    def core_surroundings(self) -> tuple[Rectangle, Rectangle, list]:
        """Basement, aisle, and shapes that the door of the core must leave free: ramps, spaces and cellars."""
        shapes = [space for spaces in self.level_spaces for space, _ in spaces]
        shapes += [cellar for cellars in self.level_cellars for cellar in cellars]
        for level in range(1, self.levels + 1):
            shapes += self.access.blocked(level_altitude(level))
        return self.basement, self.aisle, shapes

    def costs(self) -> tuple[float, float]:
        """Costs of construction and of operation per year of the car park."""
        access = self.access
        construction = costs.GATE_COST
        yearly = costs.GATE_MAINTENANCE + costs.BASEMENT_OPERATION * self.excavated_area
        for level in range(self.levels):
            construction += self.basement.area * costs.BASEMENT_COST * (1.0 + costs.DEEPER_LEVEL_EXTRA) ** level
        for flight in access.flights:
            unit = costs.CURVED_RAMP_COST if flight.curved else costs.STRAIGHT_RAMP_COST
            construction += unit * sum(shape.area for shape in flight.footprint())
        construction += costs.LANDING_COST * sum(platform.rectangle.area for platform in access.platforms)
        construction += costs.CELLAR_COST * self.cellars
        if access.entrance is not None:
            construction += costs.ENTRANCE_COST * access.entrance.area
        if access.flights and not access.two_way:
            construction += costs.TRAFFIC_LIGHTS_COST
        if access.lift is not None:
            construction += costs.CAR_LIFT_COST + costs.CAR_LIFT_STOP_COST * max(0, access.lift.stops - 2)
            yearly += costs.CAR_LIFT_MAINTENANCE
        return construction, yearly

    def access_time(self, routes: bool = True) -> float:
        """
        Mean time to reach the aisle of a level from the street: driving the flights down to it and, if evaluated,
        the routes from the street and between the flights; or the car lift.
        """
        times = []
        for level in range(1, self.levels + 1):
            altitude = level_altitude(level)
            if self.access.lift is not None:
                distance = 0.0
                time = self.access.lift.travel_time(level)
            else:
                distance = sum(flight.length for flight in self.access.flights if flight.top > altitude - 1e-6)
                time = 0.0
            if routes:
                distance += sum(
                    route.length
                    for route in self.routes
                    if route.feasible
                    and route.name.endswith(", down")
                    and route.altitude > altitude - 1e-6
                    and ("aisle" not in route.name or abs(route.altitude - altitude) < 1e-6)
                )
            times.append(time + distance / DRIVING_SPEED)
        return sum(times) / len(times)

    def option(self) -> DesignOption:
        """Option of the car park proposed to the global optimizer."""
        construction, yearly = self.costs()
        return DesignOption(
            "car park",
            f"{self.kind}, {self.name}",
            construction,
            yearly,
            {
                "spaces": self.capacity,
                "adapted spaces": self.adapted_spaces,
                "cellars": self.cellars,
                "levels": self.levels,
                "ground floor area taken": self.ground_area,
                "access time": self.access_time(),
            },
            self,
            [issue for issue in self.issues if not issue.blocking],
        )

    def report(self, vehicle: Vehicle = LARGE_SEDAN) -> list[str]:
        """Report of the car park."""
        construction, yearly = self.costs()
        access = self.access
        if access.lift is not None:
            access_line = f"{self.kind} {self.variant} from {self.frame.side.street.name}: {access.lift.stops} stops"
        else:
            access_line = (
                f"{self.kind} {self.variant} from {self.frame.side.street.name}: "
                f"{TWO_WAY_RAMP_WIDTH if access.two_way else ONE_WAY_RAMP_WIDTH:g} m wide, "
                f"{len(access.flights)} flight(s) of {sum(f.length for f in access.flights):.1f} m, "
                f"{self.max_slope:.0%} at most"
            )
        lines = [
            f"car park: {self.levels} level(s) of {self.basement.area:.0f} m2 "
            f"({self.basement.u_max - self.basement.u_min:.1f} m x {self.basement.v_max - self.basement.v_min:.1f} m),"
            f" {self.capacity} spaces ("
            + " + ".join(str(len(spaces)) for spaces in self.level_spaces)
            + f") of which {self.adapted_spaces} adapted, {self.cellars} cellars ("
            + " + ".join(str(len(cellars)) for cellars in self.level_cellars)
            + ")",
            access_line,
            f"cost {construction / 1000:.0f} k€ ({construction / max(self.capacity, 1) / 1000:.1f} k€ per space) and "
            f"{yearly / 1000:.1f} k€ per year, {self.ground_area:.0f} m2 of ground floor taken, "
            f"{self.access_time():.0f} s to the spaces",
            f"forward routes of a {vehicle.name} (turning circle {vehicle.turning_circle:g} m): "
            + "; ".join(
                f"{route.name} {route.word} {route.length:.1f} m" if route.feasible else f"{route.name} blocked"
                for route in self.routes
            ),
        ]
        lines.extend(f"  {issue}" for issue in self.issues)
        return lines

    def volumes(self, with_core: bool = True) -> list:
        """
        Model of the car park: the slabs of its access, its core, and the plans of its floors as plane faces half
        transparent, the ground floor taken by the access and, on each level, the floor around the flights, the aisle,
        the spaces and the cellars.

        :param with_core: whether to show its core, as a block; the cores of the building show it with its stair.
        """
        access_solids = self.access.solids(self.frame, self.levels)
        solids = [Assembly(access_solids, [design3d.OXYZ] * len(access_solids), name=self.kind.capitalize())]

        ground = []
        taken = self.access.blocked(0.0)
        if self.access.entrance is not None:
            taken = taken + [self.access.entrance]
            ground.append(self._plan(0.0, [self.access.entrance], PLAN_COLORS["entrance"], "Entrance"))
        ground.append(self._plan(0.0, [self.basement], PLAN_COLORS["floor"], "Ground floor slab", taken))
        solids.append(Assembly(ground, [design3d.OXYZ] * len(ground), name="Ground floor"))

        for level, spaces in enumerate(self.level_spaces, start=1):
            altitude = level_altitude(level)
            blocked = self.access.blocked(altitude)
            core = [self.core] if self.core is not None else []
            cellars = self.level_cellars[level - 1] if level <= len(self.level_cellars) else []
            taken = blocked + [self.aisle] + core + [space for space, _ in spaces] + cellars
            faces = [
                self._plan(altitude, [self.basement], PLAN_COLORS["floor"], "Floor", taken),
                self._plan(altitude, [self.aisle], PLAN_COLORS["aisle"], "Aisle", blocked + core),
            ]
            if core and with_core:
                faces.append(
                    p3d.ExtrudedProfile(
                        self.frame.frame3d(altitude),
                        self.core.polygon(),
                        [],
                        LEVEL_HEIGHT,
                        color=PLAN_COLORS["core"],
                        name="Core",
                    )
                )
            for index, cellar in enumerate(cellars, start=1):
                faces.append(
                    self._plan(altitude, [cellar.shrunk(0.05)], PLAN_COLORS["cellar"], f"Cellar -{level}.{index}")
                )
            for index, (space, adapted) in enumerate(spaces, start=1):
                color = PLAN_COLORS["adapted space" if adapted else "space"]
                faces.append(self._plan(altitude, [space.shrunk(0.06)], color, f"Space -{level}.{index}"))
            solids.append(Assembly(faces, [design3d.OXYZ] * len(faces), name=f"Level -{level}"))
        return solids

    def _plan(self, altitude: float, shapes: list, color: tuple, name: str, obstacles: list = ()) -> OpenShell3D:
        """Plane faces, half transparent, of shapes less obstacles on a floor."""
        plane = Plane3D(self.frame.frame3d(altitude))

        def polygon(points) -> d3dw.ClosedPolygon2D:
            return d3dw.ClosedPolygon2D([design3d.Point2D(u, v) for u, v in points])

        pieces = [piece for shape in shapes for piece in difference(shape, list(obstacles))]
        faces = [
            PlaneFace3D(plane, Surface2D(polygon(outer), [polygon(hole) for hole in holes]))
            for outer, holes in merged(pieces)
        ]
        return OpenShell3D(faces, color=color, alpha=PLAN_OPACITY, name=name)

    def plot(self, ax, vehicle: Vehicle = LARGE_SEDAN, title: bool = False):
        """
        Plan of the level -1 of the car park on the plan of the site, with the routes of the vehicle to it and on it:
        the path of the middle of its rear axle, and its body every 2 m.
        """

        def to_site(u: float, v: float) -> design3d.Point2D:
            return self.frame.to_site(design3d.Point2D(u, v))

        def draw(shape, **kwargs):
            points = [self.frame.to_site(point) for point in shape.outline()]
            ax.fill([point.x for point in points], [point.y for point in points], **kwargs)

        draw(self.basement, color="0.55", alpha=0.3, zorder=5)
        access = self.access
        if access.entrance is not None:
            draw(access.entrance, color="0.3", alpha=0.25, zorder=6)
        for flight in access.flights:
            for shape in flight.footprint():
                draw(shape, color="0.3", alpha=0.35, zorder=6)
        for platform in access.platforms:
            draw(platform.rectangle, color="0.3", alpha=0.35, zorder=6)
        if access.lift is not None:
            draw(access.lift.shaft, color="tab:orange", zorder=7)
        if self.core is not None:
            draw(self.core, color="tab:red", zorder=7)
        for cellar in self.level_cellars[0] if self.level_cellars else []:
            draw(cellar.shrunk(0.05), color="tan", ec="0.2", lw=0.3, zorder=7)
        for space, adapted in self.level_spaces[0] if self.level_spaces else []:
            draw(space.shrunk(0.08), color="tab:blue" if adapted else "white", ec="0.2", lw=0.4, zorder=7)
        for route in self.routes:
            if not route.feasible or route.altitude < level_altitude(1) - 1e-6:
                continue
            points = [to_site(u, v) for u, v, _ in route.poses]
            ax.plot([point.x for point in points], [point.y for point in points], color="tab:purple", lw=0.8, zorder=8)
            for outline in vehicle.outline(route.poses[:: int(2.0 / ROUTE_STEP)], spacing=10.0):
                corners = [to_site(u, v) for u, v in outline[[0, 1, 3, 2, 0]]]
                ax.plot(
                    [point.x for point in corners],
                    [point.y for point in corners],
                    color="tab:purple",
                    lw=0.3,
                    alpha=0.5,
                    zorder=8,
                )
        if title:
            construction, _ = self.costs()
            ax.set_title(
                f"{self.kind}: {self.levels} level(s), {self.capacity} spaces, {self.cellars} cellars, "
                f"{construction / 1000:.0f} k€",
                fontsize=8,
            )


class CarParkDesigner:
    """
    Designs the car park of a program on a plot: tries the kinds of access on each street, at each end of the
    frontage, on basements of each depth and on one or more levels, and proposes the layouts of each kind that no
    other one beats (the options). The layouts are evaluated (routes of the vehicle, core, spaces) lazily, from the
    cheapest, as long as they may join the options.

    :param envelope: buildable envelope of the plot.
    :param program: dwellings of the building.
    :param floor_area: floor area of the building.
    :param vehicle: vehicle the car park must serve.
    """

    def __init__(
        self, envelope: BuildableEnvelope, program: Program, floor_area: float, vehicle: Vehicle = LARGE_SEDAN
    ):
        self.envelope = envelope
        self.site = envelope.site
        self.zone = envelope.zone
        self.program = program
        self.vehicle = vehicle
        self.required_spaces, self.market_spaces, self.adapted_spaces = program.parking_spaces(self.zone, floor_area)
        self.spaces = max(self.required_spaces, self.market_spaces)
        self.cellars = program.cellars
        self.max_basement_area = self.site.area - envelope.open_ground_area
        slope = self.zone.ramp_max_slope
        # From the street with the flat landing of the PLU, from the ground floor or a level, and half a level
        self.street_profile = ramp_profile(LEVEL_HEIGHT, self.zone.ramp_flat_length, slope)
        self.level_profile = ramp_profile(LEVEL_HEIGHT, 0.0, slope)
        self.half_profile = ramp_profile(0.5 * LEVEL_HEIGHT, 0.0, slope)
        self.curved_profile = ramp_profile(LEVEL_HEIGHT, 0.0, min(slope, CURVED_MAX_SLOPE))
        # The core goes up to the top floor of the tallest part of the building
        building = Building(envelope)
        tallest = max(part.envelope_part.levels for part in building.parts)
        self._building = [
            polygon
            for part in building.parts
            if part.envelope_part.levels == tallest
            for polygon in (part.top_polygons or part.polygons)
        ]
        self._under_building = {}
        self._options = None
        self.layouts = self._layouts() if self.spaces else []

    # Layouts

    def _layouts(self) -> list[CarParkLayout]:
        """Layouts of all the kinds of access, on one or more levels, not evaluated."""
        layouts = []
        vehicle = self.vehicle
        radius = vehicle.radius
        target_polygon = max(self._building, key=lambda polygon: polygon.area())
        # The axis of a ramp along the street, for the quarter turn from the street, its outer corner at the wall
        street_lane = vehicle.outer_radius + CLEARANCE - radius
        for side in self.envelope.street_sides:
            frame = StreetFrame(side)
            plot = d3dw.ClosedPolygon2D([frame.local(point) for point in self.envelope.free_plot.points])
            target = frame.local(target_polygon.center_of_mass())

            def add(layout):
                if layout is not None:
                    layout.target = target
                    layouts.append(layout)

            for width in (ONE_WAY_RAMP_WIDTH, TWO_WAY_RAMP_WIDTH):
                # Perpendicular straight ramps, scissor ramps beside the first one or a U-turn away
                depth = self.street_profile[-1][0] + 2 * SPACE_WIDTH
                for basement in basement_rectangles(plot, self.max_basement_area, depth, AISLE_WIDTH + SPACE_LENGTH):
                    for place in ("start", "middle", "end"):
                        for levels in range(1, MAX_LEVELS + 1):
                            offsets = [None] if levels == 1 else [s * o for o in (width, 2 * radius) for s in (1, -1)]
                            for offset in offsets:
                                add(self._perpendicular(frame, basement, width, place, levels, offset))
                # Parallel straight ramps, the aisle behind the ramp or a U-turn away; scissor or stacked ramps
                for lane in (street_lane, radius, radius + SPACE_WIDTH):
                    for aisle_lane in (lane + 0.5 * width + 0.5 * AISLE_WIDTH, lane + 2.0 * radius):
                        for levels in range(1, MAX_LEVELS + 1):
                            offsets = (
                                [None]
                                if levels == 1
                                else [0.0] + [s * o for o in (width, 2.0 * radius) for s in (1, -1)]
                            )
                            for offset in offsets:
                                for basement in self._basements(plot, aisle_lane + 0.5 * AISLE_WIDTH):
                                    for place in ("start", "end"):
                                        add(
                                            self._parallel(
                                                frame, basement, width, place, levels, lane, aisle_lane, offset
                                            )
                                        )
            # Half-level ramps and curved ramps, one way, the cars turning around on the landings or on the ramp
            for levels in range(1, MAX_LEVELS + 1):
                aisle_lane = street_lane + 4.0 * radius
                for basement in self._basements(plot, aisle_lane + 0.5 * AISLE_WIDTH):
                    for place in ("start", "end"):
                        add(self._half_level(frame, basement, place, levels, street_lane))
                for curve_radius in (radius + 0.5, radius + 2.5):
                    aisle_lane = street_lane + 2.0 * curve_radius
                    for basement in self._basements(plot, aisle_lane + 0.5 * AISLE_WIDTH):
                        for place in ("start", "end"):
                            add(self._curved(frame, basement, place, levels, street_lane, curve_radius))
            # Car lifts, the aisle along the lift or along the street behind it
            depth = LIFT_FORECOURT + LIFT_SHAFT_LENGTH + AISLE_WIDTH
            for basement in basement_rectangles(plot, self.max_basement_area, depth, LIFT_SHAFT_WIDTH + SPACE_LENGTH):
                for place in ("start", "middle", "end"):
                    for along_lift in (True, False):
                        for levels in range(1, MAX_LEVELS + 1):
                            add(self._lift(frame, basement, place, levels, along_lift))
        return layouts

    def _basements(self, plot, front: float) -> list[Rectangle]:
        """Basements reaching the front of an aisle along the street, or a row of slots further."""
        found = []
        for depth in (front, front + SPACE_LENGTH):
            found.extend(basement_rectangles(plot, self.max_basement_area, depth, depth)[:2])
        return found

    def _rows_along_u(self, layout: CarParkLayout) -> list[list[list[Rectangle]]]:
        """Rows of slots of each level on both sides of an aisle along the street."""
        aisle, basement = layout.aisle, layout.basement
        rows = []
        for level in range(1, layout.levels + 1):
            obstacles = layout.access.blocked(level_altitude(level))
            rows.append(
                [
                    row_of_slots(basement.u_min, basement.u_max, low, True, obstacles)
                    for low in (aisle.v_max, aisle.v_min - SPACE_LENGTH)
                    if basement.v_min - 1e-6 <= low and low + SPACE_LENGTH <= basement.v_max + 1e-6
                ]
            )
        return rows

    def _rows_along_v(self, layout: CarParkLayout) -> list[list[list[Rectangle]]]:
        """Rows of slots of each level on both sides of an aisle going into the plot."""
        aisle, basement = layout.aisle, layout.basement
        rows = []
        for level in range(1, layout.levels + 1):
            obstacles = layout.access.blocked(level_altitude(level))
            rows.append(
                [
                    row_of_slots(aisle.v_min, aisle.v_max, low, False, obstacles)
                    for low in (aisle.u_max, aisle.u_min - SPACE_LENGTH)
                    if basement.u_min - 1e-6 <= low and low + SPACE_LENGTH <= basement.u_max + 1e-6
                ]
            )
        return rows

    @staticmethod
    def _dead_ends_along_u(aisle: Rectangle, ends: tuple[bool, bool]) -> list[tuple[Rectangle, Rectangle]]:
        """Places of the core at the ends of an aisle along the street, (start, end), with their shadows."""
        found = []
        if ends[0]:
            dead_end = Rectangle(aisle.u_min, aisle.u_min + CORE_SLOTS * SPACE_WIDTH, aisle.v_min, aisle.v_max)
            found.append((dead_end, Rectangle(dead_end.u_min, dead_end.u_max, -math.inf, math.inf)))
        if ends[1]:
            dead_end = Rectangle(aisle.u_max - CORE_SLOTS * SPACE_WIDTH, aisle.u_max, aisle.v_min, aisle.v_max)
            found.append((dead_end, Rectangle(dead_end.u_min, dead_end.u_max, -math.inf, math.inf)))
        return found

    @staticmethod
    def _dead_end_along_v(aisle: Rectangle) -> list[tuple[Rectangle, Rectangle]]:
        """Place of the core at the back end of an aisle going into the plot, with its shadow."""
        dead_end = Rectangle(aisle.u_min, aisle.u_max, aisle.v_max - CORE_SLOTS * SPACE_WIDTH, aisle.v_max)
        return [(dead_end, Rectangle(-math.inf, math.inf, dead_end.v_min, dead_end.v_max))]

    def _lower_flights(self, first: Flight, levels: int, offset: float) -> list[Flight]:
        """
        Straight flights to the lower levels. Scissor flights, between the bottom of the first flight and a length
        before it, alternately at an offset across, going back, and in the strip of the first flight, going forward.
        Or, for an offset of zero, stacked under the first flight and going the same way: the cars loop around the
        aisle on each level, turning around at both ends.
        """
        width = first.segments[0].inner * 2.0
        top_u, top_v, heading = first.axis_pose(0.0)
        bottom_u, bottom_v, _ = first.axis_pose(first.length)
        length = self.level_profile[-1][0]
        normal = (-math.sin(heading), math.cos(heading))
        flights = []
        for level in range(1, levels):
            profile = [(s, z - level * LEVEL_HEIGHT) for s, z in self.level_profile]
            if offset == 0.0:
                start = (top_u, top_v, heading)
            elif level % 2 == 1:
                start = (bottom_u + offset * normal[0], bottom_v + offset * normal[1], heading + math.pi)
            else:
                start = (bottom_u - length * math.cos(heading), bottom_v - length * math.sin(heading), heading)
            flights.append(straight_flight(start, profile, width, first.two_way))
        return flights

    def _perpendicular(self, frame, basement: Rectangle, width: float, place: str, levels: int, offset):
        """Straight ramp perpendicular to the street, continued by the aisle, the rows of spaces on its sides."""
        if place == "start":
            center = basement.u_min + 0.5 * AISLE_WIDTH
            ramp_axis = basement.u_min + 0.5 * width
        elif place == "end":
            center = basement.u_max - 0.5 * AISLE_WIDTH
            ramp_axis = basement.u_max - 0.5 * width
        else:
            if basement.u_max - basement.u_min < AISLE_WIDTH + 2 * SPACE_LENGTH:
                return None
            center = ramp_axis = 0.5 * (basement.u_min + basement.u_max)
        two_way = width > TWO_WAY_RAMP_WIDTH - 1e-6
        first = straight_flight((ramp_axis, basement.v_min, 0.5 * math.pi), self.street_profile, width, two_way)
        flights = [first] + (self._lower_flights(first, levels, offset) if levels > 1 else [])
        if not all(basement.contains(flight.bounds) for flight in flights):
            return None
        end = basement.v_min + first.length
        aisle = Rectangle(center - 0.5 * AISLE_WIDTH, center + 0.5 * AISLE_WIDTH, end, basement.v_max)
        variant = f"perpendicular to the street ({place} of the frontage)"
        layout = CarParkLayout(variant, frame, basement, Access(STRAIGHT, flights), aisle)
        layout.level_rows = [[] for _ in range(levels)]
        layout.level_rows = self._rows_along_v(layout)
        layout.dead_ends = self._dead_end_along_v(aisle)
        return layout

    def _entrance(self, basement: Rectangle, place: str, lane: float, width: float):
        """
        Entrance at the ground floor where the cars turn from the street to a ramp along the street, and the top
        pose of the axis of the ramp; or None if the basement cannot hold it.
        """
        back, depth, flare = self._entrance_extent(width)
        forward = place == "start"
        sign = 1.0 if forward else -1.0
        u_entry = basement.u_min if forward else basement.u_max
        v_lane = basement.v_min + lane
        u_ramp = u_entry + sign * back
        u_flare = u_ramp + sign * flare
        entrance = Rectangle(
            min(u_entry, u_flare), max(u_entry, u_flare), basement.v_min, max(v_lane + 0.5 * width, v_lane + depth)
        )
        if not basement.contains(entrance):
            return None
        return entrance, (u_ramp, v_lane, 0.0 if forward else math.pi)

    def _parallel(
        self, frame, basement: Rectangle, width: float, place: str, levels: int, lane: float, aisle_lane: float, offset
    ):
        """
        Entrance at the ground floor where the cars turn from the street, straight ramp along the street, aisle
        parallel to the street behind it; the lower flights at an offset behind the first one, or stacked under it.

        :param lane: distance of the axis of the first ramp to the street wall.
        :param aisle_lane: distance of the axis of the aisle to the street wall.
        """
        found = self._entrance(basement, place, lane, width)
        if found is None:
            return None
        entrance, top = found
        two_way = width > TWO_WAY_RAMP_WIDTH - 1e-6
        first = straight_flight(top, self.level_profile, width, two_way)
        flights = [first] + (self._lower_flights(first, levels, offset) if levels > 1 else [])
        if not all(basement.contains(flight.bounds) for flight in flights):
            return None
        v0 = basement.v_min
        aisle = Rectangle(
            basement.u_min, basement.u_max, v0 + aisle_lane - 0.5 * AISLE_WIDTH, v0 + aisle_lane + 0.5 * AISLE_WIDTH
        )
        if aisle.v_max > basement.v_max + 1e-6 or any(flight.bounds.overlaps(aisle) for flight in flights):
            return None
        scheme = "" if levels == 1 else ", stacked flights" if offset == 0.0 else ", scissor flights"
        variant = f"parallel to the street ({place} of the frontage{scheme})"
        layout = CarParkLayout(variant, frame, basement, Access(STRAIGHT, flights, entrance=entrance), aisle)
        layout.level_rows = [[] for _ in range(levels)]
        layout.level_rows = self._rows_along_u(layout)
        layout.dead_ends = self._dead_ends_along_u(aisle, (place == "end", place == "start"))
        return layout

    def _half_level(self, frame, basement: Rectangle, place: str, levels: int, lane: float):
        """
        Entrance at the ground floor, then flights of half a level along the street: the first one going away from
        the entrance down to a landing where the cars turn around, the second one coming back a U-turn behind it, down
        to the level; the lower levels by the same flights stacked under them. The aisle is a U-turn behind.
        """
        width = ONE_WAY_RAMP_WIDTH
        found = self._entrance(basement, place, lane, width)
        if found is None:
            return None
        entrance, (u_ramp, v_lane, heading) = found
        radius = self.vehicle.radius
        sign = math.cos(heading)
        length = self.half_profile[-1][0]
        u_turn = u_ramp + sign * length
        v_back = v_lane + 2.0 * radius
        landing_length = self.vehicle.outer_radius + CLEARANCE + SWEPT_MARGIN
        landing_top = max(v_back + 0.5 * width, v_lane + radius + self.vehicle.outer_radius + CLEARANCE + SWEPT_MARGIN)
        # The landing runs back over the ends of the flights, where the cars start and end their U-turn and their
        # rear swings out; the cars drive on it at the clearance from its walls, and from the flights onto it
        joint = 0.5 * self.vehicle.length
        start, end = u_turn - sign * joint, u_turn + sign * landing_length
        landing = Rectangle(min(start, end), max(start, end), basement.v_min, landing_top)
        floor = landing.shrunk(CLEARANCE)
        if sign > 0.0:
            floor = Rectangle(landing.u_min - joint, floor.u_max, floor.v_min, floor.v_max)
        else:
            floor = Rectangle(floor.u_min, landing.u_max + joint, floor.v_min, floor.v_max)
        flights, platforms = [], []
        for level in range(levels):
            top = level_altitude(level)
            down = [(s, z + top) for s, z in self.half_profile]
            back = [(s, z + top - 0.5 * LEVEL_HEIGHT) for s, z in self.half_profile]
            flights.append(straight_flight((u_ramp, v_lane, heading), down, width))
            platforms.append(Platform(landing, top - 0.5 * LEVEL_HEIGHT, floor))
            flights.append(straight_flight((u_turn, v_back, heading + math.pi), back, width))
        if not basement.contains(landing) or not all(basement.contains(flight.bounds) for flight in flights):
            return None
        v0 = basement.v_min
        aisle_lane = v_back + 2.0 * radius
        aisle = Rectangle(
            basement.u_min, basement.u_max, aisle_lane - 0.5 * AISLE_WIDTH, aisle_lane + 0.5 * AISLE_WIDTH
        )
        if aisle.v_max > basement.v_max + 1e-6 or aisle.v_min < v0:
            return None
        access = Access(HALF_LEVEL, flights, platforms, entrance=entrance)
        layout = CarParkLayout(f"along the street ({place} of the frontage)", frame, basement, access, aisle)
        layout.level_rows = [[] for _ in range(levels)]
        layout.level_rows = self._rows_along_u(layout)
        layout.dead_ends = self._dead_ends_along_u(aisle, (True, True))
        return layout

    def _curved(self, frame, basement: Rectangle, place: str, levels: int, lane: float, curve_radius: float):
        """
        Entrance at the ground floor, then a ramp along the street turning around while going down, to the aisle a
        U-turn behind it; the lower levels by the same ramp stacked under it, the cars looping around the aisle.
        """
        found = self._entrance(basement, place, lane, ONE_WAY_RAMP_WIDTH)
        if found is None:
            return None
        entrance, top = found
        length = self.curved_profile[-1][0]
        straight = length - math.pi * curve_radius
        if straight < 0.0:
            return None
        turn = "L" if math.cos(top[2]) > 0.0 else "R"
        inner, outer = arc_extents(self.vehicle, curve_radius)
        left, right = (inner, outer) if turn == "L" else (outer, inner)
        first_straight = Segment(top, "S", straight, inner=right, outer=left)
        arc = Segment(first_straight.pose(straight), turn, math.pi * curve_radius, curve_radius, inner, outer)
        first = Flight([first_straight, arc], self.curved_profile)
        flights = [first] + [lowered(first, level) for level in range(1, levels)]
        if not basement.contains(first.bounds):
            return None
        aisle_lane = top[1] + 2.0 * curve_radius
        aisle = Rectangle(
            basement.u_min, basement.u_max, aisle_lane - 0.5 * AISLE_WIDTH, aisle_lane + 0.5 * AISLE_WIDTH
        )
        if aisle.v_max > basement.v_max + 1e-6:
            return None
        variant = f"along the street, radius {curve_radius:.1f} m ({place} of the frontage)"
        layout = CarParkLayout(variant, frame, basement, Access(CURVED, flights, entrance=entrance), aisle)
        layout.level_rows = [[] for _ in range(levels)]
        layout.level_rows = self._rows_along_u(layout)
        layout.dead_ends = self._dead_ends_along_u(aisle, (True, True))
        return layout

    def _lift(self, frame, basement: Rectangle, place: str, levels: int, along_lift: bool):
        """
        Car lift behind a forecourt where a car waits off the street, the aisle going on along the lift or along the
        street behind it.
        """
        half = 0.5 * LIFT_SHAFT_WIDTH
        if place == "start":
            axis = basement.u_min + half
        elif place == "end":
            axis = basement.u_max - half
        else:
            axis = 0.5 * (basement.u_min + basement.u_max)
        v0 = basement.v_min
        shaft = Rectangle(axis - half, axis + half, v0 + LIFT_FORECOURT, v0 + LIFT_FORECOURT + LIFT_SHAFT_LENGTH)
        forecourt = Rectangle(axis - half, axis + half, v0, shaft.v_min)
        if along_lift:
            if place == "start":
                center = basement.u_min + 0.5 * AISLE_WIDTH
            elif place == "end":
                center = basement.u_max - 0.5 * AISLE_WIDTH
            else:
                center = axis
            aisle = Rectangle(center - 0.5 * AISLE_WIDTH, center + 0.5 * AISLE_WIDTH, shaft.v_max, basement.v_max)
            if aisle.v_max - aisle.v_min < CORE_SLOTS * SPACE_WIDTH + SPACE_WIDTH:
                return None
        else:
            aisle = Rectangle(basement.u_min, basement.u_max, shaft.v_max, shaft.v_max + AISLE_WIDTH)
            if aisle.v_max > basement.v_max + 1e-6:
                return None
        access = Access(LIFT, lift=CarLift(shaft, levels + 1), entrance=forecourt)
        aisle_way = "along the lift" if along_lift else "along the street"
        layout = CarParkLayout(f"{place} of the frontage, aisle {aisle_way}", frame, basement, access, aisle)
        layout.level_rows = [[] for _ in range(levels)]
        if along_lift:
            layout.level_rows = self._rows_along_v(layout)
            layout.dead_ends = self._dead_end_along_v(aisle)
        else:
            layout.level_rows = self._rows_along_u(layout)
            layout.dead_ends = self._dead_ends_along_u(aisle, (True, True))
        return layout

    def _entrance_extent(self, width: float) -> tuple[float, float, float]:
        """
        Room taken at the ground by the quarter turns of the vehicle at the smallest radius, from the street to the
        top of a ramp going along the street and from it to the street, in the frame of the ramp (top of the ramp at
        the origin, the ramp along +u): the room behind the top of the ramp, beyond its axis, and the length over the
        ramp where the body is out of its lane. The clearance to the walls and a margin are added.
        """
        vehicle = self.vehicle
        radius = vehicle.radius
        offset = TWO_WAY_LANE_OFFSET if width > TWO_WAY_RAMP_WIDTH - 1e-6 else 0.0
        straight = vehicle.length / radius
        # Down on the right lane (on the side of the street), up on the left one
        down = sample(
            (-radius, -offset - radius - vehicle.length, 0.5 * math.pi),
            "SRS",
            (straight, 0.5 * math.pi, straight),
            radius,
            ROUTE_STEP,
        )
        up = sample((vehicle.length, offset, math.pi), "SLS", (straight, 0.5 * math.pi, straight), radius, ROUTE_STEP)
        points = vehicle.outline(np.concatenate([down, up])).reshape(-1, 2)
        margin = CLEARANCE + SWEPT_MARGIN
        out_of_lane = points[np.abs(points[:, 1]) > 0.5 * width - CLEARANCE]
        flare = max(0.0, float(out_of_lane[:, 0].max())) if len(out_of_lane) else 0.0
        return -float(points[:, 0].min()) + margin, float(points[:, 1].max()) + margin, flare + margin

    # Routes and evaluation

    def _aisle_poses(self, aisle: Rectangle) -> list[tuple[float, float, float]]:
        """Poses along the axis of an aisle, both ways."""
        if aisle.u_max - aisle.u_min > aisle.v_max - aisle.v_min:
            lane = 0.5 * (aisle.v_min + aisle.v_max)
            places = np.arange(aisle.u_min + 1.0, aisle.u_max - 1.0, AISLE_GOAL_SPACING)
            return [(u, lane, heading) for u in places for heading in (0.0, math.pi)]
        lane = 0.5 * (aisle.u_min + aisle.u_max)
        places = np.arange(aisle.v_min + 1.0, aisle.v_max - 1.0, AISLE_GOAL_SPACING)
        return [(lane, v, heading) for v in places for heading in (0.5 * math.pi, 1.5 * math.pi)]

    def routes(self, layout: CarParkLayout) -> list[Route]:
        """
        Forward routes of the vehicle, down and up: between the street and the access, along the curved flights,
        between the flights (on the levels and on the landings), and between the access and the aisle of each level,
        either way along the aisle.
        """
        if layout.access.lift is not None:
            return self._lift_routes(layout)
        vehicle, basement, access = self.vehicle, layout.basement, layout.access
        flights = access.flights
        v0 = basement.v_min
        first = flights[0]
        # The street, the cars coming straight to the gate and leaving it straight
        street = Rectangle(-math.inf, math.inf, -math.inf, v0 + 0.5)
        allowed = [street, *first.lanes()]
        gates = [first.pose(True)[0], first.pose(True, up=True)[0]]
        if access.entrance is not None:
            entrance = access.entrance
            allowed.append(
                Rectangle(entrance.u_min + CLEARANCE, entrance.u_max - CLEARANCE, v0 - 1.0, entrance.v_max - CLEARANCE)
            )
            # The starts of the quarter turns of the smallest radius, then other places of the gate
            sign = math.cos(first.pose(True)[2])
            gates = [gate - sign * self.vehicle.radius for gate in gates]
            gates += list(np.arange(entrance.u_min + 1.5, entrance.u_max - 1.0, 1.0))
        street_in = [(u, v0 - STREET_APPROACH, 0.5 * math.pi) for u in gates]
        street_out = [(u, v0 - STREET_APPROACH, 1.5 * math.pi) for u in gates]
        routes = [
            find_route("street to ramp, down", 0.0, street_in, [first.pose(True)], allowed, {}, vehicle),
            find_route("ramp to street, up", 0.0, [first.pose(True, up=True)], street_out, allowed, {}, vehicle),
        ]
        for index, flight in enumerate(flights, start=1):
            if flight.curved:
                routes.append(follow_flight(f"curved ramp {index}, down", flight, vehicle))
                routes.append(follow_flight(f"curved ramp {index}, up", flight, vehicle, up=True))
        inner = basement.shrunk(CLEARANCE)
        core = {"core": [layout.core]} if layout.core is not None else {}
        # Between the flights, on the levels and on the landings
        for index, (arriving, leaving) in enumerate(zip(flights, flights[1:]), start=1):
            altitude = arriving.bottom
            if is_level(altitude):
                floor = [inner]
                place = f"level -{round(-altitude / LEVEL_HEIGHT)}"
            else:
                floor = [p.floor for p in access.platforms if abs(p.altitude - altitude) < 1e-6]
                place = f"landing at {altitude:g} m"
            allowed = floor + arriving.lanes() + leaving.lanes()
            forbidden = {"ramps": access.blocked(altitude, vehicle.length), **core}
            routes.append(
                find_route(
                    f"ramp {index} to ramp {index + 1} on the {place}, down",
                    altitude,
                    [arriving.pose(False)],
                    [leaving.pose(True)],
                    allowed,
                    forbidden,
                    vehicle,
                )
            )
            routes.append(
                find_route(
                    f"ramp {index + 1} to ramp {index} on the {place}, up",
                    altitude,
                    [leaving.pose(True, up=True)],
                    [arriving.pose(False, up=True)],
                    allowed,
                    forbidden,
                    vehicle,
                )
            )
        # Between the access and the aisle of each level
        aisle_poses = self._aisle_poses(layout.aisle)
        for level in range(1, layout.levels + 1):
            altitude = level_altitude(level)
            arriving = next(flight for flight in flights if abs(flight.bottom - altitude) < 1e-6)
            leaving = next((flight for flight in flights if abs(flight.top - altitude) < 1e-6), None)
            ramps = access.blocked(altitude, vehicle.length)
            if leaving is not None:
                ramps += leaving.footprint(0.0, vehicle.length)
            forbidden = {"ramps": ramps, **core}
            allowed = [inner, *arriving.lanes()]
            routes.append(
                find_route(
                    f"ramp to aisle of the level -{level}, down",
                    altitude,
                    [arriving.pose(False)],
                    aisle_poses,
                    allowed,
                    forbidden,
                    vehicle,
                )
            )
            routes.append(
                find_route(
                    f"aisle of the level -{level} to ramp, up",
                    altitude,
                    aisle_poses,
                    [arriving.pose(False, up=True)],
                    allowed,
                    forbidden,
                    vehicle,
                )
            )
        return routes

    def _lift_routes(self, layout: CarParkLayout) -> list[Route]:
        """Forward routes of the vehicle between the street and the lift, and between the lift and each aisle."""
        vehicle, basement, access = self.vehicle, layout.basement, layout.access
        lift = access.lift
        v0 = basement.v_min
        cabin = lift.cabin
        cabin_lane = Rectangle(cabin.u_min + CLEARANCE, cabin.u_max - CLEARANCE, cabin.v_min, cabin.v_max)
        forecourt = access.entrance
        street = Rectangle(-math.inf, math.inf, -math.inf, v0 + 0.5)
        allowed = [
            street,
            cabin_lane,
            Rectangle(forecourt.u_min + CLEARANCE, forecourt.u_max - CLEARANCE, v0 - 1.0, forecourt.v_max),
        ]
        axis = lift.shaft.center.x
        routes = [
            find_route(
                "street to lift, down",
                0.0,
                [(axis, v0 - STREET_APPROACH, 0.5 * math.pi)],
                [lift.pose(vehicle, True)],
                allowed,
                {},
                vehicle,
            ),
            find_route(
                "lift to street, up",
                0.0,
                [lift.pose(vehicle, False)],
                [(axis, v0 - STREET_APPROACH, 1.5 * math.pi)],
                allowed,
                {},
                vehicle,
            ),
        ]
        core = {"core": [layout.core]} if layout.core is not None else {}
        aisle_poses = self._aisle_poses(layout.aisle)
        allowed = [basement.shrunk(CLEARANCE), cabin_lane]
        forbidden = {"lift": lift.walls, **core}
        for level in range(1, layout.levels + 1):
            altitude = level_altitude(level)
            routes.append(
                find_route(
                    f"lift to aisle of the level -{level}, down",
                    altitude,
                    [lift.pose(vehicle, True)],
                    aisle_poses,
                    allowed,
                    forbidden,
                    vehicle,
                )
            )
            routes.append(
                find_route(
                    f"aisle of the level -{level} to lift, up",
                    altitude,
                    aisle_poses,
                    [lift.pose(vehicle, False)],
                    allowed,
                    forbidden,
                    vehicle,
                )
            )
        return routes

    def evaluate(self, layout: CarParkLayout) -> CarParkLayout:
        """
        Evaluates a layout: its routes, which leave free the slots they cross, then its core, adapted spaces and
        spaces.
        """
        if layout.evaluated:
            return layout
        layout.evaluated = True
        layout.routes = self.routes(layout)
        for route in layout.routes:
            if not route.feasible:
                layout.issues.append(
                    DesignIssue(
                        layout.kind,
                        f"no forward route of the {self.vehicle.name} from {route.name.split(',')[0]} "
                        f"(blocked by {route.blocked_by})",
                    )
                )
        if not layout.feasible:
            return layout

        def swept(routes) -> np.ndarray:
            points = [self.vehicle.outline(route.poses).reshape(-1, 2) for route in routes if route.feasible]
            return np.concatenate(points) if points else np.zeros((0, 2))

        # The slots on the routes are left free, as turning areas
        level_rows = []
        for level, rows in enumerate(layout.level_rows, start=1):
            points = swept(route for route in layout.routes if abs(route.altitude - level_altitude(level)) < 1e-6)

            def free(slot: Rectangle) -> bool:
                return not slot.grown(CLEARANCE).contains_points(points).any()

            level_rows.append([[slot for slot in row if free(slot)] for row in rows])
        points = swept(route for route in layout.routes if route.altitude < -1e-6)
        dead_ends = [
            (dead_end, shadow) for dead_end, shadow in layout.dead_ends if not dead_end.contains_points(points).any()
        ]
        layout.free_slots = (level_rows, dead_ends, list(layout.issues))
        self._fill(layout, level_rows, layout.target, dead_ends)
        return layout

    def shared(self, layout: CarParkLayout, priority: str) -> CarParkLayout:
        """Evaluated layout with its slots shared with another priority between the spaces and the cellars."""
        if layout.priority == priority or layout.free_slots is None:
            return layout
        level_rows, dead_ends, issues = layout.free_slots
        other = replace(layout, priority=priority, issues=list(issues), level_spaces=[], level_cellars=[])
        self._fill(other, level_rows, layout.target, dead_ends)
        return other

    def under_building(self, frame: StreetFrame, rectangle: Rectangle) -> bool:
        """Whether a rectangle is under the top floor of the tallest part of the building, where the core goes up."""
        key = (id(frame.side), *(round(value, 2) for value in vars(rectangle).values()))
        if key not in self._under_building:
            self._under_building[key] = all(
                any(polygon.point_inside(frame.to_site(corner), include_edge_points=True) for polygon in self._building)
                for corner in rectangle.shrunk(0.1).corners()
            )
        return self._under_building[key]

    def _fill(self, layout: CarParkLayout, level_rows: list[list[list[Rectangle]]], target, dead_ends):
        """
        Gives the slots of the rows of each level to the core, the adapted spaces, the spaces and the cellars. The core
        takes side by side slots free on all the levels, or the dead end of the aisle, which cuts off the slots on its
        sides (its shadow). The cellars take the slots cut off by the core and the slots beyond the spaces that the
        access serves; then, on the deepest level and near the core, the slots beyond the spaces of the PLU (cellars
        first) or beyond the spaces of the market target (spaces first).
        """
        on_all_levels = [
            [slot for slot in row if all(any(slot in other for other in rows) for rows in level_rows)]
            for row in level_rows[0]
        ]
        candidates = [(bounding(run), bounding(run)) for run in runs(on_all_levels, CORE_SLOTS)] + list(dead_ends)
        if not candidates:
            layout.issues.append(DesignIssue("core", "no room for the core along the aisle"))
            layout.level_spaces = [[] for _ in level_rows]
            layout.level_cellars = [[] for _ in level_rows]
            return
        layout.core, shadow = min(
            candidates,
            key=lambda candidate: (
                not self.under_building(layout.frame, candidate[0]),
                sum(1 for row in on_all_levels for slot in row if slot.overlaps(candidate[1])),
                candidate[0].center.point_distance(target),
            ),
        )
        if not self.under_building(layout.frame, layout.core):
            layout.issues.append(DesignIssue("core", "core of the car park out of the building above it", False))
        shadowed = [
            (level, slot)
            for level, rows in enumerate(level_rows)
            for row in rows
            for slot in row
            if slot.overlaps(shadow) and not slot.overlaps(layout.core)
        ]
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
        slots = [(0, slot) for row in first_rows for slot in row]
        slots += [(level, slot) for level, rows in enumerate(level_rows[1:], start=1) for row in rows for slot in row]

        # A one way ramp or a car lift serves a limited number of spaces: the slots beyond cannot be spaces
        if layout.access.lift is not None:
            limit, reason = LIFT_MAX_SPACES, "one car lift"
        elif not layout.access.two_way:
            limit, reason = ONE_WAY_MAX_SPACES, "one way ramp"
        else:
            limit, reason = None, ""
        servable = len(slots) if limit is None else max(0, min(len(slots), limit - len(adapted)))
        # The cellars take the slots cut off by the core, then the slots not needed by the spaces coming first
        wished = math.ceil(self.cellars / CELLARS_PER_SLOT)
        cellar_slots = shadowed[:wished]
        first = self.required_spaces if layout.priority == CELLARS_FIRST else self.spaces
        spare = len(slots) - min(max(0, first - len(adapted)), servable)
        taken = min(wished - len(cellar_slots), spare)
        by_cellar_rank = sorted(
            range(len(slots)),
            key=lambda index: (-slots[index][0], slots[index][1].center.point_distance(layout.core.center)),
        )
        for_cellars = set(by_cellar_rank[:taken])
        cellar_slots += [slots[index] for index in sorted(for_cellars)]
        spaces = [slot for index, slot in enumerate(slots) if index not in for_cellars]
        if len(spaces) > servable:
            layout.issues.append(
                DesignIssue(layout.kind, f"{reason} serves {limit} spaces at most: slots left unused", False)
            )
            spaces = spaces[:servable]

        layout.level_spaces = [[(space, True) for space in adapted]] + [[] for _ in level_rows[1:]]
        for level, slot in spaces:
            layout.level_spaces[level].append((slot, False))
        layout.level_cellars = [[] for _ in level_rows]
        count = 0
        for level, slot in cellar_slots:
            for cellar in self._cellars(slot):
                if count < self.cellars:
                    layout.level_cellars[level].append(cellar)
                    count += 1
        if count < self.cellars:
            layout.issues.append(
                DesignIssue("car park", f"room for {count} cellars of the {self.cellars} wished", False)
            )

    @staticmethod
    def _cellars(slot: Rectangle) -> list[Rectangle]:
        """Cellars in a slot, side by side across it, each opening on the aisle."""
        if slot.u_max - slot.u_min <= slot.v_max - slot.v_min:
            width = (slot.u_max - slot.u_min) / CELLARS_PER_SLOT
            return [
                Rectangle(slot.u_min + i * width, slot.u_min + (i + 1) * width, slot.v_min, slot.v_max)
                for i in range(CELLARS_PER_SLOT)
            ]
        width = (slot.v_max - slot.v_min) / CELLARS_PER_SLOT
        return [
            Rectangle(slot.u_min, slot.u_max, slot.v_min + i * width, slot.v_min + (i + 1) * width)
            for i in range(CELLARS_PER_SLOT)
        ]

    # Options

    def _objectives(self, layout: CarParkLayout, capacity: int, cellars: int, access_time: float) -> tuple:
        """
        Objectives of a layout, to minimize: its cost, its spaces up to the target, its cellars, its ground floor, its
        time.
        """
        construction, yearly = layout.costs()
        cost = construction + LIFECYCLE_YEARS * yearly
        return (
            round(cost / 5000.0),
            -min(capacity, self.spaces),
            -cellars,
            round(layout.ground_area / 5.0),
            round(access_time / 5.0),
        )

    def options(self) -> list[CarParkLayout]:
        """
        Layouts holding the spaces required by the PLU that no other layout of the same kind of access beats on its
        objectives, by kind then by cost. The layouts are evaluated from the cheapest, skipping those that cannot join
        the options even if they held all the spaces they may.
        """
        if self._options is not None:
            return self._options
        found = {kind: [] for kind in ACCESS_KINDS}
        candidates = sorted(
            (layout for layout in self.layouts if layout.upper_bound >= self.required_spaces),
            key=lambda layout: layout.costs()[0],
        )
        for layout in candidates:
            optimistic = self._objectives(layout, layout.upper_bound, self.cellars, layout.access_time(routes=False))
            if any(
                dominates(self._objectives(other, other.capacity, other.cellars, other.access_time()), optimistic)
                for other in found[layout.kind]
            ):
                continue
            self.evaluate(layout)
            if not layout.feasible:
                continue
            for shared in {
                (other.capacity, other.cellars): other for other in (layout, self.shared(layout, CELLARS_FIRST))
            }.values():
                if shared.capacity >= self.required_spaces:
                    found[layout.kind].append(shared)
        self._options = []
        for kind in ACCESS_KINDS:
            front = pareto_front(
                found[kind],
                lambda layout: self._objectives(layout, layout.capacity, layout.cellars, layout.access_time()),
            )
            # One option for equal objectives
            unique = {}
            for layout in sorted(front, key=lambda layout: layout.costs()[0]):
                unique.setdefault(
                    self._objectives(layout, layout.capacity, layout.cellars, layout.access_time()), layout
                )
            self._options.extend(unique.values())
        return self._options

    def best(self) -> CarParkLayout | None:
        """
        Option shown until a global optimizer chooses: the cheapest holding the market target and the cellars wished,
        else the cheapest holding the market target, else the largest.
        """
        options = self.options()
        if not options:
            return None
        holding = [layout for layout in options if layout.capacity >= self.spaces]
        if holding:
            return min(holding, key=lambda layout: (layout.cellars < self.cellars, layout.costs()[0]))
        return min(options, key=lambda layout: (-layout.capacity, layout.costs()[0]))

    def best_of_kind(self, kind: str) -> CarParkLayout | None:
        """Cheapest option of a kind of access holding the most spaces up to the target."""
        options = [layout for layout in self.options() if layout.kind == kind]
        if not options:
            return None
        return min(options, key=lambda layout: (-min(layout.capacity, self.spaces), -layout.cellars, layout.costs()[0]))

    def design_options(self) -> list[DesignOption]:
        """Options of the car park, for the global optimizer."""
        return [layout.option() for layout in self.options()]

    def largest(self) -> CarParkLayout | None:
        """Feasible layout with the most spaces."""
        largest = None
        for layout in sorted(self.layouts, key=lambda layout: -layout.upper_bound):
            if largest is not None and layout.upper_bound <= largest.capacity:
                break
            self.evaluate(layout)
            if layout.feasible and (largest is None or layout.capacity > largest.capacity):
                largest = layout
        return largest

    def why_not(self, kind: str) -> str:
        """Why no layout of a kind of access is an option."""
        layouts = [layout for layout in self.layouts if layout.kind == kind]
        if not layouts:
            return "it does not fit in the basement allowed"
        feasible = [layout for layout in layouts if layout.evaluated and layout.feasible]
        if feasible or all(layout.upper_bound < self.required_spaces for layout in layouts):
            most = max([layout.capacity for layout in feasible] + [0])
            if not feasible:
                most = max(layout.upper_bound for layout in layouts)
            return f"{most} spaces at most for the {self.required_spaces} required by the PLU"
        reasons = {}
        for layout in layouts:
            for issue in layout.issues:
                if issue.blocking:
                    reason = issue.message.split(" (")[0]
                    reasons[reason] = reasons.get(reason, 0) + 1
        return max(reasons, key=reasons.get) if reasons else "no feasible layout"

    def report(self) -> list[str]:
        """Report of the design of the car park: the spaces needed, the options and the option shown."""
        lines = [
            f"spaces: {self.required_spaces} required by the PLU ({self.zone.parking.reference}), "
            f"{self.market_spaces} for the market target, {self.adapted_spaces} adapted; "
            f"{self.cellars} cellars wished, one per dwelling of two rooms or more"
        ]
        if not self.spaces:
            return lines + ["no car park"]
        options = self.options()
        counts = ", ".join(
            f"{sum(1 for layout in self.layouts if layout.kind == kind)} {kind}" for kind in ACCESS_KINDS
        )
        evaluated = sum(1 for layout in self.layouts if layout.evaluated)
        lines.append(f"layouts: {counts}; {evaluated} evaluated, {len(options)} options:")
        lines.append(
            f"  {'access':<16} {'levels':>6} {'spaces':>6} {'cellars':>7} {'k€':>6} {'k€/space':>8} {'k€/year':>7} "
            f"{'ground m2':>9} {'time s':>6}  layout"
        )
        for layout in options:
            construction, yearly = layout.costs()
            lines.append(
                f"  {layout.kind:<16} {layout.levels:>6} {layout.capacity:>6} {layout.cellars:>7} "
                f"{construction / 1000:>6.0f} "
                f"{construction / layout.capacity / 1000:>8.1f} {yearly / 1000:>7.1f} {layout.ground_area:>9.0f} "
                f"{layout.access_time():>6.0f}  {layout.name}"
            )
        for kind in ACCESS_KINDS:
            if not any(layout.kind == kind for layout in options):
                lines.append(f"  no {kind}: {self.why_not(kind)}")
        best = self.best()
        if best and best.capacity >= self.spaces:
            cellars = " and the cellars wished" if best.cellars >= self.cellars else ""
            lines.append(f"option shown, the cheapest holding the market target{cellars}:")
        else:
            lines.append("option shown, the largest:")
        lines.extend(best.report(self.vehicle) if best else ["no feasible car park"])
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
    Designs the car park of a program, the program turning to larger dwellings while no car park holds its spaces
    and larger dwellings need fewer spaces.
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
        # Larger dwellings help only if they need fewer spaces
        if larger.counts == program.counts or larger.parking_spaces(envelope.zone, floor_area)[0] >= (
            designer.required_spaces
        ):
            break
        program = larger
    return designer, history
