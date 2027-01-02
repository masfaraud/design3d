"""
Site of the building: the plot, the streets along it, the neighbour buildings and the graphic rules of the PLU.

The plot is an input of the design, read from a GeoJSON file built from open data (see data/fetch_site_data.py):
the union of OpenStreetMap ways, projected in a local metric frame (x towards the east, y towards the north, in
meters, origin at the barycenter of the vertices of the plot), as for the substation showcase.

The PLU rules are written for the sides of the plot, which are not given by the data: the sides along a street are
the street frontages ("limites de référence", "alignement"), the sides that reach a street are the lateral limits
("limites séparatives latérales") and the others are the rear limit ("fond de terrain"). The sides are found from
the geometry: an edge along a street, near it and parallel to it, is a frontage; from each end of a frontage, the
edges going on in about the same direction, the short jogs of the boundary excepted, are a lateral limit, and the
edges left between two lateral limits are the rear limit. A corner plot has no rear limit.
"""

import json
import math
from dataclasses import dataclass, field

import design3d
import design3d.curves as d3dc
import design3d.edges as d3de
import design3d.wires as d3dw

EARTH_RADIUS = 6371008.8  # mean radius of the Earth, in meters
# An edge of the plot is along a street when the axis of the street is nearer than this and nearly parallel to it
STREET_DISTANCE = 15.0
STREET_ANGLE = math.radians(30.0)
# Edges shorter than this are jogs of the boundary, which do not end a lateral limit
SHORT_EDGE = 3.0
# A lateral limit ends where the boundary turns by more than this
LIMIT_TURN = math.radians(45.0)


def project(longitude: float, latitude: float, origin_longitude: float, origin_latitude: float) -> design3d.Point2D:
    """Local tangent plane (equirectangular) projection around the origin, in meters."""
    x = math.radians(longitude - origin_longitude) * EARTH_RADIUS * math.cos(math.radians(origin_latitude))
    y = math.radians(latitude - origin_latitude) * EARTH_RADIUS
    return design3d.Point2D(x, y)


def counterclockwise_polygon(points: list[design3d.Point2D], name: str = "") -> d3dw.ClosedPolygon2D:
    """Closed polygon through points, turned counterclockwise, its interior on the left of its edges."""
    polygon = d3dw.ClosedPolygon2D(points, name=name)
    if not polygon.is_trigo:
        polygon = d3dw.ClosedPolygon2D(points[::-1], name=name)
    return polygon


@dataclass
class Street:
    """
    Street along the plot, by the axis of its carriageway.

    :param name: name of the street.
    :param points: points of the axis.
    :param highway: OpenStreetMap class of the street (residential, tertiary...).
    :param width: width of the carriageway when it is known.
    """

    name: str
    points: list[design3d.Point2D]
    highway: str = ""
    width: float = None

    @property
    def segments(self) -> list[d3de.LineSegment2D]:
        """Segments of the axis."""
        return [d3de.LineSegment2D(start, end) for start, end in zip(self.points, self.points[1:]) if start != end]


@dataclass
class NeighbourBuilding:
    """
    Building around the plot, which masks the sun and faces the façades of the building.

    :param polygon: footprint, counterclockwise.
    :param height: height of the building over its ground.
    :param ground_altitude: altitude of its ground.
    :param use: main use of the building.
    """

    polygon: d3dw.ClosedPolygon2D
    height: float
    ground_altitude: float
    use: str = ""


@dataclass
class PluArea:
    """
    Area of a graphic rule of the PLU: graphic height, reserved location for a road...

    :param polygon: area of the rule, counterclockwise.
    :param kind: kind of rule (plu_height, plu_reserve).
    :param properties: values of the rule.
    """

    polygon: d3dw.ClosedPolygon2D
    kind: str
    properties: dict = field(default_factory=dict)


