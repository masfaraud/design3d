"""
Dwellings of the building: each floor cut into dwellings served by the cores, along corridors or from the landings.

Each part of a floor is cut across its length into bays of 1.25 m, half the width of a slot of the car park: on the
lines of the grid of the structure when they cross the floor, so that the walls between the dwellings can stand on its
bearing walls. The bays of a core stand behind it and before its landing; the other bays go to the nearest core, in runs
from it to the ends of the floor. A run is laid out:

- with dwellings through the floor (traversants), from façade to façade, when the floor is not too deep: the first
  one opens on the landing, the last one at the end of a corridor;
- with a corridor along the run, from the landing, between two rows of dwellings on one façade each (mono-orientés),
  or along one row of dwellings where the floor is too thin for two;
- the corridor ending at a dwelling through the floor, its door at the end of the corridor.

The length of the corridor of each run is the one whose dwellings sell best, under the distance from the doors to the
stair that the fire safety allows (see housing_components/cores.py). Along the corridor, the bays of each row are
grouped into dwellings by dynamic programming, each dwelling of a type (T1 to T5) by its living area, valued at its
price (see housing_components/economics.py) weighted to follow the mix of the program. The corridors take floor area
that does not sell: they start from the landing of a core through or from the lobby of a core at an end, where they may
turn in their first bay, and stop after their last door. The dwellings open on them only, not through the stair or the
lift, and the distance of their doors is walked to the door of the stair. For each option of the cores, the arrangement
of the cores that leaves the most useful area is kept, and the best one of the other kind if it is nearly as good. They
are the cost of serving the dwellings with fewer cores: the layouts of the dwellings on each option of the cores give
the global optimizer the area that sells against the cost of the stairs and lifts.

The mix also follows what the PLU requires: its share of large dwellings, and no more dwellings than the spaces of
the car park allow.

Little area is lost: the rooms of a dwelling are laid out in the largest rectangles of its pieces, then spread to its
outline (the notch of a core, a slanting façade), and the bays left over go to the dwellings beside them. A dwelling
is worth its useful area, the share of its area that its rooms need (see housing_components/interiors.py). Each type
has a largest area, checked once the bays left over are shared: the types overlap, so that a dwelling too large takes
a bedroom more where its façades allow it, or else gives bays to the next one. Where nothing else fits, the dwelling
too large is kept, with an issue, rather than an area lost. What a passage takes of the end of a corridor becomes
storages.

The wet rooms stand over each other: the interiors with their wet rooms side by side are preferred, then the ground
floor and the top floors are laid out again around the waste water stacks of the usual floor (see
housing_components/drainage.py), if they save more than they lose.

The ground floor keeps the hall of each core, the bike room and the room of the bins, and loses the place of the
access to the car park.
"""

import itertools
import math
from dataclasses import dataclass, field, replace

import numpy as np

import design3d
import design3d.wires as d3dw
from design3d.core import Assembly
from design3d.faces import PlaneFace3D
from design3d.shells import OpenShell3D
from design3d.surfaces import Plane3D, Surface2D
from housing_components import costs
from housing_components.building import Building
from housing_components.core_plan import Access
from housing_components.core_plan import core_plans as plans_along
from housing_components.cores import (
    DOOR_TO_STAIR,
    CoreLayout,
    core_inside,
    door_family,
    floor_parts,
    inside_polygon,
    longest_door_distance,
)
from housing_components.drainage import STACK_COLOR, Drainage, DrainageDesigner
from housing_components.economics import THROUGH_PREMIUM, TYPE_PRICES
from housing_components.facades import FacadeEdge, FacadeRules, ray_hit, windowed_interval
from housing_components.interiors import (
    DOOR_ROOM,
    DOOR_WIDTH,
    KITCHEN_AREA,
    LARGE_KITCHEN,
    MAX_AREA,
    MIN_LIVING_ROOM_AREA,
    WET_REACH,
    Interior,
    kitchen_corner,
    plan,
    room_oversizes,
    useful_share,
)
from housing_components.issues import DesignIssue
from housing_components.options import DesignOption
from housing_components.program import DWELLING_TYPES, Program
from housing_components.shapes import StreetFrame, merged, signed_area
from housing_components.zoning import Zone

# Width of the bays: half a slot of the car park, for the walls to stand on the grid or between its lines
BAY = 1.25
# Width of the corridors, the doors of the dwellings on their sides
CORRIDOR_WIDTH = 1.4
# Depth of the dwellings on one façade, at least; depth of the floor through which a dwelling still lives
MONO_MIN_DEPTH = 5.0
THROUGH_MAX_DEPTH = 15.0
# Widest dwelling, in bays
MAX_BAYS = 12
# Strip between a corridor and a façade under which the corridor takes it
FACADE_STRIP = 1.0
# Bays of the dwelling at the end of a corridor
END_BAYS = (3, 4, 5, 6, 7, 8)
# Living area of a dwelling over its gross area: its walls, its partitions and its ducts
LIVING_RATIO = 0.9
# Living area of each dwelling type, at least and at most, in m2: they overlap, for a bedroom more to take an area that
# would make the rooms too large; no dwelling beyond MAX_LIVING_AREA
TYPE_AREAS = {"T1": (22.0, 35.0), "T2": (35.0, 50.0), "T3": (50.0, 70.0), "T4": (66.0, 88.0), "T5": (82.0, 110.0)}
MAX_LIVING_AREA = 125.0
# Quality lost by a dwelling, per share of its area beyond the largest one of its type
OVER_TYPE = 1.5
# Area of the rooms of a dwelling beyond their largest sizes that is an issue, in m2
OVERSIZE_ISSUE = 3.0
# Distance of the rectangle of a dwelling from its entrance door, at most: the hall takes the area between them
DOOR_RECESS = 4.0
# Rectangles of a dwelling tried for its rooms, and their share of its area, at least
MAX_RECTANGLES = 3
MIN_RECTANGLE_SHARE = 0.5
# The corridors stop at this distance from their last door
CORRIDOR_END = 0.3
# Ground floor: hall of each core, room of the bins per dwelling (at least 8 m2)
HALL_AREA = 15.0
BINS_AREA_PER_DWELLING = 0.25
# Area of a bay given up (storage of the common parts) is worth this share of its area, against dwellings: worse than
# a dwelling too large
LOST_VALUE = -1.2
# Bays given up that go to the dwellings beside them: their width, and their share of the area of these, at most
SCRAP_WIDTH = 1.25
SCRAP_RATIO = 0.15
# Storages made of what a passage takes beyond the rectangle of an interior: their depth and their length, at least
ANNEX_DEPTH = 0.9
ANNEX_LENGTH = 1.5
# Value lost by a layout whose mix is away from the program, per unit of the sum of the differences of the shares
MIX_VALUE = 0.25
# Value of the useful area, in euros per m2, to compare the floors laid out on the stacks with the cost of these
AREA_VALUE = 5_000.0
# Rounds of the weights of the dwelling types towards the mix of the program
MIX_ROUNDS = 6
# Largest change of a weight in a round: beyond it, the mix jumps from the small dwellings to the large ones
MIX_STEP = 1.5
# Rounds more, at most, towards a layout that the PLU allows (share of large dwellings, parking spaces), the step of the
# weights, and the value lost by a layout that it does not, with the one per unit of what it lacks
PLU_ROUNDS = 6
PLU_STEP = 1.6
PLU_VALUE = (0.2, 1.0)
# Useful area of an arrangement of the cores, per m2 of floor, under the best one, to lay out its dwellings too
ARRANGEMENT_MARGIN = 0.08
# Bays of the ground floor blocked by the access of the car park beyond this share of their area
BLOCKED_SHARE = 0.25
# Distance from a waste water stack to the wet rooms that it serves, at most
MAX_REACH = max(WET_REACH.values())
# What the interior of a dwelling sets in it
FURNITURE = ("rooms", "windows", "doors", "kitchen_limits", "partition_walls", "partitions", "glazing")
PLAN_OPACITY = 0.5
WINDOW_COLOR = (0.25, 0.55, 0.85)
PARTITION_COLOR = (0.95, 0.95, 0.92)
SEPARATING_WALL_COLOR = (0.55, 0.55, 0.55)
WALL_OPACITY = 0.9
# Height of the separating walls and of the partitions, under the slab above
WALL_HEIGHT = 2.5
DOOR_HEIGHT = 2.04
DOOR_COLOR = (0.55, 0.38, 0.22)
# Floor of the kitchens in 3D
KITCHEN_COLOR = (0.93, 0.93, 0.90)
ROOM_LABELS = {"living room": "living", "bedroom": "bed", "bathroom": "bath", "storage": "stor.", "kitchen": "kit."}
TYPE_COLORS = {
    "T1": (0.99, 0.85, 0.55),
    "T2": (0.98, 0.70, 0.40),
    "T3": (0.60, 0.80, 0.50),
    "T4": (0.45, 0.65, 0.85),
    "T5": (0.65, 0.50, 0.80),
}
CORRIDOR_COLOR = (0.75, 0.75, 0.75)
COMMON_COLOR = (0.55, 0.55, 0.55)


