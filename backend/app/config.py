"""Bugout's own settings, read from the environment (and .env in development).

Variable names are the ones the Next.js app already used, so an existing .env
keeps working. Sign-in, sessions and the sign-up gate are sane-core's, read by
sane-core's own settings; ``app/sane_env.py`` fills those from Bugout's names
(``AUTH_GOOGLE_ID``, ``ALLOWED_EMAILS``, ...). Sane would prefix app settings
(``BUGOUT_*``); see SANE.md.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sane_core.security.ratelimit import rate_limit

from app.adapters.standalone.feeds import OPENROUTESERVICE_URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://bugout:bugout@localhost:5432/bugout"

    # The owner's account: an admin of Bugout's group on first sign-in.
    owner_email: str | None = None

    # Where Google sends people back after sign-in. Sane's own path is
    # /api/v1/auth/oauth/google/callback; Bugout keeps the path its Google
    # client was registered with (under Auth.js), so the client works without
    # a console change. Empty: use Sane's path (register that one with Google).
    oauth_callback_path: str = "/api/auth/callback/{provider}"

    # How long an invite (a pre-approved email) stays open. Bugout's own
    # invites never expired; Sane's do (7 days by default).
    invite_ttl_days: int = 365

    openrouteservice_api_key: str | None = None
    # openrouteservice's base address, without the /v2/... path. Its old host,
    # api.openrouteservice.org, was shut down in Nov 2026; HeiGIT serves it now.
    openrouteservice_url: str = OPENROUTESERVICE_URL

    demo: bool = False
    # In demo mode, offer a Simulate button that swaps the live feeds (empty
    # outside an active order) for a made-up fire. DEMO_SCENARIO=0 hides it.
    demo_scenario: bool = True
    # The made-up fire runs faster uphill, on heights from the free AWS Terrain
    # Tiles (downloaded as needed, cached in memory). DEMO_TERRAIN=0: flat ground.
    demo_terrain: bool = True

    # Tenancy. Standalone Bugout is one group (a row in sane.tenants, found or
    # made by its slug) and one persona inside it. Its members are Sane users
    # with a membership in it. A demo site uses Sane's demo group instead.
    bugout_group: str = "bugout"
    bugout_group_name: str = "Bugout"
    bugout_persona_id: str = "default"

    # Upstream etiquette + caching.
    http_user_agent: str = "Bugout/0.2 (+https://bugout.report)"
    contact_email: str | None = None  # appended to the NWS User-Agent when set
    feed_cache_seconds: int = 60

    # The map's public reads (no sign-in needed): per-visitor limits on the two
    # that reach outside services, by client IP (Sane's rate limiter; behind a
    # proxy, Sane's TRUSTED_PROXIES must name it). Limits in the `limits`
    # notation Sane uses, e.g. "60/minute;1000/hour". The zones list and the
    # layer styles are fixed and served by the screens' server, so they have none.
    rate_limit_map_data: str = "60/minute;1000/hour"
    rate_limit_alerts: str = "60/minute;1000/hour"

    @field_validator("database_url")
    @classmethod
    def _async_driver(cls, v: str) -> str:
        # Accept the Node-style URL the old .env used.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+asyncpg://" + v[len(prefix) :]
        return v

    @field_validator("openrouteservice_url")
    @classmethod
    def _ors_url(cls, v: str) -> str:
        # A blank line in .env (OPENROUTESERVICE_URL=) means the default host.
        return v.strip() or OPENROUTESERVICE_URL

    @field_validator("rate_limit_map_data", "rate_limit_alerts")
    @classmethod
    def _limit(cls, v: str) -> str:
        # Sane parses a literal limit when the dependency is made; a bad one fails here.
        rate_limit("bugout.settings", v)
        return v

    @field_validator("demo", "demo_scenario", "demo_terrain", mode="before")
    @classmethod
    def _flag(cls, v: object) -> bool:
        return str(v).strip().lower() in ("1", "true", "yes")


@lru_cache
def get_settings() -> Settings:
    return Settings()
