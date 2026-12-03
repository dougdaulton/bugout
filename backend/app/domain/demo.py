"""Fictional demo dataset for the portfolio instance (DEMO=1 only).

Every person here is made up: @example.com addresses, places offset from city
centres. No real people, no real addresses.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import LandmarkKind, Role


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
# data is an empty map most of the year. Demo mode shows this made-up fire
# instead, west of the demo admin's home. Every name says it is fictional.

DEMO_SCENARIO_NOTICE = "Simulated fire for the demo. Not real: zones and fire are made up."
# Its string in app/locales, for the screens' other languages.
DEMO_SCENARIO_NOTICE_KEY = "bugout.demo.scenario_notice"


def _box(west: float, south: float, east: float, north: float) -> dict:
    ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    return {"type": "Polygon", "coordinates": [ring]}


def _zone(name: str, level: str, geometry: dict) -> dict:
    # Same field names and coded levels as the official SREC layer.
    return {
        "type": "Feature",
        "geometry": geometry,
        "properties": {"IncidentName": name, "EvacLevel": level},
    }


def demo_scenario_layers() -> dict[str, dict]:
    """Fresh copies each call: the feed annotates evac properties in place."""
    return {
        "evacZones": {
            "type": "FeatureCollection",
            "features": [
                _zone(
                    "Demo Ridge Fire, Zone C (fictional)",
                    "03",
                    _box(-117.53, 47.655, -117.47, 47.705),
                ),
                _zone(
                    "Demo Ridge Fire, Zone B (fictional)",
                    "02",
                    _box(-117.47, 47.655, -117.44, 47.705),
                ),
                _zone(
                    "Demo Ridge Fire, Zone A (fictional)",
                    "01",
                    _box(-117.44, 47.650, -117.41, 47.705),
                ),
            ],
        },
        "firePerimeters": {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [-117.52, 47.670],
                                [-117.505, 47.665],
                                [-117.49, 47.672],
                                [-117.488, 47.688],
                                [-117.505, 47.695],
                                [-117.52, 47.685],
                                [-117.52, 47.670],
                            ]
                        ],
                    },
                    "properties": {"poly_IncidentName": "Demo Ridge Fire (fictional)"},
                }
            ],
        },
        "fireLocations": {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [-117.505, 47.68]},
                    "properties": {"IncidentName": "Demo Ridge Fire (fictional)"},
                }
            ],
        },
    }
