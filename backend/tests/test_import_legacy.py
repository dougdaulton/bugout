"""The one-time import of a Bugout database from before Sane (Postgres only).

The old database is built from the schema Bugout had before Sane (bugout-alpha,
commit 61e2915: the Next.js app's tables, then the Python backend's migrations
0002 and 0003), filled with fictional rows, and imported into a freshly
upgraded database.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sane_core.auth.service import create_user
from sane_core.tenancy import groups as svc
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app import cli
from app.adapters.sql import legacy_import
from app.adapters.sql.database import Database
from app.adapters.sql.groups import ensure_group
from app.adapters.sql.legacy_import import MARKER_ACTION, run_import
from app.adapters.sql.members import SqlMemberRepository
from app.config import Settings

from .conftest import _database_url, fresh_postgres, migrate, needs_postgres, scratch_db_name

pytestmark = needs_postgres

DRIZZLE = Path(__file__).parent / "fixtures" / "drizzle_legacy.sql"

# public, as bugout-alpha's migrations 0001-0003 left it (61e2915): the
# Next.js app's tables with timezone-aware timestamps, varchar(36) ids, CHECKs
# in place of enums, tenant/persona columns on landmarks, the Python sign-in
# tables, and the Auth.js tables left in place, unused.
OLD_SCHEMA = """
CREATE TABLE public.users (
  id varchar(36) PRIMARY KEY,
  name text,
  email text,
  email_verified timestamptz,
  image text,
  role varchar(20) DEFAULT 'member' NOT NULL,
  created_at timestamptz DEFAULT now() NOT NULL,
  updated_at timestamptz DEFAULT CURRENT_TIMESTAMP NOT NULL,
  CONSTRAINT users_email_unique UNIQUE (email),
  CONSTRAINT ck_users_role CHECK (role IN ('admin', 'member'))
);
CREATE TABLE public.accounts (
  user_id text NOT NULL REFERENCES public.users (id) ON DELETE CASCADE,
  type text NOT NULL,
  provider text NOT NULL,
  provider_account_id text NOT NULL,
  refresh_token text, access_token text, expires_at integer, token_type text,
  scope text, id_token text, session_state text,
  PRIMARY KEY (provider, provider_account_id)
);
CREATE TABLE public.sessions (
  session_token text PRIMARY KEY,
  user_id text NOT NULL REFERENCES public.users (id) ON DELETE CASCADE,
  expires timestamp NOT NULL
);
CREATE TABLE public.verification_tokens (
  identifier text NOT NULL, token text NOT NULL, expires timestamp NOT NULL,
  PRIMARY KEY (identifier, token)
);
CREATE TABLE public.invites (
  id varchar(36) PRIMARY KEY,
  email text NOT NULL,
  invited_by varchar(36) REFERENCES public.users (id) ON DELETE SET NULL,
  accepted_at timestamptz,
  accepted_by_user_id varchar(36) REFERENCES public.users (id) ON DELETE SET NULL,
  created_at timestamptz DEFAULT now() NOT NULL
);
CREATE INDEX ix_invites_email ON public.invites (email);
CREATE TABLE public.landmarks (
  id varchar(36) PRIMARY KEY,
  user_id varchar(36) NOT NULL REFERENCES public.users (id) ON DELETE CASCADE,
  name text NOT NULL,
  kind varchar(20) DEFAULT 'place' NOT NULL,
  lat double precision NOT NULL,
  lng double precision NOT NULL,
  notes text,
  shared boolean DEFAULT false NOT NULL,
  created_at timestamptz DEFAULT now() NOT NULL,
  updated_at timestamptz DEFAULT now() NOT NULL,
  tenant_id varchar(100) NOT NULL,
  persona_id varchar(100) NOT NULL,
  CONSTRAINT ck_landmarks_kind CHECK (kind IN ('home', 'rally', 'person', 'place'))
);
CREATE INDEX ix_landmarks_tenant_id_persona_id ON public.landmarks (tenant_id, persona_id);
CREATE INDEX ix_landmarks_user_id ON public.landmarks (user_id);
CREATE TABLE public.auth_sessions (
  id varchar(36) PRIMARY KEY,
  user_id varchar(36) NOT NULL REFERENCES public.users (id) ON DELETE CASCADE,
  token_hash varchar(64) NOT NULL UNIQUE,
  expires_at timestamptz NOT NULL,
  user_agent varchar(500),
  ip_address varchar(45),
  created_at timestamptz DEFAULT now() NOT NULL
);
CREATE INDEX ix_auth_sessions_user_id ON public.auth_sessions (user_id);
CREATE TABLE public.magic_link_tokens (
  id varchar(36) PRIMARY KEY,
  email varchar(255) NOT NULL,
  token_hash varchar(64) NOT NULL UNIQUE,
  expires_at timestamptz NOT NULL,
  used_at timestamptz,
  created_at timestamptz DEFAULT now() NOT NULL
);
CREATE INDEX ix_magic_link_tokens_email ON public.magic_link_tokens (email);
CREATE TABLE public.alembic_version (version_num varchar(32) PRIMARY KEY);
INSERT INTO public.alembic_version VALUES ('0003');
"""

PAT, LEE, ROBIN, KIM, ALEX = (f"8b1c2f0e-0000-4000-8000-00000000000{i}" for i in range(1, 6))

# Fictional people and places.
OLD_ROWS = f"""
INSERT INTO public.users (id, name, email, email_verified, role, created_at, updated_at) VALUES
  ('{PAT}', 'Pat Owner', 'pat@example.com', '2026-07-01 12:05+00', 'admin',
   '2026-07-01 12:00+00', '2026-07-01 12:00+00'),
  ('{LEE}', 'Lee Member', 'Lee.Member@Example.com', '2026-07-02 09:00+00', 'member',
   '2026-07-02 08:00+00', '2026-07-02 08:00+00'),
  ('{ROBIN}', 'Robin   Unverified', 'robin@example.com', NULL, 'member',
   '2026-07-03 08:00+00', '2026-07-03 08:00+00'),
  ('{KIM}', 'Kim Already', 'kim@example.com', '2026-07-04 10:00+00', 'member',
   '2026-07-04 08:00+00', '2026-07-04 08:00+00'),
  ('{ALEX}', NULL, 'alex@example.com', '2026-07-05 10:00+00', 'admin',
   '2026-07-05 08:00+00', '2026-07-05 08:00+00');
