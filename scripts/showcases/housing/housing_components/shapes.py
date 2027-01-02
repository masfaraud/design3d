"""
Plane shapes of the car park, in the frame of the street it comes from: rectangles along the axes of the frame, and
annular sectors of the curved ramps. The shapes test arrays of points at once, to check the bodies swept by the
vehicles.
"""

import math
from dataclasses import dataclass

import numpy as np

import design3d
import design3d.wires as d3dw
from housing_components.site import PlotSide

TWO_PI = 2.0 * math.pi


@dataclass(frozen=True)
class Rectangle:
    """Rectangle in the frame of the street of the car park: u along the street, v into the plot."""

    u_min: float
    u_max: float
    v_min: float
    v_max: float

    @property
    def area(self) -> float:
        """Area of the rectangle."""
        return max(self.u_max - self.u_min, 0.0) * max(self.v_max - self.v_min, 0.0)

    @property
    def center(self) -> design3d.Point2D:
        """Center of the rectangle."""
        return design3d.Point2D(0.5 * (self.u_min + self.u_max), 0.5 * (self.v_min + self.v_max))

    @property
    def bounds(self) -> "Rectangle":
        """Smallest rectangle around the shape: itself."""
        return self

    def key(self) -> tuple:
        """Values of the shape, rounded, to cache what depends on it."""
        return ("rectangle", *(round(value, 3) for value in (self.u_min, self.u_max, self.v_min, self.v_max)))

    def overlaps(self, other: "Rectangle", tolerance: float = 1e-6) -> bool:
        """Whether two rectangles overlap over a non-null area."""
        return (
            self.u_min < other.u_max - tolerance
            and other.u_min < self.u_max - tolerance
            and self.v_min < other.v_max - tolerance
            and other.v_min < self.v_max - tolerance
        )

    def contains(self, other: "Rectangle", tolerance: float = 1e-6) -> bool:
        """Whether a rectangle is inside this one."""
        return (
            self.u_min - tolerance <= other.u_min
            and other.u_max <= self.u_max + tolerance
            and self.v_min - tolerance <= other.v_min
            and other.v_max <= self.v_max + tolerance
        )

    def contains_points(self, points: np.ndarray) -> np.ndarray:
        """Whether points (array of shape (..., 2)) are inside the rectangle."""
        u, v = points[..., 0], points[..., 1]
        return (u >= self.u_min) & (u <= self.u_max) & (v >= self.v_min) & (v <= self.v_max)

    def union(self, other: "Rectangle") -> "Rectangle":
        """Smallest rectangle around two rectangles."""
        return Rectangle(
            min(self.u_min, other.u_min),
            max(self.u_max, other.u_max),
            min(self.v_min, other.v_min),
            max(self.v_max, other.v_max),
        )

    def shrunk(self, margin: float) -> "Rectangle":
        """Rectangle shrunk by a margin on each side."""
        return Rectangle(self.u_min + margin, self.u_max - margin, self.v_min + margin, self.v_max - margin)

    def grown(self, margin: float) -> "Rectangle":
        """Rectangle grown by a margin on each side."""
        return self.shrunk(-margin)

    def corners(self) -> list[design3d.Point2D]:
        """Corners of the rectangle, counterclockwise in the frame (u, v)."""
        return [
            design3d.Point2D(self.u_min, self.v_min),
            design3d.Point2D(self.u_max, self.v_min),
            design3d.Point2D(self.u_max, self.v_max),
            design3d.Point2D(self.u_min, self.v_max),
        ]

    def outline(self) -> list[design3d.Point2D]:
        """Points of the outline of the shape, to draw it."""
        return self.corners()

    def convex_parts(self) -> list[np.ndarray]:
        """The rectangle as convex polygons (arrays of points (u, v), counterclockwise): itself."""
        return [
            np.array(
                [(self.u_min, self.v_min), (self.u_max, self.v_min), (self.u_max, self.v_max), (self.u_min, self.v_max)]
            )
        ]

    def polygon(self) -> d3dw.ClosedPolygon2D:
        """Rectangle as a polygon."""
        return d3dw.ClosedPolygon2D(self.corners())


