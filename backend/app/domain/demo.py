"""Fictional demo dataset for the portfolio instance (DEMO=1 only).

Every person here is made up: @example.com addresses, places offset from city
centres. No real people, no real addresses.
"""

from __future__ import annotations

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
# a made-up fire (``firesim``): placed around the visitor's own home when they
# have one, otherwise around a fixed public place. Every name says it is fictional.

DEMO_SCENARIO_NOTICE = "Demo: simulated fire, not a live alert"
# Its string in app/locales, for the screens' other languages.
DEMO_SCENARIO_NOTICE_KEY = "bugout.demo.scenario_notice"

# The fixed public place the fire is placed around for a visitor without a home
# (Doug's pick, 2026-12-04; its OpenStreetMap point).
SIM_PLACE_NAME = "Safeway"
SIM_PLACE: LngLat = (-117.4882, 47.7397)
