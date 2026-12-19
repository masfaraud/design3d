"""
Structure of the building: its grid, set by the car park, and its bearing walls, columns, slabs and foundations.

The car park sets the grid of the structure: its columns stand between the slots, every two slots (5.00 m) or every
three slots (7.50 m), along the edges of the aisle, and its retaining walls carry the edges of the basement. The
building above carries its floors with one of two systems:

- bearing walls: the façades, and cross walls on the lines of the grid that divide the floors in bays of 5.00 m or
  7.50 m, the slabs spanning between them; the dwellings fit their rooms in the bays;
- columns and flat slabs: the façades, and columns on the grid, the thicker slabs spanning between them; the plan of
  the dwellings is free.

The walls and the columns of the ground floor that stand over the car park, out of its walls, its columns and the
lines between them, need transfer beams under the slab of the ground floor: the façades that do not fall on the
grid, the columns or the cores out of it. The transfer beams are the issue of the structure for the other systems,
which may move their walls onto the grid, or pay for the beams.

The quantities (concrete, formwork, reinforcement by usual ratios) are counted from the elements, and priced with
the unit costs (see housing_components/costs.py). The foundations of the parts of the building out of the basement
are footings, deeper where the clays shrink and swell (Bourg-la-Reine). The structure proposes each system with each
span, for a global optimizer to trade their cost for the freedom of the plan of the dwellings.
"""

import math
from dataclasses import dataclass, field

import numpy as np

import design3d
import design3d.primitives3d as p3d
import design3d.wires as d3dw
from design3d.core import Assembly
from design3d.faces import PlaneFace3D
from design3d.shells import OpenShell3D
from design3d.surfaces import Plane3D, Surface2D
from housing_components import costs
from housing_components.access import level_altitude
from housing_components.building import Building
from housing_components.cores import CoreLayout, inside_polygon, local_polygon
from housing_components.issues import DesignIssue
from housing_components.options import DesignOption
from housing_components.shapes import StreetFrame

BEARING_WALLS, COLUMNS = "bearing walls", "columns and flat slabs"
SYSTEMS = (BEARING_WALLS, COLUMNS)
# Spans of the grid: two or three slots of the car park
SPANS = (5.0, 7.5)
SLOT_WIDTH = 2.5
# Thickness of the slabs by system and span (span over about 28 to 32)
SLAB_THICKNESS = {(BEARING_WALLS, 5.0): 0.18, (BEARING_WALLS, 7.5): 0.23, (COLUMNS, 5.0): 0.20, (COLUMNS, 7.5): 0.26}
WALL_THICKNESS = 0.18
CORE_WALL_THICKNESS = 0.20
# Openings in the façades and in the cross walls
FACADE_OPENINGS = 0.25
CROSS_WALL_OPENINGS = 0.10
# Sections of the columns of the building, by span, and of the car park (thin across the slots)
COLUMN_SIDE = {5.0: 0.25, 7.5: 0.30}
CAR_PARK_COLUMN = (0.25, 0.50)
CAR_PARK_HEIGHT = 2.7
# Section of the transfer beams
TRANSFER_SECTION = (0.50, 1.20)
# Footings under the walls and the columns out of the basement, deeper in shrinking and swelling clays
FOOTING_WIDTH = 0.6
FOOTING_DEPTH = {"low": 0.5, "medium": 0.8, "strong": 1.2}
COLUMN_FOOTING = 1.5
# Distances to tell that an element stands on a support, and spacing of the points checking the walls
SUPPORT_TOLERANCE = 0.35
CHECK_STEP = 0.5
# Largest span of the flat slabs across the lines of the car park
MAX_FLAT_SLAB_SPAN = 7.5


