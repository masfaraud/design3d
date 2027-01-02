"""
Housing showcase: small apartment buildings designed by a developer on real plots, under the rules of their PLU.

The use case is a property developer looking for the building that gives the most value to a plot while keeping good
dwellings (sun, space, walking distances): the layouts of the dwellings are many, so the design is a search among a
large number of solutions, whose costs and qualities give a Pareto front. The building comes out of a dialogue
between design systems, each one asking the others for changes: the car park and its ramp, which set the structural
grid, the cores (stair and lift), the structure, the layouts of the dwellings with their rooms, doors, windows and
fixtures, and the networks (water, drainage, ventilation, air conditioning with shared ducts and units on the roof).

The first steps build the inputs of the design, the buildable envelope of each plot and its car park:

- The plots are real construction sites of OpenStreetMap (landuse=construction), each given as the union of OSM
  ways, read with their surroundings from open data in the folder data (see data/fetch_site_data.py): the streets
  (OSM), the neighbour buildings with their heights (IGN BD TOPO) and, in Lyon, the graphic heights and reserved
  locations of the PLU-H (data.grandlyon.com):
  - Bourg-la-Reine (Hauts-de-Seine), rue de Fontenay: 888 m2 in a suburb of detached houses, one street frontage,
  - Lyon 3e, rue Étienne Richerand: 1226 m2, a deep and narrow plot of a faubourg, 20 m of frontage for 63 m of depth,
  - Villeurbanne, corner of rue Marguerite and rue Bonnet: 875 m2, two street frontages.
- The sides of each plot are found from the geometry: street frontages, lateral limits and rear limit, to which the
  rules of the PLU apply (see housing_components/site.py).
- The rules of the zone of each plot are transcribed from the written regulation of its PLU, with the references of
  their articles (see housing_components/zoning.py): PLUi Vallée Sud Grand Paris (zone U3a) and PLU-H of the
  Métropole de Lyon (zones UCe3a and URm1).
- The buildable envelope is the largest volume these rules let build: the plot cut into the bands along the streets
  and the back of the plot, shrunk by the setbacks of their façade heights, crowned by an attic or a mansard roof,
  the "demi-étage" of the top (see housing_components/envelope.py). A first estimate of the capacity of the plot
  (floor area, dwellings, parking spaces) follows from it.
- The program of the developer is a mix of dwelling types (T1 to T5) and a market target of parking spaces per type,
  which the living area of the envelope turns into dwellings, social dwellings and spaces (see
  housing_components/program.py). The spaces required by the PLU are binding, the market target is a wish.
- The car park is designed before the dwellings, because its access and its aisles are the most rigid part of the
  building (see housing_components/parking.py and housing_components/access.py): straight ramps perpendicular or
  parallel to the street, ramps of half-level flights, curved ramps and car lifts, at each end of the frontage, on
  basements whose area leaves the open ground of the PLU, on one to three levels. A large sedan that turns badly
  must drive forward, down and up, between the street and the access, between the flights and to the aisles: no
  reverse between two ramps (see housing_components/vehicle.py). The core takes the place under the building where
  it goes up, the adapted spaces are next to it, and the cellars of the dwellings take slots near it, before or
  after the spaces of the market target.
- Each design system proposes several designs with their costs and their performances, for a global optimizer to
  make the synthesis (see housing_components/options.py): the car park proposes, for each kind of access, the
  layouts that no other one beats on their cost (see housing_components/costs.py), their spaces up to the market
  target, their cellars, the ground floor they take and the time to reach the spaces. The cheapest option holding the market
  target is shown meanwhile; when no layout holds the spaces of the PLU, the issues of the car park make the program
  turn to larger dwellings, fewer for the same area.
- The building fills its envelope near the street, cut back to the footprint of the zone (see
  housing_components/building.py). Its cores, a stair and a lift each, go up from the core of the car park, and more
  cores serve the floors beyond the reach of the doors from a stair that the fire safety sets (see
  housing_components/cores.py): from the fewest cores that the longest corridors allow, to one more than the doors
  at 7 m from a stair need. Each core is drawn to its sizes (see housing_components/core_plan.py): the flights of its
  stair, its lift, its lobby, the airlock of the car park, and the ducts of its landing, in several arrangements
  among which the dwellings choose.
- The structure stands on the grid of the car park, with bearing walls or with columns and flat slabs, in bays of
  5.00 m or 7.50 m (see housing_components/structure.py). The car park adds columns between its slots under the walls
  of the building; the walls over its aisle and its ramps, and the cores out of it, need transfer beams, the issue of
  the structure for the other systems. The concrete, the formwork and the steel of the elements give the cost of
  each option, the footings deeper in the shrinking and swelling clays of Bourg-la-Reine.
- The dwellings are cut on each option of the cores, in bays of the grid, through the floor from the landings or
  along corridors (see housing_components/dwellings.py), with the doors at 7 m at most from a stair (3rd family A) or
  at 15 m along corridors with smoke control (3rd family B). Fewer cores save stairs and lifts, their corridors take
  area that does not sell: the prices of the market sell the dwellings to the buyers, and the balance of the
  developer gives what each design can pay for the plot (see housing_components/economics.py). The design that pays
  the most is shown, over the structure that suits it best.
- Each dwelling is laid out inside, its rooms, doors and windows from parametric templates (see
  housing_components/interiors.py), with windows only on the façades where the PLU allows views at their distance
  from the limits (see housing_components/facades.py): a split of the floors whose dwellings cannot hold their rooms
  is not kept, and the dwellings sell for the share of their area that is useful. Where the zone allows building on the
  limits beyond the band along the street, with blind façades, a mass set back from them with windows is designed too;
  where the largest mass is too deep to be lit, a building along the street only; and the one that pays the most for
  the plot is shown.

Data: (c) OpenStreetMap contributors, ODbL 1.0; IGN BD TOPO and RGE ALTI, Licence Ouverte 2.0; Métropole de Lyon,
PLU-H, Licence Ouverte 2.0.

The lengths are in meters.
"""

