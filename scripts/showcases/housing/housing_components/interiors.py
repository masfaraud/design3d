"""
Interiors of the dwellings: their rooms, partitions, doors and windows, laid out by parametric templates.

A dwelling is laid out in a rectangle, from the parts of its sides where the PLU allows windows (see
housing_components/facades.py) and the part of a side where its entrance door may open. The templates tile the
rectangle with rooms, seen from each side with windows and mirrored:

- a studio: the living room on the façade, the hall, the bathroom and the kitchen behind it, or beside it where the
  dwelling is shallow;
- on one façade (mono-orienté): the living room and its kitchen through the depth, and beside them the bedrooms on
  the façade with the service rooms behind, along a passage or not; at a corner of the building, a bedroom takes the
  end of the service rooms, lit from the other façade;
- in a shallow dwelling, the bedrooms and the service rooms all on the façade, along a hall;
- two rooms too narrow for that: the kitchen, the hall and the bathroom behind the living room and the bedroom;
- in both, the bedrooms on a passage or a lobby of their own, apart from the hall, where the width allows it;
- through the floor (traversant): the living room on one façade, the bedrooms on the other, the service rooms and
  the kitchen between them.

The passage stops at the last door it serves, the kitchen is open on the living room or takes a corner of it, and the
widths of the rooms aim at the usual areas of their type: the area beyond them counts less in the quality of the
interior, and the area beyond their largest sizes (a WC of 3 m2, a bedroom of 16 m2, a living room of 26 to 44 m2) or
their largest length counts against it. The split of the floors and the prices use this quality, so that an area given
too generously turns into a bedroom more, goes to the dwelling beside or splits the floor otherwise. The privacy of the bedrooms (seen from the entrance door,
near it, mixed with the day rooms, along their noise) weighs on the choice of the interior and on the split of the
floors, not on the prices. An interior works with a window for each main room, the entrance door in the hall and a way
from it to every room: the best one that works is kept.

The minimums of a dwelling: a living room with its kitchen of 18 m2 (studio) to 30 m2 (T5), bedrooms of 9 m2 and a
main bedroom of 10.5 m2, at least 2.60 m wide, lit within 6 m of their window; a bathroom of 2.20 m x 2.20 m and a
hall of 1.50 m wide where a wheelchair turns (circle of 1.50 m), a separate WC from the T3, doors of 0.83 m of
passage. The windows aim at 1/6 of the area. A dwelling that cannot hold the rooms of its type is not viable: the
layout of the dwellings tries the type under it, too large for it, or gives up its bays.
"""

import itertools
import math
from dataclasses import dataclass, field, replace
from functools import cache

BEDROOMS = {"T1": 0, "T2": 1, "T3": 2, "T4": 3, "T5": 4}
# Living room and kitchen: at least, and at most
LIVING_AREA = {"T1": (18.0, 26.0), "T2": (20.0, 30.0), "T3": (23.0, 34.0), "T4": (26.0, 38.0), "T5": (30.0, 44.0)}
MIN_LIVING_ROOM_AREA = 14.0
LIVING_ROOM_WIDTH = 3.3
BEDROOM_AREA = 9.0
MAIN_BEDROOM_AREA = 10.5
BEDROOM_WIDTH = 2.6
MAIN_BEDROOM_WIDTH = 2.8
# Depth of the main rooms from their window: at least, and at most to be lit; depth of the bedrooms at most
MIN_ROOM_DEPTH = 2.8
MAX_ROOM_DEPTH = 6.0
MAX_BEDROOM_DEPTH = 5.2
# A living room deeper than this has its kitchen at the back
LIVING_KITCHEN_DEPTH = 7.0
# Service rooms
HALL_WIDTH = 1.5
BATHROOM_SIZE = 2.2
MIN_BATHROOM_WIDTH = 1.7
WC_WIDTH = 1.0
PASSAGE_WIDTH = 1.0
GALLERY_WIDTH = 1.2
MIN_KITCHEN_WIDTH = 0.6
MIN_STORAGE_WIDTH = 0.6
# Kitchen in a corner of the living room: its area, its least and largest sides, its distance to the doors and the
# width left beside it; a kitchen larger than LARGE_KITCHEN times this area is cut down to a corner too
LARGE_KITCHEN = 1.6
KITCHEN_AREA = {"T1": 4.5, "T2": 6.0, "T3": 7.0, "T4": 8.0, "T5": 9.0}
KITCHEN_SIDES = (1.8, 3.6)
KITCHEN_DOOR_DISTANCE = 0.6
KITCHEN_PASSAGE = 1.5
# What a kitchen apart from the ducts costs in the choice of its corner, in m2 of error on its area
AWAY_KITCHEN = 1.5
# Areas of the rooms beyond which the area is worth a part of it, and this part
USEFUL_AREA = {"bedroom": 14.0, "hall": 5.0, "bathroom": 6.0, "WC": 2.4, "passage": 4.0, "storage": 4.0}
EXCESS_VALUE = {"bedroom": 0.4, "hall": 0.1, "bathroom": 0.2, "WC": 0.1, "passage": 0.0, "storage": 0.1}
# Largest rooms, and their longest side over their width: the area beyond is not sold, it goes to another room, to
# another bedroom or to the dwelling beside, and costs a little more than bays given up would if no layout avoids it
MAX_AREA = {"bedroom": 16.0, "hall": 7.0, "bathroom": 7.5, "WC": 3.0, "passage": 8.0, "storage": 5.0}
MAX_RATIO = {"bedroom": 2.0, "bathroom": 2.4, "WC": 2.5, "storage": 4.0}
OVERSIZE_VALUE = -0.3
# Windows (French windows): (width, height) of the window of a living room and of a bedroom, and their widest,
# when the glazing aimed at needs them
WINDOWS = {"living room": (2.4, 2.15), "bedroom": (1.4, 2.15)}
WIDEST_WINDOWS = {"living room": 4.0, "bedroom": 2.0}
MIN_WINDOW_WIDTH = 0.9
WINDOW_MARGIN = 0.2
GLAZING_RATIO = 1.0 / 6.0
DOOR_WIDTH = 0.93
# Quality lost per metre of the entrance door away from the end of its interval towards the stair
DOOR_AWAY = 0.004
DOOR_ROOM = DOOR_WIDTH + 0.05
# Privacy of the bedrooms: weight of its lack in the choice of the interiors and of the split of the floors (not in the
# prices, which the market does not tell), and weights of its defects
PRIVACY_WEIGHT = 0.15
PRIVACY_DEFECTS = {"seen": 0.4, "near": 0.25, "mixed": 0.2, "noise": 0.15}
# Distance of the door of a bedroom from the entrance door beyond which it is not near it
PRIVATE_DISTANCE = 3.0
# Point of view of a visitor, from the entrance door
VISITOR_STEP = 0.4
# Ducts of the waste water: distance from a duct to a wet room it serves, at most (the WC needs a pipe of 100 mm on a
# slope), and side of a duct
WET_REACH = {"WC": 1.0, "bathroom": 1.5, "kitchen": 3.0}
DUCT_SIZE = 0.5
# Share of the value of a dwelling lost for each duct after the first one; for each group of wet rooms away from the
# stacks of the floors above and below; for each of these stacks that falls where it cannot stand (it is offset in a
# false ceiling), in a main room, in the hall
EXTRA_DUCT = 0.01
AWAY_FROM_STACKS = 0.03
STACK_IN_ROOM = {"blocked": 0.03, "living room": 0.015, "bedroom": 0.015, "hall": 0.004}
# Interiors kept for the stacks to choose between them: their score, as a share of the best one
SCORE_MARGIN = 0.86
NIGHT_ROOMS = ("bedroom", "bathroom", "WC", "passage", "storage")
# Rooms the other rooms open on, by preference
CIRCULATIONS = ("passage", "hall", "living room")
SIDES = ("S", "N", "W", "E")
EPSILON = 1e-6


