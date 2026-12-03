"""Declarative base for Bugout's own tables, on sane-core's conventions.

Bugout's tables live in the ``bugout`` Postgres schema, beside Sane's own
``sane`` schema, and are migrated by Bugout's own Alembic track
(``alembic/``). Ids are UUIDv7 strings, timestamps are timezone-aware, and a
group-owned table points at ``sane.tenants`` with a real foreign key
(``TenantScopedMixin``). Every read of a group-owned table goes through
``scope_to_tenant``. See Sane's docs/DATA_MODEL.md.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sane_core.database import TimestampMixin, UUIDMixin, new_uuid
from sane_core.migrations import schema_metadata
from sane_core.tenancy.filter import scope_to_tenant
from sane_core.tenancy.models import TenantScopedMixin
from sqlalchemy.orm import DeclarativeBase

__all__ = [
    "SCHEMA",
    "Base",
    "TenantScopedMixin",
    "TimestampMixin",
    "UUIDMixin",
    "new_uuid",
    "scope_to_tenant",
    "utcnow",
]

# Bugout's Postgres schema and the name of its Alembic track.
SCHEMA = "bugout"


class Base(DeclarativeBase):
    metadata = schema_metadata(SCHEMA)


def utcnow() -> datetime:
    return datetime.now(UTC)
