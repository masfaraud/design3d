"""
Outdoor post insulator: a porcelain body with sheds, cemented in two metal flanges.

The insulator must withstand:

- the lightning impulse withstand voltage of its insulation level, which sets the arcing distance in air between
  its flanges,
- the pollution of the site: a wet pollution layer conducts along the surface of the body, and the length of this
  surface between the flanges, the creepage distance, must be at least the one required by the pollution class,
- the cantilever load of the conductors at its top, which sets the diameter of the core of the body.

The creepage distance is measured on the geometry: it is the length of the 2D profile of the body between the
flanges, around the sheds, whose revolution builds the body. The number of sheds is the smallest one giving the
required creepage and arcing distances, and the spacing of the sheds grows until the profile meets the rules of
IEC TS 60815-2 (clearance between sheds, spacing to overhang ratio, creepage factor). The core diameter depends on
the height of the insulator and the height on the core diameter, through the sheds: the design iterates up to a
fixed point.
"""

import math
from dataclasses import dataclass, field

import design3d as d3d
import design3d.edges as d3de
import design3d.primitives3d as p3d
import design3d.wires as d3dw
from design3d.core import Assembly
from substation_components.checks import Constraint
from substation_components.clearances import InsulationLevel, PollutionClass

PORCELAIN_COLOR = (0.45, 0.18, 0.08)
GALVANIZED_STEEL_COLOR = (0.72, 0.73, 0.75)

# Frame of the 2D profiles: x is the radius, along X, and y the height, along Z
PROFILE_FRAME = d3d.Frame3D(d3d.O3D, d3d.X3D, d3d.Z3D, -d3d.Y3D)


@dataclass
class ShedParameters:
    """
    Section of a shed, all the sheds being equal.

    The upper face slopes down towards the tip so that the rain runs off, and the lower face slopes up towards the
    tip, keeping a dry area under the shed. The tip is rounded.

    :param overhang: radial overhang p of the shed beyond the core.
    :param tip_thickness: thickness of the rounded tip.
    :param upper_slope: slope of the upper face from the horizontal, in radians.
    :param lower_slope: slope of the lower face from the horizontal, in radians.
    """

    overhang: float = 0.055
    tip_thickness: float = 0.010
    upper_slope: float = math.radians(10.0)
    lower_slope: float = math.radians(3.0)

    @property
    def root_thickness(self) -> float:
        """Height of the shed at the core."""
        return self.overhang * (math.tan(self.upper_slope) + math.tan(self.lower_slope)) + self.tip_thickness

    def primitives(self, core_radius: float, root_bottom: float) -> list:
        """Edges of the shed, from the bottom to the top of its root on the core, around its tip."""
        tip_radius = core_radius + self.overhang
        tip_bottom = root_bottom + self.overhang * math.tan(self.lower_slope)
        tip_top = tip_bottom + self.tip_thickness
        root_top = root_bottom + self.root_thickness
        return [
            d3de.LineSegment2D(d3d.Point2D(core_radius, root_bottom), d3d.Point2D(tip_radius, tip_bottom)),
            d3de.Arc2D.from_3_points(
                d3d.Point2D(tip_radius, tip_bottom),
                d3d.Point2D(tip_radius + 0.5 * self.tip_thickness, 0.5 * (tip_bottom + tip_top)),
                d3d.Point2D(tip_radius, tip_top),
            ),
            d3de.LineSegment2D(d3d.Point2D(tip_radius, tip_top), d3d.Point2D(core_radius, root_top)),
        ]


@dataclass
class PostInsulatorRequirements:
    """
    Requirements of a post insulator.

    :param insulation_level: insulation level of the network.
    :param pollution: site pollution severity class.
    :param cantilever_load: load applied at the top of the insulator, perpendicular to its axis (C4 class: 4 kN).
    """

    insulation_level: InsulationLevel
    pollution: PollutionClass
    cantilever_load: float = 4e3

    @property
    def arcing_distance(self) -> float:
        """
        Minimum arcing distance between the flanges, to withstand the LIWL.

        The lightning impulse breakdown of a rod-structure gap is about 530 kV/m; with 3 % of standard deviation,
        the withstand voltage (10 % of breakdown probability) is about 500 kV/m. The arcing distance is never
        smaller than the clearance N.
        """
        return max(self.insulation_level.lightning_impulse_withstand / 500e3, self.insulation_level.phase_to_earth)