import os
from dataclasses import dataclass, field, replace
from types import SimpleNamespace

import housing_components
import matplotlib.pyplot as plt
import numpy as np
from housing_components.access import level_altitude
from housing_components.building import Building
from housing_components.cores import CoreDesigner
from housing_components.dwellings import DwellingDesigner
from housing_components.economics import Market, balance, price_dwellings, price_list
from housing_components.envelope import LIVING_AREA_RATIO, BuildableEnvelope
from housing_components.parking import ACCESS_KINDS, design_car_park
from housing_components.program import Program
from housing_components.shapes import StreetFrame
from housing_components.site import Site
from housing_components.structure import StructureDesigner
from housing_components.zoning import ZONES

import design3d as d3d
import design3d.primitives3d as p3d
import design3d.wires as d3dw
from design3d.core import Assembly, VolumeModel

# Next to the components, not next to __file__, which is the runner of the scripts when they are run by the CI
DATA_FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(housing_components.__file__))), "data")

GRASS_COLOR = (0.42, 0.55, 0.30)
GROUND_COLOR = (0.70, 0.70, 0.68)
NEIGHBOUR_COLOR = (0.82, 0.80, 0.76)
# Opacity of the ground, of the plot and of the neighbour buildings, to see the plans through them
CONTEXT_OPACITY = 0.8
# Depth of a building whose dwellings are lit on both sides of a corridor
LIT_DEPTH = 15.0
# What a m2 of a dwelling beyond the largest one of its type costs in the choice of the design shown, in euros
OVER_TYPE_COST = 3_000.0


