from __future__ import annotations

import os
from pathlib import Path

import pytest
from alembic.config import Config

from alembic import command

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def migrate(url: str, revision: str = "head") -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["url"] = url
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, revision)


def _postgres_params() -> list:
    params = [pytest.param("sqlite", id="sqlite")]
    if os.environ.get("TEST_POSTGRES_URL"):
        params.append(pytest.param("postgres", id="postgres"))
    return params


@pytest.fixture(params=_postgres_params())
def database_url(request, tmp_path) -> str:
    """A freshly migrated database: SQLite always, Postgres when TEST_POSTGRES_URL is set."""
    if request.param == "sqlite":
        url = f"sqlite+aiosqlite:///{tmp_path / 'bugout.db'}"
    else:
        url = _fresh_postgres(os.environ["TEST_POSTGRES_URL"], "bugout_test")
    migrate(url)
    return url


def _fresh_postgres(base_url: str, name: str) -> str:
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
