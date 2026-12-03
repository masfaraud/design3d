"""
Substation showcase: a 63/20 kV outdoor (air insulated) distribution substation, designed on real plots.

The plots are inputs of the design: the fenced areas of three 63/20 kV substations of the Loire and Rhône
(France), read from OpenStreetMap exports in the folder data ((c) OpenStreetMap contributors, ODbL 1.0) and projected in
local metric frames (see substation_components/site.py), with the real overhead lines arriving at them:

- Sury-le-Comtal: a roomy plot of 4445 m2, one incoming line,
- le Grand Verger: a cramped plot of 2047 m2, two lines arriving from directions 56 degrees apart,
- l'Horme: an odd shaped plot of 3206 m2 (90 % of its convex hull), three incoming lines.

The same substation is designed on each of them, the terminal towers of its lines at the places of the real ones.

The design starts with the insulation coordination (substation_components/clearances.py): the nominal voltages give
the insulation levels of IEC 60038 and IEC 61936-1, from which derive the clearances in air: N between live parts and
the earth, the height of live parts over the walkways, and the clearance C to the external fence, which leaves inside
the plot the area where live parts may stand.

The outdoor post insulators are then designed for these insulation levels and for the pollution of the site
(substation_components/insulator.py): the creepage distance required by the pollution class is measured on the 2D
profile of the body whose revolution builds it, and the number and spacing of the sheds, and the diameter of the
core carrying the conductors, are found by iterations.

The bays are designed by iterations on their clearances (substation_components/bay.py): the live and earthed parts of
their apparatuses (substation_components/switchgear.py), conductors and structures are reduced to capsules around 3D
line segments (substation_components/live_parts.py), and each violated clearance changes the architecture parameter
that resolves it. The line bays end with the gantry where the overhead line arrives from its terminal tower
(substation_components/overhead_line.py), and the transformer bays with the HV/MV transformer, sized from its rating
(substation_components/transformer.py).

The layout of the substation (substation_components/layout.py) makes the bays agree on the parameters of the
busbars running through them, chooses their order along the busbars by cost (firewalls between transformers, towers
staggered along the lines, MV cables), adds the MV building, the road and the cable trenches, and places the whole on
the plot with the largest margin, before the fence and its gate.

The lengths are in meters.
"""

import os
from dataclasses import dataclass

import matplotlib.pyplot as plt
import substation_components
from substation_components.bay import BayRequirements
from substation_components.checks import check_constraints
from substation_components.clearances import InsulationLevel, PollutionClass
from substation_components.conductors import (
    FLEXIBLE_CONDUCTORS,
    ShortCircuit,
    choose_flexible_conductor,
    rated_current,
)
from substation_components.insulator import PostInsulatorDesign, PostInsulatorRequirements
from substation_components.layout import LayoutSpecification, SubstationLayout
from substation_components.live_parts import clearance_volumes
from substation_components.overhead_line import OverheadLineRequirements
from substation_components.site import Site
from substation_components.transformer import TransformerDesign, TransformerSpecification

import design3d as d3d
import design3d.primitives3d as p3d
from design3d.core import Assembly, VolumeModel

# Shows the clearance volumes around the live parts of the bays in the 3D view of the substation
SHOW_CLEARANCE_VOLUMES = False
# Shows the sheds of the insulators in the 3D view of the substation, which then holds millions of triangles
DETAILED_INSULATORS = False
GRAVEL_COLOR = (0.62, 0.60, 0.56)
GRASS_COLOR = (0.42, 0.55, 0.30)

# Next to the components, not next to __file__, which is the runner of the scripts when they are run by the CI
DATA_FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(substation_components.__file__))), "data")


@dataclass
class SubstationSpecification:
    """
    Specification of the substation.

    :param site_files: GeoJSON files of the plots, with the overhead lines arriving at them.
    :param high_voltage: nominal voltage of the incoming lines.
    :param medium_voltage: nominal voltage of the distribution feeders.
    :param altitude: altitude of the site.
    :param pollution_class: site pollution severity class of IEC TS 60815-1, from "a" to "e" (rural area with some
        industry: medium).
    :param cantilever_load: load of the conductors on the top of the post insulators, before the design of the bays.
    :param short_circuit_current: initial symmetrical three-phase short-circuit current of the HV network.
    :param transformer_power: rated power of each HV/MV transformer.
    :param number_transformers: number of HV/MV transformers.
    :param number_lines: number of incoming HV lines, when the site does not give the real ones.
    :param mv_feeders: number of MV feeders.
    """

    site_files: tuple[str, ...] = tuple(
        os.path.join(DATA_FOLDER, name)
        for name in (
            "sury_le_comtal_substation.geojson",
            "grand_verger_substation.geojson",
            "l_horme_substation.geojson",
        )
    )
    high_voltage: float = 63e3
    medium_voltage: float = 20e3
    altitude: float = 400.0
    pollution_class: str = "c"
    cantilever_load: float = 4e3
    short_circuit_current: float = 20e3
    transformer_power: float = 36e6
    number_transformers: int = 2
    number_lines: int = 2
    mv_feeders: int = 12


