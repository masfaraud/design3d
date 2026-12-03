"""
High-speed train showcase: architecture of a double-deck trainset inspired by the Alstom TGV M (Avelia Horizon).

The design goes in two steps, as in a system architecture:

1. Architecture: from the parameters of the trainset (composition, gauge, decks...), the architecture allocates to
   each system an envelope, interfaces with the other systems, and a mass budget (see Architecture.allocate).
2. System design: each system is designed in its envelope, at its own detail level (functional sizing, coarse 3D,
   detailed 3D), and reports design issues when it cannot respect its envelope or its interfaces. The architecture
   resolves the issues by changing its parameters (see Architecture.resolve), allocates again, and the systems are
   designed again, up to a maximum number of iterations.

The initial values of some architecture parameters are deliberately tight, to show the iterations: the trailer
bogies need a higher carbody support, which leaves less space over the bogies for the air conditioning units, so the
platforms of the gangways, lowered over the air conditioning as far as its sizing allows, go up again; the bogies
turned in the smallest curve let the bodies go down closer to them. In the power car,
the transformer needs a longer space between the bogies, which move apart, the pan head of the lowered pantograph
is wider than the recess of the roof, which widens, the service staircase at the rear end needs the roof at the profile
of the trainset over it, the recess ending behind the pantograph, the gangway to the end trailer goes down inside
the fairing of the coupling, and the automatic coupler at the front moves back into the cover of the nose.

The traction equipment of the power cars comes from a summary electrical design (train_components/traction.py): the
traction needs (maximum speed, residual and starting accelerations, running resistance, adhesion) give the ratings of
the motors, converters, transformer and auxiliary converter, and of the line filter under the 1.5 kV DC catenary, and
technology ratios give their dimensions and masses. Their losses give the airflows of the cooling units and of the
blowers of the motors, and the grilles taking this air in on the body sides. The high and low voltage cabinets, the
compressor, the brake panel, the signalling cabinet and the low voltage battery complete the machine room, whose
cabinets go up to the roof. The power cars are designed to accommodate them: the transformer sized this way is the one
asking for a longer space between the bogies, and the cabinets fill the machine room up to the service staircase.

At the door end of each trailer, an L-shaped staircase (train_components/stairs.py) goes from the steps of a door, by
its threshold landing, to a flight housed in the rise of the body over the bogie: the steps of the doors are designed
first, then the steps of the flight, its structure on them, and it gives the upper floor the stairwell to leave and
the casing over the landing. The vestibule, at the level of the lower deck whose floor goes on under it, is under the
upper floor, which goes on from the end of the car to the upper deck. The staircase sets the position of the doors.

At the rear end of each power car, a gangway inside the fairing of the coupling goes to the end trailer, at the level
of its upper floor over its own bogie, for the crew: from a landing behind the rear wall, a service staircase goes down
to the central corridor of the machine room, lower.

The air conditioning of each trailer, at its end without door, is sized by the heat balance of the trailer
(train_components/comfort.py), which gives the volume of the unit to house: as flat as possible over the length of
its space, it tells how far the platforms of the gangways can go down under the upper floor, which shortens the
staircase. A ramp, or a few steps if the drop is too large for it, goes up from each platform to the upper floor in
the central corridor, the sides of the end zones staying at the upper floor level.

The model keeps the point of view of the integrator: the interior of the systems is not detailed when it does not
matter for the assembly, and the passenger spaces are only volumes. The trailer carbodies are modeled from their
manufacturing process (aluminium extrusions, see train_components/carbody.py).

Reference data of the TGV M (SNCF trainset with 9 trailers): length 202 m, 2 power cars of 18 m, intermediate
trailers of 17.7 m between pivots, end trailers of about 20.9 m with their own bogie (the "greffon" module, holding
the batteries) on the power car side, body width 2904 mm, height 4320 mm, lower deck floor at about 300 mm, door
threshold at 617 mm, mass in service 413.5 t, axle load 17 t, 7.8 MW under 25 kV, 8 traction motors on the bogies,
about 600 seats. Sources: fr.wikipedia.org/wiki/TGV_M, en.wikipedia.org/wiki/Avelia_Horizon,
railvolution.net/news/structural-innovations-of-a-tgv-m, railwaygazette.com, jonworth.eu (accessibility of the TGV
M), Alstom and SNCF press kit of March 2025. The values not published (upper floor height, wheel diameter, bogie
wheelbase...) are those of the TGV Duplex or estimates.

The trainset runs on 60E1 rails, along a platform, under the overhead contact line of a high-speed line, which
gives the working height of the raised pantograph.

Coordinates: X along the train, from the nose of the leading power car towards the tail, Y to the left, Z upwards
from the top of the rails, in meters.
"""

import copy
import math
from dataclasses import dataclass, field, replace

from train_components.architecture import (
    DesignIssue,
    DetailLevel,
    Envelope,
    Interface,
    SystemAllocation,
    iterate_design,
    placed_bounds,
)
from train_components.base import SubAssembly, frame, reversed_frame
from train_components.bogie import Bogie, BogieParameters
from train_components.carbody import (
    BodySection,
    NoseShape,
    PowerCarCarbody,
    PowerCarLayout,
    SectionExtrusion,
    TrailerCarbody,
    TrailerLayout,
    VentilationGrille,
    offset_polygon,
    polygon,
)
from train_components.checks import Constraint, ReferenceCheck, check_constraints
from train_components.comfort import HvacLoad, HvacSpecification, HvacTechnology
from train_components.equipment import (
    AccessDoor,
    BatteryParameters,
    CouplerParameters,
    DoorParameters,
    Gangway,
    GangwayParameters,
    HvacUnit,
    MainTransformer,
    Pantograph,
    PantographParameters,
    PowerCarCoupling,
    PowerCarCouplingParameters,
    ScharfenbergCoupler,
    TractionBattery,
    TractionEquipment,
    TractionEquipmentParameters,
    TransformerParameters,
)
from train_components.gauge import LoadingGauge
from train_components.stairs import ServiceStaircase, ServiceStairLayout, Staircase, StairLayout, StairParameters
from train_components.track import Catenary, CatenaryParameters, Platform, Rail, rail_axis_position
from train_components.traction import Equipment, TractionChain, TractionChainDesign, TractionNeeds, TractionTechnology

import design3d as d3d
from design3d.core import Assembly, VolumeModel

# ======================================================================================================================
# Parameters
# ======================================================================================================================


@dataclass
class CompositionParameters:
    """
    Composition of the trainset: power car, end trailer, intermediate trailers on Jacobs bogies, end trailer, power
    car.

    :param end_trailer_overhang: distance from the coupling face of an end trailer to the pivot of its own bogie
        (the greffon module).
    """

    number_intermediate_trailers: int = 7
    trailer_pivot_distance: float = 17.7
    end_trailer_pivot_distance: float = 18.9
    end_trailer_overhang: float = 2.0
    coupling_gap: float = 0.3


@dataclass
class TrailerParameters:
    """
    Cross section and decks of the double-deck trailers.

    :param end_zone_length: distance from a pivot to the end of the zone over the bogie, where the body goes down.
        Initial value deliberately long: the bogie turned in the smallest curve lets the body come closer.
    :param support_height: height of the carbody support on the bogies (top of the air springs). Initial value
        deliberately too low: the bogie design asks for more.
    :param upper_floor: height of the upper floor, over the headroom of the lower deck and of the vestibule.
    """

    width: float = 2.904
    roof_height: float = 4.32
    side_top: float = 3.45
    roof_half_width: float = 0.75
    bottom: float = 0.18
    bottom_half_width: float = 1.1
    chamfer_top: float = 0.55
    sill_top: float = 0.6
    end_zone_length: float = 2.4
    support_height: float = 1.06
    end_underframe_depth: float = 0.32
    lower_floor: float = 0.3
    upper_floor: float = 2.34
    upper_floor_depth: float = 0.15
    roof_depth: float = 0.1
    wall_depth: float = 0.06
    vestibule_length: float = 2.1
    # Door threshold, above the 550 mm platforms of the French high-speed lines
    door_threshold: float = 0.617
    # Length of the greffon technical space given to the traction battery, the air conditioning behind it
    battery_space: float = 2.1
    door_width: float = 1.1
    door_height: float = 1.95
    door_offset: float = 0.3
    door_corner_radius: float = 0.08
    # Depth from the side walls of the notches of the upper floor over the door heads: the headroom kept inside in
    # front of the doors, for the passengers stepping in with their luggage
    door_head_depth: float = 0.82
    # Thickness of the walls of the casings over the door heads and the stair landing, inside the notches of the upper
    # floor
    casing_wall: float = 0.02
    # Length kept in the vestibule between the doors and the lower deck
    vestibule_margin: float = 0.3
    window_width: float = 1.2
    window_pitch: float = 1.75
    lower_window: tuple[float, float] = (0.62, 1.32)
    upper_window: tuple[float, float] = (0.5, 1.03)
    gangway_width: float = 1.0
    gangway_height: float = 1.78
    # Lowering of the platforms at the ends on Jacobs bogies, where the gangways are, under the upper floor: set by
    # the air conditioning under them. A ramp or steps in the central corridor, narrower than the gangway, go up to
    # the upper floor
    platform_drop: float = 0.0
    platform_corridor_width: float = 0.8
    secondary_suspension_span: float = 2.0
    seats: int = 66


