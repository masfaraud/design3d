"""
Access of the cars to the levels of a car park: ramps (straight, with half-level landings, curved) and car lifts, and
the forward routes of the vehicle between them.

A ramp is a chain of flights. A flight follows an axis of straight segments and arcs, along which its profile goes
down from an altitude to another: a full level (3 m), or a half level to a landing where the cars turn around. The
flights of a level, the landings and the ground block the floors whose clearance they cut: a floor is blocked where a
slab is less than the clearance of the cars above it, or less than the clearance below it (a hole in the floor). Ramps
stacked 3 m apart do not block each other.

The routes are the shortest forward paths of the vehicle (Dubins paths, see housing_components/vehicle.py) between
poses: the end of a flight, the cabin of a lift, the aisle of a level, the street. The body swept along a path must
stay in the allowed shapes, at the clearance from their walls, and out of the forbidden ones.
"""

import math
from dataclasses import dataclass, field

import numpy as np

import design3d
import design3d.primitives3d as p3d
import design3d.wires as d3dw
from housing_components.shapes import Rectangle, Sector, StreetFrame, bounding, contains_any
from housing_components.vehicle import Vehicle, dubins_candidates, path_poses

# Floor to floor height of a basement level: 2.20 m of clearance, the slab, the beams and the networks
LEVEL_HEIGHT = 3.0
# Clearance of the cars, and thickness of the slabs, which set the parts of the floors blocked by a slab
HEADROOM = 2.2
SLAB_THICKNESS = 0.3
ONE_WAY_RAMP_WIDTH = 3.0
TWO_WAY_RAMP_WIDTH = 5.0
# Largest car park served by a one way ramp with traffic lights
ONE_WAY_MAX_SPACES = 30
# Slope of the flat landing at the top of the ramp, and transitions of half the slope over this length
FLAT_SLOPE = 0.05
TRANSITION_LENGTH = 3.0
# Largest slope of a curved ramp, on its axis (a straight ramp goes up to the slope of the PLU, 18 % at most)
CURVED_MAX_SLOPE = 0.15
# Clearance of the body of the vehicle to the walls, the columns and the parked cars, and step of its paths
CLEARANCE = 0.3
ROUTE_STEP = 0.25
# Shortest paths tried for a route: the longer ones loop around the whole level
MAX_ROUTE_CANDIDATES = 40
# Axes of the lanes of a two way ramp, from its axis: a car of 2 m wide at the clearance to the walls
TWO_WAY_LANE_OFFSET = 0.5 * TWO_WAY_RAMP_WIDTH - CLEARANCE - 1.0
# Car lift, through type (the cars drive in at one end and out at the other): its shaft, with its walls
LIFT_SHAFT_WIDTH = 3.2
LIFT_SHAFT_LENGTH = 6.6
LIFT_WALL_THICKNESS = 0.3
# Largest car park served by one car lift, its mean waiting time at peak and its speed
LIFT_MAX_SPACES = 30
LIFT_MEAN_WAIT = 75.0
LIFT_SPEED = 0.3
# Speed of the cars in the car park, for the access times
DRIVING_SPEED = 2.5


def ramp_profile(depth: float, flat_length: float, max_slope: float, top: float = 0.0) -> list[tuple[float, float]]:
    """
    Profile of a ramp, as (abscissa along the ramp, altitude) points down to a depth from an altitude: the flat
    landing, a transition of half the slope, the run at the slope and a transition of half the slope.
    """
    points = [(0.0, top)]
    if flat_length > 0.0:
        points.append((flat_length, top - FLAT_SLOPE * flat_length))
    transition_drop = 0.5 * max_slope * TRANSITION_LENGTH
    run = (depth - (top - points[-1][1]) - 2.0 * transition_drop) / max_slope
    for length, drop in (
        (TRANSITION_LENGTH, transition_drop),
        (run, max_slope * run),
        (TRANSITION_LENGTH, transition_drop),
    ):
        points.append((points[-1][0] + length, points[-1][1] - drop))
    return points


