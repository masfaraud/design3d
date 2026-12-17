"""
Housing showcase: small apartment buildings designed by a developer on real plots, under the rules of their PLU.

The use case is a property developer looking for the building that gives the most value to a plot while keeping good
dwellings (sun, space, walking distances): the layouts of the dwellings are many, so the design is a search among a
large number of solutions, whose costs and qualities give a Pareto front. The building comes out of a dialogue
between design systems, each one asking the others for changes: the car park and its ramp, which set the structural
grid, the cores (stair and lift), the structure, the layouts of the dwellings with their rooms, doors, windows and
fixtures, and the networks (water, drainage, ventilation, air conditioning with shared ducts and units on the roof).

This first step builds the inputs of the design and the buildable envelope of each plot:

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

Data: (c) OpenStreetMap contributors, ODbL 1.0; IGN BD TOPO and RGE ALTI, Licence Ouverte 2.0; Métropole de Lyon,
PLU-H, Licence Ouverte 2.0.

The lengths are in meters.
"""

import os
from dataclasses import dataclass

import housing_components
import matplotlib.pyplot as plt
from housing_components.envelope import BuildableEnvelope
from housing_components.site import Site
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


@dataclass
class HousingSpecification:
    """
    Specification of the showcase.

    :param site_files: GeoJSON files of the sites, with their surroundings.
    :param context_radius: radius around the plot in which the neighbour buildings are shown.
    """

    site_files: tuple[str, ...] = tuple(
        os.path.join(DATA_FOLDER, name)
        for name in ("bourg_la_reine.geojson", "lyon_3e.geojson", "villeurbanne.geojson")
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
            name="Ground",
        ),
        p3d.ExtrudedProfile(
            d3d.Frame3D(d3d.Point3D(0.0, 0.0, -0.1), d3d.X3D, d3d.Y3D, d3d.Z3D),
            site.polygon,
            [],
            0.1,
            color=GRASS_COLOR,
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
                name=f"Neighbour {index + 1} ({building.height:g} m)",
            )
        )
    solids.append(Assembly(neighbours, [d3d.OXYZ] * len(neighbours), name="Neighbour buildings"))
    return solids


specification = HousingSpecification()
envelopes = []
for site_file in specification.site_files:
    site = Site.from_geojson(site_file)
    zone = ZONES[site.properties["zone"]]
    print(f"Site: {site.name}, {site.properties['attribution']}")
    print(
        f"  plot: union of the OSM ways {', '.join(str(way) for way in site.plot_ways)}, {site.area:.0f} m2, "
        f"ground at {site.ground_altitude:.1f} m (slope {site.ground_slope:.1f} m), "
        f"{len(site.buildings)} neighbour buildings"
    )
    envelope = BuildableEnvelope(site, zone)
    for line in envelope.report():
        print(f"  {line}")
    envelopes.append(envelope)
    volumes = envelope.volumes()
    VolumeModel(
        context(site, specification.context_radius)
        + [Assembly(volumes, [d3d.OXYZ] * len(volumes), name="Buildable envelope")],
        name=f"Buildable envelope, {site.name}",
    ).babylonjs()

# Plans of the plots: street frontages in blue, lateral limits in orange, rear limits in red, the envelope filled
# and the attics outlined
_, axes = plt.subplots(1, len(envelopes), figsize=(6 * len(envelopes), 6))
for ax, envelope in zip(axes, envelopes):
    envelope.plot(ax)
plt.tight_layout()
