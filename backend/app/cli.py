"""Sane's operator CLI with Bugout's settings names: ``python -m app.cli ...``.

The same commands as ``python -m sane_core.cli`` (``db upgrade``, ``demo
seed``, ``admin grant``, ...). Going through Bugout's package first fills
Sane's settings from Bugout's names (``app/sane_env.py``), so the deploy step
reads the same ``.env`` as the API.

Bugout adds one command of its own, for the move onto Sane:

``import-legacy --from-url URL [--apply]``
    Bring a Bugout database from before Sane (its tables in ``public``) into
    this one (``DATABASE_URL``, already upgraded). A dry run unless
    ``--apply``. See ``app/adapters/sql/legacy_import.py`` and
    docs/Import_Legacy.md.

``db upgrade`` first checks that ``DATABASE_URL`` isn't such an old database,
because Sane's own track can't run on one (it makes ``public.users`` before
moving it into the ``sane`` schema) and would stop with a less helpful error.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from sane_core.cli.__main__ import main as sane_main
from sqlalchemy import pool, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

from .config import Settings

OLD_LAYOUT_MESSAGE = (
    "This database still holds Bugout's tables from before Sane (public.landmarks), "
    "so it can't be upgraded in place. Upgrade a new, empty database and bring the old "
    "rows into it with the import script: python -m app.cli import-legacy --from-url "
    "<the old database>. See docs/Import_Legacy.md."
)


def _has_old_layout(url: str) -> bool:
    async def check() -> bool:
        engine = create_async_engine(url, poolclass=pool.NullPool)
        try:
            async with engine.connect() as c:
                found = await c.scalar(text("SELECT to_regclass('public.landmarks')"))
                return found is not None
        finally:
            await engine.dispose()

    try:
        return asyncio.run(check())
    except (SQLAlchemyError, OSError):
        return False  # can't look: let the upgrade itself report it


def import_legacy(argv: list[str]) -> int:
    from .adapters.sql.legacy_import import LegacyImportError, describe_url, run_import

    parser = argparse.ArgumentParser(
        prog="python -m app.cli import-legacy",
        description=(
            "Import a Bugout database from before Sane (users, invites and landmarks in "
            "public) into this one (DATABASE_URL, after `db upgrade`). A dry run unless "
            "--apply is given. The old database is only read."
        ),
    )
    parser.add_argument(
        "--from-url",
        required=True,
        metavar="URL",
        help="the old database, e.g. postgresql://user:pass@db:5432/bugout_legacy",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        dest="apply",
        action="store_false",
        help="report counts and problems, write nothing (the default)",
    )
    mode.add_argument(
        "--apply",
        dest="apply",
        action="store_true",
        help="import, in one transaction that rolls back on any error",
    )
    parser.set_defaults(apply=False)
    args = parser.parse_args(argv)

    settings = Settings()
    print("Bugout legacy import: " + ("APPLY" if args.apply else "DRY RUN"))
    print(f"Old database: {describe_url(args.from_url)}")
    print(f"This database: {describe_url(settings.database_url)}\n")
    try:
        outcome = asyncio.run(
            run_import(args.from_url, settings.database_url, apply=args.apply, settings=settings)
        )
    except LegacyImportError as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        return 1
    print("\n".join(outcome.lines))
    return outcome.exit_code


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["import-legacy"]:
        return import_legacy(argv[1:])
    if argv[:2] == ["db", "upgrade"] and _has_old_layout(Settings().database_url):
        print(OLD_LAYOUT_MESSAGE, file=sys.stderr)
        return 1
    return sane_main(argv)


if __name__ == "__main__":
    sys.exit(main())