@dataclass(frozen=True)
class Sector:
    """
    Annular sector: the points between two radii around a center, between two angles counterclockwise.

    :param center: center (u, v).
    :param r_min: inner radius.
    :param r_max: outer radius.
    :param angle_min: start angle.
    :param angle_max: end angle, counterclockwise from the start angle (larger than it).
    """

    center: tuple[float, float]
    r_min: float
    r_max: float
    angle_min: float
    angle_max: float

    @property
    def area(self) -> float:
        """Area of the sector."""
        return 0.5 * (self.r_max**2 - self.r_min**2) * (self.angle_max - self.angle_min)

    @property
    def bounds(self) -> Rectangle:
        """Smallest rectangle around the sector."""
        points = np.array([(point.x, point.y) for point in self.outline(24)])
        return Rectangle(points[:, 0].min(), points[:, 0].max(), points[:, 1].min(), points[:, 1].max())

    def key(self) -> tuple:
        """Values of the shape, rounded, to cache what depends on it."""
        values = (*self.center, self.r_min, self.r_max, self.angle_min, self.angle_max)
        return ("sector", *(round(value, 3) for value in values))

    def contains_points(self, points: np.ndarray) -> np.ndarray:
        """Whether points (array of shape (..., 2)) are inside the sector."""
        du, dv = points[..., 0] - self.center[0], points[..., 1] - self.center[1]
        radius = np.hypot(du, dv)
        angle = np.mod(np.arctan2(dv, du) - self.angle_min, TWO_PI)
        return (radius >= self.r_min) & (radius <= self.r_max) & (angle <= self.angle_max - self.angle_min + 1e-9)

    def overlaps(self, rectangle: Rectangle, tolerance: float = 1e-6) -> bool:
        """Whether the sector overlaps a rectangle, from points sampled every 0.25 m in both."""
        if not self.bounds.overlaps(rectangle, tolerance):
            return False
        inner = rectangle.shrunk(tolerance)
        u = np.linspace(inner.u_min, inner.u_max, max(2, math.ceil((inner.u_max - inner.u_min) / 0.25) + 1))
        v = np.linspace(inner.v_min, inner.v_max, max(2, math.ceil((inner.v_max - inner.v_min) / 0.25) + 1))
        grid = np.stack(np.meshgrid(u, v), axis=-1)
        if self.shrunk(tolerance).contains_points(grid).any():
            return True
        outline = np.array([(point.x, point.y) for point in self.shrunk(tolerance).outline(48)])
        return bool(inner.contains_points(outline).any())

    def shrunk(self, margin: float) -> "Sector":
        """Sector shrunk by a margin on its radii and on its ends (measured on its middle radius)."""
        angle = margin / (0.5 * (self.r_min + self.r_max))
        return Sector(
            self.center, self.r_min + margin, self.r_max - margin, self.angle_min + angle, self.angle_max - angle
        )

    def grown(self, margin: float) -> "Sector":
        """Sector grown by a margin on its radii and on its ends."""
        return self.shrunk(-margin)

    def narrowed(self, margin: float) -> "Sector":
        """Sector shrunk by a margin on its radii only, its ends kept."""
        return Sector(self.center, self.r_min + margin, self.r_max - margin, self.angle_min, self.angle_max)

    def outline(self, count: int = 16) -> list[design3d.Point2D]:
        """Points of the outline of the sector, its outer arc then its inner arc."""
        angles = np.linspace(self.angle_min, self.angle_max, count)
        u, v = self.center
        outer = [design3d.Point2D(u + self.r_max * math.cos(a), v + self.r_max * math.sin(a)) for a in angles]
        inner = [design3d.Point2D(u + self.r_min * math.cos(a), v + self.r_min * math.sin(a)) for a in angles[::-1]]
        return outer + inner

    def polygon(self) -> d3dw.ClosedPolygon2D:
        """Sector as a polygon, its arcs made of segments."""
        return d3dw.ClosedPolygon2D(self.outline())

    def convex_parts(self, step: float = math.radians(5)) -> list[np.ndarray]:
        """The sector as convex quadrilaterals (arrays of points (u, v), counterclockwise), its arcs made of chords."""
        count = max(1, math.ceil((self.angle_max - self.angle_min) / step))
        angles = np.linspace(self.angle_min, self.angle_max, count + 1)
        directions = np.stack([np.cos(angles), np.sin(angles)], axis=-1)
        outer = np.asarray(self.center) + self.r_max * directions
        inner = np.asarray(self.center) + self.r_min * directions
        return [np.array([inner[i], outer[i], outer[i + 1], inner[i + 1]]) for i in range(count)]


