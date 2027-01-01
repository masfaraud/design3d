"""
Drainage of the dwellings: the ducts of the waste water stacks (chutes EU/EV), and the wet rooms they serve.

The waste water falls in vertical stacks, each in a duct that goes through every floor from the highest wet room it
serves down to the basement, where a collector hung under the slab takes it to the street, and up to the roof, where
it is ventilated. The branches from the fixtures to the stack slope in the thickness of the partitions: they are
short, the one of a WC above all, and they cross no door, no passage and no main room. So the wet rooms of a dwelling
(bathroom, WC, kitchen) stand around few ducts, over those of the floor below.

Where a duct falls in the middle of a room, on a door, on a window or in a corridor of a floor, the stack is offset in
a false ceiling above that floor: it costs, it takes height and it is noisy, so it is the exception.

The stacks are those that cost the least for all the wet rooms: each one is traced through the floors from a corner of
a wet room, by dynamic programming (fall straight, or offset), then they are chosen by a greedy set cover, improved by
removing and replacing each stack.
"""

import itertools
import math
from dataclasses import dataclass, field

import numpy as np

import design3d
import design3d.wires as d3dw
from design3d.primitives3d import ExtrudedProfile
from housing_components import costs
from housing_components.cores import distance_to_rectangle, inside_polygon
from housing_components.interiors import DUCT_SIZE, WET_REACH
from housing_components.issues import DesignIssue
from housing_components.shapes import StreetFrame

# Rooms that a branch may go through, along their walls
BRANCH_ROOMS = (*WET_REACH, "storage")
# A duct stands against a wall, its middle within this distance, clear of the doors and of the windows
WALL_DISTANCE = 0.5 * DUCT_SIZE + 0.05
OPENING_DISTANCE = 0.5 * DUCT_SIZE + 0.03
# Value of the area that a duct takes on a floor, and of the nuisance of a casing in a hall or in a main room, in euros:
# they weigh on the choice of the stacks, not on the works
DUCT_AREA_VALUE = 1_300.0
HALL_NUISANCE = 1_000.0
MAIN_ROOM_NUISANCE = 4_000.0
# Value of the nuisance of an offset (noise, height under the false ceiling), and its longest run
OFFSET_NUISANCE = 4_000.0
MAX_OFFSET = 8.0
# Distance between two stacks tried together for a better place
PAIR_DISTANCE = 5.0
# Slope of the collector under the basement slab
COLLECTOR_SLOPE = 0.01
STACK_COLOR = (0.10, 0.35, 0.60)


def segment_distances(points: np.ndarray, segments: list[tuple]) -> np.ndarray:
    """Distance of points to the nearest of segments ((u, v), (u, v)), infinite without any."""
    if not len(points) or not segments:
        return np.full(len(points), math.inf)
    starts = np.array([segment[0] for segment in segments], dtype=float)
    sides = np.array([segment[1] for segment in segments], dtype=float) - starts
    offsets = points[:, None, :] - starts[None, :, :]
    along = np.clip((offsets * sides).sum(axis=2) / np.maximum((sides**2).sum(axis=1), 1e-12), 0.0, 1.0)
    return np.linalg.norm(offsets - along[:, :, None] * sides, axis=2).min(axis=1)


def sides_of(polygon: np.ndarray) -> list[tuple]:
    """Sides of a polygon."""
    return list(zip(polygon, np.roll(polygon, -1, axis=0)))


def nearest_points(points: np.ndarray, polygon: np.ndarray) -> np.ndarray:
    """Nearest point of a polygon to each point, itself inside."""
    starts, sides = polygon, np.roll(polygon, -1, axis=0) - polygon
    offsets = points[:, None, :] - starts[None, :, :]
    along = np.clip((offsets * sides).sum(axis=2) / np.maximum((sides**2).sum(axis=1), 1e-12), 0.0, 1.0)
    feet = starts + along[:, :, None] * sides
    nearest = feet[np.arange(len(points)), np.linalg.norm(points[:, None, :] - feet, axis=2).argmin(axis=1)]
    nearest[inside_polygon(points, polygon)] = points[inside_polygon(points, polygon)]
    return nearest


