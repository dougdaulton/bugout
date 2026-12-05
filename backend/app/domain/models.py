"""Domain records. Plain dataclasses: no ORM, no pydantic, no web types."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

LandmarkKind = Literal["home", "rally", "person", "place"]
LANDMARK_KINDS: tuple[LandmarkKind, ...] = ("home", "rally", "person", "place")

Role = Literal["admin", "member"]

# Official Spokane colour scheme: Level 1 = green, 2 = yellow, 3 = red.
# "unknown" means the evacuation feed could not be read, so we can't say either way.
# It must never be shown as "none": an outage is not an all-clear.
ZoneStatus = Literal["l1", "l2", "l3", "none", "unknown"]
STATUS_RANK: dict[ZoneStatus, int] = {"none": 0, "unknown": 1, "l1": 2, "l2": 3, "l3": 4}

RouteMode = Literal["driving", "straight-line"]

# GeoJSON is passed around as plain dicts; upstream schemas vary, so the domain
# guards at runtime instead of modelling every field.
FeatureCollection = dict[str, Any]
LngLat = tuple[float, float]


def empty_fc() -> FeatureCollection:
    return {"type": "FeatureCollection", "features": []}


@dataclass(frozen=True)
class Scope:
    """Who is asking, and inside which tenant/persona.

    Mirrors Sane's ``TenantScope``. ``tenant_id`` is the id of a Sane group
    (a ``sane.tenants`` row) and ``persona_id`` a text slug; standalone runs
    use Bugout's one group and the ``default`` persona. Services take the scope
    as an argument and never read it from a global, so only the API layer
    decides where it comes from.
    """

    user_id: str
    tenant_id: str
    persona_id: str


@dataclass(frozen=True)
class Account:
    """A signed-in account, as the sign-in provider (Sane) knows it.

    ``email_verified`` is True when an identity provider or an emailed link
    proved the person owns ``email``; only then can the email join them.
    """

    id: str
    email: str | None
    name: str | None = None
    email_verified: bool = False


@dataclass(frozen=True)
class Principal:
    """A member of Bugout's group: the signed-in account plus its role there."""

    id: str
    email: str | None
    name: str | None
    role: Role = "member"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


MembershipStatus = Literal["approved", "pending", "removed"]


@dataclass(frozen=True)
class Membership:
    """One account's place in Bugout's group (Sane's membership)."""

    role: Role
    status: MembershipStatus


@dataclass
class Landmark:
    id: str
    user_id: str
    name: str
    kind: LandmarkKind
    lat: float
    lng: float
    notes: str | None
    shared: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True)
class LandmarkDraft:
    """A validated new landmark (see ``landmarks.validate_draft``)."""

    name: str
    kind: LandmarkKind
    lat: float
    lng: float
    notes: str | None = None
    shared: bool = False


@dataclass(frozen=True)
class ZoneHit:
    status: ZoneStatus
    zone_name: str | None


@dataclass(frozen=True)
class RouteResult:
    coords: list[LngLat]
    distance_miles: float | None
    duration_min: float | None
    mode: RouteMode


@dataclass(frozen=True)
class PathDanger:
    crosses_fire: bool
    active_evac_zones: list[str]
    worst: ZoneStatus
    # Hazard layers that could not be read; any entry means the check is incomplete.
    missing_layers: tuple[str, ...] = ()


@dataclass(frozen=True)
class AlertSummary:
    id: str
    event: str
    headline: str
    severity: str
    urgency: str
    area_desc: str
    expires: str | None
    has_geometry: bool


@dataclass(frozen=True)
class GeoCandidate:
    label: str
    lat: float
    lng: float


@dataclass
class Member:
    id: str
    email: str | None
    name: str | None
    role: Role
    created_at: datetime | None = None


@dataclass
class Invite:
    """An open invitation (a pre-approved email) to join Bugout's group."""

    id: str
    email: str
    invited_by: str | None
    role: Role = "member"
    created_at: datetime | None = None


@dataclass(frozen=True)
class MapData:
    fetched_at: datetime
    evac_zones: FeatureCollection
    fire_perimeters: FeatureCollection
    fire_locations: FeatureCollection
    errors: list[str] = field(default_factory=list)
    # Set when the layers are not live data (the demo's simulated fire): the
    # English text, and the key of its string for other languages.
    notice: str | None = None
    notice_key: str | None = None
    # The demo's Simulate view: where the made-up fire was placed (``anchor``,
    # [lng, lat]) and the fixed place's name when it isn't the visitor's home.
    simulation: dict[str, Any] | None = None
    # The demo's Replay view: this step, the whole timeline, and the incident.
    replay: dict[str, Any] | None = None
