"""
Substation showcase: a 63/20 kV outdoor (air insulated) distribution substation, designed on a real plot.

The plot is an input of the design: the fenced area of the 63/20 kV substation of Sury-le-Comtal (Loire, France), read
from an OpenStreetMap export (data/sury_le_comtal_substation.geojson, (c) OpenStreetMap contributors, ODbL 1.0) and
projected in a local metric frame (see substation_components/site.py).

The design starts with the insulation coordination (substation_components/clearances.py): the nominal voltages give
the insulation levels of IEC 60038 and IEC 61936-1, from which derive the clearances in air: N between live parts and
the earth, the height of live parts over the walkways, and the clearance C to the external fence, which leaves inside
the plot the area where live parts may stand.

The outdoor post insulators are then designed for these insulation levels and for the pollution of the site
(substation_components/insulator.py): the creepage distance required by the pollution class is measured on the 2D
profile of the body whose revolution builds it, and the number and spacing of the sheds, and the diameter of the
core carrying the conductors, are found by iterations.

The lengths are in meters.
"""

import math
import os
from dataclasses import dataclass

import matplotlib.pyplot as plt
import substation_components
from substation_components.bay import LineBay, LineBayRequirements
from substation_components.checks import Constraint, check_constraints
from substation_components.clearances import InsulationLevel, PollutionClass
from substation_components.conductors import FLEXIBLE_CONDUCTORS, ShortCircuit, rated_current
from substation_components.insulator import PostInsulatorDesign, PostInsulatorRequirements
from substation_components.live_parts import clearance_volumes
from substation_components.overhead_line import OverheadLineRequirements, OverheadLineTermination
from substation_components.site import Site
from substation_components.transformer import TransformerDesign, TransformerSpecification

import design3d as d3d
import design3d.primitives3d as p3d
from design3d.core import Assembly, VolumeModel

# Shows the clearance volumes around the live parts in the 3D view of the bay
SHOW_CLEARANCE_VOLUMES = False
GRAVEL_COLOR = (0.62, 0.60, 0.56)
GRASS_COLOR = (0.42, 0.55, 0.30)

# Next to the components, not next to __file__, which is the runner of the scripts when they are run by the CI
DATA_FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(substation_components.__file__))), "data")


@dataclass
class SubstationSpecification:
    """
    Specification of the substation.

    :param site_file: GeoJSON file of the plot.
    :param high_voltage: nominal voltage of the incoming lines.
    :param medium_voltage: nominal voltage of the distribution feeders.
    :param altitude: altitude of the site.
    :param pollution_class: site pollution severity class of IEC TS 60815-1, from "a" to "e" (rural area with some
        industry: medium).
    :param cantilever_load: load of the conductors on the top of the post insulators, before the design of the bays.
    :param short_circuit_current: initial symmetrical three-phase short-circuit current of the HV network.
    :param transformer_power: rated power of each HV/MV transformer.
    :param number_transformers: number of HV/MV transformers.
    """

    site_file: str = os.path.join(DATA_FOLDER, "sury_le_comtal_substation.geojson")
    high_voltage: float = 63e3
    medium_voltage: float = 20e3
    altitude: float = 400.0
    pollution_class: str = "c"
    cantilever_load: float = 4e3
    short_circuit_current: float = 20e3
    transformer_power: float = 36e6
    number_transformers: int = 2


specification = SubstationSpecification()
site = Site.from_geojson(specification.site_file)
print(f"Site: {site.name} ({site.properties['voltage']} V), {site.properties['attribution']}")
print(f"  plot area {site.area:.0f} m2, longest side {site.longest_edge.length():.1f} m")

# Insulation coordination
pollution = PollutionClass(specification.pollution_class)
levels = {
    "HV": InsulationLevel.from_nominal_voltage(specification.high_voltage, specification.altitude),
    "MV": InsulationLevel.from_nominal_voltage(specification.medium_voltage, specification.altitude),
}
for voltage_name, level in levels.items():
    print(f"{voltage_name} insulation level:")
    for line in level.report():
        print(f"  {line}")