specification = SubstationSpecification()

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

# Bays: with N-1 on the transformers, a line may carry the whole power of the substation, which also flows through
# the busbars
short_circuit = ShortCircuit(specification.short_circuit_current)
line_current = rated_current(
    specification.number_transformers * specification.transformer_power, specification.high_voltage
)
line_requirements = BayRequirements(levels["HV"], pollution, short_circuit, line_current, line_current)
transformer_requirements = BayRequirements(
    levels["HV"],
    pollution,
    short_circuit,
    rated_current(specification.transformer_power, specification.high_voltage),
    line_current,
)
transformer = TransformerDesign(
    TransformerSpecification(specification.transformer_power, levels["HV"], levels["MV"]), pollution
)
print("Transformer:")
for text in transformer.report():
    print(f"  {text}")
constraints.extend(transformer.constraints())
check_constraints(constraints)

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


def design_on_site(site_file: str, print_bays: bool) -> SubstationLayout:
    """
    Layout of the substation on a plot: report, checks, site plan and 3D view.

    :param site_file: GeoJSON file of the plot, with the overhead lines arriving at it.
    :param print_bays: whether to print the reports of the bays, the same on all the plots.
    """
    site = Site.from_geojson(site_file)
    print(f"Site: {site.name} ({site.properties['voltage']} V), {site.properties['attribution']}")
    print(f"  plot area {site.area:.0f} m2, longest side {site.longest_edge.length():.1f} m")
    for line in site.lines:
        print(
            f"  incoming line {line.name}, terminal tower {site.polygon.point_border_distance(line.tower):.0f} m from the fence"
        )
    # Area of the plot where the HV live parts may stand: the plot shrunk by the clearance C to its fence
    live_area = site.polygon.offset(-levels["HV"].boundary_clearance)
    print(f"  area for the HV live parts: {live_area.area():.0f} m2 ({live_area.area() / site.area:.0%} of the plot)")

    # Layout of the substation on the plot. The phases of the lines are the conductor of the downleads of the bays,
    # the earth wires the smallest conductor of the catalogue
    layout = SubstationLayout(
        LayoutSpecification(
            number_lines=specification.number_lines,
            number_transformers=specification.number_transformers,
            mv_feeders=specification.mv_feeders,
        ),
        line_requirements,
        transformer_requirements,
        transformer,
        OverheadLineRequirements(levels["HV"], choose_flexible_conductor(line_current), FLEXIBLE_CONDUCTORS[0]),
        site,
        levels["HV"].boundary_clearance,
    )
    if print_bays:
        for title, bay in (
            ("Line bay", layout.reference_line_bay),
            ("Transformer bay", layout.reference_transformer_bay),
        ):
            print(f"{title}:")
            for text in bay.report():
                print(f"  {text}")
    for index, line in layout.overhead_lines:
        print(f"Overhead line of {layout.bays[index].name}:")
        for text in line.report():
            print(f"  {text}")
    print("Layout:")
    for text in layout.report():
        print(f"  {text}")
    site_constraints = layout.constraints()
    print(f"Constraints on {site.name}:")
    for constraint in site_constraints:
        print(f"  {constraint}")
    check_constraints(site_constraints)

    # Site plan
    _, ax = plt.subplots()
    layout.plot(ax)
    ax.set_title(f"{site.name}: layout of the substation")

    # 3D view of the substation on its plot, the disconnectors open, and when they are shown the clearance volumes N
    # around the live parts of the bays, which no earthed part may enter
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
            d3d.Point3D(0.0, 0.0, -0.15), d3d.Vector3D(300.0, 0.0, 0.0), d3d.Vector3D(0.0, 300.0, 0.0), 0.1 * d3d.Z3D
        ),
        color=GRASS_COLOR,
        name="Terrain",
    )
    scene = [terrain, ground, layout.to_design3d(detailed=DETAILED_INSULATORS)]
    if SHOW_CLEARANCE_VOLUMES:
        volumes = []
        for bay, frame in zip(layout.bays, layout.frames):
            cylinders = clearance_volumes(bay.parts(is_open=True), levels["HV"].phase_to_earth)
            volumes.append(Assembly(cylinders, [frame] * len(cylinders), name=f"{bay.name} clearance volumes"))
        scene.append(Assembly(volumes, [layout.frame] * len(volumes), name="Clearance volumes"))
    VolumeModel(scene, name=f"Substation of {site.name}").babylonjs()
    return layout


layouts = [design_on_site(site_file, index == 0) for index, site_file in enumerate(specification.site_files)]
