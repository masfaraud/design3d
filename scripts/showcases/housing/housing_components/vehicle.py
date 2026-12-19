"""
Vehicle of the design of the car park, and its paths driving forward.

The car park must serve a large sedan that turns badly: its turning circle, measured between kerbs at the outer front
wheel, is 12.8 m (a long sedan of the top segment is about 12.3 m). Its body swept along a path must stay in the free
space, with a clearance to the walls, the columns and the parked cars.

The paths are Dubins paths: the shortest paths of a car driving forward only, made of arcs of the smallest radius and
of straight lines (words LSL, RSR, LSR, RSL, RLR, LRL, for left, straight and right). The radius is the one of the
middle of the rear axle, which follows the path; the body around it sweeps between the inner radius (inner rear corner)
and the outer radius (outer front corner).
"""

import functools
import math
from dataclasses import dataclass

import numpy as np

TWO_PI = 2.0 * math.pi


@dataclass(frozen=True)
class Vehicle:
    """
    Car, of a rectangular body.

    :param name: name of the vehicle.
    :param length: length of the body.
    :param width: width of the body, mirrors folded.
    :param wheelbase: distance between the axles.
    :param front_overhang: length of the body ahead of the front axle.
    :param track: distance between the wheels of an axle.
    :param turning_circle: diameter of the circle of the outer front wheel at full lock (between kerbs).
    """

    name: str
    length: float
    width: float
    wheelbase: float
    front_overhang: float
    track: float
    turning_circle: float

    @property
    def rear_overhang(self) -> float:
        """Length of the body behind the rear axle."""
        return self.length - self.wheelbase - self.front_overhang

    @property
    def radius(self) -> float:
        """Smallest radius of the path of the middle of the rear axle."""
        return math.sqrt((0.5 * self.turning_circle) ** 2 - self.wheelbase**2) - 0.5 * self.track

    @property
    def outer_radius(self) -> float:
        """Radius swept by the outer front corner of the body at full lock."""
        return math.hypot(self.radius + 0.5 * self.width, self.wheelbase + self.front_overhang)

    @property
    def inner_radius(self) -> float:
        """Radius swept by the inner side of the body at full lock."""
        return self.radius - 0.5 * self.width

    def outline(self, poses: np.ndarray, spacing: float = 0.5) -> np.ndarray:
        """
        Points of the outline of the body at poses (x, y, heading of the middle of the rear axle), an array of shape
        (number of poses, number of points, 2).
        """
        local = _local_outline(self, spacing)
        cos, sin = np.cos(poses[:, 2])[:, None], np.sin(poses[:, 2])[:, None]
        x = poses[:, 0][:, None] + local[:, 0] * cos - local[:, 1] * sin
        y = poses[:, 1][:, None] + local[:, 0] * sin + local[:, 1] * cos
        return np.stack([x, y], axis=2)


@functools.cache
def _local_outline(vehicle: Vehicle, spacing: float) -> np.ndarray:
    """Points of the outline of the body of a vehicle, in the frame of the middle of its rear axle."""
    back, front = -vehicle.rear_overhang, vehicle.wheelbase + vehicle.front_overhang
    half = 0.5 * vehicle.width
    lengthwise = np.linspace(back, front, max(2, math.ceil((front - back) / spacing) + 1))
    crosswise = np.linspace(-half, half, max(2, math.ceil(vehicle.width / spacing) + 1))
    return np.concatenate(
        [
            np.stack([lengthwise, np.full_like(lengthwise, -half)], axis=1),
            np.stack([lengthwise, np.full_like(lengthwise, half)], axis=1),
            np.stack([np.full_like(crosswise, back), crosswise], axis=1),
            np.stack([np.full_like(crosswise, front), crosswise], axis=1),
        ]
    )


LARGE_SEDAN = Vehicle(
    "large sedan", length=5.25, width=1.95, wheelbase=3.17, front_overhang=1.05, track=1.65, turning_circle=12.8
)


def mod2pi(angle: float) -> float:
    """Angle in [0, 2 pi[."""
    return angle % TWO_PI


