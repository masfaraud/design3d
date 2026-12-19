"""
Interiors of the dwellings: their rooms, partitions, doors and windows, laid out by parametric templates.

A dwelling is laid out in the rectangle of its bays, from the sides of this rectangle where the PLU allows windows
(see housing_components/facades.py) and the side of its entrance door:

- on one façade (mono-orienté): the main rooms side by side along the façade, the living room with its open kitchen
  and the bedrooms, each lit by its window; behind them a passage, then the hall at the entrance, the bathroom, the
  WC and the storage, which need no window;
- through the floor (traversant): the living room on one façade, the bedrooms on the other, the hall, the bathroom,
  the WC and the passage between them;
- a dwelling too shallow for a service band behind its rooms puts its service rooms along the façade too, on its
  blind part if it has one.

The templates hold the minimums of a dwelling: a living room of 15 m2 (studio) to 28 m2 (T5), bedrooms of 9 m2 and
the main bedroom of 10.5 m2, at least 2.60 m wide, lit within 6 m of their window; a bathroom of 2.20 m x 2.20 m and
a hall of 1.50 m wide where a wheelchair turns (circle of 1.50 m), a separate WC from the T3, doors of 0.83 m of
passage. The windows aim at 1/6 of the living area. A dwelling that cannot hold the rooms of its type is not viable:
the layout of the dwellings tries the type under it, or gives up its bays.

The layout of a shape is cached: the dwellings of a building share a few shapes.
"""

import math
from dataclasses import dataclass, field
from functools import cache

BEDROOMS = {"T1": 0, "T2": 1, "T3": 2, "T4": 3, "T5": 4}
LIVING_ROOM_AREA = {"T1": 15.0, "T2": 20.0, "T3": 23.0, "T4": 25.0, "T5": 28.0}
BEDROOM_AREA = 9.0
MAIN_BEDROOM_AREA = 10.5
LIVING_ROOM_WIDTH = 3.3
BEDROOM_WIDTH = 2.6
MAIN_BEDROOM_WIDTH = 2.9
# Depth of the main rooms: at least, and at most to be lit from their window
MIN_ROOM_DEPTH = 2.8
MAX_ROOM_DEPTH = 6.0
NIGHT_ROOM_DEPTH = 4.2
# Service rooms
HALL_WIDTH = 1.5
BATHROOM_SIZE = 2.2
WC_WIDTH = 1.0
PASSAGE_WIDTH = 0.9
# Useful storage, beyond which the area is worth less
STORAGE_AREA = 6.0
# Room areas beyond which the area is worth less: half for the main rooms, a fifth for the service rooms
LARGE_ROOM = {"living room": 40.0, "bedroom": 14.0}
SERVICE_ROOM = {"hall": 6.0, "bathroom": 6.0, "WC": 2.0, "passage": 6.0}
# Windows (French windows): (width, height) of the window of a living room and of a bedroom, and their widest,
# when the glazing aimed at needs them
WINDOWS = {"living room": (2.4, 2.15), "bedroom": (1.4, 2.15)}
WIDEST_WINDOWS = {"living room": 4.0, "bedroom": 2.0}
WINDOW_MARGIN = 0.3
GLAZING_RATIO = 1.0 / 6.0
DOOR_WIDTH = 0.93
# Rooms the other rooms open on, by preference
CIRCULATIONS = ("passage", "hall", "living room")
MIN_FRONTAGE = 2.6
SIDES = ("S", "N", "W", "E")


