"""Fictional demo dataset for the portfolio instance (DEMO=1 only).

Every person here is made up: @example.com addresses, places offset from city
centres. No real people, no real addresses.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .models import LandmarkKind, LngLat, Role


@dataclass(frozen=True)
class DemoPlace:
    name: str
    kind: LandmarkKind
    zone_id: str
    d_lat: float
    d_lng: float
    notes: str | None = None


@dataclass(frozen=True)
class DemoUser:
    """A fictional member. ``key`` names them here; their real id is a Sane user's."""

    key: str
    name: str
    email: str
    role: Role
    days_ago: int
    places: tuple[DemoPlace, ...] = field(default_factory=tuple)


# The first three are Sane's own demo users (Sane's demo seed makes them, in
# this order): the first is the demo group's admin and the one-click demo
# sign-in. Bugout names them and gives them places, and adds the rest.
DEMO_USERS: tuple[DemoUser, ...] = (
    DemoUser(
        "demo-admin",
        "Dana Ops (Demo Admin)",
        "demo@example.com",
        "admin",
        56,
        (
            DemoPlace("Home", "home", "spokane", 0.012, -0.02),
            DemoPlace("Family rally point", "rally", "spokane", -0.02, 0.03),
        ),
    ),
    DemoUser(
        "demo-user-1",
        "Maya Chen",
        "demo2@example.com",
        "member",
        49,
        (
            DemoPlace("Home", "home", "seattle", 0.015, -0.01),
            DemoPlace("Rally: the marina lot", "rally", "seattle", -0.03, 0.02),
            DemoPlace("Mom's place", "person", "seattle", 0.04, 0.05),
        ),
    ),
    DemoUser(
        "demo-user-2",
        "Diego Morales",
        "demo3@example.com",
        "member",
        41,
        (
            DemoPlace("Casa", "home", "san_juan", 0.01, 0.01),
            DemoPlace("Punto de encuentro", "rally", "san_juan", -0.02, -0.02),
        ),
    ),
    DemoUser(
        "demo-user-3",
        "Priya Nair",
        "priya.nair@example.com",
        "member",
        33,
        (
            DemoPlace("Home", "home", "miami", 0.02, 0.01),
            DemoPlace("Rally: the school", "rally", "miami", -0.01, 0.03),
            DemoPlace("Abuela (Naples)", "person", "naples", 0.01, -0.01),
        ),
    ),
    DemoUser(
        "demo-user-4",
        "Sam Whitfield",
        "sam.whitfield@example.com",
        "member",
        22,
        (
            DemoPlace("Home", "home", "cincinnati", 0.01, 0.02),
            DemoPlace("Parents (Waukesha)", "person", "waukesha", 0.01, 0.01),
        ),
    ),
    DemoUser(
        "demo-user-5",
        "Elena Novak",
        "elena.novak@example.com",
        "member",
        12,
        (
            DemoPlace("Home", "home", "las_vegas", 0.02, 0.02),
            DemoPlace("Rally: the church lot", "rally", "las_vegas", -0.01, -0.02),
        ),
    ),
)

# Admin-owned shared landmarks covering the zones nobody lives in.
DEMO_SHARED_LANDMARKS: tuple[DemoPlace, ...] = (
    DemoPlace("County EOC", "place", "spokane", 0.0, 0.0, "Emergency Operations Center"),
    DemoPlace("Coastal shelter", "place", "coastal_carolina", 0.0, 0.0),
    DemoPlace("NYC evacuation hub", "place", "nyc", 0.0, 0.0),
    DemoPlace("Santa Fe fairgrounds shelter", "place", "santa_fe", 0.0, 0.0),
    DemoPlace("Pueblo cooling center", "place", "pueblo", 0.0, 0.0),
)

DEMO_PENDING_INVITES: tuple[str, ...] = ("alex.rivera@example.com", "jordan.blake@example.com")