def dwelling_types(living_area: float) -> tuple[list[str], str | None]:
    """
    Types of a dwelling whose areas hold a living area, and the largest type under it, too small for it, for the
    dwellings where none of these has a viable interior.
    """
    if living_area > MAX_LIVING_AREA:
        return [], None
    kinds = [kind for kind, (low, high) in TYPE_AREAS.items() if low <= living_area <= high]
    under = [kind for kind, (_, high) in TYPE_AREAS.items() if high < living_area]
    return kinds, under[-1] if under else None


def clip_half(polygon: np.ndarray, coordinate: int, value: float, above: bool) -> np.ndarray:
    """Part of a polygon on one side of an axis-parallel line (Sutherland-Hodgman, the polygon may be concave)."""
    if len(polygon) == 0 or math.isinf(value) and (value < 0.0) == above:
        return polygon
    # Plain floats: faster than arrays for the few points of a room
    side = [x - value if above else value - x for x in polygon[:, coordinate].tolist()]
    if min(side) >= 0.0:
        return polygon
    if max(side) < 0.0:
        return np.zeros((0, 2))
    points = []
    vertices = polygon.tolist()
    for index, (x, y) in enumerate(vertices):
        following = (index + 1) % len(vertices)
        if side[index] >= 0.0:
            points.append((x, y))
        if (side[index] >= 0.0) != (side[following] >= 0.0):
            ratio = side[index] / (side[index] - side[following])
            points.append((x + ratio * (vertices[following][0] - x), y + ratio * (vertices[following][1] - y)))
    return np.array(points) if len(points) >= 3 else np.zeros((0, 2))


def door_side(box: tuple, door: tuple) -> tuple[float, float] | None:
    """
    Interval of a side of a box where an entrance door (side, line, low, high, stair) may open: the side at most at
    DOOR_RECESS from the line of the door; None if there is no room for it.
    """
    side, line, low, high, _ = door
    along = 0 if side in "SN" else 1
    position = {"S": box[1], "N": box[3], "W": box[0], "E": box[2]}[side]
    low, high = max(low, box[along]), min(high, box[along + 2])
    return (low, high) if abs(position - line) <= DOOR_RECESS and high - low >= DOOR_ROOM else None


def largest_rectangles(pieces: list[np.ndarray], door: tuple) -> list[tuple[float, float, float, float]]:
    """
    Largest axis-parallel rectangles (x_min, y_min, x_max, y_max) inside pieces of a floor, none inside another,
    their sides on the coordinates of the pieces, on which the entrance door may open (see door_side).
    """
    gross = sum(area(piece) for piece in pieces)
    points = np.concatenate(pieces)
    (x_min, y_min), (x_max, y_max) = points.min(axis=0), points.max(axis=0)
    box = (x_min, y_min, x_max, y_max)
    if gross >= (x_max - x_min) * (y_max - y_min) - 0.05 and door_side(box, door) is not None:
        return [box]
    points = np.concatenate(outlines(pieces))
    xs = sorted({round(x, 3) for x in points[:, 0]})
    ys = sorted({round(y, 3) for y in points[:, 1]})
    candidates = [
        ((xb - xa) * (yb - ya), xa, ya, xb, yb)
        for i, xa in enumerate(xs)
        for xb in xs[i + 1 :]
        for j, ya in enumerate(ys)
        for yb in ys[j + 1 :]
        if (xb - xa) * (yb - ya) > MIN_RECTANGLE_SHARE * gross and door_side((xa, ya, xb, yb), door) is not None
    ]
    # Most pieces are rectangles, whose part in a box needs no clipping
    boxes, others = [], []
    for piece in pieces:
        (u_min, v_min), (u_max, v_max) = piece.min(axis=0).tolist(), piece.max(axis=0).tolist()
        if abs((u_max - u_min) * (v_max - v_min) - area(piece)) < 1e-6:
            boxes.append((u_min, v_min, u_max, v_max))
        else:
            others.append((piece, (u_min, v_min, u_max, v_max)))

    def overlap(box: tuple, other: tuple) -> float:
        """Area common to two boxes."""
        return max(min(box[2], other[2]) - max(box[0], other[0]), 0.0) * max(
            min(box[3], other[3]) - max(box[1], other[1]), 0.0
        )

    found = []
    for box_area, xa, ya, xb, yb in sorted(candidates, reverse=True):
        if any(xa >= box[0] and ya >= box[1] and xb <= box[2] and yb <= box[3] for box in found):
            continue
        covered = sum(overlap((xa, ya, xb, yb), other) for other in boxes)
        if covered + sum(overlap((xa, ya, xb, yb), around) for _, around in others) < box_area - 0.05:
            continue
        covered += sum(area(clip_box(piece, xa, xb, ya, yb)) for piece, _ in others)
        if covered >= box_area - 0.05:
            found.append((xa, ya, xb, yb))
            if len(found) == MAX_RECTANGLES:
                break
    return found


def label_point(room: np.ndarray) -> np.ndarray:
    """Point of a room for its name: its middle, or its most inner point if it is not convex (around a kitchen)."""
    sides = np.roll(room, -1, axis=0) - room
    turns = sides[:, 0] * np.roll(sides[:, 1], -1) - sides[:, 1] * np.roll(sides[:, 0], -1)
    if (turns > -1e-6).all() or (turns < 1e-6).all():
        return room.mean(axis=0)
    (x_min, y_min), (x_max, y_max) = room.min(axis=0), room.max(axis=0)
    grid = np.stack(np.meshgrid(np.arange(x_min, x_max, 0.2), np.arange(y_min, y_max, 0.2)), axis=-1).reshape(-1, 2)
    grid = grid[inside_polygon(grid, room)]
    offsets = grid[:, None, :] - room[None, :, :]
    along = np.clip((offsets * sides).sum(axis=2) / np.maximum((sides**2).sum(axis=1), 1e-12), 0.0, 1.0)
    distances = np.linalg.norm(offsets - along[:, :, None] * sides, axis=2).min(axis=1)
    return grid[distances.argmax()]


def annexes(passage: tuple, interior: Interior, box: tuple, parts: list[np.ndarray]) -> list[tuple]:
    """
    Storages (x_min, y_min, x_max, y_max, door) in what the passage of a dwelling takes beyond the rectangle of its
    interior (the end of the corridor of the floor), where it is deep enough: a passage has no use for it.

    :param passage: box of the passage in the rectangle.
    :param parts: pieces of the passage spread to the outline of the dwelling.
    """
    size = (max(room[2] for _, room in interior.rooms), max(room[3] for _, room in interior.rooms))
    result = []
    for axis, above in itertools.product((0, 1), (False, True)):
        side = passage[axis + 2] if above else passage[axis]
        if abs(side - (size[axis] if above else 0.0)) > 1e-6:
            continue
        line = box[axis] + side
        strips = [clip_half(part, axis, line, above) for part in parts]
        strips = [strip for strip in strips if len(strip) and area(strip) > 0.01]
        if not strips:
            continue
        points = np.concatenate(strips)
        low, high = points.min(axis=0), points.max(axis=0)
        depth, length = high[axis] - low[axis], high[1 - axis] - low[1 - axis]
        first, last = box[1 - axis] + passage[1 - axis], box[1 - axis] + passage[3 - axis]
        if (
            depth < ANNEX_DEPTH
            or length < ANNEX_LENGTH
            or sum(area(strip) for strip in strips) < 0.98 * depth * length
            or low[1 - axis] < first - 0.01
            or high[1 - axis] > last + 0.01
        ):
            continue
        count = max(min(math.ceil(depth * length / MAX_AREA["storage"] - 0.05), int(length / ANNEX_LENGTH)), 1)
        for i in range(count):
            start, end = (low[1 - axis] + k * length / count for k in (i, i + 1))
            middle = 0.5 * (start + end)
            door = [(line, middle - 0.5 * DOOR_WIDTH), (line, middle + 0.5 * DOOR_WIDTH)]
            bounds = (low[axis], start, high[axis], end)
            if axis == 1:
                door, bounds = [point[::-1] for point in door], (start, low[axis], end, high[axis])
            result.append((*(float(bound) for bound in bounds), tuple(door)))
    return result


def spread_annexes(interior: Interior, box: tuple, pieces: list[np.ndarray]) -> list[tuple]:
    """Storages made beyond the passage of an interior spread to the outline of its dwelling (see annexes)."""
    for (name, passage), (_, parts) in zip(interior.rooms, _spread_rooms(interior, box, pieces)):
        if name == "passage":
            return annexes(passage, interior, box, parts)
    return []


