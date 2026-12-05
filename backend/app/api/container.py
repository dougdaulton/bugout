"""Wires adapters to the domain once per process; per-request services come from deps."""

from __future__ import annotations

from dataclasses import dataclass, field

import httpx
from sane_core.config import Settings as SaneSettings
from sane_core.config import get_settings as sane_settings
from sane_core.demo import DemoNotSeededError

from ..adapters.sane.maps import MapsHazardFeed, bugout_layers, register_layers
from ..adapters.sql.connections import OPENROUTESERVICE, AppApiKey
from ..adapters.sql.database import Database
from ..adapters.sql.groups import ensure_group, find_demo_group
from ..adapters.standalone.feeds import (
    CachedAlertFeed,
    NominatimGeocoder,
    NwsAlertFeed,
    OpenRouteServiceRouter,
)
from ..adapters.standalone.terrain import TerrainTiles
from ..config import Settings
from ..domain.access import AccessPolicy
from ..domain.firesim import FireSimulator
from ..domain.hazards import FeedRouteCheck
from ..domain.ports import AlertFeed, Geocoder, HazardFeed, RouteCheck, Router


def access_policy(settings: Settings, sane: SaneSettings) -> AccessPolicy:
    """Who joins Bugout's group on first sign-in, following Sane's sign-up gate.

    Open sign-up: anyone Sane lets make an account (a proved email) joins as a
    member. Otherwise the owner and Sane's sign-up allowlist; invitees in
    either case.
    """
    listed = sane.signup_mode == "allowlist"
    return AccessPolicy(
        owner_email=settings.owner_email,
        allowed_emails=sane.signup_allowed_email_set if listed else frozenset(),
        allowed_domains=sane.signup_allowed_domain_set if listed else frozenset(),
        open_signup=sane.signup_mode == "open",
    )


@dataclass
class Container:
    settings: Settings
    db: Database
    http: httpx.AsyncClient
    hazards: HazardFeed
    route_check: RouteCheck
    alerts: AlertFeed
    geocoder: Geocoder
    router: Router
    policy: AccessPolicy
    # The demo's made-up fire, built per place and cached (the Simulate view).
    fire_sim: FireSimulator = field(default_factory=FireSimulator)
    _group_id: str | None = field(default=None, init=False)

    @classmethod
    def build(cls, settings: Settings, **overrides: object) -> Container:
        http = overrides.get("http")
        if not isinstance(http, httpx.AsyncClient):
            http = httpx.AsyncClient(
                timeout=httpx.Timeout(15.0), headers={"User-Agent": settings.http_user_agent}
            )
        nws_ua = settings.http_user_agent
        if settings.contact_email:
            nws_ua = (
                f"{nws_ua[:-1]}; contact {settings.contact_email})"
                if nws_ua.endswith(")")
                else f"{nws_ua} ({settings.contact_email})"
            )
        db = overrides.get("db")
        if not isinstance(db, Database):
            db = Database(settings.database_url)
        # The fire and evac layers live on Sane's maps plugin, on the live feeds.
        # A demo's Simulate view is placed per visitor (``simulates``, deps).
        register_layers(bugout_layers(refresh_seconds=settings.feed_cache_seconds))
        maps = MapsHazardFeed()
        parts: dict[str, object] = dict(
            settings=settings,
            db=db,
            http=http,
            hazards=maps,
            route_check=maps,
            # Anyone may read alerts (no sign-in), so a short cache by point
            # keeps visitors from each costing an NWS call.
            alerts=CachedAlertFeed(NwsAlertFeed(http, nws_ua), settings.feed_cache_seconds),
            geocoder=NominatimGeocoder(http, settings.http_user_agent),
            # The key is the app's openrouteservice Connection, read per call.
            router=OpenRouteServiceRouter(
                http, AppApiKey(db, OPENROUTESERVICE), settings.openrouteservice_url
            ),
            policy=access_policy(settings, sane_settings()),
            fire_sim=FireSimulator(
                TerrainTiles(http, settings.http_user_agent) if settings.demo_terrain else None
            ),
        )
        parts.update(overrides)
        if "hazards" in overrides and "route_check" not in overrides:
            # A swapped-in feed (tests) is checked with the domain's own geometry.
            parts["route_check"] = FeedRouteCheck(overrides["hazards"])  # type: ignore[arg-type]
        return cls(**parts)  # type: ignore[arg-type]

    @property
    def simulates(self) -> bool:
        """Whether this site offers the Simulate view: demo sites only, unless DEMO_SCENARIO=0."""
        return self.settings.demo and self.settings.demo_scenario

    async def group_id(self) -> str:
        """The id of Bugout's group in ``sane.tenants``.

        Standalone: the ``bugout`` group, made on first use. A demo site uses
        Sane's demo group, which Sane's demo seed makes (``app.cli demo seed``
        at deploy, then the job worker's reset); it is looked up every time,
        as each reset remakes it. Before the first seed, Sane's
        ``demo_not_seeded`` (503).
        """
        if self.settings.demo:
            async for s in self.db.session():
                found = await find_demo_group(s)
            if found is None:
                raise DemoNotSeededError
            return found
        if self._group_id is None:
            async for s in self.db.session():
                self._group_id = await ensure_group(
                    s, self.settings.bugout_group, self.settings.bugout_group_name
                )
        assert self._group_id is not None
        return self._group_id

    async def close(self) -> None:
        await self.http.aclose()
        await self.db.dispose()
