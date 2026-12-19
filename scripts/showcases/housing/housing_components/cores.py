"""
Cores of the building: the stairs and the lifts that serve the dwellings, designed on the floors of the building and
on the car park.

A core is a stair enclosed in walls and a lift whose cabin takes a wheelchair (1.10 m x 1.40 m), with their landing,
in 5.00 m x 5.00 m: the place of two slots of the car park. The core of the car park goes up through the building,
down to its lowest level; the other cores stop at the ground floor, where the residents walk to the first one.

A core serves the dwellings whose doors are near enough to its stair, and its landing serves a limited number of
dwellings on each floor:

- the fire safety of the dwellings (arrêté du 31 janvier 1986) sets the family of the building from its highest
  floor: the 2nd family up to R+3, where no distance is written and 15 m is taken, the 3rd family A up to R+7 (and
  28 m), where the doors of the dwellings are at 7 m at most from the access to a stair (reading taken);
- a dwelling reaches about 11 m from its door, so that a core serves the points of a floor within that distance
  plus the distance to the doors;
- a landing serves 5 dwellings at most, for the quality of the common parts and the pace of the lift.

The cores do not choose one design: they propose the fewest cores that serve all the floors, and one core more,
whose landings serve fewer dwellings, for a global optimizer to trade their cost for the comfort of the common parts.
"""

import math
from dataclasses import dataclass, field

import numpy as np

import design3d.primitives3d as p3d
from housing_components import costs
from housing_components.building import Building
from housing_components.issues import DesignIssue
from housing_components.options import DesignOption
from housing_components.shapes import Rectangle, StreetFrame

CORE_WIDTH = 5.0
CORE_DEPTH = 5.0
# Distance from the door of a dwelling to the access to the stair, by fire safety family
DOOR_TO_STAIR = {"2nd family": 15.0, "3rd family A": 7.0}
# Distance from its door to the farthest point of a dwelling
DWELLING_REACH = 11.0
MAX_DWELLINGS_PER_LANDING = 5.0
MAX_CORES = 4
# Spacing of the points sampling the floors, and of the places tried for the cores
SAMPLING = 1.0
CANDIDATE_STEP = 2.5
# Margin of the cores from the façades
FACADE_MARGIN = 0.3


def fire_family(top_level: int, top_altitude: float) -> str:
    """Fire safety family of a building of dwellings from its highest floor."""
    if top_level <= 3:
        return "2nd family"
    if top_level <= 7 and top_altitude <= 28.0:
        return "3rd family A"
    raise ValueError("buildings over R+7 or 28 m are out of the scope of the showcase")


def local_polygon(frame: StreetFrame, polygon) -> np.ndarray:
    """Points (u, v) of a polygon of the site in a street frame."""
    return np.array([(point.x, point.y) for point in (frame.local(point) for point in polygon.points)])


def inside_polygon(points: np.ndarray, polygon: np.ndarray) -> np.ndarray:
    """Whether points (array of shape (n, 2)) are inside a polygon (even-odd rule)."""
    u, v = points[:, 0], points[:, 1]
    inside = np.zeros(len(points), dtype=bool)
    for (u0, v0), (u1, v1) in zip(polygon, np.roll(polygon, -1, axis=0)):
        crosses = (v0 > v) != (v1 > v)
        with np.errstate(divide="ignore", invalid="ignore"):
            at = u0 + (v - v0) * (u1 - u0) / (v1 - v0)
        inside ^= crosses & (u < at)
    return inside


def distance_to_rectangle(points: np.ndarray, rectangle: Rectangle) -> np.ndarray:
    """Distance of points to a rectangle (0 inside)."""
    du = np.maximum(np.maximum(rectangle.u_min - points[:, 0], points[:, 0] - rectangle.u_max), 0.0)
    dv = np.maximum(np.maximum(rectangle.v_min - points[:, 1], points[:, 1] - rectangle.v_max), 0.0)
    return np.hypot(du, dv)


