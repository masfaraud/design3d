"""
Carbodies: double-deck trailers in aluminium, power cars in steel.

Trailer carbody: from the manufacturing process to the parts
-----------------------------------------------------------

The trailer bodies are made of long hollow aluminium extrusions (double skin panels), welded along their length into
subassemblies, then machined for the windows and the doors. The parts to design are therefore:

- the extrusions running along the body, designed by their cross section: sole bars (the chamfered lower corners
  of the body), lower floor, belt rails (carrying the upper floor, against the inner face of the side walls), upper
  floor and upper platforms, roof;
- the side wall panels, welded from extrusions then machined: they are designed by their side view, with the window
  and door openings, through their thickness, zone by zone, then merged by a boolean union of their side views into
  one side wall on each side;
- the end underframes, welded structures resting on the bogies, whose swan neck goes down from the bogie support to
  the lower floor (the duplex body is a well wagon between its bogies);
- the end walls, with the gangway opening at the upper deck level (the passengers go from car to car on the upper
  deck), closed by a door for the crew towards the power car, and the articulation brackets of the Jacobs bogies.

Detail levels:

- functional: the cross section (the 2D design checked against the gauge) extruded along the body;
- coarse: outer skin, floors and end walls as plain solids;
- detailed: the manufacturing parts above, the extrusions with their truss core cavities.

The power car body (steel, welded) is modeled at the coarse level only: nose lofted through cross sections, with its
wraparound windscreen and the cab side windows, and the constant cross section of the machine room. Its detailed level is not developed yet and falls back to the coarse one.

Frames: a trailer frame has its origin at the front pivot, on the top of the rails; a power car frame has its origin
at the tip of its nose. X goes rearwards, Y to the left, Z upwards.
"""

import math
from dataclasses import dataclass

import design3d as d3d
from design3d.edges import BSplineCurve3D, LineSegment3D
from design3d.faces import BSplineFace3D, PlaneFace3D
from design3d.primitives2d import ClosedRoundedLineSegments2D
from design3d.primitives3d import ExtrudedProfile, Loft, loft_faces
from design3d.shells import OpenShell3D
from design3d.surfaces import Plane3D, Surface2D
from design3d.wires import ClosedPolygon2D, Wire3D

from .architecture import DesignIssue, DetailLevel, SystemAllocation, SystemDesign
from .base import Box, Part, SubAssembly, compose, frame, reversed_frame
from .gauge import LoadingGauge

# Colors of the bodies: the aluminium of the trailers and the painted steel of the power cars look the same
ALUMINIUM = (0.87, 0.88, 0.9)
ALUMINIUM_DENSITY = 2700.0
STEEL_DENSITY = 7850.0
WELDED_STEEL = (0.45, 0.47, 0.5)
PAINT_WHITE = (0.95, 0.955, 0.965)
# Glazing, transparent blue
GLASS = (0.35, 0.55, 0.9)
GLASS_ALPHA = 0.45

# Sketch frames: cross sections are drawn in the (Y, Z) plane and extruded along X, side views are drawn in the
# (X, Z) plane and extruded across Y, symmetrically
CROSS_SECTION_FRAME = d3d.Frame3D(d3d.O3D, d3d.Y3D, d3d.Z3D, d3d.X3D)
SIDE_VIEW_FRAME = d3d.Frame3D(d3d.O3D, d3d.X3D, d3d.Z3D, -d3d.Y3D)


# Profile helpers


def polygon_area(points: list[tuple[float, float]]) -> float:
    """Signed area of a polygon, positive when counterclockwise."""
    return 0.5 * sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]))


def offset_polygon(points: list[tuple[float, float]], distances) -> list[tuple[float, float]]:
    """
    Polygon whose edges are moved inwards: edge i (from point i to point i+1) by distances[i].

    The polygon must be simple, the offsets small compared with its edges.
    """
    number_points = len(points)
    if isinstance(distances, (int, float)):
        distances = [distances] * number_points
    orientation = 1.0 if polygon_area(points) > 0 else -1.0
    lines = []
    for i in range(number_points):
        (x1, y1), (x2, y2) = points[i], points[(i + 1) % number_points]
        length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        # Inward normal: to the left of the edge for a counterclockwise polygon
        normal_x, normal_y = -orientation * (y2 - y1) / length, orientation * (x2 - x1) / length
        offset = distances[i]
        lines.append(((x1 + offset * normal_x, y1 + offset * normal_y), (x2 - x1, y2 - y1)))
    new_points = []
    for i in range(number_points):
        (px, py), (dx, dy) = lines[i - 1]
        (qx, qy), (ex, ey) = lines[i]
        determinant = dx * ey - dy * ex
        t = ((qx - px) * ey - (qy - py) * ex) / determinant
        new_points.append((px + t * dx, py + t * dy))
    return new_points


def polygon(points) -> ClosedPolygon2D:
    return ClosedPolygon2D([d3d.Point2D(*point) for point in points])


def rounded_rectangle(x1: float, y1: float, x2: float, y2: float, radius: float) -> ClosedRoundedLineSegments2D:
    points = [d3d.Point2D(x1, y1), d3d.Point2D(x2, y1), d3d.Point2D(x2, y2), d3d.Point2D(x1, y2)]
    return ClosedRoundedLineSegments2D(points, {i: radius for i in range(4)})


# Radius of the corners of the openings of the gangways in the end walls
GANGWAY_CORNER_RADIUS = 0.15
SERVICE_DOOR_COLOR = (0.38, 0.4, 0.43)


def gangway_door(floor: float, width: float, height: float, name: str) -> list[tuple[Part, d3d.Frame3D]]:
    """
    Door closing the opening of the gangway between the power car and the end trailer, for the crew only: a leaf
    filling the opening with a clearance all around, with a window at eye level, drawn in the (Y, Z) plane and
    extruded along X from x=0 over the thickness of the leaf.
    """
    clearance, thickness = 0.01, 0.04
    half_width = 0.5 * width - clearance
    window = rounded_rectangle(-0.18, floor + 1.05, 0.18, floor + min(1.55, height - 0.15), 0.08)
    leaf = SectionExtrusion(
        rounded_rectangle(
            -half_width, floor + clearance, half_width, floor + height - clearance, GANGWAY_CORNER_RADIUS - clearance
        ),
        [window],
        thickness,
        color=SERVICE_DOOR_COLOR,
        fill_ratio=0.25,
        name=name,
    )
    pane = SectionExtrusion(window, [], 0.01, color=GLASS, name=f"{name} window")
    pane.density = 2500.0
    pane.alpha = GLASS_ALPHA
    return [(leaf, d3d.OXYZ), (pane, frame(0.5 * thickness - 0.005))]


def truss_core_cavities(y_min: float, y_max: float, z_min: float, z_max: float, cell: float, skin: float, web: float):
    """
    Triangular cavities of a double skin extrusion with a truss core: the inclined webs join the two skins
    alternately, leaving triangles pointing up and down between them.

    :param cell: distance between two webs joining the bottom skin.
    """
    number_cells = max(1, int((y_max - y_min) / cell))
    cell = (y_max - y_min) / number_cells
    bottom, top = z_min + skin, z_max - skin
    triangles = []
    for i in range(number_cells):
        y0 = y_min + i * cell
        # Pointing up, on the bottom skin
        triangles.append([(y0, bottom), (y0 + cell, bottom), (y0 + 0.5 * cell, top)])
        if i < number_cells - 1:
            # Pointing down, on the top skin, between two triangles pointing up
            triangles.append([(y0 + 0.5 * cell, top), (y0 + cell, bottom), (y0 + 1.5 * cell, top)])
    # The triangles are shrunk by half the web thickness, leaving the webs between them
    return [polygon(offset_polygon(triangle, 0.5 * web)) for triangle in triangles]


# Cross section


@dataclass
class BodySection:
    """
    Cross section of a carbody, symmetric with respect to the track axis: chamfered lower corners (above the
    platforms), vertical sides, and a roof whose sides slope to stay in the gauge.
    """

    half_width: float
    bottom: float
    bottom_half_width: float
    chamfer_top: float
    side_top: float
    roof_half_width: float
    roof_height: float
    roof_side_radius: float = 0.6
    roof_radius: float = 0.8
    bottom_radius: float = 0.08
    # Recessed flat roof between two lateral fairings, none by default
    recess_half_width: float = 0.0
    recess_height: float = None

    def points(self, bottom: float = None) -> list[tuple[float, float]]:
        """Corner points, counterclockwise. A bottom above the chamfer gives a section with vertical sides."""
        bottom = self.bottom if bottom is None else bottom
        right = []
        if bottom < self.chamfer_top:
            right = [(self.bottom_half_width, bottom), (self.half_width, self.chamfer_top)]
        else:
            right = [(self.half_width, bottom)]
        right += [(self.half_width, self.side_top), (self.roof_half_width, self.roof_height)]
        left = [(-y, z) for y, z in reversed(right)]
        return right + left

    def radii(self, bottom: float = None) -> dict[int, float]:
        bottom = self.bottom if bottom is None else bottom
        number_right = 4 if bottom < self.chamfer_top else 3
        radii = {
            number_right - 2: self.roof_side_radius,
            number_right - 1: self.roof_radius,
            number_right: self.roof_radius,
            number_right + 1: self.roof_side_radius,
        }
        if number_right == 4:
            radii.update({0: self.bottom_radius, 1: 0.2, 6: 0.2, 7: self.bottom_radius})
        return radii

    def contour(self, bottom: float = None) -> ClosedRoundedLineSegments2D:
        points = [d3d.Point2D(y, z) for y, z in self.points(bottom)]
        return ClosedRoundedLineSegments2D(points, self.radii(bottom))

    def outline(self, bottom: float = None, number_points: int = 120):
        """
        Outline of the section: the rounded contour, or with a recessed flat roof, a polygon following the contour
        sampled on the lateral fairings.
        """
        if not self.recess_half_width:
            return self.contour(bottom)
        sides, _ = self.split_at_recess(bottom, number_points)
        right_side, left_side = sides
        recess, height = self.recess_half_width, self.recess_height
        return polygon(right_side + [(recess, height), (-recess, height)] + left_side)

    def split_at_recess(self, bottom: float = None, number_points: int = 120):
        """
        Points sampled on the contour, counterclockwise from the bottom right corner, split where the contour crosses
        the sides of the recess: the right side up to the recess, the left side from the recess, and the top over the
        recess. The crossing points belong to the sides and to the top.
        """
        recess = self.recess_half_width
        contour = self.contour(bottom)
        points = [(point.x, point.y) for point in contour.discretization_points(number_points=number_points)]
        right_end = next(i for i, (y, _) in enumerate(points) if y < recess)
        left_start = next(i for i, (y, _) in enumerate(points) if i > right_end and y < -recess)
        right_edge = interpolate_crossing(points[right_end - 1], points[right_end], recess)
        left_edge = interpolate_crossing(points[left_start - 1], points[left_start], -recess)
        sides = (points[:right_end] + [right_edge], [left_edge] + points[left_start:])
        top = [right_edge] + points[right_end:left_start] + [left_edge]
        return sides, top

    def roof_fill(self, number_points: int = 120) -> list[tuple[float, float]]:
        """Section between the recessed flat roof and the profile: the section of the roof fairings."""
        _, top = self.split_at_recess(None, number_points)
        recess, height = self.recess_half_width, self.recess_height
        return top + [(-recess, height), (recess, height)]

    def sampled_points(self, bottom: float = None) -> list[tuple[float, float]]:
        """(half width, height) points sampled on the section, for the gauge check."""
        outline = self.outline(bottom)
        return [(abs(point.x), point.y) for point in outline.discretization_points(number_points=200)]


def interpolate_crossing(point1, point2, y: float) -> tuple[float, float]:
    """Point of a segment at a given abscissa."""
    (y1, z1), (y2, z2) = point1, point2
    return y, z1 + (z2 - z1) * (y - y1) / (y2 - y1)


# Parts