@dataclass
class HousingSpecification:
    """
    Specification of the showcase.

    :param site_files: GeoJSON files of the sites, with their surroundings.
    :param mixes: shares of the dwelling types of the program, by site file.
    :param market_spaces: parking spaces per dwelling type that the market expects, by site file.
    :param markets: prices of the new dwellings, of the social dwellings, of the parking spaces and of the cellars,
        by site file.
    :param context_radius: radius around the plot in which the neighbour buildings are shown.
    """

    site_files: tuple[str, ...] = tuple(
        os.path.join(DATA_FOLDER, name)
        for name in ("bourg_la_reine.geojson", "lyon_3e.geojson", "villeurbanne.geojson")
    )
    # Families in the suburb, small dwellings in the center of Lyon, a mixed program in Villeurbanne
    mixes: dict = field(
        default_factory=lambda: {
            "bourg_la_reine.geojson": {"T2": 0.25, "T3": 0.40, "T4": 0.25, "T5": 0.10},
            "lyon_3e.geojson": {"T1": 0.15, "T2": 0.35, "T3": 0.35, "T4": 0.15},
            "villeurbanne.geojson": {"T2": 0.30, "T3": 0.40, "T4": 0.25, "T5": 0.05},
        }
    )
    # A space for each dwelling in the suburb, few in the center of Lyon, served by the metro and the tramway
    market_spaces: dict = field(
        default_factory=lambda: {
            "bourg_la_reine.geojson": {"T1": 0.5, "T2": 1.0, "T3": 1.0, "T4": 1.0, "T5": 2.0},
            "lyon_3e.geojson": {"T1": 0.0, "T2": 0.25, "T3": 0.5, "T4": 1.0, "T5": 1.0},
            "villeurbanne.geojson": {"T1": 0.3, "T2": 0.5, "T3": 0.7, "T4": 1.0, "T5": 1.0},
        }
    )
    # Prices of 2026: the new dwellings including VAT per m2 of living area, the social dwellings excluding taxes
    markets: dict = field(
        default_factory=lambda: {
            "bourg_la_reine.geojson": Market(6790.0, 3100.0, 25_000.0, 6_000.0, "Efficity, new dwellings, August 2026"),
            "lyon_3e.geojson": Market(
                5700.0, 2600.0, 22_000.0, 5_000.0, "PAP, old dwellings, September 2026, times 1.26 for new ones"
            ),
            "villeurbanne.geojson": Market(
                4800.0, 2500.0, 15_000.0, 4_000.0, "Efficity and new programs, 4390 to 5260 €/m2, 2026"
            ),
        }
    )
    context_radius: float = 50.0


def context(site: Site, radius: float) -> list:
    """Solids of the surroundings of the plot: the ground, the plot and the neighbour buildings."""
    center = site.polygon.center_of_mass()
    xmin, xmax, ymin, ymax = site.polygon.bounding_rectangle.bounds()
    ground = d3dw.ClosedPolygon2D(
        [
            d3d.Point2D(xmin - radius, ymin - radius),
            d3d.Point2D(xmax + radius, ymin - radius),
            d3d.Point2D(xmax + radius, ymax + radius),
            d3d.Point2D(xmin - radius, ymax + radius),
        ]
    )
    solids = [
        p3d.ExtrudedProfile(
            d3d.Frame3D(d3d.Point3D(0.0, 0.0, -0.3), d3d.X3D, d3d.Y3D, d3d.Z3D),
            ground,
            [],
            0.25,
            color=GROUND_COLOR,
            alpha=CONTEXT_OPACITY,
            name="Ground",
        ),
        p3d.ExtrudedProfile(
            d3d.Frame3D(d3d.Point3D(0.0, 0.0, -0.1), d3d.X3D, d3d.Y3D, d3d.Z3D),
            site.polygon,
            [],
            0.1,
            color=GRASS_COLOR,
            alpha=CONTEXT_OPACITY,
            name="Plot",
        ),
    ]
    neighbours = []
    for index, building in enumerate(site.buildings):
        if building.polygon.center_of_mass().point_distance(center) > radius + 20.0:
            continue
        base = building.ground_altitude - site.ground_altitude
        neighbours.append(
            p3d.ExtrudedProfile(
                d3d.Frame3D(d3d.Point3D(0.0, 0.0, min(base, 0.0) - 0.05), d3d.X3D, d3d.Y3D, d3d.Z3D),
                building.polygon,
                [],
                building.height + max(base, 0.0) + 0.05,
                color=NEIGHBOUR_COLOR,
                alpha=CONTEXT_OPACITY,
                name=f"Neighbour {index + 1} ({building.height:g} m)",
            )
        )
    solids.append(Assembly(neighbours, [d3d.OXYZ] * len(neighbours), name="Neighbour buildings"))
    return solids


