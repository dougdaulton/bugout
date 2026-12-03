"""Static configuration the domain needs: feed URLs, the area of interest,
evac-layer field names, and the zones of concern.

Display-only content (kit checklists, hazard blurbs, colours) stays in the web
layer; this file holds only what server-side logic reads.
"""

from __future__ import annotations

from dataclasses import dataclass

MANIFEST = {
    # Mirrors Sane's PluginManifest ClassVars for the future plugin port.
    "id": "bugout",
    "name": "Bugout",
    "version": "0.2.0",
    "description": "Personal wildfire + evacuation-zone awareness with per-user landmarks.",
    "required_connections": ["custom-api-key:openrouteservice"],
    "capabilities": ["map.evac-zones", "map.fire", "landmarks", "route.danger", "alerts"],
}


@dataclass(frozen=True)
class BBox:
    west: float
    south: float
    east: float
    north: float


# Spokane County plus a margin.
BBOX = BBox(west=-117.85, south=47.35, east=-116.85, north=48.15)

SOURCES = {
    # Official Spokane evacuation areas: the layer behind the SREC alert map.
    "evac_zones": (
        "https://services3.arcgis.com/9UdSzuxhN4jGcI9p/arcgis/rest/services/"
        "Evacuation_Areas_Spokane_County_Public_View/FeatureServer/0"
    ),
    # NIFC WFIGS current interagency fire perimeters (polygons).
    "fire_perimeters": (
        "https://services3.arcgis.com/T4QMspbfLg3qTGWY/arcgis/rest/services/"
        "WFIGS_Interagency_Perimeters_Current/FeatureServer/0"
    ),
    # NIFC WFIGS current incident locations (points).
    "fire_locations": (
        "https://services3.arcgis.com/T4QMspbfLg3qTGWY/arcgis/rest/services/"
        "WFIGS_Incident_Locations_Current/FeatureServer/0"
    ),
}

EVAC_LEVEL_FIELDS = ("EvacLevel", "EvacStatus", "evaclevel", "Level", "STATUS")
EVAC_NAME_FIELDS = ("IncidentName", "BoundaryDesc", "NAME", "Name")


@dataclass(frozen=True)
class Zone:
    id: str
    label: str
    region: str
    lat: float
    lng: float
    zoom: int
    hazards: tuple[str, ...]


# Zones of concern (admin-curated, static for now). The web layer keeps a copy
# for its zone picker; this one feeds the demo seeder.
ZONES: tuple[Zone, ...] = (
    Zone("spokane", "Spokane", "WA", 47.66, -117.43, 11, ("wildfire",)),
    Zone("san_juan", "San Juan", "PR", 18.47, -66.11, 11, ("hurricane", "flood", "earthquake")),
    Zone(
        "coastal_carolina",
        "Coastal Carolina",
        "NC",
        34.22,
        -77.94,
        10,
        ("hurricane", "flood", "tornado"),
    ),
    Zone(
        "nyc",
        "New York City",
        "NY",
        40.71,
        -74.01,
        11,
        ("winter_storm", "flood", "hurricane", "heat"),
    ),
    Zone("cincinnati", "Cincinnati", "OH", 39.10, -84.51, 11, ("tornado", "winter_storm", "flood")),
    Zone(
        "seattle",
        "Seattle",
        "WA",
        47.61,
        -122.33,
        11,
        ("earthquake", "tsunami", "winter_storm", "wildfire"),
    ),
    Zone("las_vegas", "Las Vegas", "NV", 36.17, -115.14, 11, ("heat", "flood", "earthquake")),
    Zone("santa_fe", "Santa Fe", "NM", 35.69, -105.94, 11, ("wildfire", "winter_storm", "flood")),
    Zone("waukesha", "Waukesha", "WI", 43.01, -88.23, 11, ("tornado", "winter_storm", "flood")),
    Zone(
        "pueblo",
        "Pueblo",
        "CO",
        38.25,
        -104.61,
        11,
        ("wildfire", "tornado", "winter_storm", "flood", "heat"),
    ),
    Zone("miami", "Miami", "FL", 25.76, -80.19, 11, ("hurricane", "flood", "tornado", "heat")),
    Zone("naples", "Naples", "FL", 26.14, -81.79, 11, ("hurricane", "flood", "heat")),
)


def zone_by_id(zone_id: str) -> Zone:
    for z in ZONES:
        if z.id == zone_id:
            return z
    return ZONES[0]


# NWS severity ranking (most severe first in the alerts panel).
ALERT_SEVERITY_RANK = {"Extreme": 4, "Severe": 3, "Moderate": 2, "Minor": 1, "Unknown": 0}