@dataclass
class Grid:
    """
    Grid of the structure in the street frame of the car park.

    :param axis: 0 if the lines of the span are at constant u (the slots side by side along u), else 1.
    :param phase: coordinate of a line of the span.
    :param cross: coordinates of the lines across the span (the edges of the aisle and the backs of the rows).
    """

    axis: int
    phase: float
    cross: list[float]

    def span_lines(self, span: float, low: float, high: float) -> list[float]:
        """Coordinates of the lines of a span between two bounds."""
        start = self.phase + span * math.ceil((low - self.phase) / span - 1e-9)
        return list(np.arange(start, high + 1e-9, span))


@dataclass
class Element:
    """
    Element of the structure, for its quantities.

    :param kind: slab, wall, column, transfer beam, footing.
    :param volume: volume of concrete.
    :param formwork: area of formwork.
    """

    kind: str
    volume: float
    formwork: float


def chords(polygon: np.ndarray, axis: int, value: float) -> list[tuple[float, float]]:
    """Segments of the line at a constant coordinate (u if axis is 0, else v) inside a polygon, as intervals."""
    other = 1 - axis
    crossings = []
    for start, end in zip(polygon, np.roll(polygon, -1, axis=0)):
        if (start[axis] > value) != (end[axis] > value):
            ratio = (value - start[axis]) / (end[axis] - start[axis])
            crossings.append(start[other] + ratio * (end[other] - start[other]))
    crossings.sort()
    return [(crossings[i], crossings[i + 1]) for i in range(0, len(crossings) - 1, 2)]


def point(axis: int, along: float, across: float) -> tuple[float, float]:
    """Point (u, v) of a line of the grid: its coordinate along the axis, and across."""
    return (along, across) if axis == 0 else (across, along)