@dataclass
class PlotSide:
    """
    Side of the plot, a chain of consecutive edges of its boundary, to which the rules of the PLU apply.

    :param kind: street, lateral or rear.
    :param edges: edges of the side, in the order of the boundary.
    :param street: street along the side, for a street frontage.
    """

    kind: str
    edges: list[d3de.LineSegment2D]
    street: Street = None

    @property
    def length(self) -> float:
        """Length of the side along the boundary."""
        return sum(edge.length() for edge in self.edges)

    @property
    def reference_edge(self) -> d3de.LineSegment2D:
        """Longest edge of the side: the distances to the side are measured from its line."""
        return max(self.edges, key=lambda edge: edge.length())

    @property
    def inward_normal(self) -> design3d.Vector2D:
        """Unit normal to the side towards the inside of the plot, whose boundary is counterclockwise."""
        direction = self.reference_edge.unit_direction_vector()
        return design3d.Vector2D(-direction.y, direction.x)

    def distance(self, point: design3d.Point2D) -> float:
        """Distance of a point inside the plot to the line of the side."""
        return (point - self.reference_edge.start).dot(self.inward_normal)

    def line(self, distance: float) -> d3dc.Line2D:
        """Line parallel to the side, at a distance inside the plot."""
        start = self.reference_edge.start + distance * self.inward_normal
        return d3dc.Line2D(start, start + self.reference_edge.unit_direction_vector())

    @property
    def name(self) -> str:
        """Name of the side, from its street for a street frontage."""
        return f"{self.kind} ({self.street.name})" if self.street else self.kind