def is_level(altitude: float) -> bool:
    """Whether an altitude is the floor of a level (the ground or a basement level), not a half level."""
    return abs(altitude / LEVEL_HEIGHT - round(altitude / LEVEL_HEIGHT)) < 1e-6


def level_altitude(level: int) -> float:
    """Altitude of the floor of a basement level (1 for the level -1)."""
    return -level * LEVEL_HEIGHT


@dataclass(frozen=True)
class Segment:
    """
    Segment of the axis of a flight: straight (S) or an arc turning left (L) or right (R).

    :param start: pose (u, v, heading) of the axis at the start of the segment; the straight segments go along u or v.
    :param kind: S, L or R.
    :param length: length along the axis.
    :param radius: radius of the axis of an arc.
    :param inner: width of the flight from its axis, on the inner side of an arc (on the right of a straight segment).
    :param outer: width of the flight from its axis, on the outer side of an arc (on the left of a straight segment).
    """

    start: tuple[float, float, float]
    kind: str
    length: float
    radius: float = 0.0
    inner: float = 0.5 * ONE_WAY_RAMP_WIDTH
    outer: float = 0.5 * ONE_WAY_RAMP_WIDTH

    def pose(self, s: float) -> tuple[float, float, float]:
        """Pose of the axis at a length from the start of the segment."""
        u, v, heading = self.start
        if self.kind == "S":
            return u + s * math.cos(heading), v + s * math.sin(heading), heading
        sign = 1.0 if self.kind == "L" else -1.0
        center_u, center_v = u - sign * self.radius * math.sin(heading), v + sign * self.radius * math.cos(heading)
        angle = heading - sign * 0.5 * math.pi + sign * s / self.radius
        return (
            center_u + self.radius * math.cos(angle),
            center_v + self.radius * math.sin(angle),
            heading + sign * s / self.radius,
        )

    @property
    def center(self) -> tuple[float, float]:
        """Center of an arc."""
        u, v, heading = self.start
        sign = 1.0 if self.kind == "L" else -1.0
        return u - sign * self.radius * math.sin(heading), v + sign * self.radius * math.cos(heading)

    def shape(self, s0: float, s1: float, inset: float = 0.0) -> Rectangle | Sector:
        """Part of the footprint of the segment between two lengths, narrowed by an inset on its sides."""
        if self.kind == "S":
            points = []
            for s in (s0, s1):
                u, v, heading = self.pose(s)
                normal = (-math.sin(heading), math.cos(heading))
                for side in (self.outer - inset, -(self.inner - inset)):
                    points.append((u + side * normal[0], v + side * normal[1]))
            points = np.array(points)
            return Rectangle(points[:, 0].min(), points[:, 0].max(), points[:, 1].min(), points[:, 1].max())
        angles = [self.pose(s)[2] - (0.5 * math.pi if self.kind == "L" else -0.5 * math.pi) for s in (s0, s1)]
        if self.kind == "R":
            angles.reverse()
        start = angles[0] % (2.0 * math.pi)
        return Sector(
            self.center,
            self.radius - self.inner + inset,
            self.radius + self.outer - inset,
            start,
            start + abs(s1 - s0) / self.radius,
        )


def arc_extents(vehicle: Vehicle, radius: float) -> tuple[float, float]:
    """Widths of a curved flight from its axis, on its inner and outer sides, for the vehicle following its axis."""
    half = 0.5 * vehicle.width
    outer = math.hypot(radius + half, vehicle.wheelbase + vehicle.front_overhang) - radius
    margin = CLEARANCE + 0.1
    return half + margin, outer + margin


