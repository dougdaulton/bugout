"""Application factory: Bugout on the sane-core substrate.

``create_sane_app`` builds the app (logging, request ids, security headers,
CSRF origin check, locale, rate limits, the error envelope) and Sane's own
routes, sign-in among them: ``/api/v1/auth/*`` (session cookie, ``me``,
logout, Google and emailed-link sign-in, and the one-click demo sign-in when
``DEMO`` is on). Bugout adds its routers through ``extra_routers``; they mount
first, so where a path is in both (``/api/v1/health``) Bugout's answers.

Who may use Bugout is membership of Bugout's group (``deps.current_member``).
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, FastAPI
from fastapi.responses import JSONResponse
from sane_core.demo import seed_demo
from sane_core.i18n import add_catalog
from sane_core.main import create_sane_app
from sane_core.plugins.builtin.oauth_connect import oauth as sane_oauth
from sane_core.security.ratelimit import rate_limit
from sqlalchemy import text

from .. import __version__
from ..adapters.sql import demo_seed  # noqa: F401  (registers Bugout's demo seeder)
from ..adapters.sql.connections import seed_from_env
from ..config import Settings, get_settings
from ..domain import views
from .container import Container
from .deps import CurrentUser, GroupId
from .errors import install_error_handlers
from .v1 import admin, data

log = logging.getLogger("bugout")

# Bugout's own strings (``bugout.*`` keys), one .po file per language; see
# docs/TRANSLATIONS.md.
LOCALES = Path(__file__).resolve().parent.parent / "locales"

# Sane's own callback path, kept so an empty OAUTH_CALLBACK_PATH restores it.
SANE_CALLBACK_PATH = sane_oauth.CALLBACK_PATH


def _use_callback_path(settings: Settings) -> str:
    """Point Sane's Google sign-in at Bugout's registered callback path.

    The Google client was registered with ``/api/auth/callback/google`` (the
    path Auth.js used). Sane builds the ``redirect_uri`` it sends Google from
    ``oauth.CALLBACK_PATH``, so setting it here keeps that registration
    working; the same handler is mounted at that path below.
    """
    path = settings.oauth_callback_path or SANE_CALLBACK_PATH
    sane_oauth.CALLBACK_PATH = path
    return path


def create_app(settings: Settings | None = None, **overrides: object) -> FastAPI:
    """Build the app. ``overrides`` swap container parts (feeds, db) in tests."""
    settings = settings or get_settings()
    container = Container.build(settings, **overrides)
    # Loading again (each test app) just replaces Bugout's strings.
    add_catalog(LOCALES, domain="bugout")

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        # Runs inside sane-core's lifespan (FastAPI merges a router's lifespan
        # into the app's on include).
        if settings.demo:
            async for s in container.db.session():
                result = await seed_demo(s)
                if result.created:
                    log.info("demo data seeded")
        # Service keys are Sane Connections; a key still only in the
        # environment becomes one on first start (see adapters/sql/connections.py).
        await seed_from_env(
            container.db, {"OPENROUTESERVICE_API_KEY": settings.openrouteservice_api_key}
        )
        yield
        await container.close()

    v1 = APIRouter(prefix="/api/v1", lifespan=lifespan)

    @v1.get("/health", tags=["meta"])
    async def health() -> JSONResponse:
        """Health check at sane-core's path: the API is up and can reach its database."""
        try:
            async with container.db.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        except Exception:
            log.exception("health check: database unreachable")
            return JSONResponse(
                {"status": "error", "database": "unreachable", "version": __version__},
                status_code=503,
            )
        return JSONResponse({"status": "ok", "version": __version__})

    @v1.get("/membership", tags=["auth"])
    async def membership(user: CurrentUser, group: GroupId) -> dict[str, Any]:
        """The signed-in user's place in Bugout: their group and role.

        Who they are is Sane's ``/api/v1/auth/me``. This joins them to Bugout's
        group on their first visit when they may (owner, allowlist, invite);
        403 ``not_a_member`` when they may not.
        """
        return views.membership_view(user, group)

    v1.include_router(data.router)
    v1.include_router(admin.router)

    routers = [v1]
    path = _use_callback_path(settings)
    if path != SANE_CALLBACK_PATH:
        callback = APIRouter()
        callback.add_api_route(
            path,
            sane_oauth.callback,
            methods=["GET"],
            include_in_schema=False,
            dependencies=[Depends(rate_limit("oauth"))],
        )
        routers.append(callback)

    app = create_sane_app(
        title="Bugout API",
        description="Bugout: wildfire and evacuation-zone planning, on sane-core.",
        extra_routers=routers,
        enable_tenancy=False,
    )
    app.version = __version__
    app.state.container = container
    # After sane-core's handlers, so Bugout's envelope wins for its own errors.
    install_error_handlers(app)
    return app