@dataclass
class Interior:
    """
    Interior of a dwelling, in the frame of its rectangle (x from 0 to its width, y from 0 to its depth).

    :param kind: type of the dwelling.
    :param layout: template used, and the façade it is seen from.
    :param rooms: rooms, (name, (x_min, y_min, x_max, y_max)), tiling the rectangle.
    :param windows: windows, (start, end, height), on the sides of the rectangle.
    :param doors: doors, (start, end), the entrance door first.
    :param quality: share of the area that is useful, the lack of windows counted.
    :param through: whether the main rooms open on two opposite façades.
    :param issues: what the dwelling lacks without being unviable.
    :param privacy: privacy of the bedrooms, from 0 to 1 (see _privacy).
    :param exposed: bedrooms whose door is seen from the entrance door.
    :param drainage: share of the value that the ducts of the waste water leave (see _drainage).
    :param stacks: waste water stacks of the other floors around it, (x, y) in its rectangle.
    """

    kind: str
    layout: str
    rooms: list[tuple[str, tuple]]
    windows: list[tuple]
    doors: list[tuple]
    quality: float
    through: bool = False
    issues: list[str] = field(default_factory=list)
    privacy: float = 1.0
    exposed: int = 0
    drainage: float = 1.0
    stacks: tuple = ()

    @property
    def privacy_factor(self) -> float:
        """Factor of the quality for the privacy of the bedrooms."""
        return 1.0 - PRIVACY_WEIGHT * (1.0 - self.privacy)

    @property
    def comfort(self) -> float:
        """Factor of the quality for the privacy of the bedrooms and the ducts, to choose between interiors."""
        return self.privacy_factor * self.drainage

    @property
    def glazing(self) -> float:
        """Area of the windows."""
        return sum(math.dist(start, end) * height for start, end, height in self.windows)

    @property
    def partition_segments(self) -> list[tuple]:
        """Partitions, segments ((x, y), (x, y)): the sides shared by two rooms, but the kitchen and its living room."""
        lines = {}
        for (name, box), (other_name, other) in itertools.combinations(self.rooms, 2):
            if {name, other_name} == {"living room", "kitchen"}:
                continue
            side = _shared_side(box, other, 0.01)
            if side is not None:
                axis, position, low, high = side
                lines.setdefault((axis, round(position, 3)), []).append((low, high))
        segments = []
        for (axis, position), intervals in sorted(lines.items()):
            for low, high in _union(intervals):
                segments.append(
                    ((position, low), (position, high)) if axis == 0 else ((low, position), (high, position))
                )
        return segments

    @property
    def partitions(self) -> float:
        """Length of the partitions."""
        return sum(math.dist(start, end) for start, end in self.partition_segments)