@dataclass
class Interior:
    """
    Interior of a dwelling, in the frame of its rectangle (x from 0 to its width, y from 0 to its depth).

    :param kind: type of the dwelling.
    :param layout: template used, and the façades it opens on.
    :param rooms: rooms, (name, (x_min, y_min, x_max, y_max)).
    :param windows: windows, (start, end, height), on the sides of the rectangle.
    :param doors: doors, (start, end).
    :param quality: share of the area that is useful, the windows and the orientations counted.
    :param through: whether the main rooms open on two opposite façades.
    :param issues: what the dwelling lacks without being unviable.
    """

    kind: str
    layout: str
    rooms: list[tuple[str, tuple]]
    windows: list[tuple]
    doors: list[tuple]
    quality: float
    through: bool = False
    issues: list[str] = field(default_factory=list)

    @property
    def glazing(self) -> float:
        """Area of the windows."""
        return sum(math.dist(start, end) * height for start, end, height in self.windows)

    @property
    def partition_segments(self) -> list[tuple]:
        """
        Partitions, segments ((x, y), (x, y)): the sides of the rooms inside the rectangle, those of the rooms on both
        sides of a partition merged on each line.
        """
        width = max(box[2] for _, box in self.rooms)
        depth = max(box[3] for _, box in self.rooms)
        lines = {}
        for _, (x0, y0, x1, y1) in self.rooms:
            for axis, position, low, high in ((1, y0, x0, x1), (1, y1, x0, x1), (0, x0, y0, y1), (0, x1, y0, y1)):
                if abs(position) < 1e-6 or abs(position - (depth if axis else width)) < 1e-6 or high - low < 1e-6:
                    continue
                lines.setdefault((axis, round(position, 3)), []).append((low, high))
        segments = []
        for (axis, position), intervals in sorted(lines.items()):
            intervals.sort()
            low, high = intervals[0]
            for next_low, next_high in intervals[1:] + [(math.inf, math.inf)]:
                if next_low > high + 1e-6:
                    segments.append(
                        ((low, position), (high, position)) if axis else ((position, low), (position, high))
                    )
                    low, high = next_low, next_high
                else:
                    high = max(high, next_high)
        return segments

    @property
    def partitions(self) -> float:
        """Length of the partitions."""
        return sum(math.dist(start, end) for start, end in self.partition_segments)


def _frame(side: str, width: float, depth: float):
    """
    Frame of a template along a side of the rectangle: its length along the side, its depth into the rectangle,
    the map of its coordinates (a along the side, b from it) to the rectangle, and the names of the sides of the
    template (front on the side, back, left at a = 0, right).
    """
    if side == "S":
        return width, depth, (lambda a, b: (a, b)), {"S": "front", "N": "back", "W": "left", "E": "right"}
    if side == "N":
        return (
            width,
            depth,
            (lambda a, b: (width - a, depth - b)),
            {"N": "front", "S": "back", "E": "left", "W": "right"},
        )
    if side == "W":
        return depth, width, (lambda a, b: (b, depth - a)), {"W": "front", "E": "back", "N": "left", "S": "right"}
    return depth, width, (lambda a, b: (width - b, a)), {"E": "front", "W": "back", "S": "left", "N": "right"}


def _box(to_rectangle, a0: float, b0: float, a1: float, b1: float) -> tuple:
    """Box of the rectangle from a box of the template."""
    (x0, y0), (x1, y1) = to_rectangle(a0, b0), to_rectangle(a1, b1)
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def _main_rooms(kind: str, depth: float, frontage: float) -> list[tuple[str, float]] | None:
    """Main rooms along a frontage at a depth: (name, width), the extra frontage shared; None if they do not fit."""
    bedrooms = BEDROOMS[kind]
    widths = [("living room", max(LIVING_ROOM_WIDTH, LIVING_ROOM_AREA[kind] / depth))]
    for index in range(bedrooms):
        minimum = MAIN_BEDROOM_WIDTH if index == 0 else BEDROOM_WIDTH
        area = MAIN_BEDROOM_AREA if index == 0 else BEDROOM_AREA
        widths.append(("bedroom", max(minimum, area / depth)))
    return _share(widths, frontage)


def _share(widths: list[tuple[str, float]], frontage: float) -> list[tuple[str, float]] | None:
    """Rooms widened to a frontage, the living room taking half of the extra; None if they do not fit."""
    extra = frontage - sum(width for _, width in widths)
    if extra < -1e-6:
        return None
    if len(widths) == 1:
        return [(widths[0][0], frontage)]
    shares = [0.5] + [0.5 / (len(widths) - 1)] * (len(widths) - 1)
    return [(name, width + share * extra) for (name, width), share in zip(widths, shares)]