@dataclass
class Stack:
    """
    Waste water stack.

    :param positions: middle (u, v) of its duct on each level, from the ground floor to the roof; from the first floor
        if it would fall in the access of the car park: it is then hung under the ceiling of the ground floor.
    :param served: wet rooms served on each level, (index of the dwelling, name, branch ((u, v), (u, v))).
    """

    positions: dict[int, tuple[float, float]]
    served: dict[int, list[tuple]] = field(default_factory=dict)

    @property
    def top_served(self) -> int:
        """Highest level with a wet room on the stack."""
        return max(self.served, default=0)

    @property
    def offsets(self) -> list[tuple]:
        """Offsets in the false ceilings: (level under the offset, upper position, lower position)."""
        return [
            (level, self.positions[level + 1], self.positions[level])
            for level in sorted(self.positions)
            if level + 1 in self.positions and math.dist(self.positions[level], self.positions[level + 1]) > 1e-6
        ]

    def outline(self, level: int) -> np.ndarray:
        """Outline of the duct on a level."""
        (u, v), half = self.positions[level], 0.5 * DUCT_SIZE
        return np.array([(u - half, v - half), (u + half, v - half), (u + half, v + half), (u - half, v + half)])


@dataclass
class Drainage:
    """
    Waste water stacks of a building and the collector that takes them to the street.

    :param missed: wet rooms out of the reach of a stack, (level, index of the dwelling, name).
    :param value: cost of the stacks and of their offsets with the nuisance of their ducts, to compare layouts.
    :param issues: issues of the drainage.
    """

    stacks: list[Stack]
    missed: list[tuple] = field(default_factory=list)
    value: float = 0.0
    issues: list[DesignIssue] = field(default_factory=list)

    @property
    def offsets(self) -> int:
        """Number of offsets of the stacks under wet rooms, those shared by two stacks counted once."""
        return len({offset for stack in self.stacks for offset in stack.offsets if offset[0] < stack.top_served})

    @property
    def vent_offsets(self) -> int:
        """Number of offsets of the stacks over their wet rooms, where only their ventilation goes up to the roof."""
        return len({offset for stack in self.stacks for offset in stack.offsets}) - self.offsets

    @property
    def hung(self) -> int:
        """Number of stacks hung under the ceiling of the ground floor, over the access of the car park."""
        return sum(1 for stack in self.stacks if min(stack.positions) > 0)

    @property
    def duct_floors(self) -> int:
        """Ducts on all the floors, those shared by two stacks counted once."""
        return len({(level, position) for stack in self.stacks for level, position in stack.positions.items()})

    @property
    def bases(self) -> list[tuple[float, float]]:
        """Feet of the stacks on the basement slab."""
        return sorted({stack.positions[min(stack.positions)] for stack in self.stacks})

    @property
    def collector(self) -> list[tuple]:
        """Segments of the collector: a main pipe to the street across the plot, and a branch to each stack."""
        if not self.bases:
            return []
        main = float(np.median([u for u, _ in self.bases]))
        branches = [((u, v), (main, v)) for u, v in self.bases if abs(u - main) > 1e-6]
        return [((main, max(v for _, v in self.bases)), (main, 0.0)), *branches]

    @property
    def collector_drop(self) -> float:
        """Height lost by the slope of the collector from the farthest stack to the street."""
        if not self.bases:
            return 0.0
        main = float(np.median([u for u, _ in self.bases]))
        return COLLECTOR_SLOPE * max(abs(u - main) + abs(v) for u, v in self.bases)

    def cost(self) -> float:
        """Cost of construction of the stacks, of their offsets and of the collector."""
        offsets = {offset for stack in self.stacks for offset in stack.offsets}
        return (
            costs.STACK_FLOOR_COST * self.duct_floors
            + costs.STACK_OFFSET_COST * self.hung
            + sum(costs.STACK_OFFSET_COST + costs.COLLECTOR_COST * math.dist(a, b) for _, a, b in offsets)
            + costs.COLLECTOR_COST * sum(math.dist(a, b) for a, b in self.collector)
        )

    def report(self) -> str:
        """One line report of the drainage."""
        return (
            f"{len(self.stacks)} waste water stacks, {self.duct_floors} ducts on the floors, {self.offsets} offsets "
            f"and {self.vent_offsets} of their vents, "
            f"{self.hung} hung over the access of the car park, "
            f"collector dropping {100.0 * self.collector_drop:.0f} cm to the street, {self.cost() / 1000:.0f} k€"
        )

    def volumes(self, frame: StreetFrame, altitude, floor_height: float) -> list:
        """Solids of the ducts, each from floor to floor between its offsets, and of the offsets."""
        solids = []
        for index, stack in enumerate(self.stacks, start=1):
            levels = sorted(stack.positions)
            runs = [[levels[0]]]
            for level in levels[1:]:
                if math.dist(stack.positions[level], stack.positions[level - 1]) > 1e-6:
                    runs.append([])
                runs[-1].append(level)
            for run in runs:
                bottom, top = altitude(run[0]), altitude(run[-1]) + floor_height
                outline = d3dw.ClosedPolygon2D([design3d.Point2D(u, v) for u, v in stack.outline(run[0])])
                solids.append(
                    ExtrudedProfile(
                        frame.frame3d(bottom), outline, [], top - bottom, color=STACK_COLOR, name=f"Stack {index}"
                    )
                )
            for level, upper, lower in stack.offsets:
                a, b = np.array(upper), np.array(lower)
                along = (b - a) / np.linalg.norm(b - a)
                across = 0.1 * np.array([-along[1], along[0]])
                outline = d3dw.ClosedPolygon2D(
                    [design3d.Point2D(*p) for p in (a - across, b - across, b + across, a + across)]
                )
                solids.append(
                    ExtrudedProfile(
                        frame.frame3d(altitude(level + 1) - 0.45),
                        outline,
                        [],
                        0.2,
                        color=STACK_COLOR,
                        name=f"Offset of the stack {index} over the level +{level}",
                    )
                )
        return solids


