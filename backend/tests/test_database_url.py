"""DATABASE_URL as compose writes it: postgresql://, with no driver.

Sane reads DATABASE_URL as given, and with no driver SQLAlchemy opens it with
psycopg, which refuses the ``server_settings`` Sane's migrations pass, so the
deploy step (``python -m app.cli db upgrade``) failed. ``app.sane_env`` gives
such a URL asyncpg's driver before Sane reads it.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest
from sqlalchemy.engine import make_url

from app.sane_env import apply, async_database_url

from .conftest import BACKEND, fresh_postgres, needs_postgres, scratch_db_name


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgresql://u:p@db:5432/bugout", "postgresql+asyncpg://u:p@db:5432/bugout"),
        ("postgres://u:p@db:5432/bugout", "postgresql+asyncpg://u:p@db:5432/bugout"),
        (" postgresql://u:p@db/bugout ", "postgresql+asyncpg://u:p@db/bugout"),
        ("postgresql+asyncpg://u:p@db/bugout", "postgresql+asyncpg://u:p@db/bugout"),
        ("postgresql+psycopg://u:p@db/bugout", "postgresql+psycopg://u:p@db/bugout"),
    ],
)
def test_a_url_with_no_driver_gets_asyncpg(given, expected):
    assert async_database_url(given) == expected


def test_apply_rewrites_database_url_in_place():
    env = {"DATABASE_URL": "postgresql://u:p@db:5432/bugout"}
    apply(env)
    assert env["DATABASE_URL"] == "postgresql+asyncpg://u:p@db:5432/bugout"


def test_apply_leaves_a_missing_database_url_missing():
    env: dict[str, str] = {}
    apply(env)
    assert "DATABASE_URL" not in env


@needs_postgres
def test_the_deploy_step_migrates_with_compose_s_plain_url():
    """``python -m app.cli db upgrade``, as the migrate service runs it."""
    url = fresh_postgres(os.environ["TEST_POSTGRES_URL"], scratch_db_name("bugout_plain_url"))
    plain = make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)
    assert plain.startswith("postgresql://")
    env = {**os.environ, "DATABASE_URL": plain}
    done = subprocess.run(
        [sys.executable, "-m", "app.cli", "db", "upgrade"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-2000:]