INSERT INTO public.invites (id, email, invited_by, accepted_at, accepted_by_user_id, created_at)
VALUES
  ('b0000000-0000-4000-8000-000000000001', 'sam@example.com', '{ALEX}', NULL, NULL,
   '2026-07-06 09:00+00'),
  ('b0000000-0000-4000-8000-000000000002', 'lee.member@example.com', '{PAT}',
   '2026-07-02 08:00+00', '{LEE}', '2026-07-01 13:00+00'),
  ('b0000000-0000-4000-8000-000000000003', 'Old@Example.com', NULL, NULL, NULL,
   '2025-01-01 09:00+00'),
  ('b0000000-0000-4000-8000-000000000004', 'robin@example.com', '{PAT}', NULL, NULL,
   '2026-07-02 10:00+00'),
  ('b0000000-0000-4000-8000-000000000005', 'sam@example.com', '{PAT}', NULL, NULL,
   '2026-07-07 09:00+00');
INSERT INTO public.landmarks
  (id, user_id, name, kind, lat, lng, notes, shared, created_at, updated_at, tenant_id, persona_id)
VALUES
  ('a0000000-0000-4000-8000-000000000001', '{PAT}', 'Home', 'home', 47.66, -117.43, NULL, false,
   '2026-07-03 08:00+00', '2026-07-10 08:00+00', 'local', 'default'),
  ('a0000000-0000-4000-8000-000000000002', '{PAT}', 'County EOC', 'place', 47.67, -117.40,
   'Check in here', true, '2026-07-03 09:00+00', '2026-07-03 09:00+00', 'local', 'default'),
  ('a0000000-0000-4000-8000-000000000003', '{PAT}', 'Fairgrounds', 'rally', 47.69, -117.35,
   NULL, true, '2026-07-03 10:00+00', '2026-07-03 10:00+00', 'local', 'default'),
  ('a0000000-0000-4000-8000-000000000004', '{LEE}', 'Rally', 'rally', 47.70, -117.30, NULL,
   false, '2026-07-04 09:00+00', '2026-07-04 09:00+00', 'local', 'default'),
  ('a0000000-0000-4000-8000-000000000005', '{ROBIN}', 'Grandma', 'person', 47.61, -117.21,
   'Needs a ride', false, '2026-07-05 09:00+00', '2026-07-06 09:00+00', 'local', 'default'),
  ('a0000000-0000-4000-8000-000000000006', '{KIM}', 'Barn', 'place', 47.80, -117.50, NULL,
   false, '2026-07-06 09:00+00', '2026-07-06 09:00+00', 'local', 'default');
