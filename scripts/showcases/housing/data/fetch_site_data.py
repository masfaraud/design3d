"""
Builds the GeoJSON files of the sites of the housing showcase from open data, in this folder.

Not run by the showcase, which reads the files written here: run it again to refresh the data. It needs a network
access and uses only the standard library.

For each site, the FeatureCollection holds features with a "role" property:

- "plot": the OpenStreetMap ways whose union is the plot (here construction sites, landuse=construction, the real
  developments on these plots), with the ground altitudes of their vertices (IGN RGE ALTI),
- "street": the streets around the plot (OpenStreetMap highways), whose sides of the plot along them are street
  frontages,
- "building": the neighbour buildings (IGN BD TOPO), with their height and the altitude of their ground, which mask
  the sun and set the facing distances,
- "plu_height" and "plu_reserve": the graphic heights and reserved locations of the PLU-H of the Métropole de Lyon
  (data.grandlyon.com), on the sites of Lyon and Villeurbanne.

Sources and licenses: (c) OpenStreetMap contributors, ODbL 1.0; IGN BD TOPO and RGE ALTI, Licence Ouverte 2.0;
Métropole de Lyon, PLU-H, Licence Ouverte 2.0.
"""

import json
import math
import os
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

USER_AGENT = {"User-Agent": "design3d-showcase/0.1"}
FOLDER = os.path.dirname(os.path.abspath(__file__))
EARTH_RADIUS = 6371008.8
GRAND_LYON_WFS = "https://data.grandlyon.com/geoserver/metropole-de-lyon/ows"

SITES = {
    "bourg_la_reine": {
        "name": "Bourg-la-Reine, rue de Fontenay",
        "ways": [1522661953],
        "plu": "PLUi Vallée Sud Grand Paris",
        "zone": "U3aE2T3H19A1",
        "grand_lyon_layers": {},
    },
    "lyon_3e": {
        "name": "Lyon 3e, rue Étienne Richerand",
        "ways": [979774048],
        "plu": "PLU-H Métropole de Lyon",
        "zone": "UCe3a",
        "grand_lyon_layers": {"plu_height": "plu_h_opposable.pluhauteur", "plu_reserve": "plu_h_opposable.plureserv"},
    },
    "villeurbanne": {
        "name": "Villeurbanne, rue Marguerite et rue Bonnet",
        "ways": [1187792476],
        "plu": "PLU-H Métropole de Lyon",
        "zone": "URm1",
        "grand_lyon_layers": {"plu_height": "plu_h_opposable.pluhauteur", "plu_reserve": "plu_h_opposable.plureserv"},
    },
}
# Margin around the plot in which the context is read, in meters
CONTEXT_MARGIN = 60.0
STREET_HIGHWAYS = {
    "primary",
    "secondary",
    "tertiary",
    "residential",
    "unclassified",
    "living_street",
    "primary_link",
    "secondary_link",
    "tertiary_link",
}


def get(url: str, data: bytes = None) -> bytes:
    """Reads an URL, with a few retries for the busy public servers."""
    for attempt in range(4):
        try:
            request = urllib.request.Request(url, data=data, headers=USER_AGENT)
            return urllib.request.urlopen(request, timeout=120).read()
        except OSError:
            if attempt == 3:
                raise
            time.sleep(5 * 2**attempt)
    return b""


def osm_way(way_id: int):
    """Tags and coordinates (longitude, latitude) of an OpenStreetMap way."""
    root = ET.fromstring(get(f"https://api.openstreetmap.org/api/0.6/way/{way_id}/full"))
    nodes = {node.get("id"): (float(node.get("lon")), float(node.get("lat"))) for node in root.findall("node")}
    way = root.find("way")
    tags = {tag.get("k"): tag.get("v") for tag in way.findall("tag")}
    return tags, [nodes[node_ref.get("ref")] for node_ref in way.findall("nd")]  # codespell:ignore nd


def bbox_around(points, margin: float):
    """Bounding box (west, south, east, north) of points, widened by a margin in meters."""
    latitude = sum(point[1] for point in points) / len(points)
    d_latitude = math.degrees(margin / EARTH_RADIUS)
    d_longitude = math.degrees(margin / (EARTH_RADIUS * math.cos(math.radians(latitude))))
    return (
        min(point[0] for point in points) - d_longitude,
        min(point[1] for point in points) - d_latitude,
        max(point[0] for point in points) + d_longitude,
        max(point[1] for point in points) + d_latitude,
    )