def signed_area(polygon: np.ndarray) -> float:
    """Signed area of a polygon, positive when counterclockwise."""
    x, y = polygon[:, 0], polygon[:, 1]
    return 0.5 * float(x[:-1] @ y[1:] - x[1:] @ y[:-1] + x[-1] * y[0] - x[0] * y[-1])


def _clip(polygon: np.ndarray, start: np.ndarray, end: np.ndarray, left: bool) -> np.ndarray:
    """Part of a convex polygon on the left (or on the right) of the line from a start to an end point."""
    if len(polygon) == 0:
        return polygon
    direction = end - start
    side = direction[0] * (polygon[:, 1] - start[1]) - direction[1] * (polygon[:, 0] - start[0])
    if not left:
        side = -side
    points = []
    for index, point in enumerate(polygon):
        following = (index + 1) % len(polygon)
        if side[index] >= 0.0:
            points.append(point)
        if (side[index] >= 0.0) != (side[following] >= 0.0):
            ratio = side[index] / (side[index] - side[following])
            points.append(point + ratio * (polygon[following] - point))
    return np.array(points) if len(points) >= 3 else np.zeros((0, 2))


def _subtract_convex(piece: np.ndarray, convex: np.ndarray, tolerance: float) -> list[np.ndarray]:
    """A convex polygon less a convex polygon (counterclockwise), as convex polygons."""
    if (
        piece[:, 0].max() <= convex[:, 0].min() + tolerance
        or convex[:, 0].max() <= piece[:, 0].min() + tolerance
        or piece[:, 1].max() <= convex[:, 1].min() + tolerance
        or convex[:, 1].max() <= piece[:, 1].min() + tolerance
    ):
        return [piece]
    pieces = []
    rest = piece
    for index, start in enumerate(convex):
        end = convex[(index + 1) % len(convex)]
        outside = _clip(rest, start, end, left=False)
        if len(outside) and signed_area(outside) > tolerance:
            pieces.append(outside)
        rest = _clip(rest, start, end, left=True)
        if len(rest) == 0 or signed_area(rest) <= tolerance:
            return pieces
    return pieces


def difference(shape, obstacles: list, tolerance: float = 1e-4) -> list[np.ndarray]:
    """
    A rectangle or a sector less rectangles and sectors, as convex polygons (arrays of points (u, v),
    counterclockwise), the arcs made of chords.
    """
    pieces = shape.convex_parts()
    for obstacle in obstacles:
        for part in obstacle.convex_parts():
            pieces = [rest for piece in pieces for rest in _subtract_convex(piece, part, tolerance)]
    return pieces


def _point_in_polygon(point: tuple, polygon: list) -> bool:
    """Whether a point is inside a polygon (even-odd rule)."""
    u, v = point
    inside = False
    for (u0, v0), (u1, v1) in zip(polygon, polygon[1:] + polygon[:1]):
        if (v0 > v) != (v1 > v) and u < u0 + (v - v0) * (u1 - u0) / (v1 - v0):
            inside = not inside
    return inside