@dataclass
class PowerCarParameters:
    """
    Power car: nose with the cab, machine room with a central corridor, transformer under the body. The tip of the nose
    is a cover split in two halves, hinged on the sides of the nose, which hides an automatic coupler of the
    Scharfenberg type to couple two trainsets.

    Its cross section is the one of the trailers, for the aerodynamic continuity of the trainset, except on the roof:
    between two lateral fairings following the profile, a recessed flat roof carries the pantograph and the roof
    equipment, which stay under the profile.

    At the rear end, a gangway goes to the end trailer, at the level of its upper floor, for the crew, closed by a door
    in the rear wall of the power car and another one in the front end wall of the end trailer: a service staircase
    goes down from it to the central corridor of the machine room.

    :param pivot_distance: distance between the bogie pivots, initial value deliberately too short for the
        transformer between the bogies.
    :param roof_recess_end: X where the recessed flat roof ends, the roof following the profile of the trainset
        behind it; None for a recess up to the rear end, the initial value: the service staircase needs more
        headroom.
    :param gangway_height: height of the passage of the gangway to the end trailer, inside the fairing of the
        coupling: initial value too high for it.
    :param nose_cover_length: length of the cover of the tip of the nose, split in two halves hinged on its sides,
        which hides the automatic coupler.
    :param nose_cover_opening: opening angle of the halves of the cover, in degrees: 0 in service, when closed.
    :param coupler_setback: distance from the tip of the nose to the face plate of the coupler, initial value too
        close to the tip for the coupler to fit in the cover.
    """

    length: float = 17.85
    nose_length: float = 5.2
    cab_length: float = 4.6
    cab_partition_thickness: float = 0.05
    front_pivot: float = 4.4
    pivot_distance: float = 9.8
    roof_recess_half_width: float = 0.62
    flat_roof_height: float = 3.94
    support_height: float = 1.2
    underframe_depth: float = 0.3
    corridor_width: float = 0.6
    pantograph_position: float = 12.0
    # Length of the opening of the roof fairings around the pantograph, which is its envelope along X
    pantograph_opening_length: float = 3.0
    roof_recess_end: float = None
    gangway_height: float = 1.78
    # Length of the rear end of the machine room given to the service staircase, behind the cabinets
    service_stair_space: float = 2.5
    nose_cover_length: float = 1.0
    nose_cover_opening: float = 0.0
    coupler_setback: float = 0.1


@dataclass
class InfrastructureParameters:
    """Platform along the track: lateral distance of its edge from the track axis, and its width."""

    platform_edge: float = 1.69
    platform_width: float = 6.0


@dataclass
class PackageParameters:
    """Requirements on the passenger spaces and on the boarding."""

    min_lower_headroom: float = 1.85
    min_upper_headroom: float = 1.85
    # Width of the upper deck at the head of a standing passenger, under the sloping roof sides
    min_upper_width_at_head: float = 1.75
    head_height: float = 1.7
    min_gangway_height: float = 1.7
    platform_height: float = 0.55
    min_vestibule_headroom: float = 1.8
    # Width of the passage left on the upper floor between the casings of the door heads
    min_upper_passage_width: float = 0.8
    # Smallest curve radius, in depots, where the bogies pivot the most under the bodies
    min_curve_radius: float = 150.0
    # Between the platforms of the gangways and the upper floor: a ramp up to its slope and length, else steps
    max_ramp_slope: float = 0.08
    max_ramp_length: float = 1.5
    max_platform_risers: int = 3
    platform_step_going: float = 0.3
    # Clearance kept along the track between a trailer bogie turned in the smallest curve and the body going down
    bogie_axial_clearance: float = 0.02
    # Clearance kept between the end walls of two trailers on a Jacobs bogie, on the inner side of the smallest curve
    articulation_clearance: float = 0.05
    max_step: float = 0.1
    # Clearance between a bogie and the carbody or the equipment around it
    bogie_clearance: float = 0.2


@dataclass
class MassParameters:
    """Masses not given by a system design, in kg, and the mass budgets."""

    max_axle_load: float = 17000.0
    passenger_mass: float = 80.0
    # Interior fittings, toilets, electrical equipment of a trailer
    trailer_fittings: float = 10000.0
    # Cab fittings (desk, seats), cabling, piping, sanding and fire protection of a power car, its equipment being
    # sized by the traction chain
    power_car_fittings: float = 3000.0
    trailer_carbody_budget: float = 11000.0
    end_trailer_carbody_budget: float = 12500.0
    power_car_carbody_budget: float = 21000.0


@dataclass
class DesignLevels:
    """Detail level of each system design, the full trainset stays light enough with these levels."""

    trailer_carbody: DetailLevel = DetailLevel.DETAILED
    power_car_carbody: DetailLevel = DetailLevel.COARSE
    bogies: DetailLevel = DetailLevel.COARSE
    equipment: DetailLevel = DetailLevel.COARSE


@dataclass
class ReferenceTrain:
    """Published figures of the reference trainset (TGV M, 9 trailers), to check the model."""

    length: float = 202.0
    width: float = 2.904
    height: float = 4.32
    power_car_length: float = 18.0
    mass_in_service: float = 413500.0


@dataclass
class TrainParameters:
    composition: CompositionParameters = field(default_factory=CompositionParameters)
    trailer: TrailerParameters = field(default_factory=TrailerParameters)
    power_car: PowerCarParameters = field(default_factory=PowerCarParameters)
    package: PackageParameters = field(default_factory=PackageParameters)
    masses: MassParameters = field(default_factory=MassParameters)
    gauge: LoadingGauge = field(default_factory=LoadingGauge)
    trailer_bogie: BogieParameters = field(
        default_factory=lambda: BogieParameters(frame_mass=2400.0, equipment_mass=1500.0)
    )
    motor_bogie: BogieParameters = field(
        default_factory=lambda: BogieParameters(motorized=True, brake_discs_per_axle=0, wheelset_mass=1800.0)
    )
    hvac_specification: HvacSpecification = field(default_factory=HvacSpecification)
    hvac_technology: HvacTechnology = field(default_factory=HvacTechnology)
    stairs: StairParameters = field(default_factory=StairParameters)
    transformer: TransformerParameters = field(default_factory=lambda: TransformerParameters(specific_volume=2.0))
    traction_equipment: TractionEquipmentParameters = field(default_factory=TractionEquipmentParameters)
    pantograph: PantographParameters = field(default_factory=PantographParameters)
    battery: BatteryParameters = field(default_factory=BatteryParameters)
    door: DoorParameters = field(default_factory=lambda: DoorParameters(plug_stroke=0.05))
    gangway: GangwayParameters = field(default_factory=GangwayParameters)
    coupling: PowerCarCouplingParameters = field(default_factory=PowerCarCouplingParameters)
    front_coupler: CouplerParameters = field(default_factory=CouplerParameters)
    traction_needs: TractionNeeds = field(default_factory=TractionNeeds)
    traction_technology: TractionTechnology = field(default_factory=TractionTechnology)
    catenary: CatenaryParameters = field(default_factory=CatenaryParameters)
    levels: DesignLevels = field(default_factory=DesignLevels)
    max_iterations: int = 8


def yaw_angle(pivot_distance: float, curve_radius: float) -> float:
    """Angle between a body and its bogies in a curve: the body is a chord between its pivots, the bogies tangent."""
    return math.asin(pivot_distance / (2 * curve_radius))


def round_up(value: float, step: float = 0.005) -> float:
    """Value rounded up to a step, as an architect does when moving a parameter."""
    return math.ceil(value / step - 1e-9) * step


# ======================================================================================================================
# Step 1: architecture, allocation of the envelopes, interfaces and mass budgets
# ======================================================================================================================


@dataclass
class Allocation:
    """Result of the architecture step: layouts of the cars, allocations of the systems, passenger spaces."""

    intermediate_trailer: TrailerLayout
    end_trailer: TrailerLayout
    power_car: PowerCarLayout
    reductions: dict[str, float]
    systems: dict[str, SystemAllocation]
    passenger_spaces: dict[str, list[tuple[str, list, float, float]]]


