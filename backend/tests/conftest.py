from __future__ import annotations

import os
from pathlib import Path

# The app boots on sane-core, which validates its own settings when app.main is
# imported. conftest runs before any test module, so set test-only values here.
os.environ.setdefault("ENV", "test")
os.environ.setdefault("SECRET_KEY", "test-secret-" + "0" * 40)
# A Fernet key (32 url-safe base64 bytes), test-only.
os.environ.setdefault("CONNECTIONS_MASTER_KEY", "dGVzdC1vbmx5LWNvbm5lY3Rpb25zLWtleS0wMDAwMDA=")
# No background loops under test.
os.environ.setdefault("REGISTRY_HEALTH_INTERVAL_SECONDS", "0")
os.environ.setdefault("I18N_OVERRIDES_REFRESH_SECONDS", "0")

import contextlib
from collections.abc import Iterator

import pytest
from sane_core.config import get_settings as sane_settings
from sane_core.database import reset_engine
from sane_core.jobs import import_job_modules
from sane_core.migrations import upgrade_database
from sane_core.plugins.builtin.oauth_connect import magic_link as sane_magic_link
from sane_core.security.ratelimit import reset_rate_limits

BACKEND = Path(__file__).resolve().parents[1]
ORIGIN = "http://testserver"

needs_postgres = pytest.mark.skipif(
    not os.environ.get("TEST_POSTGRES_URL"), reason="set TEST_POSTGRES_URL to run"
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@contextlib.contextmanager
def _database_url(url: str) -> Iterator[None]:
    """Point Sane's settings (and Bugout's) at ``url`` for the duration."""
    before = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    sane_settings.cache_clear()
    try:
        yield
    finally:
        if before is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = before
        sane_settings.cache_clear()


def migrate(url: str) -> None:
    """The deploy step: Sane's track to head, then Bugout's (sane_core.cli db upgrade)."""
    with _database_url(url):
        upgrade_database(BACKEND / "alembic.ini")


@pytest.fixture
def database_url() -> str:
    """A freshly migrated Postgres database (Sane rejects SQLite)."""
    base = os.environ.get("TEST_POSTGRES_URL")
    if not base:
        pytest.skip("set TEST_POSTGRES_URL to run")
    url = fresh_postgres(base, scratch_db_name("bugout_test"))
    migrate(url)
    return url


@pytest.fixture
async def configure(monkeypatch, database_url):
    """Set Sane's settings for one test: its database, plus the given env."""

    async def go(**env: str) -> None:
        monkeypatch.setenv("DATABASE_URL", database_url)
        monkeypatch.setenv("APP_BASE_URL", ORIGIN)
        monkeypatch.setenv("ALLOWED_ORIGINS", ORIGIN)
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        sane_settings.cache_clear()
        await reset_engine()
        reset_rate_limits()
        sane_magic_link.reset_rate_limiters()

    yield go
    await reset_engine()
    sane_settings.cache_clear()


def load_demo_seeders() -> None:
    """Register Bugout's demo seeder as Sane's CLI and job worker do: JOBS_MODULES."""
    import_job_modules(sane_settings().jobs_module_list)


def scratch_db_name(name: str) -> str:
    """``name``, plus ``TEST_POSTGRES_SUFFIX`` so test runs can share one server."""
    suffix = os.environ.get("TEST_POSTGRES_SUFFIX", "")
    return f"{name}_{suffix}" if suffix else name


def fresh_postgres(base_url: str, name: str) -> str:
    """Drop and recreate ``name`` on the server in ``base_url``; return its URL."""
    import asyncio

    from sqlalchemy import text
    from sqlalchemy.engine import make_url
    from sqlalchemy.ext.asyncio import create_async_engine

    async def reset() -> None:
        engine = create_async_engine(base_url, isolation_level="AUTOCOMMIT")
        async with engine.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            await conn.execute(text(f'CREATE DATABASE "{name}"'))
        await engine.dispose()

    asyncio.run(reset())
    return make_url(base_url).set(database=name).render_as_string(hide_password=False)