@dataclass
class Site:
    """
    Plot of the building and its surroundings, in a local metric frame.

    :param polygon: boundary of the plot, counterclockwise, in meters (x towards the east, y towards the north).
    :param origin_longitude: longitude of the origin of the local frame, in degrees.
    :param origin_latitude: latitude of the origin of the local frame, in degrees.
    :param ground_altitude: mean altitude of the ground at the vertices of the plot.
    :param properties: properties of the site (name, PLU, zone, attribution of the data).
    :param plot_ways: ids of the OpenStreetMap ways whose union is the plot.
    """

    polygon: d3dw.ClosedPolygon2D
    origin_longitude: float
    origin_latitude: float
    ground_altitude: float
    properties: dict = field(default_factory=dict)
    plot_ways: list[int] = field(default_factory=list)
    ground_altitudes: list[float] = field(default_factory=list)
    streets: list[Street] = field(default_factory=list)
    buildings: list[NeighbourBuilding] = field(default_factory=list)
    plu_areas: list[PluArea] = field(default_factory=list)

    @classmethod
    def from_geojson(cls, path: str) -> "Site":
        """Reads a site from a FeatureCollection whose features have a role: plot, street, building, plu_*."""
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
        features = data["features"]
        plots = [feature for feature in features if feature["properties"]["role"] == "plot"]
        if not plots:
            raise ValueError(f"No plot in {path}")
        rings = [plot["geometry"]["coordinates"][0][:-1] for plot in plots]
        origin_longitude = sum(point[0] for ring in rings for point in ring) / sum(len(ring) for ring in rings)
        origin_latitude = sum(point[1] for ring in rings for point in ring) / sum(len(ring) for ring in rings)

        def polygon_of(ring, name: str = "") -> d3dw.ClosedPolygon2D:
            if ring[0] == ring[-1]:
                ring = ring[:-1]
            return counterclockwise_polygon(
                [project(longitude, latitude, origin_longitude, origin_latitude) for longitude, latitude in ring],
                name=name,
            )

        name = data.get("properties", {}).get("name", "")
        polygon = polygon_of(rings[0], name)
        for ring in rings[1:]:
            # The plot is the union of the ways, which must make a single area
            union = polygon.union(polygon_of(ring))
            if len(union) != 1:
                raise ValueError(f"The ways of the plot of {path} do not make a single area")
            polygon = counterclockwise_polygon([primitive.start for primitive in union[0].primitives], name)
        altitudes = [altitude for plot in plots for altitude in plot["properties"].get("ground_altitudes", [])]
        ground_altitude = sum(altitudes) / len(altitudes) if altitudes else 0.0
        site = cls(
            polygon,
            origin_longitude,
            origin_latitude,
            ground_altitude,
            dict(data.get("properties", {})),
            [plot["properties"]["osm_way_id"] for plot in plots],
            altitudes,
        )
        for feature in features:
            properties = feature["properties"]
            coordinates = feature["geometry"]["coordinates"]
            if properties["role"] == "street":
                width = properties.get("width")
                site.streets.append(
                    Street(
                        properties.get("name", properties.get("highway", "")),
                        [project(lon, lat, origin_longitude, origin_latitude) for lon, lat in coordinates],
                        properties.get("highway", ""),
                        float(width) if width else None,
                    )
                )
            elif properties["role"] == "building" and properties.get("height"):
                building_polygon = polygon_of(coordinates[0])
                if building_polygon.area() > 1.0:
                    site.buildings.append(
                        NeighbourBuilding(
                            building_polygon,
                            float(properties["height"]),
                            float(properties.get("ground_altitude") or ground_altitude),
                            properties.get("use") or "",
                        )
                    )
            elif properties["role"].startswith("plu_"):
                site.plu_areas.append(PluArea(polygon_of(coordinates[0]), properties["role"], dict(properties)))
        return site

    @property
    def name(self) -> str:
        """Name of the site."""
        return self.properties.get("name", self.polygon.name)

    @property
    def area(self) -> float:
        """Area of the plot, in square meters."""
        return self.polygon.area()

    @property
    def ground_slope(self) -> float:
        """Difference of altitude between the highest and the lowest vertices of the plot."""
        return max(self.ground_altitudes) - min(self.ground_altitudes) if self.ground_altitudes else 0.0

    def street_along(self, edge: d3de.LineSegment2D) -> Street | None:
        """Street running along an edge of the plot, outside of it, near and parallel to it, if any."""
        middle = edge.middle_point()
        direction = edge.unit_direction_vector()
        outward = design3d.Vector2D(direction.y, -direction.x)
        best = None
        for street in self.streets:
            for segment in street.segments:
                distance = segment.point_distance(middle)
                cosine = abs(direction.dot(segment.unit_direction_vector()))
                on_outside = (segment.middle_point() - middle).dot(outward) > 0.0
                if distance < STREET_DISTANCE and cosine > math.cos(STREET_ANGLE) and on_outside:
                    if best is None or distance < best[0]:
                        best = (distance, street)
        return best[1] if best else None

    def sides(self) -> list[PlotSide]:
        """Sides of the plot: its street frontages, its lateral limits and its rear limit."""
        edges = list(self.polygon.line_segments)
        streets = [self.street_along(edge) for edge in edges]
        if not any(streets):
            raise ValueError(f"No street along the plot of {self.name}")
        # Starts the boundary after a frontage, at an edge not along a street (or at a frontage on another street)
        start = next(
            index
            for index in range(len(edges))
            if streets[index - 1] is not None and (streets[index] is None or streets[index] is not streets[index - 1])
        )
        edges = edges[start:] + edges[:start]
        streets = streets[start:] + streets[:start]
        sides = []
        index = 0
        while index < len(edges):
            if streets[index] is not None:
                chain = [edges[index]]
                while index + 1 < len(edges) and streets[index + 1] is streets[index]:
                    index += 1
                    chain.append(edges[index])
                sides.append(PlotSide("street", chain, streets[index]))
                index += 1
            else:
                chain = []
                while index < len(edges) and streets[index] is None:
                    chain.append(edges[index])
                    index += 1
                sides.extend(self._limits(chain))
        return sides

    @staticmethod
    def _limits(chain: list[d3de.LineSegment2D]) -> list[PlotSide]:
        """Lateral limits at the ends of a chain of edges between two frontages, and the rear limit between them."""

        def lateral_length(edges) -> int:
            reference = None
            for count, edge in enumerate(edges):
                if edge.length() < SHORT_EDGE:
                    continue
                if reference is None:
                    reference = edge.unit_direction_vector()
                elif reference.dot(edge.unit_direction_vector()) < math.cos(LIMIT_TURN):
                    return count
            return len(edges)

        first = lateral_length(chain)
        if first == len(chain):
            return [PlotSide("lateral", chain)]
        last = lateral_length([d3de.LineSegment2D(edge.end, edge.start) for edge in reversed(chain[first:])])
        sides = [PlotSide("lateral", chain[:first])]
        if first < len(chain) - last:
            sides.append(PlotSide("rear", chain[first : len(chain) - last]))
        if last:
            sides.append(PlotSide("lateral", chain[len(chain) - last :]))
        return sides

    def plu_values(self, kind: str, point: design3d.Point2D) -> list[dict]:
        """Properties of the graphic rules of a kind of the PLU whose areas hold a point."""
        return [area.properties for area in self.plu_areas if area.kind == kind and area.polygon.point_inside(point)]

    def graphic_height(self, point: design3d.Point2D) -> float | None:
        """Graphic façade height of the PLU at a point, when the PLU gives it on a map (PLU-H of Lyon)."""
        heights = [values["height"] for values in self.plu_values("plu_height", point)]
        return min(heights) if heights else None