class Architecture:
    """
    Architecture of the trainset. It allocates the envelopes, interfaces and mass budgets from its parameters, and
    resolves the design issues reported by the systems by changing its parameters.
    """

    def __init__(self, parameters: TrainParameters):
        # The architecture works on its own copy of the parameters, which it changes along the iterations
        self.parameters = copy.deepcopy(parameters)

    # 2D architecture: cross sections and gauge

    def trailer_section(self) -> BodySection:
        trailer = self.parameters.trailer
        return BodySection(
            0.5 * trailer.width,
            trailer.bottom,
            trailer.bottom_half_width,
            trailer.chamfer_top,
            trailer.side_top,
            trailer.roof_half_width,
            trailer.roof_height,
        )

    def power_car_section(self) -> BodySection:
        """
        Section of the trailers, with a recessed flat roof. The power car body rests on its bogies: its bottom is
        above the chamfer of the trailers.
        """
        power_car = self.parameters.power_car
        section = self.trailer_section()
        section.bottom = power_car.support_height
        section.bottom_half_width = section.half_width
        section.chamfer_top = power_car.support_height
        section.recess_half_width = power_car.roof_recess_half_width
        section.recess_height = power_car.flat_roof_height
        return section

    def reductions(self) -> dict[str, float]:
        """Reductions of the gauge half width for the carbodies, from their pivot distances and overhangs."""
        parameters = self.parameters
        composition = parameters.composition
        gauge = parameters.gauge
        wheelbase = parameters.trailer_bogie.wheelbase
        power_car = parameters.power_car
        power_car_overhang = max(
            power_car.front_pivot, power_car.length - power_car.front_pivot - power_car.pivot_distance
        )
        return {
            "intermediate trailer": gauge.reduction(composition.trailer_pivot_distance, wheelbase),
            "end trailer": gauge.reduction(
                composition.end_trailer_pivot_distance, wheelbase, composition.end_trailer_overhang
            ),
            "power car": gauge.reduction(
                power_car.pivot_distance, parameters.motor_bogie.wheelbase, power_car_overhang
            ),
        }

    def trailer_yaw(self) -> float:
        """Largest angle between a trailer body and its bogies, in the smallest curve: on the longest trailer."""
        composition = self.parameters.composition
        pivot_distance = max(composition.trailer_pivot_distance, composition.end_trailer_pivot_distance)
        return yaw_angle(pivot_distance, self.parameters.package.min_curve_radius)

    def articulation_yaws(self) -> list[tuple[float, float]]:
        """Yaw angles of the two bodies on each kind of Jacobs bogie, in the smallest curve."""
        composition = self.parameters.composition
        radius = self.parameters.package.min_curve_radius
        end, intermediate = composition.end_trailer_pivot_distance, composition.trailer_pivot_distance
        pairs = [(end, intermediate) if composition.number_intermediate_trailers else (end, end)]
        if composition.number_intermediate_trailers > 1:
            pairs.append((intermediate, intermediate))
        return [(yaw_angle(length1, radius), yaw_angle(length2, radius)) for length1, length2 in pairs]

    def articulation_inner_gap(self, gap: float) -> float:
        """
        Smallest distance between the end walls of two trailers on a Jacobs bogie, on the inner side of the smallest
        curve: each body turns by its yaw angle relative to the bogie, in opposite directions, and their end walls
        come closer there by their half width times the sines of the angles.
        """
        half_width = 0.5 * self.parameters.trailer.width
        return min(
            0.5 * gap * (math.cos(yaw1) + math.cos(yaw2)) - half_width * (math.sin(yaw1) + math.sin(yaw2))
            for yaw1, yaw2 in self.articulation_yaws()
        )

    def articulation_gap(self) -> float:
        """
        Gap between two trailer bodies on a Jacobs bogie, centered on their shared pivot, as small as the smallest
        curve allows: the clearance is kept between the end walls on the inner side of the curve, to the next
        centimetre.
        """
        half_width = 0.5 * self.parameters.trailer.width
        clearance = self.parameters.package.articulation_clearance
        gaps = [
            2 * (half_width * (math.sin(yaw1) + math.sin(yaw2)) + clearance) / (math.cos(yaw1) + math.cos(yaw2))
            for yaw1, yaw2 in self.articulation_yaws()
        ]
        return round_up(max(gaps), 0.01)

    def trailer_layout(self, end: bool) -> TrailerLayout:
        parameters = self.parameters
        composition = parameters.composition
        trailer = parameters.trailer
        half_gap = 0.5 * self.articulation_gap()
        pivot_distance = composition.end_trailer_pivot_distance if end else composition.trailer_pivot_distance
        return TrailerLayout(
            pivot_distance=pivot_distance,
            front_end="bogie" if end else "jacobs",
            body_front=-composition.end_trailer_overhang if end else half_gap,
            body_rear=pivot_distance - half_gap,
            end_zone_length=trailer.end_zone_length,
            vestibule_length=trailer.vestibule_length,
            # The end trailers have their door next to the Jacobs bogie, away from the power car
            door_end="rear" if end else "front",
            section=self.trailer_section(),
            support_height=trailer.support_height,
            end_underframe_depth=trailer.end_underframe_depth,
            lower_floor=trailer.lower_floor,
            upper_floor=trailer.upper_floor,
            upper_floor_depth=trailer.upper_floor_depth,
            door_threshold=trailer.door_threshold,
            sill_top=trailer.sill_top,
            door_width=trailer.door_width,
            door_height=trailer.door_height,
            door_offset=trailer.door_offset,
            door_corner_radius=trailer.door_corner_radius,
            door_head_depth=trailer.door_head_depth,
            casing_wall=trailer.casing_wall,
            window_width=trailer.window_width,
            window_pitch=trailer.window_pitch,
            lower_window=tuple(trailer.lower_floor + height for height in trailer.lower_window),
            upper_window=tuple(trailer.upper_floor + height for height in trailer.upper_window),
            gangway_width=trailer.gangway_width,
            gangway_height=trailer.gangway_height,
            gangway_front=not end,
            gangway_rear=True,
            platform_drop=trailer.platform_drop,
            platform_corridor_width=trailer.platform_corridor_width,
            **self.platform_transition(),
            power_car_gangway_height=parameters.power_car.gangway_height if end else 0.0,
        )

    def platform_transition(self) -> dict:
        """
        Way up from the platforms of the gangways to the upper floor, in the central corridor: a ramp when the drop is
        small enough for its slope and length, else steps of equal risers, as few as the rise allows.
        """
        package = self.parameters.package
        drop = self.parameters.trailer.platform_drop
        if drop <= package.max_ramp_slope * package.max_ramp_length + 1e-9:
            return {"platform_risers": 0, "platform_transition_length": drop / package.max_ramp_slope}
        risers = math.ceil(drop / self.parameters.stairs.max_rise - 1e-9)
        return {"platform_risers": risers, "platform_transition_length": (risers - 1) * package.platform_step_going}

    def max_platform_drop(self) -> float:
        """Largest lowering of the platforms of the gangways: as many steps as allowed, of the largest rise."""
        return self.parameters.package.max_platform_risers * self.parameters.stairs.max_rise

    def power_car_layout(self) -> PowerCarLayout:
        power_car = self.parameters.power_car
        coupler = self.parameters.front_coupler
        return PowerCarLayout(
            length=power_car.length,
            nose_length=power_car.nose_length,
            cab_length=power_car.cab_length,
            cab_partition_thickness=power_car.cab_partition_thickness,
            front_pivot=power_car.front_pivot,
            pivot_distance=power_car.pivot_distance,
            section=self.power_car_section(),
            support_height=power_car.support_height,
            floor_height=power_car.support_height + power_car.underframe_depth,
            corridor_width=power_car.corridor_width,
            pantograph_opening=(
                power_car.pantograph_position - 0.5 * power_car.pantograph_opening_length,
                power_car.pantograph_position + 0.5 * power_car.pantograph_opening_length,
            ),
            recess_end=power_car.length if power_car.roof_recess_end is None else power_car.roof_recess_end,
            gangway=(
                self.parameters.trailer.upper_floor,
                self.parameters.trailer.gangway_width,
                power_car.gangway_height,
            ),
            nose_cover=(power_car.nose_cover_length, power_car.nose_cover_opening),
            coupler_passage=(0.2, coupler.height - 0.2, coupler.height + 0.15),
        )

    def interior_section(self, section: BodySection, floor: float, ceiling: float, chamfer=False) -> list:
        """Cross section of a passenger space: the body section offset inwards, between a floor and a ceiling."""
        trailer = self.parameters.trailer
        wall = trailer.wall_depth
        if ceiling <= section.side_top:
            half_width = section.half_width - wall
            if chamfer:
                # The lower deck floor is in the chamfered lower corners of the body
                ratio = (floor - section.bottom) / (section.chamfer_top - section.bottom)
                floor_half_width = section.bottom_half_width + ratio * (section.half_width - section.bottom_half_width)
                return [
                    (floor_half_width - wall, floor),
                    (half_width, section.chamfer_top + 0.05),
                    (half_width, ceiling),
                    (-half_width, ceiling),
                    (-half_width, section.chamfer_top + 0.05),
                    (-floor_half_width + wall, floor),
                ]
            return [(half_width, floor), (half_width, ceiling), (-half_width, ceiling), (-half_width, floor)]
        # Under the roof: the roof sides slope, the roof is thicker than the walls (ceiling, ducts)
        outer = [
            (section.half_width, floor),
            (section.half_width, section.side_top),
            (section.roof_half_width, section.roof_height),
            (-section.roof_half_width, section.roof_height),
            (-section.half_width, section.side_top),
            (-section.half_width, floor),
        ]
        return offset_polygon(outer, [wall, wall, trailer.roof_depth, wall, wall, 0.0])

    def passenger_spaces(self, layout: TrailerLayout):
        """Passenger spaces of a trailer: (name, cross section, x start, x end)."""
        section = layout.section
        roof_ceiling = section.roof_height
        duplex_start, duplex_end = layout.duplex_zone
        vestibule_start, vestibule_end = layout.vestibule
        upper = self.interior_section(section, layout.upper_floor, roof_ceiling)
        spaces = [
            (
                "Lower deck",
                self.interior_section(section, layout.lower_floor, layout.lower_deck_ceiling, chamfer=True),
                duplex_start,
                duplex_end,
            ),
            ("Upper deck", upper, duplex_start, duplex_end),
            (
                "Vestibule",
                self.interior_section(section, layout.vestibule_floor, layout.lower_deck_ceiling, chamfer=True),
                vestibule_start,
                vestibule_end,
            ),
        ]
        # At the door end, the upper platform goes on over the vestibule up to the upper deck
        if layout.door_end == "front":
            spaces.append(("Front upper platform", upper, layout.body_front, duplex_start))
            spaces.append(("Rear upper platform", upper, layout.rear_zone_start, layout.body_rear))
        else:
            spaces.append(("Rear upper platform", upper, duplex_end, layout.body_rear))
        return spaces

    def coupler_envelope(self, layout: PowerCarLayout, setback: float) -> Envelope:
        """
        Envelope of the automatic coupler, inside the cover of the nose, for a face plate at a distance from the tip:
        the box inscribed in the cross section of the nose at the front of the coupler, with a clearance, up to the
        first bogie.
        """
        coupler = self.parameters.front_coupler
        shape = NoseShape(layout)
        front = setback - coupler.cone_length
        ratio = max(front, 0.0) / layout.nose_length
        _, bottom, top = shape.station(ratio)
        half_width = shape.half_width(ratio) - coupler.clearance
        rear = layout.front_pivot - 0.5 * (
            self.parameters.motor_bogie.wheelbase + self.parameters.motor_bogie.wheel_diameter
        )
        return Envelope(
            "Inside the nose cover",
            (coupler.clearance, -half_width, bottom + coupler.clearance),
            (rear - 0.2, half_width, top - coupler.clearance),
        )

    def allocate(self) -> Allocation:
        parameters = self.parameters
        trailer = parameters.trailer
        power_car = parameters.power_car
        package = parameters.package
        masses = parameters.masses
        gauge = parameters.gauge
        reductions = self.reductions()
        intermediate = self.trailer_layout(end=False)
        end = self.trailer_layout(end=True)
        power_car_layout = self.power_car_layout()
        section = intermediate.section
        systems = {}

        # Carbodies: in the gauge reduced for their length
        for name, layout, budget in (
            ("Intermediate trailer carbody", intermediate, masses.trailer_carbody_budget),
            ("End trailer carbody", end, masses.end_trailer_carbody_budget),
        ):
            half_width = gauge.outline[2][0] - reductions[name.rsplit(" ", 1)[0].lower()]
            support = Interface(
                "Carbody support",
                ("Carbody", "Bogie"),
                (0, 0, trailer.support_height),
                {"height": trailer.support_height, "span": trailer.secondary_suspension_span},
            )
            systems[name] = SystemAllocation(
                Envelope(
                    name,
                    (layout.body_front, -half_width, gauge.outline[0][1]),
                    (layout.body_rear, half_width, gauge.height),
                ),
                {"Front support": support},
                budget,
            )
        power_car_half_width = gauge.outline[2][0] - reductions["power car"]
        systems["Power car carbody"] = SystemAllocation(
            Envelope(
                "Power car carbody",
                (0.0, -power_car_half_width, gauge.outline[0][1]),
                (power_car.length, power_car_half_width, gauge.height),
            ),
            {},
            masses.power_car_carbody_budget,
        )

        # Bogies: under the end zones, up to the carbody support. Under a trailer, the bogie is given the lower edge of
        # the body above its front end, from its pivot: the swan neck, then the end plate of the underframe, and its
        # largest yaw angle under the body, to keep its clearance along the track
        knee = trailer.end_zone_length - TrailerCarbody.swan_neck_length
        trailer_body = {
            "body edge": [
                (knee, trailer.support_height),
                (trailer.end_zone_length, trailer.sill_top),
                (trailer.end_zone_length, trailer.bottom),
            ],
            "yaw": self.trailer_yaw(),
            "axial clearance": parameters.package.bogie_axial_clearance,
        }
        for name, bogie, support_height, frame_placement, body in (
            ("Trailer bogie", parameters.trailer_bogie, trailer.support_height, d3d.OXYZ, trailer_body),
            ("Motor bogie", parameters.motor_bogie, power_car.support_height, frame(power_car.front_pivot), {}),
        ):
            half_length = 0.5 * (bogie.wheelbase + bogie.wheel_diameter) + 0.1
            x = frame_placement.origin.x
            systems[name] = SystemAllocation(
                Envelope(name, (x - half_length, -1.5, 0.0), (x + half_length, 1.5, support_height)),
                {
                    "Carbody support": Interface(
                        "Carbody support",
                        ("Carbody", name),
                        (x, 0, support_height),
                        {"height": support_height, "span": trailer.secondary_suspension_span, **body},
                    )
                },
                placement=frame_placement,
            )

        # Technical spaces over the bogies, under the upper platforms: air conditioning, and battery in the greffon.
        # Under the platform of the gangway of the intermediate trailers, the air conditioning tells how much the
        # platform can go down
        bottom, top = intermediate.technical_space
        half_width = section.half_width - trailer.wall_depth - 0.05
        start = intermediate.body_front + 0.1
        stop = intermediate.end_zone_length - 0.2
        platform_top = top - trailer.platform_drop
        lowering_left = self.max_platform_drop() - trailer.platform_drop
        systems["HVAC unit"] = SystemAllocation(
            Envelope("Technical space", (start, -half_width, bottom), (stop, half_width, platform_top)),
            {
                "Platform": Interface(
                    "Platform", ("Carbody", "HVAC unit"), (0, 0, platform_top), {"lowering left": lowering_left}
                )
            },
            placement=frame(0.5 * (start + stop), 0, bottom),
        )
        # The end trailers have their door at the rear: their air conditioning goes to the greffon, behind the battery
        start = end.body_front + 0.1
        split = start + trailer.battery_space
        systems["Traction battery"] = SystemAllocation(
            Envelope("Greffon technical space, front", (start, -half_width, bottom), (split, half_width, top)),
            placement=frame(0.5 * (start + split), 0, bottom),
        )
        systems["End trailer HVAC unit"] = SystemAllocation(
            Envelope("Greffon technical space, rear", (split, -half_width, bottom), (stop, half_width, top)),
            placement=frame(0.5 * (split + stop), 0, bottom),
        )

        # Staircase at the door end, in its local frame: from the end wall to the upper deck, between the floors
        stair_half_width = section.half_width - trailer.wall_depth
        systems["Staircase"] = SystemAllocation(
            Envelope(
                "Door end",
                (intermediate.body_front, -stair_half_width, trailer.lower_floor - 0.01),
                (intermediate.duplex_zone[0], stair_half_width, trailer.upper_floor + 0.01),
            ),
        )

        # Doors: the open leaf slides outside the body side, in the gauge reduced at the door position
        for name, layout, reduction_name in (
            ("Intermediate trailer door", intermediate, "intermediate trailer"),
            ("End trailer door", end, "end trailer"),
        ):
            door_x = layout.door_center
            distance_to_pivot = min(door_x, layout.pivot_distance - door_x)
            reduction = gauge.inner_reduction(
                layout.pivot_distance, parameters.trailer_bogie.wheelbase, distance_to_pivot
            )
            allowed_half_width = gauge.outline[2][0] - reduction
            leaf_width = trailer.door_width + 0.1
            threshold = layout.door_threshold
            opening = Interface(
                "Door opening",
                ("Carbody", "Door"),
                (door_x, section.half_width, threshold),
                {
                    "width": trailer.door_width,
                    "height": trailer.door_height,
                    "corner radius": trailer.door_corner_radius,
                },
            )
            systems[name] = SystemAllocation(
                Envelope(
                    name,
                    (door_x - 0.5 * leaf_width, section.half_width - 0.1, threshold - 0.05),
                    (door_x + 1.5 * leaf_width + 0.1, allowed_half_width, threshold + trailer.door_height + 0.1),
                ),
                {"Door opening": opening},
                placement=frame(door_x, section.half_width, threshold),
            )

        # Gangway between two trailers, at the upper deck level
        gap = self.articulation_gap()
        platform = intermediate.platform_floor
        passage = Interface(
            "Gangway passage",
            ("Carbody", "Gangway"),
            (0, 0, platform),
            {"width": trailer.gangway_width, "height": trailer.gangway_height, "length": gap},
        )
        systems["Gangway"] = SystemAllocation(
            Envelope(
                "Gangway",
                (-0.5 * gap, -0.8, platform - 0.05),
                (0.5 * gap, 0.8, trailer.roof_height - trailer.roof_depth),
            ),
            {"Gangway passage": passage},
            placement=frame(0, 0, platform),
        )

        # Power car: transformer under the body between the bogies, cabinets in the machine room, pantograph
        bogie = parameters.motor_bogie
        bogie_half_length = 0.5 * (bogie.wheelbase + bogie.wheel_diameter) + package.bogie_clearance
        start = power_car.front_pivot + bogie_half_length
        stop = power_car.front_pivot + power_car.pivot_distance - bogie_half_length
        under_frame = power_car.support_height - 0.05
        systems["Main transformer"] = SystemAllocation(
            Envelope("Under the body", (start, -1.15, gauge.outline[0][1] + 0.1), (stop, 1.15, under_frame)),
            placement=frame(0.5 * (start + stop), 0, under_frame - parameters.transformer.height),
        )
        floor = power_car_layout.floor_height
        # The electrical equipment starts behind the cab partition, and leaves the rear end to the service staircase
        machine_room_start = power_car.cab_length + power_car.cab_partition_thickness + 0.1
        power_car_section = power_car_layout.section
        machine_room_half_width = power_car_section.half_width - trailer.wall_depth
        rear_wall = power_car.length - PowerCarCarbody.wall_thickness
        service_start = rear_wall - power_car.service_stair_space
        systems["Traction equipment"] = SystemAllocation(
            Envelope(
                "Machine room",
                (machine_room_start, -machine_room_half_width, floor),
                (service_start, machine_room_half_width, power_car.flat_roof_height - PowerCarCarbody.wall_thickness),
            ),
            placement=frame(machine_room_start, 0, floor),
        )
        # Service staircase at the rear end, from the gangway to the end trailer down to the corridor of the machine
        # room: under the recessed flat roof, or under the profile of the trainset behind the recess
        recessed = power_car_layout.recess_end > service_start
        roof_inner = (power_car.flat_roof_height if recessed else power_car_section.roof_height) - (
            PowerCarCarbody.wall_thickness
        )
        systems["Service staircase"] = SystemAllocation(
            Envelope(
                "Rear end of the machine room",
                (service_start, -machine_room_half_width, floor),
                (rear_wall, machine_room_half_width, roof_inner),
            ),
            placement=reversed_frame(rear_wall),
        )
        # Automatic coupler at the front, hidden by the cover of the nose
        systems["Front coupler"] = SystemAllocation(
            self.coupler_envelope(power_car_layout, power_car.coupler_setback),
            placement=frame(power_car.coupler_setback, 0, parameters.front_coupler.height),
        )
        # The lowered pantograph stays under the profile of the trainset, on the recessed flat roof, between the
        # lateral fairings (and in the gauge)
        roof, profile_top = power_car.flat_roof_height, power_car_section.roof_height
        pantograph_half_width = min(
            power_car.roof_recess_half_width, gauge.half_width(profile_top) - reductions["power car"]
        )
        systems["Pantograph"] = SystemAllocation(
            Envelope(
                "Recessed roof",
                (power_car_layout.pantograph_opening[0], -pantograph_half_width, roof),
                (power_car_layout.pantograph_opening[1], pantograph_half_width, profile_top),
            ),
            # Raised, the pan head touches the contact wire of the catenary
            {
                "Contact wire": Interface(
                    "Contact wire",
                    ("Pantograph", "Catenary"),
                    (power_car.pantograph_position, 0, parameters.catenary.contact_wire_height),
                    {"height above the roof": parameters.catenary.contact_wire_height - roof},
                )
            },
            placement=frame(power_car.pantograph_position, 0, roof),
        )

        # Link to the end trailer, behind the power car: drawbar and buffers under the floor, fairing of the gap
        gap = parameters.composition.coupling_gap
        coupling = Interface(
            "Coupling",
            ("Power car", "End trailer"),
            (power_car.length, 0, power_car.support_height + 0.16),
            {"gap": gap, "height": power_car.support_height + 0.16, "fairing bottom": trailer.support_height},
        )
        half_width = power_car_section.half_width
        systems["Power car coupling"] = SystemAllocation(
            Envelope(
                "Gap to the end trailer",
                (power_car.length, -half_width, trailer.support_height - 0.05),
                (power_car.length + gap, half_width, power_car_section.roof_height),
            ),
            {"Coupling": coupling},
            placement=frame(power_car.length),
        )
        # Gangway of the crew to the end trailer, inside the fairing of the coupling, at the level of the upper floor
        # of the trailer, over its own bogie
        gangway_floor = trailer.upper_floor
        fairing = parameters.coupling.fairing_inset + parameters.coupling.fairing_depth
        passage = Interface(
            "Gangway passage",
            ("Power car", "End trailer"),
            (power_car.length + 0.5 * gap, 0, gangway_floor),
            {"width": trailer.gangway_width, "height": power_car.gangway_height, "length": gap},
        )
        systems["Power car gangway"] = SystemAllocation(
            Envelope(
                "Inside the coupling fairing",
                (power_car.length, -0.8, gangway_floor - 0.05),
                (power_car.length + gap, 0.8, power_car_section.roof_height - fairing),
            ),
            {"Gangway passage": passage},
            placement=frame(power_car.length + 0.5 * gap, 0, gangway_floor),
        )

        spaces = {
            "intermediate trailer": self.passenger_spaces(intermediate),
            "end trailer": self.passenger_spaces(end),
        }
        return Allocation(intermediate, end, power_car_layout, reductions, systems, spaces)

    # Resolution of the design issues

    def resolve(self, issues: list[DesignIssue]) -> list[str]:
        """
        Changes the architecture parameters to resolve the design issues, returns the changes made.

        Rules of the architect:

        - the bogies need a higher carbody support: the support (and the end underframes) go up;
        - the space over the bogies is too low for the air conditioning: the upper floor goes up, if the upper deck
          keeps its headroom under the roof;
        - the transformer is too long for the space between the bogies of the power car: the bogies move apart, if
          the rear overhang still holds the bogie;
        - the gangway is too high for the space under the roof: its passage is lowered, down to its minimum height;
          the same for the gangway between the power car and the end trailer, inside the fairing of the coupling;
        - the service staircase of the power car lacks headroom under the recessed flat roof: the recess ends behind
          the opening of the pantograph, the roof following the profile of the trainset over the staircase;
        - the coupler does not fit in the cover of the nose: it moves back, to the next centimetre where the nose is
          wide and high enough for it;
        - the lowered pantograph hits the lateral fairings of the power car roof: the recess widens, as long as the
          fairings keep a width on the body sides;
        - the staircase sets the position of the doors, just beyond the foot of its flight: the doors move there, and
          the vestibule follows them;
        - the trailer bogie turned in the smallest curve has too much or too little clearance along the track to the
          body going down: the end zones over the bogies shorten or lengthen.
        """
        parameters = self.parameters
        trailer = parameters.trailer
        power_car = parameters.power_car
        changes = []
        by_system = {}
        for issue in issues:
            by_system.setdefault(issue.system, []).append(issue)

        bogie_issues = [issue for issue in by_system.get("Trailer bogie", []) if issue.quantity == "height"]
        if bogie_issues:
            height = round_up(max(issue.required for issue in bogie_issues))
            changes.append(f"trailer support height {trailer.support_height * 1000:.0f} -> {height * 1000:.0f} mm")
            trailer.support_height = height

        clearance_issues = [
            issue for issue in by_system.get("Trailer bogie", []) if issue.quantity == "axial clearance"
        ]
        if clearance_issues:
            # The body goes down as close to the turned bogie as its clearance allows, to the next centimetre
            shift = max(issue.required - issue.allocated for issue in clearance_issues)
            length = round_up(trailer.end_zone_length + shift, 0.01)
            changes.append(f"trailer end zone {trailer.end_zone_length * 1000:.0f} -> {length * 1000:.0f} mm")
            trailer.end_zone_length = length

        # Under the platforms of the gangways, the air conditioning sets their height: they go down to the top of the
        # unit, to the centimetre below, or up when the unit needs more height, before the upper floor
        platform_issues = [
            issue
            for issue in by_system.get("HVAC unit", [])
            if issue.quantity == "height left above" or (issue.quantity == "zmax" and trailer.platform_drop > 0)
        ]
        excess = 0.0
        if platform_issues:
            issue = platform_issues[0]
            if issue.quantity == "height left above":
                drop = min(
                    trailer.platform_drop + math.floor(issue.allocated / 0.01 + 1e-9) * 0.01, self.max_platform_drop()
                )
            else:
                needed = round_up(issue.required - issue.allocated, 0.01)
                drop = max(0.0, trailer.platform_drop - needed)
                excess = needed - (trailer.platform_drop - drop)
            changes.append(
                f"platform of the gangways {trailer.platform_drop * 1000:.0f} -> {drop * 1000:.0f} mm under the upper"
                " floor"
            )
            trailer.platform_drop = drop

        hvac_issues = [
            issue
            for name in ("HVAC unit", "End trailer HVAC unit")
            for issue in by_system.get(name, [])
            if issue.quantity == "zmax" and not (name == "HVAC unit" and platform_issues)
        ]
        if hvac_issues or excess > 0:
            rise = round_up(max([issue.required - issue.allocated for issue in hvac_issues] + [excess]))
            upper_headroom = trailer.roof_height - trailer.roof_depth - (trailer.upper_floor + rise)
            if upper_headroom >= parameters.package.min_upper_headroom:
                changes.append(
                    f"upper floor {trailer.upper_floor * 1000:.0f} -> {(trailer.upper_floor + rise) * 1000:.0f} mm"
                )
                trailer.upper_floor += rise

        transformer_issues = [issue for issue in by_system.get("Main transformer", []) if issue.quantity[0] == "x"]
        if transformer_issues:
            extension = round_up(2 * max(abs(issue.required - issue.allocated) for issue in transformer_issues), 0.05)
            pivot_distance = power_car.pivot_distance + extension
            bogie = parameters.motor_bogie
            rear_overhang = power_car.length - power_car.front_pivot - pivot_distance
            if rear_overhang >= 0.5 * (bogie.wheelbase + bogie.wheel_diameter) + parameters.package.bogie_clearance:
                changes.append(
                    f"power car pivot distance {power_car.pivot_distance * 1000:.0f} -> {pivot_distance * 1000:.0f} mm"
                )
                power_car.pivot_distance = pivot_distance
        gangway_issues = [issue for issue in by_system.get("Gangway", []) if issue.quantity == "zmax"]
        if gangway_issues:
            height = trailer.gangway_height - round_up(
                max(issue.required - issue.allocated for issue in gangway_issues)
            )
            if height >= parameters.package.min_gangway_height:
                changes.append(f"gangway passage height {trailer.gangway_height * 1000:.0f} -> {height * 1000:.0f} mm")
                trailer.gangway_height = height
        power_car_gangway_issues = [
            issue for issue in by_system.get("Power car gangway", []) if issue.quantity == "zmax"
        ]
        if power_car_gangway_issues:
            height = power_car.gangway_height - round_up(
                max(issue.required - issue.allocated for issue in power_car_gangway_issues)
            )
            if height >= parameters.package.min_gangway_height:
                changes.append(
                    f"power car gangway passage height {power_car.gangway_height * 1000:.0f} -> {height * 1000:.0f} mm"
                )
                power_car.gangway_height = height
        service_issues = [issue for issue in by_system.get("Service staircase", []) if issue.quantity == "zmax"]
        if service_issues:
            recess_end = (
                power_car.pantograph_position + 0.5 * power_car.pantograph_opening_length + PowerCarCarbody.ramp_length
            )
            current = power_car.length if power_car.roof_recess_end is None else power_car.roof_recess_end
            if recess_end < current:
                changes.append(f"power car roof recess end {current * 1000:.0f} -> {recess_end * 1000:.0f} mm")
                power_car.roof_recess_end = recess_end

        if by_system.get("Front coupler"):
            layout = self.power_car_layout()
            minimum, maximum = parameters.front_coupler.occupied_bounds()
            setback = power_car.coupler_setback
            while setback < power_car.nose_cover_length:
                setback = round_up(setback + 0.01, 0.01)
                placed = placed_bounds(minimum, maximum, frame(setback, 0, parameters.front_coupler.height))
                if not self.coupler_envelope(layout, setback).overflows(*placed):
                    break
            changes.append(
                f"power car coupler setback {power_car.coupler_setback * 1000:.0f} -> {setback * 1000:.0f} mm"
            )
            power_car.coupler_setback = setback

        door_issues = [issue for issue in by_system.get("Staircase", []) if issue.quantity == "door start"]
        if door_issues:
            # The doors move where the staircase asks, towards the middle or the end of the car, to the next
            # centimetre, and the vestibule follows them
            shift = max(issue.required - issue.allocated for issue in door_issues)
            offset = round_up(trailer.door_offset + shift, 0.01)
            vestibule = offset + trailer.door_width + trailer.vestibule_margin
            changes.append(
                f"door offset {trailer.door_offset * 1000:.0f} -> {offset * 1000:.0f} mm, vestibule"
                f" {trailer.vestibule_length * 1000:.0f} -> {vestibule * 1000:.0f} mm"
            )
            trailer.door_offset, trailer.vestibule_length = offset, vestibule

        pantograph_issues = [issue for issue in by_system.get("Pantograph", []) if issue.quantity[0] == "y"]
        if pantograph_issues:
            half_width = round_up(max(abs(issue.required) for issue in pantograph_issues) + 0.03)
            # The lateral fairings must keep a width on each side of the body
            if half_width <= self.trailer_section().half_width - 0.3:
                changes.append(
                    f"roof recess half width {power_car.roof_recess_half_width * 1000:.0f} -> {half_width * 1000:.0f} mm"
                )
                power_car.roof_recess_half_width = half_width
        return changes

    # Constraints of the architecture

    def constraints(self, allocation: Allocation) -> list[Constraint]:
        parameters = self.parameters
        trailer = parameters.trailer
        package = parameters.package
        layout = allocation.intermediate_trailer
        section = layout.section
        gauge = parameters.gauge
        wheelbase = parameters.trailer_bogie.wheelbase
        sampled = section.sampled_points()
        upper_space = self.interior_section(section, layout.upper_floor, section.roof_height)
        head_z = layout.upper_floor + package.head_height
        upper_width = 2 * interpolate_half_width(upper_space, head_z)
        upper_ceiling = section.roof_height - trailer.roof_depth
        constraints = [
            Constraint(
                "Lower deck headroom", layout.lower_deck_ceiling - layout.lower_floor, package.min_lower_headroom
            ),
            Constraint("Upper deck headroom", upper_ceiling - layout.upper_floor, package.min_upper_headroom),
            Constraint("Upper deck width at head height", upper_width, package.min_upper_width_at_head),
            Constraint(
                "Step from the platform to the door",
                layout.door_threshold - package.platform_height,
                0.0,
                package.max_step,
            ),
            Constraint(
                "Intermediate trailer pivot distance (curves)",
                layout.pivot_distance,
                0.0,
                gauge.max_pivot_distance(sampled, wheelbase),
            ),
            Constraint(
                "End trailer pivot distance (curves)",
                allocation.end_trailer.pivot_distance,
                0.0,
                gauge.max_pivot_distance(sampled, wheelbase, parameters.composition.end_trailer_overhang),
            ),
        ]
        constraints.append(
            Constraint(
                "Vestibule headroom, under the upper floor",
                layout.lower_deck_ceiling - layout.vestibule_floor,
                package.min_vestibule_headroom,
            )
        )
        inner_half_width = layout.section.half_width - parameters.trailer.wall_depth
        constraints.append(
            Constraint(
                "Upper floor passage between the door head casings",
                2 * (inner_half_width - layout.door_head_depth),
                package.min_upper_passage_width,
            )
        )
        constraints.append(
            Constraint(
                "Headroom in front of the doors, under the door head casings",
                layout.door_threshold + layout.door_height - layout.vestibule_floor,
                package.min_vestibule_headroom,
            )
        )
        constraints.append(
            Constraint(
                "Gap between the trailer end walls, inner side of the smallest curve",
                self.articulation_inner_gap(self.articulation_gap()),
                package.articulation_clearance,
            )
        )
        return constraints


