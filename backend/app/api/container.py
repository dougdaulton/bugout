"""Wires adapters to the domain once per process; per-request services come from deps."""

from __future__ import annotations

from dataclasses import dataclass, field

import httpx

from ..adapters.sane.maps import MapsHazardFeed, bugout_layers, register_layers
from ..adapters.sql.database import Database
from ..adapters.sql.groups import ensure_group
from ..adapters.standalone.feeds import (
    LogMailer,
    NominatimGeocoder,
    NwsAlertFeed,
    OpenRouteServiceRouter,
    ResendMailer,
)
from ..config import Settings
from ..domain.access import AccessPolicy
from ..domain.demo import DEMO_SCENARIO_NOTICE
from ..domain.hazards import FeedRouteCheck
from ..domain.ports import AlertFeed, Geocoder, HazardFeed, Mailer, RouteCheck, Router
from .ratelimit import SlidingWindowLimiter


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
    mailer: Mailer
    policy: AccessPolicy
    signin_ip_limiter: SlidingWindowLimiter
    _group_id: str | None = field(default=None, init=False)

    @classmethod
    def build(cls, settings: Settings, **overrides: object) -> Container:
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
        mailer: Mailer = (
            ResendMailer(http, settings.resend_api_key, settings.email_from)
            if settings.resend_api_key
            else LogMailer()
        )
        # The fire and evac layers live on Sane's maps plugin: live feeds, or the
        # demo's made-up fire served through the same plugin.
        scenario = settings.demo and settings.demo_scenario
        register_layers(
            bugout_layers(scenario=scenario, refresh_seconds=settings.feed_cache_seconds)
        )
        maps = MapsHazardFeed(notice=DEMO_SCENARIO_NOTICE if scenario else None)
        parts: dict[str, object] = dict(
            settings=settings,
            db=Database(settings.database_url),
            http=http,
            hazards=maps,
            route_check=maps,
            alerts=NwsAlertFeed(http, nws_ua),
            geocoder=NominatimGeocoder(http, settings.http_user_agent),
            router=OpenRouteServiceRouter(http, settings.openrouteservice_api_key),
            mailer=mailer,
            signin_ip_limiter=SlidingWindowLimiter(
                settings.magic_link_max_per_ip, settings.magic_link_window_minutes * 60
            ),
            policy=AccessPolicy(
                owner_email=settings.owner_email, allowed_emails=settings.allowed_email_set
            ),
        )
        parts.update(overrides)
        if "hazards" in overrides and "route_check" not in overrides:
            # A swapped-in feed (tests) is checked with the domain's own geometry.
            parts["route_check"] = FeedRouteCheck(overrides["hazards"])  # type: ignore[arg-type]
        return cls(**parts)  # type: ignore[arg-type]

    async def group_id(self) -> str:
        """The id of Bugout's group in ``sane.tenants``, made on first use."""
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