@dataclass
class Flight:
    """
    Flight of a ramp: an axis of segments, along which a profile goes down.

    :param segments: segments of the axis, from the top.
    :param profile: (length along the axis, altitude) points, from 0 at the top to the length of the axis.
    :param two_way: whether the flight has a lane each way (else it is one way, with traffic lights).
    """

    segments: list[Segment]
    profile: list[tuple[float, float]]
    two_way: bool = False

    @property
    def length(self) -> float:
        """Length of the axis."""
        return sum(segment.length for segment in self.segments)

    @property
    def top(self) -> float:
        """Altitude of the top."""
        return self.profile[0][1]

    @property
    def bottom(self) -> float:
        """Altitude of the bottom."""
        return self.profile[-1][1]

    @property
    def curved(self) -> bool:
        """Whether the axis has arcs."""
        return any(segment.kind != "S" for segment in self.segments)

    @property
    def max_slope(self) -> float:
        """Largest slope of the profile."""
        return max((z0 - z1) / (s1 - s0) for (s0, z0), (s1, z1) in zip(self.profile, self.profile[1:]) if s1 > s0)

    def altitude(self, s: float) -> float:
        """Altitude at a length along the axis."""
        return float(np.interp(s, [p[0] for p in self.profile], [p[1] for p in self.profile]))

    def abscissa(self, altitude: float) -> float:
        """Length along the axis where the profile is at an altitude (the profile going down)."""
        return float(
            np.interp(altitude, [p[1] for p in reversed(self.profile)], [p[0] for p in reversed(self.profile)])
        )

    def axis_pose(self, s: float) -> tuple[float, float, float]:
        """Pose of the axis at a length from the top."""
        for segment in self.segments:
            if s <= segment.length + 1e-9 or segment is self.segments[-1]:
                return segment.pose(min(s, segment.length))
            s -= segment.length
        raise ValueError("empty flight")

    def pose(self, top: bool, up: bool = False) -> tuple[float, float, float]:
        """
        Pose (u, v, heading) of the middle of the rear axle of a car going down the flight, or up, at its top or its
        bottom: on the axis of a one way flight, on the right lane of a two way flight.
        """
        u, v, heading = self.axis_pose(0.0 if top else self.length)
        if up:
            heading += math.pi
        if self.two_way:
            u, v = u + TWO_WAY_LANE_OFFSET * math.sin(heading), v - TWO_WAY_LANE_OFFSET * math.cos(heading)
        return u, v, heading % (2.0 * math.pi)

    def footprint(self, s0: float = 0.0, s1: float | None = None, inset: float = 0.0) -> list:
        """Shapes of the flight between two lengths along its axis, narrowed by an inset on its sides."""
        s1 = self.length if s1 is None else s1
        shapes = []
        start = 0.0
        for segment in self.segments:
            low, high = max(s0, start) - start, min(s1, start + segment.length) - start
            if high > low + 1e-6:
                shapes.append(segment.shape(low, high, inset))
            start += segment.length
        return shapes

    @property
    def bounds(self) -> Rectangle:
        """Smallest rectangle around the flight."""
        return bounding([shape.bounds for shape in self.footprint()])

    def lanes(self) -> list:
        """Footprint of the flight less the clearance of the cars to its side walls."""
        return self.footprint(inset=CLEARANCE)

    def blocked_interval(self, altitude: float, keep: float = 0.0) -> tuple[float, float] | None:
        """
        Lengths along the axis where the flight blocks the floor at an altitude, its slab less than the clearance
        above or below the floor; without the parts within a length of its ends at that altitude, where the cars
        drive on it.
        """
        band = HEADROOM + SLAB_THICKNESS
        if self.top <= altitude - band or self.bottom >= altitude + band:
            return None
        s0 = 0.0 if self.top < altitude + band else self.abscissa(altitude + band)
        s1 = self.length if self.bottom > altitude - band else self.abscissa(altitude - band)
        if abs(self.top - altitude) < 1e-6:
            s0 = max(s0, keep)
        if abs(self.bottom - altitude) < 1e-6:
            s1 = min(s1, self.length - keep)
        return (s0, s1) if s1 > s0 + 1e-6 else None

    def blocked(self, altitude: float, keep: float = 0.0) -> list:
        """Footprint of the flight where it blocks the floor at an altitude (see blocked_interval)."""
        interval = self.blocked_interval(altitude, keep)
        return self.footprint(*interval) if interval else []

    def axis_poses(self, step: float = ROUTE_STEP, up: bool = False) -> np.ndarray:
        """Poses of a car following the axis (or the right lane of a two way flight) down, or up."""
        count = max(2, math.ceil(self.length / step) + 1)
        poses = []
        for s in np.linspace(0.0, self.length, count):
            u, v, heading = self.axis_pose(s)
            if up:
                heading += math.pi
            if self.two_way:
                u, v = u + TWO_WAY_LANE_OFFSET * math.sin(heading), v - TWO_WAY_LANE_OFFSET * math.cos(heading)
            poses.append((u, v, heading))
        poses = np.array(poses)
        return poses[::-1] if up else poses

    def solids(self, frame: StreetFrame, name: str, thickness: float = 0.25) -> list:
        """
        Slabs of the flight: each straight segment drawn along its profile, each arc as pieces of 5 degrees at their
        mean altitudes.
        """
        solids = []
        start = 0.0
        for segment in self.segments:
            if segment.kind == "S":
                solids.append(self._slab(frame, segment, start, start + segment.length, start, thickness, name))
            else:
                pieces = max(1, math.ceil(segment.length / segment.radius / math.radians(5)))
                for index in range(pieces):
                    s0 = segment.length * index / pieces
                    s1 = segment.length * (index + 1) / pieces
                    sector = segment.shape(s0, s1)
                    altitude = self.altitude(start + 0.5 * (s0 + s1))
                    polygon = d3dw.ClosedPolygon2D([frame.to_site(point) for point in sector.outline(4)])
                    solids.append(
                        p3d.ExtrudedProfile(
                            design3d.Frame3D(
                                design3d.Point3D(0.0, 0.0, altitude - thickness),
                                design3d.X3D,
                                design3d.Y3D,
                                design3d.Z3D,
                            ),
                            polygon,
                            [],
                            thickness,
                            color=(0.45, 0.45, 0.45),
                            name=f"{name}.{len(solids) + 1}",
                        )
                    )
            start += segment.length
        return solids

    def _slab(self, frame: StreetFrame, segment: Segment, s0: float, s1: float, start: float, thickness: float, name):
        """Slab of a straight segment, its profile drawn in its vertical plane and extruded across."""
        u0, v0, _ = segment.pose(s0 - start)
        u1, v1, _ = segment.pose(s1 - start)
        chord = math.hypot(u1 - u0, v1 - v0)
        heading = math.atan2(v1 - v0, u1 - u0)
        normal = (-math.sin(heading), math.cos(heading))
        # The inner side of an arc is on the side of its center, the left of a straight segment is its outer side
        if segment.kind == "L":
            left, right = segment.inner, segment.outer
        else:
            left, right = segment.outer, segment.inner
        axis = frame.vector3d(math.cos(heading), math.sin(heading))
        across = axis.cross(design3d.Z3D)
        edges = [(u0 + left * normal[0], v0 + left * normal[1]), (u0 - right * normal[0], v0 - right * normal[1])]
        sites = [frame.to_site(design3d.Point2D(*edge)) for edge in edges]
        origin, other = sites if (sites[1] - sites[0]).dot(design3d.Vector2D(across.x, across.y)) > 0.0 else sites[::-1]
        points = [(s0, self.altitude(s0))] + [p for p in self.profile if s0 < p[0] < s1] + [(s1, self.altitude(s1))]
        scale = chord / (s1 - s0)
        outline = [design3d.Point2D((s - s0) * scale, z) for s, z in points] + [
            design3d.Point2D((s - s0) * scale, z - thickness) for s, z in reversed(points)
        ]
        frame3d = design3d.Frame3D(design3d.Point3D(origin.x, origin.y, 0.0), axis, design3d.Z3D, across)
        return p3d.ExtrudedProfile(
            frame3d, d3dw.ClosedPolygon2D(outline), [], left + right, color=(0.45, 0.45, 0.45), name=name
        )


