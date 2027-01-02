"""
Buildable envelope of a plot: the largest volume the PLU lets build on it, before any design of the building.

The plot is first cut into the band along each street (whose depth is given by the zone) and the back of the plot:
the rules of the lateral limits, the footprint and, in Lyon, the graphic heights differ between them. On a corner plot,
the band of the longest street is taken first, and the band of the other street is what is left of its own band.

Each part is then shrunk by the setbacks from the sides of the plot, which depend on its façade height: from the
streets, the setback of the zone and the reserved locations for the widening of the streets; from the lateral and rear
limits, nothing where a blind façade may stand on the limit, else the setback of a façade with windows, the habitable
façades. The distances to a side are measured from the line of its longest edge, the small jogs of the boundary
being ignored. The part is extruded up to its façade height, and crowned by the top floor of the zone: an attic set
back from the street façades, or a mansard roof whose brisis rises at its maximum slope.

The envelope is not a building: the footprint ratio, the open ground, the share of an attic over the level under it
and the distances between buildings on the plot are checked on the building, and the envelope only gives their
bounds. A first estimate of the capacity of the plot (floor area, dwellings, parking spaces) follows from it, with
usual ratios, which the next steps of the design replace by the real building.
"""

import math
from dataclasses import dataclass

import design3d
import design3d.primitives3d as p3d
import design3d.wires as d3dw
from housing_components.site import PlotSide, Site, counterclockwise_polygon
from housing_components.zoning import Zone

# Parts of the envelope smaller than this are dropped
MINIMUM_PART_AREA = 5.0
# Floor area (surface de plancher) over the gross floor area: outer walls, 10 % deduction of the dwellings served
# by common parts
FLOOR_AREA_RATIO = 0.82
# Living area (surface habitable) over the floor area: cores, partitions, ducts
LIVING_AREA_RATIO = 0.88
# Mean living area of a dwelling, for a usual mix of a small building
MEAN_DWELLING_AREA = 60.0
# Headroom under which the area of a mansard roof is not counted
MINIMUM_HEADROOM = 1.8


def clip(polygons: list[d3dw.ClosedPolygon2D], side: PlotSide, distance: float, keep_far: bool = True):
    """
    Parts of polygons farther (keep_far) or nearer than a distance from the line of a side of the plot, cut by the
    parallel to the side at this distance.
    """
    line = side.line(distance)
    parts = []
    for polygon in polygons:
        for piece in polygon.cut_by_line(line):
            points = [primitive.start for primitive in piece.primitives]
            # The vertex farthest from the cutting line tells on which side the piece is
            farthest = max(points, key=lambda point: abs(side.distance(point) - distance))
            if (side.distance(farthest) >= distance) == keep_far:
                part = counterclockwise_polygon(points)
                if part.area() >= MINIMUM_PART_AREA:
                    parts.append(part)
    return parts


def interior_point(polygon: d3dw.ClosedPolygon2D) -> design3d.Point2D:
    """A point inside a polygon: its center of mass, or the nearest point to it inside on a 0.5 m grid."""
    center = polygon.center_of_mass()
    if polygon.point_inside(center):
        return center
    xmin, xmax, ymin, ymax = polygon.bounding_rectangle.bounds()
    candidates = [
        design3d.Point2D(xmin + 0.5 * i, ymin + 0.5 * j)
        for i in range(int((xmax - xmin) / 0.5) + 1)
        for j in range(int((ymax - ymin) / 0.5) + 1)
    ]
    return min((point for point in candidates if polygon.point_inside(point)), key=center.point_distance)


@dataclass
class EnvelopePart:
    """
    Part of the buildable envelope, with a façade height.

    :param name: name of the part (band along a street, back of the plot).
    :param polygons: footprints of the part, after the setbacks.
    :param facade_height: maximum façade height.
    :param levels: number of levels under the façade height, the ground floor included.
    :param top_polygons: footprints of the attic over the part, for an attic top floor.
    :param in_band: whether the part is in a band along a street.
    """

    name: str
    polygons: list[d3dw.ClosedPolygon2D]
    facade_height: float
    levels: int
    top_polygons: list[d3dw.ClosedPolygon2D]
    in_band: bool

    @property
    def area(self) -> float:
        """Area of the footprints of the part."""
        return sum(polygon.area() for polygon in self.polygons)

    @property
    def top_area(self) -> float:
        """Area of the footprints of the attic."""
        return sum(polygon.area() for polygon in self.top_polygons)