# Area of the plot where the HV live parts may stand: the plot shrunk by the clearance C to its fence
live_area = site.polygon.offset(-levels["HV"].boundary_clearance)
print(f"  area for the HV live parts: {live_area.area():.0f} m2 ({live_area.area() / site.area:.0%} of the plot)")

# Post insulators
insulators = {
    voltage_name: PostInsulatorDesign(
        PostInsulatorRequirements(level, pollution, specification.cantilever_load),
        name=f"{level.highest_voltage / 1e3:g} kV post insulator",
    )
    for voltage_name, level in levels.items()
}
constraints = []
for insulator in insulators.values():
    print(f"{insulator.name}:")
    for line in insulator.report():
        print(f"  {line}")
    constraints.extend(insulator.constraints())

# Line bay, designed by iterations on its layout. With N-1 on the transformers, a line may carry the whole power of
# the substation, which also flows through the busbars
line_current = rated_current(
    specification.number_transformers * specification.transformer_power, specification.high_voltage
)
bay = LineBay(
    LineBayRequirements(
        levels["HV"], pollution, ShortCircuit(specification.short_circuit_current), line_current, line_current
    )
)
print(f"Line bay ({line_current:.0f} A):")
for line in bay.report():
    print(f"  {line}")
constraints.extend(bay.constraints())

# Overhead line entering the bay: terminal tower beyond the fence, and slack span down to the gantry. The phases are
# the conductor of the downlead of the bay, the earth wire the smallest conductor of the catalogue
overhead_line = OverheadLineTermination(
    OverheadLineRequirements(levels["HV"], bay.downlead_conductor, FLEXIBLE_CONDUCTORS[0]), bay, bay.insulator
)
print("Overhead line:")
for text in overhead_line.report():
    print(f"  {text}")
constraints.extend(overhead_line.constraints())

# Placement of the bay on the plot, its axis along the longest side, its center at the origin of the site frame
angle = site.layout_angle
bay_center = 0.5 * (min(bay.busbar_positions.values()) + bay.gantry_position)
u = d3d.Vector3D(math.cos(angle), math.sin(angle), 0.0)
v = d3d.Vector3D(-math.sin(angle), math.cos(angle), 0.0)
bay_frame = d3d.Frame3D(d3d.O3D - bay_center * u, u, v, d3d.Z3D)
live_points = [
    bay_frame.local_to_global_coordinates(point)
    for part in bay.parts(is_open=True)
    if part.is_live
    for point in (part.start, part.end)
]
outside = [point for point in live_points if not live_area.point_inside(d3d.Point2D(point.x, point.y))]
constraints.append(
    Constraint("Live parts of the bay outside the area for the live parts", len(outside), maximum=0, unit="", scale=1)
)
tower_corners = [bay_frame.local_to_global_coordinates(corner) for corner in overhead_line.tower.corners(0.0)]
constraints.append(
    Constraint(
        "Legs of the terminal tower inside the plot",
        sum(site.polygon.point_inside(d3d.Point2D(corner.x, corner.y)) for corner in tower_corners),
        maximum=0,
        unit="",
        scale=1,
    )
)
# HV/MV transformer, at a provisional place beside the line bay before the layout of the substation: along the bay,
# 3 m from its boundary, turned so that its HV bushings face the bay
transformer = TransformerDesign(
    TransformerSpecification(specification.transformer_power, levels["HV"], levels["MV"]), pollution
)
print("Transformer:")
for text in transformer.report():
    print(f"  {text}")
constraints.extend(transformer.constraints())
transformer_frame = d3d.Frame3D(
    d3d.Point3D(bay_center, -(0.5 * bay.parameters.width + 3.0 + 0.5 * transformer.pit_width), 0.0),
    -d3d.X3D,
    -d3d.Y3D,
    d3d.Z3D,
)


def to_site(frame: d3d.Frame3D, point: d3d.Point3D) -> d3d.Point3D:
    """Point of a frame of the bay in the frame of the site."""
    return bay_frame.local_to_global_coordinates(frame.local_to_global_coordinates(point))


