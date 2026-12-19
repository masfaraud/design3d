"""
Façades of the building: where the PLU and the civil code allow windows.

A window gives a view on the neighbour plot, which the rules of the separative limits bound (see
housing_components/zoning.py): a façade may stand on a lateral or rear limit only without windows, a façade with
windows stands at the setback of the zone from the limit it faces (the setback of the habitable façades); the civil
code (article 678) keeps a straight view at 1.90 m at least from the limit. A façade on a street looks over the
public way, and always has windows.

Each edge of the outline of a floor looks outwards, at the plot side it faces: its windows are allowed when the
distance to that side holds the setback with windows of its rule, for the façade height of its part of the building.
"""

import math
from dataclasses import dataclass

import numpy as np

import design3d
from housing_components.building import Building
from housing_components.shapes import StreetFrame

# Straight view at 1.90 m at least from the limit (Code civil, article 678)
CIVIL_CODE_VIEW = 1.9
TOLERANCE = 0.1


@dataclass
class FacadeEdge:
    """
    Edge of the outline of a floor, in the street frame (u, v).

    :param start: start of the edge, the outline counterclockwise.
    :param end: end of the edge.
    :param kind: kind of the plot side it faces (street, lateral or rear), or "plot" if it faces none.
    :param distance: distance to the plot side it faces.
    :param windows: whether windows are allowed on the edge.
    """

    start: tuple[float, float]
    end: tuple[float, float]
    kind: str
    distance: float
    windows: bool

    @property
    def length(self) -> float:
        """Length of the edge."""
        return math.dist(self.start, self.end)

    @property
    def normal(self) -> np.ndarray:
        """Outward unit normal of the edge, the outline counterclockwise."""
        direction = np.subtract(self.end, self.start) / max(self.length, 1e-9)
        return np.array([direction[1], -direction[0]])


def _ray_hit(origin: np.ndarray, direction: np.ndarray, start: np.ndarray, end: np.ndarray) -> float:
    """Distance along a ray to a segment, infinite if it misses it."""
    edge = end - start
    denominator = direction[0] * edge[1] - direction[1] * edge[0]
    if abs(denominator) < 1e-12:
        return math.inf
    offset = start - origin
    distance = (offset[0] * edge[1] - offset[1] * edge[0]) / denominator
    ratio = (offset[0] * direction[1] - offset[1] * direction[0]) / denominator
    return max(distance, 0.0) if distance > -0.05 and -1e-6 <= ratio <= 1.0 + 1e-6 else math.inf


class FacadeRules:
    """
    Rights of windows of the façades of a building.

    :param building: mass of the building in its envelope.
    :param frame: street frame of the outlines.
    """

    def __init__(self, building: Building, frame: StreetFrame):
        self.building = building
        self.frame = frame
        self.zone = building.zone
        self.sides = [
            (
                side,
                [(np.array([edge.start.x, edge.start.y]), np.array([edge.end.x, edge.end.y])) for edge in side.edges],
            )
            for side in building.envelope.sides
        ]

    def _part(self, point: design3d.Point2D):
        """Part of the building whose footprint holds a point, else the nearest."""
        for part in self.building.parts:
            if any(polygon.point_inside(point) for polygon in part.polygons + part.top_polygons):
                return part
        return min(
            self.building.parts,
            key=lambda part: min(polygon.center_of_mass().point_distance(point) for polygon in part.polygons),
        )

    def edges(self, outline: np.ndarray) -> list[FacadeEdge]:
        """Edges of an outline (u, v) of a floor, counterclockwise, with their rights of windows."""
        edges = []
        for start, end in zip(outline, np.roll(outline, -1, axis=0)):
            if math.dist(start, end) < 1e-3:
                continue
            edge = FacadeEdge(tuple(start), tuple(end), "plot", math.inf, True)
            middle = self.frame.to_site(design3d.Point2D(*(0.5 * (start + end))))
            normal = self.frame.vector3d(*edge.normal)
            origin = np.array([middle.x, middle.y])
            direction = np.array([normal.x, normal.y])
            best = (math.inf, None)
            for side, segments in self.sides:
                for a, b in segments:
                    distance = _ray_hit(origin, direction, a, b)
                    if distance < best[0]:
                        best = (distance, side)
            distance, side = best
            if side is not None:
                edge.kind, edge.distance = side.kind, distance
                if side.kind != "street":
                    inside = design3d.Point2D(middle.x - 0.2 * direction[0], middle.y - 0.2 * direction[1])
                    part = self._part(inside).envelope_part
                    if side.kind == "lateral":
                        rule = self.zone.lateral_in_band if part.in_band else self.zone.lateral_beyond_band
                    else:
                        rule = self.zone.rear
                    required = max(rule.setback.distance(part.facade_height), CIVIL_CODE_VIEW)
                    edge.windows = distance >= required - TOLERANCE
            edges.append(edge)
        return edges


def windowed_length(edges: list[FacadeEdge], normal: tuple, line: float, low: float, high: float, axis: int) -> float:
    """
    Length with windows allowed of the edges along a side of a box, in the frame (x, y) of the edges: the side at
    the coordinate line across the axis of the side, from low to high along it, its outward normal given.
    """
    across = 1 - axis
    total = 0.0
    for edge in edges:
        if not edge.windows or float(np.dot(edge.normal, normal)) < 0.9:
            continue
        middle = 0.5 * (edge.start[across] + edge.end[across])
        if abs(middle - line) > 1.0:
            continue
        a, b = sorted((edge.start[axis], edge.end[axis]))
        total += max(min(b, high) - max(a, low), 0.0)
    return total
