"""Settings, read from the environment (and .env in development).

Variable names are the ones the Next.js app already used, so an existing .env
keeps working. Sane would prefix app settings (``BUGOUT_*``); see SANE.md.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://bugout:bugout@localhost:5432/bugout"

    # Public origin of the site (the Next.js app, which proxies /api to us).
    auth_url: str = "http://localhost:3000"
    auth_secret: str = DEV_SECRET

    owner_email: str | None = None
    allowed_emails: str = ""

    auth_google_id: str | None = None
    auth_google_secret: str | None = None
    # Kept at the path the Google OAuth client was registered with under Auth.js,
    # so the existing client works without a console change.
    google_redirect_path: str = "/api/auth/callback/google"

    resend_api_key: str | None = None
    email_from: str = "Bugout <noreply@bugout.report>"

    openrouteservice_api_key: str | None = None

    demo: bool = False
    # In demo mode, show a made-up fire instead of the live feeds (which are empty
    # outside an active order). Set DEMO_SCENARIO=0 to show live data in a demo.
    demo_scenario: bool = True

    # Tenancy. Standalone Bugout is one group (a row in sane.tenants, found or
    # made by its slug) and one persona inside it.
    bugout_group: str = "bugout"
    bugout_group_name: str = "Bugout"
    bugout_persona_id: str = "default"

    session_cookie_name: str = "sane_session"
    session_ttl_days: int = 30
    magic_link_minutes: int = 15
    # Sign-in email limits, per rolling window: per address (counted in the
    # database) and per client IP (counted in each worker's memory).
    magic_link_window_minutes: int = 15
    magic_link_max_per_email: int = 3
    magic_link_max_per_ip: int = 10

    # Upstream etiquette + caching.
    http_user_agent: str = "Bugout/0.2 (+https://bugout.report)"
    contact_email: str | None = None  # appended to the NWS User-Agent when set
    feed_cache_seconds: int = 60

    @field_validator("database_url")
    @classmethod
    def _async_driver(cls, v: str) -> str:
        # Accept the Node-style URL the old .env used.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+asyncpg://" + v[len(prefix) :]
        return v

    @field_validator("demo", "demo_scenario", mode="before")
    @classmethod
    def _flag(cls, v: object) -> bool:
        return str(v).strip().lower() in ("1", "true", "yes")

    @model_validator(mode="after")
    def _real_secret_on_https(self) -> Settings:
        # The dev default signs the OAuth state cookie; never serve it publicly.
        if self.cookie_secure and self.auth_secret == DEV_SECRET:
            raise ValueError("AUTH_SECRET must be set when AUTH_URL is https")
        return self

    @property
    def allowed_email_set(self) -> frozenset[str]:
        return frozenset(e.strip().lower() for e in self.allowed_emails.split(",") if e.strip())

    @property
    def google_enabled(self) -> bool:
        return bool(self.auth_google_id and self.auth_google_secret)

    @property
    def email_enabled(self) -> bool:
        return bool(self.resend_api_key)

    @property
    def cookie_secure(self) -> bool:
        return self.auth_url.startswith("https://")

    @property
    def public_url(self) -> str:
        return self.auth_url.rstrip("/")


@lru_cache
def get_settings() -> Settings:
    return Settings()