@dataclass
class PostInsulatorTechnology:
    """
    Technology of the post insulators.

    :param allowable_bending_stress: allowable bending stress of the porcelain (C-130 aluminous porcelain,
        flexural strength about 90 MPa, divided by a safety factor of 3).
    :param end_margin: height of plain core between a flange and the closest shed.
    :param minimum_shed_clearance: minimum distance c between neighbouring sheds (IEC TS 60815-2: 30 mm), below
        which the sheds are bridged by rain or ice.
    :param minimum_spacing_ratio: minimum ratio of the shed spacing s to the shed overhang p (IEC TS 60815-2: 0.65).
    :param spacing_step: increment of the spacing when the profile does not meet the rules.
    """

    allowable_bending_stress: float = 30e6
    end_margin: float = 0.030
    minimum_shed_clearance: float = 0.030
    minimum_spacing_ratio: float = 0.65
    spacing_step: float = 0.005
    shed: ShedParameters = field(default_factory=ShedParameters)

    def flange_height(self, core_diameter: float) -> float:
        """Height of a flange, cemented on the core."""
        return max(0.06, 0.6 * core_diameter)

    def flange_radius(self, core_diameter: float) -> float:
        """Outer radius of a flange."""
        return 0.5 * core_diameter + 0.035

    def core_diameter(self, cantilever_load: float, lever_arm: float) -> float:
        """Core diameter whose bending stress at the bottom flange, 32 F h / (pi d^3), is the allowable stress."""
        return (32.0 * cantilever_load * lever_arm / (math.pi * self.allowable_bending_stress)) ** (1.0 / 3.0)


class PostInsulatorProfile:
    """
    Half profile of the porcelain body, in the (radius, height) plane, the bottom flange being under its base.

    :param core_diameter: diameter of the core.
    :param number_sheds: number of sheds.
    :param spacing: vertical spacing s between the sheds.
    :param shed: section of the sheds.
    :param end_margin: height of plain core between a flange and the closest shed.
    """

    def __init__(
        self, core_diameter: float, number_sheds: int, spacing: float, shed: ShedParameters, end_margin: float
    ):
        self.core_diameter = core_diameter
        self.number_sheds = number_sheds
        self.spacing = spacing
        self.shed = shed
        self.end_margin = end_margin
        self.surface = d3dw.Wire2D(self._surface_primitives())

    @property
    def core_radius(self) -> float:
        return 0.5 * self.core_diameter

    @property
    def height(self) -> float:
        """Height of the body between the flanges, which is its arcing distance."""
        return 2.0 * self.end_margin + (self.number_sheds - 1) * self.spacing + self.shed.root_thickness

    def shed_bottom(self, index: int) -> float:
        """Height of the bottom of the root of a shed."""
        return self.end_margin + index * self.spacing

    def _surface_primitives(self) -> list:
        """Edges of the surface of the body, from the bottom flange to the top flange."""
        primitives = []
        height = 0.0
        for index in range(self.number_sheds):
            bottom = self.shed_bottom(index)
            primitives.append(
                d3de.LineSegment2D(d3d.Point2D(self.core_radius, height), d3d.Point2D(self.core_radius, bottom))
            )
            primitives.extend(self.shed.primitives(self.core_radius, bottom))
            height = bottom + self.shed.root_thickness
        primitives.append(
            d3de.LineSegment2D(d3d.Point2D(self.core_radius, height), d3d.Point2D(self.core_radius, self.height))
        )
        return primitives

    @property
    def creepage_distance(self) -> float:
        """Length of the surface of the body between the flanges."""
        return self.surface.length()

    @property
    def shed_clearance(self) -> float:
        """
        Minimum distance c between neighbouring sheds: between the upper face of a shed and the lower face of the
        next one, both straight line segments. Infinite with a single shed.
        """
        if self.number_sheds < 2:
            return math.inf
        upper_face = self.shed.primitives(self.core_radius, self.shed_bottom(0))[2]
        lower_face = self.shed.primitives(self.core_radius, self.shed_bottom(1))[0]
        return upper_face.minimum_distance(lower_face)

    @property
    def average_diameter(self) -> float:
        """Average diameter of the body, for the correction of the creepage of large insulators."""
        return self.core_diameter + self.shed.overhang

    def contour(self) -> d3dw.Contour2D:
        """Closed half section of the body, between the axis and its surface."""
        bottom_axis = d3d.Point2D(0.0, 0.0)
        top_axis = d3d.Point2D(0.0, self.height)
        return d3dw.Contour2D(
            [
                d3de.LineSegment2D(bottom_axis, self.surface.primitives[0].start),
                *self.surface.primitives,
                d3de.LineSegment2D(self.surface.primitives[-1].end, top_axis),
                d3de.LineSegment2D(top_axis, bottom_axis),
            ]
        )