def mass_variants(site: Site, zone) -> list[tuple[str, object, BuildableEnvelope]]:
    """
    Masses of the building (name, zone, envelope): the largest of the zone, on the separative limits where it allows
    it, their façades blind; where the zone allows the limits beyond the band along the streets, set back from them
    to open windows; and, where the largest is too deep to be lit, along the street only, less floors but all useful.
    """
    variants = [("the largest", zone)]
    if zone.lateral_beyond_band.on_limit or zone.rear.on_limit:
        variants.append(
            (
                "set back from the limits beyond the band, with windows",
                replace(
                    zone,
                    lateral_beyond_band=replace(zone.lateral_beyond_band, on_limit=False),
                    rear=replace(zone.rear, on_limit=False),
                ),
            )
        )
    masses = [(name, variant, BuildableEnvelope(site, variant)) for name, variant in variants]
    street = masses[0][2].street_sides[0]
    deepest = max(
        street.distance(point)
        for part in Building(masses[0][2]).parts
        for polygon in part.polygons
        for point in polygon.points
    )
    if deepest > zone.street_setback + LIT_DEPTH + 2.0:
        name = f"along the street only, {LIT_DEPTH:g} m deep"
        masses.append((name, zone, BuildableEnvelope(site, zone, LIT_DEPTH)))
    return masses


def design_mass(site: Site, zone, envelope: BuildableEnvelope, site_key: str) -> SimpleNamespace:
    """
    Design of the building in an envelope: its program and car park, its mass, cores, dwellings and structure, the
    design that pays the most for the plot shown.
    """
    for line in envelope.report():
        print(f"  {line}")

    # Program, then the car park, which may ask the program for larger dwellings
    floor_area = envelope.capacity()["floor area"]
    program = Program(
        specification.mixes[site_key],
        specification.market_spaces[site_key],
        LIVING_AREA_RATIO * floor_area,
        zone.social_housing_ratio(floor_area),
    )
    designer, history = design_car_park(envelope, program, floor_area)
    for iteration, (iteration_program, issues) in enumerate(history, start=1):
        print(f"  program {iteration}: {iteration_program}")
        for issue in issues:
            print(f"    {issue}")
    for line in designer.report():
        print(f"  {line}")
    car_park = designer.best()

    # The mass of the building, its cores from the core of the car park, and its structure on the grid of the car park
    building = Building(envelope)
    for line in building.report():
        print(f"  {line}")
    frame = car_park.frame if car_park is not None else StreetFrame(envelope.street_sides[0])
    core_designer = CoreDesigner(
        building,
        frame,
        history[-1][0].dwellings,
        car_park.core if car_park is not None else None,
        car_park.levels if car_park is not None else 0,
        car_park.ground_obstacles() if car_park is not None else [],
        car_park.core_surroundings() if car_park is not None else None,
    )
    for line in core_designer.report():
        print(f"  {line}")

    # The dwellings on each option of the cores, over its cheapest structure, sold at the prices of the market: the
    # balance of the developer gives what each design can pay for the plot
    market = specification.markets[site_key]
    final_program = history[-1][0]
    obstacles = car_park.ground_obstacles() if car_park is not None else []
    designs = []
    for core_option in core_designer.options():
        structure_designer = StructureDesigner(building, frame, core_option, car_park)
        dwelling_designer = DwellingDesigner(
            building,
            frame,
            final_program,
            (structure_designer.grid.axis, structure_designer.grid.phase),
            obstacles,
            final_program.bike_room_area(zone, floor_area),
            zone,
            (car_park.capacity if car_park is not None else 0, floor_area),
            core_designer.plans,
        )
        for layout in dwelling_designer.options([core_option]):
            price_dwellings(market, layout.dwellings, final_program.social_ratio)
            structure_designer = StructureDesigner(building, frame, layout.cores, car_park)
            # The structure whose bearing walls save the most separating walls of the dwellings, for their cost
            developer, structure = max(
                (
                    (balance(layout.name, market, layout, car_park, option, building.gross_area, site.area), option)
                    for option in structure_designer.options()
                ),
                key=lambda pair: pair[0].land_charge,
            )
            designs.append((developer, layout, structure_designer, structure))
    print(f"  dwellings: prices of {market.source}, options:")
    for developer, layout, _, structure in designs:
        print(f"    {layout.report()}")
        for issue in layout.issues:
            print(f"      {issue}")
        print(
            f"      over {structure.name}: land charge {developer.land_charge / 1e6:.2f} M€ "
            f"({developer.land_charge / site.area:.0f} € per m2 of plot)"
        )
    feasible = [design for design in designs if design[1].feasible] or designs
    # The dwellings larger than their type are avoided where another option holds them, for a little land charge
    developer, layout, structure_designer, structure = max(
        feasible, key=lambda design: design[0].land_charge - OVER_TYPE_COST * design[1].area_over_types
    )
    cores = layout.cores
    print(
        f"  shown, the most land charge with few dwellings larger than their type: {layout.name}, prices of the dwellings:"
    )
    for line in price_list(layout):
        print(f"    {line}")
    for line in developer.report():
        print(f"  {line}")
    for line in structure_designer.report():
        print(f"  {line}")
    print(f"  structure shown, the best for the balance: {structure.name}")
    for issue in structure.issues:
        print(f"    {issue}")

    return SimpleNamespace(
        envelope=envelope,
        designer=designer,
        car_park=car_park,
        building=building,
        frame=frame,
        designs=designs,
        developer=developer,
        layout=layout,
        cores=cores,
        structure_designer=structure_designer,
        structure=structure,
    )