def spread_parts(interior: Interior, box: tuple, pieces: list[np.ndarray]) -> list[tuple[str, list[np.ndarray]]]:
    """
    Rooms (name, pieces) of an interior spread to the pieces of a dwelling (see _spread_rooms), then the storages made
    of what its passage would take too much.
    """
    rooms = _spread_rooms(interior, box, pieces)
    storages = []
    for index, (name, passage) in enumerate(interior.rooms):
        if name != "passage":
            continue
        for x_min, y_min, x_max, y_max, _ in annexes(passage, interior, box, rooms[index][1]):
            inside = [clip_box(part, x_min, x_max, y_min, y_max) for part in rooms[index][1]]
            rest = []
            for part in rooms[index][1]:
                rest.append(clip_half(part, 0, x_min, False))
                rest.append(clip_half(part, 0, x_max, True))
                rest.append(clip_box(part, x_min, x_max, -math.inf, y_min))
                rest.append(clip_box(part, x_min, x_max, y_max, math.inf))
            storages.append(("storage", [part for part in inside if len(part) and area(part) > 1e-4]))
            rooms[index] = (name, [part for part in rest if len(part) and area(part) > 1e-4])
    return rooms + storages


def _spread_rooms(interior: Interior, box: tuple, pieces: list[np.ndarray]) -> list[tuple[str, list[np.ndarray]]]:
    """
    Rooms (name, pieces) of an interior laid out in a rectangle of the pieces of a dwelling: the rooms along the sides
    of the rectangle take what is left of the pieces beyond them (the notch of a core, a slanting façade).
    """
    x0, y0 = box[:2]
    width = max(room[2] for _, room in interior.rooms)
    depth = max(room[3] for _, room in interior.rooms)
    rooms = []
    for name, (xa, ya, xb, yb) in interior.rooms:
        limits_x = (-math.inf if xa < 1e-6 else x0 + xa, math.inf if xb > width - 1e-6 else x0 + xb)
        limits_y = (-math.inf if ya < 1e-6 else y0 + ya, math.inf if yb > depth - 1e-6 else y0 + yb)
        parts = [clip_box(piece, *limits_x, *limits_y) for piece in pieces]
        rooms.append((name, [part for part in parts if len(part) and area(part) > 0.01]))
    return rooms


def split_kitchen(interior: Interior, box: tuple, pieces: list[np.ndarray]) -> list[tuple[str, list[np.ndarray]]]:
    """
    Rooms of an interior spread to the outline of its dwelling (see spread_parts), the kitchen delimited in a corner
    of the living room if the living room holds it, or if it is too large, what is left of it going to the living room.
    """
    rooms = spread_parts(interior, box, pieces)
    names = [name for name, _ in rooms]
    target = KITCHEN_AREA[interior.kind]
    source = names.index("kitchen") if "kitchen" in names else names.index("living room")
    parts = rooms[source][1]
    room_area = sum(area(part) for part in parts)
    if names[source] == "kitchen":
        if room_area <= LARGE_KITCHEN * target:
            return rooms
    else:
        target = min(target, room_area - MIN_LIVING_ROOM_AREA)
    room = interior.rooms[source][1]

    def limits(corner) -> tuple:
        """Limits (x_min, x_max, y_min, y_max) of a corner of the room, open on the sides of the room it stands on."""
        return (
            -math.inf if corner[0] <= room[0] + 1e-6 else box[0] + corner[0],
            math.inf if corner[2] >= room[2] - 1e-6 else box[0] + corner[2],
            -math.inf if corner[1] <= room[1] + 1e-6 else box[1] + corner[1],
            math.inf if corner[3] >= room[3] - 1e-6 else box[1] + corner[3],
        )

    def cut(*bounds) -> list[np.ndarray]:
        clipped = [clip_box(part, *bounds) for part in parts] if bounds[0] < bounds[1] and bounds[2] < bounds[3] else []
        return [piece for piece in clipped if len(piece) and area(piece) > 1e-4]

    def grown(corner) -> float:
        """Area of a corner spread to the outline, what it lacks to be a rectangle (a strip along a core) counted."""
        pieces = cut(*limits(corner))
        if not pieces:
            return 0.0
        points = np.concatenate(pieces)
        return sum(area(piece) for piece in pieces) + 3.0 * (
            float(np.prod(points.max(axis=0) - points.min(axis=0))) - sum(area(piece) for piece in pieces)
        )

    corner = kitchen_corner(interior, room, target, grown)
    if corner is None:
        return rooms
    low, high, bottom, top = limits(corner)
    rest = [
        *cut(-math.inf, low, -math.inf, math.inf),
        *cut(high, math.inf, -math.inf, math.inf),
        *cut(low, high, -math.inf, bottom),
        *cut(low, high, top, math.inf),
    ]
    living = rest if names[source] == "living room" else rooms[names.index("living room")][1] + rest
    others = [(name, room_parts) for name, room_parts in rooms if name not in ("living room", "kitchen")]
    return [("living room", living), ("kitchen", cut(low, high, bottom, top)), *others]


def spread_sizes(interior: Interior, box: tuple, pieces: list[np.ndarray]) -> list[tuple[str, float, float]]:
    """Rooms (name, area, length) of an interior once spread to the outline of its dwelling."""
    sizes = []
    for name, parts in spread_parts(interior, box, pieces):
        points = np.concatenate(parts) if parts else np.zeros((1, 2))
        sizes.append((name, sum(area(part) for part in parts), float(np.ptp(points, axis=0).max())))
    return sizes


def spread_quality(kind: str, interior: Interior, box: tuple, pieces: list[np.ndarray]) -> float:
    """
    Quality of an interior once its rooms are spread to the outline of its dwelling, the area beyond the largest one
    of its type counted against it.
    """
    laid_out = [(name, (xb - xa) * (yb - ya), max(xb - xa, yb - ya)) for name, (xa, ya, xb, yb) in interior.rooms]
    sizes = spread_sizes(interior, box, pieces)
    quality = interior.quality * useful_share(kind, sizes) / useful_share(kind, laid_out)
    gross = sum(size for _, size, _ in sizes)
    beyond = max(1.0 - TYPE_AREAS[kind][1] / (LIVING_RATIO * gross), 0.0)
    return max(quality - OVER_TYPE * beyond, 0.05)


def separating_walls(dwellings: list[list[np.ndarray]], others: list[list[np.ndarray]]) -> list[tuple]:
    """
    Walls (start, end) between the dwellings, and between them and the other parts of a floor (corridors, common
    pieces), each given by its pieces, in one frame.
    """
    sides = []
    for index, pieces in enumerate([*dwellings, *others]):
        for loop in outlines(pieces):
            for start, end in zip(loop, np.roll(loop, -1, axis=0)):
                for axis in (0, 1):
                    if abs(start[axis] - end[axis]) < 1e-3:
                        low, high = sorted((start[1 - axis], end[1 - axis]))
                        sides.append((index, axis, start[axis], low, high))
    walls = []
    for (index, axis, position, low, high), (other, other_axis, at, other_low, other_high) in itertools.combinations(
        sides, 2
    ):
        if index == other or axis != other_axis or abs(position - at) > 0.01 or min(index, other) >= len(dwellings):
            continue
        low, high = max(low, other_low), min(high, other_high)
        if high - low > 0.05:
            walls.append(((position, low), (position, high)) if axis == 0 else ((low, position), (high, position)))
    return walls


def share_scraps(entries: list[list], scraps: list[np.ndarray]) -> list[np.ndarray]:
    """
    Gives the scraps of a floor (bays given up that are too narrow for a dwelling) to the dwellings beside them, up to
    a share of their area, first to those that stay under the largest area of their type; the scraps beside no dwelling are left.

    :param entries: dwellings, [type, pieces, distance of the door, interior, quality, rectangle, ...].
    """
    areas = [sum(area(piece) for piece in entry[1]) for entry in entries]
    given = [0.0] * len(entries)
    left = sorted(scraps, key=area)
    firm = True
    while True:
        shared = False
        for index, scrap in enumerate(left):
            scrap_area = area(scrap)
            (xa, ya), (xb, yb) = scrap.min(axis=0), scrap.max(axis=0)
            if xb - xa > SCRAP_WIDTH + 1e-3:
                continue
            best = (0.7 * min(yb - ya, MONO_MIN_DEPTH), None)
            for i, entry in enumerate(entries):
                larger = areas[i] + given[i] + scrap_area
                if given[i] + scrap_area > SCRAP_RATIO * areas[i] or (
                    firm and LIVING_RATIO * larger > TYPE_AREAS[entry[0]][1]
                ):
                    continue
                for piece in entry[1]:
                    (pa, qa), (pb, qb) = piece.min(axis=0), piece.max(axis=0)
                    contact = min(yb, qb) - max(ya, qa)
                    if min(abs(pa - xb), abs(pb - xa)) < 1e-3 and contact > best[0]:
                        best = (contact, i)
            if best[1] is None:
                continue
            i = best[1]
            given[i] += scrap_area
            entries[i][1].append(scrap)
            kind, pieces, _, interior, _, box = entries[i][:6]
            entries[i][4] = spread_quality(kind, interior, box, pieces)
            del left[index]
            shared = True
            break
        if not shared:
            if not firm:
                return left
            firm = False