class PostInsulatorDesign:
    """
    Design of a post insulator for its requirements, with its technology.

    :param requirements: electrical and mechanical requirements.
    :param technology: technology and profile rules.
    :param name: name of the insulator.
    """

    def __init__(
        self,
        requirements: PostInsulatorRequirements,
        technology: PostInsulatorTechnology = None,
        name: str = "Post insulator",
        maximum_iterations: int = 50,
    ):
        self.requirements = requirements
        self.technology = technology or PostInsulatorTechnology()
        self.name = name
        self.iterations = []
        self.profile = self._design(maximum_iterations)

    def required_creepage_distance(self, average_diameter: float) -> float:
        return self.requirements.pollution.creepage_distance(self.requirements.insulation_level, average_diameter)

    def _smallest_profile(self, core_diameter: float, spacing: float) -> PostInsulatorProfile:
        """Profile with the smallest number of sheds giving the required creepage and arcing distances."""
        number_sheds = 1
        while True:
            profile = PostInsulatorProfile(
                core_diameter, number_sheds, spacing, self.technology.shed, self.technology.end_margin
            )
            if (
                profile.creepage_distance >= self.required_creepage_distance(profile.average_diameter)
                and profile.height >= self.requirements.arcing_distance
            ):
                return profile
            number_sheds += 1

    def _design(self, maximum_iterations: int) -> PostInsulatorProfile:
        technology = self.technology
        spacing = technology.minimum_spacing_ratio * technology.shed.overhang
        # First guess of the core diameter: the lever arm is the arcing distance
        core_diameter = (
            math.ceil(
                technology.core_diameter(self.requirements.cantilever_load, self.requirements.arcing_distance) * 1e3
            )
            / 1e3
        )
        for _ in range(maximum_iterations):
            profile = self._smallest_profile(core_diameter, spacing)
            issues = []
            if profile.shed_clearance < technology.minimum_shed_clearance:
                issues.append(f"shed clearance {profile.shed_clearance * 1e3:.1f} mm")
            if profile.creepage_distance / profile.height > self.requirements.pollution.maximum_creepage_factor:
                issues.append(f"creepage factor {profile.creepage_distance / profile.height:.2f}")
            # The load is applied on the top flange, and the bending moment is the largest at the bottom flange
            lever_arm = profile.height + technology.flange_height(core_diameter)
            # Rounded up to the mm, so that the stress is below the allowable one when the design has converged
            new_core_diameter = (
                math.ceil(technology.core_diameter(self.requirements.cantilever_load, lever_arm) * 1e3 - 1e-6) / 1e3
            )
            if not math.isclose(new_core_diameter, core_diameter):
                issues.append(f"core diameter {core_diameter * 1e3:.0f} -> {new_core_diameter * 1e3:.0f} mm")
            self.iterations.append(
                f"{profile.number_sheds} sheds, spacing {spacing * 1e3:.0f} mm, core {core_diameter * 1e3:.0f} mm: "
                + (", ".join(issues) if issues else "OK")
            )
            if not issues:
                return profile
            if profile.shed_clearance < technology.minimum_shed_clearance or (
                profile.creepage_distance / profile.height > self.requirements.pollution.maximum_creepage_factor
            ):
                spacing += technology.spacing_step
            core_diameter = new_core_diameter
        raise ValueError(f"{self.name}: no design found in {maximum_iterations} iterations")

    @property
    def flange_height(self) -> float:
        return self.technology.flange_height(self.profile.core_diameter)

    @property
    def flange_radius(self) -> float:
        return self.technology.flange_radius(self.profile.core_diameter)

    @property
    def height(self) -> float:
        """Total height, flanges included."""
        return self.profile.height + 2.0 * self.flange_height

    @property
    def diameter(self) -> float:
        """Largest diameter, at the tips of the sheds."""
        return max(
            self.profile.core_diameter + 2.0 * self.technology.shed.overhang + self.technology.shed.tip_thickness,
            2.0 * self.flange_radius,
        )

    def constraints(self) -> list[Constraint]:
        """Requirements and profile rules, measured on the designed insulator."""
        profile = self.profile
        requirements = self.requirements
        bending_stress = (
            32.0
            * requirements.cantilever_load
            * (profile.height + self.flange_height)
            / (math.pi * profile.core_diameter**3)
        )
        return [
            Constraint(
                f"{self.name} creepage distance",
                profile.creepage_distance,
                minimum=self.required_creepage_distance(profile.average_diameter),
            ),
            Constraint(f"{self.name} arcing distance", profile.height, minimum=requirements.arcing_distance),
            Constraint(
                f"{self.name} shed clearance c", profile.shed_clearance, minimum=self.technology.minimum_shed_clearance
            ),
            Constraint(
                f"{self.name} spacing to overhang ratio s/p",
                profile.spacing / self.technology.shed.overhang,
                minimum=self.technology.minimum_spacing_ratio,
                unit="",
                scale=1.0,
                decimals=2,
            ),
            Constraint(
                f"{self.name} creepage factor CF",
                profile.creepage_distance / profile.height,
                maximum=requirements.pollution.maximum_creepage_factor,
                unit="",
                scale=1.0,
                decimals=2,
            ),
            Constraint(
                f"{self.name} bending stress",
                bending_stress,
                maximum=self.technology.allowable_bending_stress,
                unit="MPa",
                scale=1e-6,
                decimals=1,
            ),
        ]

    def report(self) -> list[str]:
        profile = self.profile
        return [
            *(f"iteration {index + 1}: {line}" for index, line in enumerate(self.iterations)),
            f"{profile.number_sheds} sheds, spacing {profile.spacing * 1e3:.0f} mm, "
            f"core diameter {profile.core_diameter * 1e3:.0f} mm",
            f"height {self.height * 1e3:.0f} mm (body {profile.height * 1e3:.0f} mm), "
            f"diameter {self.diameter * 1e3:.0f} mm",
            f"creepage distance {profile.creepage_distance * 1e3:.0f} mm "
            f"(required {self.required_creepage_distance(profile.average_diameter) * 1e3:.0f} mm, "
            f"pollution class {self.requirements.pollution.name}: {self.requirements.pollution.description})",
        ]

    def _flange(self, bottom: float, name: str) -> p3d.RevolvedProfile:
        radius = self.flange_radius
        top = bottom + self.flange_height
        rectangle = d3dw.ClosedPolygon2D(
            [d3d.Point2D(0.0, bottom), d3d.Point2D(radius, bottom), d3d.Point2D(radius, top), d3d.Point2D(0.0, top)]
        )
        return p3d.RevolvedProfile(PROFILE_FRAME, rectangle, d3d.O3D, d3d.Z3D, color=GALVANIZED_STEEL_COLOR, name=name)

    def to_design3d(self, frame: d3d.Frame3D = d3d.OXYZ, detailed: bool = True) -> Assembly:
        """
        Body and flanges, the bottom of the insulator at the origin of the frame, its axis along w.

        :param detailed: if False, the body is a plain cylinder of the mean diameter of the sheds, for the views of
            the whole substation, which hold hundreds of insulators.
        """
        body_frame = d3d.Frame3D(d3d.Point3D(0.0, 0.0, self.flange_height), d3d.X3D, d3d.Z3D, -d3d.Y3D)
        if detailed:
            body = p3d.RevolvedProfile(
                body_frame,
                self.profile.contour(),
                body_frame.origin,
                d3d.Z3D,
                color=PORCELAIN_COLOR,
                name=f"{self.name} body",
            )
        else:
            body = p3d.Cylinder.from_end_points(
                body_frame.origin,
                body_frame.origin + d3d.Vector3D(0.0, 0.0, self.profile.height),
                0.5 * self.profile.core_diameter + 0.5 * self.technology.shed.overhang,
                color=PORCELAIN_COLOR,
                name=f"{self.name} body",
            )
        flanges = [
            self._flange(0.0, f"{self.name} bottom flange"),
            self._flange(self.flange_height + self.profile.height, f"{self.name} top flange"),
        ]
        return Assembly([body, *flanges], [frame] * 3, name=self.name)