pit_corners = [
    to_site(transformer_frame, d3d.Point3D(sx * 0.5 * transformer.pit_length, sy * 0.5 * transformer.pit_width, 0.0))
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))
]
constraints.append(
    Constraint(
        "Corners of the retention pit outside the plot",
        sum(not site.polygon.point_inside(d3d.Point2D(corner.x, corner.y)) for corner in pit_corners),
        maximum=0,
        unit="",
        scale=1,
    )
)
hv_terminals = [to_site(transformer_frame, terminal) for terminal in transformer.hv_terminals()]
constraints.append(
    Constraint(
        "HV terminals of the transformer outside the area for the live parts",
        sum(not live_area.point_inside(d3d.Point2D(terminal.x, terminal.y)) for terminal in hv_terminals),
        maximum=0,
        unit="",
        scale=1,
    )
)

print("Constraints:")
for constraint in constraints:
    print(f"  {constraint}")
check_constraints(constraints)

# Site plan: the plot and the area for the HV live parts
_, ax = plt.subplots()
site.polygon.plot(ax=ax)
live_area.plot(ax=ax)
ax.plot([point.x for point in live_points], [point.y for point in live_points], ".", markersize=2)
ax.fill([corner.x for corner in pit_corners], [corner.y for corner in pit_corners], alpha=0.3)
ax.set_aspect("equal")
ax.set_title(f"{site.name}: plot, area for the HV live parts, line bay and transformer pit")

# Half profiles of the insulators, whose length between the flanges is their creepage distance
_, ax = plt.subplots()
for offset, insulator in enumerate(insulators.values()):
    insulator.profile.contour().translation(d3d.Vector2D(0.3 * offset, 0.0)).plot(ax=ax)
ax.set_aspect("equal")
ax.set_title("Half profiles of the post insulators")

# 3D view of the insulators side by side
positions = [d3d.Frame3D(d3d.Point3D(0.4 * index, 0.0, 0.0), d3d.X3D, d3d.Y3D, d3d.Z3D) for index in range(2)]
VolumeModel(
    [insulator.to_design3d(position) for insulator, position in zip(insulators.values(), positions)],
    name="Post insulators",
).babylonjs()

# 3D view of the active part of the transformer beside the transformer in its retention pit
VolumeModel(
    [
        transformer.active_part(),
        transformer.to_design3d(
            d3d.Frame3D(d3d.Point3D(0.0, -0.5 * transformer.pit_width - 2.0, 0.0), d3d.X3D, d3d.Y3D, d3d.Z3D)
        ),
    ],
    name="Transformer",
).babylonjs()

# 3D view of the line bay on the plot with its overhead line, the disconnectors open, and when they are shown the
# clearance volumes N around the live parts of the bay, which no earthed part may enter
ground = p3d.ExtrudedProfile(
    d3d.Frame3D(d3d.Point3D(0.0, 0.0, -0.1), d3d.X3D, d3d.Y3D, d3d.Z3D),
    site.polygon,
    [],
    0.1,
    color=GRAVEL_COLOR,
    name="Plot",
)
terrain = p3d.Block(
    d3d.Frame3D(
        d3d.Point3D(0.0, 0.0, -0.15), d3d.Vector3D(160.0, 0.0, 0.0), d3d.Vector3D(0.0, 160.0, 0.0), 0.1 * d3d.Z3D
    ),
    color=GRASS_COLOR,
    name="Terrain",
)
bay_view = [bay.to_design3d(is_open=True), overhead_line.to_design3d(), transformer.to_design3d(transformer_frame)]
if SHOW_CLEARANCE_VOLUMES:
    bay_view.extend(clearance_volumes(bay.parts(is_open=True), levels["HV"].phase_to_earth))
VolumeModel(
    [terrain, ground, Assembly(bay_view, [bay_frame] * len(bay_view), name="Line bay, overhead line and transformer")],
    name="Substation",
).babylonjs()