def interpolate_half_width(points: list[tuple[float, float]], height: float) -> float:
    """Half width of a polygon given by (y, z) points at a height, on its right-hand side."""
    right = [(y, z) for y, z in points if y > 0]
    right.sort(key=lambda point: point[1])
    for (y1, z1), (y2, z2) in zip(right, right[1:]):
        if z1 <= height <= z2 and z2 > z1:
            return y1 + (y2 - y1) * (height - z1) / (z2 - z1)
    return right[-1][0]


# ======================================================================================================================
# Step 2: design of the systems in their allocations
# ======================================================================================================================


def nose_lower_edge(layout: PowerCarLayout):
    """
    Height of the lower edge of the nose skin along the first bogie of a power car, as a function of the position from
    the bogie pivot: the fairings of this bogie are cut along it. There is no limit behind the nose.
    """
    shape = NoseShape(layout)

    def height(x: float) -> float:
        ratio = (layout.front_pivot + x) / layout.nose_length
        return shape.station(ratio)[1] if 0.0 <= ratio <= 1.0 else math.inf

    return height


def roof_inner_profile(section: BodySection, trailer: TrailerParameters) -> list[tuple[float, float]]:
    """(y, z) points of the inner face of the roof, from the axis to the side wall: the section offset inwards."""
    outer = [
        (section.half_width, section.side_top - 1.0),
        (section.half_width, section.side_top),
        (section.roof_half_width, section.roof_height),
        (-section.roof_half_width, section.roof_height),
    ]
    inner = offset_polygon(
        outer + [(-section.half_width, section.side_top), (-section.half_width, section.side_top - 1.0)],
        [trailer.wall_depth, trailer.wall_depth, trailer.roof_depth, trailer.wall_depth, trailer.wall_depth, 0.0],
    )
    return sorted((abs(y), z) for y, z in inner[1:3])


