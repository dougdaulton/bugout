"""One-time import of a Bugout database from before Sane: ``python -m app.cli import-legacy``.

Bugout before Sane kept its own tables in Postgres's ``public`` schema:
``users``, ``invites`` and ``landmarks``, plus sign-in tables (``auth_sessions``
and ``magic_link_tokens``, and Auth.js's ``accounts``, ``sessions`` and
``verification_tokens`` on a database the Next.js app made). This reads them
from that old database and writes them into an upgraded Sane database:

* each old user becomes a Sane user (``sane.users``: email, ``name`` as
  ``display_name``, ``email_verified`` as ``email_verified_at``) with an
  approved membership in Bugout's group, keeping their old role (``admin`` or
  ``member``). An email that already has a Sane user reuses that user, and an
  approved membership it already has is kept as it is;
* each open invite (not yet claimed; Bugout's own invites never expired)
  becomes a Sane invite to Bugout's group, role ``member``, with a fresh token
  and ``INVITE_TTL_DAYS`` (365) to run;
* each landmark becomes a ``bugout.landmarks`` row in Bugout's group and
  persona, owned by its owner's new user id, with a new UUIDv7 id and its
  ``created_at`` and ``updated_at`` kept.

Sessions, sign-in links and Google account links are not carried: everyone
signs in again, and Sane links Google by the proved email on the first
sign-in.

The old database is a separate database (a restored copy of the old one, or
the old one itself), read in a read-only transaction: nothing in it is
changed. It has to be separate because Sane's own migration track creates
``users``, ``sessions``, ``invites`` and ``magic_link_tokens`` in ``public``
before moving them into the ``sane`` schema, so ``db upgrade`` can't run on a
database that still holds the old tables.

Everything is written in one transaction, which rolls back on any error, and
ends with a Sane audit event (action ``bugout.legacy_import``). That event is
the record that the import ran: a later run finds it and does nothing. Audit
events are append-only, so the record can't be lost by accident.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sane_core.audit.models import AuditEvent
from sane_core.audit.service import record_audit
from sane_core.auth.models import User
from sane_core.auth.service import create_user, get_user_by_email
from sane_core.tenancy import groups as svc
from sane_core.tenancy.models import Invite as InviteRow
from sane_core.tenancy.models import MembershipStatus, Tenant
from sane_core.users.service import DISPLAY_NAME_MAX, clean_display_name, update_profile
from sqlalchemy import func, pool, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ...config import Settings
from ...domain.models import LANDMARK_KINDS
from .base import new_uuid
from .groups import find_group
from .members import SqlMemberRepository
from .tables import LandmarkRow

# The audit action that records a finished import.
MARKER_ACTION = "bugout.legacy_import"
# Held for the import's transaction, so two runs at once can't both import.
LOCK_KEY = 0x6275676F75740A  # "bugout\n"

# The old tables in public, in an order that drops cleanly.
LEGACY_TABLES = (
    "landmarks",
    "invites",
    "auth_sessions",
    "magic_link_tokens",
    "sessions",
    "accounts",
    "verification_tokens",
    "users",
)
# Sign-in state that isn't carried across.
NOT_CARRIED = ("auth_sessions", "magic_link_tokens", "sessions", "accounts", "verification_tokens")
# Enum types the Next.js app's database had (Bugout's 0002 dropped them).
LEGACY_TYPES = ("role", "landmark_kind")
# The old Bugout track's revisions, as recorded in public.alembic_version.
LEGACY_REVISIONS = frozenset({"0001", "0002", "0003"})
ROLES = ("admin", "member")
EMAIL_MAX = 255
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LegacyImportError(RuntimeError):
    """The source or target database isn't what the import expects."""


# -- the old database ------------------------------------------------------------


@dataclass(frozen=True)
class OldUser:
    id: str
    email: str | None  # lower-cased and trimmed, as Sane stores it
    name: str | None
    verified_at: datetime | None
    role: str
    created_at: datetime


@dataclass(frozen=True)
class OldInvite:
    id: str
    email: str
    invited_by: str | None
    accepted_at: datetime | None
    created_at: datetime