def _service(kind: str, length: float, door: str) -> list[tuple[str, float]] | None:
    """Service rooms along a length, the hall at the door end: (name, width); None if they do not fit."""
    rooms = [("hall", HALL_WIDTH), ("bathroom", BATHROOM_SIZE)]
    if BEDROOMS[kind] >= 2:
        rooms.append(("WC", WC_WIDTH))
    rest = length - sum(width for _, width in rooms)
    if rest < -1e-6:
        return None
    if rest > 0.3:
        rooms.append(("storage", rest))
    else:
        rooms[0] = ("hall", HALL_WIDTH + max(rest, 0.0))
    return rooms if door != "right" else rooms[::-1]


def _quality(kind: str, rooms: list[tuple[str, tuple]], glazing: float, through: bool) -> tuple[float, list[str]]:
    """Share of the area of a dwelling that is useful, its glazing and its orientation counted."""
    total = useful = storage = 0.0
    living = 0.0
    for name, (x0, y0, x1, y1) in rooms:
        area = (x1 - x0) * (y1 - y0)
        total += area
        if name == "storage":
            storage += area
            continue
        if name in LARGE_ROOM:
            living += area
            useful += min(area, LARGE_ROOM[name]) + 0.5 * max(area - LARGE_ROOM[name], 0.0)
        elif name in SERVICE_ROOM:
            useful += min(area, SERVICE_ROOM[name]) + 0.2 * max(area - SERVICE_ROOM[name], 0.0)
        else:
            useful += area
    useful += min(storage, STORAGE_AREA) + 0.3 * max(storage - STORAGE_AREA, 0.0)
    issues = []
    quality = useful / max(total, 1e-9)
    if glazing < GLAZING_RATIO * total * 0.9 - 1e-6:
        issues.append(f"windows of {glazing:.1f} m2 for {total:.0f} m2, under 1/6")
        quality *= 0.95
    if through:
        quality *= 1.03
    return quality, issues


def _windows(rooms: list[tuple[str, float, float]], to_rectangle, frontage: float, wide: bool = False) -> list:
    """
    Windows of the main rooms (name, a0, a1) on the front of a template, within its frontage with windows: of their
    usual width, or of their widest.
    """
    windows = []
    for name, a0, a1 in rooms:
        if name not in WINDOWS:
            continue
        a1 = min(a1, frontage)
        width, height = WINDOWS[name]
        width = min(WIDEST_WINDOWS[name] if wide else width, a1 - a0 - 2 * WINDOW_MARGIN)
        if width <= 0.4:
            continue
        middle = 0.5 * (a0 + a1)
        windows.append((to_rectangle(middle - 0.5 * width, 0.0), to_rectangle(middle + 0.5 * width, 0.0), height))
    return windows


def _glazed(rooms: list[tuple[str, tuple]], fronts: list[tuple]) -> list:
    """Windows of the main rooms on their fronts (rooms, map, frontage), widened if short of 1/6 of the area."""
    area = sum((x1 - x0) * (y1 - y0) for _, (x0, y0, x1, y1) in rooms)
    windows = [
        window for placed, to_rectangle, frontage in fronts for window in _windows(placed, to_rectangle, frontage)
    ]
    if sum(math.dist(s, e) * h for s, e, h in windows) < GLAZING_RATIO * area:
        windows = [
            window
            for placed, to_rectangle, frontage in fronts
            for window in _windows(placed, to_rectangle, frontage, wide=True)
        ]
    return windows


