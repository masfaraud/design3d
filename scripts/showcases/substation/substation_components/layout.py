"""
Layout of the substation on its plot.

The bays stand side by side along a single set of busbars: the line bays on one side, towards the incoming lines,
and the transformer bays on the other side, the transformers at their ends. The layout is decided in four steps:

1. Shared architecture: the busbars run straight through all the bays, which must share their phase spacing, their
   width, and the spacing and height of the busbars. The line and transformer bays are designed by iterations on
   their own clearances, then the shared parameters take the largest of their values and the bays are designed
   again, until no shared parameter changes.
2. Order of the bays: all the orders of the bays along the busbars are compared by their cost. Two transformers
   closer than the fire separation of IEC 61936-1 (from their volume of oil) need a firewall between them, two
   terminal towers closer than their crossarms allow are staggered along the lines, and the MV cables run from the
   transformers to the MV building, behind them.
3. Site works: the road for the handling of the transformers runs behind them, the MV building stands behind the
   road, the cable trenches link the transformers and the bays to the building.
4. Placement on the plot: the layout is turned and moved over the plot to keep the live parts in the area for the
   live parts (the plot shrunk by the clearance C to the fence), the pits, the building and the road inside the plot,
   with the largest margin. When the site gives the real overhead lines arriving at the substation, there is a line
   bay for each of them, their terminal towers stand at the places of the real ones, and the placement brings the
   gantries in front of them: the slack spans must be between 8 and 200 m long, and deviate at most by the angle their gantries take
   from the axis of their bays (45 degrees by default), the line bays taking the lines in their order across the layout. Without real
   lines, the incoming lines go towards any side of the plot, the towers on the axis of their bays and outside the
   plot. The road then goes on to the fence, where the gate is.

The layout frame has its x axis across the busbars, towards the lines, the busbar of L1 at x = 0, and its y axis
along the busbars, centered on the bays. All the lengths are in meters.
"""

import itertools
import math
from dataclasses import dataclass, replace

import numpy as np

import design3d as d3d
import design3d.primitives3d as p3d
import design3d.wires as d3dw
from design3d.core import Assembly
from substation_components.bay import BayParameters, BayRequirements, LineBay, TransformerBay
from substation_components.checks import Constraint
from substation_components.overhead_line import OverheadLineRequirements, OverheadLineTermination
from substation_components.site import Site
from substation_components.switchgear import box
from substation_components.transformer import CONCRETE_COLOR, TransformerDesign

ASPHALT_COLOR = (0.25, 0.25, 0.27)
BUILDING_COLOR = (0.85, 0.80, 0.68)
ROOF_COLOR = (0.45, 0.30, 0.25)
FENCE_COLOR = (0.55, 0.60, 0.55)
TRENCH_COLOR = (0.60, 0.60, 0.58)


def sampled_outline(corners: list[d3d.Point2D], step: float = 2.0) -> list[d3d.Point2D]:
    """
    Corners of a closed outline and points along its sides every step at most: on a concave plot, a rectangle may
    have its corners inside the plot and a side crossing a notch of the fence.
    """
    points = []
    for start, end in zip(corners, corners[1:] + corners[:1]):
        number = max(1, math.ceil(start.point_distance(end) / step))
        points.extend(start + (end - start) * (index / number) for index in range(number))
    return points


def fire_separation(oil_volume: float) -> float:
    """Minimum distance between outdoor transformers without a firewall (IEC 61936-1, by volume of oil)."""
    liters = oil_volume * 1e3
    for limit, distance in ((2000.0, 3.0), (20000.0, 5.0), (45000.0, 10.0)):
        if liters < limit:
            return distance
    return 15.0


@dataclass
class LayoutSpecification:
    """
    Specification and costs of the layout.

    :param number_lines: number of incoming lines.
    :param number_transformers: number of HV/MV transformers.
    :param mv_feeders: number of MV feeders of the MV switchboard.
    :param road_width: width of the road for the handling of the transformers.
    :param firewall_cost: cost of a firewall between transformers.
    :param mv_cable_cost: cost of the MV cables of a transformer, per meter of trench (two cables per phase).
    :param tower_stagger_cost: cost of staggering a terminal tower further along its line.
    :param tower_stagger: distance of the staggering of a terminal tower.
    :param mv_cell_width: width of an MV switchgear cell.
    :param control_room_length: length of the control room, at an end of the MV building.
    :param building_depth: depth of the MV building.
    :param building_height: height of the MV building.
    """

    number_lines: int = 2
    number_transformers: int = 2
    mv_feeders: int = 12
    road_width: float = 4.0
    firewall_cost: float = 40e3
    mv_cable_cost: float = 900.0
    tower_stagger_cost: float = 15e3
    tower_stagger: float = 15.0
    mv_cell_width: float = 0.75
    control_room_length: float = 5.0
    building_depth: float = 6.5
    building_height: float = 4.0

    @property
    def mv_cells(self) -> int:
        """Feeders, transformer incomers, bus coupler, auxiliary transformer and capacitor bank."""
        return self.mv_feeders + self.number_transformers + 3