def cabinet_rows(cabinets: list[Equipment]) -> list[list[tuple[str, float]]]:
    """
    Arrangement of the cabinets along both sides of the corridor of the machine room: a traction converter, a cooling
    unit and a motor blower on each side, then the other cabinets on the shorter side.
    """
    rows = [[], []]
    paired = [cabinet for cabinet in cabinets if cabinet.name in ("Traction converter", "Cooling unit", "Motor blower")]
    others = [cabinet for cabinet in cabinets if cabinet not in paired]
    for i, cabinet in enumerate(paired):
        rows[i % 2].append((cabinet.name, cabinet.length))
    for cabinet in sorted(others, key=lambda cabinet: -cabinet.length):
        shorter = min(rows, key=lambda row: sum(length for _, length in row))
        shorter.append((cabinet.name, cabinet.length))
    return rows


def design_systems(allocation: Allocation, parameters: TrainParameters) -> dict:
    """Designs each system in its envelope, at its detail level."""
    levels = parameters.levels
    systems = allocation.systems
    gauge = parameters.gauge
    reductions = allocation.reductions
    power_car_layout = allocation.power_car
    machine_room_half_width = power_car_layout.section.half_width - parameters.trailer.wall_depth
    cabinet_width = machine_room_half_width - 0.5 * power_car_layout.corridor_width - 0.05

    # Summary electrical design of the traction chain, sized for the loaded mass allowed by the axle loads: it gives
    # the dimensions and the masses of the equipment the power cars must accommodate
    masses = parameters.masses
    number_bogies = 4 + parameters.composition.number_intermediate_trailers + 3
    technology = parameters.traction_technology
    chain = TractionChain(
        parameters.traction_needs,
        technology,
        2 * number_bogies * masses.max_axle_load,
        motored_axles=8,
        motored_axle_load=masses.max_axle_load,
        transformer_section=(parameters.transformer.width, parameters.transformer.height),
    )
    motor = chain.equipment("bogie")[0]
    motor_bogie = replace(
        parameters.motor_bogie, motor_diameter=motor.width, motor_length=motor.length, motor_mass=motor.mass
    )
    transformer = replace(
        parameters.transformer,
        rated_power=chain.transformer_rating / 1e6,
        specific_volume=1000 * technology.transformer_specific_volume,
        specific_mass=1000 * technology.transformer_specific_mass,
    )
    cabinets = chain.equipment("machine room")
    power_car_carbody = PowerCarCarbody(
        power_car_layout, gauge, reductions["power car"], systems["Power car carbody"], levels.power_car_carbody
    )

    designs = {
        "Traction chain": TractionChainDesign(chain),
        "Intermediate trailer carbody": TrailerCarbody(
            allocation.intermediate_trailer,
            gauge,
            reductions["intermediate trailer"],
            systems["Intermediate trailer carbody"],
            levels.trailer_carbody,
            name="Intermediate trailer carbody",
        ),
        "End trailer carbody": TrailerCarbody(
            allocation.end_trailer,
            gauge,
            reductions["end trailer"],
            systems["End trailer carbody"],
            levels.trailer_carbody,
            name="End trailer carbody",
        ),
        "Power car carbody": power_car_carbody,
        "Trailer bogie": Bogie(
            parameters.trailer_bogie, systems["Trailer bogie"], levels.bogies, "Carbody support", name="Trailer bogie"
        ),
        "Motor bogie": Bogie(motor_bogie, systems["Motor bogie"], levels.bogies, "Carbody support", name="Motor bogie"),
        # The first bogie of a power car is under the nose: its fairings are cut along the lower edge of the nose
        "Front motor bogie": Bogie(
            motor_bogie,
            systems["Motor bogie"],
            levels.bogies,
            "Carbody support",
            nose_lower_edge(power_car_layout),
            name="Front motor bogie",
        ),
        "Traction battery": TractionBattery(parameters.battery, systems["Traction battery"], levels.equipment),
        "Intermediate trailer door": AccessDoor(
            parameters.door, systems["Intermediate trailer door"], levels.equipment, name="Intermediate trailer door"
        ),
        "End trailer door": AccessDoor(
            parameters.door, systems["End trailer door"], levels.equipment, name="End trailer door"
        ),
        "Gangway": Gangway(parameters.gangway, systems["Gangway"], levels.equipment),
        "Power car gangway": Gangway(
            parameters.gangway, systems["Power car gangway"], levels.equipment, name="Power car gangway"
        ),
        "Power car coupling": PowerCarCoupling(
            parameters.coupling,
            allocation.intermediate_trailer.section,
            systems["Power car coupling"],
            levels.equipment,
        ),
        "Main transformer": MainTransformer(transformer, systems["Main transformer"], levels.equipment),
        "Traction equipment": TractionEquipment(
            parameters.traction_equipment,
            cabinet_rows(cabinets),
            sum(cabinet.mass for cabinet in cabinets),
            cabinet_width,
            power_car_layout.corridor_width,
            {cabinet.name: cabinet.airflow for cabinet in cabinets if cabinet.airflow > 0},
            tuple((y, z - power_car_layout.floor_height) for y, z in power_car_carbody.machine_room_roof_side()),
            systems["Traction equipment"],
            levels.equipment,
        ),
        "Pantograph": Pantograph(parameters.pantograph, systems["Pantograph"], levels.equipment),
        "Front coupler": ScharfenbergCoupler(parameters.front_coupler, systems["Front coupler"], levels.equipment),
    }
    # Service staircase of the power car, from the landing of the gangway to the end trailer down to the corridor
    floor, width, _ = power_car_layout.gangway
    designs["Service staircase"] = ServiceStaircase(
        parameters.stairs,
        ServiceStairLayout(floor=power_car_layout.floor_height, landing_floor=floor, landing_width=width),
        systems["Service staircase"],
        levels.equipment,
    )
    # Staircase at the door end of the trailers, designed on the end underframe of the intermediate trailer (the same
    # at the door end of the end trailers): it gives the stairwell to the upper floor of both carbodies
    intermediate = allocation.intermediate_trailer
    intermediate_carbody = designs["Intermediate trailer carbody"]
    local = intermediate_carbody.door_end_local()
    section = intermediate.section
    stair_layout = StairLayout(
        vestibule_floor=intermediate.vestibule_floor,
        upper_floor=intermediate.upper_floor,
        upper_floor_underside=intermediate.lower_deck_ceiling,
        upper_floor_bottom=intermediate_carbody.upper_floor_bottom,
        platform_floor=intermediate.platform_floor,
        platform_end=intermediate.end_zone_length - intermediate.platform_transition_length,
        end_wall=local["end wall"],
        vestibule_end=local["vestibule end"],
        underframe_top=intermediate_carbody.underframe_top_line(),
        door_threshold=intermediate.door_threshold,
        door_range=(local["door start"], local["door end"]),
        side_half_width=section.half_width - parameters.trailer.wall_depth,
        bench_inner_y=section.bottom_half_width - 0.1,
        door_head_depth=intermediate.door_head_depth,
        casing_wall=intermediate.casing_wall,
        roof_inner=roof_inner_profile(section, parameters.trailer),
    )
    staircase = Staircase(parameters.stairs, stair_layout, systems["Staircase"], levels.equipment)
    designs["Staircase"] = staircase
    for name in ("Intermediate trailer carbody", "End trailer carbody"):
        designs[name].stairwell = staircase.stairwell()
        designs[name].landing_casing = staircase.landing_casing()
        designs[name].stair_exit = staircase.exit_strip()
        designs[name].stair_partition_face = staircase.partition_face()

    # Air conditioning of each kind of trailer, sized by its heat balance on its carbody, at its end without door
    for name, carbody_name in (
        ("HVAC unit", "Intermediate trailer carbody"),
        ("End trailer HVAC unit", "End trailer carbody"),
    ):
        load = HvacLoad(
            parameters.hvac_specification, parameters.hvac_technology, *designs[carbody_name].thermal_geometry()
        )
        designs[name] = HvacUnit(load, systems[name], levels.equipment, name=name)

    # The same pantograph raised to the contact wire: its reach is checked
    contact_wire = systems["Pantograph"].interfaces["Contact wire"].values["height above the roof"]
    designs["Raised pantograph"] = designs["Pantograph"].deployed(contact_wire)
    return designs