@dataclass
class Platform:
    """
    Flat slab between the levels: the landing of a ramp with half-level flights, where the cars turn around.

    :param rectangle: footprint.
    :param altitude: altitude of its floor.
    :param floor: where the cars drive on it, at the clearance from its walls (but open towards the flights).
    """

    rectangle: Rectangle
    altitude: float
    floor: Rectangle | None = None

    def blocked(self, altitude: float) -> list:
        """Footprint of the platform if it blocks the floor at an altitude (and is not that floor)."""
        if abs(self.altitude - altitude) < 1e-6 or abs(self.altitude - altitude) >= HEADROOM + SLAB_THICKNESS:
            return []
        return [self.rectangle]


@dataclass
class CarLift:
    """
    Car lift of the through type: the cars drive in at one end of its cabin and out at the other, going into the plot
    (+v) down, towards the street (-v) up.

    :param shaft: footprint of the shaft, with its walls.
    :param stops: number of stops, the ground and the levels.
    """

    shaft: Rectangle
    stops: int

    @property
    def cabin(self) -> Rectangle:
        """Inside of the cabin, open at both ends."""
        wall = LIFT_WALL_THICKNESS
        return Rectangle(self.shaft.u_min + wall, self.shaft.u_max - wall, self.shaft.v_min, self.shaft.v_max)

    @property
    def walls(self) -> list[Rectangle]:
        """Side walls of the shaft."""
        cabin = self.cabin
        return [
            Rectangle(self.shaft.u_min, cabin.u_min, self.shaft.v_min, self.shaft.v_max),
            Rectangle(cabin.u_max, self.shaft.u_max, self.shaft.v_min, self.shaft.v_max),
        ]

    def pose(self, vehicle: Vehicle, down: bool) -> tuple[float, float, float]:
        """Pose of the middle of the rear axle of a car in the cabin, its body centered, going down or up."""
        center = self.shaft.center
        offset = 0.5 * vehicle.length - vehicle.rear_overhang
        if down:
            return center.x, center.y - offset, 0.5 * math.pi
        return center.x, center.y + offset, 1.5 * math.pi

    def travel_time(self, level: int) -> float:
        """Mean time to reach a level from the street: the wait at peak and the travel."""
        return LIFT_MEAN_WAIT + level * LEVEL_HEIGHT / LIFT_SPEED

    def solids(self, frame: StreetFrame, levels: int) -> list:
        """Shaft of the lift, from the lowest level to the ground."""
        depth = levels * LEVEL_HEIGHT
        return [
            p3d.ExtrudedProfile(
                frame.frame3d(-depth - 1.0),
                self.shaft.polygon(),
                [],
                depth + 1.0,
                color=(0.85, 0.65, 0.15),
                alpha=0.6,
                name="Car lift",
            )
        ]