class SectionExtrusion(Part):
    """Extrusion along X, designed by its cross section in the (Y, Z) plane, from x=0 to x=length."""

    density = ALUMINIUM_DENSITY

    def __init__(self, outer, inner, length: float, color=ALUMINIUM, fill_ratio: float = 1.0, name="Extrusion"):
        super().__init__(name)
        self.outer = outer
        self.inner = inner
        self.length = length
        self.color = color
        # Share of the solid section filled with material, for the parts whose cavities are not modeled
        self.fill_ratio = fill_ratio

    def volume(self) -> float:
        area = self.outer.area() - sum(contour.area() for contour in self.inner)
        return self.fill_ratio * area * self.length

    def mass(self) -> float:
        return self.density * self.volume()

    def geometry(self):
        return ExtrudedProfile(CROSS_SECTION_FRAME, self.outer, self.inner, self.length)


class WeldedBlock(Box):
    """Welded block (steel by default), its mass taken from the share of solid material in its box."""

    def __init__(self, corner1, corner2, fill_ratio: float, density: float = STEEL_DENSITY, name: str = "Welded block"):
        super().__init__(corner1, corner2, color=WELDED_STEEL, name=name)
        self.fill_ratio = fill_ratio
        self.density = density

    def mass(self) -> float:
        return self.density * self.fill_ratio * self.volume()


class SideViewPlate(Part):
    """Plate designed by its side view in the (X, Z) plane, with openings, extruded symmetrically across Y."""

    density = ALUMINIUM_DENSITY

    def __init__(self, outer, openings, thickness: float, color=ALUMINIUM, fill_ratio: float = 1.0, name="Plate"):
        super().__init__(name)
        self.outer = outer
        self.openings = openings
        self.thickness = thickness
        self.color = color
        self.fill_ratio = fill_ratio

    def volume(self) -> float:
        area = self.outer.area() - sum(contour.area() for contour in self.openings)
        return self.fill_ratio * area * self.thickness

    def mass(self) -> float:
        return self.density * self.volume()

    def geometry(self):
        return ExtrudedProfile(SIDE_VIEW_FRAME, self.outer, self.openings, self.thickness, symmetric=True)


class VentilationGrille(SideViewPlate):
    """
    Louvred grille on a body side, centered on its local origin, in the (X, Z) plane: air intake of the equipment
    behind the body side.
    """

    def __init__(self, length: float, height: float, slot_pitch: float = 0.07, name: str = "Ventilation grille"):
        half_length, half_height = 0.5 * length, 0.5 * height
        outer = rounded_rectangle(-half_length, -half_height, half_length, half_height, 0.04)
        number_slots = int((height - 0.06) / slot_pitch)
        first = -0.5 * (number_slots - 1) * slot_pitch
        slots = [
            rounded_rectangle(-half_length + 0.05, z - 0.012, half_length - 0.05, z + 0.012, 0.01)
            for z in (first + i * slot_pitch for i in range(number_slots))
        ]
        super().__init__(outer, slots, 0.012, color=(0.22, 0.23, 0.25), name=name)


# Layout given by the architecture


@dataclass
class TrailerLayout:
    """
    Layout of a double-deck trailer, allocated by the architecture. Lengths along X are from the front pivot.

    Along the body: an end zone over each bogie, with an upper platform at the upper deck level (the gangways are on
    the upper deck), a vestibule with the doors next to one end, at the door threshold level, and the duplex zone
    between the bogies, with the lower and upper decks.

    :param front_end: "jacobs" when the front end rests on a Jacobs bogie shared with the previous trailer, "bogie"
        when it has its own bogie (end trailer, next to the power car).
    :param end_zone_length: distance from a pivot to the end of the end zone, where the swan neck goes down.
    :param platform_drop: lowering under the upper floor of the platforms at the ends on Jacobs bogies, where the
        gangways are: a ramp or steps in the central corridor go up to the upper floor, of the given length along X,
        the sides of the end zone staying at the upper floor level.
    :param platform_risers: number of risers of the steps up to the upper floor, 0 for a ramp.
    :param power_car_gangway_height: height of the passage of the gangway to the power car, at the front of an end
        trailer, on the upper platform over its own bogie; 0 without power car next to the front end.
    """

    pivot_distance: float
    front_end: str
    body_front: float
    body_rear: float
    end_zone_length: float
    vestibule_length: float
    door_end: str
    section: BodySection
    support_height: float
    end_underframe_depth: float
    lower_floor: float
    upper_floor: float
    upper_floor_depth: float
    door_threshold: float
    sill_top: float
    door_width: float
    door_height: float
    door_offset: float
    door_corner_radius: float
    door_head_depth: float
    casing_wall: float
    window_width: float
    window_pitch: float
    lower_window: tuple[float, float]
    upper_window: tuple[float, float]
    gangway_width: float
    gangway_height: float
    gangway_front: bool
    gangway_rear: bool
    platform_drop: float
    platform_corridor_width: float
    platform_risers: int
    platform_transition_length: float
    power_car_gangway_height: float

    @property
    def front_zone_end(self) -> float:
        return self.end_zone_length

    @property
    def rear_zone_start(self) -> float:
        return self.pivot_distance - self.end_zone_length

    @property
    def vestibule(self) -> tuple[float, float]:
        """X range of the vestibule."""
        if self.door_end == "front":
            return self.front_zone_end, self.front_zone_end + self.vestibule_length
        return self.rear_zone_start - self.vestibule_length, self.rear_zone_start

    @property
    def duplex_zone(self) -> tuple[float, float]:
        """X range of the duplex zone, with the lower and upper decks."""
        start, end = self.front_zone_end, self.rear_zone_start
        if self.door_end == "front":
            return start + self.vestibule_length, end
        return start, end - self.vestibule_length

    @property
    def door_center(self) -> float:
        start, end = self.vestibule
        return (
            start + self.door_offset + 0.5 * self.door_width
            if self.door_end == "front"
            else (end - self.door_offset - 0.5 * self.door_width)
        )

    @property
    def vestibule_floor(self) -> float:
        """Floor of the vestibule: the floor of the lower deck goes on under it."""
        return self.lower_floor

    @property
    def lower_deck_ceiling(self) -> float:
        return self.upper_floor - self.upper_floor_depth

    @property
    def technical_space(self) -> tuple[float, float]:
        """Heights of the space between the end underframe and the upper platform, over the bogies."""
        return self.support_height + self.end_underframe_depth, self.upper_floor - self.upper_floor_depth

    @property
    def platform_floor(self) -> float:
        """Height of the platforms at the ends on Jacobs bogies, where the gangways are."""
        return self.upper_floor - self.platform_drop

    def gangway_opening(self, front: bool) -> tuple[float, float] | None:
        """
        (floor, height) of the gangway opening in an end wall, None without gangway: on a Jacobs bogie, at the level of
        the lowered platform; at the front of an end trailer, towards the power car, at the upper floor level.
        """
        if front and self.front_end == "bogie":
            if self.power_car_gangway_height > 0:
                return self.upper_floor, self.power_car_gangway_height
            return None
        if self.gangway_front if front else self.gangway_rear:
            return self.platform_floor, self.gangway_height
        return None


