"""The hosted demo resets itself on Sane's job worker (sane:demo_reset).

Sane's worker runs the reset on ``DEMO_RESET_CRON``; Bugout's part is its
seeder (registered through ``JOBS_MODULES``) and the worker service in the
demo compose files. These tests run the real task on Postgres: it must wipe
and re-seed Bugout's demo rows and leave everything else alone.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from sane_core.auth.models import User
from sane_core.auth.service import create_user
from sane_core.config import Settings as SaneSettings
from sane_core.config import get_settings as sane_settings
from sane_core.database import get_sessionmaker
from sane_core.demo import (
    DEMO_GROUP_SLUG,
    DemoMark,
    DemoNotSeededError,
    DemoResetRefusedError,
    registered_seeders,
    seed_demo,
)
from sane_core.demo.jobs import run_demo_reset
from sane_core.jobs import build_job_app
from sane_core.tenancy.models import Tenant
from sqlalchemy import func, select

from app import sane_env
from app.adapters.sql.demo_seed import NAMESPACE, kept_user_ids, set_kept
from app.adapters.sql.groups import ensure_group, find_demo_group
from app.adapters.sql.members import SqlInviteRepository, SqlMemberRepository
from app.adapters.sql.tables import LandmarkRow
from app.api.container import Container
from app.config import Settings
from app.domain.demo import DEMO_PENDING_INVITES, DEMO_SHARED_LANDMARKS, DEMO_USERS

from .conftest import load_demo_seeders

pytestmark = pytest.mark.anyio

RESET_TASK = "sane:demo_reset"
DEMO_LANDMARKS = sum(len(u.places) for u in DEMO_USERS) + len(DEMO_SHARED_LANDMARKS)


# ---- registration: what the worker picks up --------------------------------


def test_bugouts_seeder_is_a_jobs_module():
    """Sane's worker and CLI import JOBS_MODULES; that registers Bugout's seeder."""
    assert sane_env.sane_settings({})["JOBS_MODULES"] == sane_env.DEMO_SEED_MODULE
    load_demo_seeders()
    assert NAMESPACE in registered_seeders()


def _job_app(**settings: object):
    load_demo_seeders()
    return build_job_app(SaneSettings(**settings))  # type: ignore[arg-type]


def test_reset_is_scheduled_on_the_worker_when_demo_is_on():
    app = _job_app(demo=True, demo_reset_cron="*/30 * * * *")
    assert RESET_TASK in app.tasks
    schedules = {p.task.name: p.cron for p in app.periodic_registry.periodic_tasks.values()}
    assert schedules[RESET_TASK] == "*/30 * * * *"


def test_reset_uses_sanes_default_schedule():
    app = _job_app(demo=True)
    schedules = {p.task.name: p.cron for p in app.periodic_registry.periodic_tasks.values()}
    assert schedules[RESET_TASK] == "0 */6 * * *"


def test_no_reset_job_without_demo():
    app = _job_app(demo=False)
    assert RESET_TASK not in app.tasks


# ---- the reset itself, on Postgres -----------------------------------------


async def _demo_state(s) -> dict:
    group = await find_demo_group(s)
    assert group is not None
    landmarks = (
        (await s.execute(select(LandmarkRow).where(LandmarkRow.tenant_id == group))).scalars().all()
    )
    members = await SqlMemberRepository(s, group).list_members()
    ttl = timedelta(days=Settings(_env_file=None).invite_ttl_days)
    invites = await SqlInviteRepository(s, group, ttl).list_open()
    return {
        "group": group,
        "landmarks": {(lm.name, lm.user_id) for lm in landmarks},
        "landmark_ids": {lm.id for lm in landmarks},
        "members": {m.name for m in members},
        "invites": {i.email for i in invites},
    }


async def _run_reset_job() -> None:
    """Defer sane:demo_reset and let Sane's worker run it, as the cron tick would."""
    app = build_job_app()
    async with app.open_async():
        await app.configure_task(RESET_TASK).defer_async(timestamp=0)
        await app.run_worker_async(wait=False, install_signal_handlers=False)