def merged(polygons: list[np.ndarray], digits: int = 6) -> list[tuple[list, list[list]]]:
    """
    Union of polygons that touch along their sides without overlapping (such as the pieces of a difference), as
    outlines (lists of points (u, v)): the outer outline counterclockwise and the outlines of its holes clockwise.
    """
    loops = [[(round(u, digits), round(v, digits)) for u, v in polygon] for polygon in polygons]
    vertices = np.array(sorted({point for loop in loops for point in loop}))
    tolerance = 10.0**-digits
    edges = {}
    for loop in loops:
        for start, end in zip(loop, loop[1:] + loop[:1]):
            if start == end:
                continue
            # Split the side at the vertices of the other polygons on it
            direction = np.subtract(end, start)
            length2 = float(direction @ direction)
            ratios = ((vertices - start) @ direction) / length2
            relative = vertices - start
            offsets = np.abs(direction[0] * relative[:, 1] - direction[1] * relative[:, 0]) / math.sqrt(length2)
            on_side = (ratios > tolerance) & (ratios < 1.0 - tolerance) & (offsets < tolerance)
            points = [start] + [tuple(vertices[i]) for i in np.flatnonzero(on_side)[np.argsort(ratios[on_side])]]
            for edge in zip(points, points[1:] + [end]):
                reverse = (edge[1], edge[0])
                if edges.get(reverse, 0) > 0:
                    edges[reverse] -= 1  # a side shared by two polygons is inside the union
                else:
                    edges[edge] = edges.get(edge, 0) + 1
    outgoing = {}
    for (start, end), count in edges.items():
        for _ in range(count):
            outgoing.setdefault(start, []).append(end)

    def turn(previous, point, following) -> float:
        """Angle turned at a point, from -pi (sharp right) to pi (sharp left)."""
        heading = math.atan2(point[1] - previous[1], point[0] - previous[0])
        return (math.atan2(following[1] - point[1], following[0] - point[0]) - heading + math.pi) % TWO_PI - math.pi

    outlines = []
    while outgoing:
        start = next(iter(outgoing))
        loop = [start]
        point = outgoing[start].pop()
        while point != start:
            # Where outlines touch at a vertex, take the sharpest right turn to keep them apart
            candidates = outgoing[point]
            following = min(candidates, key=lambda candidate: turn(loop[-1], point, candidate))
            candidates.remove(following)
            if not candidates:
                del outgoing[point]
            loop.append(point)
            point = following
        if not outgoing[start]:
            del outgoing[start]
        # Remove the vertices where the outline goes straight on
        loop = [
            point
            for index, point in enumerate(loop)
            if abs(turn(loop[index - 1], point, loop[(index + 1) % len(loop)])) > 1e-9
        ]
        if len(loop) >= 3:
            outlines.append(loop)
    outers = [loop for loop in outlines if signed_area(np.array(loop)) > 0.0]
    holes = [loop for loop in outlines if signed_area(np.array(loop)) < 0.0]
    result = [(outer, []) for outer in sorted(outers, key=lambda loop: signed_area(np.array(loop)))]
    for hole in holes:
        for outer, outer_holes in result:
            if _point_in_polygon(hole[0], outer) or any(_point_in_polygon(point, outer) for point in hole):
                outer_holes.append(hole)
                break
    return result


def bounding(rectangles: list[Rectangle]) -> Rectangle:
    """Smallest rectangle around rectangles."""
    result = rectangles[0]
    for rectangle in rectangles[1:]:
        result = result.union(rectangle)
    return result


def contains_any(shapes, points: np.ndarray) -> np.ndarray:
    """Whether points (array of shape (..., 2)) are inside at least one of shapes."""
    result = np.zeros(points.shape[:-1], dtype=bool)
    for shape in shapes:
        result |= shape.contains_points(points)
    return result


@dataclass
class StreetFrame:
    """Frame of a street side of the plot: origin at the start of its reference edge, u along it, v into the plot."""

    side: PlotSide

    @property
    def origin(self) -> design3d.Point2D:
        """Origin of the frame."""
        return self.side.reference_edge.start

    @property
    def u(self) -> design3d.Vector2D:
        """Direction along the street."""
        direction = self.side.reference_edge.unit_direction_vector()
        return design3d.Vector2D(direction.x, direction.y)

    @property
    def v(self) -> design3d.Vector2D:
        """Direction into the plot."""
        return self.side.inward_normal

    def local(self, point: design3d.Point2D) -> design3d.Point2D:
        """Coordinates (u, v) of a point of the site."""
        return design3d.Point2D((point - self.origin).dot(self.u), (point - self.origin).dot(self.v))

    def to_site(self, point: design3d.Point2D) -> design3d.Point2D:
        """Point of the site of coordinates (u, v)."""
        return self.origin + point.x * self.u + point.y * self.v

    def vector3d(self, u: float, v: float) -> design3d.Vector3D:
        """Horizontal vector of the site of components (u, v)."""
        vector = u * self.u + v * self.v
        return design3d.Vector3D(vector.x, vector.y, 0.0)

    def frame3d(self, altitude: float = 0.0) -> design3d.Frame3D:
        """3D frame of the street frame at an altitude, its third axis upward."""
        u, v = self.vector3d(1.0, 0.0), self.vector3d(0.0, 1.0)
        return design3d.Frame3D(design3d.Point3D(self.origin.x, self.origin.y, altitude), u, v, u.cross(v))