INSERT INTO public.auth_sessions (id, user_id, token_hash, expires_at) VALUES
  ('c0000000-0000-4000-8000-000000000001', '{LEE}', '{"a" * 64}', '2027-01-01 00:00+00');
INSERT INTO public.magic_link_tokens (id, email, token_hash, expires_at) VALUES
  ('d0000000-0000-4000-8000-000000000001', 'robin@example.com', '{"b" * 64}',
   '2026-07-03 09:00+00');
INSERT INTO public.sessions (session_token, user_id, expires) VALUES
  ('legacy-token', '{PAT}', '2026-08-01 00:00:00');
"""


def _statements(sql: str) -> list[str]:
    body = "\n".join(ln for ln in sql.splitlines() if not ln.strip().startswith("--"))
    return [stmt.strip() for stmt in body.split(";") if stmt.strip()]


def _run(url: str, *sql: str) -> list:
    async def go() -> list:
        engine = create_async_engine(url)
        out = []
        async with engine.begin() as conn:
            for stmt in sql:
                res = await conn.execute(text(stmt))
                out.append(res.fetchall() if res.returns_rows else None)
        await engine.dispose()
        return out

    return asyncio.run(go())


def _snapshot(url: str) -> list:
    """Every old row, to show the import leaves the old database as it was."""
    return _run(
        url,
        "SELECT * FROM public.users ORDER BY id",
        "SELECT * FROM public.invites ORDER BY id",
        "SELECT * FROM public.landmarks ORDER BY id",
        "SELECT count(*) FROM public.auth_sessions",
        "SELECT count(*) FROM public.magic_link_tokens",
        "SELECT * FROM public.alembic_version",
    )


def _counts(url: str) -> dict[str, int]:
    tables = (
        "sane.users",
        "sane.tenants",
        "sane.memberships",
        "sane.invites",
        "bugout.landmarks",
    )
    rows = _run(
        url,
        *(f"SELECT count(*) FROM {t}" for t in tables),
        f"SELECT count(*) FROM sane.audit_events WHERE action = '{MARKER_ACTION}'",
    )
    return dict(zip([*tables, "marker"], (r[0][0] for r in rows), strict=True))


def _import(source: str, target: str, *, apply: bool):
    with _database_url(target):
        return asyncio.run(run_import(source, target, apply=apply, settings=Settings()))


@pytest.fixture
def source_url() -> str:
    url = fresh_postgres(os.environ["TEST_POSTGRES_URL"], scratch_db_name("bugout_legacy_src"))
    _run(url, *_statements(OLD_SCHEMA), *_statements(OLD_ROWS))
    return url


@pytest.fixture
def target_url() -> str:
    """An upgraded database where Kim already has a Sane account (signed in early)."""
    url = fresh_postgres(os.environ["TEST_POSTGRES_URL"], scratch_db_name("bugout_legacy_dst"))
    migrate(url)

    async def kim() -> None:
        db = Database(url)
        async for s in db.session():
            user = await create_user(s, email="kim@example.com")
            user.display_name = "Kim K"
        await db.dispose()

    asyncio.run(kim())
    return url


def test_dry_run_then_apply_then_nothing_more(source_url, target_url):
    before_source = _snapshot(source_url)
    empty = _counts(target_url)
    assert empty == {
        "sane.users": 1,  # Kim
        "sane.tenants": 0,
        "sane.memberships": 0,
        "sane.invites": 0,
        "bugout.landmarks": 0,
        "marker": 0,
    }

    # Dry run: the plan, and nothing written.
    dry = _import(source_url, target_url, apply=False)
    assert dry.status == "dry_run" and dry.exit_code == 0
    assert dry.plan.problems == []
    assert (dry.plan.new_users, len(dry.plan.users)) == (4, 5)
    assert dry.plan.memberships == {"admin": 2, "member": 3}
    assert sorted(i.email for i in dry.plan.invites) == ["old@example.com", "sam@example.com"]
    assert dry.plan.invites_skipped == {
        "claimed": 1,
        "already a member": 1,
        "a second invite for the same email": 1,
    }
    assert len(dry.plan.landmarks) == 6
    report = "\n".join(dry.lines)
    assert "(will be made)" in report
    assert "4 new Sane user(s), 1 already a Sane user (reused), 0 skipped" in report
    assert "Not carried (everyone signs in again): 1 auth_sessions, 1 magic_link_tokens" in report
    assert "nothing was written" in report
    assert _counts(target_url) == empty

    # Apply.
    done = _import(source_url, target_url, apply=True)
    assert done.status == "imported", done.lines
    assert _counts(target_url) == {
        "sane.users": 5,
        "sane.tenants": 1,
        "sane.memberships": 5,
        "sane.invites": 2,
        "bugout.landmarks": 6,
        "marker": 1,
    }
    cleanup = (
        "DROP TABLE public.landmarks, public.invites, public.auth_sessions, "
        "public.magic_link_tokens, public.sessions, public.accounts, "
        "public.verification_tokens, public.users, public.alembic_version;"
    )
    assert f"  {cleanup}" in done.lines
    assert not any(line.strip().startswith("DROP TYPE") for line in done.lines)

    (group,), users, members, invites, marks = _run(
        target_url,
        "SELECT id FROM sane.tenants WHERE slug = 'bugout'",
        "SELECT id, email, display_name, email_verified_at, created_at FROM sane.users",
        "SELECT u.email, m.role_key, m.status, m.created_at FROM sane.memberships m "
        "JOIN sane.users u ON u.id = m.user_id",
        "SELECT email, role_key, token_hash, expires_at, invited_by_id, accepted_at, revoked_at "
        "FROM sane.invites ORDER BY email",
        "SELECT l.id, u.email, l.name, l.kind, l.lat, l.lng, l.notes, l.shared, l.tenant_id, "
        "l.persona_id, l.created_at, l.updated_at FROM bugout.landmarks l "
        "JOIN sane.users u ON u.id = l.user_id ORDER BY l.created_at",
    )
    group_id = group[0]
    by_email = {u.email: u for u in users}
    utc = lambda s: datetime.fromisoformat(s).replace(tzinfo=UTC)  # noqa: E731

    # People: Sane users, emails as Sane stores them, Kim reused.
    assert set(by_email) == {
        "pat@example.com",
        "lee.member@example.com",
        "robin@example.com",
        "kim@example.com",
        "alex@example.com",
    }
    pat = by_email["pat@example.com"]
    assert pat.display_name == "Pat Owner"
    assert pat.email_verified_at == utc("2026-07-01 12:05")
    assert pat.created_at == utc("2026-07-01 12:00")
    assert uuid.UUID(pat.id).version == 7
    assert by_email["robin@example.com"].email_verified_at is None  # never proved
    assert by_email["robin@example.com"].display_name == "Robin Unverified"
    assert by_email["alex@example.com"].display_name is None
    kim = by_email["kim@example.com"]
    assert kim.display_name == "Kim K"  # the Sane user's own name is kept
    assert kim.email_verified_at == utc("2026-07-04 10:00")  # filled in: it was empty

    # Memberships: approved, old roles kept, joined when they first signed in.
    assert {m.email: m.role_key for m in members} == {
        "pat@example.com": "admin",
        "alex@example.com": "admin",
        "lee.member@example.com": "member",
        "robin@example.com": "member",
        "kim@example.com": "member",
    }
    assert {m.status for m in members} == {"approved"}
    assert {m.email: m.created_at for m in members}["lee.member@example.com"] == utc(
        "2026-07-02 08:00"
    )

    # Invites: the two open ones, as Sane invites with fresh tokens and a year to run.
    assert [i.email for i in invites] == ["old@example.com", "sam@example.com"]
    soon = datetime.now(UTC) + timedelta(days=365)
    for inv in invites:
        assert inv.role_key == "member"
        assert len(inv.token_hash) == 64
        assert inv.accepted_at is None and inv.revoked_at is None
        assert abs(inv.expires_at - soon) < timedelta(minutes=5)
    assert invites[0].token_hash != invites[1].token_hash
    assert invites[0].invited_by_id == pat.id  # its inviter was gone: the first admin
    assert invites[1].invited_by_id == by_email["alex@example.com"].id

    # Landmarks: in Bugout's group and persona, with their owners and times.
    assert [(m.email, m.name, m.kind, m.shared) for m in marks] == [
        ("pat@example.com", "Home", "home", False),
        ("pat@example.com", "County EOC", "place", True),
        ("pat@example.com", "Fairgrounds", "rally", True),
        ("lee.member@example.com", "Rally", "rally", False),
        ("robin@example.com", "Grandma", "person", False),
        ("kim@example.com", "Barn", "place", False),
    ]
    assert {(m.tenant_id, m.persona_id) for m in marks} == {(group_id, "default")}
    assert all(uuid.UUID(m.id).version == 7 for m in marks)
    home, eoc = marks[0], marks[1]
    assert (home.lat, home.lng) == (47.66, -117.43)
    assert home.created_at == utc("2026-07-03 08:00")
    assert home.updated_at == utc("2026-07-10 08:00")
    assert eoc.notes == "Check in here"

    # The old database is as it was.
    assert _snapshot(source_url) == before_source

    # Again: already done, so nothing changes.
    again = _import(source_url, target_url, apply=True)
    assert again.status == "already_imported" and again.exit_code == 0
    assert "Already imported" in again.lines[0]
    assert _import(source_url, target_url, apply=False).status == "already_imported"
    assert _counts(target_url)["bugout.landmarks"] == 6
    assert _counts(target_url)["marker"] == 1


def test_an_error_rolls_everything_back(source_url, target_url, monkeypatch):
    empty = _counts(target_url)

    async def broken(*_args, **_kwargs):
        raise RuntimeError("the disk filled up")

    # Users, memberships and invites are written by now; then landmarks fail.
    monkeypatch.setattr(legacy_import, "_add_landmarks", broken)
    with pytest.raises(RuntimeError, match="disk filled up"):
        _import(source_url, target_url, apply=True)
    assert _counts(target_url) == empty

    monkeypatch.undo()
    assert _import(source_url, target_url, apply=True).status == "imported"
    assert _counts(target_url)["bugout.landmarks"] == 6


def test_problems_stop_the_import_before_it_writes(source_url, target_url):
    _run(
        source_url,
        "INSERT INTO public.users (id, name, email, role) VALUES ('nobody', 'No Email', NULL, "
        "'member')",
        "INSERT INTO public.landmarks (id, user_id, name, kind, lat, lng, tenant_id, persona_id) "
        "VALUES ('orphan', 'nobody', 'Shed', 'place', 47.0, -117.0, 'local', 'default')",
    )
    empty = _counts(target_url)
    out = _import(source_url, target_url, apply=True)
    assert out.status == "blocked" and out.exit_code == 1
    assert out.plan.problems == ["user nobody has no email but owns 1 landmark(s)"]
    assert "Nothing was written." in out.lines
    assert _counts(target_url) == empty


def test_imports_the_next_js_apps_database(target_url):
    """Production's database as the Next.js app left it: enums, naive timestamps."""
    source = fresh_postgres(os.environ["TEST_POSTGRES_URL"], scratch_db_name("bugout_drizzle_src"))
    _run(source, *_statements(DRIZZLE.read_text()))

    # The owner signed in on the new app before the import: already an admin.
    async def owner_first() -> None:
        db = Database(target_url)
        async for s in db.session():
            group = await ensure_group(s, "bugout", "Bugout")
            user = await create_user(s, email="pat@example.com", email_verified=True)
            await SqlMemberRepository(s, group).add(user.id, "admin")
        await db.dispose()

    asyncio.run(owner_first())

    out = _import(source, target_url, apply=True)
    assert out.status == "imported", out.lines
    assert (out.plan.new_users, len(out.plan.users)) == (1, 2)  # Lee new, Pat reused
    assert "(exists)" in "\n".join(out.lines)
    assert "  DROP TYPE public.landmark_kind, public.role;" in out.lines
    assert not any("alembic_version" in line for line in out.lines)

    members, invites, marks = _run(
        target_url,
        "SELECT u.email, m.role_key FROM sane.memberships m JOIN sane.users u "
        "ON u.id = m.user_id ORDER BY u.email",
        "SELECT email FROM sane.invites",
        "SELECT name, created_at FROM bugout.landmarks ORDER BY created_at",
    )
    assert [tuple(m) for m in members] == [
        ("lee@example.com", "member"),
        ("pat@example.com", "admin"),
    ]
    assert [i.email for i in invites] == ["sam@example.com"]
    assert [m.name for m in marks] == ["Home", "County EOC", "Rally"]
    assert marks[0].created_at == datetime(2026, 7, 3, 8, tzinfo=UTC)  # naive read as UTC