def distance_to_segment(point: tuple, start: np.ndarray, end: np.ndarray) -> float:
    """Distance from a point to a segment."""
    along = np.asarray(end) - np.asarray(start)
    offset = np.asarray(point) - np.asarray(start)
    ratio = min(max(float(offset @ along) / max(float(along @ along), 1e-12), 0.0), 1.0)
    return float(np.hypot(*(offset - ratio * along)))


def spread(interior: Interior, box: tuple, pieces: list[np.ndarray]) -> tuple[list, list, list, list]:
    """
    Rooms, windows, doors and partitions of an interior laid out in a rectangle of the pieces of a dwelling, spread
    to its outline: the rooms along the sides of the rectangle take what is left of the pieces beyond them (the
    notch of a core, a slanting façade), and the partitions, the windows and the entrance door follow.
    """
    x0, y0 = box[:2]
    width = max(room[2] for _, room in interior.rooms)
    depth = max(room[3] for _, room in interior.rooms)
    limits = [(start, end) for loop in outlines(pieces) for start, end in zip(loop, np.roll(loop, -1, axis=0))]

    def outwards(point, direction) -> tuple:
        """Point of the outline from a point of a side of the rectangle, given outwards."""
        origin = np.array([x0 + point[0], y0 + point[1]])
        reach = min((ray_hit(origin, np.array(direction, dtype=float), a, b) for a, b in limits), default=math.inf)
        return tuple(origin + (reach if reach < math.inf else 0.0) * np.array(direction))

    def on_side(point, other) -> tuple | None:
        """Outward normal of the side of the rectangle holding two points."""
        for axis, value, normal in ((0, 0.0, (-1, 0)), (0, width, (1, 0)), (1, 0.0, (0, -1)), (1, depth, (0, 1))):
            if abs(point[axis] - value) < 1e-6 and abs(other[axis] - value) < 1e-6:
                return normal
        return None

    def end_of_partition(point, other) -> tuple:
        """End of a partition, up to the outline if it stands on a side of the rectangle."""
        for axis, value, sign in ((0, 0.0, -1), (0, width, 1), (1, 0.0, -1), (1, depth, 1)):
            if abs(point[axis] - value) < 1e-6 and abs(point[1 - axis] - other[1 - axis]) < 1e-6:
                return outwards(point, (sign, 0) if axis == 0 else (0, sign))
        return x0 + point[0], y0 + point[1]

    rooms = [(name, loop) for name, parts in split_kitchen(interior, box, pieces) for loop in outlines(parts)]
    windows = []
    for start, end, height in interior.windows:
        normal = on_side(start, end)
        windows.append((outwards(start, normal), outwards(end, normal), height))
    normal = on_side(*interior.doors[0])
    doors = [tuple(outwards(point, normal) for point in interior.doors[0])]
    doors += [tuple((x0 + x, y0 + y) for x, y in door) for door in interior.doors[1:]]
    partitions = [(end_of_partition(a, b), end_of_partition(b, a)) for a, b in interior.partition_segments]
    for x_min, y_min, x_max, y_max, door in spread_annexes(interior, box, pieces):
        doors.append(door)
        corners = [(x_min, y_min), (x_max, y_min), (x_max, y_max), (x_min, y_max)]
        for start, end in zip(corners, corners[1:] + corners[:1]):
            middle = (0.5 * (start[0] + end[0]), 0.5 * (start[1] + end[1]))
            # Not on the outline of the dwelling, nor twice between two storages
            on_outline = any(distance_to_segment(middle, a, b) < 0.02 for a, b in limits)
            if not on_outline and ((end, start) not in partitions):
                partitions.append((start, end))
    return rooms, windows, doors, partitions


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
    quality: float = 1.0
    kitchen_limits: list[tuple] = field(default_factory=list)
    interior: tuple | None = None

    @property
    def comfort(self) -> float:
        """Factor of the quality for the privacy of the bedrooms and the ducts of the waste water."""
        return self.interior[0].comfort if self.interior is not None else 1.0

    def furnish(self):
        """
        Sets the rooms, the partitions, the doors and the windows of the dwelling from its interior (interior,
        rectangle, axis of the bays), once its layout is chosen.
        """
        interior, box, axis = self.interior

        def to_uv(points) -> np.ndarray:
            return np.array(points) if axis == 0 else np.array(points)[:, ::-1]

        def segment(a, b) -> tuple:
            return tuple(tuple(point) for point in to_uv([a, b]))

        rooms, windows, doors, partitions = spread(interior, box, [to_uv(piece) for piece in self.pieces])
        self.rooms = [(name, to_uv(room)) for name, room in rooms]
        self.windows = [(*segment(a, b), height) for a, b, height in windows]
        self.doors = [segment(a, b) for a, b in doors]
        # The limit between the living room and its kitchen, open
        living, kitchen = ([room for name, room in self.rooms if name == kind] for kind in ("living room", "kitchen"))
        self.kitchen_limits = separating_walls([living], [kitchen]) if kitchen else []
        self.partition_walls = [segment(a, b) for a, b in partitions]
        self.partitions = sum(math.dist(a, b) for a, b in partitions)
        self.glazing = sum(math.dist(a, b) * height for a, b, height in windows)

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
    drainage: Drainage | None = None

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
    def privacy(self) -> float:
        """Mean privacy of the bedrooms of the dwellings that have some, from 0 to 1."""
        notes = [d.interior[0].privacy for d in self.dwellings if d.interior is not None and d.kind != "T1"]
        return sum(notes) / len(notes) if notes else 1.0

    @property
    def exposed_bedrooms(self) -> int:
        """Bedrooms whose door is seen from the entrance door of their dwelling."""
        return sum(d.interior[0].exposed for d in self.dwellings if d.interior is not None)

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
        return f"{len(self.cores.cores)} core(s) {self.cores.arrangement}, {self.family or 'no fire safety family'}"

    def option(self) -> DesignOption:
        """Option of the dwellings and their cores proposed to the global optimizer."""
        cores_construction, cores_yearly = self.cores.costs()
        smoke_construction, smoke_yearly = self.smoke_control()
        drainage = self.drainage.cost() if self.drainage is not None else 0.0
        return DesignOption(
            "dwellings",
            self.name,
            cores_construction + smoke_construction + drainage,
            cores_yearly + smoke_yearly,
            {
                "dwellings": len(self.dwellings),
                "living area": self.living_area,
                "corridor area": self.corridor_area,
                "through share": self.through_share,
                "privacy": self.privacy,
                "waste water stacks": len(self.drainage.stacks) if self.drainage is not None else 0,
                "offsets of the stacks": self.drainage.offsets if self.drainage is not None else 0,
                "dwellings per landing": self.max_per_landing,
                "door to stair distance": self.max_door_distance,
            },
            self,
            [issue for issue in self.issues if not issue.blocking],
        )

    @property
    def allowed(self) -> bool:
        """Whether the PLU allows the dwellings (share of large ones, parking spaces)."""
        return not any(issue.system == "PLU" for issue in self.issues)

    @property
    def area_over_types(self) -> float:
        """Living area of the dwellings beyond the largest one of their types."""
        return sum(max(d.living_area - TYPE_AREAS[d.kind][1], 0.0) for d in self.dwellings)

    def report(self) -> str:
        """One line report of the layout."""
        mix = ", ".join(f"{count} {kind}" for kind, count in self.counts.items() if count)
        return (
            f"{self.name}: {len(self.dwellings)} dwellings ({mix}), {self.living_area:.0f} m2 of living area, "
            f"{self.area_over_types:.0f} m2 beyond the largest of their types, "
            f"{self.corridor_area:.0f} m2 of corridors, {self.through_share:.0%} through, "
            f"privacy {self.privacy:.2f} with {self.exposed_bedrooms} bedroom doors seen from the entrance, "
            f"{self.max_per_landing} per landing at most, doors at {self.max_door_distance:.1f} m of a stair at most; "
            f"{sum(d.partitions for d in self.dwellings):.0f} m of partitions, "
            f"{sum(d.glazing for d in self.dwellings):.0f} m2 of windows"
            + (f"; {self.drainage.report()}" if self.drainage is not None else "")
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
                                color=KITCHEN_COLOR if room_name == "kitchen" else TYPE_COLORS[dwelling.kind],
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
        if self.drainage is not None and self.drainage.stacks:
            ducts = self.drainage.volumes(frame, altitude, self.floor_height)
            assemblies.append(assembly(ducts, "Waste water stacks"))
        return assemblies

    def _inside(self, level: int, point: tuple) -> bool:
        """Whether a point is on the floor of a level."""
        pieces = [piece for dwelling in self.dwellings if dwelling.level == level for piece in dwelling.pieces]
        pieces += [*self.corridors.get(level, []), *self.commons.get(level, [])]
        return any(inside_polygon(np.array([point]), np.asarray(piece))[0] for piece in pieces)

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
            label = dwelling.kind + ("s" if dwelling.social else "")
            if not rooms:
                ax.text(middle.x, middle.y, label, fontsize=5, ha="center", va="center", zorder=7)
            # Partitions, entrance and interior doors as gaps, windows in blue on the façades
            for start, end in dwelling.partition_walls:
                line(start, end, color="0.25", lw=0.5, zorder=6)
            # The kitchen open on the living room: its floor lighter, its limit dashed
            for name, room in dwelling.rooms:
                if name == "kitchen":
                    fill(room, facecolor="white", alpha=0.45, edgecolor="none", zorder=5.5)
            for start, end in dwelling.kitchen_limits:
                line(start, end, color="0.25", lw=0.9, ls=(0, (3, 2)), dash_capstyle="butt", zorder=6)
            for start, end, _ in dwelling.windows:
                line(start, end, color=WINDOW_COLOR, lw=1.6, zorder=6.5)
            for start, end in dwelling.doors:
                line(start, end, color="white", lw=1.2, zorder=6.6)
            if rooms:
                for name, room in dwelling.rooms:
                    room_area = area(room)
                    if name == "passage" or room_area < 1.5:
                        continue
                    middle = frame.to_site(design3d.Point2D(*label_point(room)))
                    text = f"{ROOM_LABELS.get(name, name)}\n{room_area:.1f}"
                    ax.text(middle.x, middle.y, text, fontsize=6, ha="center", va="top", zorder=7)
                    if name == "living room" and label:
                        # The type of the dwelling over the name of its living room
                        ax.text(
                            middle.x,
                            middle.y,
                            label,
                            fontsize=10,
                            fontweight="bold",
                            ha="center",
                            va="bottom",
                            zorder=7,
                        )
                        label = ""
        for start, end in self.separating_walls.get(level, []):
            line(start, end, color="black", lw=1.0, zorder=6.4)
        for piece in self.corridors.get(level, []):
            fill(piece, facecolor=CORRIDOR_COLOR, edgecolor="none", zorder=5)
        for piece in self.commons.get(level, []):
            fill(piece, facecolor=COMMON_COLOR, edgecolor="none", zorder=5)
        # Ducts of the waste water, with the branches to the wet rooms they serve beyond them, and their offsets in the
        # false ceiling of the level dashed
        for stack in self.drainage.stacks if self.drainage is not None else []:
            if level not in stack.positions or not self._inside(level, stack.positions[level]):
                continue
            fill(stack.outline(level), facecolor=STACK_COLOR, edgecolor="white", lw=0.4, zorder=6.8)
            for _, _, (start, end) in stack.served.get(level, []):
                if math.dist(start, end) > 0.05:
                    line(start, end, color=STACK_COLOR, lw=1.0, zorder=6.7)
            for below, upper, lower in stack.offsets:
                if below == level:
                    line(upper, lower, color=STACK_COLOR, lw=1.2, ls=(0, (2, 1)), dash_capstyle="butt", zorder=6.7)
        for core in self.cores.cores:
            if core.bottom_level <= level <= core.top_level:
                core.plan.plot(core.rectangle, self.floor_height, self.family == "3rd family B", fill, line)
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
    :param zone: zone of the PLU, for its share of large dwellings and its parking spaces.
    :param parking: (spaces of the car park, floor area of the building), to check the spaces of the dwellings.
    :param core_plans: function giving the arrangements that a core can take; all of them by default.
    """

    def __init__(
        self,
        building: Building,
        frame: StreetFrame,
        program: Program,
        grid: tuple[int, float] | None = None,
        ground_obstacles: list = (),
        common_area: float = 0.0,
        zone: Zone | None = None,
        parking: tuple[int, float] | None = None,
        core_plans=None,
    ):
        self.zone = zone
        self.core_plans = core_plans or (lambda core: [*plans_along(0), *plans_along(1)])
        self.parking = parking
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
        # Waste water stacks of the floors above and below, in the frame of the part laid out
        self._stacks = ()
        # Interiors of the groups of pieces already laid out, by the façades of their part, their pieces and door
        self._shells = {}
        self._interiors = {}
        # Dwellings already furnished: most of them stand on several floors
        self._furnished = {}
        # Parts of the floors already laid out: most floors have the same shape
        self._floors = {}

    # Layout of a run of bays

    def _interior(self, pieces: list[np.ndarray], door: tuple, weights: dict) -> tuple | None:
        """
        Best dwelling in pieces of bays, its entrance door on a side (side, line, low, high, stair): of a type of its
        area or of the type under it, laid out with the windows that the PLU allows, as (value, type, interior, quality,
        box); None if no type has a viable interior.
        """
        shape = (
            self._edges_key,
            tuple(piece.tobytes() for piece in pieces),
            (door[0], *(round(float(value), 2) for value in door[1:])),
        )
        stacks = ()
        if self._stacks:
            # Those that its wet rooms can reach
            points = np.concatenate(pieces)
            (x_min, y_min), (x_max, y_max) = points.min(axis=0) - MAX_REACH, points.max(axis=0) + MAX_REACH
            stacks = tuple((x, y) for x, y in self._stacks if x_min < x < x_max and y_min < y < y_max)
        key = (*shape, stacks)
        if key not in self._interiors:
            if shape not in self._shells:
                self._shells[shape] = self._shells_of(pieces, door)
            self._interiors[key] = self._interiors_of(pieces, self._shells[shape], stacks)
        found = self._interiors[key]
        if found is None:
            return None
        gross, interiors = found
        best = None
        for candidate, (interior, quality, box) in interiors.items():
            value = LIVING_RATIO * gross * TYPE_PRICES[candidate] * weights[candidate] * quality * interior.comfort
            if interior.through:
                value *= 1.0 + THROUGH_PREMIUM
            if best is None or value > best[0]:
                best = (value, candidate, interior, quality, box)
        return best

    def _shells_of(self, pieces: list[np.ndarray], door: tuple) -> tuple:
        """
        Where the rooms of a dwelling in pieces of bays may be laid out: (gross area, types of its area, rectangles),
        each rectangle with its intervals of windows and of the entrance door.
        """
        gross = sum(area(piece) for piece in pieces)
        kinds = dwelling_types(LIVING_RATIO * gross)
        if not any(kinds):
            return gross, None, []
        edges = self._own_edges(pieces)
        shells = []
        for box in largest_rectangles(pieces, door):
            x0, y0, x1, y1 = box
            windows = {}
            for side, normal, line, low, high, axis in (
                ("S", (0.0, -1.0), y0, x0, x1, 0),
                ("N", (0.0, 1.0), y1, x0, x1, 0),
                ("W", (-1.0, 0.0), x0, y0, y1, 1),
                ("E", (1.0, 0.0), x1, y0, y1, 1),
            ):
                interval = windowed_interval(edges, normal, line, low, high, axis)
                if interval is not None:
                    windows[side] = (interval[0] - low, interval[1] - low)
            origin = x0 if door[0] in "SN" else y0
            low, high = door_side(box, door)
            shells.append((box, windows, (door[0], low - origin, high - origin, door[4])))
        return gross, kinds, shells

    def _interiors_of(self, pieces: list[np.ndarray], shells: tuple, stacks: tuple) -> tuple | None:
        """
        Viable interiors of a dwelling in pieces of bays, of the types of its area, else of the type under it: (gross
        area, type -> (interior, quality, rectangle)), None if none. The rooms are laid out in the largest rectangles
        of the pieces (see _shells_of), around the waste water stacks of the other floors, then spread to the rest of
        the area: the best of them once spread is kept.
        """
        gross, kinds, rectangles = shells
        if kinds is None:
            return None
        interiors = {}
        trials = [(rectangle, kind) for kind in kinds[0] for rectangle in rectangles]
        trials += [(rectangle, kinds[1]) for rectangle in rectangles if kinds[1] is not None]
        for (box, windows, entrance), candidate in trials:
            if candidate == kinds[1] and any(kind in interiors for kind in kinds[0]):
                break
            x0, y0, x1, y1 = box
            around = [(x - x0, y - y0) for x, y in stacks]
            interior = plan(candidate, x1 - x0, y1 - y0, windows, entrance, around)
            if interior is None:
                continue
            quality = spread_quality(candidate, interior, box, pieces)
            known = interiors.get(candidate)
            if known is None or quality * interior.comfort > known[1] * known[0].comfort:
                interiors[candidate] = (interior, quality, box)
        return (gross, interiors) if interiors else None

    def _own_edges(self, pieces: list[np.ndarray]) -> list[FacadeEdge]:
        """Parts of the façades with windows allowed that stand on pieces of the floor."""
        starts = np.concatenate(pieces)
        ends = np.concatenate([np.roll(piece, -1, axis=0) for piece in pieces])
        own = []
        for edge in self._edges:
            if not edge.windows:
                continue
            origin = np.array(edge.start)
            direction = np.array(edge.end) - origin
            length = float(np.hypot(*direction))
            direction = direction / length
            normal = np.array([-direction[1], direction[0]])
            on_line = (np.abs((starts - origin) @ normal) < 0.02) & (np.abs((ends - origin) @ normal) < 0.02)
            for a, b in zip((starts[on_line] - origin) @ direction, (ends[on_line] - origin) @ direction):
                low, high = max(min(a, b), 0.0), min(max(a, b), length)
                if high - low > 0.05:
                    part = (tuple(origin + low * direction), tuple(origin + high * direction))
                    own.append(FacadeEdge(*part, edge.kind, edge.distance, edge.windows))
        return own

    def _side(self, pieces: list[list[np.ndarray]], door: tuple, weights: dict) -> tuple[float, list[tuple]]:
        """
        Dwellings along a row of bays (the pieces of each bay on one side of the corridor), their doors on the
        corridor (side, line, low, high, stair): the value of the best grouping and its groups (start, end, dwelling), a
        dwelling None for a bay given up.
        """
        areas = [sum(area(piece) for piece in bay) for bay in pieces]
        count = len(areas)
        best = [-math.inf] * (count + 1)
        best[0] = 0.0
        choice = [None] * (count + 1)
        for end in range(1, count + 1):
            for width in range(1, min(MAX_BAYS, end) + 1):
                start = end - width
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

    def _run(self, bays: list[_Bay], core_bays: int, access: Access, allowed: float, weights: dict) -> dict | None:
        """
        Layout of a run of bays from a core, the bays of the core first, then the others outwards, with the doors
        within the allowed distance from the stair: the far bays out of reach are given up to the common parts.
        """
        fallback = None
        for kept in range(len(bays), core_bays - 1, -1):
            layout = self._run_length(bays[:kept], core_bays, access, allowed, weights)
            if layout is None:
                continue
            layout["given up"] = [piece for bay in bays[kept:] for piece in bay.pieces()]
            if layout["door"] <= allowed + 1e-6:
                return layout
            fallback = fallback or layout
        return fallback

    def _run_length(self, bays: list[_Bay], core_bays: int, access: Access, allowed: float, weights: dict):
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
        # The corridor goes on from the landing or from the lobby of the core, straight or turning in its first bay
        # towards places that leave dwellings on both sides, or along a façade
        middle, half = 0.5 * (access.low + access.high), 0.5 * CORRIDOR_WIDTH
        centers = {round(middle, 2)}
        if depth >= 2 * MONO_MIN_DEPTH + CORRIDOR_WIDTH:
            lowest, highest = low + MONO_MIN_DEPTH + half, high - MONO_MIN_DEPTH - half
            centers |= {round(min(max(center, lowest), highest), 2) for center in (middle - 1.5, middle, middle + 1.5)}
        else:
            centers |= {round(low + half, 2), round(high - half, 2)}
        bands = [
            (
                center - half if center - half > low + FACADE_STRIP else low - 1.0,
                center + half if center + half < high - FACADE_STRIP else high + 1.0,
            )
            for center in sorted(centers, key=lambda center: abs(center - middle))
        ]
        count = len(bays) - core_bays
        lengths = {count}
        if depth <= THROUGH_MAX_DEPTH:
            lengths |= {0} if count <= max(END_BAYS) else {count - end for end in END_BAYS}
        trials = [
            (length, bool(access.outer), band)
            for length in sorted(lengths)
            for band in (bands if length else bands[:1])
        ]
        if access.outer and 0 in lengths:
            trials.append((0, False, bands[0]))
        best = None
        for length, landing, band in trials:
            layout = self._corridor(bays, core_bays, length, landing, band, access, weights)
            if layout is None:
                continue
            within = layout["door"] <= allowed + 1e-6
            key = (within, layout["value"] if within else -layout["door"])
            if best is None or key > best[0]:
                best = (key, layout)
        return best[1] if best is not None else None

    def _corridor(
        self, bays: list[_Bay], core_bays: int, length: int, landing: bool, band: tuple, access: Access, weights: dict
    ):
        """
        Layout of a run with a corridor along its first bays past the core, and a dwelling through the floor at its
        end; without corridor, the dwelling through the floor wraps the core. None if this dwelling is not viable.

        :param landing: whether dwellings open on the landing in front of the core.
        :param band: ordinates of the corridor; away from the access of the core, its first bay leads to it.
        """
        dwellings, corridors, doors, along = [], [], [], []
        value, door = 0.0, 0.0
        landing = landing and core_bays > 0
        served = core_bays + length if length or landing else 0
        outwards = bays[0].x_min < bays[-1].x_min or (len(bays) == 1 and bays[0].core is None)
        corridor_bays = bays[core_bays:served]
        if corridor_bays:
            low = min(bay.piece[:, 0].min() for bay in corridor_bays)
            high = max(bay.piece[:, 0].max() for bay in corridor_bays)
            start_line = low if outwards else high
        middle, half = 0.5 * (access.low + access.high), 0.5 * CORRIDOR_WIDTH
        turn = min(band[0], middle - half), max(band[1], middle + half)
        # Walk across the turn; the band along a façade is wider than the corridor
        aside = min(abs(band[0] + half - middle), abs(band[1] - half - middle))
        limits = [
            (middle - half, middle + half) if index < core_bays else turn if index == core_bays else band
            for index in range(served)
        ]
        own = [bay for bay in bays[:core_bays] if bay.core is not None]
        behind = []
        for side in ("back", "front"):
            # Behind a core at an end there is no corridor: its place goes to the side at the back
            pieces = [
                bay.pieces(y_max=edges[1 if index < core_bays and bay.core is None else 0])
                if side == "back"
                else bay.pieces(y_min=edges[1])
                for index, (bay, edges) in enumerate(zip(bays, limits))
            ]
            if sum(area(piece) for bay in pieces for piece in bay) < 1.0:
                continue
            y = band[0] if side == "back" else band[1]
            reached = [(low, high)] if corridor_bays else []
            if landing and own and side == ("front" if access.outer > 0 else "back"):
                reached.append((min(bay.x_min for bay in own), max(bay.x_max for bay in own)))
            if not reached:
                behind.extend(piece for bay in pieces for piece in bay)
                continue
            opening = (
                "N" if side == "back" else "S",
                y,
                min(bounds[0] for bounds in reached),
                max(bounds[1] for bounds in reached),
                -1 if outwards else 1,
            )
            side_value, groups = self._side(pieces, opening, weights)
            value += side_value
            for start, end, dwelling in groups:
                group = [piece for bay in pieces[start:end] for piece in bay]
                if dwelling is None:
                    dwellings.append(("lost", group))
                    continue
                _, kind, interior, quality, box = dwelling
                (xa, _), (xb, _) = interior.doors[0]
                place = box[0] + 0.5 * (xa + xb)
                beyond = corridor_bays and (place - start_line) * (1 if outwards else -1) > 0.0
                distance = abs(place - access.stair) + access.lateral + (aside if beyond else 0.0)
                door = max(door, distance)
                if corridor_bays:
                    doors.append((place - start_line) * (1 if outwards else -1) + 0.5 * abs(xb - xa))
                dwellings.append((kind, group, distance, interior, quality, box))
                along.append((len(dwellings) - 1, BAY * max(start - core_bays, 0)))
        # Without a dwelling at its end, the corridor stops after its last door: the dwelling along the rest takes it
        reach, taker = math.inf, None
        if corridor_bays and served == len(bays) and doors:
            reach = max(max(doors), BAY) + CORRIDOR_END
        cut = start_line + (reach if outwards else -reach) if corridor_bays else 0.0
        rest = []
        for bay, edges in zip(corridor_bays, limits[core_bays:]):
            corridor = clip_box(bay.piece, -math.inf, math.inf, *edges)
            kept = clip_box(corridor, -math.inf, cut, *edges) if outwards else clip_box(corridor, cut, math.inf, *edges)
            beyond = (
                clip_box(corridor, cut, math.inf, *edges) if outwards else clip_box(corridor, -math.inf, cut, *edges)
            )
            corridors.extend(piece for piece in (kept,) if len(piece) and area(piece) > 0.01)
            rest.extend(piece for piece in (beyond,) if len(piece) and area(piece) > 0.01)
        if rest:
            for index, start in along:
                kind, group, distance, interior, quality, box = dwellings[index]
                points = np.concatenate(group)
                x_min, x_max = points[:, 0].min() - 1e-3, points[:, 0].max() + 1e-3
                taken = [piece for piece in rest if x_min <= piece[:, 0].min() and piece[:, 0].max() <= x_max]
                if start > reach or not taken:
                    continue
                larger = spread_quality(kind, interior, box, group + taken)
                before, after = (sum(area(piece) for piece in pieces) for pieces in (group, group + taken))
                more = (after * larger - before * quality) * interior.comfort
                gain = LIVING_RATIO * TYPE_PRICES[kind] * weights[kind] * more
                if taker is None or gain > taker[0]:
                    left = [piece for piece in rest if not any(piece is other for other in taken)]
                    taker = (gain, index, (kind, group + taken, distance, interior, larger, box), left)
            if taker is not None:
                gain, index, dwelling, left = taker
                value += gain
                dwellings[index] = dwelling
                if left:
                    dwellings.append(("lost", left))
            else:
                corridors.extend(rest)
        if served < len(bays):
            pieces = behind + [piece for bay in bays[served:] for piece in bay.pieces()]
            behind = []
            # The door at the end of the corridor, or on the side of the core
            first = bays[max(served, core_bays)] if len(bays) > max(served, core_bays) else None
            if first is None:
                return None
            line = first.x_min if outwards else first.x_max
            opening = ("W" if outwards else "E", line, *band, 0)
            dwelling = self._interior(pieces, opening, weights)
            if dwelling is None:
                return None
            end_value, kind, interior, quality, box = dwelling
            value += end_value
            distance = abs(line - access.stair) + access.lateral + (aside if length else 0.0)
            door = max(door, distance)
            dwellings.append((kind, pieces, distance, interior, quality, box))
        if behind:
            dwellings.append(("lost", behind))
            value += LOST_VALUE * sum(area(piece) for piece in behind)
        return {"value": value, "door": door, "dwellings": dwellings, "corridors": corridors}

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

    def _part(
        self, level: int, polygon: np.ndarray, serving: list, allowed: float, weights: dict, top: bool, stacks: list
    ):
        """
        Dwellings, corridors, common pieces, walls and area given up of a part of a floor, its cores (index, core)
        serving it: with its corridors along the direction that they serve.
        """
        key = (
            level == 0,
            polygon.tobytes(),
            tuple(index for index, _ in serving),
            tuple((core.rectangle.key(), core.plan) for _, core in serving),
            allowed,
            tuple(weights.items()),
            tuple(stacks),
        )
        if key not in self._floors:
            extent = polygon.max(axis=0) - polygon.min(axis=0)
            axis = serving[0][1].plan.corridor_axis if serving else int(extent[1] > extent[0])
            self._floors[key] = self._part_along(axis, level, polygon, serving, allowed, weights, top, stacks)[1:]
        dwellings, *others = self._floors[key]
        return [replace(dwelling, level=level, top=top) for dwelling in dwellings], *others

    def _part_along(
        self, axis: int, level: int, polygon, serving: list, allowed: float, weights: dict, top: bool, stacks: list
    ):
        """Value and layout of a part of a floor (see _part) with its corridors along an axis."""
        xy = polygon if axis == 0 else polygon[:, ::-1]

        def to_uv(piece: np.ndarray) -> np.ndarray:
            return piece if axis == 0 else piece[:, ::-1]

        def core_box(core) -> tuple:
            rectangle = core.footprint
            if axis == 0:
                return rectangle.u_min, rectangle.u_max, rectangle.v_min, rectangle.v_max
            return rectangle.v_min, rectangle.v_max, rectangle.u_min, rectangle.u_max

        dwellings, corridors, commons, walls = [], [], [], []
        if not serving:
            return 0.0, dwellings, corridors, [to_uv(xy)], walls, area(xy)
        value, reachable = 0.0, True
        edges = self.facades.edges(polygon)
        if axis == 1:
            edges = [
                FacadeEdge(edge.end[::-1], edge.start[::-1], edge.kind, edge.distance, edge.windows) for edge in edges
            ]
        self._edges = edges
        self._stacks = tuple((u, v) if axis == 0 else (v, u) for u, v in stacks)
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
        accesses = [core.plan.access(core.rectangle) for _, core in serving]
        runs, core_bays = self._runs(bays, boxes)
        for i, access in enumerate(accesses):
            if access.direction:
                # A core at an end serves one direction: the bays behind it go with its own bays
                mine = sorted(core_bays[i][1], key=lambda j: access.direction * bays[j].middle)
                core_bays[i] = (access.direction, runs[(i, -access.direction)][::-1] + mine)
                runs[(i, -access.direction)] = []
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
        entries, scraps, passages = [], [], []
        for (i, direction), run in runs.items():
            first = core_bays[i][1] if core_bays[i][0] == direction else []
            if not run and not first:
                continue
            layout = self._run([bays[j] for j in first + run], len(first), accesses[i], allowed, weights)
            if layout is None:
                pieces = [piece for j in first + run for piece in bays[j].pieces()]
                commons.extend(to_uv(piece) for piece in pieces)
                lost += sum(area(piece) for piece in pieces)
                continue
            value += layout["value"]
            reachable &= layout["door"] <= allowed + 1e-6
            # A corridor to no door is given up with its bays
            served = any(entry[0] != "lost" for entry in layout["dwellings"])
            (passages if served else scraps).extend(layout["corridors"])
            scraps.extend(layout["given up"])
            for entry in layout["dwellings"]:
                if entry[0] == "lost":
                    scraps.extend(entry[1])
                else:
                    kind, pieces, *others = entry
                    entries.append([kind, list(pieces), *others, serving[i][0]])
        # The landings of the cores through, which the corridors leave
        for box, access in zip(boxes, accesses):
            if access.outer:
                strips = [clip_box(bay.piece, *box[:2], access.low, access.high) for bay in bays]
                passages.extend(strip for strip in strips if len(strip) and area(strip) > 0.01)
        scraps = share_scraps(entries, scraps)
        commons.extend(to_uv(piece) for piece in scraps)
        corridors.extend(to_uv(piece) for piece in passages)
        others = [[to_uv(piece) for piece in passages], commons]
        walls = separating_walls(
            [[to_uv(piece) for piece in entry[1]] for entry in entries], [pieces for pieces in others if pieces]
        )
        lost += sum(area(piece) for piece in scraps)
        for kind, pieces, distance, interior, quality, box, core in entries:
            issues = list(interior.issues)
            oversizes = room_oversizes(kind, spread_sizes(interior, box, pieces))
            if sum(excess for _, excess in oversizes) > OVERSIZE_ISSUE:
                rooms = ", ".join(f"{name} by {excess:.0f} m2" for name, excess in oversizes if excess > 0.5)
                issues.append(f"rooms too large: {rooms}")
            living, largest = LIVING_RATIO * sum(area(piece) for piece in pieces), TYPE_AREAS[kind][1]
            if living > largest + OVERSIZE_ISSUE:
                issues.append(f"{kind} of {living:.0f} m2, over {largest:.0f} m2")
            dwelling = Dwelling(
                level,
                kind,
                [to_uv(piece) for piece in pieces],
                sum(area(piece) for piece in pieces),
                interior.through,
                distance,
                core,
                top,
                layout=interior.layout,
                interior_issues=issues,
                quality=quality,
                interior=(interior, box, axis),
            )
            dwellings.append(dwelling)
        value += LOST_VALUE * lost - (0.0 if reachable else area(xy))
        return value, dwellings, corridors, commons, walls, lost

    def _layout(
        self, cores: CoreLayout, weights: dict, allowed: float, stacks: dict[int, list] | None = None
    ) -> DwellingLayout:
        """
        Dwellings of the building on cores, their doors within a distance from a stair, and on the waste water stacks
        (u, v) of the other floors on some levels.
        """
        dwellings, corridors, commons, walls = [], {}, {}, {}
        lost = 0.0
        for floor, parts in zip(self.building.floors, self.parts):
            for polygon in parts:
                serving = [
                    (index, core)
                    for index, core in enumerate(cores.cores)
                    if core.bottom_level <= floor.level <= max(core.top_level, 0) and core_inside(core, polygon)
                ]
                part = self._part(
                    floor.level, polygon, serving, allowed, weights, floor.top, (stacks or {}).get(floor.level, [])
                )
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
                for planned in self._arranged(cores, family):
                    layout = self.design(planned, family)
                    key = (layout.family, round(layout.living_area), planned.arrangement)
                    if key not in seen:
                        seen.add(key)
                        layouts.append(layout)
        return layouts

    def _useful_value(self, layout: DwellingLayout) -> float:
        """Useful area of a layout at the prices of the types, per m2 of floor."""
        value = sum(TYPE_PRICES[d.kind] * d.quality * d.comfort * d.living_area for d in layout.dwellings)
        return value / self.building.gross_area

    def _arranged(self, cores: CoreLayout, family: str) -> list[CoreLayout]:
        """
        Cores with their arrangements (see housing_components/core_plan.py): the one that leaves the most floor to the
        dwellings, and the best with its first core of the other kind, through or at an end, if it is nearly as good.
        """
        allowed = DOOR_TO_STAIR[family]
        weights = {kind: 1.0 if self.program.mix.get(kind, 0.0) > 0.0 else 0.6 for kind in DWELLING_TYPES}
        plans = [self.core_plans(core) for core in cores.cores]

        def arranged(chosen: list) -> CoreLayout:
            return replace(cores, cores=[replace(core, plan=plan) for core, plan in zip(cores.cores, chosen)])

        def value(chosen: list) -> float:
            layout = self._layout(arranged(chosen), weights, allowed)
            return self._useful_value(layout) - (1.0 if layout.max_door_distance > allowed + 1e-6 else 0.0)

        found = {}
        for axis, through in itertools.product((0, 1), (True, False)):
            usable = [[plan for plan in mine if plan.corridor_axis == axis] for mine in plans]
            first = [plan for plan in usable[0] if plan.through == through] if usable else []
            if not first or not all(usable):
                continue
            choices = [first, *usable[1:]]
            chosen = [mine[0] for mine in choices]
            # The best arrangement of each core in turn, the others as they are: its direction, then its mirror
            best = None
            for index, mine in enumerate(choices):
                turned = [plan for plan in mine if not plan.mirrored] or mine
                for step in range(len(turned) + 1):
                    plan = turned[step] if step < len(turned) else replace(chosen[index], mirrored=True)
                    if plan not in mine:
                        continue
                    trial = [*chosen[:index], plan, *chosen[index + 1 :]]
                    score = value(trial)
                    if best is None or score > best[0]:
                        best = (score, trial)
                    if step >= len(turned) - 1:
                        chosen = best[1]
            if through not in found or best[0] > found[through][0]:
                found[through] = best
        ranked = sorted(found.values(), key=lambda pair: -pair[0])
        return [arranged(chosen) for score, chosen in ranked if score > ranked[0][0] - ARRANGEMENT_MARGIN]

    def _furnish(self, dwelling: Dwelling):
        """Rooms, partitions, doors and windows of a dwelling, those of a same dwelling on another floor if any."""
        interior, box, axis = dwelling.interior
        key = (id(interior), tuple(box), axis, tuple(piece.tobytes() for piece in dwelling.pieces))
        if key not in self._furnished:
            dwelling.furnish()
            self._furnished[key] = dwelling
        known = self._furnished[key]
        for name in FURNITURE:
            setattr(dwelling, name, getattr(known, name))

    def _on_stacks(self, layout: DwellingLayout, weights: dict, allowed: float, target: dict) -> tuple:
        """
        Layout with its waste water stacks, and its difference with the mix: the ground floor and the top floors are
        laid out again on the stacks of the floors between them, and kept if they save more than they lose.
        """

        def drained(candidate: DwellingLayout) -> tuple:
            """Value of a layout in euros, its area for its stacks, the layout and its difference with the mix."""
            for dwelling in candidate.dwellings:
                self._furnish(dwelling)
            candidate.drainage = DrainageDesigner(candidate, self.ground_obstacles).design()
            counts = candidate.counts
            total = max(sum(counts.values()), 1)
            error = sum(abs(counts[kind] / total - target[kind]) for kind in DWELLING_TYPES)
            useful = sum(
                TYPE_PRICES[d.kind] * d.quality * d.interior[0].privacy_factor * d.living_area
                for d in candidate.dwellings
            )
            away = MIX_VALUE * error + self._plu_loss(counts)
            value = AREA_VALUE * (useful - away * self.building.gross_area) - candidate.drainage.value
            return value, candidate, error

        best = drained(layout)
        if not layout.dwellings:
            return best[1:]
        shapes = {
            floor.level: tuple(tuple(np.round(polygon, 2).ravel()) for polygon in parts)
            for floor, parts in zip(self.building.floors, self.parts)
        }
        upper = [shape for level, shape in shapes.items() if level > 0] or list(shapes.values())
        usual = max(upper, key=upper.count)
        reference = min(level for level, shape in shapes.items() if shape == usual and (level > 0 or len(shapes) == 1))
        # From the usual floor up and down, each floor of another shape on the stacks of the floor next to it
        stacks = {}
        levels = [(level, level - 1) for level in range(reference + 1, max(shapes) + 1)]
        levels += [(level, level + 1) for level in range(reference - 1, -1, -1)]
        for level, beside in levels:
            if level > 0 and shapes[level] == shapes[beside]:
                # Laid out as the floor next to it
                if beside in stacks:
                    stacks[level] = stacks[beside]
                continue
            side = -1 if beside < level else 1
            around = [
                stack.positions[beside]
                for stack in best[1].drainage.stacks
                if any(side * (served - beside) >= 0 for served in stack.served)
            ]
            same = [level]
            while side < 0 and shapes.get(same[-1] + 1) == shapes[level]:
                same.append(same[-1] + 1)
            tried = {**stacks, **{other: around for other in same}}
            candidate = drained(self._layout(layout.cores, weights, allowed, tried))
            if candidate[0] > best[0] and candidate[1].feasible >= best[1].feasible:
                best, stacks = candidate, tried
        return best[1:]

    def _lacks(self, counts: dict) -> list[tuple[str, float, str]]:
        """What the PLU requires of the dwellings and is not there: (rule, share that lacks, message)."""
        total, lacks = sum(counts.values()), []
        if self.zone is None or self.parking is None or not total:
            return lacks
        spaces, floor_area = self.parking
        if self.zone.large_dwellings is not None and floor_area >= self.zone.large_dwellings[0]:
            least, share = self.zone.large_dwellings[1], (counts["T4"] + counts["T5"]) / total
            if share < least - 1e-9:
                message = f"{share:.0%} of dwellings of 4 rooms or more, for {least:.0%} required by the PLU"
                lacks.append(("large", least - share, message))
        required = self.zone.parking.required_spaces(total, round(self.program.social_ratio * total), floor_area)
        if required > spaces:
            message = f"{required} parking spaces required by the PLU for {total} dwellings, {spaces} in the car park"
            lacks.append(("parking", (required - spaces) / required, message))
        return lacks

    def _plu_loss(self, counts: dict) -> float:
        """Value lost by a layout that the PLU does not allow, per m2 of floor."""
        lacks = self._lacks(counts)
        return PLU_VALUE[0] * bool(lacks) + PLU_VALUE[1] * sum(lack for _, lack, _ in lacks)

    def design(self, cores: CoreLayout, family: str) -> DwellingLayout:
        """
        Dwellings on cores, their doors within the distance from a stair of a fire safety family, the weights of
        the types following the mix of the program in a few rounds.
        """
        allowed = DOOR_TO_STAIR[family]
        target = {kind: self.program.mix.get(kind, 0.0) / sum(self.program.mix.values()) for kind in DWELLING_TYPES}
        weights = {kind: 1.0 if target[kind] > 0.0 else 0.6 for kind in DWELLING_TYPES}
        best, before = None, None
        for turn in range(MIX_ROUNDS + PLU_ROUNDS):
            if turn == MIX_ROUNDS:
                # From the best layout towards what the PLU requires, if it lacks
                weights = dict(best[3])
            lacks = {rule for rule, _, _ in self._lacks(best[2].counts)} if turn >= MIX_ROUNDS else set()
            if turn >= MIX_ROUNDS:
                if not lacks:
                    break
                for kind in DWELLING_TYPES:
                    if kind in ("T4", "T5"):
                        weights[kind] *= PLU_STEP
                    elif kind in ("T1", "T2"):
                        weights[kind] /= PLU_STEP if "parking" in lacks else PLU_STEP**0.5
            used = dict(weights)
            layout = self._layout(cores, weights, allowed)
            counts = layout.counts
            if turn > MIX_ROUNDS and counts == before:
                # The floors hold no more of them
                break
            before = counts
            total = max(sum(counts.values()), 1)
            error = sum(abs(counts[kind] / total - target[kind]) for kind in DWELLING_TYPES)
            # The useful area at the prices of the types, and the mix: a layout on the mix that wastes its floors
            # is not worth a fuller one a little away from it
            score = self._useful_value(layout) - MIX_VALUE * error - self._plu_loss(counts)
            if best is None or score > best[0]:
                best = (score, error, layout, used)
            for kind in DWELLING_TYPES if turn < MIX_ROUNDS else ():
                share = counts[kind] / total
                if target[kind] > 0.0:
                    step = (target[kind] / max(share, 0.02)) ** 0.5
                    weights[kind] *= min(max(step, 1.0 / MIX_STEP), MIX_STEP)
        layout, error = self._on_stacks(*best[2:], allowed, target)
        layout.issues.extend(layout.drainage.issues)
        layout.issues.extend(DesignIssue("PLU", message) for _, _, message in self._lacks(layout.counts))
        if error > 0.5:
            layout.issues.append(
                DesignIssue("dwellings", f"mix of the dwellings away from the program ({error:.0%})", blocking=False)
            )
        return layout