# ---- Simulated fire for the demo map ---------------------------------------
# Real evacuation zones only exist while an order is active, so a demo with live
# data is an empty map most of the year. A demo site's Simulate button swaps in
# this made-up fire: placed around the visitor's own home when they have one,
# otherwise around a fixed public place. Every name says it is fictional.

DEMO_SCENARIO_NOTICE = "Demo: simulated fire, not a live alert"
# Its string in app/locales, for the screens' other languages.
DEMO_SCENARIO_NOTICE_KEY = "bugout.demo.scenario_notice"

# The fixed public place the fire is placed around for a visitor without a home
# (Doug's pick, 2026-12-04; its OpenStreetMap point).
SIM_PLACE_NAME = "Safeway"
SIM_PLACE: LngLat = (-117.4882, 47.7397)

FIRE_NAME = "Demo Ridge Fire"

# The made-up fire, in km east and north of the place it is placed around: the
# place sits in Level 2 (Set), the fire burns about 4 km west of it, Level 3
# lies between, and Level 1 is downwind to the east.
_ZONES_KM: tuple[tuple[str, str, tuple[float, float, float, float]], ...] = (
    ("C", "03", (-5.62, -2.78, -1.12, 2.78)),
    ("B", "02", (-1.12, -2.78, 1.12, 2.78)),
    ("A", "01", (1.12, -3.34, 3.37, 2.78)),
)
_PERIMETER_KM: tuple[tuple[float, float], ...] = (
    (-4.87, -1.11),
    (-3.75, -1.67),
    (-2.62, -0.89),
    (-2.47, 0.89),
    (-3.75, 1.67),
    (-4.87, 0.56),
)
_ORIGIN_KM = (-3.75, 0.0)

_KM_PER_DEG_LAT = 111.13
_KM_PER_DEG_LNG_EQUATOR = 111.32


def _offset(anchor: LngLat, east_km: float, north_km: float) -> list[float]:
    """The point ``east_km`` and ``north_km`` from ``anchor``, as [lng, lat]."""
    lng, lat = anchor
    # Near the poles a degree of longitude shrinks to nothing; cap the stretch.
    per_deg_lng = _KM_PER_DEG_LNG_EQUATOR * max(math.cos(math.radians(lat)), 0.17)
    return [round(lng + east_km / per_deg_lng, 6), round(lat + north_km / _KM_PER_DEG_LAT, 6)]


def _ring(anchor: LngLat, points: tuple[tuple[float, float], ...]) -> dict:
    ring = [_offset(anchor, x, y) for x, y in points]
    return {"type": "Polygon", "coordinates": [[*ring, ring[0]]]}


def _box(anchor: LngLat, west: float, south: float, east: float, north: float) -> dict:
    return _ring(anchor, ((west, south), (east, south), (east, north), (west, north)))


def _zone(name: str, level: str, geometry: dict) -> dict:
    # Same field names and coded levels as the official SREC layer.
    return {
        "type": "Feature",
        "geometry": geometry,
        "properties": {"IncidentName": name, "EvacLevel": level},
    }


def simulated_fire(anchor: LngLat | None = None) -> dict[str, dict]:
    """The made-up fire's three layers, placed around ``anchor`` (default: the fixed place).

    Fresh copies each call: the feed annotates evac properties in place.
    """
    at = anchor or SIM_PLACE
    label = f"{FIRE_NAME} (fictional)"
    return {
        "evacZones": {
            "type": "FeatureCollection",
            "features": [
                _zone(f"{FIRE_NAME}, Zone {name} (fictional)", level, _box(at, *km))
                for name, level, km in _ZONES_KM
            ],
        },
        "firePerimeters": {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": _ring(at, _PERIMETER_KM),
                    "properties": {"poly_IncidentName": label},
                }
            ],
        },
        "fireLocations": {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": _offset(at, *_ORIGIN_KM)},
                    "properties": {"IncidentName": label},
                }
            ],
        },
    }