class TrailerCarbody(SystemDesign, SubAssembly):
    """
    Double-deck trailer carbody designed from its layout.

    :param gauge_reduction: reduction of the gauge half width for this carbody, computed by the architecture.
    """

    system_name = "Trailer carbody"
    wall_thickness = 0.05
    # Length of the swan neck of the end underframes, from the bogie support down to the lower floor
    swan_neck_length = 0.35
    end_wall_thickness = 0.08
    end_plate_thickness = 0.015
    # Shares of solid material of the parts whose cavities are not modeled
    panel_fill_ratio = 0.18
    welded_fill_ratio = 0.1

    def __init__(
        self,
        layout: TrailerLayout,
        gauge: LoadingGauge,
        gauge_reduction: float,
        allocation: SystemAllocation,
        level: DetailLevel,
        name: str = "Trailer carbody",
    ):
        SubAssembly.__init__(self, name)
        SystemDesign.__init__(self, allocation, level)
        self.system_name = name
        self.layout = layout
        self.gauge = gauge
        self.gauge_reduction = gauge_reduction
        # Information given by the staircase to the upper floor at the door end, in its local frame: the stairwell,
        # opening over the flight up to the side wall, and the casing over the landing at the door threshold level, as
        # its outline and the lowest height of its bottom
        self.stairwell = None
        self.landing_casing = None
        # Exit of the staircase at the end wall, towards the axis: (x1, x2, distance to the axis), and distance to the
        # axis of the face of the partition along its flight, on the side of the vestibule
        self.stair_exit = None
        self.stair_partition_face = None

    @property
    def length(self) -> float:
        return self.layout.body_rear - self.layout.body_front

    def gauge_margin(self) -> float:
        return self.gauge.margin(self.layout.section.sampled_points(), self.gauge_reduction)

    def occupied_bounds(self):
        layout = self.layout
        section = layout.section
        return (
            (layout.body_front, -section.half_width, section.bottom),
            (layout.body_rear, section.half_width, section.roof_height),
        )

    def design_issues(self):
        margin = self.gauge_margin()
        if margin < 0:
            half_width = self.layout.section.half_width
            return [DesignIssue(self.system_name, "gauge", "half width", half_width, half_width + margin)]
        return []

    @property
    def parts(self) -> list[tuple[Part, d3d.Frame3D]]:
        if self.level == DetailLevel.FUNCTIONAL:
            return self.functional_parts()
        if self.level == DetailLevel.COARSE:
            return self.coarse_parts()
        return self.detailed_parts()

    def mass(self) -> float:
        """Mass of the structure, from the detailed parts (built without their geometry)."""
        return sum(part.mass() for part, _ in self.detailed_parts())

    def children(self):
        if self.level == DetailLevel.DETAILED:
            return self.parts + self.glazing()
        return self.parts

    def glazing(self) -> list[tuple[Part, d3d.Frame3D]]:
        """
        Window panes in the openings of the side walls (the door openings are closed by the doors), set back from the
        outer face of the walls. Their mass is in the fittings of the trailer, not in the structure of the carbody.
        """
        pane_thickness, setback = 0.012, 0.008
        y = self.layout.section.half_width - setback - 0.5 * pane_thickness
        glazing = []
        for wall, start in self.side_walls():
            if wall.name == "Vestibule side wall":
                continue
            for opening in wall.openings:
                pane = SideViewPlate(opening, [], pane_thickness, color=GLASS, name="Window pane")
                pane.alpha = GLASS_ALPHA
                glazing.extend((pane, frame(start, side * y)) for side in (-1, 1))
        return glazing

    # Functional level

    def functional_parts(self):
        section = self.layout.section
        body = SectionExtrusion(section.contour(), [], self.length, color=PAINT_WHITE, name="Body section")
        body.alpha = 0.4
        return [(body, frame(self.layout.body_front))]

    # Coarse level

    def end_zones(self) -> list[tuple[float, float]]:
        """X ranges of the end zones, over the bogies."""
        layout = self.layout
        return [(layout.body_front, layout.front_zone_end), (layout.rear_zone_start, layout.body_rear)]

    def coarse_parts(self):
        layout = self.layout
        section = layout.section
        parts = []
        central_start, central_end = layout.front_zone_end, layout.rear_zone_start
        skin = SectionExtrusion(
            section.contour(), [], central_end - central_start, color=PAINT_WHITE, name="Central body"
        )
        skin.alpha = 0.35
        parts.append((skin, frame(central_start)))
        for start, end in self.end_zones():
            end_skin = SectionExtrusion(
                section.contour(layout.support_height), [], end - start, color=PAINT_WHITE, name="End body"
            )
            end_skin.alpha = 0.35
            parts.append((end_skin, frame(start)))
        half_width = section.half_width - self.wall_thickness
        duplex_start, duplex_end = layout.duplex_zone
        vestibule_start, vestibule_end = layout.vestibule
        floors = [
            ("Lower floor", min(duplex_start, vestibule_start), max(duplex_end, vestibule_end), layout.lower_floor),
            ("Upper floor", duplex_start, duplex_end, layout.upper_floor),
        ]
        (front_start, front_end), (rear_start, rear_end) = self.end_zones()
        floors += [
            ("Upper platform", front_start + self.end_wall_thickness, front_end, layout.upper_floor),
            ("Upper platform", rear_start, rear_end - self.end_wall_thickness, layout.upper_floor),
            ("Upper floor over the vestibule", vestibule_start, vestibule_end, layout.upper_floor),
        ]
        for name, start, end, height in floors:
            parts.append(
                (
                    Box((start, -half_width, height - 0.1), (end, half_width, height), color=ALUMINIUM, name=name),
                    d3d.OXYZ,
                )
            )
        return parts

    # Detailed level

    def detailed_parts(self):
        layout = self.layout
        section = layout.section
        half_width = section.half_width
        thickness = self.wall_thickness
        parts = []
        central_start, central_end = layout.front_zone_end, layout.rear_zone_start
        duplex_start, duplex_end = layout.duplex_zone
        vestibule_start, vestibule_end = layout.vestibule

        # Underframe between the bogies: sole bars and lower floor, going on under the vestibule
        sole_bar = self.sole_bar(central_end - central_start)
        parts.append((sole_bar, frame(central_start)))
        parts.append((sole_bar, reversed_frame(central_end)))
        floor_half_width = section.bottom_half_width - 0.1
        floor_start, floor_end = min(duplex_start, vestibule_start), max(duplex_end, vestibule_end)
        lower_floor = self.floor_panel("Lower floor", floor_end - floor_start, floor_half_width, layout.lower_floor)
        parts.append((lower_floor, frame(floor_start)))

        # Belt rails and upper floor
        belt_rail = self.belt_rail(duplex_end - duplex_start)
        parts.append((belt_rail, frame(duplex_start)))
        parts.append((belt_rail, reversed_frame(duplex_end)))
        inner_half_width = half_width - thickness - 0.12
        upper_floor = self.floor_panel("Upper floor", duplex_end - duplex_start, inner_half_width, layout.upper_floor)
        parts.append((upper_floor, frame(duplex_start)))

        # End zones: end underframes, upper platforms, end walls and articulation brackets
        front_start, front_end = self.end_zones()[0]
        rear_start, rear_end = self.end_zones()[1]
        platform_half_width = half_width - thickness
        # The upper platforms stop at the end walls
        end_wall = self.end_wall_thickness
        door_end_frame = d3d.OXYZ if layout.door_end == "front" else reversed_frame(layout.pivot_distance)
        if layout.door_end == "front":
            # The rear end rests on a Jacobs bogie: its platform carries the gangway, lowered over the air conditioning
            rear_frame = reversed_frame(layout.pivot_distance)
            local_start = layout.pivot_distance - rear_end + end_wall
            platform_parts, holes = self.gangway_platform(local_start, platform_half_width)
            for x1, x2, y1, y2 in subtract_rectangles(
                (local_start, layout.end_zone_length, -platform_half_width, platform_half_width), holes
            ):
                plate = FloorPlate(
                    rectangle_points(x1, x2, y1, y2),
                    layout.upper_floor - 0.02,
                    self.upper_floor_plate,
                    name="Rear upper platform",
                )
                plate.color = ALUMINIUM
                platform_parts.append((plate, d3d.OXYZ))
            parts += [(part, compose(rear_frame, placement)) for part, placement in platform_parts]
        else:
            platform = self.floor_panel(
                "Front upper platform", front_end - front_start - end_wall, platform_half_width, layout.upper_floor
            )
            parts.append((platform, frame(front_start + end_wall)))
        # At the door end, the upper floor goes on over the vestibule, around the stairwell and the door heads, and a
        # bulkhead closes the technical space over the bogie from the vestibule
        parts += [(part, compose(door_end_frame, placement)) for part, placement in self.door_end_upper_floor()]
        parts += [(part, compose(door_end_frame, placement)) for part, placement in self.door_end_bulkhead()]
        rear_end_frame = reversed_frame(layout.pivot_distance)
        parts += self.end_underframe("Front end underframe", front_start)
        parts += [
            (part, compose(rear_end_frame, placement))
            for part, placement in self.end_underframe("Rear end underframe", layout.pivot_distance - rear_end)
        ]
        swan_neck_foot = self.swan_neck_foot()
        parts.append((swan_neck_foot, d3d.OXYZ))
        parts.append((swan_neck_foot, reversed_frame(layout.pivot_distance)))
        # End plates closing the underframe between the bogies, under the swan necks
        end_plate = self.underframe_end_plate()
        plate_x = layout.end_zone_length - self.end_plate_thickness
        parts.append((end_plate, frame(plate_x)))
        parts.append((end_plate, reversed_frame(layout.pivot_distance - plate_x)))
        front_gangway = layout.gangway_opening(True)
        parts.append((self.end_wall("Front end wall", front_gangway), frame(front_start)))
        if front_gangway and layout.front_end == "bogie":
            # Door closing the passage to the power car, set in the end wall
            door_x = front_start + 0.5 * self.end_wall_thickness - 0.02
            floor, height = front_gangway
            parts += [
                (part, compose(frame(door_x), placement))
                for part, placement in gangway_door(floor, layout.gangway_width, height, "Power car gangway door")
            ]
        parts.append((self.end_wall("Rear end wall", layout.gangway_opening(False)), reversed_frame(rear_end)))
        # Partitions at the ends of the passenger spaces of the duplex zone
        parts += self.saloon_partitions()
        if layout.front_end == "jacobs":
            parts.append((self.articulation_bracket(front_start, upper=True), d3d.OXYZ))
        parts.append(
            (
                self.articulation_bracket(layout.pivot_distance - rear_end, upper=False),
                reversed_frame(layout.pivot_distance),
            )
        )

        # Side walls, the same on both sides
        side_y = half_width - 0.5 * thickness
        side_wall = self.side_wall()
        for side in (-1, 1):
            parts.append((side_wall, frame(0.0, side * side_y)))

        # Roof, along the whole body
        parts.append((self.roof(), frame(layout.body_front)))
        return parts

    def thermal_geometry(self) -> tuple[float, float, float]:
        """
        Areas for the heat balance of the trailer: outer area of the body, area of the roof and area of the windows
        of both sides, in m2.
        """
        section = self.layout.section
        contour = section.contour()
        perimeter = contour.length()
        roof_side = math.hypot(section.half_width - section.roof_half_width, section.roof_height - section.side_top)
        roof_area = self.length * 2 * (section.roof_half_width + roof_side)
        glazing = sum(
            abs(opening.area())
            for wall, _ in self.side_walls()
            if wall.name != "Vestibule side wall"
            for opening in wall.openings
        )
        return self.length * perimeter + 2 * contour.area(), roof_area, 2 * glazing

    # Door end, in its local frame: X from the pivot of the door end towards the middle of the car

    # Thickness of the floor plate over the vestibule, under the floor covering
    upper_floor_plate = 0.07

    @property
    def upper_floor_bottom(self) -> float:
        """Height of the bottom of the floor plate over the vestibule."""
        return self.layout.upper_floor - 0.02 - self.upper_floor_plate

    def door_end_local(self) -> dict[str, float]:
        """Positions of the door end in its local frame, the same for a door at the front or at the rear."""
        layout = self.layout
        body_end = layout.body_front if layout.door_end == "front" else layout.pivot_distance - layout.body_rear
        door_start = layout.end_zone_length + layout.door_offset
        return {
            "end wall": body_end + self.end_wall_thickness,
            "vestibule end": layout.end_zone_length + layout.vestibule_length,
            "door start": door_start,
            "door end": door_start + layout.door_width,
        }

    def underframe_top_line(self) -> list[tuple[float, float]]:
        """
        (x, z) points of the top of the end underframe at the door end, in its local frame: the information given
        to the staircase, whose first flight passes over the swan neck.
        """
        layout = self.layout
        top = layout.support_height + layout.end_underframe_depth
        knee = layout.end_zone_length - self.swan_neck_length
        return [
            (self.door_end_local()["end wall"], top),
            (knee - 0.15, top),
            (layout.end_zone_length, layout.sill_top + 0.15),
        ]

    def gangway_platform(self, start: float, half_width: float, landing=None) -> tuple[list, list]:
        """
        Platform of the gangway at an end on a Jacobs bogie, in the local frame of the end (X from its pivot towards
        the middle of the car), lowered under the upper floor: in front of the gangway, from the end wall, then a ramp
        or steps in the central corridor up to the upper floor at the end of the end zone. The sides of the end zone
        stay at the upper floor level.

        :param landing: optional (x start, x end, distance to the axis of its inner edge, side) of the exit of a
            staircase along a side wall, turning towards the axis next to the end wall: the floor between the axis
            and the staircase is lowered with the platform, from the end wall, and the floor between the end wall and
            the staircase.
        :return: the parts, and the (x1, x2, y1, y2) rectangles the upper floor must leave to them.
        """
        layout = self.layout
        drop = layout.platform_drop
        if drop < 1e-6:
            return [], []
        upper, platform = layout.upper_floor - 0.02, layout.platform_floor - 0.02
        plate = self.upper_floor_plate
        gangway, corridor = 0.5 * layout.gangway_width, 0.5 * layout.platform_corridor_width
        top = layout.end_zone_length
        foot = top - layout.platform_transition_length
        lowered = [(start, foot, -gangway, gangway)]
        if landing:
            x_turn, x_end, inner, side = landing
            for y1, y2, x2 in ((0.0, side * inner, x_end), (side * inner, side * half_width, x_turn)):
                if x2 - start > 1e-6:
                    lowered += subtract_rectangles((start, x2, min(y1, y2), max(y1, y2)), lowered)
        parts = []
        for x1, x2, y1, y2 in lowered:
            floor = FloorPlate(rectangle_points(x1, x2, y1, y2), platform, plate, name="Gangway platform")
            floor.color = ALUMINIUM
            parts.append((floor, d3d.OXYZ))
        if layout.platform_risers == 0:
            ramp = SideViewPlate(
                polygon([(foot, platform - plate), (top, upper - plate), (top, upper), (foot, platform)]),
                [],
                2 * corridor,
                fill_ratio=self.panel_fill_ratio,
                name="Gangway platform ramp",
            )
            parts.append((ramp, d3d.OXYZ))
        else:
            # Steps of equal risers, drawn as blocks from the underside of the platform
            rise = drop / layout.platform_risers
            going = layout.platform_transition_length / max(layout.platform_risers - 1, 1)
            for i in range(1, layout.platform_risers):
                step = WeldedBlock(
                    (foot + (i - 1) * going, -corridor, platform - plate),
                    (foot + i * going, corridor, platform + i * rise),
                    self.welded_fill_ratio,
                    density=ALUMINIUM_DENSITY,
                    name="Gangway platform step",
                )
                step.color = ALUMINIUM
                parts.append((step, d3d.OXYZ))
        return parts, lowered + [(foot, top, -corridor, corridor)]

    def door_end_upper_floor(self) -> list[tuple[Part, d3d.Frame3D]]:
        """
        Upper floor of the door end, in its local frame, from the end wall to the upper deck, over the bogie and the
        vestibule: plate drawn in top view, with notches along the side walls over the door heads, over the flight of
        the staircase (the stairwell) and over its landing at the door threshold level. The notches over the door
        heads and over the landing are closed by casings on the upper deck, high enough for the headroom under them: a
        lid, and walls inside the notches from the underside of the floor, but where the casing over the landing opens
        on the stairwell. The casings go on from the doors up to the partition of the upper deck, at the end of the
        vestibule. The platform of the gangway, at the end wall, and the exit of the staircase are
        lowered under the upper floor (see gangway_platform).
        """
        layout = self.layout
        local = self.door_end_local()
        half_width = layout.section.half_width - self.wall_thickness
        notch_y = half_width - layout.door_head_depth
        start, end = local["end wall"], local["vestibule end"]
        door_start = local["door start"] - 0.05
        door_top = layout.door_threshold + layout.door_height + 0.03
        casing_top = max(door_top + 0.05, layout.upper_floor + 0.3)
        # Casings by side (1 on the left-hand side): (x1, x2, inner y, bottom), and notches: (x1, x2, inner y)
        casings = {}
        wall, floor_bottom = layout.casing_wall, self.upper_floor_bottom
        # The casings go on from the doors up to the partition of the upper deck, at the end of the vestibule
        if door_top > floor_bottom:
            casings = {side: (door_start, end, notch_y, door_top) for side in (-1, 1)}
        notches = {side: [(door_start, end, notch_y)] for side in (-1, 1)}
        # Over the landing, the casing starts further over the width of the flight, for the headroom going down
        flight_casing = None
        if self.landing_casing:
            outline, bottom, flight_start = self.landing_casing
            side = 1 if sum(y for _, y in outline) > 0 else -1
            xs, ys = [x for x, _ in outline], [abs(y) for _, y in outline]
            casings[side] = (min(xs), max(max(xs), end), min(ys), max(bottom, door_top))
            notches[side].append((min(xs), max(max(xs), end), min(ys)))
            flight_casing = (side, flight_start)
        # X of the end of the stairwell and its inner edge, where the casing over the landing opens on it, and the
        # exit of the staircase at the end wall, lowered with the platform of the gangway
        stairwell_end, landing = None, None
        if self.stairwell:
            side = 1 if sum(y for _, y in self.stairwell) > 0 else -1
            xs, ys = [x for x, _ in self.stairwell], [abs(y) for _, y in self.stairwell]
            notches[side].append((min(xs), max(xs), min(ys)))
            stairwell_end = (side, max(xs), min(ys))
            if self.stair_exit:
                landing = (*self.stair_exit, side)
        parts, holes = self.gangway_platform(start, half_width, landing)
        for side in (-1, 1):
            for x1, x2, inner in notches[side]:
                holes.append((x1, x2, min(side * inner, side * half_width), max(side * inner, side * half_width)))
        # The upper floor around them, drawn as rectangular plates
        for x1, x2, y1, y2 in subtract_rectangles((start, end, -half_width, half_width), holes):
            plate = FloorPlate(
                rectangle_points(x1, x2, y1, y2),
                layout.upper_floor - 0.02,
                self.upper_floor_plate,
                name="Upper floor over the vestibule",
            )
            plate.color = ALUMINIUM
            parts.append((plate, d3d.OXYZ))
        for side, (x1, x2, inner, bottom) in casings.items():
            name = "Door head casing" if x1 == door_start else "Stair landing casing"
            # Lid, then walls inside the notch: along the upper deck, and at both ends
            lid_top = max(casing_top, bottom + 0.1)
            blocks = [(name, x1, x2, inner, half_width, bottom, lid_top)]
            if flight_casing and flight_casing[0] == side and stairwell_end:
                # Over the width of the flight, the lid starts further: the stairwell goes on up to the roof in front
                # of it, closed by partitions up to the roof along the flight and across it
                flight_start, band = flight_casing[1], stairwell_end[2]
                blocks = [
                    (name, x1, x2, inner, band, bottom, lid_top),
                    (name, flight_start, x2, band, half_width, bottom, lid_top),
                ]
                parts += self.stairwell_partitions(side, x1, flight_start, band, half_width, bottom)
            blocks.append((f"{name} wall", x1, x2, inner, inner + wall, floor_bottom, bottom))
            start_outer = half_width
            if stairwell_end and stairwell_end[0] == side and abs(stairwell_end[1] - x1) < 1e-6:
                start_outer = stairwell_end[2]
            for x_a, x_b, outer in ((x1, x1 + wall, start_outer), (x2 - wall, x2, half_width)):
                if outer - inner - wall > 1e-6:
                    blocks.append((f"{name} wall", x_a, x_b, inner + wall, outer, floor_bottom, bottom))
            for block_name, x_a, x_b, y_a, y_b, z_a, z_b in blocks:
                casing = WeldedBlock(
                    (x_a, min(side * y_a, side * y_b), z_a),
                    (x_b, max(side * y_a, side * y_b), z_b),
                    self.welded_fill_ratio,
                    density=ALUMINIUM_DENSITY,
                    name=block_name,
                )
                casing.color = ALUMINIUM
                parts.append((casing, d3d.OXYZ))
        return parts

    # Thickness of the partitions closing the stairwell up to the roof
    partition_thickness = 0.03
    # Partitions at the ends of the passenger spaces, and their glazed sliding doors
    saloon_partition_thickness = 0.04
    saloon_door_width = 0.8
    saloon_door_height = 1.85
    door_leaf_thickness = 0.02

    def glazed_leaf(self, y1: float, z1: float, y2: float, z2: float, name: str) -> SectionExtrusion:
        """Glazed door leaf, closed in its opening, drawn in the (Y, Z) plane and extruded along X."""
        leaf = SectionExtrusion(
            polygon([(y1, z1), (y2, z1), (y2, z2), (y1, z2)]), [], self.door_leaf_thickness, color=GLASS, name=name
        )
        leaf.alpha = GLASS_ALPHA
        return leaf

    def door_end_passage_center(self) -> float:
        """
        Y of the middle of the passage left on the upper floor between the casings over the doors at the door end, in
        the frame of the body: off the axis when the casing over the landing of the staircase is narrower.
        """
        layout = self.layout
        half_width = layout.section.half_width - self.wall_thickness
        notch = half_width - layout.door_head_depth
        if not self.landing_casing:
            return 0.0
        outline = self.landing_casing[0]
        side = 1 if sum(y for _, y in outline) > 0 else -1
        cover = min(abs(y) for _, y in outline)
        center = 0.5 * side * (cover - notch)
        # The door end is placed with a half turn when it is at the rear
        return center if layout.door_end == "front" else -center

    def saloon_partitions(self) -> list[tuple[Part, d3d.Frame3D]]:
        """
        Partitions at both ends of the duplex zone, closing the passenger spaces of the decks. On the upper deck, they
        separate the saloon from the platforms of the gangways and the staircase, with a glazed sliding door in the
        central aisle. On the lower deck, a partition with a door separates the saloon from the vestibule; at the other
        end, a bulkhead without door closes the technical space over the bogie, isolating the air conditioning (and
        the battery in the greffon) from the passengers.
        """
        layout = self.layout
        section = layout.section
        thickness = self.saloon_partition_thickness
        wall = section.half_width - self.wall_thickness
        upper, lower = layout.upper_floor, layout.lower_floor
        sole_bar_y, sill = section.bottom_half_width - 0.1, layout.sill_top
        # Upper deck: from the upper floor to the inner face of the roof
        ys = [wall - 2 * wall * i / 16 for i in range(17)]
        upper_outline = [(-wall, upper), (wall, upper)] + [(y, self.roof_inner_height(y) - 0.01) for y in ys]
        # Lower deck: from the lower floor, along the sole bars, to the structure of the upper floor, notched under
        # the belt rails
        rail_bottom, floor_bottom = upper - 0.2, upper - 0.09
        half_outline = [
            (sole_bar_y, lower),
            (section.half_width - 0.12, sill),
            (wall, sill),
            (wall, rail_bottom),
            (wall - 0.12, rail_bottom),
            (wall - 0.12, floor_bottom),
        ]
        lower_outline = half_outline + [(-y, z) for y, z in reversed(half_outline)]
        half_door = 0.5 * self.saloon_door_width
        lower_door = min(self.saloon_door_height, layout.lower_deck_ceiling - lower - 0.05)
        start, end = layout.duplex_zone
        vestibule = layout.vestibule
        parts = []
        for x, towards_saloon in ((start, 1), (end, -1)):
            x0 = x if towards_saloon > 0 else x - thickness
            leaf_x = x0 + 0.5 * (thickness - self.door_leaf_thickness)
            at_vestibule = min(abs(x - vestibule[0]), abs(x - vestibule[1])) < 1e-6
            # On the upper deck, at the door end, the door is in the middle of the passage between the casings
            center = self.door_end_passage_center() if at_vestibule else 0.0
            y1, y2 = center - half_door, center + half_door
            upper_door = min(self.saloon_door_height, min(self.roof_inner_height(y) for y in (y1, y2)) - upper - 0.05)
            door = rounded_rectangle(y1, upper, y2, upper + upper_door, 0.05)
            partition = SectionExtrusion(
                polygon(upper_outline), [door], thickness, fill_ratio=self.panel_fill_ratio, name="Upper deck partition"
            )
            parts.append((partition, frame(x0)))
            leaf = self.glazed_leaf(y1, upper, y2, upper + upper_door, "Upper deck door")
            parts.append((leaf, frame(leaf_x)))
            if at_vestibule:
                door = rounded_rectangle(-half_door, lower, half_door, lower + lower_door, 0.05)
                partition = SectionExtrusion(
                    polygon(lower_outline),
                    [door],
                    thickness,
                    fill_ratio=self.panel_fill_ratio,
                    name="Lower deck partition",
                )
                parts.append((partition, frame(x0)))
                leaf = self.glazed_leaf(-half_door, lower, half_door, lower + lower_door, "Lower deck door")
                parts.append((leaf, frame(leaf_x)))
            else:
                bulkhead = SectionExtrusion(
                    polygon(lower_outline),
                    [],
                    thickness,
                    fill_ratio=self.panel_fill_ratio,
                    name="Technical space bulkhead",
                )
                parts.append((bulkhead, frame(x0)))
        return parts

    def roof_inner_height(self, y: float) -> float:
        """Height of the inner face of the roof at a lateral position, its rounded corners left out."""
        section = self.layout.section
        outer = [
            (section.half_width, section.side_top),
            (section.roof_half_width, section.roof_height),
            (-section.roof_half_width, section.roof_height),
            (-section.half_width, section.side_top),
        ]
        inner = offset_polygon(outer, [self.wall_thickness, self.wall_thickness, self.wall_thickness, 0.0])
        (y1, z1), (y2, z2) = inner[0], inner[1]
        y = abs(y)
        if y <= y2:
            return z2
        return z2 + (z1 - z2) * (y - y2) / (y1 - y2)

    def stairwell_partitions(
        self, side: int, x1: float, x2: float, band: float, half_width: float, bottom: float
    ) -> list[tuple[Part, d3d.Frame3D]]:
        """
        Partitions closing the stairwell up to the roof where it goes on over the threshold landing, in the local
        frame of the door end, from the bottom of the casing over the landing: along the inner edge of the flight,
        from the foot of the flight to the casing, and across the width of the flight, in front of the casing.
        """
        thickness = self.partition_thickness
        clearance = 0.02
        top = self.roof_inner_height(band) - clearance
        along = SideViewPlate(
            polygon([(x1, bottom), (x2, bottom), (x2, top), (x1, top)]),
            [],
            thickness,
            fill_ratio=self.panel_fill_ratio,
            name="Stairwell partition",
        )
        y_along = side * (band + 0.5 * thickness)
        parts = [(along, d3d.Frame3D(d3d.Point3D(0, y_along, 0), d3d.X3D, d3d.Y3D, d3d.Z3D))]
        # Across the flight, its top following the inner face of the roof
        number = 8
        ys = [band + (half_width - band) * i / number for i in range(number + 1)]
        points = [(side * y, bottom) for y in (band, half_width)]
        points += [(side * y, self.roof_inner_height(y) - clearance) for y in reversed(ys)]
        if polygon_area(points) < 0:
            points.reverse()
        across = SectionExtrusion(
            polygon(points), [], thickness, fill_ratio=self.panel_fill_ratio, name="Stairwell partition"
        )
        across.color = ALUMINIUM
        parts.append((across, frame(x2 - thickness)))
        return parts

    def door_end_bulkhead(self) -> list[tuple[Part, d3d.Frame3D]]:
        """
        Bulkhead closing the technical space over the bogie at the door end from the vestibule, in the local frame of
        the door end: at the end of the end zone, from the end plate of the underframe up to the structure of the upper
        floor, from the side wall opposite the staircase up to the partition along its flight, which closes the rest.
        Over the side member of the swan neck, against the side wall, it starts higher.
        """
        if self.stair_partition_face is None or not self.stairwell:
            return []
        layout = self.layout
        wall = layout.section.half_width - self.wall_thickness
        side = 1 if sum(y for _, y in self.stairwell) > 0 else -1
        face = self.stair_partition_face
        sill, top = layout.sill_top, self.upper_floor_bottom
        member = 0.12
        # From the side of the staircase to the opposite side wall
        points = [
            (side * face, sill),
            (side * face, top),
            (-side * wall, top),
            (-side * wall, sill + 0.2),
            (-side * (wall - member), sill + 0.2),
            (-side * (wall - member), sill),
        ]
        if polygon_area(points) < 0:
            points.reverse()
        thickness = self.saloon_partition_thickness
        bulkhead = SectionExtrusion(
            polygon(points), [], thickness, fill_ratio=self.panel_fill_ratio, name="Technical space bulkhead"
        )
        return [(bulkhead, frame(layout.end_zone_length - thickness))]

    def sole_bar(self, length: float) -> SectionExtrusion:
        """Chamfered lower corner of the body, on the left-hand side, closed hollow extrusion."""
        layout = self.layout
        section = layout.section
        bottom = section.bottom
        inner_y = section.bottom_half_width - 0.1
        points = [
            (inner_y, bottom),
            (section.bottom_half_width, bottom),
            (section.half_width, section.chamfer_top),
            (section.half_width, layout.sill_top),
            (section.half_width - 0.12, layout.sill_top),
            (inner_y, bottom + 0.15),
        ]
        cavity = polygon(offset_polygon(points, 0.012))
        return SectionExtrusion(polygon(points), [cavity], length, name="Sole bar")

    def floor_panel(self, name: str, length: float, half_width: float, top: float) -> SectionExtrusion:
        """Double skin floor panel with a truss core, its top at the floor height (under the floor covering)."""
        depth = 0.07
        top = top - 0.02
        outer = polygon([(-half_width, top - depth), (half_width, top - depth), (half_width, top), (-half_width, top)])
        if self.level < DetailLevel.DETAILED:
            return SectionExtrusion(outer, [], length, name=name, fill_ratio=self.panel_fill_ratio)
        cavities = truss_core_cavities(-half_width + 0.02, half_width - 0.02, top - depth, top, 0.12, 0.003, 0.004)
        return SectionExtrusion(outer, cavities, length, name=name)

    def belt_rail(self, length: float) -> SectionExtrusion:
        """
        Side rail at the upper floor level, carrying the upper floor, on the left-hand side: fastened against the inner
        face of the side wall, behind the joint of its lower and upper panels.
        """
        layout = self.layout
        half_width = layout.section.half_width - self.wall_thickness
        top = layout.upper_floor + 0.05
        bottom = layout.upper_floor - 0.2
        points = [
            (half_width - 0.12, bottom + 0.06),
            (half_width - 0.06, bottom),
            (half_width, bottom),
            (half_width, top),
            (half_width - 0.06, top),
            (half_width - 0.06, layout.upper_floor - 0.02),
            (half_width - 0.12, layout.upper_floor - 0.02),
        ]
        # Closed box along the side wall, the ledge carrying the upper floor is open
        cavity = polygon(
            [
                (half_width - 0.05, bottom + 0.01),
                (half_width - 0.01, bottom + 0.01),
                (half_width - 0.01, top - 0.01),
                (half_width - 0.05, top - 0.01),
            ]
        )
        ledge_cavity = polygon(offset_polygon([points[0], points[1], points[5], points[6]], 0.008))
        return SectionExtrusion(polygon(points), [cavity, ledge_cavity], length, name="Belt rail")

    def end_underframe(self, name: str, body_end: float) -> list[tuple[Part, d3d.Frame3D]]:
        """
        Welded end underframe of the front end, resting on the bogie, from the end wall to the sole bars: two side
        members whose swan neck goes down to the sole bars, where the body sides become vertical, cross members (the
        bolster at the end wall, one in the middle, one at the knee of the swan neck), and a bottom sheet closing it
        from below. Drawn for the front end (the rear one is placed with a half turn).
        """
        layout = self.layout
        section = layout.section
        support = layout.support_height
        top = support + layout.end_underframe_depth
        x1 = layout.end_zone_length
        neck = self.swan_neck_length
        start = body_end + self.end_wall_thickness
        knee = x1 - neck
        member_width = 0.12
        inner_half_width = section.half_width - self.wall_thickness
        member_y = inner_half_width - 0.5 * member_width
        side_member = SideViewPlate(
            polygon(
                [
                    (start, support),
                    (knee, support),
                    (x1, layout.sill_top),
                    (x1, layout.sill_top + 0.15),
                    (knee - 0.15, top),
                    (start, top),
                ]
            ),
            [],
            member_width,
            color=WELDED_STEEL,
            fill_ratio=self.welded_fill_ratio * 2.5,
            name=f"{name} side member",
        )
        cross_half_width = inner_half_width - member_width
        cross_members = [
            WeldedBlock(
                (x_start, -cross_half_width, support),
                (x_end, cross_half_width, support + 0.25),
                self.welded_fill_ratio * 1.5,
                density=ALUMINIUM_DENSITY,
                name=f"{name} {label}",
            )
            for label, x_start, x_end in (
                ("bolster", start, start + 0.25),
                ("cross member", 0.5 * (start + knee) - 0.1, 0.5 * (start + knee) + 0.1),
                ("knee cross member", knee - 0.25, knee),
            )
        ]
        sheet = 0.006
        bottom_sheet = SideViewPlate(
            polygon(
                [
                    (start, support),
                    (knee, support),
                    (x1, layout.sill_top),
                    (x1, layout.sill_top + sheet),
                    (knee + 0.5 * sheet, support + sheet),
                    (start, support + sheet),
                ]
            ),
            [],
            2 * cross_half_width,
            color=WELDED_STEEL,
            name=f"{name} bottom sheet",
        )
        parts = [(side_member, frame(0, side * member_y)) for side in (-1, 1)]
        parts += [(member, d3d.OXYZ) for member in cross_members]
        parts.append((bottom_sheet, d3d.OXYZ))
        return parts

    def swan_neck_foot(self) -> SideViewPlate:
        """
        Flange continuing the swan neck under the lower floor, between the chamfered sole bars, from the end plate of
        the underframe. Drawn for the front end.
        """
        layout = self.layout
        section = layout.section
        x1 = layout.end_zone_length
        bottom = section.bottom
        points = [(x1, bottom), (x1 + 0.4, bottom), (x1 + 0.4, bottom + 0.03), (x1, bottom + 0.03)]
        width = 2 * (section.bottom_half_width - 0.1)
        return SideViewPlate(
            polygon(points), [], width, color=WELDED_STEEL, fill_ratio=self.welded_fill_ratio, name="Swan neck foot"
        )

    def underframe_end_plate(self) -> SectionExtrusion:
        """
        End plate of the underframe between the bogies, under the swan neck: it follows the chamfered lower part of
        the section up to the sill, closing the ends of the sole bars and of the space under the floors.
        """
        layout = self.layout
        section = layout.section
        points = [
            (section.bottom_half_width, section.bottom),
            (section.half_width, section.chamfer_top),
            (section.half_width, layout.sill_top),
            (-section.half_width, layout.sill_top),
            (-section.half_width, section.chamfer_top),
            (-section.bottom_half_width, section.bottom),
        ]
        return SectionExtrusion(
            polygon(points), [], self.end_plate_thickness, color=WELDED_STEEL, name="Underframe end plate"
        )

    def end_wall(self, name: str, gangway: tuple[float, float] | None) -> SectionExtrusion:
        """End wall, with the opening of the gangway, given as its (floor, height), at the upper deck level."""
        layout = self.layout
        openings = []
        if gangway:
            half_width = 0.5 * layout.gangway_width
            floor, height = gangway
            openings.append(rounded_rectangle(-half_width, floor, half_width, floor + height, GANGWAY_CORNER_RADIUS))
        return SectionExtrusion(
            layout.section.contour(layout.support_height),
            openings,
            self.end_wall_thickness,
            fill_ratio=self.panel_fill_ratio,
            name=name,
        )

    def articulation_bracket(self, body_end: float, upper: bool) -> Box:
        """
        Bracket reaching the pivot from the end wall, fixed on the bolster through it: upper half on the front end and
        lower half on the rear end.
        """
        layout = self.layout
        half_depth = 0.5 * layout.end_underframe_depth
        z_bottom = layout.support_height + (half_depth if upper else 0.0)
        half_width = 0.5 * (self.allocation.interfaces["Front support"].values["span"] + 0.3)
        bracket = WeldedBlock(
            (0.0, -half_width, z_bottom),
            (body_end, half_width, z_bottom + half_depth),
            self.welded_fill_ratio,
            name=f"{'Front' if upper else 'Rear'} articulation bracket",
        )
        return bracket

    def side_wall(self) -> SideViewPlate:
        """
        Side wall of the body, the same on both sides, in the frame of the body: the panels of the zones, designed
        separately for their windows and door, merged by a boolean union of their side views into a continuous skin.
        """
        panels = sorted(self.side_walls(), key=lambda panel: panel[1])
        contours = [wall.outer.translation(d3d.Vector2D(start, 0.0)) for wall, start in panels]
        outer, gaps = contours[0], []
        for contour in contours[1:]:
            merged = outer.union(contour)
            outer, gaps = merged[0], gaps + merged[1:]
        # The panels are adjacent: the union keeps their area, or they would not form one wall
        area = sum(abs(wall.outer.area()) for wall, _ in panels)
        if not math.isclose(abs(outer.area()) - sum(abs(gap.area()) for gap in gaps), area, rel_tol=1e-6):
            raise ValueError("The side wall panels do not merge into one wall")
        openings = gaps + [
            opening.translation(d3d.Vector2D(start, 0.0)) for wall, start in panels for opening in wall.openings
        ]
        return SideViewPlate(outer, openings, self.wall_thickness, fill_ratio=self.panel_fill_ratio, name="Side wall")

    def side_walls(self) -> list[tuple[SideViewPlate, float]]:
        """Side wall panels with their X start: end zones, vestibule, and duplex zone (lower and upper panels)."""
        layout = self.layout
        section = layout.section
        thickness = self.wall_thickness
        walls = []
        # End zones, over the bogies: a small window at the upper platform level. Their lower edge goes down along the
        # swan neck of the end underframe, as a skirt closing the side up to the sole bar
        support, sill, neck = layout.support_height, layout.sill_top, self.swan_neck_length
        for name, (start, end), swan_neck_at_end in zip(
            ("Front end side wall", "Rear end side wall"), self.end_zones(), (True, False)
        ):
            length = end - start
            if swan_neck_at_end:
                bottom = [(0, support), (length - neck, support), (length, sill)]
            else:
                bottom = [(0, sill), (neck, support), (length, support)]
            outer = polygon(bottom + [(length, section.side_top), (0, section.side_top)])
            window_x = 0.5 * length
            window = rounded_rectangle(
                window_x - 0.35, layout.upper_window[0], window_x + 0.35, layout.upper_window[1], 0.1
            )
            walls.append(
                (SideViewPlate(outer, [window], thickness, fill_ratio=self.panel_fill_ratio, name=name), start)
            )
        # Vestibule, with the door opening
        start, end = layout.vestibule
        length = end - start
        outer = polygon(
            [(0, layout.sill_top), (length, layout.sill_top), (length, section.side_top), (0, section.side_top)]
        )
        door_x = layout.door_center - start
        door = rounded_rectangle(
            door_x - 0.5 * layout.door_width,
            layout.door_threshold,
            door_x + 0.5 * layout.door_width,
            layout.door_threshold + layout.door_height,
            layout.door_corner_radius,
        )
        walls.append(
            (
                SideViewPlate(outer, [door], thickness, fill_ratio=self.panel_fill_ratio, name="Vestibule side wall"),
                start,
            )
        )
        # Duplex zone: lower and upper panels, joined at the upper floor level, behind the belt rail
        start, end = layout.duplex_zone
        length = end - start
        for name, bottom, top, (window_bottom, window_top) in (
            ("Lower side wall", layout.sill_top, layout.upper_floor, layout.lower_window),
            ("Upper side wall", layout.upper_floor, section.side_top, layout.upper_window),
        ):
            outer = polygon([(0, bottom), (length, bottom), (length, top), (0, top)])
            windows = []
            number_windows = int((length - 0.4) / layout.window_pitch)
            first = 0.5 * (length - (number_windows - 1) * layout.window_pitch)
            for i in range(number_windows):
                x = first + i * layout.window_pitch
                windows.append(
                    rounded_rectangle(
                        x - 0.5 * layout.window_width, window_bottom, x + 0.5 * layout.window_width, window_top, 0.12
                    )
                )
            walls.append((SideViewPlate(outer, windows, thickness, fill_ratio=self.panel_fill_ratio, name=name), start))
        return walls

    def roof(self) -> SectionExtrusion:
        """Roof extrusion: the part of the section above the side walls, with a constant thickness."""
        section = self.layout.section
        outer = [
            (section.half_width, section.side_top),
            (section.roof_half_width, section.roof_height),
            (-section.roof_half_width, section.roof_height),
            (-section.half_width, section.side_top),
        ]
        # The bottom edge (from the last point to the first one) stays on the top of the side walls
        inner = offset_polygon(outer, [self.wall_thickness, self.wall_thickness, self.wall_thickness, 0.0])
        points = outer + list(reversed(inner))
        radii = {
            1: section.roof_radius,
            2: section.roof_radius,
            5: section.roof_radius - self.wall_thickness,
            6: section.roof_radius - self.wall_thickness,
        }
        profile = ClosedRoundedLineSegments2D([d3d.Point2D(*point) for point in points], radii)
        return SectionExtrusion(
            profile, [], self.length, color=PAINT_WHITE, fill_ratio=self.panel_fill_ratio, name="Roof"
        )