# ======================================================================================================================
# Integration: cars and trainset
# ======================================================================================================================


# The volumes of the architecture (envelopes of the systems, passenger spaces) are left out of the 3D views: set to True
# to show them as transparent volumes over the designs
SHOW_ARCHITECTURE_VOLUMES = False


class PassengerSpace(SectionExtrusion):
    """Passenger space, shown as a transparent volume: the interior is not designed at this stage."""

    def __init__(self, name: str, section: list, start: float, end: float):
        super().__init__(polygon(section), [], end - start, color=(0.95, 0.75, 0.3), name=name)
        self.alpha = 0.12


class Trailer(SubAssembly):
    """Trailer: carbody, air conditioning, doors, passenger spaces, and for an end trailer its bogie and battery."""

    def __init__(self, layout: TrailerLayout, carbody, designs: dict, allocation: Allocation, end: bool, name: str):
        super().__init__(name)
        self.layout = layout
        self.carbody = carbody
        self.end = end
        self.designs = designs
        self.allocation = allocation
        spaces = allocation.passenger_spaces["end trailer" if end else "intermediate trailer"]
        self.spaces = [
            (PassengerSpace(space_name, section, start, stop), start) for space_name, section, start, stop in spaces
        ]

    def children(self):
        layout = self.layout
        door = self.designs["End trailer door" if self.end else "Intermediate trailer door"]
        door_placement = door.allocation.placement
        door_x, door_y, door_z = door_placement.origin
        # The staircase is designed for a door end at the front: it is placed with a half turn for a door at the rear
        door_end_frame = d3d.OXYZ if layout.door_end == "front" else reversed_frame(layout.pivot_distance)
        children = [
            (self.carbody, d3d.OXYZ),
            (door, door_placement),
            (door, reversed_frame(door_x, -door_y, door_z)),
            (self.designs["Staircase"], door_end_frame),
        ]
        # Air conditioning at the end without door: placed with a half turn at the rear of an intermediate trailer,
        # in the greffon of an end trailer, behind the battery
        if self.end:
            hvac = self.designs["End trailer HVAC unit"]
            hvac_placement = hvac.allocation.placement
        else:
            hvac = self.designs["HVAC unit"]
            hvac_x, _, hvac_z = hvac.allocation.placement.origin
            hvac_placement = reversed_frame(layout.pivot_distance - hvac_x, 0, hvac_z)
        children.append((hvac, hvac_placement))
        # Ventilation grilles on both body sides, facing the equipment behind them, over the bogies. They are set in
        # the body side, standing out of it by 4 mm
        half_width = layout.section.half_width - 0.002
        hvac_length, _, hvac_height = hvac.sizes
        hvac_grille_height = hvac_height - 0.25
        hvac_grille = VentilationGrille(min(1.2, hvac_length - 0.2), hvac_grille_height, name="HVAC grille")
        hvac_x, _, hvac_z = hvac_placement.origin
        grille_z = hvac_z + 0.5 * hvac_height
        grilles = [(hvac_grille, hvac_x, grille_z)]
        if self.end:
            battery = self.designs["Traction battery"]
            children.append((self.designs["Trailer bogie"], d3d.OXYZ))
            children.append((battery, battery.allocation.placement))
            # The grille of the battery is aligned with the grille of the air conditioning: same bottom and top edges
            battery_grille = VentilationGrille(battery.sizes[0] - 0.2, hvac_grille_height, name="Battery grille")
            grilles.append((battery_grille, battery.allocation.placement.origin.x, grille_z))
        for grille, x, z in grilles:
            children.extend((grille, frame(x, side * half_width, z)) for side in (-1, 1))
        if SHOW_ARCHITECTURE_VOLUMES:
            children.extend((space, frame(start)) for space, start in self.spaces)
        return children