def _union(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Union of intervals, sorted."""
    result = []
    for low, high in sorted(intervals):
        if result and low <= result[-1][1] + EPSILON:
            result[-1] = (result[-1][0], max(result[-1][1], high))
        else:
            result.append((low, high))
    return result


def _shared_side(box: tuple, other: tuple, least: float = DOOR_ROOM) -> tuple | None:
    """
    Side shared by two boxes of rooms over a length at least: (axis, position, low, high), the side at x = position
    for the axis 0 and at y = position for the axis 1; None if they do not touch.
    """
    for axis in (0, 1):
        for position, opposite in ((box[axis + 2], other[axis]), (box[axis], other[axis + 2])):
            if abs(position - opposite) < EPSILON:
                low = max(box[1 - axis], other[1 - axis])
                high = min(box[3 - axis], other[3 - axis])
                if high - low >= least - EPSILON:
                    return axis, position, low, high
    return None


def _length(box: tuple) -> float:
    """Longest side of a box."""
    return max(box[2] - box[0], box[3] - box[1])


def _area(box: tuple) -> float:
    """Area of a box."""
    return (box[2] - box[0]) * (box[3] - box[1])


# Templates: tilings of a rectangle by rooms, in the frame (a, b) of a façade, a along it and b inwards


def _row(names: list[str], widths: list[float], a: float, b0: float, b1: float) -> list[tuple[str, tuple]]:
    """Rooms side by side along the façade from an abscissa, between two depths."""
    rooms = []
    for name, width in zip(names, widths):
        rooms.append((name, (a, b0, a + width, b1)))
        a += width
    return rooms


def _bedroom_widths(count: int, depth: float) -> list[float]:
    """Least widths of bedrooms of a depth, the main one first."""
    return [
        max(MAIN_BEDROOM_WIDTH, MAIN_BEDROOM_AREA / depth) if i == 0 else max(BEDROOM_WIDTH, BEDROOM_AREA / depth)
        for i in range(count)
    ]


def _service_rows(kind: str, width: float, kitchen: bool):
    """
    Rows of service rooms filling a width, (names, widths): the hall first, last or between, the rest of the width
    given to a kitchen at the start of the row (towards the living room), to a storage or to the hall.
    """
    sizes = {"hall": HALL_WIDTH, "bathroom": BATHROOM_SIZE}
    orders = [("hall", "bathroom"), ("bathroom", "hall")]
    if BEDROOMS[kind] >= 2:
        sizes["WC"] = WC_WIDTH
        orders = [("hall", "WC", "bathroom"), ("bathroom", "WC", "hall"), ("WC", "hall", "bathroom")]
    rest = width - sum(sizes.values())
    if rest < -EPSILON:
        return
    for order in orders:
        widths = [sizes[name] for name in order]
        if rest < MIN_STORAGE_WIDTH:
            widths[order.index("bathroom")] += max(rest, 0.0)
            yield list(order), widths
            continue
        yield [*order, "storage"], [*widths, rest]
        yield ["storage", *order], [rest, *widths]
        if kitchen:
            yield ["kitchen", *order], [rest, *widths]
            if rest > MIN_KITCHEN_WIDTH + 1.0 + MIN_STORAGE_WIDTH:
                yield ["kitchen", *order, "storage"], [rest - 1.0, *widths, 1.0]


def _studio(kind: str, length: float, deep: float):
    """Studios: the living room on the façade, the service rooms and the kitchen behind it."""
    if BEDROOMS[kind]:
        return
    for service in {BATHROOM_SIZE, max(BATHROOM_SIZE, deep - MAX_ROOM_DEPTH)}:
        depth = deep - service
        if not MIN_ROOM_DEPTH - EPSILON <= depth <= MAX_ROOM_DEPTH + EPSILON or service > 3.5:
            continue
        for names, widths in _service_rows(kind, length, True):
            yield "studio", [("living room", (0.0, 0.0, length, depth)), *_row(names, widths, 0.0, depth, deep)]


def _shallow_studio(kind: str, length: float, deep: float):
    """Studios in a shallow dwelling: the living room through the depth, the hall and the bathroom beside it."""
    bathroom = deep - HALL_WIDTH
    if BEDROOMS[kind] or deep > MAX_ROOM_DEPTH or bathroom < BATHROOM_SIZE:
        return
    for services in (BATHROOM_SIZE, 1.8):
        living = length - services
        if living >= LIVING_ROOM_WIDTH:
            yield (
                "studio, services beside",
                [
                    ("living room", (0.0, 0.0, living, deep)),
                    ("bathroom", (living, 0.0, length, bathroom)),
                    ("hall", (living, bathroom, length, deep)),
                ],
            )


def _behind(kind: str, length: float, deep: float):
    """Narrow two rooms: the living room and the bedroom on the façade, the kitchen, the hall and the bathroom behind."""
    if BEDROOMS[kind] != 1:
        return
    for service in (BATHROOM_SIZE, 2.5, 2.8, 3.1):
        depth = deep - service
        if not MIN_ROOM_DEPTH <= depth <= MAX_ROOM_DEPTH:
            continue
        living = LIVING_ROOM_WIDTH
        while living <= length - MAIN_BEDROOM_WIDTH + EPSILON:
            # The hall opens on both rooms, across their partition
            hall = living - DOOR_ROOM
            bathroom = hall + 2.0 * DOOR_ROOM
            if length - bathroom >= MIN_BATHROOM_WIDTH:
                yield (
                    "services behind",
                    [
                        ("living room", (0.0, 0.0, living, depth)),
                        ("bedroom", (living, 0.0, length, depth)),
                        ("kitchen", (0.0, depth, hall, deep)),
                        ("hall", (hall, depth, bathroom, deep)),
                        ("bathroom", (bathroom, depth, length, deep)),
                    ],
                )
            living = round(living + 0.25, 3)


def _night_lobby(kind: str, length: float, deep: float):
    """Two rooms, the services behind them, the bedroom and the bathroom on a lobby apart from the hall."""
    if BEDROOMS[kind] != 1:
        return
    for service in (BATHROOM_SIZE, 2.5, 2.8, 3.1):
        depth = deep - service
        if not MIN_ROOM_DEPTH <= depth <= MAX_ROOM_DEPTH:
            continue
        living = LIVING_ROOM_WIDTH
        while living <= length - max(MAIN_BEDROOM_WIDTH, PASSAGE_WIDTH + MIN_BATHROOM_WIDTH) + EPSILON:
            lobby = living + PASSAGE_WIDTH
            yield (
                "services behind, night lobby",
                [
                    ("living room", (0.0, 0.0, living, depth)),
                    ("bedroom", (living, 0.0, length, depth)),
                    ("kitchen", (0.0, depth, living - HALL_WIDTH, deep)),
                    ("hall", (living - HALL_WIDTH, depth, living, deep)),
                    ("passage", (living, depth, lobby, deep)),
                    ("bathroom", (lobby, depth, length, deep)),
                ],
            )
            living = round(living + 0.25, 3)


def _beside(kind: str, length: float, deep: float):
    """The living room and its kitchen through the depth, the bedrooms and the service rooms beside them."""
    bedrooms = BEDROOMS[kind]
    if not bedrooms or deep > MAX_ROOM_DEPTH + 4.0:
        return
    least, usual = LIVING_AREA[kind]
    for corner, passage in itertools.product((0, 1), (PASSAGE_WIDTH, 0.0)):
        front = bedrooms - corner
        if front < 1 or (not passage and (front > 2 or corner)):
            continue
        service_least = BATHROOM_SIZE if not corner else max(BATHROOM_SIZE, MIN_ROOM_DEPTH - passage)
        for service in {service_least, 2.6, 3.0, round(deep - passage - 4.0, 2), round(deep - passage - 5.0, 2)}:
            depth = deep - passage - service
            if service < service_least - EPSILON or not MIN_ROOM_DEPTH - EPSILON <= depth <= MAX_BEDROOM_DEPTH:
                continue
            corner_width = max(BEDROOM_WIDTH, BEDROOM_AREA / (service + passage)) if corner else 0.0
            widths = _bedroom_widths(front, depth)
            services = HALL_WIDTH + BATHROOM_SIZE + (WC_WIDTH if bedrooms >= 2 else 0.0)
            band_least = max(sum(widths), services + corner_width)
            living_least = max(LIVING_ROOM_WIDTH, least / deep)
            if band_least + living_least > length + EPSILON:
                continue
            bands = {band_least, length - living_least}
            bands |= {
                min(max(length - area / deep, band_least), length - living_least) for area in (usual, 0.85 * usual)
            }
            for band in {round(band, 3) for band in bands}:
                living = length - band
                scale = band / sum(widths)
                beds = _row(["bedroom"] * front, [width * scale for width in widths], living, 0.0, depth)
                last_bed = beds[-1][1][0]
                if deep > LIVING_KITCHEN_DEPTH:
                    base = [
                        ("living room", (0.0, 0.0, living, MAX_ROOM_DEPTH)),
                        ("kitchen", (0.0, MAX_ROOM_DEPTH, living, deep)),
                    ]
                else:
                    base = [("living room", (0.0, 0.0, living, deep))]
                back = depth + passage
                for corner_try in {corner_width, max(corner_width, band - services)} if corner else {0.0}:
                    row_width = band - corner_try
                    for names, row in _service_rows(kind, row_width, False):
                        rooms = base + beds + _row(names, row, living, back, deep)
                        end = length
                        if corner:
                            end = length - corner_try
                            rooms.append(("bedroom", (end, depth, length, deep)))
                        elif passage and rooms[-1][1][0] >= last_bed + DOOR_ROOM and rooms[-1][0] != "hall":
                            # The passage stops at the last room of the row, which takes its end
                            name, (a0, _, a1, b1) = rooms[-1]
                            rooms[-1] = (name, (a0, depth, a1, b1))
                            end = a0
                        if passage:
                            rooms.append(("passage", (living, depth, end, back)))
                        yield "corner" if corner else "one façade", rooms


def _gallery(kind: str, length: float, deep: float):
    """In a shallow dwelling: the bedrooms and the service rooms on the façade beside the living room, along a hall."""
    bedrooms = BEDROOMS[kind]
    depth = deep - GALLERY_WIDTH
    if bedrooms < 2 or not MIN_ROOM_DEPTH <= depth <= MAX_BEDROOM_DEPTH or deep > LIVING_KITCHEN_DEPTH:
        return
    widths = _bedroom_widths(bedrooms, depth)
    bath = max(MIN_BATHROOM_WIDTH, 5.0 / depth)
    for toilets in (WC_WIDTH, 0.0):
        # The WC on the façade, or at the end of the hall
        yield from _gallery_rooms(kind, length, deep, widths, bath, toilets)


def _gallery_rooms(kind: str, length: float, deep: float, widths: list[float], bath: float, toilets: float):
    """Tilings of a shallow dwelling along a hall, from the least widths of its bedrooms and of its service rooms."""
    depth = deep - GALLERY_WIDTH
    least, usual = LIVING_AREA[kind]
    band_least = sum(widths) + bath + toilets
    living_least = max(LIVING_ROOM_WIDTH, least / deep)
    if band_least + living_least > length + EPSILON:
        return
    for band in {band_least, max(band_least, min(length - usual / deep, length - living_least))}:
        living = length - band
        scale = (band - bath - toilets) / sum(widths)
        beds = [width * scale for width in widths]
        names = ["bedroom", "WC", "bathroom", *["bedroom"] * (len(beds) - 1)]
        row = [room for room in _row(names, [beds[0], toilets, bath, *beds[1:]], living, 0.0, depth) if _area(room[1])]
        end = length - beds[-1] + 1.2
        yield (
            "gallery",
            [
                ("living room", (0.0, 0.0, living, deep)),
                *row,
                ("hall", (living, depth, end, deep)),
                ("storage" if toilets else "WC", (end, depth, length, deep)),
            ],
        )
        # The hall before the service rooms, the bedrooms grouped beyond them on a passage
        services = living + bath + toilets
        if services - living < HALL_WIDTH:
            continue
        names = ["bathroom", "WC", *["bedroom"] * len(beds)]
        row = [room for room in _row(names, [bath, toilets, *beds], living, 0.0, depth) if _area(room[1])]
        yield (
            "gallery, night passage",
            [
                ("living room", (0.0, 0.0, living, deep)),
                *row,
                ("hall", (living, depth, services, deep)),
                ("passage", (services, depth, end, deep)),
                ("storage" if toilets else "WC", (end, depth, length, deep)),
            ],
        )


def _through(kind: str, length: float, deep: float):
    """The living room on the façade, the bedrooms on the opposite one, the service rooms between them."""
    bedrooms = BEDROOMS[kind]
    if not bedrooms:
        return
    for night, service, passage in itertools.product((3.0, 3.5, 4.0, 4.5), (2.2, 2.6, 3.2), (PASSAGE_WIDTH, 0.0)):
        day = deep - night - service - passage
        if not MIN_ROOM_DEPTH <= day <= MAX_ROOM_DEPTH + 0.5:
            continue
        widths = _bedroom_widths(bedrooms, night)
        if sum(widths) > length + EPSILON:
            continue
        scale = length / sum(widths)
        beds = _row(["bedroom"] * bedrooms, [width * scale for width in widths], 0.0, deep - night, deep)
        last_bed = beds[-1][1][0]
        for names, row in _service_rows(kind, length, True):
            rooms = [("living room", (0.0, 0.0, length, day)), *beds, *_row(names, row, 0.0, day, day + service)]
            end = length
            if passage and rooms[-1][1][0] >= last_bed + DOOR_ROOM and rooms[-1][0] != "hall":
                name, (a0, b0, a1, _) = rooms[-1]
                rooms[-1] = (name, (a0, b0, a1, day + service + passage))
                end = a0
            if passage:
                rooms.append(("passage", (0.0, day + service, end, deep - night)))
            yield "through", rooms


# Checks of a tiling


def oversize(kind: str, name: str, area: float, length: float) -> float:
    """
    Area of a room of a dwelling beyond its largest area, or beyond the length that its width allows: what the split
    of the floor gave too much. The kitchen counts with the living room.
    """
    if name == "living room":
        return max(area - LIVING_AREA[kind][1], 0.0)
    if name == "kitchen":
        return 0.0
    largest, ratio = MAX_AREA[name], MAX_RATIO.get(name)
    if ratio is not None and length * length > ratio * area:
        largest = min(largest, ratio * (area / length) ** 2)
    return max(area - largest, 0.0)


def room_oversizes(kind: str, rooms: list[tuple[str, float, float]]) -> list[tuple[str, float]]:
    """Rooms (name, area, length) of a dwelling beyond their largest size: (name, area in excess)."""
    living = sum(area for name, area, _ in rooms if name in ("living room", "kitchen"))
    sizes = [(name, living if name == "living room" else area, length) for name, area, length in rooms]
    excesses = [(name, oversize(kind, name, area, length)) for name, area, length in sizes]
    return [(name, excess) for name, excess in excesses if excess > EPSILON]


def useful_share(kind: str, rooms: list[tuple[str, float, float]]) -> float:
    """
    Share of the area of rooms (name, area, length) that is useful, what is beyond their largest size counted
    against them; 0 if the living room is too small.
    """
    total = useful = living = 0.0
    for name, area, length in rooms:
        total += area
        if name in ("living room", "kitchen"):
            living += area
            if name == "living room" and area < MIN_LIVING_ROOM_AREA - EPSILON:
                return 0.0
            continue
        beyond = oversize(kind, name, area, length)
        area -= beyond
        useful += min(area, USEFUL_AREA[name]) + EXCESS_VALUE[name] * max(area - USEFUL_AREA[name], 0.0)
        useful += OVERSIZE_VALUE * beyond
        if name == "passage":
            useful -= 0.5 * area
    if living < LIVING_AREA[kind][0] - EPSILON:
        return 0.0
    beyond = oversize(kind, "living room", living, 0.0)
    return max((useful + living - beyond + OVERSIZE_VALUE * beyond) / total, 0.05)


def _side_of(box: tuple, side: str, width: float, depth: float) -> tuple[float, float] | None:
    """Interval of a side of the rectangle that a box stands on, None if it does not."""
    touching = {
        "S": box[1] < EPSILON,
        "N": box[3] > depth - EPSILON,
        "W": box[0] < EPSILON,
        "E": box[2] > width - EPSILON,
    }
    if not touching[side]:
        return None
    return (box[0], box[2]) if side in "SN" else (box[1], box[3])


def _on_side(side: str, low: float, high: float, width: float, depth: float) -> tuple[tuple, tuple]:
    """Segment on a side of the rectangle."""
    if side in "SN":
        y = 0.0 if side == "S" else depth
        return (low, y), (high, y)
    x = 0.0 if side == "W" else width
    return (x, low), (x, high)


def _room_windows(rooms, width: float, depth: float, windows: dict, wide: bool) -> list[tuple] | None:
    """Windows of the main rooms, of their usual or widest width; None if a main room has no window."""
    result = []
    for name, box in rooms:
        if name not in WINDOWS:
            continue
        lit = False
        for side, interval in windows.items():
            stands = _side_of(box, side, width, depth)
            if stands is None:
                continue
            low, high = max(stands[0], interval[0]) + WINDOW_MARGIN, min(stands[1], interval[1]) - WINDOW_MARGIN
            size = min((WIDEST_WINDOWS if wide else {n: w for n, (w, _) in WINDOWS.items()})[name], high - low)
            if size < MIN_WINDOW_WIDTH:
                continue
            middle = 0.5 * (low + high)
            start, end = _on_side(side, middle - 0.5 * size, middle + 0.5 * size, width, depth)
            result.append((start, end, WINDOWS[name][1]))
            lit = True
        if not lit:
            return None
    return result


def _door(side: tuple, away: tuple | None = None) -> tuple:
    """Door on a shared side, near its start, or its end away from a point, with a jamb of 0.20 m at most."""
    axis, position, low, high = side
    jamb = max(0.025, min(0.2, 0.5 * (high - low - DOOR_WIDTH)))
    start = low + jamb
    if away is not None and away[1 - axis] < 0.5 * (low + high):
        start = high - jamb - DOOR_WIDTH
    if axis == 0:
        return (position, start), (position, start + DOOR_WIDTH)
    return (start, position), (start + DOOR_WIDTH, position)


def _middle(segment: tuple) -> tuple[float, float]:
    """Middle of a segment."""
    return 0.5 * (segment[0][0] + segment[1][0]), 0.5 * (segment[0][1] + segment[1][1])


def _doors(rooms, width: float, depth: float, entrance: tuple) -> tuple[list[tuple], bool] | None:
    """
    Doors of the rooms: the entrance door of the hall in its interval (side, low, high), the hall, the passage and
    the living room open on each other, then every other room on one of them, the passage first, the hall, the
    living room last; and whether a room opens on the living room only. None if a room cannot be reached.
    """
    side, low, high, stair = entrance
    index = next(i for i, (name, _) in enumerate(rooms) if name == "hall")
    stands = _side_of(rooms[index][1], side, width, depth)
    if stands is None or min(stands[1], high) - max(stands[0], low) < DOOR_ROOM - EPSILON:
        return None
    low, high = max(stands[0], low), min(stands[1], high)
    # In the middle of a short side of the hall, towards the stair on a long one
    jamb = 0.5 * (high - low - DOOR_WIDTH)
    if stair:
        jamb = min(jamb, 0.3)
    start = high - DOOR_WIDTH - jamb if stair > 0 else low + jamb
    doors = [_on_side(side, start, start + DOOR_WIDTH, width, depth)]
    reached = [index]
    through_living = False
    circulations = [i for i, (name, _) in enumerate(rooms) if name in CIRCULATIONS]
    grown = True
    while grown:
        grown = False
        for i in circulations:
            if i in reached:
                continue
            for other in sorted(reached, key=lambda j: CIRCULATIONS.index(rooms[j][0])):
                shared = _shared_side(rooms[i][1], rooms[other][1])
                if shared is not None:
                    through_living |= rooms[i][0] == "passage" and rooms[other][0] == "living room"
                    doors.append(_door(shared))
                    reached.append(i)
                    grown = True
                    break
    if len(reached) < len(circulations):
        return None
    reached.sort(key=lambda j: CIRCULATIONS.index(rooms[j][0]))
    for i, (name, box) in enumerate(rooms):
        if name in CIRCULATIONS:
            continue
        if name == "kitchen":
            # Open on the living room
            if not any(rooms[j][0] == "living room" and _shared_side(box, rooms[j][1], 0.5) for j in reached):
                return None
            continue
        for other in reached:
            shared = _shared_side(box, rooms[other][1])
            if shared is not None:
                if rooms[other][0] == "living room" and name in ("bathroom", "WC"):
                    return None
                through_living |= rooms[other][0] == "living room" and name == "bedroom"
                doors.append(_door(shared, _middle(doors[0]) if name == "bedroom" else None))
                break
        else:
            return None
    return doors, through_living


def _to_rectangle(side: str, mirrored: bool, box: tuple, width: float, depth: float) -> tuple:
    """Box of the rectangle from a box (a_min, b_min, a_max, b_max) of a template seen from a side."""
    length = width if side in "SN" else depth
    a0, b0, a1, b1 = box
    if mirrored:
        a0, a1 = length - a1, length - a0
    if side == "S":
        return a0, b0, a1, b1
    if side == "N":
        return a0, depth - b1, a1, depth - b0
    if side == "W":
        return b0, a0, b1, a1
    return width - b1, a0, width - b0, a1


def _clear(eye: tuple, target: tuple, walls: list[tuple], doors: list[tuple]) -> bool:
    """Whether a point is seen from another one, through the open doors of the partitions (all along an axis)."""
    for start, end in walls:
        axis = 0 if start[0] == end[0] else 1
        reach = target[axis] - eye[axis]
        if abs(reach) < EPSILON:
            continue
        ratio = (start[axis] - eye[axis]) / reach
        if not EPSILON < ratio < 1.0 - 1e-3:
            continue
        at = eye[1 - axis] + ratio * (target[1 - axis] - eye[1 - axis])
        if not start[1 - axis] < at < end[1 - axis]:
            continue
        if not any(
            abs(a[axis] - start[axis]) < EPSILON
            and abs(b[axis] - start[axis]) < EPSILON
            and a[1 - axis] < at < b[1 - axis]
            for a, b in doors
        ):
            return False
    return True


def _privacy(interior: Interior, width: float, depth: float, entrance: tuple) -> tuple[float, int]:
    """
    Privacy of the bedrooms of an interior, from 0 to 1 (1 for a studio), and the number of their doors seen from the
    entrance door, the other doors open. Each bedroom loses it by its door:

    - seen from the entrance door, the more so as it is seen from the front;
    - near the entrance door, or on the hall;

    and by its place:

    - mixed with the day rooms: on the living room, or apart from the other bedrooms;
    - along the noise of the living room, of the kitchen and of the corridor of the building.
    """
    bedrooms = [i for i, (name, _) in enumerate(interior.rooms) if name == "bedroom"]
    if not bedrooms:
        return 1.0, 0
    boxes = [box for _, box in interior.rooms]
    names = [name for name, _ in interior.rooms]
    door = _middle(interior.doors[0])
    inwards = {"S": (0.0, 1.0), "N": (0.0, -1.0), "W": (1.0, 0.0), "E": (-1.0, 0.0)}[entrance[0]]
    eye = (door[0] + VISITOR_STEP * inwards[0], door[1] + VISITOR_STEP * inwards[1])
    walls = interior.partition_segments

    def on_side(segment, box) -> bool:
        """Whether a door is on a side of a box."""
        x, y = _middle(segment)
        inside = box[0] - EPSILON < x < box[2] + EPSILON and box[1] - EPSILON < y < box[3] + EPSILON
        return inside and min(abs(x - box[0]), abs(x - box[2]), abs(y - box[1]), abs(y - box[3])) < EPSILON

    # The bedrooms that the other night rooms link together, the largest group
    groups, left = [], set(bedrooms)
    while left:
        group, border = set(), [left.pop()]
        while border:
            i = border.pop()
            group.add(i)
            border.extend(
                j
                for j, name in enumerate(names)
                if name in NIGHT_ROOMS and j not in group and j not in border and _shared_side(boxes[i], boxes[j], 0.1)
            )
        left -= group
        groups.append(group)
    night = max(groups, key=lambda group: sum(1 for i in group if i in bedrooms))

    lost, exposed = 0.0, 0
    for i in bedrooms:
        own = next(segment for segment in interior.doors[1:] if on_side(segment, boxes[i]))
        host = next(
            names[j] for j in range(len(names)) if j != i and on_side(own, boxes[j]) and names[j] in CIRCULATIONS
        )
        (xa, ya), (xb, yb) = own
        seen = 0.0
        for ratio in (0.1, 0.5, 0.9):
            target = (xa + ratio * (xb - xa), ya + ratio * (yb - ya))
            if _clear(eye, target, walls, interior.doors):
                across = abs(target[0] - eye[0]) if xa == xb else abs(target[1] - eye[1])
                seen += across / max(math.dist(eye, target), EPSILON) / 3.0
        exposed += int(seen > 0.1)
        near = 0.5 * max(1.0 - math.dist(door, _middle(own)) / PRIVATE_DISTANCE, 0.0) + 0.5 * (host == "hall")
        noise = sum(
            side[3] - side[2]
            for j, name in enumerate(names)
            if name in ("living room", "kitchen") and (side := _shared_side(boxes[i], boxes[j], 0.1))
        )
        stands = _side_of(boxes[i], entrance[0], width, depth)
        if stands is not None:
            noise += max(min(stands[1], entrance[2]) - max(stands[0], entrance[1]), 0.0)
        half = boxes[i][2] - boxes[i][0] + boxes[i][3] - boxes[i][1]
        defects = {
            "seen": seen,
            "near": near,
            "mixed": float(host == "living room" or i not in night),
            "noise": min(noise / half, 1.0),
        }
        lost += sum(PRIVACY_DEFECTS[name] * defect for name, defect in defects.items())
    return float(1.0 - lost / len(bedrooms)), exposed


def _gap(box: tuple, other: tuple) -> float:
    """Distance between two boxes."""
    return math.hypot(max(box[0] - other[2], other[0] - box[2], 0.0), max(box[1] - other[3], other[1] - box[3], 0.0))


def _box_of(start: tuple, end: tuple) -> tuple:
    """Box of a segment."""
    return min(start[0], end[0]), min(start[1], end[1]), max(start[0], end[0]), max(start[1], end[1])


def _drainage(interior: Interior, stacks: tuple) -> float:
    """
    Share of the value of an interior that the ducts of its waste water leave: the wet rooms side by side share a duct,
    the others need one each; given the stacks of the floors above and below, the wet rooms are to be near them, and
    the stacks to fall in their corners, not in the middle of a room, in a passage or on a door.
    """
    wet = [(name, box) for name, box in interior.rooms if name in WET_REACH]
    if all(name != "kitchen" for name, _ in wet):
        # The kitchen takes a corner of the living room
        wet.append(("kitchen", next(box for name, box in interior.rooms if name == "living room")))
    groups = []
    for name, box in wet:
        beside = [group for group in groups if any(_shared_side(box, other, DUCT_SIZE) for _, other in group)]
        groups = [group for group in groups if group not in beside]
        groups.append([(name, box), *(room for group in beside for room in group)])
    if not stacks:
        return 1.0 - EXTRA_DUCT * (len(groups) - 1)
    lost, standing = 0.0, []
    half = 0.5 * DUCT_SIZE
    openings = [_box_of(*door) for door in interior.doors] + [_box_of(*window[:2]) for window in interior.windows]
    for x, y in stacks:
        for name, (xa, ya, xb, yb) in interior.rooms:
            if not (xa <= x < xb and ya <= y < yb):
                continue
            if (
                name == "passage"
                or min(x - xa, xb - x, y - ya, yb - y) > half + 0.05
                or any(_gap((x, y, x, y), opening) < half + 0.03 for opening in openings)
            ):
                lost += STACK_IN_ROOM["blocked"]
                continue
            if name != "living room" or any(host == name for host, _ in standing):
                lost += STACK_IN_ROOM.get(name, 0.0)
            standing.append((name, (x, y, x, y)))
    for group in groups:
        # A branch goes through the service rooms only, and the kitchen stands around a stack of the living room
        near = any(
            (host == "living room" and name == "kitchen")
            or (host in (*WET_REACH, "storage") and _gap(stack, box) <= WET_REACH[name])
            for name, box in group
            for host, stack in standing
        )
        lost += 0.0 if near else AWAY_FROM_STACKS
    return 1.0 - lost


def kitchen_corner(interior: Interior, box: tuple, target: float, grown) -> tuple | None:
    """
    Corner of a box of the living room for the kitchen: away from the doors, then from the windows, and near the
    bathroom and the WC, whose ducts it shares. None if no corner of the box holds it.

    :param target: area of the kitchen.
    :param grown: area of a corner once spread to the outline of the dwelling.
    """
    x0, y0, x1, y1 = box
    wet = [other for name, other in interior.rooms if name in ("bathroom", "WC")]
    width, depth = x1 - x0, y1 - y0
    least, largest = KITCHEN_SIDES

    # The ducts: the stacks of the other floors, or the walls of the bathroom and of the WC
    wet = [(x, y, x, y) for x, y in interior.stacks] or wet
    doors = [_box_of(*door) for door in interior.doors]
    windows = [_box_of(*window[:2]) for window in interior.windows]
    sides = [least + 0.2 * i for i in range(round((largest - least) / 0.2) + 1)]
    best = None
    for w, d in itertools.product([*sides, width], [*sides, depth]):
        # On the whole of a side, which the outline of the dwelling may lengthen, or leaving a way beside it
        if max(w, d) > largest + EPSILON or any(
            side > size + EPSILON or EPSILON < size - side < KITCHEN_PASSAGE - EPSILON
            for side, size in ((w, width), (d, depth))
        ):
            continue
        for x, y in itertools.product((x0, x1 - w), (y0, y1 - d)):
            corner = (x, y, x + w, y + d)
            lit = sum(
                max(min(other[2], corner[2]) - max(other[0], corner[0]), 0.0)
                + max(min(other[3], corner[3]) - max(other[1], corner[1]), 0.0)
                for other in windows
                if _gap(corner, other) < EPSILON
            )
            key = (
                round(max(KITCHEN_DOOR_DISTANCE - min(_gap(corner, door) for door in doors), 0.0), 2),
                max(abs(grown(corner) - target) - 0.25 * target, 0.0)
                + lit
                + min(AWAY_KITCHEN * (_gap(corner, other) > DUCT_SIZE) + 0.5 * _gap(corner, other) for other in wet),
                abs(w - d),
            )
            if best is None or key < best[0]:
                best = (key, corner)
    return best[1] if best is not None else None


@cache
def _plans(kind: str, width: float, depth: float, windows: tuple, entrance: tuple, margin: float) -> list[Interior]:
    """Best interiors of a dwelling shape, down to a share of the score of the best one."""
    allowed = {side: interval for side, interval in zip(SIDES, windows) if interval is not None}
    candidates = []
    for side in allowed:
        length, deep = (width, depth) if side in "SN" else (depth, width)
        for template in (_studio, _shallow_studio, _behind, _night_lobby, _beside, _gallery, _through):
            for name, tiling in template(kind, length, deep):
                useful = useful_share(kind, [(room, _area(box), _length(box)) for room, box in tiling])
                if useful > 0.0:
                    candidates.append((useful, name, side, tiling))
    candidates.sort(key=lambda candidate: -candidate[0])
    found_plans, best = [], 0.0
    for useful, name, side, tiling in candidates:
        if useful <= margin * best:
            break
        for mirrored in (False, True):
            rooms = [(room, _to_rectangle(side, mirrored, box, width, depth)) for room, box in tiling]
            found = _doors(rooms, width, depth, entrance)
            if found is None:
                continue
            room_windows = _room_windows(rooms, width, depth, allowed, False)
            if room_windows is None:
                continue
            doors, through_living = found
            interior = Interior(kind, f"{name} ({side})", rooms, room_windows, doors, useful, name == "through")
            if interior.glazing < GLAZING_RATIO * width * depth:
                interior.windows = _room_windows(rooms, width, depth, allowed, True)
            if interior.glazing < 0.9 * GLAZING_RATIO * width * depth:
                interior.issues.append(f"windows of {interior.glazing:.1f} m2 for {width * depth:.0f} m2, under 1/6")
                interior.quality *= 0.95
            if through_living:
                interior.quality *= 0.97
            if entrance[3]:
                # The nearer the stair the door is, the shorter the corridor
                along = 0 if entrance[0] in "SN" else 1
                position = 0.5 * (doors[0][0][along] + doors[0][1][along])
                away = position - entrance[1] if entrance[3] < 0 else entrance[2] - position
                interior.quality -= DOOR_AWAY * away
            interior.drainage = _drainage(interior, ())
            if interior.quality * interior.drainage > margin * best:
                interior.privacy, interior.exposed = _privacy(interior, width, depth, entrance)
                score = interior.quality * interior.comfort
                if score > margin * best:
                    found_plans.append((score, interior))
                    best = max(best, score)
    found_plans.sort(key=lambda found: -found[0])
    return [interior for score, interior in found_plans if score >= margin * best]


@cache
def _plan(kind: str, width: float, depth: float, windows: tuple, entrance: tuple, stacks: tuple) -> Interior | None:
    """Best interior of a dwelling shape, over and under the stacks of the other floors if any."""
    plans = _plans(kind, width, depth, windows, entrance, SCORE_MARGIN if stacks else 1.0)
    if not plans or not stacks:
        return plans[0] if plans else None
    placed = [replace(interior, stacks=stacks, drainage=_drainage(interior, stacks)) for interior in plans]
    return max(placed, key=lambda interior: interior.quality * interior.comfort)


def plan(kind: str, width: float, depth: float, windows: dict, entrance: tuple, stacks: list = ()) -> Interior | None:
    """
    Interior of a dwelling of a type in a rectangle (width along x, depth along y); None if no template holds the
    rooms of its type.

    :param windows: intervals (low, high) of the sides S (y = 0), N (y = depth), W (x = 0) and E (x = width) where
        windows are allowed.
    :param entrance: where the entrance door may open, (side, low, high, stair), the stair towards the low end (-1),
        the high end (1) or neither (0).
    :param stacks: waste water stacks (x, y) of the other floors, to stand the wet rooms around them.
    """

    def rounded(interval) -> tuple | None:
        if interval is None or interval[1] - interval[0] < MIN_WINDOW_WIDTH + 2.0 * WINDOW_MARGIN:
            return None
        return round(interval[0], 1), round(interval[1], 1)

    side, low, high, stair = entrance
    # Rounded down: the rooms along the sides take what is left (see DwellingDesigner)
    width, depth = (math.floor(20.0 * size + 1e-3) / 20.0 for size in (width, depth))
    reach = max(WET_REACH.values())
    around = {
        (round(x, 1), round(y, 1)) for x, y in stacks if -reach < x < width + reach and -reach < y < depth + reach
    }
    return _plan(
        kind,
        width,
        depth,
        tuple(rounded(windows.get(s)) for s in SIDES),
        (side, round(low, 1), round(high, 1), stair),
        tuple(sorted(around)),
    )
