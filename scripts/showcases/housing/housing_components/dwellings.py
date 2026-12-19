"""
Dwellings of the building: each floor cut into dwellings served by the cores, along corridors or from the landings.

Each part of a floor is cut across its length into bays of 2.50 m, the width of a slot of the car park: on the lines
of the grid of the structure when they cross the floor, so that the walls between the dwellings can stand on its
bearing walls. The bays of a core go to its landing; the other bays go to the nearest core, in runs from it to the
ends of the floor. A run is laid out:

- with dwellings through the floor (traversants), from façade to façade, when the floor is not too deep: the first
  one opens on the landing, the last one at the end of a corridor;
- with a corridor along the run, from the landing, between two rows of dwellings on one façade each (mono-orientés),
  or along one row of dwellings where the floor is too thin for two;
- the corridor ending at a dwelling through the floor, its door at the end of the corridor.

The length of the corridor of each run is the one whose dwellings sell best, under the distance from the doors to the
stair that the fire safety allows (see housing_components/cores.py). Along the corridor, the bays of each row are
grouped into dwellings by dynamic programming, each dwelling of a type (T1 to T5) by its living area, valued at its
price (see housing_components/economics.py) weighted to follow the mix of the program. The corridors take floor area
that does not sell, the cost of serving the dwellings with fewer cores: the layouts of the dwellings on each option of
the cores give the global optimizer the area that sells against the cost of the stairs and lifts.

The ground floor keeps the hall of each core, the bike room and the room of the bins, and loses the place of the
access to the car park.
"""

import math
from dataclasses import dataclass, field

import numpy as np

import design3d
import design3d.wires as d3dw
from design3d.core import Assembly
from design3d.faces import PlaneFace3D
from design3d.shells import OpenShell3D
from design3d.surfaces import Plane3D, Surface2D
from housing_components import costs
from housing_components.building import Building
from housing_components.cores import (
    DOOR_TO_STAIR,
    CoreLayout,
    core_inside,
    door_family,
    floor_parts,
    longest_door_distance,
)
from housing_components.economics import THROUGH_PREMIUM, TYPE_PRICES
from housing_components.facades import FacadeEdge, FacadeRules, windowed_length
from housing_components.interiors import plan
from housing_components.issues import DesignIssue
from housing_components.options import DesignOption
from housing_components.program import DWELLING_TYPES, Program
from housing_components.shapes import StreetFrame, merged, signed_area

# Width of the bays: a slot of the car park
BAY = 2.5
# Width of the corridors, the doors of the dwellings on their sides
CORRIDOR_WIDTH = 1.4
# Depth of the dwellings on one façade, at least; depth of the floor through which a dwelling still lives
MONO_MIN_DEPTH = 5.0
THROUGH_MAX_DEPTH = 15.0
# Widest dwelling, in bays
MAX_BAYS = 6
# Bays of the dwelling at the end of a corridor
END_BAYS = (1, 2, 3)
# Living area of a dwelling over its gross area: its walls, its partitions and its ducts
LIVING_RATIO = 0.9
# Living area of each dwelling type, from (included) and up to (excluded), in m2
TYPE_AREAS = {"T1": (22.0, 38.0), "T2": (38.0, 55.0), "T3": (55.0, 74.0), "T4": (74.0, 92.0), "T5": (92.0, 125.0)}
# Distance of the door of a dwelling from the end of its side on the corridor
DOOR_OFFSET = 1.0
# Ground floor: hall of each core, room of the bins per dwelling (at least 8 m2)
HALL_AREA = 15.0
BINS_AREA_PER_DWELLING = 0.25
# Area of a bay given up (storage of the common parts) is worth this share of its area, against dwellings
LOST_VALUE = -0.2
# Rounds of the weights of the dwelling types towards the mix of the program
MIX_ROUNDS = 6
# Bays of the ground floor blocked by the access of the car park beyond this share of their area
BLOCKED_SHARE = 0.25
PLAN_OPACITY = 0.5
WINDOW_COLOR = (0.25, 0.55, 0.85)
PARTITION_COLOR = (0.95, 0.95, 0.92)
SEPARATING_WALL_COLOR = (0.55, 0.55, 0.55)
WALL_OPACITY = 0.9
# Height of the separating walls and of the partitions, under the slab above
WALL_HEIGHT = 2.5
DOOR_HEIGHT = 2.04
DOOR_COLOR = (0.55, 0.38, 0.22)
ROOM_LABELS = {"living room": "living", "bedroom": "bed", "bathroom": "bath", "storage": "stor."}
TYPE_COLORS = {
    "T1": (0.99, 0.85, 0.55),
    "T2": (0.98, 0.70, 0.40),
    "T3": (0.60, 0.80, 0.50),
    "T4": (0.45, 0.65, 0.85),
    "T5": (0.65, 0.50, 0.80),
}
CORRIDOR_COLOR = (0.75, 0.75, 0.75)
COMMON_COLOR = (0.55, 0.55, 0.55)


def dwelling_type(living_area: float) -> str | None:
    """Type of a dwelling from its living area; None if no type has this area."""
    for kind, (low, high) in TYPE_AREAS.items():
        if low <= living_area < high:
            return kind
    return None


def clip_half(polygon: np.ndarray, coordinate: int, value: float, above: bool) -> np.ndarray:
    """Part of a polygon on one side of an axis-parallel line (Sutherland-Hodgman, the polygon may be concave)."""
    if len(polygon) == 0:
        return polygon
    side = polygon[:, coordinate] - value if above else value - polygon[:, coordinate]
    points = []
    for index, point in enumerate(polygon):
        following = (index + 1) % len(polygon)
        if side[index] >= 0.0:
            points.append(point)
        if (side[index] >= 0.0) != (side[following] >= 0.0):
            ratio = side[index] / (side[index] - side[following])
            points.append(point + ratio * (polygon[following] - point))
    return np.array(points) if len(points) >= 3 else np.zeros((0, 2))


