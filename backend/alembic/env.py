"""Alembic environment: Bugout's own track, in the ``bugout`` schema.

Sane's tables are migrated by Sane's own track, which runs first:
``python -m sane_core.cli db upgrade`` (run from this folder) brings Sane's
track to head and then this one. ``run_track`` keeps this track's version
table in ``bugout`` and compares only ``bugout`` tables, so Sane's are never
touched. The URL is DATABASE_URL, as the app reads it.
"""

from __future__ import annotations

from logging.config import fileConfig

from sane_core.migrations import run_track
from sqlalchemy import Engine, event

from alembic import context
from app.adapters.sql import tables  # noqa: F401 - registers the tables
from app.adapters.sql.base import SCHEMA, Base
from app.config import Settings

config = context.config
if config.config_file_name and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)


def _public_search_path(_dialect, _conn_rec, _cargs, cparams) -> None:  # type: ignore[no-untyped-def]
    # Postgres's default search_path starts with "$user". When the database
    # user is named like the schema (user "bugout", schema "bugout"), the
    # schema becomes the connection's default one, and Alembic then compares
    # it as "no schema": `alembic check` and autogenerate see every table as
    # missing. Migrations connect with search_path = public instead.
    # sane-core 1.1.0a1 doesn't do this itself; drop this once it does.
    cparams.setdefault("server_settings", {})["search_path"] = "public"


event.listen(Engine, "do_connect", _public_search_path)
try:
    run_track(
        schema=SCHEMA,
        target_metadata=Base.metadata,
        url=config.attributes.get("url") or Settings().database_url,
    )
finally:
    event.remove(Engine, "do_connect", _public_search_path)