class PowerCar(SubAssembly):
    """
    Power car: carbody, motor bogies, transformer, machine room cabinets, coupling and pantograph, lowered or raised,
    gangway to the end trailer and service staircase.
    """

    def __init__(self, layout: PowerCarLayout, designs: dict, pantograph_raised: bool, name: str = "Power car"):
        super().__init__(name)
        self.layout = layout
        self.designs = designs
        self.pantograph = designs["Raised pantograph" if pantograph_raised else "Pantograph"]

    def children(self):
        designs = self.designs
        children = [
            (designs["Power car carbody"], d3d.OXYZ),
            (designs["Front motor bogie"], frame(self.layout.front_pivot)),
            (designs["Motor bogie"], frame(self.layout.rear_pivot)),
            *[
                (designs[name], designs[name].allocation.placement)
                for name in (
                    "Main transformer",
                    "Traction equipment",
                    "Power car coupling",
                    "Power car gangway",
                    "Service staircase",
                    "Front coupler",
                )
            ],
            (self.pantograph, designs["Pantograph"].allocation.placement),
        ]
        # Ventilation grilles on the body sides, facing the cooling units and the motor blowers of the machine room,
        # sized by their airflow
        equipment = designs["Traction equipment"]
        machine_room = equipment.allocation.placement.origin
        half_width = self.layout.section.half_width - 0.002
        grilles = {}
        for name in equipment.airflows:
            length, height, z = equipment.grille(name)
            grilles[name] = (VentilationGrille(length, height, name=f"{name} grille"), z)
        for name, side, x, length in equipment.cabinets():
            if name in grilles:
                grille, z = grilles[name]
                children.append(
                    (grille, frame(machine_room.x + x + 0.5 * length, side * half_width, machine_room.z + z))
                )
        return children