@dataclass
class Core:
    """
    Core of the building.

    :param rectangle: footprint of the core, in the street frame.
    :param top_level: highest level it serves.
    :param bottom_level: lowest level it serves (negative in the car park).
    """

    rectangle: Rectangle
    top_level: int
    bottom_level: int = 0

    @property
    def stops(self) -> int:
        """Stops of the lift."""
        return self.top_level - self.bottom_level + 1


@dataclass
class CoreLayout:
    """
    Cores of the building, and how they serve its floors.

    :param cores: cores, the core of the car park first.
    :param family: fire safety family of the building.
    :param uncovered: share of the floor area out of the reach of the cores.
    :param max_dwellings: most dwellings on a landing.
    :param max_door_distance: farthest door from a stair, estimated from the reach of the dwellings.
    :param issues: issues of the layout.
    """

    cores: list[Core]
    family: str
    uncovered: float
    max_dwellings: float
    max_door_distance: float
    floor_height: float
    issues: list[DesignIssue] = field(default_factory=list)

    @property
    def feasible(self) -> bool:
        """Whether the layout has no blocking issue."""
        return not any(issue.blocking for issue in self.issues)

    @property
    def core_area(self) -> float:
        """Floor area taken by the cores above the ground."""
        return sum(core.rectangle.area * (core.top_level + 1) for core in self.cores)

    def costs(self) -> tuple[float, float]:
        """Costs of construction and of maintenance per year of the cores (their walls are in the structure)."""
        construction = sum(
            costs.CORE_LEVEL_COST * core.stops + costs.LIFT_COST + costs.LIFT_STOP_COST * max(0, core.stops - 2)
            for core in self.cores
        )
        return construction, costs.LIFT_MAINTENANCE * len(self.cores)

    def option(self) -> DesignOption:
        """Option of the cores proposed to the global optimizer."""
        construction, yearly = self.costs()
        return DesignOption(
            "cores",
            f"{len(self.cores)} core(s)",
            construction,
            yearly,
            {
                "cores": len(self.cores),
                "dwellings per landing": self.max_dwellings,
                "door to stair distance": self.max_door_distance,
                "core floor area": self.core_area,
            },
            self,
            [issue for issue in self.issues if not issue.blocking],
        )

    def report(self) -> str:
        """One line report of the layout."""
        construction, yearly = self.costs()
        stops = ", ".join(f"{core.bottom_level:+d} to +{core.top_level}" for core in self.cores)
        return (
            f"{len(self.cores)} core(s) (levels {stops}), {self.max_dwellings:.1f} dwellings per landing at most, "
            f"doors at {self.max_door_distance:.1f} m of a stair at most, {self.core_area:.0f} m2 of floors, "
            f"{construction / 1000:.0f} k€ and {yearly / 1000:.1f} k€ per year"
        )

    def volumes(self, frame: StreetFrame, altitude) -> list:
        """Solids of the cores, from the ground floor to their highest level (the car park shows its own core)."""
        solids = []
        for index, core in enumerate(self.cores, start=1):
            bottom = altitude(max(core.bottom_level, 0))
            top = altitude(core.top_level) + self.floor_height
            solids.append(
                p3d.ExtrudedProfile(
                    frame.frame3d(bottom),
                    core.rectangle.polygon(),
                    [],
                    top - bottom,
                    color=(0.75, 0.30, 0.25),
                    alpha=0.6,
                    name=f"Core {index}",
                )
            )
        return solids