specification = HousingSpecification()
envelopes = []
car_parks = []
designers = []
structures = []
dwelling_designs = []
shown_layouts = []
for site_file in specification.site_files:
    site = Site.from_geojson(site_file)
    zone = ZONES[site.properties["zone"]]
    print(f"Site: {site.name}, {site.properties['attribution']}")
    print(
        f"  plot: union of the OSM ways {', '.join(str(way) for way in site.plot_ways)}, {site.area:.0f} m2, "
        f"ground at {site.ground_altitude:.1f} m (slope {site.ground_slope:.1f} m), "
        f"{len(site.buildings)} neighbour buildings"
    )
    site_key = os.path.basename(site_file)
    masses = []
    for mass_name, mass_zone, mass_envelope in mass_variants(site, zone):
        print(f"  mass {mass_name}:")
        mass = design_mass(site, mass_zone, mass_envelope, site_key)
        mass.name = mass_name
        masses.append(mass)
    mass = max(masses, key=lambda mass: (mass.layout.allowed, mass.developer.land_charge))
    if len(masses) > 1:
        print(f"  mass shown, the most land charge among those the PLU allows: {mass.name}")
    envelope, car_park, building, frame = mass.envelope, mass.car_park, mass.building, mass.frame
    cores, structure, layout = mass.cores, mass.structure, mass.layout
    envelopes.append(envelope)
    car_parks.append(car_park)
    designers.append(mass.designer)
    structures.append(mass.structure_designer)
    dwelling_designs.append((frame, mass.designs))
    shown_layouts.append((site.name, frame, layout))

    volumes = envelope.volumes()
    solids = context(site, specification.context_radius) + [
        Assembly(volumes, [d3d.OXYZ] * len(volumes), name="Buildable envelope")
    ]
    if car_park is not None:
        car_park_volumes = car_park.volumes(cores is None or cores.cores[0].rectangle != car_park.core)
        solids.append(Assembly(car_park_volumes, [d3d.OXYZ] * len(car_park_volumes), name="Car park"))
    if cores is not None:
        core_volumes = cores.volumes(
            frame,
            lambda level: building.altitude(level) if level >= 0 else level_altitude(-level),
            layout.family == "3rd family B",
        )
        solids.append(Assembly(core_volumes, [d3d.OXYZ] * len(core_volumes), name="Cores"))
    structure_volumes = structure.volumes(frame, building, car_park.levels if car_park is not None else 0)
    solids.append(Assembly(structure_volumes, [d3d.OXYZ] * len(structure_volumes), name="Structure"))
    dwelling_volumes = layout.volumes(frame, building.altitude)
    solids.append(Assembly(dwelling_volumes, [d3d.OXYZ] * len(dwelling_volumes), name="Dwellings"))
    VolumeModel(solids, name=f"Building and its dwellings, {site.name}").babylonjs()

# Plans of the plots: street frontages in blue, lateral limits in orange, rear limits in red, the envelope filled
# and the attics outlined; the level -1 of the car park: ramps in grey, core in red, adapted spaces in blue
_, axes = plt.subplots(1, len(envelopes), figsize=(6 * len(envelopes), 6))
for ax, envelope, car_park in zip(axes, envelopes, car_parks):
    envelope.plot(ax)
    if car_park is not None:
        car_park.plot(ax)