@dataclass
class Route:
    """
    Path of the vehicle driving forward between two places of the car park.

    :param name: what the route links.
    :param altitude: altitude of the floor of the route (0 at the ground, -3 at the level -1...).
    :param poses: poses (u, v, heading) of the middle of the rear axle, empty if no path fits.
    :param word: Dubins word of the path (L, S, R for left, straight, right), or what the path follows.
    :param blocked_by: what blocks the shortest path, when no path fits.
    """

    name: str
    altitude: float
    poses: np.ndarray
    word: str = ""
    blocked_by: str = ""

    @property
    def feasible(self) -> bool:
        """Whether a path fits."""
        return len(self.poses) > 0

    @property
    def length(self) -> float:
        """Length of the path."""
        return float(np.hypot(*np.diff(self.poses[:, :2], axis=0).T).sum()) if self.feasible else 0.0


_ROUTES = {}


def find_route(name: str, altitude: float, starts, goals, allowed, forbidden: dict, vehicle: Vehicle) -> Route:
    """
    Shortest forward path of the vehicle from one of the start poses to one of the goal poses, whose swept body stays
    in the allowed shapes (already narrowed by the clearance to the walls) and out of the forbidden ones (by kind,
    grown by the clearance). The paths found are kept for the same places, the designs of the successive programs
    trying the same layouts.
    """

    def rounded(values) -> tuple:
        return tuple(round(float(value), 3) for value in values)

    key = (
        vehicle,
        tuple(rounded(start) for start in starts),
        tuple(rounded(goal) for goal in goals),
        tuple(shape.key() for shape in allowed),
        tuple((kind, tuple(shape.key() for shape in shapes)) for kind, shapes in forbidden.items()),
    )
    if key not in _ROUTES:
        _ROUTES[key] = _find_route(starts, goals, allowed, forbidden, vehicle)
    poses, word, blocked_by = _ROUTES[key]
    return Route(name, altitude, poses, word, blocked_by)