class CoreDesigner:
    """
    Designer of the cores of a building over its car park.

    :param building: mass of the building.
    :param frame: frame of the street of the car park, in which the cores are laid out.
    :param dwellings: number of dwellings of the program.
    :param car_park_core: footprint of the core of the car park, if any.
    :param car_park_levels: levels of the car park.
    :param ground_obstacles: places where no core may stand at the ground floor (the access of the car park).
    """

    def __init__(
        self,
        building: Building,
        frame: StreetFrame,
        dwellings: int,
        car_park_core: Rectangle | None = None,
        car_park_levels: int = 0,
        ground_obstacles: list = (),
    ):
        self.building = building
        self.frame = frame
        self.dwellings = dwellings
        self.car_park_core = car_park_core
        self.car_park_levels = car_park_levels
        self.ground_obstacles = list(ground_obstacles)
        top = building.floors[-1]
        self.family = fire_family(top.level, top.altitude)
        self.reach = DOOR_TO_STAIR[self.family] + DWELLING_REACH
        self.dwelling_area = building.gross_area / max(dwellings, 1)
        self.floor_polygons = [
            [local_polygon(frame, polygon) for polygon in floor.polygons] for floor in building.floors
        ]
        self.floor_points = [self._sample(polygons) for polygons in self.floor_polygons]
        self.candidates = self._candidates()
        self._options = None

    def _sample(self, polygons: list[np.ndarray]) -> np.ndarray:
        """Points on a grid inside polygons."""
        points = []
        for polygon in polygons:
            u = np.arange(polygon[:, 0].min() + 0.5 * SAMPLING, polygon[:, 0].max(), SAMPLING)
            v = np.arange(polygon[:, 1].min() + 0.5 * SAMPLING, polygon[:, 1].max(), SAMPLING)
            grid = np.stack(np.meshgrid(u, v), axis=-1).reshape(-1, 2)
            points.append(grid[inside_polygon(grid, polygon)])
        return np.concatenate(points) if points else np.zeros((0, 2))

    def _top_level(self, rectangle: Rectangle) -> int:
        """Highest level whose floor holds a core footprint, all the floors under it holding it too."""
        corners = np.array([(point.x, point.y) for point in rectangle.shrunk(-FACADE_MARGIN).corners()])
        top = -1
        for floor, polygons in zip(self.building.floors, self.floor_polygons):
            if not any(inside_polygon(corners, polygon).all() for polygon in polygons):
                break
            top = floor.level
        return top

    def _candidates(self) -> list[Core]:
        """Places of the cores on the ground floor, on a grid in phase with the core of the car park."""
        phase_u, phase_v = (
            (self.car_park_core.u_min, self.car_park_core.v_min) if self.car_park_core is not None else (0.0, 0.0)
        )
        points = self.floor_points[0]
        u0 = phase_u + CANDIDATE_STEP * math.floor((points[:, 0].min() - phase_u) / CANDIDATE_STEP)
        v0 = phase_v + CANDIDATE_STEP * math.floor((points[:, 1].min() - phase_v) / CANDIDATE_STEP)
        candidates = []
        for u in np.arange(u0, points[:, 0].max(), CANDIDATE_STEP):
            for v in np.arange(v0, points[:, 1].max(), CANDIDATE_STEP):
                rectangle = Rectangle(u, u + CORE_WIDTH, v, v + CORE_DEPTH)
                if any(obstacle.overlaps(rectangle) for obstacle in self.ground_obstacles):
                    continue
                top = self._top_level(rectangle)
                if top >= 1:
                    candidates.append(Core(rectangle, top))
        return candidates

    def _service(self, cores: list[Core]) -> tuple[float, float, float]:
        """Share of the floors out of reach, most dwellings on a landing, and farthest door from a stair."""
        uncovered = total = 0
        max_dwellings = max_door = 0.0
        for floor, points in zip(self.building.floors, self.floor_points):
            serving = [core for core in cores if core.bottom_level <= floor.level <= core.top_level]
            total += len(points)
            if not serving or not len(points):
                uncovered += len(points)
                continue
            distances = np.stack([distance_to_rectangle(points, core.rectangle) for core in serving])
            nearest = distances.argmin(axis=0)
            nearest_distance = distances.min(axis=0)
            uncovered += int((nearest_distance > self.reach).sum())
            loads = np.bincount(nearest, minlength=len(serving)) * SAMPLING**2 / self.dwelling_area
            max_dwellings = max(max_dwellings, float(loads.max()))
            max_door = max(max_door, float(np.maximum(nearest_distance - DWELLING_REACH, 0.0).max()))
        return uncovered / max(total, 1), max_dwellings, max_door

    def _first_core(self) -> Core | None:
        """Core of the car park, going up through the building; else the best place on the ground floor."""
        if self.car_park_core is not None:
            top = self._top_level(self.car_park_core)
            if top >= 0:
                return Core(self.car_park_core, top, -self.car_park_levels)
        if not self.candidates:
            return None
        best = min(self.candidates, key=lambda core: self._score([core]))
        return Core(best.rectangle, best.top_level, -self.car_park_levels)

    def _score(self, cores: list[Core]) -> tuple:
        """Score of cores, to minimize: the area out of reach, then the most dwellings on a landing."""
        uncovered, max_dwellings, max_door = self._service(cores)
        return round(uncovered, 3), max(max_dwellings, MAX_DWELLINGS_PER_LANDING), max_door

    def _layout(self, cores: list[Core]) -> CoreLayout:
        """Layout of cores, with its issues."""
        uncovered, max_dwellings, max_door = self._service(cores)
        layout = CoreLayout(cores, self.family, uncovered, max_dwellings, max_door, self.building.zone.storey_height)
        if self.car_park_core is not None and cores and cores[0].rectangle != self.car_park_core:
            layout.issues.append(DesignIssue("cores", "the core of the car park does not go up through the building"))
        if uncovered > 0.02:
            layout.issues.append(
                DesignIssue(
                    "cores",
                    f"{uncovered:.0%} of the floors beyond {DOOR_TO_STAIR[self.family]:g} m from a stair "
                    f"({self.family})",
                )
            )
        if max_dwellings > MAX_DWELLINGS_PER_LANDING + 0.5:
            layout.issues.append(DesignIssue("cores", f"{max_dwellings:.1f} dwellings on a landing", blocking=False))
        return layout

    def options(self) -> list[CoreLayout]:
        """
        Layouts of cores: the core of the car park, and cores added one by one where they serve the most, up to the
        fewest that serve all the floors, and one more.
        """
        if self._options is not None:
            return self._options
        first = self._first_core()
        self._options = []
        if first is None:
            return self._options
        cores = [first]
        enough = None
        while True:
            layout = self._layout(cores)
            if enough is not None or (layout.feasible and layout.max_dwellings <= MAX_DWELLINGS_PER_LANDING + 0.5):
                self._options.append(layout)
                if enough is not None:
                    break
                enough = layout
            if len(cores) >= MAX_CORES:
                if enough is None:
                    self._options.append(layout)
                break
            others = [
                candidate
                for candidate in self.candidates
                if not any(candidate.rectangle.overlaps(core.rectangle.grown(CORE_WIDTH)) for core in cores)
            ]
            if not others:
                if enough is None:
                    self._options.append(layout)
                break
            cores = cores + [min(others, key=lambda candidate: self._score(cores + [candidate]))]
        return self._options

    def best(self) -> CoreLayout | None:
        """Option shown until a global optimizer chooses: the fewest cores serving all the floors."""
        options = self.options()
        return options[0] if options else None

    def design_options(self) -> list[DesignOption]:
        """Options of the cores, for the global optimizer."""
        return [layout.option() for layout in self.options()]

    def report(self) -> list[str]:
        """Report of the design of the cores."""
        lines = [
            f"cores: {self.family}, doors at {DOOR_TO_STAIR[self.family]:g} m at most from a stair, "
            f"{MAX_DWELLINGS_PER_LANDING:g} dwellings per landing at most ({self.dwelling_area:.0f} m2 of floor per "
            f"dwelling), {len(self.candidates)} places tried, options:"
        ]
        for layout in self.options():
            lines.append(f"  {layout.report()}")
            lines.extend(f"    {issue}" for issue in layout.issues)
        return lines