@dataclass
class Structure:
    """
    Structure of the building with a system and a span.

    :param system: bearing walls, or columns and flat slabs.
    :param span: span of the grid.
    :param walls: walls of each level, segments ((u, v), (u, v)), the façades and the cross walls.
    :param columns: columns of each level, points (u, v).
    :param car_park_columns: columns of the car park, points (u, v).
    :param transfers: transfer beams under the ground floor, segments ((u, v), (u, v)).
    :param elements: elements of the structure, for its quantities.
    :param issues: issues of the structure.
    """

    system: str
    span: float
    walls: dict[int, list[tuple]]
    columns: dict[int, list[tuple]]
    car_park_columns: list[tuple]
    transfers: list[tuple]
    elements: list[Element]
    issues: list[DesignIssue] = field(default_factory=list)

    @property
    def name(self) -> str:
        """Name of the structure."""
        return f"{self.system}, span {self.span:g} m"

    @property
    def transfer_length(self) -> float:
        """Length of the transfer beams."""
        return sum(math.dist(start, end) for start, end in self.transfers)

    @property
    def concrete(self) -> float:
        """Volume of concrete."""
        return sum(element.volume for element in self.elements)

    @property
    def steel(self) -> float:
        """Mass of the reinforcement, in kg."""
        return sum(element.volume * costs.REINFORCEMENT_RATIOS[element.kind] for element in self.elements)

    def costs(self) -> tuple[float, float]:
        """Cost of construction of the structure; it costs nothing per year."""
        construction = sum(
            element.volume * costs.CONCRETE_COST + element.formwork * costs.FORMWORK_COSTS[element.kind]
            for element in self.elements
        )
        construction += self.transfer_length * costs.TRANSFER_BEAM_COST
        return construction + self.steel * costs.REINFORCEMENT_COST, 0.0

    def option(self) -> DesignOption:
        """Option of the structure proposed to the global optimizer."""
        construction, yearly = self.costs()
        return DesignOption(
            "structure",
            self.name,
            construction,
            yearly,
            {
                "bay": self.span if self.system == BEARING_WALLS else math.inf,
                "free plan": float(self.system == COLUMNS),
                "transfer beams": self.transfer_length,
                "car park columns": len(self.car_park_columns),
                "concrete": self.concrete,
                "steel": self.steel / 1000.0,
            },
            self,
            list(self.issues),
        )

    def report(self) -> str:
        """One line report of the structure."""
        construction, _ = self.costs()
        columns = sum(len(columns) for columns in self.columns.values())
        return (
            f"{self.name:<34} {construction / 1000:>5.0f} k€, {self.concrete:>5.0f} m3 of concrete, "
            f"{self.steel / 1000:>5.1f} t of steel, {columns:>3} columns, {len(self.car_park_columns):>3} in the car "
            f"park, {self.transfer_length:>5.1f} m of transfer beams"
        )

    def volumes(self, frame: StreetFrame, building: Building, levels: int) -> list:
        """
        Solids of the structure: the slabs as plane faces half transparent, the walls, the columns, the columns of
        the car park and the transfer beams.
        """

        def site3d(u: float, v: float, z: float) -> design3d.Point3D:
            site = frame.to_site(design3d.Point2D(u, v))
            return design3d.Point3D(site.x, site.y, z)

        def bar(start, end, width: float, bottom: float, height: float, color, name: str, alpha: float = 1.0):
            """Box along a segment."""
            length = math.dist(start, end)
            direction = ((end[0] - start[0]) / length, (end[1] - start[1]) / length)
            origin = site3d(start[0], start[1], bottom)
            u = frame.vector3d(*direction)
            v = frame.vector3d(-direction[1], direction[0])
            outline = d3dw.ClosedPolygon2D(
                [
                    design3d.Point2D(0.0, -0.5 * width),
                    design3d.Point2D(length, -0.5 * width),
                    design3d.Point2D(length, 0.5 * width),
                    design3d.Point2D(0.0, 0.5 * width),
                ]
            )
            frame3d = design3d.Frame3D(origin, u, v, u.cross(v))
            return p3d.ExtrudedProfile(frame3d, outline, [], height, color=color, alpha=alpha, name=name)

        solids = []
        slabs = []
        layers = [(floor.altitude, floor.polygons, f"Slab +{floor.level}") for floor in building.floors[1:]]
        for index, part in enumerate(building.parts, start=1):
            roof = building.altitude(part.envelope_part.levels) + building.zone.top_floor.height
            layers.append((roof, part.top_polygons, f"Roof {index}"))
        for altitude, polygons, name in layers:
            plane = Plane3D(
                design3d.Frame3D(design3d.Point3D(0.0, 0.0, altitude), design3d.X3D, design3d.Y3D, design3d.Z3D)
            )
            faces = [PlaneFace3D(plane, Surface2D(polygon, [])) for polygon in polygons]
            slabs.append(OpenShell3D(faces, color=(0.75, 0.75, 0.78), alpha=0.5, name=name))
        solids.append(Assembly(slabs, [design3d.OXYZ] * len(slabs), name="Slabs"))
        for floor in building.floors:
            level_solids = []
            for index, (start, end) in enumerate(self.walls.get(floor.level, []), start=1):
                if math.dist(start, end) > 0.05:
                    level_solids.append(
                        bar(
                            start,
                            end,
                            WALL_THICKNESS,
                            floor.altitude,
                            floor.height,
                            (0.62, 0.62, 0.62),
                            f"Wall +{floor.level}.{index}",
                            alpha=0.5,
                        )
                    )
            side = COLUMN_SIDE[self.span]
            for index, (u, v) in enumerate(self.columns.get(floor.level, []), start=1):
                level_solids.append(
                    bar(
                        (u - 0.5 * side, v),
                        (u + 0.5 * side, v),
                        side,
                        floor.altitude,
                        floor.height,
                        (0.45, 0.45, 0.48),
                        f"Column +{floor.level}.{index}",
                    )
                )
            if level_solids:
                solids.append(Assembly(level_solids, [design3d.OXYZ] * len(level_solids), name=f"Level +{floor.level}"))
        car_park = []
        width, depth = CAR_PARK_COLUMN
        for level in range(1, levels + 1):
            bottom = level_altitude(level)
            for index, (u, v) in enumerate(self.car_park_columns, start=1):
                car_park.append(
                    bar(
                        (u - 0.5 * width, v),
                        (u + 0.5 * width, v),
                        depth,
                        bottom,
                        CAR_PARK_HEIGHT,
                        (0.45, 0.45, 0.48),
                        f"Column -{level}.{index}",
                    )
                )
        for index, (start, end) in enumerate(self.transfers, start=1):
            if math.dist(start, end) > 0.05:
                car_park.append(
                    bar(
                        start,
                        end,
                        TRANSFER_SECTION[0],
                        -TRANSFER_SECTION[1],
                        TRANSFER_SECTION[1],
                        (0.85, 0.20, 0.20),
                        f"Transfer beam {index}",
                    )
                )
        if car_park:
            solids.append(Assembly(car_park, [design3d.OXYZ] * len(car_park), name="Car park"))
        return solids