@dataclass(frozen=True)
class OldLandmark:
    id: str
    user_id: str
    name: str
    kind: str
    lat: float
    lng: float
    notes: str | None
    shared: bool
    created_at: datetime
    updated_at: datetime


@dataclass
class Legacy:
    """What the old database holds."""

    database: str
    tables: list[str]
    types: list[str]
    alembic_version: str | None
    users: list[OldUser]
    invites: list[OldInvite]
    landmarks: list[OldLandmark]
    not_carried: dict[str, int]


def async_url(url: str) -> str:
    """``url`` with the asyncpg driver (accepts the plain ``postgres://`` form)."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+asyncpg://" + url[len(prefix) :]
    return url


def _utc(value: datetime | None) -> datetime | None:
    # The Next.js app's columns were timestamp without time zone, holding UTC.
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=UTC)


def _email(value: str | None) -> str | None:
    return (value or "").strip().lower() or None


async def read_legacy(source_url: str) -> Legacy:
    """Read the old tables from ``source_url``, in a read-only transaction."""
    engine = create_async_engine(async_url(source_url), poolclass=pool.NullPool)
    try:
        async with engine.connect() as c:
            await c.execute(text("SET TRANSACTION READ ONLY"))
            if await c.scalar(text("SELECT to_regclass('sane.users')")) is not None:
                raise LegacyImportError(
                    "The --from-url database has Sane's tables: point it at the old "
                    "database (a restored copy of it), not the upgraded one."
                )
            tables = set(
                (
                    await c.execute(
                        text(
                            "SELECT c.relname FROM pg_class c "
                            "JOIN pg_namespace n ON n.oid = c.relnamespace "
                            "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') "
                            "AND c.relname = ANY(:names)"
                        ),
                        {"names": [*LEGACY_TABLES, "alembic_version"]},
                    )
                ).scalars()
            )
            missing = [t for t in ("users", "landmarks") if t not in tables]
            if missing:
                raise LegacyImportError(
                    "The --from-url database has no "
                    + " or ".join(f"public.{t}" for t in missing)
                    + ": is it Bugout's old database?"
                )
            types = list(
                (
                    await c.execute(
                        text(
                            "SELECT t.typname FROM pg_type t "
                            "JOIN pg_namespace n ON n.oid = t.typnamespace "
                            "WHERE n.nspname = 'public' AND t.typtype = 'e' "
                            "AND t.typname = ANY(:names) ORDER BY t.typname"
                        ),
                        {"names": list(LEGACY_TYPES)},
                    )
                ).scalars()
            )
            version = None
            if "alembic_version" in tables:
                version = await c.scalar(text("SELECT version_num FROM public.alembic_version"))

            users = [
                OldUser(
                    id=r.id,
                    email=_email(r.email),
                    name=r.name,
                    verified_at=_utc(r.email_verified),
                    role=r.role,
                    created_at=_utc(r.created_at),  # type: ignore[arg-type]
                )
                for r in await c.execute(
                    text(
                        "SELECT id, name, email, email_verified, role::text AS role, created_at "
                        "FROM public.users ORDER BY created_at, id"
                    )
                )
            ]
            invites: list[OldInvite] = []
            if "invites" in tables:
                invites = [
                    OldInvite(
                        id=r.id,
                        email=r.email,
                        invited_by=r.invited_by,
                        accepted_at=_utc(r.accepted_at),
                        created_at=_utc(r.created_at),  # type: ignore[arg-type]
                    )
                    for r in await c.execute(
                        text(
                            "SELECT id, email, invited_by, accepted_at, created_at "
                            "FROM public.invites ORDER BY created_at, id"
                        )
                    )
                ]
            landmarks = [
                OldLandmark(
                    id=r.id,
                    user_id=r.user_id,
                    name=r.name,
                    kind=r.kind,
                    lat=r.lat,
                    lng=r.lng,
                    notes=r.notes,
                    shared=r.shared,
                    created_at=_utc(r.created_at),  # type: ignore[arg-type]
                    updated_at=_utc(r.updated_at),  # type: ignore[arg-type]
                )
                for r in await c.execute(
                    text(
                        "SELECT id, user_id, name, kind::text AS kind, lat, lng, notes, shared, "
                        "created_at, updated_at FROM public.landmarks ORDER BY created_at, id"
                    )
                )
            ]
            not_carried = {}
            for t in NOT_CARRIED:
                if t in tables:
                    not_carried[t] = await c.scalar(text(f"SELECT count(*) FROM public.{t}"))
            database = await c.scalar(text("SELECT current_database()"))
    finally:
        await engine.dispose()
    return Legacy(
        database=database,
        tables=[t for t in LEGACY_TABLES if t in tables],
        types=types,
        alembic_version=version,
        users=users,
        invites=invites,
        landmarks=landmarks,
        not_carried=not_carried,
    )


def cleanup_sql(legacy: Legacy) -> list[str]:
    """The SQL that removes the old tables, for the operator to run by hand later."""
    tables = [f"public.{t}" for t in legacy.tables]
    if legacy.alembic_version in LEGACY_REVISIONS:
        tables.append("public.alembic_version")
    out = [f"DROP TABLE {', '.join(tables)};"]
    if legacy.types:
        out.append(f"DROP TYPE {', '.join(f'public.{t}' for t in legacy.types)};")
    return out


# -- the plan --------------------------------------------------------------------


@dataclass
class UserStep:
    old: OldUser
    display_name: str | None
    existing_id: str | None  # a Sane user with this email, reused
    add_membership: bool  # False: an approved membership is already there, kept


@dataclass
class InviteStep:
    old: OldInvite
    email: str
    inviter: str  # an old user id


@dataclass
class Plan:
    imported_at: datetime | None = None  # set when the import already ran
    group_id: str | None = None
    users: list[UserStep] = field(default_factory=list)
    users_skipped: int = 0
    invites: list[InviteStep] = field(default_factory=list)
    invites_skipped: Counter[str] = field(default_factory=Counter)
    landmarks: list[OldLandmark] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def new_users(self) -> int:
        return sum(1 for u in self.users if u.existing_id is None)

    @property
    def memberships(self) -> Counter[str]:
        return Counter(u.old.role for u in self.users if u.add_membership)


async def _check_target(s: AsyncSession) -> None:
    checks = {
        "sane.users": "run `python -m app.cli db upgrade` on it first",
        "bugout.landmarks": "run `python -m app.cli db upgrade` on it first",
    }
    for table, fix in checks.items():
        if await s.scalar(text(f"SELECT to_regclass('{table}')")) is None:
            raise LegacyImportError(f"The target database has no {table}: {fix}.")
    if await s.scalar(text("SELECT to_regclass('public.landmarks')")) is not None:
        raise LegacyImportError(
            "The target database still has the old public.landmarks: import into an "
            "upgraded database, from a separate copy of the old one (--from-url)."
        )


async def _marker(s: AsyncSession) -> datetime | None:
    return await s.scalar(
        select(AuditEvent.occurred_at)
        .where(AuditEvent.action == MARKER_ACTION)
        .order_by(AuditEvent.occurred_at)
        .limit(1)
    )


async def plan_import(s: AsyncSession, legacy: Legacy, settings: Settings) -> Plan:
    """Work out what the import would do. Reads the target; writes nothing."""
    await _check_target(s)
    plan = Plan()
    plan.imported_at = await _marker(s)
    if plan.imported_at is not None:
        return plan
    plan.group_id = await find_group(s, settings.bugout_group)

    owners = Counter(m.user_id for m in legacy.landmarks)
    seen: dict[str, OldUser] = {}
    for u in legacy.users:
        label = u.email or f"user {u.id}"
        if u.email is None:
            if owners[u.id]:
                plan.problems.append(
                    f"user {u.id} has no email but owns {owners[u.id]} landmark(s)"
                )
            else:
                plan.users_skipped += 1
                plan.warnings.append(f"user {u.id} has no email and no landmarks: skipped")
            continue
        if u.email in seen:
            plan.problems.append(
                f"{u.email}: two old users share this email (ids {seen[u.email].id} and {u.id})"
            )
            continue
        seen[u.email] = u
        if len(u.email) > EMAIL_MAX:
            plan.problems.append(f"{label}: the email is longer than {EMAIL_MAX} characters")
            continue
        if u.role not in ROLES:
            plan.problems.append(f"{label}: unknown role {u.role!r}")
            continue
        try:
            name = clean_display_name(u.name)
        except ValueError:
            name = " ".join((u.name or "").split())[:DISPLAY_NAME_MAX]
            plan.warnings.append(f"{label}: name cut to {DISPLAY_NAME_MAX} characters")

        existing = await get_user_by_email(s, u.email)
        if existing is not None and existing.deleted_at is not None:
            plan.problems.append(f"{label}: this email's Sane account was deleted")
            continue
        add_membership = True
        if existing is not None and plan.group_id is not None:
            m = await svc.get_membership(s, user_id=existing.id, tenant_id=plan.group_id)
            if m is not None and m.status == MembershipStatus.APPROVED:
                add_membership = False
                if m.role_key != u.role:
                    plan.warnings.append(
                        f"{label}: already a member as {m.role_key} (old role {u.role}); kept"
                    )
        plan.users.append(
            UserStep(
                old=u,
                display_name=name,
                existing_id=existing.id if existing else None,
                add_membership=add_membership,
            )
        )

    mapped = {step.old.id for step in plan.users}
    old_ids = {u.id for u in legacy.users}
    for m in legacy.landmarks:
        if m.user_id not in mapped:
            # An old user with a problem is reported above; anyone else is missing.
            if m.user_id not in old_ids:
                plan.problems.append(
                    f"landmark {m.id} belongs to user {m.user_id}, who isn't there"
                )
            continue
        if m.kind not in LANDMARK_KINDS:
            plan.problems.append(f"landmark {m.id}: unknown kind {m.kind!r}")
            continue
        plan.landmarks.append(m)

    await _plan_invites(s, legacy, plan)
    return plan


async def _plan_invites(s: AsyncSession, legacy: Legacy, plan: Plan) -> None:
    admins = [u.old.id for u in plan.users if u.old.role == "admin"]
    fallback = admins[0] if admins else (plan.users[0].old.id if plan.users else None)
    mapped = {u.old.id for u in plan.users}
    members = {u.old.email for u in plan.users}
    taken: set[str] = set()
    for inv in legacy.invites:
        email = _email(inv.email) or ""
        if inv.accepted_at is not None:
            plan.invites_skipped["claimed"] += 1
            continue
        if not EMAIL_RE.match(email) or len(email) > EMAIL_MAX:
            plan.invites_skipped["not an email address"] += 1
            plan.warnings.append(f"invite {inv.id}: {inv.email!r} isn't an email address; skipped")
            continue
        if email in members:
            plan.invites_skipped["already a member"] += 1
            continue
        if email in taken:
            plan.invites_skipped["a second invite for the same email"] += 1
            continue
        existing = await get_user_by_email(s, email)
        if existing is not None and existing.deleted_at is not None:
            plan.invites_skipped["account deleted"] += 1
            plan.warnings.append(f"invite for {email}: that Sane account was deleted; skipped")
            continue
        if plan.group_id is not None:
            if existing is not None:
                m = await svc.get_membership(s, user_id=existing.id, tenant_id=plan.group_id)
                if m is not None and m.status == MembershipStatus.APPROVED:
                    plan.invites_skipped["already a member"] += 1
                    continue
            open_invite = await s.scalar(
                select(InviteRow.id).where(
                    InviteRow.tenant_id == plan.group_id,
                    func.lower(InviteRow.email) == email,
                    InviteRow.accepted_at.is_(None),
                    InviteRow.revoked_at.is_(None),
                    InviteRow.expires_at > datetime.now(UTC),
                )
            )
            if open_invite is not None:
                plan.invites_skipped["already invited"] += 1
                continue
        inviter = inv.invited_by if inv.invited_by in mapped else fallback
        if inviter is None:
            plan.problems.append(f"invite for {email}: no imported user to name as its inviter")
            continue
        taken.add(email)
        plan.invites.append(InviteStep(old=inv, email=email, inviter=inviter))


# -- writing ---------------------------------------------------------------------


async def _group(s: AsyncSession, plan: Plan, settings: Settings) -> str:
    if plan.group_id is not None:
        return plan.group_id
    group = Tenant(
        id=new_uuid(), slug=settings.bugout_group, display_name=settings.bugout_group_name
    )
    s.add(group)
    await s.flush()
    return group.id


async def _add_users(s: AsyncSession, plan: Plan, group_id: str) -> dict[str, str]:
    """Create or reuse each Sane user and their membership; old id -> new id."""
    ids: dict[str, str] = {}
    members = SqlMemberRepository(s, group_id)
    for step in plan.users:
        old = step.old
        assert old.email is not None
        if step.existing_id is None:
            user = await create_user(s, email=old.email, email_verified=old.verified_at is not None)
            user.email_verified_at = old.verified_at
            user.created_at = old.created_at
            if step.display_name:
                await update_profile(s, user, display_name=step.display_name)
        else:
            user = await s.get(User, step.existing_id)
            assert user is not None
            # Fill only what the Sane user lacks.
            if user.display_name is None and step.display_name:
                await update_profile(s, user, display_name=step.display_name)
            if user.email_verified_at is None and old.verified_at is not None:
                user.email_verified_at = old.verified_at
        ids[old.id] = user.id
        if step.add_membership:
            await members.add(user.id, old.role)  # type: ignore[arg-type]
            row = await svc.get_membership(s, user_id=user.id, tenant_id=group_id)
            assert row is not None
            row.created_at = old.created_at  # when they joined Bugout
    await s.flush()
    return ids


async def _add_invites(
    s: AsyncSession, plan: Plan, group_id: str, ids: dict[str, str], ttl: timedelta
) -> None:
    for step in plan.invites:
        inviter = await s.get(User, ids[step.inviter])
        assert inviter is not None
        await svc.create_invite(
            s, tenant_id=group_id, email=step.email, role_key="member", invited_by=inviter, ttl=ttl
        )


async def _add_landmarks(
    s: AsyncSession, plan: Plan, group_id: str, persona_id: str, ids: dict[str, str]
) -> None:
    s.add_all(
        LandmarkRow(
            id=new_uuid(),
            user_id=ids[m.user_id],
            tenant_id=group_id,
            persona_id=persona_id,
            name=m.name,
            kind=m.kind,
            lat=m.lat,
            lng=m.lng,
            notes=m.notes,
            shared=m.shared,
            created_at=m.created_at,
            updated_at=m.updated_at,
        )
        for m in plan.landmarks
    )
    await s.flush()


async def _write(s: AsyncSession, legacy: Legacy, plan: Plan, settings: Settings) -> None:
    group_id = await _group(s, plan, settings)
    ids = await _add_users(s, plan, group_id)
    await _add_invites(s, plan, group_id, ids, timedelta(days=settings.invite_ttl_days))
    await _add_landmarks(s, plan, group_id, settings.bugout_persona_id, ids)
    await record_audit(
        s,
        action=MARKER_ACTION,
        tenant_id=group_id,
        target_kind="database",
        target_id=legacy.database[:100],
        details={
            "users_new": plan.new_users,
            "users_reused": len(plan.users) - plan.new_users,
            "memberships": len([u for u in plan.users if u.add_membership]),
            "invites": len(plan.invites),
            "landmarks": len(plan.landmarks),
        },
    )


# -- running it ------------------------------------------------------------------


@dataclass
class Outcome:
    status: str  # "dry_run", "imported", "already_imported" or "blocked"
    plan: Plan
    lines: list[str]

    @property
    def exit_code(self) -> int:
        return 1 if self.status == "blocked" else 0


def _report(legacy: Legacy, plan: Plan, settings: Settings, ttl_days: int) -> list[str]:
    lines = [
        f'From: database "{legacy.database}" (old tables: {", ".join(legacy.tables)})',
        f'Into: Bugout\'s group "{settings.bugout_group}"'
        + (" (exists)" if plan.group_id else " (will be made)")
        + f', persona "{settings.bugout_persona_id}"',
        "",
        f"People: {len(legacy.users)} in the old database",
        f"  {plan.new_users} new Sane user(s), {len(plan.users) - plan.new_users} already "
        f"a Sane user (reused), {plan.users_skipped} skipped",
        "  memberships to add: "
        + (", ".join(f"{n} {role}" for role, n in sorted(plan.memberships.items())) or "none")
        + f"; {sum(1 for u in plan.users if not u.add_membership)} already a member (kept)",
        f"Invites: {len(legacy.invites)} in the old database",
        f"  {len(plan.invites)} open, to carry (role member, open {ttl_days} days)"
        + "".join(f", {n} {why}" for why, n in sorted(plan.invites_skipped.items())),
        f"Landmarks: {len(legacy.landmarks)} in the old database",
        f"  {len(plan.landmarks)} to carry "
        f"({sum(m.shared for m in plan.landmarks)} shared, "
        f"{sum(not m.shared for m in plan.landmarks)} private)",
    ]
    if legacy.not_carried:
        lines.append(
            "Not carried (everyone signs in again): "
            + ", ".join(f"{n} {t}" for t, n in legacy.not_carried.items())
        )
    if plan.warnings:
        lines += ["", "Warnings:"] + [f"  - {w}" for w in plan.warnings]
    if plan.problems:
        lines += ["", "Problems (fix these in the old database's copy, then run again):"]
        lines += [f"  - {p}" for p in plan.problems]
    return lines


def _cleanup_lines(legacy: Legacy) -> list[str]:
    return [
        "",
        "The old tables are untouched. Once you're happy with the import, remove them by",
        f'hand, connected to the old database ("{legacy.database}"):',
        *[f"  {sql}" for sql in cleanup_sql(legacy)],
        "or, if it is a copy kept only for this import, drop it from another database:",
        f'  DROP DATABASE "{legacy.database}";',
    ]


async def run_import(
    source_url: str,
    target_url: str,
    *,
    apply: bool,
    settings: Settings,
) -> Outcome:
    """Import (``apply``) or report what an import would do (a dry run)."""
    if settings.demo:
        raise LegacyImportError("DEMO is set: the import is for a real Bugout database only.")
    legacy = await read_legacy(source_url)
    engine = create_async_engine(async_url(target_url), poolclass=pool.NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    ttl = settings.invite_ttl_days
    try:
        async with sessions() as s, s.begin():
            if apply:  # one import at a time
                await s.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": LOCK_KEY})
            else:  # a dry run can't write, even by mistake
                await s.execute(text("SET TRANSACTION READ ONLY"))
            plan = await plan_import(s, legacy, settings)
            if plan.imported_at is not None:
                lines = [
                    f"Already imported on {plan.imported_at.astimezone(UTC):%Y-%m-%d %H:%M} UTC "
                    f"(audit event {MARKER_ACTION}). Nothing to do.",
                    *_cleanup_lines(legacy),
                ]
                return Outcome("already_imported", plan, lines)
            lines = _report(legacy, plan, settings, ttl)
            if plan.problems:
                lines += ["", "Nothing was written."]
                return Outcome("blocked", plan, lines)
            if not apply:
                lines += ["", "Dry run: nothing was written. Run again with --apply to import."]
                return Outcome("dry_run", plan, lines)
            await _write(s, legacy, plan, settings)
        lines += [
            "",
            f"Imported, in one transaction, and recorded as audit event {MARKER_ACTION}.",
            *_cleanup_lines(legacy),
        ]
        return Outcome("imported", plan, lines)
    finally:
        await engine.dispose()


def describe_url(url: str) -> str:
    """``url`` without its password, for messages."""
    return make_url(async_url(url)).render_as_string(hide_password=True)