def dubins_words(alpha: float, beta: float, d: float) -> dict[str, tuple[float, float, float]]:
    """
    Lengths of the three segments of the Dubins paths of each word, in radii (angles for the arcs), between a start
    and a goal in the normalized frame: the goal at a distance d on the x axis, alpha and beta the headings of the
    start and of the goal from this axis.
    """
    sa, sb, ca, cb = math.sin(alpha), math.sin(beta), math.cos(alpha), math.cos(beta)
    cab = math.cos(alpha - beta)
    words = {}
    p2 = 2 + d * d - 2 * cab + 2 * d * (sa - sb)
    if p2 >= 0:
        angle = math.atan2(cb - ca, d + sa - sb)
        words["LSL"] = (mod2pi(-alpha + angle), math.sqrt(p2), mod2pi(beta - angle))
    p2 = 2 + d * d - 2 * cab + 2 * d * (sb - sa)
    if p2 >= 0:
        angle = math.atan2(ca - cb, d - sa + sb)
        words["RSR"] = (mod2pi(alpha - angle), math.sqrt(p2), mod2pi(-beta + angle))
    p2 = -2 + d * d + 2 * cab + 2 * d * (sa + sb)
    if p2 >= 0:
        p = math.sqrt(p2)
        angle = math.atan2(-ca - cb, d + sa + sb) - math.atan2(-2.0, p)
        words["LSR"] = (mod2pi(-alpha + angle), p, mod2pi(-mod2pi(beta) + angle))
    p2 = d * d - 2 + 2 * cab - 2 * d * (sa + sb)
    if p2 >= 0:
        p = math.sqrt(p2)
        angle = math.atan2(ca + cb, d - sa - sb) - math.atan2(2.0, p)
        words["RSL"] = (mod2pi(alpha - angle), p, mod2pi(beta - angle))
    value = (6.0 - d * d + 2 * cab + 2 * d * (sa - sb)) / 8.0
    if abs(value) <= 1.0:
        p = mod2pi(TWO_PI - math.acos(value))
        t = mod2pi(alpha - math.atan2(ca - cb, d - sa + sb) + p / 2.0)
        words["RLR"] = (t, p, mod2pi(alpha - beta - t + p))
    value = (6.0 - d * d + 2 * cab + 2 * d * (sb - sa)) / 8.0
    if abs(value) <= 1.0:
        p = mod2pi(TWO_PI - math.acos(value))
        t = mod2pi(-alpha - math.atan2(ca - cb, d + sa - sb) + p / 2.0)
        words["LRL"] = (t, p, mod2pi(mod2pi(beta) - alpha - t + p))
    return words


def sample(start: tuple[float, float, float], word: str, lengths, radius: float, step: float) -> np.ndarray:
    """Poses along a path of segments (word, lengths in radii) from a start pose, about every step."""
    x, y, heading = start
    parts = [np.array([[x, y, heading]])]
    for kind, length in zip(word, lengths):
        distance = length * radius
        s = distance * np.arange(1, max(1, math.ceil(distance / step)) + 1) / max(1, math.ceil(distance / step))
        if kind == "S":
            poses = np.stack([x + s * math.cos(heading), y + s * math.sin(heading), np.full_like(s, heading)], axis=1)
        elif kind == "L":
            angles = heading + s / radius
            poses = np.stack(
                [
                    x + radius * (np.sin(angles) - math.sin(heading)),
                    y + radius * (math.cos(heading) - np.cos(angles)),
                    angles,
                ],
                axis=1,
            )
        else:
            angles = heading - s / radius
            poses = np.stack(
                [
                    x + radius * (math.sin(heading) - np.sin(angles)),
                    y + radius * (np.cos(angles) - math.cos(heading)),
                    angles,
                ],
                axis=1,
            )
        parts.append(poses)
        x, y, heading = poses[-1]
    return np.concatenate(parts)


def dubins_candidates(start, goal, radius: float) -> list[tuple[float, str, tuple[float, float, float]]]:
    """Dubins paths from a start pose to a goal pose (x, y, heading), as (length, word, segments), shortest first."""
    dx, dy = goal[0] - start[0], goal[1] - start[1]
    d = math.hypot(dx, dy) / radius
    angle = math.atan2(dy, dx) if d > 1e-9 else 0.0
    alpha, beta = mod2pi(start[2] - angle), mod2pi(goal[2] - angle)
    return sorted((sum(lengths) * radius, word, lengths) for word, lengths in dubins_words(alpha, beta, d).items())


def path_poses(start, goal, word: str, lengths, radius: float, step: float) -> np.ndarray | None:
    """Poses along a Dubins path, or None when the segments of its word do not end on the goal."""
    poses = sample(start, word, lengths, radius, step)
    if math.hypot(poses[-1, 0] - goal[0], poses[-1, 1] - goal[1]) > 1e-3:
        return None
    return poses