class StructureDesigner:
    """
    Designer of the structure of a building over its car park.

    :param building: mass of the building.
    :param frame: frame of the street of the car park, in which the grid is laid out.
    :param cores: cores of the building.
    :param car_park: layout of the car park, if any, which sets the grid.
    """

    def __init__(self, building: Building, frame: StreetFrame, cores: CoreLayout | None, car_park=None):
        self.building = building
        self.frame = frame
        self.cores = cores
        self.car_park = car_park
        self.floor_polygons = {
            floor.level: [local_polygon(frame, polygon) for polygon in floor.polygons] for floor in building.floors
        }
        all_points = np.concatenate([polygon for polygons in self.floor_polygons.values() for polygon in polygons])
        self.bounds = (all_points[:, 0].min(), all_points[:, 0].max(), all_points[:, 1].min(), all_points[:, 1].max())
        self.grid = self._grid()
        self.clay_risk = building.zone.clay_risk
        self._options = None

    def _grid(self) -> Grid:
        """Grid of the car park: the lines between its slots, and the edges of its aisle and of its rows."""
        layout = self.car_park
        rows = [row for row in layout.level_rows[0] if row] if layout is not None and layout.level_rows else []
        if not rows:
            return Grid(0, self.bounds[0], [])
        slots = [slot for row in rows for slot in row]
        along_u = sum(1 for slot in slots if slot.u_max - slot.u_min < slot.v_max - slot.v_min)
        axis = 0 if 2 * along_u >= len(slots) else 1
        row = max(
            (row for row in rows if (row[0].u_max - row[0].u_min < row[0].v_max - row[0].v_min) == (axis == 0)),
            key=len,
            default=rows[0],
        )
        phase = row[0].u_min if axis == 0 else row[0].v_min
        aisle = layout.aisle
        cross = [aisle.v_min, aisle.v_max] if axis == 0 else [aisle.u_min, aisle.u_max]
        for slot in slots:
            cross.extend([slot.v_min, slot.v_max] if axis == 0 else [slot.u_min, slot.u_max])
        return Grid(axis, phase, sorted({round(value, 2) for value in cross}))

    def _car_park_columns(self, span: float) -> list[tuple]:
        """Columns of the car park on the lines of a span, inside its basement, out of its access and its core."""
        layout = self.car_park
        if layout is None:
            return []
        grid = self.grid
        basement = layout.basement.shrunk(0.4)
        low, high = (basement.u_min, basement.u_max) if grid.axis == 0 else (basement.v_min, basement.v_max)
        obstacles = [
            shape for level in range(1, layout.levels + 1) for shape in layout.access.blocked(level_altitude(level))
        ]
        if layout.access.lift is not None:
            obstacles.append(layout.access.lift.shaft.grown(0.3))
        if layout.core is not None:
            obstacles.append(layout.core.grown(0.3))
        columns = []
        for along in grid.span_lines(span, low, high):
            for across in grid.cross:
                u, v = point(grid.axis, along, across)
                if basement.contains_points(np.array([u, v])) and not any(
                    shape.contains_points(np.array([[u, v]])).any() for shape in obstacles
                ):
                    columns.append((u, v))
        return columns

    def _cross_lines(self) -> list[float]:
        """Lines across the span for the columns of the building: those of the car park, and more between them."""
        grid = self.grid
        low, high = (self.bounds[2], self.bounds[3]) if grid.axis == 0 else (self.bounds[0], self.bounds[1])
        lines = sorted({value for value in grid.cross if low < value < high} | {low, high})
        result = [lines[0]]
        for value in lines[1:]:
            gap = value - result[-1]
            parts = math.ceil(gap / MAX_FLAT_SLAB_SPAN - 1e-9)
            result.extend(result[-1] + gap * index / parts for index in range(1, parts + 1))
        return result[1:-1]

    def design(self, system: str, span: float) -> Structure:
        """Structure of a system with a span."""
        grid, building = self.grid, self.building
        low, high = (self.bounds[0], self.bounds[1]) if grid.axis == 0 else (self.bounds[2], self.bounds[3])
        span_lines = grid.span_lines(span, low, high)
        cross_lines = self._cross_lines()
        walls, columns, elements = {}, {}, []
        core_rectangles = [core.rectangle for core in self.cores.cores] if self.cores is not None else []
        for floor in building.floors:
            polygons = self.floor_polygons[floor.level]
            level_walls = [
                (tuple(start), tuple(end))
                for polygon in polygons
                for start, end in zip(polygon, np.roll(polygon, -1, axis=0))
            ]
            facade = sum(math.dist(start, end) for start, end in level_walls)
            elements.append(
                Element(
                    "wall",
                    facade * floor.height * WALL_THICKNESS * (1.0 - FACADE_OPENINGS),
                    2.0 * facade * floor.height * (1.0 - FACADE_OPENINGS),
                )
            )
            level_columns = []
            if system == BEARING_WALLS:
                cross_length = 0.0
                for along in span_lines:
                    for polygon in polygons:
                        for start, end in chords(polygon, grid.axis, along):
                            if end - start > 1.0:
                                level_walls.append((point(grid.axis, along, start), point(grid.axis, along, end)))
                                cross_length += end - start
                elements.append(
                    Element(
                        "wall",
                        cross_length * floor.height * WALL_THICKNESS * (1.0 - CROSS_WALL_OPENINGS),
                        2.0 * cross_length * floor.height * (1.0 - CROSS_WALL_OPENINGS),
                    )
                )
            else:
                for along in span_lines:
                    for across in cross_lines:
                        u, v = point(grid.axis, along, across)
                        if self._inside(polygons, u, v, 0.5) and not any(
                            rectangle.grown(0.3).contains_points(np.array([u, v])) for rectangle in core_rectangles
                        ):
                            level_columns.append((u, v))
                side = COLUMN_SIDE[span]
                elements.append(
                    Element(
                        "column",
                        len(level_columns) * side**2 * floor.height,
                        len(level_columns) * 4.0 * side * floor.height,
                    )
                )
            walls[floor.level] = level_walls
            columns[floor.level] = level_columns
            slab = "slab" if system == BEARING_WALLS else "flat slab"
            if floor.level >= 1:
                thickness = SLAB_THICKNESS[(system, span)]
                elements.append(Element(slab, floor.area * thickness, floor.area))
        roof = sum(polygon.area() for part in building.parts for polygon in part.top_polygons)
        elements.append(Element(slab, roof * SLAB_THICKNESS[(system, span)], roof))
        # Walls of the cores, all their height
        for core in self.cores.cores if self.cores is not None else []:
            height = (core.top_level - core.bottom_level + 1) * building.zone.storey_height
            perimeter = 2.0 * (
                core.rectangle.u_max - core.rectangle.u_min + core.rectangle.v_max - core.rectangle.v_min
            )
            elements.append(Element("wall", perimeter * height * CORE_WALL_THICKNESS, 2.0 * perimeter * height))
        car_park_columns = self._car_park_columns(span)
        transfers, extra = self._transfers(walls.get(0, []), columns.get(0, []), car_park_columns, span)
        for column in extra:
            if all(math.dist(column, other) > 1.0 for other in car_park_columns):
                car_park_columns.append(column)
        width, depth = CAR_PARK_COLUMN
        levels = self.car_park.levels if self.car_park is not None else 0
        elements.append(
            Element(
                "column",
                len(car_park_columns) * levels * width * depth * CAR_PARK_HEIGHT,
                len(car_park_columns) * levels * 2.0 * (width + depth) * CAR_PARK_HEIGHT,
            )
        )
        transfer = sum(math.dist(start, end) for start, end in transfers)
        beam_width, beam_depth = TRANSFER_SECTION
        elements.append(
            Element("transfer beam", transfer * beam_width * beam_depth, transfer * (beam_width + 2.0 * beam_depth))
        )
        elements.extend(self._foundations(walls.get(0, []), columns.get(0, [])))
        structure = Structure(system, span, walls, columns, car_park_columns, transfers, elements)
        if transfer > 0.5:
            structure.issues.append(
                DesignIssue(
                    "structure",
                    f"{transfer:.1f} m of transfer beams under the ground floor, the walls or "
                    "the columns of the building out of the grid of the car park",
                    blocking=False,
                )
            )
        return structure

    @staticmethod
    def _inside(polygons: list[np.ndarray], u: float, v: float, margin: float) -> bool:
        """Whether a point is inside one of polygons, at a margin from their edges."""
        for polygon in polygons:
            if inside_polygon(np.array([[u, v]]), polygon)[0]:
                distances = [
                    _segment_distance((u, v), start, end) for start, end in zip(polygon, np.roll(polygon, -1, axis=0))
                ]
                if min(distances) >= margin:
                    return True
        return False

    def _transfers(self, walls: list[tuple], columns: list[tuple], car_park_columns: list[tuple], span: float):
        """
        Transfer beams under the walls and the columns of the ground floor that stand over the car park, and the
        columns that the car park adds under the others.

        Over the slots (and the cellars, and the floor the car park leaves free), a wall along the rows stands on
        columns between the slots, and a wall across the rows on the line between two slots. Over the aisle, a wall
        across it on such a line is a deep beam between the columns at its edges, and a wall along it needs a
        transfer beam; so do the walls over the access of the car park.
        """
        layout = self.car_park
        if layout is None:
            return [], []
        grid = self.grid
        over = layout.basement.shrunk(0.3)
        basement = layout.basement
        basement_lines = [(0, basement.u_min), (0, basement.u_max), (1, basement.v_min), (1, basement.v_max)]
        slots = [space for space, _ in layout.level_spaces[0]] if layout.level_spaces else []
        slots += layout.level_cellars[0] if layout.level_cellars else []
        slots += [slot for row in layout.level_rows[0] for slot in row] if layout.level_rows else []
        # Lines between the slots, where the columns may stand
        boundaries = np.array(
            sorted(
                {
                    round(value, 2)
                    for slot in slots
                    for value in ((slot.u_min, slot.u_max) if grid.axis == 0 else (slot.v_min, slot.v_max))
                }
            )
        )
        blocked = [
            shape for level in range(1, layout.levels + 1) for shape in layout.access.blocked(level_altitude(level))
        ]
        if layout.access.lift is not None:
            blocked.append(layout.access.lift.shaft)
        core = [layout.core.grown(SUPPORT_TOLERANCE)] if layout.core is not None else []

        def on_boundary(values: np.ndarray) -> np.ndarray:
            if not len(boundaries):
                return np.zeros(len(values), dtype=bool)
            return np.abs(values[:, None] - boundaries[None, :]).min(axis=1) <= SUPPORT_TOLERANCE

        def supported(points: np.ndarray, across: bool) -> np.ndarray:
            """Whether points of a wall (across the rows, or along them) stand on the car park."""
            result = ~over.contains_points(points)
            for rectangle in core:
                result |= rectangle.contains_points(points)
            boundary = on_boundary(points[:, grid.axis])
            in_slots = np.zeros(len(points), dtype=bool)
            for slot in slots:
                in_slots |= slot.grown(0.05).contains_points(points)
            in_aisle = layout.aisle.contains_points(points)
            in_access = np.zeros(len(points), dtype=bool)
            for shape in blocked:
                in_access |= shape.contains_points(points)
            free = ~in_slots & ~in_aisle & ~in_access
            if across:
                result |= (in_slots | in_aisle | free) & boundary & ~in_access
            else:
                result |= (in_slots | free) & ~in_access
            return result

        transfers, extra = [], []
        for start, end in walls:
            length = math.dist(start, end)
            if length < 0.05:
                continue
            axis = 0 if abs(end[0] - start[0]) < abs(end[1] - start[1]) else 1
            count = max(2, math.ceil(length / CHECK_STEP) + 1)
            ratios = np.linspace(0.0, 1.0, count)
            points = np.array(start) + ratios[:, None] * (np.array(end) - np.array(start))
            on_wall = np.zeros(len(points), dtype=bool)
            for line_axis, value in basement_lines:
                if line_axis == axis:
                    on_wall |= np.abs(points[:, axis] - value) <= SUPPORT_TOLERANCE
            # A wall at constant u is across the rows when the lines between the slots are at constant u
            across = axis == grid.axis
            unsupported = ~on_wall & ~supported(points, across)
            transfers.extend(_runs(points, unsupported))
            # Columns of the car park under the wall, every span, where it stands over the car park
            carried = ~on_wall & ~unsupported & over.contains_points(points)
            for run_start, run_end in _runs(points, carried):
                run = math.dist(run_start, run_end)
                for index in range(math.ceil(run / span - 1e-9) + 1):
                    ratio = min(index * span / run, 1.0) if run > 0 else 0.0
                    extra.append(tuple(np.array(run_start) + ratio * (np.array(run_end) - np.array(run_start))))
        for u, v in columns:
            column = np.array([[u, v]])
            if not over.contains_points(column).any():
                continue
            if supported(column, True)[0]:
                extra.append((u, v))
                continue
            if self.grid.axis == 0:
                transfers.append(((u, v - 0.5 * span), (u, v + 0.5 * span)))
            else:
                transfers.append(((u - 0.5 * span, v), (u + 0.5 * span, v)))
        # The cores standing over the car park, other than its own
        for other in self.cores.cores[1:] if self.cores is not None else []:
            if other.rectangle.overlaps(over):
                corners = [(corner.x, corner.y) for corner in other.rectangle.corners()]
                transfers.extend(zip(corners, corners[1:] + corners[:1]))
        return transfers, [column for column in extra if over.contains_points(np.array(column))]

    def _foundations(self, walls: list[tuple], columns: list[tuple]) -> list[Element]:
        """Footings under the walls and the columns of the ground floor out of the basement."""
        basement = self.car_park.basement if self.car_park is not None else None
        depth = FOOTING_DEPTH[self.clay_risk]
        length = 0.0
        for start, end in walls:
            middle = np.array([[0.5 * (start[0] + end[0]), 0.5 * (start[1] + end[1])]])
            if basement is None or not basement.grown(0.3).contains_points(middle).any():
                length += math.dist(start, end)
        outside = [column for column in columns if basement is None or not basement.contains_points(np.array(column))]
        volume = length * FOOTING_WIDTH * depth + len(outside) * COLUMN_FOOTING**2 * depth
        formwork = 2.0 * length * depth + len(outside) * 4.0 * COLUMN_FOOTING * depth
        return [Element("footing", volume, formwork)]

    def options(self) -> list[Structure]:
        """Structures of each system with each span."""
        if self._options is None:
            self._options = [self.design(system, span) for system in SYSTEMS for span in SPANS]
        return self._options

    def best(self) -> Structure | None:
        """Option shown until a global optimizer chooses: the cheapest."""
        options = self.options()
        return min(options, key=lambda structure: structure.costs()[0]) if options else None

    def design_options(self) -> list[DesignOption]:
        """Options of the structure, for the global optimizer."""
        return [structure.option() for structure in self.options()]

    def report(self) -> list[str]:
        """Report of the design of the structure."""
        grid = self.grid
        lines = [
            f"structure: grid of the car park, lines {'across the street' if grid.axis == 0 else 'along the street'}"
            f" every {SLOT_WIDTH:g} m from {grid.phase:.2f} m, {len(grid.cross)} lines across; clays "
            f"{self.clay_risk}, footings {FOOTING_DEPTH[self.clay_risk]:g} m deep; options:"
        ]
        lines.extend(f"  {structure.report()}" for structure in self.options())
        return lines

    def plot(self, ax, structure: Structure, title: bool = True):
        """Plan of the ground floor: the grid, the walls, the columns, the cores and the transfer beams."""

        def site(u: float, v: float) -> design3d.Point2D:
            return self.frame.to_site(design3d.Point2D(u, v))

        def line(start, end, **kwargs):
            a, b = site(*start), site(*end)
            ax.plot([a.x, b.x], [a.y, b.y], **kwargs)

        for polygon in self.building.floors[0].polygons:
            points = polygon.points + polygon.points[:1]
            ax.plot([p.x for p in points], [p.y for p in points], color="tab:orange", lw=1.0, zorder=4)
        grid = self.grid
        low, high = (self.bounds[0], self.bounds[1]) if grid.axis == 0 else (self.bounds[2], self.bounds[3])
        across_low, across_high = (
            (self.bounds[2], self.bounds[3]) if grid.axis == 0 else (self.bounds[0], self.bounds[1])
        )
        for along in grid.span_lines(structure.span, low - structure.span, high + structure.span):
            line(
                point(grid.axis, along, across_low - 2.0),
                point(grid.axis, along, across_high + 2.0),
                color="0.6",
                lw=0.4,
                ls="--",
                zorder=3,
            )
        if self.car_park is not None:
            corners = [site(corner.x, corner.y) for corner in self.car_park.basement.corners()]
            ax.plot(
                [c.x for c in corners + corners[:1]],
                [c.y for c in corners + corners[:1]],
                color="0.4",
                lw=0.8,
                zorder=3,
            )
        for start, end in structure.walls.get(0, []):
            line(start, end, color="0.25", lw=1.6, zorder=5)
        for u, v in structure.columns.get(0, []):
            position = site(u, v)
            ax.plot(position.x, position.y, "s", color="0.25", ms=3, zorder=6)
        for u, v in structure.car_park_columns:
            position = site(u, v)
            ax.plot(position.x, position.y, "s", mfc="none", mec="0.3", ms=4, zorder=6)
        for core in self.cores.cores if self.cores is not None else []:
            corners = [site(corner.x, corner.y) for corner in core.rectangle.corners()]
            ax.fill([c.x for c in corners], [c.y for c in corners], color="tab:red", alpha=0.7, zorder=7)
        for start, end in structure.transfers:
            line(start, end, color="red", lw=2.5, zorder=8)
        if title:
            construction, _ = structure.costs()
            ax.set_title(
                f"{structure.name}: {construction / 1000:.0f} k€, {structure.transfer_length:.0f} m of transfers",
                fontsize=8,
            )


def _segment_distance(point_: tuple, start, end) -> float:
    """Distance of a point to a segment."""
    start, end, point_ = np.asarray(start), np.asarray(end), np.asarray(point_)
    direction = end - start
    length2 = float(direction @ direction)
    ratio = 0.0 if length2 == 0.0 else min(max(float((point_ - start) @ direction) / length2, 0.0), 1.0)
    return float(np.linalg.norm(point_ - start - ratio * direction))


def _runs(points: np.ndarray, flags: np.ndarray) -> list[tuple]:
    """Segments between consecutive points along a line where flags are true."""
    segments = []
    start = None
    for index, flag in enumerate(flags):
        if flag and start is None:
            start = index
        if (not flag or index == len(flags) - 1) and start is not None:
            end = index if flag else index - 1
            if end > start:
                segments.append((tuple(points[start]), tuple(points[end])))
            start = None
    return segments
