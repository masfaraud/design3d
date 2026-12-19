"""
Building mass: the floors of the building inside its buildable envelope, before the dwellings.

The envelope is the largest volume that the setbacks and the heights of the PLU let build, but its footprint may
exceed the footprint ratios of the zone. The building keeps the envelope near the street, where its levels are the
most and its façades on the street: the parts beyond the band along the streets are cut back first, then the bands,
by a parallel to the longest street, until the footprint holds the maximum of the zone.

Each part of the building rises up to the levels of its façade height, and is crowned by its top floor: the attic,
set back from the streets, or the mansard roof, whose slab is the whole footprint. The floors of all the parts at the
same level make a floor of the building.
"""

import math
from dataclasses import dataclass

import design3d.wires as d3dw
from housing_components.envelope import BuildableEnvelope, EnvelopePart, clip

# Tolerance on the area of the footprint, when cutting the parts back
AREA_TOLERANCE = 0.5


@dataclass
class Floor:
    """
    Floor of the building.

    :param level: level of the floor, 0 for the ground floor.
    :param altitude: altitude of the floor slab, from the ground.
    :param height: floor to floor height.
    :param polygons: outlines of the floor, in the frame of the site.
    :param top: whether the floor is the top floor of a part (attic or mansard roof).
    """

    level: int
    altitude: float
    height: float
    polygons: list[d3dw.ClosedPolygon2D]
    top: bool = False

    @property
    def area(self) -> float:
        """Gross area of the floor."""
        return sum(polygon.area() for polygon in self.polygons)


@dataclass
class BuildingPart:
    """
    Part of the building: a part of the envelope cut back to the footprint of the zone.

    :param envelope_part: part of the envelope.
    :param polygons: footprint of the part.
    :param top_polygons: outline of the top floor of the part.
    """

    envelope_part: EnvelopePart
    polygons: list[d3dw.ClosedPolygon2D]
    top_polygons: list[d3dw.ClosedPolygon2D]

    @property
    def area(self) -> float:
        """Area of the footprint of the part."""
        return sum(polygon.area() for polygon in self.polygons)


class Building:
    """
    Mass of the building in its envelope.

    :param envelope: buildable envelope of the plot.
    """

    def __init__(self, envelope: BuildableEnvelope):
        self.envelope = envelope
        self.zone = envelope.zone
        self.street_side = envelope.street_sides[0]
        self.parts = self._parts()
        self.floors = self._floors()

    def _cut(self, polygons: list[d3dw.ClosedPolygon2D], area: float) -> tuple[list[d3dw.ClosedPolygon2D], float]:
        """
        Polygons cut back by a parallel to the longest street to an area, the part near the street, and the distance
        of the cut from the street (infinite if not cut).
        """
        if sum(polygon.area() for polygon in polygons) <= area + AREA_TOLERANCE:
            return polygons, math.inf
        side = self.street_side
        near, far = 0.0, max(side.distance(point) for polygon in polygons for point in polygon.points)
        while far - near > 0.05:
            distance = 0.5 * (near + far)
            if sum(polygon.area() for polygon in clip(polygons, side, distance, keep_far=False)) > area:
                far = distance
            else:
                near = distance
        return clip(polygons, side, near, keep_far=False), near

    def _cut_back(self, part: EnvelopePart, area: float) -> BuildingPart:
        """
        Part of the envelope cut back to an area, and its top floor: its attic cut back alike, and to the share of
        the level under it that the zone allows; or its whole footprint under a mansard roof.
        """
        polygons, distance = self._cut(part.polygons, area)
        top_floor = self.zone.top_floor
        if top_floor.kind != "attic":
            return BuildingPart(part, polygons, polygons)
        top_polygons = part.top_polygons
        if distance < math.inf and top_polygons:
            top_polygons = clip(top_polygons, self.street_side, distance, keep_far=False)
        footprint = sum(polygon.area() for polygon in polygons)
        top_polygons, _ = self._cut(top_polygons, top_floor.max_area_ratio * footprint) if top_polygons else ([], 0)
        return BuildingPart(part, polygons, top_polygons)

    def _parts(self) -> list[BuildingPart]:
        """Parts of the building: the parts beyond the bands cut back first, then the bands, to the footprint."""
        excess = self.envelope.footprint_area - self.envelope.max_footprint_area
        parts = {}
        for part in sorted(self.envelope.parts, key=lambda part: part.in_band):
            target = max(part.area - max(excess, 0.0), 0.0)
            cut = self._cut_back(part, target)
            excess -= part.area - cut.area
            if cut.polygons:
                parts[id(part)] = cut
        return [parts[id(part)] for part in self.envelope.parts if id(part) in parts]

    def altitude(self, level: int) -> float:
        """Altitude of the floor of a level."""
        return level * self.zone.storey_height

    def _floors(self) -> list[Floor]:
        """Floors of the building, from the ground floor up: the parts up to their levels, then their top floors."""
        top_level = max(part.envelope_part.levels for part in self.parts)
        floors = []
        for level in range(top_level + 1):
            polygons, top = [], False
            for part in self.parts:
                if level < part.envelope_part.levels:
                    polygons.extend(part.polygons)
                elif level == part.envelope_part.levels:
                    polygons.extend(part.top_polygons)
                    top = True
            if polygons:
                height = self.zone.storey_height if not top else self.zone.top_floor.height
                floors.append(Floor(level, self.altitude(level), height, polygons, top))
        return floors

    @property
    def footprint_area(self) -> float:
        """Footprint of the building."""
        return sum(part.area for part in self.parts)

    @property
    def gross_area(self) -> float:
        """Gross floor area of the building."""
        return sum(floor.area for floor in self.floors)

    @property
    def top_level(self) -> int:
        """Level of the highest floor (1 for R+1)."""
        return self.floors[-1].level

    def report(self) -> list[str]:
        """Report of the mass of the building."""
        return [
            f"building: footprint {self.footprint_area:.0f} m2 (at most {self.envelope.max_footprint_area:.0f} m2), "
            f"R+{self.top_level}, gross floor area {self.gross_area:.0f} m2 ("
            + " + ".join(f"{floor.area:.0f}" for floor in self.floors)
            + ")"
        ]