def point_in_ring(point, ring) -> bool:
    """Whether a point is inside a ring (even-odd rule)."""
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > point[1]) != (y2 > point[1]) and point[0] < x1 + (point[1] - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def ground_altitudes(points):
    """Altitudes of the ground at points, from the IGN RGE ALTI."""
    query = urllib.parse.urlencode(
        {
            "lon": "|".join(f"{point[0]:.7f}" for point in points),
            "lat": "|".join(f"{point[1]:.7f}" for point in points),
            "resource": "ign_rge_alti_wld",
            "zonly": "true",
        }
    )
    data = json.loads(get("https://data.geopf.fr/altimetrie/1.0/calcul/alti/rest/elevation.json?" + query))
    return [round(value, 2) for value in data["elevations"]]


def streets(bbox):
    """Streets of OpenStreetMap in a bounding box, as LineString features."""
    root = ET.fromstring(get("https://api.openstreetmap.org/api/0.6/map?bbox=" + ",".join(f"{v:.6f}" for v in bbox)))
    nodes = {node.get("id"): (float(node.get("lon")), float(node.get("lat"))) for node in root.findall("node")}
    features = []
    for way in root.findall("way"):
        tags = {tag.get("k"): tag.get("v") for tag in way.findall("tag")}
        if tags.get("highway") not in STREET_HIGHWAYS:
            continue
        coordinates = [
            list(nodes[node_ref.get("ref")])
            for node_ref in way.findall("nd")  # codespell:ignore nd
            if node_ref.get("ref") in nodes
        ]
        properties = {"role": "street", "osm_way_id": int(way.get("id")), "highway": tags["highway"]}
        for key in ("name", "ref", "width", "lanes", "oneway"):
            if key in tags:
                properties[key] = tags[key]
        features.append(
            {
                "type": "Feature",
                "properties": properties,
                "geometry": {"type": "LineString", "coordinates": coordinates},
            }
        )
    return features


def bd_topo_buildings(bbox, plot_ring):
    """Buildings of the IGN BD TOPO in a bounding box, but those standing on the plot, which are demolished."""
    west, south, east, north = bbox
    query = urllib.parse.urlencode(
        {
            "SERVICE": "WFS",
            "VERSION": "2.0.0",
            "REQUEST": "GetFeature",
            "TYPENAMES": "BDTOPO_V3:batiment",
            "OUTPUTFORMAT": "application/json",
            "COUNT": "1000",
            "BBOX": f"{south},{west},{north},{east},urn:ogc:def:crs:EPSG::4326",
        }
    )
    data = json.loads(get("https://data.geopf.fr/wfs/ows?" + query))
    features = []
    for feature in data["features"]:
        ring = [point[:2] for point in feature["geometry"]["coordinates"][0][0]]
        center = (sum(p[0] for p in ring[:-1]) / (len(ring) - 1), sum(p[1] for p in ring[:-1]) / (len(ring) - 1))
        if point_in_ring(center, plot_ring):
            continue
        properties = feature["properties"]
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "role": "building",
                    "bd_topo_id": properties.get("cleabs"),
                    "height": properties.get("hauteur"),
                    "floors": properties.get("nombre_d_etages"),
                    "ground_altitude": properties.get("altitude_minimale_sol"),
                    "use": properties.get("usage_1"),
                },
                "geometry": {"type": "Polygon", "coordinates": [[[round(x, 8), round(y, 8)] for x, y in ring]]},
            }
        )
    return features


def grand_lyon_features(layer: str, role: str, bbox):
    """Features of a PLU-H layer of data.grandlyon.com in a bounding box, as Polygon features."""
    west, south, east, north = bbox
    query = urllib.parse.urlencode(
        {
            "SERVICE": "WFS",
            "VERSION": "2.0.0",
            "REQUEST": "GetFeature",
            "TYPENAMES": f"metropole-de-lyon:{layer}",
            "OUTPUTFORMAT": "application/json",
            "SRSNAME": "EPSG:4326",
            "BBOX": f"{south},{west},{north},{east},urn:ogc:def:crs:EPSG::4326",
        }
    )
    data = json.loads(get(GRAND_LYON_WFS + "?" + query))
    features = []
    for feature in data["features"]:
        properties = {"role": role}
        for key in ("hauteur", "type_reserve", "nom_voie_gerese", "numero_gerese"):
            if feature["properties"].get(key) not in (None, ""):
                properties[key] = feature["properties"][key]
        if "hauteur" in properties:
            properties["height"] = float(properties.pop("hauteur"))
        geometry = feature["geometry"]
        polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        for polygon in polygons:
            ring = [[round(x, 8), round(y, 8)] for x, y, *_ in polygon[0]]
            features.append(
                {
                    "type": "Feature",
                    "properties": dict(properties),
                    "geometry": {"type": "Polygon", "coordinates": [ring]},
                }
            )
    return features


def build_site(key: str, site: dict) -> dict:
    """FeatureCollection of a site."""
    features = []
    all_points = []
    plot_ring = None
    for way_id in site["ways"]:
        tags, points = osm_way(way_id)
        all_points.extend(points)
        plot_ring = points[:-1] if plot_ring is None else plot_ring
        properties = {"role": "plot", "osm_way_id": way_id, "ground_altitudes": ground_altitudes(points[:-1])}
        properties.update({k: v for k, v in tags.items() if k in ("name", "landuse", "construction", "operator")})
        features.append(
            {
                "type": "Feature",
                "properties": properties,
                "geometry": {"type": "Polygon", "coordinates": [[list(point) for point in points]]},
            }
        )
    bbox = bbox_around(all_points, CONTEXT_MARGIN)
    features.extend(streets(bbox_around(all_points, 25.0)))
    features.extend(bd_topo_buildings(bbox, plot_ring))
    for role, layer in site["grand_lyon_layers"].items():
        features.extend(grand_lyon_features(layer, role, bbox_around(all_points, 5.0)))
    return {
        "type": "FeatureCollection",
        "properties": {
            "name": site["name"],
            "plu": site["plu"],
            "zone": site["zone"],
            "attribution": "© OpenStreetMap contributors (ODbL 1.0); IGN BD TOPO and RGE ALTI (Licence Ouverte 2.0)"
            + ("; Métropole de Lyon PLU-H (Licence Ouverte 2.0)" if site["grand_lyon_layers"] else ""),
        },
        "features": features,
    }


if __name__ == "__main__":
    for site_key, site_data in SITES.items():
        collection = build_site(site_key, site_data)
        path = os.path.join(FOLDER, f"{site_key}.geojson")
        with open(path, "w", encoding="utf-8") as file:
            json.dump(collection, file, ensure_ascii=False, indent=1)
            file.write("\n")
        roles = {}
        for feature in collection["features"]:
            roles[feature["properties"]["role"]] = roles.get(feature["properties"]["role"], 0) + 1
        print(f"{path}: {roles}")