def _find_route(starts, goals, allowed, forbidden: dict, vehicle: Vehicle) -> tuple[np.ndarray, str, str]:
    """Shortest passing path of find_route: its poses and its word, or what blocks the shortest path."""
    forbidden = {kind: [shape.grown(CLEARANCE) for shape in shapes] for kind, shapes in forbidden.items() if shapes}

    def blocked(poses: np.ndarray) -> str:
        points = vehicle.outline(poses)
        out = ~contains_any(allowed, points)
        hits = [kind for kind, shapes in forbidden.items() if contains_any(shapes, points).any()]
        return ", ".join((["walls"] if out.any() else []) + hits)

    def fits(poses) -> np.ndarray:
        points = vehicle.outline(np.array(poses))
        fit = contains_any(allowed, points).all(axis=1)
        for shapes in forbidden.values():
            fit &= ~contains_any(shapes, points).any(axis=1)
        return fit

    if not starts or not goals:
        return np.zeros((0, 3)), "", "no place"
    # The start and goal poses where the body does not fit rule out all their paths
    free_starts = [start for start, fit in zip(starts, fits(starts)) if fit]
    free_goals = [goal for goal, fit in zip(goals, fits(goals)) if fit]
    if not free_starts or not free_goals:
        return np.zeros((0, 3)), "", blocked(np.array([starts[0] if not free_starts else goals[0]]))
    candidates = sorted(
        (length, start, goal, word, lengths)
        for start in free_starts
        for goal in free_goals
        for length, word, lengths in dubins_candidates(start, goal, vehicle.radius)
    )[:MAX_ROUTE_CANDIDATES]
    blocked_by = "no path"
    for index, (_, start, goal, word, lengths) in enumerate(candidates):
        poses = path_poses(start, goal, word, lengths, vehicle.radius, ROUTE_STEP)
        if poses is None:
            continue
        # A coarse check first, most paths failing early
        reason = blocked(poses[::8]) or blocked(poses)
        if not reason:
            return poses, word, ""
        if index == 0:
            blocked_by = reason
    return np.zeros((0, 3)), "", blocked_by