@dataclass
class OrderEvaluation:
    """Cost of an order of the bays along the busbars."""

    order: tuple[str, ...]
    firewalls: list[tuple[int, int]]
    staggered_lines: list[int]
    mv_cable_length: float
    cost: float

    def __str__(self):
        return (
            f"{''.join(self.order)}: {len(self.firewalls)} firewalls, {len(self.staggered_lines)} staggered towers, "
            f"{self.mv_cable_length:.0f} m of MV trenches, cost {self.cost / 1e3:.0f} k€"
        )


@dataclass
class Rectangle:
    """Axis aligned rectangle of the layout frame, with a height for its 3D model."""

    name: str
    xmin: float
    xmax: float
    ymin: float
    ymax: float

    def corners(self) -> list[d3d.Point2D]:
        return [
            d3d.Point2D(self.xmin, self.ymin),
            d3d.Point2D(self.xmax, self.ymin),
            d3d.Point2D(self.xmax, self.ymax),
            d3d.Point2D(self.xmin, self.ymax),
        ]


class SubstationLayout:
    """
    Layout of the substation, from the requirements of its bays to their placement on the plot.

    :param specification: specification and costs of the layout.
    :param line_requirements: requirements of the line bays.
    :param transformer_requirements: requirements of the transformer bays.
    :param transformer: design of the transformers.
    :param line_overhead_requirements: requirements of the incoming overhead lines.
    :param site: plot of the substation.
    :param boundary_clearance: clearance C of the live parts to the fence.
    """

    def __init__(
        self,
        specification: LayoutSpecification,
        line_requirements: BayRequirements,
        transformer_requirements: BayRequirements,
        transformer: TransformerDesign,
        overhead_requirements: OverheadLineRequirements,
        site: Site,
        boundary_clearance: float,
    ):
        self.specification = specification
        self.line_requirements = line_requirements
        self.transformer_requirements = transformer_requirements
        self.transformer = transformer
        self.overhead_requirements = overhead_requirements
        self.site = site
        self.live_area = site.polygon.offset(-boundary_clearance)
        # One line bay per real overhead line arriving at the substation, when the site gives them
        self.arrivals = list(site.lines)
        if self.arrivals:
            self.specification = replace(specification, number_lines=len(self.arrivals))
        # Variants of the layout, from the most comfortable one, tried until one fits on the plot
        self.failed_variants = []
        for variant, building_beside, apparatus_gap in self.VARIANTS:
            self.building_beside = building_beside
            self.apparatus_gap = apparatus_gap
            try:
                self._shared_architecture()
                self._choose_order()
                self._build()
                if self.arrivals:
                    self._place_on_arrivals()
                    self._build_lines()
                else:
                    self._place()
            except ValueError as error:
                self.failed_variants.append(f"{variant}: {error}")
                continue
            self.variant = variant
            break
        else:
            raise ValueError("No variant of the layout fits on the plot:\n" + "\n".join(self.failed_variants))
        self._site_works()

    # Variants of the layout: name, MV building beside the bays, gap between the apparatuses for their maintenance
    VARIANTS = (
        ("standard", False, 1.5),
        ("MV building beside the bays", True, 1.5),
        ("compact: MV building beside the bays, 1 m between the apparatuses", True, 1.0),
    )

    # 1. Shared architecture
    def _shared_architecture(self, maximum_iterations: int = 10):
        self.architecture_iterations = []
        line_parameters = transformer_parameters = replace(
            BayParameters.initial(self.line_requirements.insulation_level), apparatus_gap=self.apparatus_gap
        )
        for _ in range(maximum_iterations):
            line_bay = LineBay(self.line_requirements, line_parameters)
            transformer_bay = TransformerBay(
                self.transformer_requirements, self.transformer, transformer_parameters, busbar_order=(2, 1, 0)
            )
            shared = {
                name: max(getattr(line_bay.parameters, name), getattr(transformer_bay.parameters, name))
                for name in BayParameters.SHARED
            }
            changed = [
                f"{bay.name} {name} {getattr(bay.parameters, name):.2f} -> {value:.2f} m"
                for bay in (line_bay, transformer_bay)
                for name, value in shared.items()
                if not math.isclose(getattr(bay.parameters, name), value)
            ]
            self.architecture_iterations.append(
                f"line bay in {len(line_bay.iterations)} and transformer bay in {len(transformer_bay.iterations)} "
                "iterations" + (": " + ", ".join(changed) if changed else ", shared parameters agreed")
            )
            if not changed:
                break
            line_parameters = replace(line_bay.parameters, **shared)
            transformer_parameters = replace(transformer_bay.parameters, **shared)
        else:
            raise ValueError("The bays do not agree on their shared parameters")
        self.line_parameters = line_bay.parameters
        self.transformer_parameters = transformer_bay.parameters
        self.reference_line_bay = line_bay
        self.reference_transformer_bay = transformer_bay
        self.width = line_bay.parameters.width
        self.busbar_spacing = line_bay.parameters.busbar_spacing
        # A terminal tower designed for the reference line bay gives the room the towers need across the lines
        reference_line = OverheadLineTermination(self.overhead_requirements, line_bay, line_bay.insulator)
        tower = reference_line.tower
        self.tower_half_width = max(
            tower.parameters.arm_reach + self.line_requirements.insulation_level.phase_to_earth, 0.5 * tower.base_width
        )

    # 2. Order of the bays
    def slot_position(self, index: int, number_slots: int) -> float:
        return (index - 0.5 * (number_slots - 1)) * self.width

    def evaluate(self, order: tuple[str, ...]) -> OrderEvaluation:
        specification = self.specification
        transformer = self.transformer
        number_slots = len(order)
        transformer_slots = [index for index, kind in enumerate(order) if kind == "T"]
        line_slots = [index for index, kind in enumerate(order) if kind == "L"]
        separation = fire_separation(transformer.oil_volume)
        firewalls = [
            (slot1, slot2)
            for slot1, slot2 in itertools.combinations(transformer_slots, 2)
            if abs(slot2 - slot1) * self.width - transformer.tank_length < separation
            and all(order[index] == "L" for index in range(slot1 + 1, slot2))
        ]
        staggered = []
        # The real terminal towers stand where they are: they are not staggered
        for previous, slot in zip(line_slots[:-1], line_slots[1:]) if not self.arrivals else []:
            if (slot - previous) * self.width < 2.0 * self.tower_half_width and previous not in staggered:
                staggered.append(slot)
        # MV cables: from each transformer, across the road to the building centered on the transformers
        mean_y = sum(self.slot_position(slot, number_slots) for slot in transformer_slots) / len(transformer_slots)
        depth = self.specification.road_width + 2.0 + 0.5 * self.transformer.footprint_width
        cable_length = sum(depth + abs(self.slot_position(slot, number_slots) - mean_y) for slot in transformer_slots)
        cost = (
            len(firewalls) * specification.firewall_cost
            + len(staggered) * specification.tower_stagger_cost
            + cable_length * specification.mv_cable_cost
        )
        return OrderEvaluation(order, firewalls, staggered, cable_length, cost)

    def _choose_order(self):
        kinds = ["L"] * self.specification.number_lines + ["T"] * self.specification.number_transformers
        orders = sorted(set(itertools.permutations(kinds)))
        self.evaluations = sorted((self.evaluate(order) for order in orders), key=lambda evaluation: evaluation.cost)
        self.chosen = self.evaluations[0]

    # Layout frame
    def bay_frame(self, index: int) -> d3d.Frame3D:
        y = self.slot_position(index, len(self.chosen.order))
        if self.chosen.order[index] == "L":
            return d3d.Frame3D(d3d.Point3D(0.0, y, 0.0), d3d.X3D, d3d.Y3D, d3d.Z3D)
        # Transformer bays are turned by 180 degrees, their busbars taken in the reverse order
        return d3d.Frame3D(d3d.Point3D(-2.0 * self.busbar_spacing, y, 0.0), -d3d.X3D, -d3d.Y3D, d3d.Z3D)

    def _build(self):
        """Bays with their final parameters, sharing the busbar posts at their common boundaries."""
        order = self.chosen.order
        self.bays, self.frames, self.overhead_lines = [], [], []
        for index, kind in enumerate(order):
            last = index == len(order) - 1
            # The post on the low side along y of the layout, and on the high side for the last bay; a turned bay
            # has its sides swapped
            low, high = (-1.0, 1.0) if kind == "L" else (1.0, -1.0)
            sides = (low, high) if last else (low,)
            if kind == "L":
                number = sum(1 for kind_ in order[: index + 1] if kind_ == "L")
                bay = LineBay(
                    self.line_requirements, self.line_parameters, busbar_post_sides=sides, name=f"Line bay {number}"
                )
                # With real lines, the terminal towers are designed once the layout is placed
                if not self.arrivals:
                    requirements = self.overhead_requirements
                    if index in self.chosen.staggered_lines:
                        requirements = replace(
                            requirements, slack_span=requirements.slack_span + self.specification.tower_stagger
                        )
                    self.overhead_lines.append((index, OverheadLineTermination(requirements, bay, bay.insulator)))
            else:
                number = sum(1 for kind_ in order[: index + 1] if kind_ == "T")
                bay = TransformerBay(
                    self.transformer_requirements,
                    self.transformer,
                    self.transformer_parameters,
                    busbar_order=(2, 1, 0),
                    busbar_post_sides=sides,
                    name=f"Transformer bay {number}",
                )
            self.bays.append(bay)
            self.frames.append(self.bay_frame(index))
        # Transformers and their pits in the layout frame
        self.transformer_slots = [index for index, kind in enumerate(order) if kind == "T"]
        self.pits = []
        self.transformer_frames = []
        for index in self.transformer_slots:
            bay = self.bays[index]
            frame = self.frames[index]
            transformer_frame = self._compose(frame, bay.transformer_frame)
            self.transformer_frames.append(transformer_frame)
            center = transformer_frame.origin
            transformer = self.transformer
            # The pit is turned with the transformer: its length along y of the layout
            self.pits.append(
                Rectangle(
                    f"Retention pit {bay.name}",
                    center.x - 0.5 * transformer.pit_width,
                    center.x + 0.5 * transformer.pit_width,
                    center.y - 0.5 * transformer.pit_length,
                    center.y + 0.5 * transformer.pit_length,
                )
            )
        self._firewalls()
        self._building()

    @staticmethod
    def _compose(outer: d3d.Frame3D, inner: d3d.Frame3D) -> d3d.Frame3D:
        """Frame of the inner frame, given in the outer one, in the frame of the outer one."""
        origin = outer.local_to_global_coordinates(inner.origin)
        return d3d.Frame3D(
            origin,
            outer.local_to_global_coordinates(inner.origin + inner.u) - origin,
            outer.local_to_global_coordinates(inner.origin + inner.v) - origin,
            outer.local_to_global_coordinates(inner.origin + inner.w) - origin,
        )

    def _firewalls(self):
        """Firewalls midway between the transformers too close, as high as the conservators and 1 m longer."""
        transformer = self.transformer
        self.firewall_height = transformer.conservator_axis.z + 0.5 * transformer.conservator_diameter + 0.5
        self.firewalls = []
        for slot1, slot2 in self.chosen.firewalls:
            pit1 = self.pits[self.transformer_slots.index(slot1)]
            pit2 = self.pits[self.transformer_slots.index(slot2)]
            y = 0.25 * (pit1.ymin + pit1.ymax + pit2.ymin + pit2.ymax)
            x = 0.5 * (pit1.xmin + pit1.xmax)
            half = 0.5 * transformer.footprint_width + 1.0
            self.firewalls.append(Rectangle(f"Firewall {slot1}-{slot2}", x - half, x + half, y - 0.15, y + 0.15))

    def _building(self):
        """
        MV building behind the road, centered on the transformers, or beside the transformer bays, at the end of
        the bays nearest to the transformers, its length along the bays, for a short plot.
        """
        specification = self.specification
        road_axis = min(pit.xmin for pit in self.pits) - 1.0 - 0.5 * specification.road_width
        self.road_axis = road_axis
        road_edge = road_axis - 0.5 * specification.road_width
        number_slots = len(self.chosen.order)
        half_span = 0.5 * number_slots * self.width
        mean_y = sum(0.5 * (pit.ymin + pit.ymax) for pit in self.pits) / len(self.pits)
        length = specification.mv_cells * specification.mv_cell_width + 2.0 + specification.control_room_length
        x_control = -2.0 * self.busbar_spacing - 1.0
        self.trenches = []
        if not self.building_beside:
            front = road_edge - 1.0
            self.building = Rectangle(
                "MV building", front - specification.building_depth, front, mean_y - 0.5 * length, mean_y + 0.5 * length
            )
            self.road_extent = (-half_span, half_span)
            # MV trenches: from the MV side of each transformer straight to the building, then along its front
            for frame in self.transformer_frames:
                mv_side = frame.local_to_global_coordinates(d3d.Point3D(0.0, 0.5 * self.transformer.tank_width, 0.0))
                end_y = min(max(mv_side.y, self.building.ymin + 1.0), self.building.ymax - 1.0)
                self.trenches.append(
                    [
                        d3d.Point2D(mv_side.x, mv_side.y),
                        d3d.Point2D(front + 0.5, mv_side.y),
                        d3d.Point2D(front + 0.5, end_y),
                    ]
                )
            control_start = d3d.Point2D(front, 0.5 * (self.building.ymin + self.building.ymax))
            self.building_side = 0.0
        else:
            side = 1.0 if mean_y >= 0.0 else -1.0
            wall = side * (half_span + 1.0)
            self.building = Rectangle(
                "MV building",
                road_edge,
                road_edge + length,
                min(wall, wall + side * specification.building_depth),
                max(wall, wall + side * specification.building_depth),
            )
            self.road_extent = (-half_span, half_span)
            self.building_side = side
            # MV trenches: from the MV side of each transformer along the road to the building
            for frame in self.transformer_frames:
                mv_side = frame.local_to_global_coordinates(d3d.Point3D(0.0, 0.5 * self.transformer.tank_width, 0.0))
                self.trenches.append(
                    [
                        d3d.Point2D(mv_side.x, mv_side.y),
                        d3d.Point2D(mv_side.x - 0.8, mv_side.y),
                        d3d.Point2D(mv_side.x - 0.8, wall),
                    ]
                )
            control_start = d3d.Point2D(min(self.building.xmax - 1.0, x_control), wall)
        # Control trench: from the building along the busbars, between the busbars and the transformer bays
        self.trenches.append(
            [
                control_start,
                d3d.Point2D(x_control, control_start.y),
                d3d.Point2D(x_control, -half_span),
                d3d.Point2D(x_control, half_span),
            ]
        )

    # Points of the layout for the placement
    def _bay_hull(self, live_only: bool, sampled: bool = True) -> list[d3d.Point2D]:
        """
        Convex hull of the parts of the bays in the layout frame, live ones only or all of them, sampled along its
        sides or reduced to its vertices.
        """
        points = []
        for bay, frame in zip(self.bays, self.frames):
            for part in bay.parts(is_open=True):
                if part.is_live or not live_only:
                    for point in (part.start, part.end):
                        global_point = frame.local_to_global_coordinates(point)
                        points.append(d3d.Point2D(global_point.x, global_point.y))
        # ClosedPolygon2D.points_convex_hull gives its vertices in an order that may cross itself: convex_hull_points
        vertices = d3dw.ClosedPolygon2D.convex_hull_points(points).points
        return sampled_outline(vertices) if sampled else list(vertices)

    def live_hull(self, sampled: bool = True) -> list[d3d.Point2D]:
        """Outline of the live parts, which must stay in the area for the live parts."""
        return self._bay_hull(live_only=True, sampled=sampled)

    def structures_hull(self, sampled: bool = True) -> list[d3d.Point2D]:
        """Outline of all the parts of the bays (gantries, posts, supports...), which must stay inside the fence."""
        return self._bay_hull(live_only=False, sampled=sampled)

    def tower_points(self) -> list[d3d.Point2D]:
        points = []
        for index, line in self.overhead_lines:
            for corner in line.tower.corners(0.0):
                point = self.frames[index].local_to_global_coordinates(corner)
                points.append(d3d.Point2D(point.x, point.y))
        return points

    def footprint_points(self, sampled: bool = True) -> list[d3d.Point2D]:
        """Outlines of the works that must stay inside the fence, sampled along their sides or reduced to corners."""
        half_road = 0.5 * self.specification.road_width
        # The road behind the transformers, before it goes on to the gate
        road = Rectangle("Road", self.road_axis - half_road, self.road_axis + half_road, *self.road_extent)
        points = [
            point
            for rectangle in [*self.pits, self.building, *self.firewalls, road]
            for point in (sampled_outline(rectangle.corners()) if sampled else rectangle.corners())
        ]
        points.extend(self.structures_hull(sampled))
        return points

    def _placement_points(self):
        """
        Points checked for a placement, as arrays of the layout frame: the sampled outlines of the live parts and of
        the works, and their vertices for a quick rejection.
        """

        def array(points):
            return np.array([[point.x, point.y] for point in points])

        quick = (array(self.live_hull(sampled=False)), array(self.footprint_points(sampled=False)))
        return array(self.live_hull()), array(self.footprint_points()), quick

    @staticmethod
    def _border_distance(points: np.ndarray, polygon: d3dw.ClosedPolygon2D) -> np.ndarray:
        """Distances of points to the sides of a polygon, vectorized over the points and the sides."""
        vertices = np.array([[point.x, point.y] for point in polygon.points])
        starts, ends = vertices, np.roll(vertices, -1, axis=0)
        sides = ends - starts
        relative = points[:, np.newaxis, :] - starts[np.newaxis, :, :]
        t = np.clip(np.einsum("psk,sk->ps", relative, sides) / np.einsum("sk,sk->s", sides, sides), 0.0, 1.0)
        closest = starts[np.newaxis, :, :] + t[:, :, np.newaxis] * sides[np.newaxis, :, :]
        return np.linalg.norm(points[:, np.newaxis, :] - closest, axis=2).min(axis=1)

    # 4. Placement
    def _placement_margin(
        self, angle: float, offset: tuple[float, float], live, footprint, towers, quick=None
    ) -> float:
        """
        Smallest distance of the live outline to the border of the area for the live parts and of the works to the
        fence, or -inf when a point is out or a tower in. The vertices of the outlines (quick), a subset of their
        sampled points, are checked first: they reject most placements without computing distances. The points are
        arrays of the layout frame, turned and moved at once, and tested by ClosedPolygon2D.points_in_polygon.
        """
        rotation = np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]])

        def to_site(points):
            return np.asarray(points, dtype=float).reshape(-1, 2) @ rotation.T + np.asarray(offset)

        polygons = (self.live_area, self.site.polygon)
        if quick is not None:
            for points, polygon in zip(quick, polygons):
                if not np.all(polygon.points_in_polygon(to_site(points))):
                    return -math.inf
        margins = []
        for points, polygon in zip((live, footprint), polygons):
            site_points = to_site(points)
            if not np.all(polygon.points_in_polygon(site_points)):
                return -math.inf
            margins.append(self._border_distance(site_points, polygon).min())
        if len(towers) and np.any(self.site.polygon.points_in_polygon(to_site([[p.x, p.y] for p in towers]))):
            return -math.inf
        return float(min(margins))

    def _place(self, step: float = 2.0, extent: float = 16.0):
        """Grid search of the placement giving the largest margin, the lines towards each side of the plot."""
        live, footprint, quick = self._placement_points()
        towers = self.tower_points()
        all_points = np.vstack((live, footprint))
        center = d3d.Point2D(*(0.5 * (all_points.min(axis=0) + all_points.max(axis=0))))
        site_center = self.site.polygon.center_of_mass()
        best = (-math.inf, None, None)
        number_steps = int(extent / step)
        for quarter in range(4):
            angle = self.site.layout_angle + 0.5 * math.pi * quarter
            cos, sin = math.cos(angle), math.sin(angle)
            base = (
                site_center.x - (cos * center.x - sin * center.y),
                site_center.y - (sin * center.x + cos * center.y),
            )
            for i in range(-number_steps, number_steps + 1):
                for j in range(-number_steps, number_steps + 1):
                    offset = (base[0] + i * step, base[1] + j * step)
                    margin = self._placement_margin(angle, offset, live, footprint, towers, quick)
                    if margin > best[0]:
                        best = (margin, angle, offset)
        if best[1] is None:
            raise ValueError("The substation does not fit on its plot")
        self.margin, self.angle, offset = best
        u = d3d.Vector3D(math.cos(self.angle), math.sin(self.angle), 0.0)
        v = d3d.Vector3D(-math.sin(self.angle), math.cos(self.angle), 0.0)
        self.frame = d3d.Frame3D(d3d.Point3D(offset[0], offset[1], 0.0), u, v, d3d.Z3D)

    # 4. Placement facing the real lines
    minimum_slack_span = 8.0
    maximum_slack_span = 200.0

    def _slack_spans(self, angle: float, offset: tuple[float, float]):
        """
        Line bays with the real lines they take, in their order across the layout, and the vector from the gantry to
        the terminal tower in the layout frame, for a placement.
        """
        cos, sin = math.cos(angle), math.sin(angle)
        towers = []
        for arrival in self.arrivals:
            dx, dy = arrival.tower.x - offset[0], arrival.tower.y - offset[1]
            towers.append((cos * dx + sin * dy, -sin * dx + cos * dy, arrival))
        towers.sort(key=lambda tower: tower[1])
        number_slots = len(self.chosen.order)
        line_slots = [index for index, kind in enumerate(self.chosen.order) if kind == "L"]
        return [
            (slot, arrival, x - self.bays[slot].gantry_position, y - self.slot_position(slot, number_slots))
            for slot, (x, y, arrival) in zip(line_slots, towers)
        ]

    def _arrival_score(self, angle: float, offset: tuple[float, float], live, footprint, quick=None) -> float:
        """
        Margin on the plot, capped at 5 m, less 0.1 m per degree of the largest deviation of the slack spans and
        0.01 m per meter of slack span: long slack spans cost conductor and load the gantries.
        """
        worst_deviation = 0.0
        total_length = 0.0
        for _, _, x, y in self._slack_spans(angle, offset):
            length = math.hypot(x, y)
            if x <= 0.0 or not self.minimum_slack_span <= length <= self.maximum_slack_span:
                return -math.inf
            deviation = math.atan2(abs(y), x)
            if deviation > self.overhead_requirements.maximum_deviation:
                return -math.inf
            worst_deviation = max(worst_deviation, deviation)
            total_length += length
        margin = self._placement_margin(angle, offset, live, footprint, [], quick)
        return min(margin, 5.0) - 0.1 * math.degrees(worst_deviation) - 0.01 * total_length

    def _place_on_arrivals(self):
        """
        Coarse then fine grid search of the placement, the axis of the line bays turned towards the real towers.
        """
        live, footprint, quick = self._placement_points()
        all_points = np.vstack((live, footprint))
        center = d3d.Point2D(*(0.5 * (all_points.min(axis=0) + all_points.max(axis=0))))
        site_center = self.site.polygon.center_of_mass()
        towards = [arrival.tower - site_center for arrival in self.arrivals]
        mean_angle = math.atan2(
            sum(vector.y / vector.norm() for vector in towards), sum(vector.x / vector.norm() for vector in towards)
        )

        def base(angle):
            cos, sin = math.cos(angle), math.sin(angle)
            return (
                site_center.x - (cos * center.x - sin * center.y),
                site_center.y - (sin * center.x + cos * center.y),
            )

        best = (-math.inf, None, None)
        for k in range(-9, 10):
            angle = mean_angle + math.radians(5.0 * k)
            origin = base(angle)
            for i in range(-5, 6):
                for j in range(-5, 6):
                    offset = (origin[0] + 3.0 * i, origin[1] + 3.0 * j)
                    score = self._arrival_score(angle, offset, live, footprint, quick)
                    if score > best[0]:
                        best = (score, angle, offset)
        if best[1] is None:
            raise ValueError(
                "The substation does not fit on its plot in front of its overhead lines: no placement keeps the live "
                "parts in the area for the live parts, the works inside the plot and the slack spans short and "
                "straight enough"
            )
        _, coarse_angle, coarse_offset = best
        for k in range(-2, 3):
            angle = coarse_angle + math.radians(1.25 * k)
            for i in range(-3, 4):
                for j in range(-3, 4):
                    offset = (coarse_offset[0] + 0.75 * i, coarse_offset[1] + 0.75 * j)
                    score = self._arrival_score(angle, offset, live, footprint, quick)
                    if score > best[0]:
                        best = (score, angle, offset)
        _, self.angle, offset = best
        self.margin = self._placement_margin(self.angle, offset, live, footprint, [])
        u = d3d.Vector3D(math.cos(self.angle), math.sin(self.angle), 0.0)
        v = d3d.Vector3D(-math.sin(self.angle), math.cos(self.angle), 0.0)
        self.frame = d3d.Frame3D(d3d.Point3D(offset[0], offset[1], 0.0), u, v, d3d.Z3D)

    def _build_lines(self):
        """Terminal towers at the places of the real ones, the lines going on along the real ones."""
        cos, sin = math.cos(self.angle), math.sin(self.angle)
        self.line_arrivals = {}
        for slot, arrival, x, y in self._slack_spans(self.angle, (self.frame.origin.x, self.frame.origin.y)):
            bay = self.bays[slot]
            direction = arrival.direction
            line = OverheadLineTermination(
                self.overhead_requirements,
                bay,
                bay.insulator,
                tower_position=d3d.Point3D(bay.gantry_position + x, y, 0.0),
                line_direction=d3d.Vector3D(
                    cos * direction.x + sin * direction.y, -sin * direction.x + cos * direction.y, 0.0
                ),
            )
            self.overhead_lines.append((slot, line))
            self.line_arrivals[slot] = arrival
        self.overhead_lines.sort(key=lambda item: item[0])

    def to_site(self, point: d3d.Point3D) -> d3d.Point3D:
        return self.frame.local_to_global_coordinates(point)

    # 3. Site works, once placed: the road goes on to the fence, where the gate is
    def _site_works(self):
        half_span = 0.5 * len(self.chosen.order) * self.width
        polygon = self.site.polygon
        best = None
        # The road goes on to the fence on the side away from a building beside the bays
        for direction in (-1.0, 1.0):
            if direction == self.building_side:
                continue
            y = direction * half_span
            while True:
                site_point = self.to_site(d3d.Point3D(self.road_axis, y, 0.0))
                if not polygon.point_inside(d3d.Point2D(site_point.x, site_point.y)):
                    break
                y += direction * 0.25
            if best is None or abs(y) < abs(best):
                best = y
        self.gate_y = best
        half_road = 0.5 * self.specification.road_width
        self.road = Rectangle(
            "Road",
            self.road_axis - half_road,
            self.road_axis + half_road,
            min(-half_span, self.gate_y),
            max(half_span, self.gate_y),
        )
        gate = self.to_site(d3d.Point3D(self.road_axis, self.gate_y, 0.0))
        self.gate = d3d.Point2D(gate.x, gate.y)

    # Results
    def constraints(self) -> list[Constraint]:
        transformer = self.transformer
        separation = fire_separation(transformer.oil_volume)
        constraints = [
            Constraint("Placement margin of the substation on its plot", self.margin, minimum=0.0, decimals=0)
        ]
        for slot1, slot2 in itertools.combinations(self.transformer_slots, 2):
            distance = abs(slot2 - slot1) * self.width - transformer.tank_length
            walled = (slot1, slot2) in self.chosen.firewalls
            constraints.append(
                Constraint(
                    f"Distance between the transformers of the bays {slot1 + 1} and {slot2 + 1}"
                    + (" (firewall)" if walled else ""),
                    distance if not walled else math.inf,
                    minimum=separation,
                )
            )
        for bay in self.bays:
            constraints.extend(
                constraint for constraint in bay.constraints() if not constraint.name.startswith(bay.insulator.name)
            )
        for _, line in self.overhead_lines:
            constraints.extend(line.constraints())
        return constraints

    def report(self) -> list[str]:
        specification = self.specification
        lines = [
            *(f"variant not fitting, {text}" for text in self.failed_variants),
            f"variant: {self.variant}",
            *(
                f"shared architecture, round {index + 1}: {text}"
                for index, text in enumerate(self.architecture_iterations)
            ),
            f"bays {self.width:.2f} m wide, busbars at {self.line_parameters.busbar_height:.2f} m",
            "orders of the bays along the busbars:",
            *(f"  {evaluation}" for evaluation in self.evaluations),
            f"chosen order {''.join(self.chosen.order)}, fire separation of the transformers "
            f"{fire_separation(self.transformer.oil_volume):.0f} m",
            f"MV building {self.building.xmax - self.building.xmin:.1f} x {self.building.ymax - self.building.ymin:.1f}"
            f" m for {specification.mv_cells} cells, road {specification.road_width:.0f} m wide",
            f"placed at {math.degrees(self.angle):.1f} deg with a margin of {self.margin:.1f} m, gate at "
            f"({self.gate.x:.1f}, {self.gate.y:.1f}) m",
        ]
        for index, line in self.overhead_lines:
            if self.arrivals:
                arrival = self.line_arrivals[index]
                lines.append(
                    f"{self.bays[index].name} takes the line {arrival.name}: terminal tower at the real one, slack span "
                    f"{line.slack_span_length:.0f} m long, {math.degrees(line.deviation):.0f} deg from the axis of the "
                    f"bay, crossarms reaching {line.parameters.arm_reach:.2f} m"
                )
                continue
            lines.append(
                f"{self.bays[index].name}: terminal tower {line.tower.peak_height:.1f} m high, slack span "
                f"{line.requirements.slack_span:.0f} m"
            )
        return lines

    # 3D, in the frame of the site
    def to_design3d(self, detailed: bool = False) -> Assembly:
        components = []
        positions = []
        for bay, frame in zip(self.bays, self.frames):
            components.append(bay.to_design3d(is_open=True, detailed=detailed))
            positions.append(frame)
        for index, line in self.overhead_lines:
            components.append(line.to_design3d(detailed))
            positions.append(self.frames[index])
        for wall in self.firewalls:
            components.append(
                box(
                    wall.xmin,
                    wall.xmax,
                    wall.ymin,
                    wall.ymax,
                    0.0,
                    self.firewall_height,
                    color=CONCRETE_COLOR,
                    name="Firewall",
                )
            )
            positions.append(d3d.OXYZ)
        building = self.building
        components.append(
            box(
                building.xmin,
                building.xmax,
                building.ymin,
                building.ymax,
                0.0,
                self.specification.building_height,
                color=BUILDING_COLOR,
                name="MV building",
            )
        )
        components.append(
            box(
                building.xmin - 0.3,
                building.xmax + 0.3,
                building.ymin - 0.3,
                building.ymax + 0.3,
                self.specification.building_height,
                self.specification.building_height + 0.3,
                color=ROOF_COLOR,
                name="MV building roof",
            )
        )
        road = self.road
        components.append(box(road.xmin, road.xmax, road.ymin, road.ymax, 0.0, 0.05, color=ASPHALT_COLOR, name="Road"))
        positions.extend([d3d.OXYZ] * 3)
        for index, trench in enumerate(self.trenches):
            for start, end in zip(trench[:-1], trench[1:]):
                components.append(
                    box(
                        min(start.x, end.x) - 0.3,
                        max(start.x, end.x) + 0.3,
                        min(start.y, end.y) - 0.3,
                        max(start.y, end.y) + 0.3,
                        0.0,
                        0.04,
                        color=TRENCH_COLOR,
                        name=f"Trench {index + 1}",
                    )
                )
                positions.append(d3d.OXYZ)
        layout = Assembly(components, positions, name="Substation layout")
        return Assembly([layout, self._fence()], [self.frame, d3d.OXYZ], name="Substation")

    def _fence(self, height: float = 2.0, post_spacing: float = 3.0) -> Assembly:
        """Fence along the plot, in the frame of the site, with posts and mesh panels, open at the gate."""
        primitives = []
        points = self.site.polygon.points
        gate_half_width = 0.5 * self.specification.road_width + 1.0
        for start, end in zip(points, points[1:] + points[:1]):
            length = start.point_distance(end)
            number = max(1, math.ceil(length / post_spacing))
            for index in range(number):
                a = start + (end - start) * (index / number)
                b = start + (end - start) * ((index + 1) / number)
                middle = 0.5 * (a + b)
                if middle.point_distance(self.gate) < gate_half_width:
                    continue
                primitives.append(
                    p3d.Cylinder.from_end_points(
                        d3d.Point3D(a.x, a.y, 0.0),
                        d3d.Point3D(a.x, a.y, height),
                        0.04,
                        color=FENCE_COLOR,
                        name="Fence post",
                    )
                )
                primitives.append(
                    p3d.Block(
                        d3d.Frame3D(
                            d3d.Point3D(middle.x, middle.y, 0.5 * height),
                            d3d.Vector3D(b.x - a.x, b.y - a.y, 0.0),
                            d3d.Vector3D(-(b.y - a.y), b.x - a.x, 0.0).unit_vector() * 0.01,
                            d3d.Vector3D(0.0, 0.0, height),
                        ),
                        color=FENCE_COLOR,
                        alpha=0.35,
                        name="Fence panel",
                    )
                )
        return Assembly(primitives, [d3d.OXYZ] * len(primitives), name="Fence")

    def plot(self, ax):
        """Site plan: the plot, the area for the live parts, the bays, the pits, the building, the road."""
        self.site.polygon.plot(ax=ax)
        self.live_area.plot(ax=ax)

        def to_site_2d(point):
            site_point = self.to_site(d3d.Point3D(point.x, point.y, 0.0))
            return site_point.x, site_point.y

        hull = [to_site_2d(point) for point in self.live_hull()]
        ax.fill(*zip(*hull), alpha=0.2, label="Live parts")
        for rectangle, label in [
            *((pit, "Retention pit") for pit in self.pits),
            *((wall, "Firewall") for wall in self.firewalls),
            (self.building, "MV building"),
            (self.road, "Road"),
        ]:
            ax.fill(*zip(*(to_site_2d(corner) for corner in rectangle.corners())), alpha=0.5, label=label)
        for trench in self.trenches:
            ax.plot(*zip(*(to_site_2d(point) for point in trench)), "k--", linewidth=0.8)
        for arrival in self.arrivals:
            ax.plot([point.x for point in arrival.points[1:]], [point.y for point in arrival.points[1:]], color="0.5")
        towers = [to_site_2d(point) for point in self.tower_points()]
        ax.plot(*zip(*towers), "k^", markersize=4)
        ax.plot([self.gate.x], [self.gate.y], "rs")
        # Framed on the plot and the terminal towers, the real lines going on beyond
        xs = [point.x for point in self.site.polygon.points] + [tower[0] for tower in towers]
        ys = [point.y for point in self.site.polygon.points] + [tower[1] for tower in towers]
        ax.set_xlim(min(xs) - 15.0, max(xs) + 15.0)
        ax.set_ylim(min(ys) - 15.0, max(ys) + 15.0)
        ax.set_aspect("equal")