class DrainageDesigner:
    """
    Designer of the waste water stacks of a layout of dwellings.

    :param layout: layout of the dwellings (DwellingLayout), furnished.
    :param access: shapes of the ground floor taken by the access of the car park.
    """

    def __init__(self, layout, access: list = ()):
        self.layout = layout
        self.access = list(access)
        self.levels = list(range(max((dwelling.level for dwelling in layout.dwellings), default=-1) + 1))
        self.rooms = [
            (dwelling.level, index, name, np.asarray(room))
            for index, dwelling in enumerate(layout.dwellings)
            for name, room in dwelling.rooms
        ]
        self.wet = [room for room in self.rooms if room[2] in WET_REACH]
        self.points = self._corners()
        # Cost of a duct on each level (infinite where it cannot stand), falling from above and rising to the roof
        self.falling, self.rising = self._crossings()
        self.reached, self.branches = self._reached()
        gaps = np.linalg.norm(self.points[:, None, :] - self.points[None, :, :], axis=2)
        self.moves = np.where(
            gaps > MAX_OFFSET, math.inf, costs.STACK_OFFSET_COST + OFFSET_NUISANCE + costs.COLLECTOR_COST * gaps
        )
        np.fill_diagonal(self.moves, 0.0)

    def _corners(self) -> np.ndarray:
        """Places for the ducts: the corners of the wet rooms, inside them."""
        found = {}
        for _, _, _, room in self.wet:
            before = np.roll(room, 1, axis=0) - room
            after = np.roll(room, -1, axis=0) - room
            lengths = np.linalg.norm(before, axis=1), np.linalg.norm(after, axis=1)
            for corner, a, b, length_a, length_b in zip(room, before, after, *lengths):
                if min(length_a, length_b) < DUCT_SIZE:
                    continue
                a, b = a / length_a, b / length_b
                sine = abs(a[0] * b[1] - a[1] * b[0])
                if sine < 0.3:
                    continue
                point = corner + 0.5 * DUCT_SIZE / sine * (a + b)
                if inside_polygon(point[None, :], room)[0]:
                    found.setdefault(tuple(np.round(point / 0.05).astype(int)), point)
        return np.array(list(found.values())).reshape(-1, 2)

    def _crossings(self) -> tuple[np.ndarray, np.ndarray]:
        """Costs of a duct at each place on each level, falling and rising."""
        shape = (len(self.levels), len(self.points))
        falling, rising = np.full(shape, math.inf), np.zeros(shape)
        for level in self.levels:
            values = np.full(len(self.points), math.nan)
            for piece in self.layout.commons.get(level, []):
                values[inside_polygon(self.points, np.asarray(piece))] = costs.STACK_FLOOR_COST
            if level == 0:
                values[~np.isnan(values) & self._over_access(self.points)] = costs.STACK_OFFSET_COST + OFFSET_NUISANCE
            for piece in self.layout.corridors.get(level, []):
                values[inside_polygon(self.points, np.asarray(piece))] = math.inf
            dwellings = [dwelling for dwelling in self.layout.dwellings if dwelling.level == level]
            walls = [(wall[0], wall[1]) for dwelling in dwellings for wall in dwelling.partition_walls]
            walls += [side for dwelling in dwellings for side in self._outline(dwelling)]
            away = segment_distances(self.points, walls) > WALL_DISTANCE
            for room_level, _, name, room in self.rooms:
                if room_level != level:
                    continue
                inside = inside_polygon(self.points, room)
                nuisance = {"hall": HALL_NUISANCE, "living room": MAIN_ROOM_NUISANCE, "bedroom": MAIN_ROOM_NUISANCE}
                value = costs.STACK_FLOOR_COST + DUCT_AREA_VALUE + nuisance.get(name, 0.0)
                values[inside] = math.inf if name == "passage" else value
                values[inside & away] = math.inf
            openings = [(opening[0], opening[1]) for d in dwellings for opening in (*d.doors, *d.windows)]
            blocked = segment_distances(self.points, openings) < OPENING_DISTANCE
            for core in self.layout.cores.cores:
                if core.bottom_level <= level <= core.top_level:
                    blocked |= distance_to_rectangle(self.points, core.rectangle) < 0.5 * DUCT_SIZE - 0.01
            values[blocked & ~np.isnan(values)] = math.inf
            outside = np.isnan(values)
            falling[level] = np.where(outside, math.inf, values)
            # Over the roof of a lower part of the building, the vent is outside
            rising[level] = np.where(outside, 0.0, values)
        return falling, rising

    def _over_access(self, points: np.ndarray) -> np.ndarray:
        """Whether points of the ground floor are in the access of the car park."""
        inside = np.zeros(len(points), dtype=bool)
        for shape in self.access:
            inside |= shape.contains_points(points)
        return inside

    def _outline(self, dwelling) -> list[tuple]:
        """Sides of the rooms of a dwelling but the limits of its kitchen open on the living room."""
        sides = []
        for _, room in dwelling.rooms:
            sides.extend(sides_of(np.asarray(room)))
        middles = np.array([0.5 * (np.asarray(a) + np.asarray(b)) for a, b in sides]).reshape(-1, 2)
        closed = segment_distances(middles, [(a, b) for a, b in dwelling.kitchen_limits]) > 0.05
        # A side of the living room along its kitchen and beyond has its middle on the limit or not: keep what is sure
        return [side for side, keep in zip(sides, closed) if keep]

    def _reached(self) -> tuple[np.ndarray, dict]:
        """Whether a duct at each place serves each wet room, and the end of its branch in the room."""
        reached = np.zeros((len(self.points), len(self.wet)), dtype=bool)
        branches = {}
        ways = {
            level: [room for room_level, _, name, room in self.rooms if room_level == level and name in BRANCH_ROOMS]
            for level in self.levels
        }
        ratios = np.linspace(0.0, 1.0, 8)[:-1]
        for index, (level, _, name, room) in enumerate(self.wet):
            ends = nearest_points(self.points, room)
            near = np.flatnonzero(np.linalg.norm(ends - self.points, axis=1) <= WET_REACH[name])
            if not len(near):
                continue
            samples = self.points[near, None, :] + ratios[None, :, None] * (ends - self.points)[near, None, :]
            flat = samples.reshape(-1, 2)
            clear = np.zeros(len(flat), dtype=bool)
            for way in ways[level]:
                clear |= inside_polygon(flat, way)
            # A sample on a wall between two rooms is in neither of them
            clear |= np.any([segment_distances(flat, sides_of(way)) < 0.01 for way in ways[level]], axis=0)
            for place, ok in zip(near, clear.reshape(len(near), -1).all(axis=1)):
                if ok:
                    reached[place, index] = True
                    branches[(place, index)] = tuple(ends[place])
        return reached, branches

    def _paths(self, chosen: list[tuple]):
        """
        Cheapest path of a stack through each place of each level, and its cost: down to the ground floor and up to
        the roof, free where a stack already chosen goes.
        """
        falling, rising = self.falling.copy(), self.rising.copy()
        for path in chosen:
            for level, place in enumerate(path):
                falling[level, place] = rising[level, place] = 0.0
        count = len(self.points)
        down, below = np.empty_like(falling), np.zeros(falling.shape, dtype=int)
        up, above = np.empty_like(rising), np.zeros(rising.shape, dtype=int)
        for level in self.levels:
            down[level] = falling[level]
            if level:
                totals = self.moves + down[level - 1][None, :]
                below[level] = totals.argmin(axis=1)
                down[level] += totals[np.arange(count), below[level]]
        for level in reversed(self.levels):
            up[level] = rising[level]
            if level < self.levels[-1]:
                totals = self.moves + up[level + 1][None, :]
                above[level] = totals.argmin(axis=1)
                up[level] += totals[np.arange(count), above[level]]
        return down, below, up, above, rising

    def _cover(self, chosen: list[tuple]) -> list[tuple]:
        """Paths of stacks (places from the ground floor up) added to others until every wet room is served."""
        chosen = list(chosen)
        covered = self._covered(chosen)
        by_level = [np.array([room[0] == level for room in self.wet]) for level in self.levels]
        while not covered.all():
            down, below, up, above, rising = self._paths(chosen)
            # Rooms that each path serves: its own level, then the levels under and over it
            serves_down = np.zeros((len(self.levels), *self.reached.shape), dtype=bool)
            serves_up = np.zeros_like(serves_down)
            for level in self.levels:
                serves_down[level] = self.reached & by_level[level]
                if level:
                    serves_down[level] |= serves_down[level - 1][below[level]]
            for level in reversed(self.levels):
                serves_up[level] = self.reached & by_level[level]
                if level < self.levels[-1]:
                    serves_up[level] |= serves_up[level + 1][above[level]]
            value = np.where(np.isfinite(rising), down + up, math.inf) - np.where(np.isfinite(rising), rising, 0.0)
            gains = ((serves_down | serves_up) & ~covered).sum(axis=2)
            with np.errstate(divide="ignore", invalid="ignore"):
                ratio = np.where((gains > 0) & np.isfinite(value), (value + 1.0) / gains, math.inf)
            level, place = np.unravel_index(ratio.argmin(), ratio.shape)
            if not np.isfinite(ratio[level, place]):
                break
            path = {int(level): int(place)}
            for lower in range(level, 0, -1):
                path[lower - 1] = int(below[lower][path[lower]])
            for upper in range(level, self.levels[-1]):
                path[upper + 1] = int(above[upper][path[upper]])
            chosen.append(tuple(path[index] for index in self.levels))
            covered = self._covered(chosen)
        return chosen

    def _covered(self, chosen: list[tuple]) -> np.ndarray:
        """Whether each wet room is served by paths."""
        covered = np.zeros(len(self.wet), dtype=bool)
        for index, room in enumerate(self.wet):
            covered[index] = any(self.reached[path[room[0]], index] for path in chosen)
        return covered

    def _value(self, chosen: list[tuple]) -> float:
        """Cost of paths with the nuisance of the ducts, what they share counted once."""
        ducts = {(level, place) for path in chosen for level, place in enumerate(path)}
        offsets = {(level, a, b) for path in chosen for level, (a, b) in enumerate(zip(path, path[1:])) if a != b}
        return sum(float(self.rising[duct]) for duct in ducts) + sum(float(self.moves[a, b]) for _, a, b in offsets)

    def design(self) -> Drainage:
        """Stacks serving the wet rooms of the layout for the least cost."""
        if not len(self.points):
            return Drainage([])
        chosen = self._cover([])
        best = (int((~self._covered(chosen)).sum()), self._value(chosen))
        # Each stack removed and replaced, then each pair of stacks side by side, until nothing improves
        improved = True
        while improved:
            improved = False
            pairs = [
                pair
                for pair in itertools.combinations(chosen, 2)
                if np.linalg.norm(self.points[list(pair[0])] - self.points[list(pair[1])], axis=1).min() < PAIR_DISTANCE
            ]
            for removed in [*((path,) for path in chosen), *pairs]:
                if any(path not in chosen for path in removed):
                    continue
                candidate = self._cover([path for path in chosen if path not in removed])
                key = (int((~self._covered(candidate)).sum()), self._value(candidate))
                if key < (best[0], best[1] - 1.0):
                    chosen, best, improved = candidate, key, True
        stacks = [
            Stack({level: tuple(float(x) for x in self.points[place]) for level, place in enumerate(path)})
            for path in chosen
        ]
        for stack in stacks:
            if len(stack.positions) > 1 and self._over_access(np.array([stack.positions[0]]))[0]:
                del stack.positions[0]
        missed = []
        for index, (level, dwelling, name, room) in enumerate(self.wet):
            serving = [
                (math.dist(self.points[path[level]], self.branches[(path[level], index)]), rank)
                for rank, path in enumerate(chosen)
                if self.reached[path[level], index]
            ]
            if not serving:
                missed.append((level, dwelling, name))
                continue
            _, rank = min(serving)
            place = chosen[rank][level]
            branch = (tuple(self.points[place]), self.branches[(place, index)])
            stacks[rank].served.setdefault(level, []).append((dwelling, name, branch))
        drainage = Drainage([stack for stack in stacks if stack.served], missed, best[1])
        if missed:
            rooms = ", ".join(f"{name} at +{level}" for level, _, name in missed)
            drainage.issues.append(DesignIssue("drainage", f"no stack within the reach of: {rooms}", blocking=False))
        if drainage.offsets:
            drainage.issues.append(
                DesignIssue("drainage", f"{drainage.offsets} offsets of the stacks in false ceilings", blocking=False)
            )
        return drainage