# Power car


@dataclass
class PowerCarLayout:
    """
    Layout of a power car, allocated by the architecture. Lengths along X are from the tip of the nose.

    :param nose_length: length of the nose, lofted from the tip to the constant cross section.
    :param recess_end: X where the recessed flat roof ends: behind it, the roof follows the profile of the trainset.
    :param gangway: (floor, width, height) of the passage of the gangway to the end trailer, through the rear wall.
    :param nose_cover: (length, opening angle in degrees) of the cover of the tip of the nose, split in two halves
        hinged on the sides of the nose, hiding the coupler: closed at 0°.
    :param coupler_passage: (half width, bottom, top) of the passage of the coupler through the front bulkhead of the
        nose, behind the cover.
    """

    length: float
    nose_length: float
    cab_length: float
    cab_partition_thickness: float
    front_pivot: float
    pivot_distance: float
    section: BodySection
    support_height: float
    floor_height: float
    corridor_width: float
    # X range of the opening of the roof fairings around the pantograph
    pantograph_opening: tuple[float, float]
    recess_end: float
    gangway: tuple[float, float, float]
    nose_cover: tuple[float, float]
    coupler_passage: tuple[float, float, float]

    @property
    def rear_pivot(self) -> float:
        return self.front_pivot + self.pivot_distance