plt.tight_layout()

# Options of the car parks, for the global optimizer: for each kind of access, the cheapest option holding the most
# spaces up to the market target, with the routes of the sedan on its level -1
_, axes = plt.subplots(len(envelopes), len(ACCESS_KINDS), figsize=(4.5 * len(ACCESS_KINDS), 4.5 * len(envelopes)))
for row, envelope, designer in zip(axes, envelopes, designers):
    for ax, kind in zip(row, ACCESS_KINDS):
        envelope.plot(ax)
        option = designer.best_of_kind(kind) if designer.layouts else None
        if option is not None:
            option.plot(ax, title=True)
        else:
            reason = designer.why_not(kind) if designer.layouts else "no car park"
            ax.set_title(f"{kind}: no option\n{reason}", fontsize=8)
plt.tight_layout()

# Options of the structure over the car park shown: the ground floor of the building in orange, its walls and
# columns, the columns of the car park (hollow), the cores in red and the transfer beams in bright red
_, axes = plt.subplots(len(envelopes), 4, figsize=(18, 4.5 * len(envelopes)))
for row, envelope, car_park, structure_designer in zip(axes, envelopes, car_parks, structures):
    for ax, structure in zip(row, structure_designer.options()):
        envelope.plot(ax)
        if car_park is not None:
            car_park.plot(ax)
        structure_designer.plot(ax, structure)
plt.tight_layout()

# Options of the dwellings on the options of the cores, at the first floor: the dwellings by type (T1 yellow to T5
# purple, "s" for the social ones), the corridors in light grey, the common rooms and the bays given up in grey
columns = max(len(designs) for _, designs in dwelling_designs)
_, axes = plt.subplots(len(envelopes), columns, figsize=(4.5 * columns, 4.5 * len(envelopes)), squeeze=False)
for row, envelope, (frame, designs) in zip(axes, envelopes, dwelling_designs):
    for ax, (developer, layout, _, _) in zip(row, designs):
        envelope.plot(ax)
        layout.plot(ax, frame, 1, f"{layout.name}\nland charge {developer.land_charge / 1e6:.2f} M€")
    for ax in row[len(designs) :]:
        ax.axis("off")
plt.tight_layout()

# Plans of the floors of the design shown on each site, from the ground floor to the top: the rooms of the dwellings
# with their names and areas, the partitions in grey, the separating walls in black, the doors as gaps and the windows
# in blue, only on the façades where the PLU allows views; the ducts of the waste water stacks as dark blue squares,
# with their branches to the wet rooms, and their offsets in the false ceiling of the level dashed
for site_name, frame, layout in shown_layouts:
    levels = sorted({dwelling.level for dwelling in layout.dwellings} | set(layout.commons))
    axes = []
    for level in levels:
        figure, ax = plt.subplots(figsize=(11, 11))
        figure.canvas.manager.set_window_title(f"{site_name}, level +{level}")
        layout.plot(ax, frame, level, f"{site_name}: {layout.name}, level +{level}", rooms=True)
        ax.axis("off")
        axes.append(ax)
    # The same scale on all the levels of a site
    limits = np.array([ax.get_xlim() + ax.get_ylim() for ax in axes])
    for ax in axes:
        ax.set_xlim(limits[:, 0].min(), limits[:, 1].max())
        ax.set_ylim(limits[:, 2].min(), limits[:, 3].max())
        ax.figure.tight_layout()

# First core of the design shown on each site, at the first floor and in the car park: its walls in red, its flights,
# its lift crossed, its landing in grey, and its ducts (electricity in yellow, water in blue, smoke control in greys)
_, axes = plt.subplots(2, len(shown_layouts), figsize=(5 * len(shown_layouts), 9), squeeze=False)
for column, (site_name, _, layout) in zip(axes.T, shown_layouts):
    for ax, core_level in zip(column, (1, -1)):
        layout.cores.cores[0].plot(ax, core_level, layout.floor_height, layout.family == "3rd family B")
        ax.set_title(f"{site_name}, {layout.cores.cores[0].plan.name}, level {core_level:+d}", fontsize=8)
plt.tight_layout()

plt.show(block=True)