def _deep_living(kind: str, length: float, deep: float, frontage: float, to_rectangle, door_side: str, passage=True):
    """
    Rooms on one façade with the living room through the whole depth, its kitchen at the back, the bedrooms on the
    façade beside it, the passage and the service rooms behind them: (rooms, doors, main rooms placed), or None.
    Without passage, a single bedroom opens on the living room.
    """
    bedrooms = BEDROOMS[kind]
    if not bedrooms or deep > MAX_ROOM_DEPTH + 2.0 or (not passage and bedrooms > 1):
        return None
    service_depth = BATHROOM_SIZE + (PASSAGE_WIDTH if passage else 0.0)
    room_depth = min(MAX_ROOM_DEPTH, deep - service_depth)
    if room_depth < MIN_ROOM_DEPTH - 1e-6:
        return None
    beds = [
        max(
            MAIN_BEDROOM_WIDTH if i == 0 else BEDROOM_WIDTH,
            (MAIN_BEDROOM_AREA if i == 0 else BEDROOM_AREA) / room_depth,
        )
        for i in range(bedrooms)
    ]
    service = [HALL_WIDTH, BATHROOM_SIZE] + ([WC_WIDTH] if bedrooms >= 2 else [])
    living = min(frontage, length) - max(sum(beds), sum(service))
    if living < max(LIVING_ROOM_WIDTH, LIVING_ROOM_AREA[kind] / deep) - 1e-6:
        return None
    band = length - living
    scale = band / sum(beds)
    # The living room at the end of the door when the door is on a side; the bedrooms and the service band beyond
    left = door_side != "left"
    rooms = [("living room", _box(to_rectangle, 0.0 if left else band, 0.0, living if left else length, deep))]
    placed = [("living room", 0.0 if left else band, living if left else length)]
    doors = []
    a = living if left else 0.0
    for width in beds:
        rooms.append(("bedroom", _box(to_rectangle, a, 0.0, a + width * scale, room_depth)))
        placed.append(("bedroom", a, a + width * scale))
        doors.append((to_rectangle(a + 0.2, room_depth), to_rectangle(a + 0.2 + DOOR_WIDTH, room_depth)))
        a += width * scale
    start = living if left else 0.0
    passage_width = PASSAGE_WIDTH if passage else 0.0
    if passage:
        rooms.append(("passage", _box(to_rectangle, start, room_depth, start + band, room_depth + PASSAGE_WIDTH)))
    names = ["hall", "bathroom"] + (["WC"] if bedrooms >= 2 else [])
    extra = band - sum(service)
    widths = service + ([extra] if extra > 0.3 else [])
    if extra <= 0.3:
        widths[0] += max(extra, 0.0)
    names += ["storage"] if extra > 0.3 else []
    if not left:
        names, widths = names[::-1], widths[::-1]
    a = start
    for name, width in zip(names, widths):
        rooms.append((name, _box(to_rectangle, a, room_depth + passage_width, a + width, deep)))
        if name == "hall":
            if door_side == "back":
                doors.append((to_rectangle(a + 0.3, deep), to_rectangle(a + 0.3 + DOOR_WIDTH, deep)))
            else:
                edge = 0.0 if door_side == "left" else length
                doors.append((to_rectangle(edge, deep - 0.3 - DOOR_WIDTH), to_rectangle(edge, deep - 0.3)))
        a += width
    door_x = living if left else band
    if passage:
        doors.append((to_rectangle(door_x, room_depth + 0.05), to_rectangle(door_x, room_depth + 0.05 + DOOR_WIDTH)))
    else:
        # The bedroom opens on the living room, the hall on it at the back
        doors[0] = (to_rectangle(door_x, 0.5), to_rectangle(door_x, 0.5 + DOOR_WIDTH))
        doors.append((to_rectangle(door_x, room_depth + 0.3), to_rectangle(door_x, room_depth + 0.3 + DOOR_WIDTH)))
    return rooms, doors, placed