class PowerCarCarbody(SystemDesign, SubAssembly):
    """Steel power car body: nose and machine room, at the coarse level."""

    system_name = "Power car carbody"
    # Mass of the welded steel structure per meter, cab and nose included
    linear_mass = 1150.0
    # Rear end of the cab side windows, relative to the nose length
    cab_window_end = 0.92
    # Body fairings between the bogies: distance kept from the bogie pivots, height of their lower edge
    bogie_clearance = 2.15
    skirt_bottom = 0.4
    # Shell of the machine room, floors, and door of the cab partition
    wall_thickness = 0.05
    floor_thickness = 0.04
    cab_door_width = 0.7
    cab_door_height = 1.95
    # Front of the cab floor, relative to the nose length
    cab_floor_start = 0.4
    # Roof fairings: length of the ramps along the pantograph opening, and their height at the opening edge
    ramp_length = 0.8
    ramp_height_ratio = 0.15

    def __init__(
        self,
        layout: PowerCarLayout,
        gauge: LoadingGauge,
        gauge_reduction: float,
        allocation: SystemAllocation,
        level: DetailLevel,
        name: str = "Power car carbody",
    ):
        SubAssembly.__init__(self, name)
        SystemDesign.__init__(self, allocation, level)
        self.layout = layout
        self.gauge = gauge
        self.gauge_reduction = gauge_reduction

    def occupied_bounds(self):
        section = self.layout.section
        return (0.0, -section.half_width, section.bottom), (self.layout.length, section.half_width, section.roof_height)

    def mass(self) -> float:
        return self.linear_mass * self.layout.length

    def design_issues(self):
        margin = self.gauge.margin(self.layout.section.sampled_points(), self.gauge_reduction)
        if margin < 0:
            half_width = self.layout.section.half_width
            return [DesignIssue(self.system_name, "gauge", "half width", half_width, half_width + margin)]
        return []

    def children(self):
        layout = self.layout
        section = layout.section
        if self.level == DetailLevel.FUNCTIONAL:
            body = SectionExtrusion(section.contour(), [], layout.length, color=ALUMINIUM, name="Body section")
            body.alpha = 0.4
            return [(body, d3d.OXYZ)]
        # Shell of the machine room: the outline of the section around an inner contour, under the recessed flat roof
        # then, behind the recess, under the profile of the trainset, closed by the rear wall
        outline = section.outline(layout.support_height)
        recess_end = min(layout.recess_end, layout.length)
        machine_room = SectionExtrusion(
            outline,
            [self.machine_room_inner_contour()],
            recess_end - layout.nose_length,
            color=ALUMINIUM,
            name="Machine room body",
        )
        children = [(machine_room, frame(layout.nose_length))]
        if recess_end < layout.length:
            profile = section.contour(layout.support_height)
            outline = profile
            rear_body = SectionExtrusion(
                profile,
                [self.machine_room_inner_contour(recessed=False)],
                layout.length - recess_end,
                color=ALUMINIUM,
                name="Machine room rear body",
            )
            children.append((rear_body, frame(recess_end)))
        # The rear wall, with the opening of the gangway to the end trailer, closed by a door
        floor, width, height = layout.gangway
        passage = rounded_rectangle(-0.5 * width, floor, 0.5 * width, floor + height, GANGWAY_CORNER_RADIUS)
        rear_wall = SectionExtrusion(outline, [passage], self.wall_thickness, color=ALUMINIUM, name="Rear wall")
        shape = NoseShape(layout)
        windscreen = Windscreen(shape)
        # Door closing the passage, set in the rear wall
        door_x = layout.length - 0.5 * self.wall_thickness - 0.02
        children += [
            (part, compose(frame(door_x), placement))
            for part, placement in gangway_door(floor, width, height, "Gangway door")
        ]
        children += [
            (rear_wall, frame(layout.length - self.wall_thickness)),
            (windscreen, d3d.OXYZ),
            (self.cab_partition(shape), frame(layout.cab_length)),
            (self.cab_floor(shape), d3d.OXYZ),
            (self.machine_room_floor(), d3d.OXYZ),
        ]
        # Roof fairings over the recess, restoring the profile of the trainset, except around the pantograph
        children.extend(self.roof_fairings())
        # Body fairings on both sides: between the bogies, hiding the transformer under the body, and behind the
        # rear bogie, down to the end of the power car
        fairings = [
            (
                "Body fairing between the bogies",
                layout.front_pivot + self.bogie_clearance,
                layout.rear_pivot - self.bogie_clearance,
            ),
            ("Rear body fairing", layout.rear_pivot + self.bogie_clearance, layout.length),
        ]
        for name, start, end in fairings:
            skirt = SideViewPlate(
                rounded_rectangle(0.0, self.skirt_bottom, end - start, layout.support_height + 0.05, 0.15),
                [],
                0.02,
                fill_ratio=1.0,
                name=name,
            )
            for side in (-1, 1):
                children.append((skirt, frame(start, side * (section.half_width - 0.01))))
        # Cab side windows in the continuity of the windscreen, behind a pillar, on the straight lower edge
        last_station = windscreen.rear_station
        ratios = (last_station + windscreen.pillar / layout.nose_length, self.cab_window_end)
        bottom = windscreen.lower_edge_line(last_station)
        openings = windscreen.pane_outlines()
        for side, side_name in ((1, "Left"), (-1, "Right")):
            window = CabSideWindow(shape, ratios, bottom, 0.05, side, name=f"{side_name} cab window")
            children.append((window, d3d.OXYZ))
            openings.append(window.outline3d())
        # The skin of the nose, with the openings of the windows, open underneath over the first bogie. It starts
        # behind the cover of its tip, closed there by a bulkhead with the passage of the coupler
        bogie_well = (layout.front_pivot - self.bogie_clearance) / layout.nose_length
        cover_length, cover_angle = layout.nose_cover
        cover_end = cover_length / layout.nose_length
        half_width, bottom, top = layout.coupler_passage
        passage = rounded_rectangle(-half_width, bottom, half_width, top, 0.05)
        nose = Nose(shape, openings, bogie_well, start=cover_end, front_opening=passage)
        children.insert(0, (nose, d3d.OXYZ))
        children.append((NoseCover(shape, cover_end, cover_angle), d3d.OXYZ))
        return children

    def machine_room_roof_side(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """
        (y, z) points of the inner line of a sloping side of the roof of the machine room, under the recessed flat
        roof: from the top of the vertical body side to the inner face of the flat roof.
        """
        section = self.layout.section
        thickness = self.wall_thickness
        half_width = section.half_width - thickness
        top = section.recess_height - thickness
        slope = (section.half_width - section.roof_half_width) / (section.roof_height - section.side_top)
        top_half_width = section.half_width - (top - section.side_top) * slope - thickness
        return (half_width, section.side_top), (top_half_width, top)

    def machine_room_inner_contour(self, recessed: bool = True) -> ClosedRoundedLineSegments2D:
        """
        Inner contour of the shell of the machine room: the section offset inwards by the wall thickness, under the
        recessed flat roof, or under the profile of the trainset behind the recess.
        """
        section = self.layout.section
        thickness = self.wall_thickness
        if not recessed:
            bottom = self.layout.support_height
            points = offset_polygon(section.points(bottom), thickness)
            radii = {i: radius - thickness for i, radius in section.radii(bottom).items()}
            return ClosedRoundedLineSegments2D([d3d.Point2D(*point) for point in points], radii)
        (half_width, side_top), (top_half_width, top) = self.machine_room_roof_side()
        points = [
            (half_width, self.layout.support_height + thickness),
            (half_width, side_top),
            (top_half_width, top),
            (-top_half_width, top),
            (-half_width, side_top),
            (-half_width, self.layout.support_height + thickness),
        ]
        radius = section.roof_side_radius - thickness
        return ClosedRoundedLineSegments2D([d3d.Point2D(*point) for point in points], {1: radius, 4: radius})

    def cab_partition(self, shape: "NoseShape") -> SectionExtrusion:
        """
        Partition between the cab and the machine room, inside the nose, on the floor, with the door to the corridor
        of the machine room.
        """
        layout = self.layout
        points, radii = shape.section(layout.cab_length / layout.nose_length)
        floor = layout.floor_height
        # Section of the nose above the floor, inside the skin
        points = [(points[0][0], floor), *points[1:5], (points[5][0], floor)]
        inset = 0.02
        inner = offset_polygon(points, inset)
        outline = ClosedRoundedLineSegments2D(
            [d3d.Point2D(*point) for point in inner], {i: radius - inset for i, radius in radii.items()}
        )
        half_door = 0.5 * self.cab_door_width
        door = rounded_rectangle(-half_door, floor + 0.03, half_door, floor + self.cab_door_height, 0.08)
        return SectionExtrusion(outline, [door], layout.cab_partition_thickness, color=ALUMINIUM, name="Cab partition")

    def cab_floor(self, shape: "NoseShape") -> Part:
        """Floor of the cab, following the sides of the nose in top view, from the front of the cab to the partition."""
        layout = self.layout
        ratios = [
            self.cab_floor_start + i * (layout.cab_length / layout.nose_length - self.cab_floor_start) / 8
            for i in range(9)
        ]
        right = [(shape.x(ratio), shape.half_width(ratio) - 0.02) for ratio in ratios]
        points = right + [(x, -y) for x, y in reversed(right)]
        return FloorPlate(points, layout.floor_height, self.floor_thickness, name="Cab floor")

    def machine_room_floor(self) -> Part:
        """Floor of the machine room, from the partition to the rear wall, carrying the cabinets."""
        layout = self.layout
        start = layout.cab_length + layout.cab_partition_thickness
        end = layout.length - self.wall_thickness
        half_width = layout.section.half_width - self.wall_thickness
        points = [(start, -half_width), (end, -half_width), (end, half_width), (start, half_width)]
        return FloorPlate(points, layout.floor_height, self.floor_thickness, name="Machine room floor")

    def roof_fairings(self) -> list[tuple[Part, d3d.Frame3D]]:
        """
        Fairings closing the recessed roof with the profile of the trainset, from the nose to the end of the recess,
        except over the opening of the pantograph. Their ends along the opening slope down to the flat roof, so that
        the air flows over the pantograph well.
        """
        layout = self.layout
        section = layout.section
        fill = section.roof_fill()
        flat = section.recess_height
        low = [(y, flat + self.ramp_height_ratio * (z - flat)) for y, z in fill]
        opening_start, opening_end = layout.pantograph_opening
        ramp = self.ramp_length
        front = SectionExtrusion(
            polygon(fill), [], opening_start - ramp - layout.nose_length, name="Front roof fairing"
        )
        front_ramp = RoofRamp(fill, low, ramp, name="Front roof fairing ramp")
        rear_ramp = RoofRamp(low, fill, ramp, name="Rear roof fairing ramp")
        fairings = [
            (front, frame(layout.nose_length)),
            (front_ramp, frame(opening_start - ramp)),
            (rear_ramp, frame(opening_end)),
        ]
        rear_length = min(layout.recess_end, layout.length) - opening_end - ramp
        if rear_length > 1e-6:
            rear = SectionExtrusion(polygon(fill), [], rear_length, name="Rear roof fairing")
            fairings.append((rear, frame(opening_end + ramp)))
        return fairings


class RoofRamp(Part):
    """End of a roof fairing sloping towards the pantograph well, lofted between two sections along X."""

    color = ALUMINIUM

    def __init__(self, start_section, end_section, length: float, name: str = "Roof fairing ramp"):
        super().__init__(name)
        self.start_section = start_section
        self.end_section = end_section
        self.length = length

    def geometry(self):
        sections = [polygon(self.start_section), polygon(self.end_section)]
        frames = [station_frame(0.0), station_frame(self.length)]
        return Loft(sections, frames, name=self.name)


def rectangle_points(x1: float, x2: float, y1: float, y2: float) -> list[tuple[float, float]]:
    """Corners of a rectangle, counterclockwise."""
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


def subtract_rectangles(
    region: tuple[float, float, float, float], holes: list[tuple[float, float, float, float]]
) -> list[tuple[float, float, float, float]]:
    """
    (x1, x2, y1, y2) rectangles covering a rectangular region less some rectangular holes: the region is cut along
    the edges of the holes, the cells out of the holes are merged across Y, then the strips of the same width along X.
    """
    rx1, rx2, ry1, ry2 = region
    xs = sorted({rx1, rx2, *(x for x1, x2, _, _ in holes for x in (x1, x2) if rx1 < x < rx2)})
    ys = sorted({ry1, ry2, *(y for _, _, y1, y2 in holes for y in (y1, y2) if ry1 < y < ry2)})
    rectangles = []
    open_strips = {}
    for xa, xb in zip(xs, xs[1:]):
        xm = 0.5 * (xa + xb)
        strips = []
        for ya, yb in zip(ys, ys[1:]):
            ym = 0.5 * (ya + yb)
            if any(x1 <= xm <= x2 and y1 <= ym <= y2 for x1, x2, y1, y2 in holes):
                continue
            if strips and abs(strips[-1][1] - ya) < 1e-9:
                strips[-1] = (strips[-1][0], yb)
            else:
                strips.append((ya, yb))
        # Strips of the same width as on the previous cut go on, the others are closed
        next_strips = {}
        for strip in strips:
            next_strips[strip] = open_strips.pop(strip, xa)
        rectangles += [(x_start, xa, ya, yb) for (ya, yb), x_start in open_strips.items()]
        open_strips = next_strips
    rectangles += [(x_start, rx2, ya, yb) for (ya, yb), x_start in open_strips.items()]
    return rectangles


class FloorPlate(Part):
    """Floor plate drawn in top view, its top at the floor height."""

    color = (0.45, 0.46, 0.48)

    def __init__(self, points: list[tuple[float, float]], height: float, thickness: float, name: str = "Floor"):
        super().__init__(name)
        self.points = points
        self.height = height
        self.thickness = thickness

    def mass(self) -> float:
        return ALUMINIUM_DENSITY * TrailerCarbody.panel_fill_ratio * abs(polygon_area(self.points)) * self.thickness

    def geometry(self):
        sketch_frame = d3d.Frame3D(d3d.Point3D(0, 0, self.height - self.thickness), d3d.X3D, d3d.Y3D, d3d.Z3D)
        return ExtrudedProfile(sketch_frame, polygon(self.points), [], self.thickness, name=self.name)


class NoseShape:
    """
    Shape of the power car nose: cross sections of the machine room, narrowed and lowered towards the tip.

    The nose is designed by a profile along its length (width scale, bottom and top heights), from which the cross
    section at any station is derived: the nose, the windscreen and the cab side windows use the same stations.
    """

    # (relative position along the nose, width scale, bottom, top): the tip is low and narrow, the windscreen rises
    # over the cab, and the nose ends on the cross section of the machine room (None: bottom and top of this section)
    profile = [
        (0.0, 0.3, 0.55, 1.15),
        (0.12, 0.62, 0.45, 1.8),
        (0.35, 0.86, 0.42, 2.75),
        (0.65, 0.97, 0.45, 3.55),
        (1.0, 1.0, None, None),
    ]

    def __init__(self, layout: PowerCarLayout):
        self.layout = layout

    def station(self, ratio: float) -> tuple[float, float, float]:
        """Width scale, bottom and top at a relative position along the nose, interpolated in the profile."""
        section = self.layout.section
        profile = [
            (
                r,
                scale_y,
                self.layout.support_height if bottom is None else bottom,
                section.roof_height if top is None else top,
            )
            for r, scale_y, bottom, top in self.profile
        ]
        for (r1, *values1), (r2, *values2) in zip(profile, profile[1:]):
            if r1 <= ratio <= r2:
                t = (ratio - r1) / (r2 - r1)
                return tuple(v1 + t * (v2 - v1) for v1, v2 in zip(values1, values2))
        raise ValueError(f"{ratio} is out of the nose")

    def x(self, ratio: float) -> float:
        return ratio * self.layout.nose_length

    def section(self, ratio: float) -> tuple[list[tuple[float, float]], dict[int, float]]:
        """Corner points (vertical sides, sloped roof sides) and corner radii of the cross section at a station."""
        section = self.layout.section
        support = self.layout.support_height
        scale_y, bottom, top = self.station(ratio)
        scale_z = (top - bottom) / (section.roof_height - support)
        points = [(y * scale_y, bottom + (z - support) * scale_z) for y, z in section.points(support)]
        radii = {i: radius * min(scale_y, scale_z) for i, radius in section.radii(support).items()}
        return points, radii

    def side_top(self, ratio: float) -> float:
        """Height of the top of the vertical sides at a station."""
        points, _ = self.section(ratio)
        return points[1][1]

    def half_width(self, ratio: float) -> float:
        points, _ = self.section(ratio)
        return points[0][0]


def station_frame(x: float) -> d3d.Frame3D:
    """Frame of a cross section drawn in the (Y, Z) plane at a position along X."""
    return d3d.Frame3D(d3d.Point3D(x, 0, 0), d3d.Y3D, d3d.Z3D, d3d.X3D)


class Nose(Part):
    """
    Skin of the nose of the power car, a sheet lofted through its cross sections from the tip to the constant section,
    with the window openings.

    The sides and the roof of each section form a single smooth curve, so that the sides and the roof of the nose
    are a single B-spline face: the openings are cut in this face as holes of its contour in the parametric space of
    its surface, where the outlines of the windows are projected. The bottom of the nose and its tip close the skin.

    :param openings: outlines of the openings, as lists of 3D points close to the skin.
    """

    color = PAINT_WHITE
    stations = (0.0, 0.12, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.85, 1.0)
    # Points sampled along the sides and the roof of each section
    section_points = 41

    def __init__(
        self,
        shape: NoseShape,
        openings: list = None,
        bottom_end: float = 1.0,
        start: float = 0.0,
        front_opening: ClosedRoundedLineSegments2D = None,
        name: str = "Nose",
    ):
        super().__init__(name)
        self.shape = shape
        self.openings = openings or []
        # The bottom of the nose stops at the well of the first bogie, whose sides are the sides of the nose
        self.bottom_end = bottom_end
        # The skin can start behind the tip, when a cover closes the tip: its front face is then a bulkhead, with an
        # opening drawn in the (Y, Z) plane
        self.front_opening = front_opening
        self.stations = sorted(
            ratio for ratio in set(self.stations) | {round(bottom_end, 6), round(start, 6)} if ratio >= start - 1e-9
        )

    def sides_and_roof(self, ratio: float) -> list[tuple[float, float]]:
        """Points of a section from its bottom right corner, up the right side, over the roof, down the left side."""
        points, radii = self.shape.section(ratio)
        contour = ClosedRoundedLineSegments2D([d3d.Point2D(*point) for point in points], radii)
        curve = [(point.x, point.y) for point in contour.discretization_points(number_points=240)]
        # Counterclockwise from the bottom right corner: the bottom left corner ends the sides and the roof
        bottom_left = points[5]
        end = min(range(len(curve)), key=lambda i: math.dist(curve[i], bottom_left))
        curve = curve[:end] + [bottom_left]
        length = sum(math.dist(point1, point2) for point1, point2 in zip(curve, curve[1:]))
        return resample(curve, 0.0, length, self.section_points)

    @staticmethod
    def foot_point(surface, point: tuple[float, float, float]) -> d3d.Point2D:
        """
        Parametric coordinates of the point of the surface closest to a point near it: grid search, then Newton
        iterations. The outlines of the openings are on the glass, just off the skin, so the exact inversion of
        point3d_to_2d, which looks for a point on the surface, is not needed.
        """
        point = d3d.Point3D(*point)
        guess, _ = surface.point_inversion_grid_search(point, 5e-5)
        foot, _, _ = surface.point_inversion(guess, point, 1e-6)
        return d3d.Point2D(*foot)

    def geometry(self):
        upper_sections, bottom_sections = [], []
        for ratio in self.stations:
            x = self.shape.x(ratio)
            points = [d3d.Point3D(x, y, z) for y, z in self.sides_and_roof(ratio)]
            upper_sections.append(Wire3D([BSplineCurve3D.from_points_interpolation(points, 3)]))
            if ratio <= self.bottom_end:
                bottom_sections.append(Wire3D([LineSegment3D(points[-1], points[0])]))
        sides_and_roof = loft_faces(upper_sections, self.section_points)[0]
        bottom = loft_faces(bottom_sections)[0]
        surface = sides_and_roof.surface3d
        holes = [ClosedPolygon2D([self.foot_point(surface, point) for point in outline]) for outline in self.openings]
        sides_and_roof = BSplineFace3D(surface, Surface2D(sides_and_roof.surface2d.outer_contour, holes))
        tip_points, tip_radii = self.shape.section(self.stations[0])
        tip_contour = ClosedRoundedLineSegments2D([d3d.Point2D(*point) for point in tip_points], tip_radii)
        holes = [self.front_opening] if self.front_opening else []
        tip = PlaneFace3D(Plane3D(station_frame(self.shape.x(self.stations[0]))), Surface2D(tip_contour, holes))
        return OpenShell3D([tip, sides_and_roof, bottom], name=self.name)


class NoseCoverHalf(Nose):
    """
    Half of the cover of the tip of the nose, on one side of the vertical plane of symmetry: the skin of the nose
    lofted through its half sections, from the tip to the end of the cover, its bottom and its half tip.

    :param side: 1 for the half on the left-hand side (Y > 0), -1 on the right-hand side.
    """

    def __init__(self, shape: NoseShape, end: float, side: int, name: str = "Nose cover half"):
        super().__init__(shape, name=name)
        self.side = side
        self.stations = [ratio for ratio in Nose.stations if ratio < end - 1e-6] + [end]

    def half_section(self, ratio: float) -> list[tuple[float, float]]:
        """Points of the sides and roof of a section on the side of the half, from its bottom corner to the top."""
        points = self.sides_and_roof(ratio)
        middle = len(points) // 2
        return points[: middle + 1] if self.side > 0 else points[middle:][::-1]

    def geometry(self):
        upper_sections, bottom_sections = [], []
        for ratio in self.stations:
            x = self.shape.x(ratio)
            half = self.half_section(ratio)
            # The middle point is on the plane of symmetry
            half[-1] = (0.0, half[-1][1])
            points = [d3d.Point3D(x, y, z) for y, z in half]
            upper_sections.append(Wire3D([BSplineCurve3D.from_points_interpolation(points, 3)]))
            bottom_sections.append(Wire3D([LineSegment3D(d3d.Point3D(x, 0.0, half[0][1]), points[0])]))
        sides_and_roof = loft_faces(upper_sections, self.section_points)[0]
        bottom = loft_faces(bottom_sections)[0]
        tip_half = self.half_section(self.stations[0])
        tip_points = [(0.0, tip_half[0][1]), *tip_half[:-1], (0.0, tip_half[-1][1])]
        if self.side < 0:
            tip_points.reverse()
        tip = PlaneFace3D(Plane3D(station_frame(self.shape.x(self.stations[0]))), Surface2D(polygon(tip_points), []))
        return OpenShell3D([tip, sides_and_roof, bottom], name=self.name)


class NoseCover(SubAssembly):
    """
    Cover of the tip of the nose, hiding the coupler: two halves, each hinged on a vertical axis at its rear outer
    edge, swinging sideways to free the coupler.

    :param end: end of the cover, relative to the nose length.
    :param angle: opening angle of the halves, in degrees, 0 when closed.
    """

    def __init__(self, shape: NoseShape, end: float, angle: float = 0.0, name: str = "Nose cover"):
        super().__init__(name)
        self.shape = shape
        self.end = end
        self.angle = angle
        self.halves = {
            side: NoseCoverHalf(shape, end, side, name=f"{'Left' if side > 0 else 'Right'} nose cover")
            for side in (1, -1)
        }

    def hinge_frame(self, side: int) -> d3d.Frame3D:
        """Placement of a half, turned about its hinge: its front swings outwards."""
        hinge_x, hinge_y = self.shape.x(self.end), side * self.shape.half_width(self.end)
        angle = -side * math.radians(self.angle)
        cos, sin = math.cos(angle), math.sin(angle)
        origin = (hinge_x - (cos * hinge_x - sin * hinge_y), hinge_y - (sin * hinge_x + cos * hinge_y), 0.0)
        return d3d.Frame3D(d3d.Point3D(*origin), d3d.Vector3D(cos, sin, 0), d3d.Vector3D(-sin, cos, 0), d3d.Z3D)

    def children(self):
        return [(half, self.hinge_frame(side)) for side, half in self.halves.items()]


def resample(points: list[tuple[float, float]], start: float, end: float, number_points: int):
    """Points evenly spaced in arc length between two arc lengths of a polyline."""
    lengths = [0.0]
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        lengths.append(lengths[-1] + ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5)
    samples = []
    index = 0
    for i in range(number_points):
        length = start + (end - start) * i / (number_points - 1)
        while index < len(lengths) - 2 and lengths[index + 1] < length:
            index += 1
        t = (length - lengths[index]) / (lengths[index + 1] - lengths[index])
        (x1, y1), (x2, y2) = points[index], points[index + 1]
        samples.append((x1 + t * (x2 - x1), y1 + t * (y2 - y1)))
    return samples


def crossing_length(points: list[tuple[float, float]], condition) -> float:
    """Arc length of the first point of a polyline where a condition on the points becomes true (interpolated)."""
    length = 0.0
    for point1, point2 in zip(points, points[1:]):
        segment = ((point2[0] - point1[0]) ** 2 + (point2[1] - point1[1]) ** 2) ** 0.5
        if not condition(point1) and condition(point2):
            # Bisection on the segment
            low, high = 0.0, 1.0
            for _ in range(30):
                middle = 0.5 * (low + high)
                point = tuple(a + middle * (b - a) for a, b in zip(point1, point2))
                low, high = (low, middle) if condition(point) else (middle, high)
            return length + high * segment
        length += segment
    raise ValueError("The condition is never met on the polyline")


class WindscreenPane(Part):
    """Pane of the windscreen, lofted through its cross sections, given as polygons with the same number of points."""

    color = GLASS
    alpha = GLASS_ALPHA

    def __init__(self, sections: list[list[tuple[float, float]]], stations: list[float], name: str):
        super().__init__(name)
        self.sections = sections
        self.stations = stations

    def geometry(self):
        sections = [polygon(section) for section in self.sections]
        return Loft(sections, [station_frame(x) for x in self.stations], name=self.name)


class Windscreen(SubAssembly):
    """
    Windscreen of the cab in three panes, separated by pillars: a central pane on the sloping front of the nose, and
    two side panes wrapping the corners, down to a lower edge rising towards the cab. The panes are lofted through the
    stations of the nose, just outside its surface.

    :param lower_edge: heights of the lower edge of the side panes at the first and last stations, before rounding.
    :param corner_radius: radius rounding the rear lower corner of the side panes, in side view.
    :param central_width: share of the width of the nose covered by the central pane.
    :param pillar: width of the pillars between the panes.
    """

    main_stations = (0.3, 0.4, 0.5, 0.6)
    rear_station = 0.7
    # Angles of the stations along the rounded corner, from its start on the lower edge to the rear edge
    corner_angles = (0.0, 30.0, 55.0, 75.0, 90.0)

    def __init__(
        self,
        shape: NoseShape,
        lower_edge: tuple[float, float] = (2.15, 2.6),
        corner_radius: float = 0.3,
        central_width: float = 0.6,
        pillar: float = 0.14,
        thickness: float = 0.02,
        gap: float = 0.01,
        name: str = "Windscreen",
    ):
        super().__init__(name)
        self.shape = shape
        self.lower_edge = lower_edge
        self.corner_radius = corner_radius
        self.central_width = central_width
        self.pillar = pillar
        self.thickness = thickness
        self.gap = gap

    @property
    def corner_start(self) -> float:
        """X where the rounded corner starts on the lower edge."""
        return self.shape.x(self.rear_station) - self.corner_radius

    @property
    def stations(self) -> list[float]:
        """Stations of the panes: the main ones, then stations along the rounded corner, which follow its arc."""
        # Rounded, so that the last one is the rear station of the nose
        corner = [
            round(
                (self.corner_start + self.corner_radius * math.sin(math.radians(angle)))
                / self.shape.layout.nose_length,
                6,
            )
            for angle in self.corner_angles
        ]
        return [*self.main_stations, *corner]

    def lower_edge_line(self, ratio: float) -> float:
        """Height of the straight lower edge of the side panes, linear along the nose."""
        first, last = self.main_stations[0], self.rear_station
        front, rear = self.lower_edge
        return front + (rear - front) * (ratio - first) / (last - first)

    def lower_edge_height(self, ratio: float) -> float:
        """Height of the lower edge of the side panes, rising along the rounded corner up to the rear edge."""
        distance = max(0.0, self.shape.x(ratio) - self.corner_start)
        radius = self.corner_radius
        return self.lower_edge_line(ratio) + radius - math.sqrt(max(0.0, radius**2 - distance**2))

    def pane_sections(self, ratio: float, number_points: int = 10) -> list[list[tuple[float, float]]]:
        """Cross sections of the right, central and left panes at a station."""
        points, radii = self.shape.section(ratio)
        # Inner face of the glass: the nose section offset outwards by the gap, sampled counterclockwise from its
        # bottom right corner: up the right side, over the top, down the left side
        offset = offset_polygon(points, -self.gap)
        contour = ClosedRoundedLineSegments2D(
            [d3d.Point2D(*point) for point in offset], {i: radius + self.gap for i, radius in radii.items()}
        )
        curve = [(point.x, point.y) for point in contour.discretization_points(number_points=600)]
        cut = self.lower_edge_height(ratio)
        central_half_width = self.central_width * self.shape.half_width(ratio)
        start = crossing_length(curve, lambda point: point[1] >= cut)
        right_pillar = crossing_length(curve, lambda point: point[0] <= central_half_width)
        left_pillar = crossing_length(curve, lambda point: point[0] <= -central_half_width)
        end = crossing_length(curve, lambda point: point[0] < 0 and point[1] < cut)
        half_pillar = 0.5 * self.pillar
        ranges = [
            (start, right_pillar - half_pillar),
            (right_pillar + half_pillar, left_pillar - half_pillar),
            (left_pillar + half_pillar, end),
        ]
        sections = []
        for range_start, range_end in ranges:
            inner = resample(curve, range_start, range_end, number_points)
            # Outer face: the inner face moved along the outward normals of the polyline
            outer = []
            for i, (x, y) in enumerate(inner):
                (x1, y1), (x2, y2) = inner[max(i - 1, 0)], inner[min(i + 1, len(inner) - 1)]
                length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
                outer.append((x + self.thickness * (y2 - y1) / length, y - self.thickness * (x2 - x1) / length))
            sections.append(inner + outer[::-1])
        return sections

    def pane_outlines(self, number_points: int = 6) -> list[list[tuple[float, float, float]]]:
        """Outlines of the panes on the inner face of the glass, as 3D points: the openings of the skin."""
        stations = [self.pane_sections(ratio, number_points) for ratio in self.stations]
        xs = [self.shape.x(ratio) for ratio in self.stations]
        outlines = []
        for i in range(3):
            # Inner face of the glass at each station: the first points of the section of the pane
            inner = [[(x, y, z) for y, z in sections[i][:number_points]] for x, sections in zip(xs, stations)]
            outline = [points[0] for points in inner] + inner[-1][1:]
            outline += [points[-1] for points in reversed(inner[:-1])] + inner[0][-2:0:-1]
            outlines.append(outline)
        return outlines

    def children(self):
        stations = [self.pane_sections(ratio) for ratio in self.stations]
        xs = [self.shape.x(ratio) for ratio in self.stations]
        names = ("Right windscreen pane", "Central windscreen pane", "Left windscreen pane")
        return [
            (WindscreenPane([sections[i] for sections in stations], xs, name=name), d3d.OXYZ)
            for i, name in enumerate(names)
        ]


class CabSideWindow(Part):
    """
    Side window of the cab, a glass plate in the opening of the skin, flush with it, following the side of the nose,
    which narrows towards the tip. It continues
    the windscreen: its lower edge is level with the lower edge of the side pane, and its top edge follows the top of
    the vertical side of the nose.
    """

    color = GLASS
    alpha = GLASS_ALPHA

    def __init__(
        self,
        shape: NoseShape,
        ratios: tuple[float, float],
        bottom: float,
        top_margin: float,
        side: int,
        name: str = "Cab side window",
    ):
        super().__init__(name)
        self.shape = shape
        self.ratios = ratios
        self.bottom = bottom
        self.top_margin = top_margin
        self.side = side

    def plane(self) -> tuple[d3d.Frame3D, ClosedRoundedLineSegments2D]:
        """Frame of the plane of the window, along the side of the nose, and the outline of the window in it."""
        start, end = (
            d3d.Point3D(self.shape.x(ratio), self.side * (self.shape.half_width(ratio) - 0.01), 0.0)
            for ratio in self.ratios
        )
        u = (end - start).unit_vector()
        sketch_frame = d3d.Frame3D(start, u, d3d.Z3D, u.cross(d3d.Z3D))
        length = start.point_distance(end)
        top_front, top_rear = (self.shape.side_top(ratio) - self.top_margin for ratio in self.ratios)
        points = [(0.0, self.bottom), (length, self.bottom), (length, top_rear), (0.0, top_front)]
        outline = ClosedRoundedLineSegments2D([d3d.Point2D(*point) for point in points], {i: 0.06 for i in range(4)})
        return sketch_frame, outline

    def outline3d(self, number_points: int = 16) -> list[tuple[float, float, float]]:
        """Outline of the window as 3D points: the opening of the skin."""
        sketch_frame, outline = self.plane()
        points = outline.discretization_points(number_points=number_points)
        return [tuple(sketch_frame.origin + point.x * sketch_frame.u + point.y * sketch_frame.v) for point in points]

    def geometry(self):
        sketch_frame, outline = self.plane()
        return ExtrudedProfile(sketch_frame, outline, [], 0.02, symmetric=True, name=self.name)