def test_cli_runs_a_dry_run_by_default(source_url, target_url, capsys):
    with _database_url(target_url):
        assert cli.main(["import-legacy", "--from-url", source_url]) == 0
    out = capsys.readouterr().out
    assert "DRY RUN" in out and "Run again with --apply" in out
    assert "bugout:bugout@" not in out  # passwords are hidden
    assert _counts(target_url)["marker"] == 0

    with _database_url(target_url):  # the wrong way round: an upgraded database as the source
        assert cli.main(["import-legacy", "--from-url", target_url, "--apply"]) == 1
    assert "Sane's tables" in capsys.readouterr().err


def test_cli_db_upgrade_refuses_the_old_database(source_url, capsys):
    with _database_url(source_url):
        assert cli.main(["db", "upgrade"]) == 1
    assert "import-legacy --from-url" in capsys.readouterr().err
    assert _run(source_url, "SELECT to_regclass('sane.users')")[0][0][0] is None


def test_target_must_be_upgraded_first(source_url):
    bare = fresh_postgres(os.environ["TEST_POSTGRES_URL"], scratch_db_name("bugout_bare_dst"))
    with pytest.raises(legacy_import.LegacyImportError, match="db upgrade"):
        _import(source_url, bare, apply=False)


def test_existing_member_keeps_their_role(source_url, target_url):
    """Kim was made an admin on the new app before the import: that stands."""

    async def kim_admin() -> None:
        db = Database(target_url)
        async for s in db.session():
            group = await ensure_group(s, "bugout", "Bugout")
            kim = (await s.execute(text("SELECT id FROM sane.users"))).scalar_one()
            await SqlMemberRepository(s, group).add(kim, "admin")
            assert (await svc.get_membership(s, user_id=kim, tenant_id=group)) is not None
        await db.dispose()

    asyncio.run(kim_admin())
    out = _import(source_url, target_url, apply=True)
    assert out.status == "imported"
    assert "kim@example.com: already a member as admin (old role member); kept" in out.plan.warnings
    (row,) = _run(
        target_url,
        "SELECT m.role_key FROM sane.memberships m JOIN sane.users u ON u.id = m.user_id "
        "WHERE u.email = 'kim@example.com'",
    )[0]
    assert row.role_key == "admin"