def follow_flight(name: str, flight: Flight, vehicle: Vehicle, up: bool = False) -> Route:
    """
    Route of the vehicle following the axis of a curved flight: its body, while it is on the flight, must stay in it,
    at the clearance from its walls.
    """
    poses = flight.axis_poses(up=up)
    distance = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(poses[:, :2], axis=0).T))])
    front = vehicle.wheelbase + vehicle.front_overhang
    inside_flight = (distance >= vehicle.rear_overhang) & (distance <= distance[-1] - front)
    points = vehicle.outline(poses[inside_flight])
    altitude = flight.bottom if not up else flight.top
    # Beyond the ends of the flight (along u or v), the body is over the floors it joins
    caps = []
    for (u, v, heading), ahead in ((flight.axis_pose(flight.length), 1.0), (flight.axis_pose(0.0), -1.0)):
        du, dv = ahead * round(math.cos(heading)), ahead * round(math.sin(heading))
        caps.append(
            Rectangle(
                u if du > 0 else -math.inf,
                u if du < 0 else math.inf,
                v if dv > 0 else -math.inf,
                v if dv < 0 else math.inf,
            )
            if du or dv
            else None
        )
    caps = [cap for cap in caps if cap is not None]
    if contains_any(flight.lanes() + caps, points).all():
        return Route(name, altitude, poses, "axis")
    return Route(name, altitude, np.zeros((0, 3)), blocked_by="walls of the curved ramp")


@dataclass
class Access:
    """
    Access of the cars to the levels: the flights of a ramp from the street down, with their landings, or a car
    lift; and the entrance at the ground floor.

    :param kind: straight ramp, half-level ramp, curved ramp or car lift.
    :param flights: flights of the ramp, from the street down.
    :param platforms: landings of the ramp.
    :param lift: car lift.
    :param entrance: area of the ground floor where the cars turn from the street to the ramp, or wait for the lift.
    """

    kind: str
    flights: list[Flight] = field(default_factory=list)
    platforms: list[Platform] = field(default_factory=list)
    lift: CarLift | None = None
    entrance: Rectangle | None = None

    @property
    def two_way(self) -> bool:
        """Whether the ramp has a lane each way."""
        return bool(self.flights) and self.flights[0].two_way

    def blocked(self, altitude: float, keep: float = 0.0) -> list:
        """
        Shapes blocking a floor: the flights and landings out of their ends at that floor, and the lift shaft. The
        ends of the flights at the floor are kept free of the flights stacked 3 m above or below them, which do not
        block the cars driving on these ends.
        """
        ends = []
        for flight in self.flights:
            if abs(flight.bottom - altitude) < 1e-6:
                ends.append((flight.segments, flight.length - keep, flight.length))
            if abs(flight.top - altitude) < 1e-6:
                ends.append((flight.segments, 0.0, keep))
        shapes = []
        for flight in self.flights:
            interval = flight.blocked_interval(altitude, keep)
            if interval is None:
                continue
            parts = [interval]
            for segments, start, end in ends:
                if segments == flight.segments:
                    parts = [
                        piece
                        for low, high in parts
                        for piece in ((low, min(high, start)), (max(low, end), high))
                        if piece[1] > piece[0] + 1e-6
                    ]
            shapes.extend(shape for low, high in parts for shape in flight.footprint(low, high))
        shapes += [shape for platform in self.platforms for shape in platform.blocked(altitude)]
        if self.lift is not None and altitude < -1e-6:
            shapes.append(self.lift.shaft)
        return shapes

    def ground_area(self) -> float:
        """Area of the ground floor taken by the access: the entrance, and the ramps under the ground floor slab."""
        area = self.entrance.area if self.entrance is not None else 0.0
        area += sum(shape.area for shape in self.blocked(0.0))
        if self.lift is not None:
            area += self.lift.shaft.area
        return area

    def solids(self, frame: StreetFrame, levels: int) -> list:
        """Solids of the access: the slabs of the flights and of the landings, the lift shaft (the entrance is a plan)."""
        solids = []
        for index, flight in enumerate(self.flights):
            solids.extend(flight.solids(frame, f"Ramp {index + 1}"))
        for index, platform in enumerate(self.platforms):
            solids.append(
                p3d.ExtrudedProfile(
                    frame.frame3d(platform.altitude - 0.25),
                    platform.rectangle.polygon(),
                    [],
                    0.25,
                    color=(0.45, 0.45, 0.45),
                    name=f"Landing {index + 1}",
                )
            )
        if self.lift is not None:
            solids.extend(self.lift.solids(frame, levels))
        return solids