class Trainset(SubAssembly):
    """
    Trainset: power car, end trailer, intermediate trailers, end trailer, power car. The Jacobs bogies and the
    gangways are shared by two trailers: they belong to the trainset, placed on the pivots.
    """

    def __init__(self, parameters: TrainParameters, allocation: Allocation, designs: dict, name: str = "Trainset"):
        super().__init__(name)
        self.parameters = parameters
        self.allocation = allocation
        self.designs = designs
        # In 25 kV, the trainset runs with the pantograph of one power car raised, the trailing one here
        self.leading_power_car = PowerCar(allocation.power_car, designs, False, name="Leading power car")
        self.trailing_power_car = PowerCar(allocation.power_car, designs, True, name="Trailing power car")
        self.end_trailer = Trailer(
            allocation.end_trailer, designs["End trailer carbody"], designs, allocation, end=True, name="End trailer"
        )
        self.intermediate_trailer = Trailer(
            allocation.intermediate_trailer,
            designs["Intermediate trailer carbody"],
            designs,
            allocation,
            end=False,
            name="Intermediate trailer",
        )

    @property
    def pivots(self) -> dict[str, list[float]]:
        """X of the pivots: own bogies of the end trailers, and Jacobs bogies."""
        composition = self.parameters.composition
        power_car_length = self.allocation.power_car.length
        first = power_car_length + composition.coupling_gap + composition.end_trailer_overhang
        jacobs = [first + composition.end_trailer_pivot_distance]
        for _ in range(composition.number_intermediate_trailers):
            jacobs.append(jacobs[-1] + composition.trailer_pivot_distance)
        last = jacobs[-1] + composition.end_trailer_pivot_distance
        return {"end": [first, last], "jacobs": jacobs}

    @property
    def length(self) -> float:
        composition = self.parameters.composition
        return (
            self.pivots["end"][1]
            + composition.end_trailer_overhang
            + composition.coupling_gap
            + self.allocation.power_car.length
        )

    def children(self):
        pivots = self.pivots
        first, last = pivots["end"]
        jacobs = pivots["jacobs"]
        children = [
            (self.leading_power_car, d3d.OXYZ),
            (self.end_trailer, frame(first)),
            (self.end_trailer, reversed_frame(last)),
            (self.trailing_power_car, reversed_frame(self.length)),
        ]
        children.extend((self.intermediate_trailer, frame(x)) for x in jacobs[:-1])
        gangway = self.designs["Gangway"]
        gangway_z = gangway.allocation.placement.origin.z
        for x in jacobs:
            children.append((self.designs["Trailer bogie"], frame(x)))
            children.append((gangway, frame(x, 0, gangway_z)))
        return children

    # Masses and axle loads

    def trailer_masses(self, end: bool) -> list[tuple[float, float]]:
        """(mass, x) of the trailer components carried by its two pivots, payload included, in the trailer frame."""
        parameters = self.parameters
        masses = parameters.masses
        layout = self.allocation.end_trailer if end else self.allocation.intermediate_trailer
        designs = self.designs
        carbody = designs["End trailer carbody" if end else "Intermediate trailer carbody"]
        body_center = 0.5 * (layout.body_front + layout.body_rear)
        door = designs["End trailer door" if end else "Intermediate trailer door"]
        # One air conditioning unit, at the end without door: at the rear of an intermediate trailer (placed with a
        # half turn), in the greffon of an end trailer
        if end:
            hvac = designs["End trailer HVAC unit"]
            hvac_x = hvac.allocation.placement.origin.x
        else:
            hvac = designs["HVAC unit"]
            hvac_x = layout.pivot_distance - hvac.allocation.placement.origin.x
        items = [
            (carbody.mass(), body_center),
            (masses.trailer_fittings, body_center),
            (parameters.trailer.seats * masses.passenger_mass, sum(layout.duplex_zone) / 2),
            (hvac.mass(), hvac_x),
            (2 * door.mass(), layout.door_center),
        ]
        if end:
            battery = designs["Traction battery"]
            items.append((battery.mass(), battery.allocation.placement.origin.x))
        return items

    @staticmethod
    def pivot_loads(items, pivot_distance: float) -> tuple[float, float]:
        """Loads on the front and rear pivots of a car, from the balance of its masses."""
        total = sum(mass for mass, _ in items)
        rear = sum(mass * x for mass, x in items) / pivot_distance
        return total - rear, rear

    def axle_loads(self) -> dict[str, float]:
        """Largest axle load of each kind of bogie, loaded trainset, in kg."""
        composition = self.parameters.composition
        designs = self.designs
        trailer_bogie = designs["Trailer bogie"].mass()
        gangway = designs["Gangway"].mass()
        end_front, end_rear = self.pivot_loads(self.trailer_masses(True), composition.end_trailer_pivot_distance)
        front, rear = self.pivot_loads(self.trailer_masses(False), composition.trailer_pivot_distance)
        return {
            "Power car bogies": 0.25 * self.power_car_mass(),
            "End trailer bogie": 0.5 * (end_front + trailer_bogie),
            "Jacobs bogie next to an end trailer": 0.5 * (end_rear + front + trailer_bogie + gangway),
            "Jacobs bogie between intermediate trailers": 0.5 * (rear + front + trailer_bogie + gangway),
        }

    def power_car_mass(self) -> float:
        designs = self.designs
        return (
            designs["Power car carbody"].mass()
            + 2 * designs["Motor bogie"].mass()
            + sum(
                designs[name].mass()
                for name in (
                    "Main transformer",
                    "Traction equipment",
                    "Pantograph",
                    "Power car gangway",
                    "Front coupler",
                )
            )
            + self.parameters.masses.power_car_fittings
        )

    def mass_in_service(self) -> float:
        """Mass of the trainset without the passengers."""
        composition = self.parameters.composition
        payload = self.parameters.trailer.seats * self.parameters.masses.passenger_mass
        trailers = sum(mass for mass, _ in self.trailer_masses(False)) - payload
        end_trailers = sum(mass for mass, _ in self.trailer_masses(True)) - payload
        number_jacobs = composition.number_intermediate_trailers + 1
        return (
            2 * self.power_car_mass()
            + composition.number_intermediate_trailers * trailers
            + 2 * end_trailers
            + (number_jacobs + 2) * self.designs["Trailer bogie"].mass()
            + number_jacobs * self.designs["Gangway"].mass()
            + 2 * self.designs["Power car coupling"].mass()
        )

    def nose_constraints(self) -> list[Constraint]:
        """
        The sides of the nose must contain the first bogie when it pivots under the body in the smallest curve:
        margin between the sides of the nose and the outer points of the bogie which are above the lower edge of the
        nose, the bogie turned by its yaw angle.
        """
        layout = self.allocation.power_car
        bogie = self.designs["Front motor bogie"]
        shape = NoseShape(layout)
        yaw = yaw_angle(layout.pivot_distance, self.parameters.package.min_curve_radius)
        lower_edge = nose_lower_edge(layout)
        margins = []
        for x, y, top in bogie.outer_points():
            # The point swings outwards by the yaw angle, at the position of the turned bogie
            swept_y = y * math.cos(yaw) + abs(x) * math.sin(yaw)
            ratio = (layout.front_pivot + x * math.cos(yaw)) / layout.nose_length
            if ratio <= 1.0 and top > lower_edge(x):
                margins.append(shape.half_width(ratio) - swept_y)
        return [Constraint("Nose sides around the pivoting front bogie", min(margins, default=math.inf), 0.0)]

    def bogie_constraints(self) -> list[Constraint]:
        """Clearance along the track between the trailer bogie turned in the smallest curve and the body going down."""
        bogie = self.designs["Trailer bogie"]
        values = bogie.allocation.interfaces["Carbody support"].values
        clearance = bogie.axial_clearance(values["yaw"], values["body edge"])
        hvac = self.designs["HVAC unit"]
        envelope = hvac.allocation.envelope
        return [
            Constraint(
                "Trailer bogie turned in the smallest curve, clearance to the body",
                clearance,
                values["axial clearance"],
            ),
            Constraint(
                "Space over the bogies, under the platform of the gangway",
                envelope.maximum[2] - envelope.minimum[2],
                hvac.sizes[2],
            ),
        ]

    def mass_constraints(self) -> list[Constraint]:
        max_axle_load = self.parameters.masses.max_axle_load
        return [
            Constraint(f"Axle load, {name}", load, maximum=max_axle_load, unit="t", scale=1e-3, decimals=1)
            for name, load in self.axle_loads().items()
        ]

    def estimated_parts(self, carbody_name: str) -> list[tuple[str, float, float]]:
        """
        (name, mass, share of solid material) of the carbody parts whose mass is estimated from a share of solid
        material, because their cavities or weight-saving holes are not designed yet, heaviest first.
        """
        masses, fill_ratios = {}, {}
        for part, _ in self.designs[carbody_name].detailed_parts():
            fill_ratio = getattr(part, "fill_ratio", 1.0)
            if fill_ratio < 1.0:
                masses[part.name] = masses.get(part.name, 0.0) + part.mass()
                fill_ratios[part.name] = fill_ratio
        return sorted(((name, mass, fill_ratios[name]) for name, mass in masses.items()), key=lambda item: -item[1])

    def mass_reduction_proposals(self, saving_ratio: float = 0.25) -> list[str]:
        """
        Proposals to free some mass budget when an axle load exceeds its limit: redesign in detail the carbody parts
        whose mass is only estimated, the heaviest first, assuming a detailed design saves a share of their mass.

        The trailers of a kind share their design: a mass saved on each of them lightens each bogie between two of
        them by the same mass, and each axle by half of it.
        """
        max_axle_load = self.parameters.masses.max_axle_load
        proposals = []
        for bogie, load in self.axle_loads().items():
            excess = load - max_axle_load
            if excess <= 0:
                continue
            if bogie == "Power car bogies":
                proposals.append(
                    f"{bogie}: {excess:.0f} kg too much per axle, the masses of the power car are budgets: detail the"
                    " designs of its carbody, transformer and traction equipment"
                )
                continue
            carbody = "End trailer carbody" if "end trailer" in bogie.lower() else "Intermediate trailer carbody"
            needed = 2 * excess
            proposals.append(f"{bogie}: {excess:.0f} kg too much per axle, {needed:.0f} kg to save per trailer")
            saved = 0.0
            for name, mass, fill_ratio in self.estimated_parts(carbody):
                saving = saving_ratio * mass
                proposals.append(
                    f"  redesign {name} of the {carbody.lower()}: {mass:.0f} kg estimated with {fill_ratio:.0%} of"
                    f" solid material, about {saving:.0f} kg to save"
                )
                saved += saving
                if saved >= needed:
                    break
        return proposals

    def reference_checks(self, reference: ReferenceTrain) -> list:
        minimum, maximum = self.bounds
        return [
            ReferenceCheck("Trainset length", maximum[0] - minimum[0], reference.length),
            ReferenceCheck("Width", maximum[1] - minimum[1], reference.width),
            ReferenceCheck(
                "Height above the rails, pantograph lowered",
                max(car.bounds[1][2] for car in (self.leading_power_car, self.intermediate_trailer)),
                reference.height,
                tolerance=0.03,
            ),
            ReferenceCheck(
                "Power car length, with half the coupling gap",
                self.allocation.power_car.length + 0.5 * self.parameters.composition.coupling_gap,
                reference.power_car_length,
            ),
            ReferenceCheck(
                "Mass in service",
                self.mass_in_service(),
                reference.mass_in_service,
                tolerance=0.05,
                unit="t",
                scale=1e-3,
                decimals=1,
            ),
        ]


# ======================================================================================================================
# Run: iterations of the architecture and of the system designs
# ======================================================================================================================

parameters = TrainParameters()
architecture = Architecture(parameters)
allocation, designs, records = iterate_design(
    architecture,
    lambda allocation: design_systems(allocation, architecture.parameters),
    parameters.max_iterations,
)
print("Design iterations:")
for record in records:
    print(record)

trainset = Trainset(architecture.parameters, allocation, designs)
constraints = (
    architecture.constraints(allocation)
    + trainset.nose_constraints()
    + trainset.bogie_constraints()
    + trainset.mass_constraints()
)
print("Architecture constraints:")
for constraint in constraints:
    print(f"  {constraint}")
if not all(constraint.is_satisfied for constraint in trainset.mass_constraints()):
    print("Mass reduction proposals:")
    for proposal in trainset.mass_reduction_proposals():
        print(f"  {proposal}")
check_constraints(constraints)
print("Checks against the reference trainset:")
for check in trainset.reference_checks(ReferenceTrain()):
    print(f"  {check}")
print("Staircase:")
for line in designs["Staircase"].report():
    print(f"  {line}")
print("Machine room of the power cars:")
for line in designs["Traction equipment"].report():
    print(f"  {line}")
print("Service staircase of the power cars:")
for line in designs["Service staircase"].report():
    print(f"  {line}")
print("Air conditioning of an intermediate trailer:")
for line in designs["HVAC unit"].load.report():
    print(f"  {line}")
print("Traction chain:")
for line in designs["Traction chain"].chain.report():
    print(f"  {line}")
print(trainset.tree())

# Architecture view of an intermediate trailer, with its front Jacobs bogie and gangway, and when they are shown the
# envelopes of the systems over their designs, and the passenger spaces
gangway = designs["Gangway"]
trailer_view = Assembly(
    [trainset.intermediate_trailer.to_design3d(), designs["Trailer bogie"].to_design3d(), gangway.to_design3d()],
    [d3d.OXYZ, d3d.OXYZ, gangway.allocation.placement],
    name="Intermediate trailer",
)
envelope_names = ["Intermediate trailer carbody", "Trailer bogie", "HVAC unit", "Intermediate trailer door", "Gangway"]
envelopes = []
if SHOW_ARCHITECTURE_VOLUMES:
    envelopes = [allocation.systems[name].envelope.part().to_design3d() for name in envelope_names]
architecture_view = VolumeModel([trailer_view, *envelopes], name="Trailer architecture")
architecture_view.babylonjs()

# 60E1 rails, inclined at 1/20
rail_y = rail_axis_position()
rails = [
    Rail(-5.0, trainset.length + 10.0, side * rail_y, name=f"{name} rail").to_design3d()
    for side, name in ((1, "Left"), (-1, "Right"))
]
# Platform on the left-hand side, overhead contact line on the right-hand side
infrastructure = InfrastructureParameters()
platform = Platform(
    -10.0,
    trainset.length + 20.0,
    infrastructure.platform_edge,
    parameters.package.platform_height,
    infrastructure.platform_width,
).to_design3d()
# Spans as long as the nominal span, along the platform
number_spans = round((trainset.length + 20.0) / parameters.catenary.span)
catenary_parameters = replace(parameters.catenary, span=(trainset.length + 20.0) / number_spans)
catenary = Catenary(catenary_parameters, -10.0, number_spans).to_design3d()
scene = VolumeModel([*rails, platform, catenary, trainset.to_design3d()], name="High-speed train")
scene.babylonjs()
# The STEP file of the whole trainset with its detailed carbodies would weigh about 150 MB: only an intermediate trailer
# is exported
VolumeModel([trailer_view], name="Intermediate trailer").to_step("high_speed_train_trailer")