class BuildableEnvelope:
    """
    Buildable envelope of a plot under the rules of its zone.

    :param site: plot and its surroundings.
    :param zone: rules of the PLU on the plot.
    :param depth: depth of the building from its façade on the longest street, at most, if the developer gives up the
        back of the envelope, too far from the façades to be lit.
    """

    def __init__(self, site: Site, zone: Zone, depth: float | None = None):
        self.site = site
        self.zone = zone
        self.sides = site.sides()
        self.street_sides = sorted(
            (side for side in self.sides if side.kind == "street"), key=lambda side: side.length, reverse=True
        )
        self.depth = depth
        self.parts = self._parts()

    def _bands(self) -> list[tuple[str, list[d3dw.ClosedPolygon2D], bool]]:
        """The band along each street, the longest street first, and the back of the plot."""
        remaining = [self.site.polygon]
        bands = []
        for side in self.street_sides:
            band = clip(remaining, side, self.zone.street_band_depth, keep_far=False)
            remaining = clip(remaining, side, self.zone.street_band_depth)
            if band:
                bands.append((f"band along {side.street.name}", band, True))
        if remaining:
            bands.append(("back of the plot", remaining, False))
        return bands

    def street_setback(self, side: PlotSide) -> float:
        """Setback of the façades from a street side."""
        return self.zone.street_setback

    def facade_height(self, polygons: list[d3dw.ClosedPolygon2D]) -> float:
        """Façade height of a part: the height of the zone, or the graphic height of the PLU in it."""
        if self.zone.facade_height is not None:
            return self.zone.facade_height
        heights = [self.site.graphic_height(interior_point(polygon)) for polygon in polygons]
        heights = [height for height in heights if height is not None]
        if not heights:
            raise ValueError(f"No graphic height of the PLU on the plot of {self.site.name}")
        return min(heights)

    def _reserved_cut(self, polygons: list[d3dw.ClosedPolygon2D]) -> list[d3dw.ClosedPolygon2D]:
        """Removes the reserved locations for the widening of the streets, cut along their inner edge."""
        center = self.site.polygon.center_of_mass()
        for area in self.site.plu_areas:
            if area.kind != "plu_reserve":
                continue
            inner_edges = [
                edge
                for edge in area.polygon.line_segments
                if self.site.polygon.point_inside(edge.middle_point()) and edge.length() > 1.0
            ]
            if not inner_edges:
                continue
            edge = max(inner_edges, key=lambda segment: segment.length())
            # A side along the inner edge of the reserve, oriented to have the center of the plot inside
            side = PlotSide("street", [edge])
            if side.distance(center) < 0.0:
                side = PlotSide("street", [type(edge)(edge.end, edge.start)])
            polygons = clip(polygons, side, 0.0)
        return polygons

    @property
    def free_plot(self) -> d3dw.ClosedPolygon2D:
        """Plot without its reserved locations, where nothing may be built, even underground."""
        return max(self._reserved_cut([self.site.polygon]), key=lambda polygon: polygon.area())

    def _parts(self) -> list[EnvelopePart]:
        """Parts of the envelope, after the setbacks of their façade height."""
        parts = []
        for name, band, in_band in self._bands():
            height = self.facade_height(band)
            polygons = self._reserved_cut(band)
            for side in self.sides:
                if side.kind == "street":
                    distance = self.street_setback(side)
                elif side.kind == "lateral":
                    rule = self.zone.lateral_in_band if in_band else self.zone.lateral_beyond_band
                    distance = rule.distance(height)
                else:
                    distance = self.zone.rear.distance(height)
                if distance > 0.0:
                    polygons = clip(polygons, side, distance)
            if self.depth is not None:
                side = self.street_sides[0]
                polygons = clip(polygons, side, self.street_setback(side) + self.depth, keep_far=False)
                if not polygons:
                    continue
            top_polygons = []
            if self.zone.top_floor.kind == "attic":
                top_polygons = polygons
                for side in self.street_sides:
                    top_polygons = clip(
                        top_polygons, side, self.street_setback(side) + self.zone.top_floor.street_setback
                    )
            on_street = in_band and any(
                min(side.distance(point) for polygon in polygons for point in polygon.points)
                <= self.street_setback(side) + 0.5
                for side in self.street_sides
            )
            parts.append(
                EnvelopePart(name, polygons, height, self.zone.levels(height, on_street), top_polygons, in_band)
            )
        return [part for part in parts if part.polygons]

    @property
    def footprint_area(self) -> float:
        """Area of the footprint of the envelope."""
        return sum(part.area for part in self.parts)

    @property
    def max_footprint_area(self) -> float:
        """Maximum footprint of the buildings: the envelope, capped by the footprint ratios of the zone."""
        area = 0.0
        for part in self.parts:
            if part.in_band:
                area += part.area
            else:
                back_area = sum(
                    polygon.area() for _, polygons, in_band in self._bands() if not in_band for polygon in polygons
                )
                area += min(part.area, self.zone.footprint_ratio_beyond_band * back_area)
        return min(area, self.zone.footprint_ratio * self.site.area)

    @property
    def open_ground_area(self) -> float:
        """Minimum area of open ground (pleine terre), with nothing built under it."""
        return self.zone.open_ground_ratio * self.site.area

    def top_floor_area(self, part: EnvelopePart, footprint_area: float) -> float:
        """Floor area of the top floor over a part, for a footprint of the part."""
        top_floor = self.zone.top_floor
        if top_floor.kind == "attic":
            return min(part.top_area * footprint_area / part.area, top_floor.max_area_ratio * footprint_area)
        # Mansard: the area of the roof over the headroom, inside the brisis
        inset = MINIMUM_HEADROOM / math.tan(math.radians(top_floor.slope))
        return sum(polygon.offset(-inset).area() for polygon in part.polygons) * footprint_area / part.area

    def capacity(self) -> dict:
        """First estimate of the capacity of the plot, with usual ratios."""
        scale = self.max_footprint_area / self.footprint_area
        gross_area = sum(
            part.area * scale * part.levels + self.top_floor_area(part, part.area * scale) for part in self.parts
        )
        floor_area = FLOOR_AREA_RATIO * gross_area
        dwellings = round(LIVING_AREA_RATIO * floor_area / MEAN_DWELLING_AREA)
        social_dwellings = round(self.zone.social_housing_ratio(floor_area) * dwellings)
        return {
            "gross floor area": gross_area,
            "floor area": floor_area,
            "dwellings": dwellings,
            "social dwellings": social_dwellings,
            "parking spaces": self.zone.parking.required_spaces(dwellings, social_dwellings, floor_area),
            "underground parking": floor_area >= self.zone.parking.underground_from_floor_area_ratio * self.site.area,
            "max basement area": self.site.area - self.open_ground_area,
        }

    def report(self) -> list[str]:
        """Report of the envelope and of the capacity of the plot."""
        zone = self.zone
        lines = [f"zone {zone.name} of the {zone.document}"]
        for side in self.sides:
            lines.append(f"  side {side.name}: {side.length:.1f} m")
        for part in self.parts:
            text = (
                f"  {part.name}: footprint {part.area:.0f} m2, façade height {part.facade_height:g} m, "
                f"{part.levels} levels (R+{part.levels - 1})"
            )
            if zone.top_floor.kind == "attic":
                text += f" + attic {part.top_area:.0f} m2 (at most {zone.top_floor.max_area_ratio:.0%} of the level)"
            else:
                text += f" + mansard roof up to {part.facade_height + zone.top_floor.height:g} m"
            lines.append(text)
        lines.append(
            f"  footprint: envelope {self.footprint_area:.0f} m2, at most {self.max_footprint_area:.0f} m2 "
            f"({self.max_footprint_area / self.site.area:.0%} of the plot)"
        )
        lines.append(f"  open ground: at least {self.open_ground_area:.0f} m2 ({zone.open_ground_ratio:.0%})")
        capacity = self.capacity()
        lines.append(
            f"  capacity: about {capacity['floor area']:.0f} m2 of floor area, {capacity['dwellings']} dwellings "
            f"of which {capacity['social dwellings']} social, {capacity['parking spaces']} parking spaces required"
            + (" underground" if capacity["underground parking"] else "")
            + f", basement at most {capacity['max basement area']:.0f} m2"
        )
        lines.append(f"  roof equipment: {zone.top_floor.equipment}")
        lines.extend(f"  note: {note}" for note in zone.notes)
        return lines

    def volumes(self, color=(0.95, 0.55, 0.15), alpha: float = 0.45) -> list:
        """Solids of the envelope: the parts up to their façade height, and their top floors."""
        solids = []
        top_floor = self.zone.top_floor
        for index, part in enumerate(self.parts):
            for number, polygon in enumerate(part.polygons):
                frame = design3d.Frame3D(design3d.O3D, design3d.X3D, design3d.Y3D, design3d.Z3D)
                solids.append(
                    p3d.ExtrudedProfile(
                        frame,
                        polygon,
                        [],
                        part.facade_height,
                        color=color,
                        alpha=alpha,
                        name=f"Envelope {index + 1}.{number + 1}",
                    )
                )
                top_frame = design3d.Frame3D(
                    design3d.Point3D(0.0, 0.0, part.facade_height), design3d.X3D, design3d.Y3D, design3d.Z3D
                )
                if top_floor.kind == "mansard":
                    solids.append(
                        p3d.ExtrudedProfile(
                            top_frame,
                            polygon,
                            [],
                            top_floor.height,
                            color=color,
                            alpha=alpha,
                            draft_angle=math.radians(90.0 - top_floor.slope),
                            name=f"Mansard roof {index + 1}",
                        )
                    )
            for number, polygon in enumerate(part.top_polygons):
                solids.append(
                    p3d.ExtrudedProfile(
                        design3d.Frame3D(
                            design3d.Point3D(0.0, 0.0, part.facade_height), design3d.X3D, design3d.Y3D, design3d.Z3D
                        ),
                        polygon,
                        [],
                        top_floor.height,
                        color=color,
                        alpha=alpha,
                        name=f"Attic {index + 1}.{number + 1}",
                    )
                )
        return solids

    def plot(self, ax):
        """Plan of the plot: its sides, the streets, the neighbour buildings and the envelope."""
        colors = {"street": "tab:blue", "lateral": "tab:orange", "rear": "tab:red"}
        for building in self.site.buildings:
            xs, ys = zip(*[(point.x, point.y) for point in building.polygon.points])
            ax.fill(xs, ys, color="0.8", zorder=1)
        for street in self.site.streets:
            ax.plot([point.x for point in street.points], [point.y for point in street.points], "k--", lw=0.8)
        for part in self.parts:
            for polygon in part.polygons:
                xs, ys = zip(*[(point.x, point.y) for point in polygon.points])
                ax.fill(xs, ys, color="tab:orange", alpha=0.35, zorder=2)
            for polygon in part.top_polygons:
                xs, ys = zip(*[(point.x, point.y) for point in polygon.points + polygon.points[:1]])
                ax.plot(xs, ys, color="tab:brown", lw=0.8, zorder=3)
        for side in self.sides:
            for edge in side.edges:
                ax.plot(
                    [edge.start.x, edge.end.x], [edge.start.y, edge.end.y], color=colors[side.kind], lw=2.5, zorder=4
                )
        bounds = self.site.polygon.bounding_rectangle.bounds()
        ax.set_xlim(bounds[0] - 25.0, bounds[1] + 25.0)
        ax.set_ylim(bounds[2] - 25.0, bounds[3] + 25.0)
        ax.set_aspect("equal")
        ax.set_title(self.site.name, fontsize=9)