def _mono(kind: str, width: float, depth: float, windows: dict, door: str, side: str) -> Interior | None:
    """Interior on one façade."""
    length, deep, to_rectangle, names = _frame(side, width, depth)
    frontage = min(windows[side], length)
    if frontage < MIN_FRONTAGE:
        return None
    door_side = names[door]
    if door_side == "front":
        return None
    service_depth = BATHROOM_SIZE + (PASSAGE_WIDTH if BEDROOMS[kind] else 0.0)
    rooms, doors = [], []
    deep_living = _deep_living(kind, length, deep, frontage, to_rectangle, door_side)
    penalty = 1.0
    if deep_living is None:
        deep_living = _deep_living(kind, length, deep, frontage, to_rectangle, door_side, passage=False)
        penalty = 0.97
    if deep_living is not None:
        rooms, doors, placed = deep_living
        layout = f"one façade ({side}), deep living room" + ("" if penalty == 1.0 else ", bedroom off the living room")
    elif deep - MIN_ROOM_DEPTH >= service_depth - 1e-6:
        # Main rooms on the façade, the service band behind them
        room_depth = min(MAX_ROOM_DEPTH, deep - service_depth)
        main = _main_rooms(kind, room_depth, frontage)
        if main is None:
            return None
        if frontage < length - 1e-6:
            main[-1] = (main[-1][0], main[-1][1] + length - frontage)
        service = _service(kind, length, door_side)
        if service is None:
            return None
        a = 0.0
        placed = []
        for name, room_width in main:
            rooms.append((name, _box(to_rectangle, a, 0.0, a + room_width, room_depth)))
            placed.append((name, a, a + room_width))
            a += room_width
        b = room_depth
        if BEDROOMS[kind]:
            rooms.append(("passage", _box(to_rectangle, 0.0, b, length, b + PASSAGE_WIDTH)))
            b += PASSAGE_WIDTH
        a = 0.0
        for name, room_width in service:
            rooms.append((name, _box(to_rectangle, a, b, a + room_width, deep)))
            if name == "hall":
                if door_side == "back":
                    doors.append((to_rectangle(a + 0.3, deep), to_rectangle(a + 0.3 + DOOR_WIDTH, deep)))
                else:
                    edge = 0.0 if door_side == "left" else length
                    doors.append((to_rectangle(edge, b + 0.3), to_rectangle(edge, b + 0.3 + DOOR_WIDTH)))
            a += room_width
        for name, a0, a1 in placed:
            doors.append((to_rectangle(a0 + 0.2, room_depth), to_rectangle(a0 + 0.2 + DOOR_WIDTH, room_depth)))
        layout = f"one façade ({side})"
    else:
        # Too shallow: the service rooms along the façade, beside the main rooms
        service_length = HALL_WIDTH + BATHROOM_SIZE + (WC_WIDTH if BEDROOMS[kind] >= 2 else 0.0)
        main = _main_rooms(kind, deep, min(frontage, length - service_length))
        service = _service(kind, length - sum(w for _, w in main), "left") if main else None
        if main is None or service is None:
            return None
        a = 0.0
        placed = []
        for name, room_width in main + service:
            rooms.append((name, _box(to_rectangle, a, 0.0, a + room_width, deep)))
            placed.append((name, a, a + room_width))
            a += room_width
        doors.append((to_rectangle(length - HALL_WIDTH, deep), to_rectangle(length - HALL_WIDTH + DOOR_WIDTH, deep)))
        layout = f"one shallow façade ({side})"
    window_list = _glazed(rooms, [(placed, to_rectangle, frontage)])
    glazing = sum(math.dist(s, e) * h for s, e, h in window_list)
    quality, issues = _quality(kind, rooms, glazing, False)
    return Interior(kind, layout, rooms, window_list, doors, quality * penalty, False, issues)


