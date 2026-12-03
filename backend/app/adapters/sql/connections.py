"""Bugout's service keys as Sane Connections.

A key Bugout uses to call an outside service lives in Sane's Connections store
(``sane.connections``), encrypted with ``CONNECTIONS_MASTER_KEY``, owned by the
app itself (owner ``app:<APP_ID>``, ``app:bugout``). Today that is one key:
openrouteservice's, for driving routes, as a ``custom-api-key`` connection
named ``openrouteservice`` (the name the plugin manifest already declares).
sane-core 1.1.0a1 has no openrouteservice type; ``custom-api-key`` is its type
for any single-secret API key, and the ``api-key-connect`` plugin that would
add per-provider ones is still a stub at that tag.

* The router reads the key at call time (:class:`AppApiKey`), so a key changed
  at ``/admin`` is used on the next route check, with no restart. It records
  the connection's health and last use the way ``sane_core.email`` does.
* On startup, :func:`seed_from_env` copies ``OPENROUTESERVICE_API_KEY`` into
  the connection when there is no connection yet, so an existing deploy keeps
  working. After that the connection is the key; the variable is not read.
* Admins see and replace keys through Bugout's ``/api/v1/admin/connections``:
  Sane's own ``/api/v1/connections`` routes manage the signed-in user's
  connections only, not the app's.

No key is ever logged or returned.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import ValidationError
from sane_core.auth.models import User
from sane_core.config import get_settings as sane_settings
from sane_core.connections import crypto
from sane_core.connections import service as connections
from sane_core.connections.models import Connection, ConnectionType, HealthStatus
from sane_core.connections.schemas import (
    ConnectionCreate,
    ConnectionUpdate,
    CustomApiKeyCredential,
)
from sane_core.connections.service import ConnectionOwner
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from ...sane_env import APP_ID as DEFAULT_APP_ID
from .database import Database

log = logging.getLogger("bugout.connections")

API_KEY_TYPE = ConnectionType.CUSTOM_API_KEY


@dataclass(frozen=True)
class KeySlot:
    """One service key Bugout knows: its connection name and where it is seeded from."""

    name: str
    label: str
    env: str


OPENROUTESERVICE = KeySlot(
    name="openrouteservice",
    label="openrouteservice (driving routes)",
    env="OPENROUTESERVICE_API_KEY",
)
KEY_SLOTS = {slot.name: slot for slot in (OPENROUTESERVICE,)}


def app_owner() -> ConnectionOwner:
    """The app's own connections: ``app:<APP_ID>`` (Sane's ``APP_ID``, ``bugout``)."""
    return ConnectionOwner.app(sane_settings().app_id or DEFAULT_APP_ID)


async def find_api_key_connection(s: AsyncSession, name: str) -> Connection | None:
    """The app's ``custom-api-key`` connection called ``name``, if there is one."""
    owner = app_owner()
    return await s.scalar(
        select(Connection).where(
            Connection.owner_kind == owner.kind.value,
            Connection.owner_id == owner.id,
            Connection.provider_type == API_KEY_TYPE,
            Connection.name == name,
        )
    )


def _reveal_api_key(connection: Connection) -> str:
    """Decrypt the connection's key. Raises on a bad ciphertext or payload."""
    payload = json.loads(crypto.decrypt(connection.encrypted_credentials, connection.key_version))
    return CustomApiKeyCredential.model_validate(payload).api_key


async def list_app_connections(s: AsyncSession) -> list[Connection]:
    """Every connection the app owns, newest first (no secrets)."""
    return await connections.list_connections(s, owner=app_owner())


async def set_api_key(s: AsyncSession, name: str, api_key: str, *, actor: User) -> Connection:
    """Create or replace the app's key ``name``; audited as ``actor``."""
    credentials = CustomApiKeyCredential(api_key=api_key)
    found = await find_api_key_connection(s, name)
    if found is None:
        return await connections.create_connection(
            s,
            owner=app_owner(),
            payload=ConnectionCreate(name=name, credentials=credentials),
            actor=actor,
        )
    return await connections.update_connection(
        s,
        owner=app_owner(),
        connection=found,
        payload=ConnectionUpdate(credentials=credentials),
        actor=actor,
    )


async def seed_api_key(db: Database, slot: KeySlot, api_key: str | None) -> str:
    """Store ``api_key`` as the app's key ``slot.name`` if it has none yet.

    Returns ``"created"``, ``"exists"`` (left as it is), ``"differs"`` (left
    as it is, though the variable holds another key), or ``"skipped"`` (no
    key given). The connection always wins over the variable: a key changed
    at ``/admin`` is not overwritten by a restart.
    """
    api_key = (api_key or "").strip()
    if not api_key:
        return "skipped"
    async with db.sessionmaker() as s:
        found = await find_api_key_connection(s, slot.name)
        if found is not None:
            try:
                same = _reveal_api_key(found) == api_key
            except (crypto.CredentialTamperError, ValidationError, ValueError):
                same = False
            return "exists" if same else "differs"
        try:
            await connections.create_connection(
                s,
                owner=app_owner(),
                payload=ConnectionCreate(
                    name=slot.name, credentials=CustomApiKeyCredential(api_key=api_key)
                ),
                actor=None,  # Sane itself ("system") in the audit log
            )
            await s.commit()
        except IntegrityError:
            # Another worker seeded it first.
            await s.rollback()
            return "exists"
    return "created"


async def seed_from_env(db: Database, env: dict[str, str | None]) -> None:
    """Seed each known key from its variable (startup). Never stops the API starting."""
    for slot in KEY_SLOTS.values():
        try:
            result = await seed_api_key(db, slot, env.get(slot.env))
        except (SQLAlchemyError, OSError, crypto.MasterKeyMissingError):
            log.warning("connection seed failed: %s (the API starts without it)", slot.name)
            continue
        if result == "created":
            log.info("connection seeded from %s: %s", slot.env, slot.name)
        elif result == "differs":
            log.warning(
                "%s differs from the stored %s connection; the connection is used "
                "(change it at /admin)",
                slot.env,
                slot.name,
            )


class AppApiKey:
    """An outside service's key, read from the app's connection at call time."""

    def __init__(self, db: Database, slot: KeySlot) -> None:
        self.db = db
        self.slot = slot

    async def get(self) -> str | None:
        """The key; None with no connection, an unreadable one, or no database."""
        try:
            async with self.db.sessionmaker() as s:
                found = await find_api_key_connection(s, self.slot.name)
                if found is None:
                    return None
                return _reveal_api_key(found)
        except (
            SQLAlchemyError,
            OSError,
            crypto.CredentialTamperError,
            ValidationError,
            ValueError,
        ) as exc:
            # The caller treats "no key" as "routing unavailable" and falls back.
            log.warning("connection unreadable: %s (%s)", self.slot.name, type(exc).__name__)
            return None

    async def report(self, ok: bool) -> None:
        """Record a use: health ``ok`` or ``failed`` (the service refused the key)."""
        try:
            async with self.db.sessionmaker() as s:
                found = await find_api_key_connection(s, self.slot.name)
                if found is None:
                    return
                found.health_status = HealthStatus.OK if ok else HealthStatus.FAILED
                found.last_used_at = datetime.now(UTC)
                await s.commit()
        except (SQLAlchemyError, OSError):
            log.warning("connection health not recorded: %s", self.slot.name)