def largest_rectangle(pieces: list[np.ndarray]) -> tuple[float, float, float, float]:
    """
    Largest axis-parallel rectangle (x_min, y_min, x_max, y_max) inside pieces of a floor, its sides on their
    coordinates: the box of the pieces, but where a core cuts a notch in it.
    """
    gross = sum(area(piece) for piece in pieces)
    points = np.concatenate(pieces)
    (x_min, y_min), (x_max, y_max) = points.min(axis=0), points.max(axis=0)
    if gross >= (x_max - x_min) * (y_max - y_min) - 0.05:
        return x_min, y_min, x_max, y_max
    xs = sorted({round(x, 3) for x in points[:, 0]})
    ys = sorted({round(y, 3) for y in points[:, 1]})
    candidates = sorted(
        (
            ((xb - xa) * (yb - ya), xa, ya, xb, yb)
            for i, xa in enumerate(xs)
            for xb in xs[i + 1 :]
            for j, ya in enumerate(ys)
            for yb in ys[j + 1 :]
        ),
        reverse=True,
    )
    for box_area, xa, ya, xb, yb in candidates:
        covered = sum(area(clip_box(piece, xa, xb, ya, yb)) for piece in pieces)
        if covered >= box_area - 0.05:
            return xa, ya, xb, yb
    return x_min, y_min, x_max, y_max


def openings(segments: list[tuple], doors: list[tuple]) -> list[tuple]:
    """Segments of walls ((u, v), (u, v)) cut at the doors that stand on them."""
    result = []
    for start, end in segments:
        start, end = np.asarray(start, dtype=float), np.asarray(end, dtype=float)
        length = float(np.linalg.norm(end - start))
        if length < 1e-6:
            continue
        direction = (end - start) / length
        normal = np.array([-direction[1], direction[0]])
        gaps = []
        for door_start, door_end in doors:
            a, b = np.asarray(door_start, dtype=float) - start, np.asarray(door_end, dtype=float) - start
            if abs(a @ normal) > 0.05 or abs(b @ normal) > 0.05:
                continue
            low, high = sorted((a @ direction, b @ direction))
            if high > 0.0 and low < length:
                gaps.append((max(low, 0.0), min(high, length)))
        position = 0.0
        for low, high in sorted(gaps) + [(length, length)]:
            if low - position > 0.05:
                result.append((tuple(start + position * direction), tuple(start + low * direction)))
            position = max(position, high)
    return result


def clip_box(polygon: np.ndarray, x_min: float, x_max: float, y_min: float, y_max: float) -> np.ndarray:
    """Part of a polygon in an axis-parallel box."""
    for coordinate, value, above in ((0, x_min, True), (0, x_max, False), (1, y_min, True), (1, y_max, False)):
        polygon = clip_half(polygon, coordinate, value, above)
    return polygon


def area(polygon: np.ndarray) -> float:
    """Area of a polygon."""
    return abs(signed_area(polygon)) if len(polygon) >= 3 else 0.0


def outlines(pieces: list[np.ndarray]) -> list[np.ndarray]:
    """Outlines of the union of pieces side by side (the bays of a dwelling), counterclockwise."""
    loops = [piece if signed_area(piece) > 0.0 else piece[::-1] for piece in pieces if area(piece) > 0.01]
    return [np.array(outer) for outer, _ in merged(loops, digits=3)]


@dataclass
class Dwelling:
    """
    Dwelling of the building.

    :param level: level of its floor.
    :param kind: type, T1 to T5.
    :param pieces: outlines (u, v) of the dwelling, in the street frame.
    :param gross_area: area inside its outlines.
    :param through: whether it opens on two opposite façades (traversant).
    :param door_distance: distance of its door from the stair of its core.
    :param core: index of its core.
    :param top: whether it is on a top floor (attic or mansard roof).
    """

    level: int
    kind: str
    pieces: list[np.ndarray]
    gross_area: float
    through: bool
    door_distance: float
    core: int
    top: bool = False
    social: bool = False
    price: float = 0.0
    layout: str = ""
    rooms: list[tuple[str, np.ndarray]] = field(default_factory=list)
    windows: list[tuple] = field(default_factory=list)
    doors: list[tuple] = field(default_factory=list)
    partitions: float = 0.0
    glazing: float = 0.0
    interior_issues: list[str] = field(default_factory=list)
    partition_walls: list[tuple] = field(default_factory=list)

    @property
    def living_area(self) -> float:
        """Living area (surface habitable)."""
        return LIVING_RATIO * self.gross_area