def _through(kind: str, width: float, depth: float, windows: dict, door: str, side: str) -> Interior | None:
    """Interior through the floor: the living room on a façade, the bedrooms on the opposite one."""
    length, deep, to_rectangle, names = _frame(side, width, depth)
    opposite = {"S": "N", "N": "S", "W": "E", "E": "W"}[side]
    day, night = min(windows[side], length), min(windows[opposite], length)
    if day < LIVING_ROOM_WIDTH or night < MIN_FRONTAGE or BEDROOMS[kind] == 0:
        return None
    door_side = names[door]
    if door_side not in ("left", "right"):
        return None
    bedrooms = BEDROOMS[kind]
    night_fit = max(int((night + 1e-6) // BEDROOM_WIDTH), 0)
    night_rooms = min(bedrooms, night_fit)
    day_rooms = bedrooms - night_rooms
    middle_depth = BATHROOM_SIZE + PASSAGE_WIDTH
    night_depth = min(NIGHT_ROOM_DEPTH, max(MIN_ROOM_DEPTH, deep - middle_depth - MIN_ROOM_DEPTH))
    day_depth = min(MAX_ROOM_DEPTH, deep - middle_depth - night_depth)
    if day_depth < MIN_ROOM_DEPTH - 1e-6:
        return None
    day_widths = [("living room", max(LIVING_ROOM_WIDTH, LIVING_ROOM_AREA[kind] / day_depth))]
    day_widths += [("bedroom", max(BEDROOM_WIDTH, BEDROOM_AREA / day_depth))] * day_rooms
    night_widths = [
        (
            "bedroom",
            max(
                MAIN_BEDROOM_WIDTH if i == 0 else BEDROOM_WIDTH,
                (MAIN_BEDROOM_AREA if i == 0 else BEDROOM_AREA) / night_depth,
            ),
        )
        for i in range(night_rooms)
    ]
    day_main, night_main = _share(day_widths, day), _share(night_widths, night)
    service = _service(kind, length, door_side)
    if day_main is None or night_main is None or service is None:
        return None
    if day < length - 1e-6:
        day_main[-1] = (day_main[-1][0], day_main[-1][1] + length - day)
    if night < length - 1e-6:
        night_main[-1] = (night_main[-1][0], night_main[-1][1] + length - night)
    rooms, doors, placed_day, placed_night = [], [], [], []
    a = 0.0
    for name, room_width in day_main:
        rooms.append((name, _box(to_rectangle, a, 0.0, a + room_width, day_depth)))
        placed_day.append((name, a, a + room_width))
        a += room_width
    a = 0.0
    for name, room_width in night_main:
        rooms.append((name, _box(to_rectangle, a, deep - night_depth, a + room_width, deep)))
        placed_night.append((name, a, a + room_width))
        doors.append(
            (to_rectangle(a + 0.2, deep - night_depth), to_rectangle(a + 0.2 + DOOR_WIDTH, deep - night_depth))
        )
        a += room_width
    b0, b1 = day_depth, deep - night_depth - PASSAGE_WIDTH
    rooms.append(("passage", _box(to_rectangle, 0.0, b1, length, deep - night_depth)))
    a = 0.0
    for name, room_width in service:
        rooms.append((name, _box(to_rectangle, a, b0, a + room_width, b1)))
        if name == "hall":
            edge = 0.0 if door_side == "left" else length
            doors.append((to_rectangle(edge, b0 + 0.2), to_rectangle(edge, b0 + 0.2 + DOOR_WIDTH)))
        a += room_width
    for name, a0, _ in placed_day:
        doors.append((to_rectangle(a0 + 0.2, day_depth), to_rectangle(a0 + 0.2 + DOOR_WIDTH, day_depth)))
    _, _, to_back, _ = _frame(opposite, width, depth)
    window_list = _glazed(
        rooms,
        [
            (placed_day, to_rectangle, day),
            ([(n, length - a1, length - a0) for n, a0, a1 in placed_night], to_back, night),
        ],
    )
    glazing = sum(math.dist(s, e) * h for s, e, h in window_list)
    quality, issues = _quality(kind, rooms, glazing, True)
    return Interior(kind, f"through ({side} and {opposite})", rooms, window_list, doors, quality, True, issues)


def _shared_side(box: tuple, other: tuple) -> tuple | None:
    """Side shared by two boxes of rooms: (axis of the side, its position, low, high), None if they do not touch."""
    for axis in (0, 1):
        # A side at x = constant (axis 0) or y = constant (axis 1)
        for position in (box[axis + 2], box[axis]):
            if abs(position - other[axis]) < 1e-6 or abs(position - other[axis + 2]) < 1e-6:
                low = max(box[1 - axis], other[1 - axis])
                high = min(box[3 - axis], other[3 - axis])
                if high - low >= DOOR_WIDTH + 0.05:
                    return axis, position, low, high
    return None


def _door(side: tuple) -> tuple:
    """Door on a shared side, near its start with a jamb of 0.20 m at most."""
    axis, position, low, high = side
    start = low + max(0.025, min(0.2, 0.5 * (high - low - DOOR_WIDTH)))
    if axis == 0:
        return (position, start), (position, start + DOOR_WIDTH)
    return (start, position), (start + DOOR_WIDTH, position)


def _with_doors(interior: Interior, width: float, depth: float) -> Interior | None:
    """
    Interior with a door to every room: from the hall, the passage and the living room open on each other, then
    every other room opens on one of them, the passage first, the hall, the living room last; None if a room
    cannot be reached. The entrance door, on a side of the rectangle, is kept.
    """

    def outside(door) -> bool:
        (xa, ya), (xb, yb) = door
        return any(
            abs(a - value) < 1e-6 and abs(b - value) < 1e-6
            for a, b, value in ((xa, xb, 0.0), (xa, xb, width), (ya, yb, 0.0), (ya, yb, depth))
        )

    def preference(index: int) -> int:
        return CIRCULATIONS.index(interior.rooms[index][0])

    doors = [door for door in interior.doors if outside(door)]
    halls = [index for index, (name, _) in enumerate(interior.rooms) if name == "hall"]
    if not halls:
        return None
    reached = {halls[0]}
    circulations = [index for index, (name, _) in enumerate(interior.rooms) if name in CIRCULATIONS]
    # The rooms of circulation, reached from the hall, then every other room on one of them
    grown = True
    while grown:
        grown = False
        for index in circulations:
            if index in reached:
                continue
            for other in sorted(reached, key=preference):
                side = _shared_side(interior.rooms[index][1], interior.rooms[other][1])
                if side is not None:
                    doors.append(_door(side))
                    reached.add(index)
                    grown = True
                    break
    for index, (name, box) in enumerate(interior.rooms):
        if index in reached:
            continue
        if name in CIRCULATIONS:
            return None
        for other in sorted((i for i in reached if interior.rooms[i][0] in CIRCULATIONS), key=preference):
            side = _shared_side(box, interior.rooms[other][1])
            if side is not None:
                doors.append(_door(side))
                reached.add(index)
                break
        else:
            return None
    interior.doors = doors
    return interior


@cache
def _plan(kind: str, width: float, depth: float, windows: tuple, door: str) -> Interior | None:
    """Best interior of a dwelling shape, rounded for the cache."""
    lengths = dict(zip(SIDES, windows))
    candidates = []
    for side in SIDES:
        if lengths[side] >= MIN_FRONTAGE:
            candidates.append(_mono(kind, width, depth, lengths, door, side))
            candidates.append(_through(kind, width, depth, lengths, door, side))
    candidates = [_with_doors(candidate, width, depth) for candidate in candidates if candidate is not None]
    candidates = [candidate for candidate in candidates if candidate is not None]
    return max(candidates, key=lambda candidate: candidate.quality) if candidates else None


def plan(kind: str, width: float, depth: float, windows: dict, door: str) -> Interior | None:
    """
    Interior of a dwelling of a type in a rectangle (width along x, depth along y), with the lengths of its sides
    S (y = 0), N (y = depth), W (x = 0) and E (x = width) where windows are allowed, its entrance door on a side;
    None if no template holds the rooms of its type.
    """
    rounded = tuple(round(2.0 * windows.get(side, 0.0)) / 2.0 for side in SIDES)
    return _plan(kind, round(width, 1), round(depth, 1), rounded, door)
