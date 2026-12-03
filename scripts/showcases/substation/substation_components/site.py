"""
Site of the substation: the plot on which the layout is designed.

The plot is an input of the design, read from a GeoJSON file (WGS84 longitudes and latitudes, as exported from
OpenStreetMap), and projected in a local metric frame: x towards the east, y towards the north, in meters, with its
origin at the barycenter of the vertices. Over a plot of a few hundred meters, the local tangent plane of a sphere is
accurate to the millimeter, which is enough for a layout and avoids depending on a projection library.

The file may also hold the overhead lines arriving at the substation, as LineString features (tagged power=line in
OpenStreetMap): their first point is where the line enters the plot, their second point the last tower of the line
before the substation, the terminal tower, and the next points go on along the line. The terminal towers of the
substation are designed at these real places.
"""

import json
import math
from dataclasses import dataclass, field

import design3d
import design3d.edges as d3de
import design3d.wires as d3dw

EARTH_RADIUS = 6371008.8  # mean radius of the Earth, in meters


@dataclass
class IncomingLine:
    """
    Overhead line arriving at the substation, in the local metric frame of the site.

    :param name: name of the line.
    :param points: entry of the line into the plot, its terminal tower, then the next points along the line.
    :param properties: properties of the GeoJSON feature.
    """

    name: str
    points: list[design3d.Point2D]
    properties: dict = field(default_factory=dict)

    @property
    def tower(self) -> design3d.Point2D:
        """Terminal tower of the line, its last tower before the substation."""
        return self.points[1]

    @property
    def direction(self) -> design3d.Vector2D:
        """Direction in which the line goes away from its terminal tower."""
        if len(self.points) > 2:
            return (self.points[2] - self.points[1]).unit_vector()
        return (self.points[1] - self.points[0]).unit_vector()


@dataclass
class Site:
    """
    Plot of the substation, in a local metric frame.

    :param polygon: boundary of the plot, counterclockwise, in meters (x towards the east, y towards the north).
    :param origin_longitude: longitude of the origin of the local frame, in degrees.
    :param origin_latitude: latitude of the origin of the local frame, in degrees.
    :param properties: properties of the GeoJSON feature (name, voltages, source and license of the data...).
    """

    polygon: d3dw.ClosedPolygon2D
    origin_longitude: float
    origin_latitude: float
    properties: dict = field(default_factory=dict)
    lines: list[IncomingLine] = field(default_factory=list)

    @classmethod
    def from_geojson(cls, path: str, feature_index: int = 0) -> "Site":
        """
        Reads the plot from a GeoJSON file holding a Polygon feature (or a FeatureCollection of them), and the
        overhead lines arriving at the substation, its LineString features.

        Only the exterior ring of the polygon is used: a plot has no holes.
        """
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
        features = data["features"] if data["type"] == "FeatureCollection" else [data]
        polygons = [feature for feature in features if feature["geometry"]["type"] == "Polygon"]
        feature = polygons[feature_index] if polygons else features[feature_index]
        if feature["geometry"]["type"] != "Polygon":
            raise ValueError(f"The plot must be a Polygon, not a {feature['geometry']['type']}")
        ring = feature["geometry"]["coordinates"][0]
        if ring[0] == ring[-1]:
            ring = ring[:-1]
        origin_longitude = sum(longitude for longitude, _ in ring) / len(ring)
        origin_latitude = sum(latitude for _, latitude in ring) / len(ring)
        points = [
            design3d.Point2D(*cls._project(longitude, latitude, origin_longitude, origin_latitude))
            for longitude, latitude in ring
        ]
        polygon = d3dw.ClosedPolygon2D(points, name=feature["properties"].get("name", ""))
        if not polygon.is_trigo:
            polygon = d3dw.ClosedPolygon2D(points[::-1], name=polygon.name)
        lines = [
            IncomingLine(
                line["properties"].get("name", f"Line {index + 1}"),
                [
                    design3d.Point2D(*cls._project(longitude, latitude, origin_longitude, origin_latitude))
                    for longitude, latitude in line["geometry"]["coordinates"]
                ],
                dict(line["properties"]),
            )
            for index, line in enumerate(feature for feature in features if feature["geometry"]["type"] == "LineString")
        ]
        return cls(polygon, origin_longitude, origin_latitude, dict(feature.get("properties", {})), lines)

    @staticmethod
    def _project(longitude: float, latitude: float, origin_longitude: float, origin_latitude: float):
        """Local tangent plane (equirectangular) projection around the origin, in meters."""
        x = math.radians(longitude - origin_longitude) * EARTH_RADIUS * math.cos(math.radians(origin_latitude))
        y = math.radians(latitude - origin_latitude) * EARTH_RADIUS
        return x, y

    def to_geographic(self, point: design3d.Point2D) -> tuple[float, float]:
        """Inverse projection: (longitude, latitude) in degrees of a point of the local frame."""
        longitude = self.origin_longitude + math.degrees(
            point.x / (EARTH_RADIUS * math.cos(math.radians(self.origin_latitude)))
        )
        latitude = self.origin_latitude + math.degrees(point.y / EARTH_RADIUS)
        return longitude, latitude

    @property
    def name(self) -> str:
        """Name of the plot."""
        return self.polygon.name

    @property
    def area(self) -> float:
        """Area of the plot, in square meters."""
        return self.polygon.area()

    @property
    def longest_edge(self) -> d3de.LineSegment2D:
        """Longest edge of the boundary, a natural reference for the alignment of the bays."""
        return max(self.polygon.line_segments, key=lambda segment: segment.length())

    @property
    def layout_angle(self) -> float:
        """Angle from the x axis (east) of the longest edge, in radians, in [-pi/2, pi/2[."""
        direction = self.longest_edge.direction_vector()
        angle = math.atan2(direction.y, direction.x)
        if angle >= 0.5 * math.pi:
            angle -= math.pi
        elif angle < -0.5 * math.pi:
            angle += math.pi
        return angle