async def test_the_worker_reset_wipes_and_reseeds_only_demo_data(configure):
    await configure(DEMO="true", AUTH_MAGIC_LINK_ENABLED="false")
    load_demo_seeders()
    settings = Settings(_env_file=None)
    session = get_sessionmaker()

    # A real (non-demo) Bugout on the same database: its group, owner, landmark.
    async with session() as s:
        owner = await create_user(s, email="owner@example.org", email_verified=True)
        bugout = await ensure_group(s, settings.bugout_group, settings.bugout_group_name)
        await SqlMemberRepository(s, bugout).add(owner.id, "admin")
        s.add(
            LandmarkRow(
                user_id=owner.id,
                tenant_id=bugout,
                persona_id=settings.bugout_persona_id,
                name="Real home",
                kind="home",
                lat=47.66,
                lng=-117.42,
            )
        )
        owner_id = owner.id
        await s.commit()

    async with session() as s:
        assert (await seed_demo(s)).created
        await s.commit()
    async with session() as s:
        seeded = await _demo_state(s)
    assert len(seeded["landmarks"]) == DEMO_LANDMARKS
    assert seeded["members"] == {u.name for u in DEMO_USERS}
    assert seeded["invites"] == set(DEMO_PENDING_INVITES)

    # Visitors change the demo: a new pin, a deleted one, a new member.
    async with session() as s:
        admin = await s.scalar(select(User).where(User.email == "demo@example.com"))
        assert admin is not None
        s.add(
            LandmarkRow(
                user_id=admin.id,
                tenant_id=seeded["group"],
                persona_id=settings.bugout_persona_id,
                name="Visitor's pin",
                kind="place",
                lat=47.6,
                lng=-117.4,
            )
        )
        first = await s.scalar(
            select(LandmarkRow).where(LandmarkRow.tenant_id == seeded["group"]).limit(1)
        )
        await s.delete(first)
        visitor = await create_user(s, email="visitor@example.org", email_verified=True)
        await SqlMemberRepository(s, seeded["group"]).add(visitor.id, "member")
        await s.commit()

    await _run_reset_job()

    async with session() as s:
        after = await _demo_state(s)
        # Re-seeded: a new group with the same story, the visitors' changes gone.
        assert after["group"] != seeded["group"]
        assert after["landmark_ids"].isdisjoint(seeded["landmark_ids"])
        assert len(after["landmarks"]) == DEMO_LANDMARKS
        assert "Visitor's pin" not in {name for name, _ in after["landmarks"]}
        assert after["members"] == seeded["members"]
        assert after["invites"] == seeded["invites"]
        assert await s.scalar(select(func.count()).select_from(DemoMark)) == len(DEMO_USERS) + 1
        assert await s.get(Tenant, seeded["group"]) is None

        # Untouched: the real group, its owner and their landmark, and the
        # visitor's account (not demo data; only its demo membership went).
        assert await s.get(Tenant, bugout) is not None
        assert await s.get(User, owner_id) is not None
        real = (
            (await s.execute(select(LandmarkRow).where(LandmarkRow.tenant_id == bugout)))
            .scalars()
            .all()
        )
        assert [lm.name for lm in real] == ["Real home"]
        assert (await SqlMemberRepository(s, bugout).membership(owner_id)) is not None
        assert await s.scalar(select(User).where(User.email == "visitor@example.org"))


async def test_reset_refuses_production_without_the_demo_site_setting(configure):
    # Sane's rule: ENV=production needs DEMO_ALLOW_PRODUCTION_RESET (the demo
    # compose file sets it for the worker).
    await configure(DEMO="true", AUTH_MAGIC_LINK_ENABLED="false")
    load_demo_seeders()
    update = {"env": "production", "demo_allow_production_reset": False}
    prod = sane_settings().model_copy(update=update)
    with pytest.raises(DemoResetRefusedError):
        await run_demo_reset(prod)


async def test_demo_group_is_the_marked_one(configure, database_url):
    """Bugout's demo scope is the group Sane's seed marked, not any group named demo."""
    await configure(DEMO="true", AUTH_MAGIC_LINK_ENABLED="false")
    load_demo_seeders()
    container = Container.build(Settings(_env_file=None, database_url=database_url, demo=True))
    try:
        async with get_sessionmaker()() as s:
            await ensure_group(s, DEMO_GROUP_SLUG, "Not the demo")
        with pytest.raises(DemoNotSeededError):
            await container.group_id()
    finally:
        await container.close()


# ---- kept accounts: the operator's own sign-in, through every reset --------


async def _landmarks_of(s, user_id: str) -> list[tuple[str, str]]:
    rows = await s.execute(select(LandmarkRow).where(LandmarkRow.user_id == user_id))
    return [(lm.name, lm.tenant_id) for lm in rows.scalars()]


async def test_a_kept_account_keeps_its_places_and_role_through_resets(configure):
    await configure(DEMO="true", AUTH_MAGIC_LINK_ENABLED="false")
    load_demo_seeders()
    settings = Settings(_env_file=None)
    session = get_sessionmaker()
    async with session() as s:
        assert (await seed_demo(s)).created
        await s.commit()

    async with session() as s:
        group = await find_demo_group(s)
        assert group is not None
        keeper = await create_user(s, email="keeper@example.org", email_verified=True)
        dropped = await create_user(s, email="dropped@example.org", email_verified=True)
        for user, role in ((keeper, "admin"), (dropped, "member")):
            await SqlMemberRepository(s, group).add(user.id, role)
            s.add(
                LandmarkRow(
                    user_id=user.id,
                    tenant_id=group,
                    persona_id=settings.bugout_persona_id,
                    name=f"{user.email} home",
                    kind="home",
                    lat=47.66,
                    lng=-117.42,
                    shared=True,
                )
            )
        await s.flush()
        await set_kept(s, keeper.id, True, demo_group=group)
        await set_kept(s, dropped.id, True, demo_group=group)
        await set_kept(s, dropped.id, False, demo_group=group)  # changed their mind
        keeper_id, dropped_id = keeper.id, dropped.id
        await s.commit()

    for _ in range(2):  # and the reset after that
        await _run_reset_job()
        async with session() as s:
            new_group = await find_demo_group(s)
            assert new_group is not None and new_group != group
            assert await kept_user_ids(s) == {keeper_id}
            member = await SqlMemberRepository(s, new_group).membership(keeper_id)
            assert member is not None and member.role == "admin"
            assert await _landmarks_of(s, keeper_id) == [("keeper@example.org home", new_group)]
            # Not kept: the account stays (not demo data), its place and membership go.
            assert await s.get(User, dropped_id) is not None
            assert await _landmarks_of(s, dropped_id) == []
            assert await SqlMemberRepository(s, new_group).membership(dropped_id) is None
            # The demo's own story is whole again beside the kept account.
            state = await _demo_state(s)
            assert len(state["landmarks"]) == DEMO_LANDMARKS + 1
            group = new_group