@dataclass
class DwellingLayout:
    """
    Dwellings of the building on an option of its cores.

    :param cores: cores serving the dwellings.
    :param dwellings: dwellings, from the ground floor up.
    :param corridors: outlines of the corridors, by level.
    :param commons: outlines of the common rooms of the ground floor and of the bays given up, by level.
    :param separating_walls: walls between the dwellings and along the corridors, by level, segments ((u, v), (u, v)).
    :param family: fire safety family from the farthest door, None if no family allows it.
    :param floor_height: floor to floor height, for the walls.
    :param issues: issues of the layout.
    """

    cores: CoreLayout
    dwellings: list[Dwelling]
    corridors: dict[int, list[np.ndarray]]
    commons: dict[int, list[np.ndarray]]
    separating_walls: dict[int, list[tuple]]
    family: str | None
    floor_height: float
    issues: list[DesignIssue] = field(default_factory=list)

    @property
    def feasible(self) -> bool:
        """Whether the layout has no blocking issue."""
        return not any(issue.blocking for issue in self.issues)

    @property
    def living_area(self) -> float:
        """Living area of the dwellings."""
        return sum(dwelling.living_area for dwelling in self.dwellings)

    @property
    def corridor_area(self) -> float:
        """Area of the corridors."""
        return sum(area(piece) for pieces in self.corridors.values() for piece in pieces)

    @property
    def common_area(self) -> float:
        """Area of the common rooms and of the bays given up."""
        return sum(area(piece) for pieces in self.commons.values() for piece in pieces)

    @property
    def counts(self) -> dict[str, int]:
        """Number of dwellings of each type."""
        return {kind: sum(1 for dwelling in self.dwellings if dwelling.kind == kind) for kind in DWELLING_TYPES}

    @property
    def max_door_distance(self) -> float:
        """Farthest door from a stair."""
        return max((dwelling.door_distance for dwelling in self.dwellings), default=0.0)

    @property
    def through_share(self) -> float:
        """Share of the dwellings through the floor."""
        return sum(1 for dwelling in self.dwellings if dwelling.through) / max(len(self.dwellings), 1)

    @property
    def max_per_landing(self) -> int:
        """Most dwellings served by a core on a floor."""
        loads = {}
        for dwelling in self.dwellings:
            loads[(dwelling.core, dwelling.level)] = loads.get((dwelling.core, dwelling.level), 0) + 1
        return max(loads.values(), default=0)

    def smoke_control(self) -> tuple[float, float]:
        """Costs of construction and of maintenance per year of the smoke control of the corridors (3rd family B)."""
        if self.family != "3rd family B":
            return 0.0, 0.0
        levels = sum(1 for pieces in self.corridors.values() if pieces)
        construction = costs.SMOKE_CONTROL_COST * len(self.cores.cores) + costs.SMOKE_CONTROL_LEVEL_COST * levels
        return construction, costs.SMOKE_CONTROL_MAINTENANCE * len(self.cores.cores)

    @property
    def name(self) -> str:
        """Name of the layout."""
        return f"{len(self.cores.cores)} core(s), {self.family or 'no fire safety family'}"

    def option(self) -> DesignOption:
        """Option of the dwellings and their cores proposed to the global optimizer."""
        cores_construction, cores_yearly = self.cores.costs()
        smoke_construction, smoke_yearly = self.smoke_control()
        return DesignOption(
            "dwellings",
            self.name,
            cores_construction + smoke_construction,
            cores_yearly + smoke_yearly,
            {
                "dwellings": len(self.dwellings),
                "living area": self.living_area,
                "corridor area": self.corridor_area,
                "through share": self.through_share,
                "dwellings per landing": self.max_per_landing,
                "door to stair distance": self.max_door_distance,
            },
            self,
            [issue for issue in self.issues if not issue.blocking],
        )

    def report(self) -> str:
        """One line report of the layout."""
        mix = ", ".join(f"{count} {kind}" for kind, count in self.counts.items() if count)
        return (
            f"{self.name}: {len(self.dwellings)} dwellings ({mix}), {self.living_area:.0f} m2 of living area, "
            f"{self.corridor_area:.0f} m2 of corridors, {self.through_share:.0%} through, "
            f"{self.max_per_landing} per landing at most, doors at {self.max_door_distance:.1f} m of a stair at most; "
            f"{sum(d.partitions for d in self.dwellings):.0f} m of partitions, "
            f"{sum(d.glazing for d in self.dwellings):.0f} m2 of windows"
        )

    def volumes(self, frame: StreetFrame, altitude) -> list:
        """
        Assemblies of the levels, from the ground floor up: in each, an assembly per dwelling (its rooms on the
        floor, its partitions, doors and windows), then the corridors, the common rooms and the separating walls.
        """

        def face(plane, outline) -> PlaneFace3D:
            polygon = d3dw.ClosedPolygon2D([design3d.Point2D(u, v) for u, v in outline])
            return PlaneFace3D(plane, Surface2D(polygon, []))

        def vertical(start, end, bottom: float, height: float) -> PlaneFace3D:
            # Vertical face on a segment of the plan: a window in the plane of its façade, a door, a wall
            origin = frame.to_site(design3d.Point2D(*start))
            along = frame.vector3d(end[0] - start[0], end[1] - start[1])
            length = along.norm()
            along = along / length
            plane = Plane3D(
                design3d.Frame3D(
                    design3d.Point3D(origin.x, origin.y, bottom), along, design3d.Z3D, along.cross(design3d.Z3D)
                )
            )
            rectangle = d3dw.ClosedPolygon2D(
                [
                    design3d.Point2D(0.0, 0.0),
                    design3d.Point2D(length, 0.0),
                    design3d.Point2D(length, height),
                    design3d.Point2D(0.0, height),
                ]
            )
            return PlaneFace3D(plane, Surface2D(rectangle, []))

        def walls(segments, bottom: float, height: float) -> list[PlaneFace3D]:
            return [vertical(start, end, bottom, height) for start, end in segments if math.dist(start, end) > 0.1]

        def assembly(components: list, name: str) -> Assembly:
            return Assembly(components, [design3d.OXYZ] * len(components), name=name)

        levels = sorted(
            {dwelling.level for dwelling in self.dwellings}
            | set(self.corridors)
            | set(self.commons)
            | set(self.separating_walls)
        )
        assemblies = []
        for level in levels:
            floor = altitude(level)
            plane = Plane3D(frame.frame3d(floor + 0.05))
            components = []
            for index, dwelling in enumerate(self.dwellings, start=1):
                if dwelling.level != level:
                    continue
                name = (
                    f"{dwelling.kind} +{dwelling.level}.{index}"
                    + (" (social)" if dwelling.social else "")
                    + f", {dwelling.living_area:.0f} m2, {dwelling.price / 1000:.0f} k€"
                )
                parts = []
                # The rooms of the dwelling, each named with its area, or its outline if it was not laid out
                rooms = dwelling.rooms or [("floor", outline) for outline in outlines(dwelling.pieces)]
                for room_name, room in rooms:
                    if area(room) > 0.1:
                        parts.append(
                            OpenShell3D(
                                [face(plane, room)],
                                color=TYPE_COLORS[dwelling.kind],
                                alpha=PLAN_OPACITY,
                                name=f"{room_name}, {area(room):.1f} m2",
                            )
                        )
                for faces, color, opacity, part_name in (
                    (
                        walls(openings(dwelling.partition_walls, dwelling.doors), floor + 0.05, WALL_HEIGHT),
                        PARTITION_COLOR,
                        WALL_OPACITY,
                        "Partitions",
                    ),
                    (walls(dwelling.doors, floor + 0.05, DOOR_HEIGHT), DOOR_COLOR, 1.0, "Doors"),
                    (
                        [
                            vertical(start, end, floor + (0.05 if height > 2.0 else 0.9), height)
                            for start, end, height in dwelling.windows
                            if math.dist(start, end) > 0.1
                        ],
                        WINDOW_COLOR,
                        0.6,
                        "Windows",
                    ),
                ):
                    if faces:
                        parts.append(OpenShell3D(faces, color=color, alpha=opacity, name=part_name))
                if parts:
                    components.append(assembly(parts, name))
            for pieces, color, name in (
                (self.corridors.get(level, []), CORRIDOR_COLOR, "Corridors"),
                (self.commons.get(level, []), COMMON_COLOR, "Common rooms"),
            ):
                faces = [face(plane, outline) for outline in outlines(pieces) if area(outline) > 0.1]
                if faces:
                    components.append(OpenShell3D(faces, color=color, alpha=PLAN_OPACITY, name=name))
            entrances = [door for dwelling in self.dwellings if dwelling.level == level for door in dwelling.doors]
            faces = walls(openings(self.separating_walls.get(level, []), entrances), floor + 0.05, WALL_HEIGHT)
            if faces:
                components.append(
                    OpenShell3D(faces, color=SEPARATING_WALL_COLOR, alpha=WALL_OPACITY, name="Separating walls")
                )
            if components:
                assemblies.append(assembly(components, f"Level +{level}"))
        return assemblies

    def plot(self, ax, frame: StreetFrame, level: int, title: str = "", rooms: bool = False):
        """
        Plan of the dwellings of a level on the plan of the site, colored by type, with their separating walls,
        partitions, doors and windows; the names and areas of the rooms if asked.
        """

        def line(start, end, **kwargs):
            a, b = frame.to_site(design3d.Point2D(*start)), frame.to_site(design3d.Point2D(*end))
            ax.plot([a.x, b.x], [a.y, b.y], solid_capstyle="butt", **kwargs)

        def fill(piece, **kwargs):
            points = [frame.to_site(design3d.Point2D(u, v)) for u, v in piece]
            ax.fill([point.x for point in points], [point.y for point in points], **kwargs)

        for dwelling in self.dwellings:
            if dwelling.level != level:
                continue
            shapes = outlines(dwelling.pieces)
            for outline in shapes:
                fill(outline, facecolor=TYPE_COLORS[dwelling.kind], edgecolor="0.2", lw=0.6, zorder=5)
            largest = max(shapes, key=area)
            middle = frame.to_site(design3d.Point2D(*largest.mean(axis=0)))
            ax.text(
                middle.x,
                middle.y,
                dwelling.kind + ("s" if dwelling.social else ""),
                fontsize=10 if rooms else 5,
                fontweight="bold" if rooms else "normal",
                ha="center",
                va="center",
                zorder=7,
            )
            # Partitions, entrance and interior doors as gaps, windows in blue on the façades
            for start, end in dwelling.partition_walls:
                line(start, end, color="0.25", lw=0.5, zorder=6)
            for start, end, _ in dwelling.windows:
                line(start, end, color=WINDOW_COLOR, lw=1.6, zorder=6.5)
            for start, end in dwelling.doors:
                line(start, end, color="white", lw=1.2, zorder=6.6)
            if rooms:
                for name, room in dwelling.rooms:
                    room_area = area(room)
                    if name == "passage" or room_area < 1.5:
                        continue
                    middle = frame.to_site(design3d.Point2D(*room.mean(axis=0)))
                    ax.text(
                        middle.x,
                        middle.y,
                        f"{ROOM_LABELS.get(name, name)}\n{room_area:.1f}",
                        fontsize=6,
                        ha="center",
                        va="center",
                        zorder=7,
                    )
        for start, end in self.separating_walls.get(level, []):
            line(start, end, color="black", lw=1.0, zorder=6.4)
        for piece in self.corridors.get(level, []):
            fill(piece, facecolor=CORRIDOR_COLOR, edgecolor="none", zorder=5)
        for piece in self.commons.get(level, []):
            fill(piece, facecolor=COMMON_COLOR, edgecolor="none", zorder=5)
        for core in self.cores.cores:
            if core.bottom_level <= level <= core.top_level:
                fill(np.array([(p.x, p.y) for p in core.rectangle.outline()]), facecolor="tab:red", zorder=6)
        if title:
            ax.set_title(title, fontsize=8)
        ax.set_aspect("equal")


@dataclass
class _Bay:
    """
    Bay of a part of a floor, in the frame (x, y) of the part: x along it, y across it.

    :param core: ordinates (y_min, y_max) of the core standing in the bay, if any.
    """

    x_min: float
    x_max: float
    piece: np.ndarray
    area: float
    y_min: float
    y_max: float
    blocked: bool = False
    core: tuple[float, float] | None = None

    @property
    def middle(self) -> float:
        """Abscissa of the middle of the bay."""
        return 0.5 * (self.x_min + self.x_max)

    def pieces(self, y_min: float = -math.inf, y_max: float = math.inf) -> list[np.ndarray]:
        """Pieces of the bay between two ordinates, out of its core."""
        if self.core is None:
            ranges = [(y_min, y_max)]
        else:
            ranges = [(y_min, min(y_max, self.core[0])), (max(y_min, self.core[1]), y_max)]
        pieces = [clip_box(self.piece, -math.inf, math.inf, low, high) for low, high in ranges if high > low]
        return [piece for piece in pieces if area(piece) > 0.01]


class DwellingDesigner:
    """
    Designer of the dwellings of a building on its cores.

    :param building: mass of the building.
    :param frame: street frame of the car park and of the cores.
    :param program: program of the developer, whose mix the dwellings follow.
    :param grid: lines of the structure (axis, phase), to put the walls between the dwellings on them.
    :param ground_obstacles: shapes of the ground floor taken by the access of the car park.
    :param common_area: area of the common rooms of the ground floor besides the halls (bike room and bins).
    :param prices: function giving the price of a dwelling, to value the layouts.
    """

    def __init__(
        self,
        building: Building,
        frame: StreetFrame,
        program: Program,
        grid: tuple[int, float] | None = None,
        ground_obstacles: list = (),
        common_area: float = 0.0,
    ):
        self.building = building
        self.frame = frame
        self.program = program
        self.grid = grid
        self.ground_obstacles = list(ground_obstacles)
        self.common_area = common_area + BINS_AREA_PER_DWELLING * program.dwellings
        self.parts = [floor_parts(frame, floor.polygons) for floor in building.floors]
        self.facades = FacadeRules(building, frame)
        self._edges = []
        self._edges_key = ()
        # Interiors of the groups of pieces already laid out, by the façades of their part, their pieces and door
        self._interiors = {}

    # Layout of a run of bays

    def _interior(self, pieces: list[np.ndarray], door: str, weights: dict) -> tuple | None:
        """
        Best dwelling in pieces of bays, its entrance door on a side of their box (S, N, W or E): its type by its
        area or the type under it, laid out with the windows that the PLU allows on the sides of its box, as
        (value, type, interior, box); None if no type has a viable interior.
        """
        key = (self._edges_key, tuple(tuple(np.round(piece, 2).ravel()) for piece in pieces), door)
        if key not in self._interiors:
            self._interiors[key] = self._interiors_of(pieces, door)
        found = self._interiors[key]
        if found is None:
            return None
        gross, filled, corner, interiors = found
        best = None
        for candidate, interior in interiors:
            value = LIVING_RATIO * gross * TYPE_PRICES[candidate] * weights[candidate] * interior.quality * filled
            if interior.through:
                value *= 1.0 + THROUGH_PREMIUM
            if best is None or value > best[0]:
                best = (value, candidate, interior, corner)
        return best

    def _interiors_of(self, pieces: list[np.ndarray], door: str) -> tuple | None:
        """
        Viable interiors of a dwelling in pieces of bays, of the type of its area and of the type under it: (gross
        area, share of it in the rectangle laid out, corner of the rectangle, [(type, interior)]), None if none.
        """
        gross = sum(area(piece) for piece in pieces)
        kind = dwelling_type(LIVING_RATIO * gross)
        if kind is None:
            return None
        x0, y0, x1, y1 = largest_rectangle(pieces)
        # The rooms are laid out in the largest rectangle of the pieces, out of the notch of a core: the rest of the
        # area, an entry or a closet around the core, is worth half
        filled = 0.5 + 0.5 * (x1 - x0) * (y1 - y0) / gross
        windows = {
            "S": windowed_length(self._edges, (0.0, -1.0), y0, x0, x1, 0),
            "N": windowed_length(self._edges, (0.0, 1.0), y1, x0, x1, 0),
            "W": windowed_length(self._edges, (-1.0, 0.0), x0, y0, y1, 1),
            "E": windowed_length(self._edges, (1.0, 0.0), x1, y0, y1, 1),
        }
        index = DWELLING_TYPES.index(kind)
        interiors = []
        for candidate in DWELLING_TYPES[max(index - 1, 0) : index + 1]:
            interior = plan(candidate, x1 - x0, y1 - y0, windows, door)
            if interior is not None:
                interiors.append((candidate, interior))
        return (gross, filled, (x0, y0), interiors) if interiors else None

    def _side(self, pieces: list[list[np.ndarray]], door: str, weights: dict) -> tuple[float, list[tuple]]:
        """
        Dwellings along a row of bays (the pieces of each bay on one side of the corridor), their doors on a side:
        the value of the best grouping and its groups (start, end, dwelling), a dwelling None for a bay given up.
        """
        areas = [sum(area(piece) for piece in bay) for bay in pieces]
        count = len(areas)
        best = [-math.inf] * (count + 1)
        best[0] = 0.0
        choice = [None] * (count + 1)
        for end in range(1, count + 1):
            for width in range(1, min(MAX_BAYS, end) + 1):
                start = end - width
                if best[start] == -math.inf:
                    continue
                group = [piece for bay in pieces[start:end] for piece in bay]
                dwelling = self._interior(group, door, weights) if group else None
                if dwelling is not None:
                    value = dwelling[0]
                elif width == 1:
                    value = LOST_VALUE * areas[start]
                else:
                    continue
                if best[start] + value > best[end]:
                    best[end], choice[end] = best[start] + value, (start, dwelling)
        groups, end = [], count
        while end > 0:
            start, dwelling = choice[end]
            groups.append((start, end, dwelling))
            end = start
        return best[count], groups[::-1]

    def _run(self, bays: list[_Bay], core_bays: int, core_y: tuple, allowed: float, weights: dict) -> dict | None:
        """
        Layout of a run of bays from a core, the bays of the core first, then the others outwards, with the doors
        within the allowed distance from the stair: the far bays out of reach are given up to the common parts.
        """
        fallback = None
        for kept in range(len(bays), core_bays - 1, -1):
            layout = self._run_length(bays[:kept], core_bays, core_y, allowed, weights)
            if layout is None:
                continue
            layout["given up"] = [piece for bay in bays[kept:] for piece in bay.pieces()]
            if layout["door"] <= allowed + 1e-6:
                return layout
            fallback = fallback or layout
        return fallback

    def _run_length(self, bays: list[_Bay], core_bays: int, core_y: tuple, allowed: float, weights: dict):
        """
        Layout of a run of bays: the corridor length whose dwellings are worth the most with their doors within the
        allowed distance (else the shortest doors).
        """
        if not bays:
            return None
        others = bays[core_bays:] or bays
        low = float(np.median([bay.y_min for bay in others]))
        high = float(np.median([bay.y_max for bay in others]))
        depth = high - low
        middle = 0.5 * (core_y[0] + core_y[1])
        if depth >= 2 * MONO_MIN_DEPTH + CORRIDOR_WIDTH:
            center = min(
                max(middle, low + MONO_MIN_DEPTH + 0.5 * CORRIDOR_WIDTH), high - MONO_MIN_DEPTH - 0.5 * CORRIDOR_WIDTH
            )
            band = (center - 0.5 * CORRIDOR_WIDTH, center + 0.5 * CORRIDOR_WIDTH)
        elif middle - low < high - middle:
            band = (low - 1.0, low + CORRIDOR_WIDTH)
        else:
            band = (high - CORRIDOR_WIDTH, high + 1.0)
        count = len(bays) - core_bays
        lengths = {count}
        if depth <= THROUGH_MAX_DEPTH:
            lengths |= {0} if count <= max(END_BAYS) else {count - end for end in END_BAYS}
        best = None
        for length in sorted(lengths):
            layout = self._corridor(bays, core_bays, length, band, weights)
            if layout is None:
                continue
            within = layout["door"] <= allowed + 1e-6
            key = (within, layout["value"] if within else -layout["door"])
            if best is None or key > best[0]:
                best = (key, layout)
        return best[1] if best is not None else None

    def _corridor(self, bays: list[_Bay], core_bays: int, length: int, band: tuple, weights: dict) -> dict | None:
        """
        Layout of a run with a corridor along its first bays past the core, and a dwelling through the floor at its
        end; without corridor, the dwelling through the floor wraps the core.
        """
        dwellings, corridors, walls = [], [], []
        value, door = 0.0, 0.0
        served = core_bays + length if length else 0
        for side, (y_min, y_max) in (("back", (-math.inf, band[0])), ("front", (band[1], math.inf))):
            pieces = [bay.pieces(y_min, y_max) for bay in bays[:served]]
            if sum(area(piece) for bay in pieces for piece in bay) < 1.0:
                continue
            side_value, groups = self._side(pieces, "N" if side == "back" else "S", weights)
            value += side_value
            for start, end, dwelling in groups:
                group = [piece for bay in pieces[start:end] for piece in bay]
                if dwelling is None:
                    dwellings.append(("lost", group))
                    continue
                distance = max(start - core_bays, 0) * BAY + DOOR_OFFSET
                door = max(door, distance)
                dwellings.append((dwelling[1], group, dwelling[2].through, distance, dwelling[2], dwelling[3]))
                if end < served:
                    x = bays[end].x_min if bays[end].x_min > bays[start].x_min else bays[end].x_max
                    walls.append(((x, max(y_min, bays[end].y_min)), (x, min(y_max, bays[end].y_max))))
            y = band[0] if side == "back" else band[1]
            corridor_bays = bays[core_bays:served]
            if corridor_bays:
                xs = [bay.x_min for bay in corridor_bays] + [bay.x_max for bay in corridor_bays]
                walls.append(((min(xs), y), (max(xs), y)))
        for bay in bays[core_bays:served]:
            corridor = clip_box(bay.piece, -math.inf, math.inf, band[0], band[1])
            if area(corridor) > 0.01:
                corridors.append(corridor)
        if served < len(bays):
            pieces = [piece for bay in bays[served:] for piece in bay.pieces()]
            near_core = bays[served].x_min < bays[-1].x_min
            dwelling = self._interior(pieces, "W" if near_core else "E", weights)
            if dwelling is None:
                return None
            value += dwelling[0]
            distance = length * BAY + (DOOR_OFFSET if length == 0 else 0.0)
            door = max(door, distance)
            dwellings.append((dwelling[1], pieces, dwelling[2].through, distance, dwelling[2], dwelling[3]))
            if served:
                bay = bays[served]
                x = bay.x_min if bay.x_min > bays[0].x_min else bay.x_max
                walls.append(((x, bay.y_min), (x, bay.y_max)))
        return {"value": value, "door": door, "dwellings": dwellings, "corridors": corridors, "walls": walls}

    # Layout of a floor

    def _bays(self, polygon: np.ndarray, axis: int, phase: float, ground: bool) -> list[_Bay]:
        """Bays of a part of a floor, in its frame (x, y)."""
        x_min, x_max = polygon[:, 0].min(), polygon[:, 0].max()
        start = phase + BAY * math.floor((x_min - phase) / BAY + 1e-6)
        bays = []
        for x0 in np.arange(start, x_max - 1e-6, BAY):
            piece = clip_box(polygon, x0, x0 + BAY, -math.inf, math.inf)
            piece_area = area(piece)
            if piece_area < 1.0:
                continue
            bay = _Bay(x0, x0 + BAY, piece, piece_area, piece[:, 1].min(), piece[:, 1].max())
            if ground and self.ground_obstacles:
                xs = np.arange(x0 + 0.25, x0 + BAY, 0.5)
                ys = np.arange(bay.y_min + 0.25, bay.y_max, 0.5)
                grid = np.stack(np.meshgrid(xs, ys), axis=-1).reshape(-1, 2)
                uv = grid if axis == 0 else grid[:, ::-1]
                hit = np.zeros(len(uv), dtype=bool)
                for obstacle in self.ground_obstacles:
                    hit |= obstacle.contains_points(uv)
                bay.blocked = bool(len(grid)) and hit.mean() > BLOCKED_SHARE
            bays.append(bay)
        return bays

    def _runs(self, bays: list[_Bay], boxes: list[tuple]) -> tuple[dict, dict]:
        """
        Runs of the bays from each core outwards, (core, direction) -> bays, stopping at a gap or at a bay blocked
        by the access of the car park; and the bays of each core, ordered towards the run they lead.
        """
        owner = []
        for bay in bays:
            inside = [i for i, box in enumerate(boxes) if box[0] - 1e-6 <= bay.middle <= box[1] + 1e-6]
            if inside:
                bay.core = boxes[inside[0]][2:]
                owner.append(("core", inside[0]))
            else:
                gaps = [max(box[0] - bay.middle, bay.middle - box[1]) for box in boxes]
                owner.append(("run", int(np.argmin(gaps))))
        runs, core_bays = {}, {}
        for i, box in enumerate(boxes):
            for direction in (-1, 1):
                edge = box[0] if direction < 0 else box[1]
                indices = [
                    j
                    for j, bay in enumerate(bays)
                    if owner[j] == ("run", i) and (bay.middle < box[0] if direction < 0 else bay.middle > box[1])
                ]
                indices.sort(key=lambda j: abs(bays[j].middle - edge))
                run, previous = [], edge
                for j in indices:
                    near, far = (bays[j].x_max, bays[j].x_min) if direction < 0 else (bays[j].x_min, bays[j].x_max)
                    if abs(near - previous) > BAY + 1e-6 or bays[j].blocked:
                        break
                    run.append(j)
                    previous = far
                runs[(i, direction)] = run
            mine = [j for j, own in enumerate(owner) if own == ("core", i)]
            direction = 1 if runs[(i, 1)] or not runs[(i, -1)] else -1
            core_bays[i] = (direction, sorted(mine, key=lambda j: direction * bays[j].middle))
        return runs, core_bays

    def _part(self, level: int, polygon: np.ndarray, serving: list, allowed: float, weights: dict, top: bool):
        """
        Dwellings, corridors, common pieces, walls and area given up of a part of a floor, its cores (index, core)
        serving it.
        """
        extent = polygon.max(axis=0) - polygon.min(axis=0)
        axis = 0 if extent[0] >= extent[1] else 1
        xy = polygon if axis == 0 else polygon[:, ::-1]

        def to_uv(piece: np.ndarray) -> np.ndarray:
            return piece if axis == 0 else piece[:, ::-1]

        def core_box(core) -> tuple:
            rectangle = core.rectangle
            if axis == 0:
                return rectangle.u_min, rectangle.u_max, rectangle.v_min, rectangle.v_max
            return rectangle.v_min, rectangle.v_max, rectangle.u_min, rectangle.u_max

        dwellings, corridors, commons, walls = [], [], [], []
        if not serving:
            return dwellings, corridors, [to_uv(xy)], walls, area(xy)
        edges = self.facades.edges(polygon)
        if axis == 1:
            edges = [
                FacadeEdge(edge.end[::-1], edge.start[::-1], edge.kind, edge.distance, edge.windows) for edge in edges
            ]
        self._edges = edges
        self._edges_key = tuple(
            (
                round(edge.start[0], 2),
                round(edge.start[1], 2),
                round(edge.end[0], 2),
                round(edge.end[1], 2),
                edge.windows,
            )
            for edge in edges
        )
        boxes = [core_box(core) for _, core in serving]
        phase = self.grid[1] if self.grid is not None and self.grid[0] == axis else boxes[0][0]
        bays = self._bays(xy, axis, phase, level == 0)
        runs, core_bays = self._runs(bays, boxes)
        used = {j for run in runs.values() for j in run} | {j for _, mine in core_bays.values() for j in mine}
        unused = [j for j in range(len(bays)) if j not in used]
        commons.extend(to_uv(bays[j].piece) for j in unused)
        lost = sum(bays[j].area for j in unused if not bays[j].blocked)
        # The ground floor keeps its common rooms at the far ends of the longest runs
        if level == 0:
            needed = self.common_area + HALL_AREA * len(serving) - lost
            for key in sorted(runs, key=lambda key: -len(runs[key])):
                while needed > 0.0 and len(runs[key]) > 1:
                    j = runs[key].pop()
                    commons.append(to_uv(bays[j].piece))
                    needed -= bays[j].area
            lost = 0.0
        for (i, direction), run in runs.items():
            first = core_bays[i][1] if core_bays[i][0] == direction else []
            if not run and not first:
                continue
            layout = self._run([bays[j] for j in first + run], len(first), boxes[i][2:], allowed, weights)
            if layout is None:
                pieces = [piece for j in first + run for piece in bays[j].pieces()]
                commons.extend(to_uv(piece) for piece in pieces)
                lost += sum(area(piece) for piece in pieces)
                continue
            corridors.extend(to_uv(piece) for piece in layout["corridors"])
            commons.extend(to_uv(piece) for piece in layout["given up"])
            lost += sum(area(piece) for piece in layout["given up"])
            walls.extend((tuple(to_uv(np.array([a]))[0]), tuple(to_uv(np.array([b]))[0])) for a, b in layout["walls"])
            for entry in layout["dwellings"]:
                if entry[0] == "lost":
                    commons.extend(to_uv(piece) for piece in entry[1])
                    continue
                kind, pieces, through, distance, interior, (x0, y0) = entry
                dwelling = Dwelling(
                    level,
                    kind,
                    [to_uv(piece) for piece in pieces],
                    sum(area(piece) for piece in pieces),
                    through,
                    distance,
                    serving[i][0],
                    top,
                    layout=interior.layout,
                    partitions=interior.partitions,
                    glazing=interior.glazing,
                    interior_issues=list(interior.issues),
                )
                for name, (rx0, ry0, rx1, ry1) in interior.rooms:
                    room = clip_box(xy, x0 + rx0, x0 + rx1, y0 + ry0, y0 + ry1)
                    if area(room) > 0.05:
                        dwelling.rooms.append((name, to_uv(room)))

                def point(p, x0=x0, y0=y0):
                    return tuple(to_uv(np.array([[x0 + p[0], y0 + p[1]]]))[0])

                dwelling.windows = [(point(a), point(b), height) for a, b, height in interior.windows]
                dwelling.doors = [(point(a), point(b)) for a, b in interior.doors]
                dwelling.partition_walls = [(point(a), point(b)) for a, b in interior.partition_segments]
                dwellings.append(dwelling)
        return dwellings, corridors, commons, walls, lost

    def _layout(self, cores: CoreLayout, weights: dict, allowed: float) -> DwellingLayout:
        """Dwellings of the building on cores, their doors within a distance from a stair."""
        dwellings, corridors, commons, walls = [], {}, {}, {}
        lost = 0.0
        for floor, parts in zip(self.building.floors, self.parts):
            for polygon in parts:
                serving = [
                    (index, core)
                    for index, core in enumerate(cores.cores)
                    if core.bottom_level <= floor.level <= max(core.top_level, 0) and core_inside(core, polygon)
                ]
                part = self._part(floor.level, polygon, serving, allowed, weights, floor.top)
                dwellings.extend(part[0])
                corridors.setdefault(floor.level, []).extend(part[1])
                commons.setdefault(floor.level, []).extend(part[2])
                walls.setdefault(floor.level, []).extend(part[3])
                lost += part[4]
        layout = DwellingLayout(
            cores, dwellings, corridors, commons, walls, None, self.building.zone.storey_height, list(cores.issues)
        )
        layout.family = door_family(cores.family, layout.max_door_distance)
        if layout.family is None:
            layout.issues.append(
                DesignIssue(
                    "dwellings",
                    f"doors at {layout.max_door_distance:.1f} m from a stair, beyond the "
                    f"{longest_door_distance(cores.family):g} m of the {cores.family}",
                )
            )
        if lost > 0.05 * self.building.gross_area:
            layout.issues.append(
                DesignIssue("dwellings", f"{lost:.0f} m2 of floors served by no core or no dwelling", blocking=False)
            )
        return layout

    def options(self, core_options: list[CoreLayout]) -> list[DwellingLayout]:
        """
        Layouts of the dwellings on each option of the cores, with the doors at 7 m from a stair (3rd family A) and
        with the longer corridors of the 3rd family B, for buildings over R+3.
        """
        layouts = []
        for cores in core_options:
            families = ["2nd family"] if cores.family == "2nd family" else ["3rd family A", "3rd family B"]
            seen = set()
            for family in families:
                layout = self.design(cores, family)
                key = (layout.family, round(layout.living_area))
                if key not in seen:
                    seen.add(key)
                    layouts.append(layout)
        return layouts

    def design(self, cores: CoreLayout, family: str) -> DwellingLayout:
        """
        Dwellings on cores, their doors within the distance from a stair of a fire safety family, the weights of
        the types following the mix of the program in a few rounds.
        """
        allowed = DOOR_TO_STAIR[family]
        target = {kind: self.program.mix.get(kind, 0.0) / sum(self.program.mix.values()) for kind in DWELLING_TYPES}
        weights = {kind: 1.0 if target[kind] > 0.0 else 0.6 for kind in DWELLING_TYPES}
        best = None
        for _ in range(MIX_ROUNDS):
            layout = self._layout(cores, weights, allowed)
            counts = layout.counts
            total = max(sum(counts.values()), 1)
            error = sum(abs(counts[kind] / total - target[kind]) for kind in DWELLING_TYPES)
            if best is None or error < best[0]:
                best = (error, layout)
            for kind in DWELLING_TYPES:
                share = counts[kind] / total
                if target[kind] > 0.0:
                    weights[kind] *= (target[kind] / max(share, 0.02)) ** 0.5
        layout = best[1]
        if best[0] > 0.5:
            layout.issues.append(
                DesignIssue("dwellings", f"mix of the dwellings away from the program ({best[0]:.0%})", blocking=False)
            )
        return layout
